"""V4 reward-independent curriculum and Unity bridge checks; never starts learning."""

import argparse
import json
import os
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from mlagents.trainers.behavior_id_utils import BehaviorIdentifiers
from mlagents.trainers.learn import parse_command_line
from mlagents.trainers.torch_entities.distributions import GaussianDistribution
from mlagents.trainers.training_status import GlobalTrainingStatus
from mlagents_envs.base_env import ActionTuple
from mlagents_envs.environment import UnityEnvironment
from mlagents_envs.side_channel.engine_configuration_channel import EngineConfigurationChannel
from mlagents_envs.side_channel.environment_parameters_channel import EnvironmentParametersChannel
from mlagents_envs.side_channel.stats_side_channel import StatsSideChannel

from recovery_curriculum import (
    BEHAVIOR,
    RecoveryParameterManager,
    SkillTracker,
    episode_quality,
    tracker,
)
from train_with_hud import VisiblePPO


def offline_checks(args, options):
    quiet = np.zeros((500, 23), dtype=np.float32)
    quiet[:, 7] = quiet[:, 18] = 1
    quiet[:, 12:16] = 0.49
    quiet[:, 19:23] = 0.294
    assert episode_quality(quiet[-125:], True, 500, 0)
    assert not episode_quality(quiet[-125:], False, 500, 0), "Crash must not pass"
    assert not episode_quality(quiet[-125:], True, 300, 0), "Partial reset must not pass"
    oscillations = np.load(args.v3_traces)
    rejected = 0
    for key in oscillations.files:
        if "-level-0-episode-" in key and key.endswith("-observations"):
            obs = oscillations[key]
            assert not episode_quality(obs[-125:], True, len(obs), 0)
            rejected += 1
    assert rejected == 10
    # Exercise trajectory fragmentation, terminal classification and episode cleanup.
    local = SkillTracker()
    for start in range(0, 500, 100):
        final = start == 400
        result = local.observe(
            SimpleNamespace(
                agent_id="test",
                steps=[SimpleNamespace(obs=[o]) for o in quiet[start : start + 100]],
                next_obs=[quiet[-1]],
                done_reached=final,
                interrupted=final,
            )
        )
        assert result is (True if final else None)
    assert not local.pending and list(local.recent) == [1.0]
    manager = RecoveryParameterManager(options.environment_parameters, 42, False)
    assert manager.get_current_samplers()["v4_wrapper"].value == 4
    steps, limits, huge_rewards = {BEHAVIOR: 0}, {BEHAVIOR: 3_000_000}, {BEHAVIOR: [1e6] * 40}
    for stage in range(5):
        assert tracker.stage == stage
        tracker.recent = deque([0.0] * 40, maxlen=40)
        assert manager.update_lessons(steps, limits, huge_rewards) == (False, False)
        tracker.recent = deque([1.0] * 31 + [0.0] * 9, maxlen=40)
        assert manager.update_lessons(steps, limits, huge_rewards) == (False, False)
        tracker.recent = deque([1.0] * 32 + [0.0] * 8, maxlen=40)
        assert manager.update_lessons(steps, limits, {BEHAVIOR: [-1000] * 40}) == (True, True)
        assert tracker.stage == stage + 1 and not tracker.recent and not tracker.pending
    # Resume restores the saved curriculum lesson; quality windows intentionally restart.
    state = args.output.parent / "validation-training-status.json"
    GlobalTrainingStatus.save_state(str(state))
    RecoveryParameterManager(options.environment_parameters, 42, False)
    assert tracker.stage == 0
    GlobalTrainingStatus.load_state(str(state))
    RecoveryParameterManager(options.environment_parameters, 42, True)
    assert tracker.stage == 5 and not tracker.recent
    tracker.reset(0, 0)
    tracker.progress(200_000)
    assert tracker.stalled
    tracker.reset(1, 200_001)
    assert not tracker.stalled
    return {
        "recorded_v3_oscillations_rejected": rejected,
        "all_five_advancements_require_32_of_40_measured_passes": True,
        "reward_independent": True,
        "fragmented_trajectory_checked": True,
        "resume_restores_stage": True,
        "stall_warning_checked": True,
    }


def bridge_checks(args, options):
    engine, parameters, stats = (
        EngineConfigurationChannel(),
        EnvironmentParametersChannel(),
        StatsSideChannel(),
    )
    engine.set_configuration_parameters(time_scale=20, quality_level=0)
    parameters.set_float_parameter("v4_wrapper", 4)
    env = UnityEnvironment(
        file_name=str(args.env.resolve()),
        seed=4124,
        worker_id=29,
        no_graphics=True,
        timeout_wait=120,
        side_channels=[engine, parameters, stats],
        log_folder=str(args.output.parent / "bridge-logs"),
    )
    stages, contact_heights = [], []
    try:
        parameters.set_float_parameter("recovery_stage", 0)
        env.reset()
        behavior = next(iter(env.behavior_specs))
        assert behavior.split("?")[0] == BEHAVIOR
        spec = env.behavior_specs[behavior]
        assert [o.shape for o in spec.observation_specs] == [(23,)]
        assert spec.action_spec.continuous_size == 4 and not spec.action_spec.discrete_size
        os.environ["HOVER_TRAINING_STATUS"] = str(args.output.parent / "unused-hud.json")
        # Construction only; no optimizer registration, update, checkpoint, or train call.
        trainer = VisiblePPO(
            BEHAVIOR,
            40,
            options.behaviors[BEHAVIOR],
            False,
            False,
            4124,
            str(args.output.parent / "initialization-only"),
        )
        policy = trainer.create_policy(BehaviorIdentifiers.from_name_behavior_id(behavior), spec)
        distribution = next(
            m for m in policy.actor.modules() if isinstance(m, GaussianDistribution)
        )
        assert torch.all(distribution.mu.weight == 0) and torch.all(distribution.mu.bias == 0)
        assert torch.allclose(distribution.log_sigma.exp(), torch.full((1, 4), 0.15))
        initial = {k: v.clone() for k, v in policy.actor.state_dict().items()}
        # State restoration wins over fresh initialization, without writing fake checkpoints.
        with torch.no_grad():
            distribution.mu.bias.fill_(0.123)
        policy.actor.load_state_dict(initial, strict=True)
        assert torch.all(distribution.mu.bias == 0)
        for stage in range(6):
            parameters.set_float_parameter("recovery_stage", stage)
            starts = []
            for _ in range(24):
                env.reset()
                decision, _ = env.get_steps(behavior)
                obs = decision.obs[0][0]
                assert obs.shape == (23,) and np.isfinite(obs).all()
                assert ((obs[19:23] >= 0) & (obs[19:23] <= 1)).all()
                starts.append(
                    {
                        "distance_m": float(np.linalg.norm(obs[:3]) * 5),
                        "height_m": float(2 - np.dot(obs[:3] * 5, obs[6:9])),
                        "upright": float(obs[7]),
                    }
                )
            ended, reported = False, set()
            for _ in range(250):
                decision, terminal = env.get_steps(behavior)
                for batch in (decision, terminal):
                    assert np.isfinite(batch.obs[0]).all() and np.isfinite(batch.reward).all()
                recorded = stats.get_and_reset_stats()
                reported.update(v for v, _ in recorded.get("V4/Stage", []))
                contact_heights.extend(
                    v for v, _ in recorded.get("Recovery/Contact centre height (m)", [])
                )
                if len(terminal):
                    assert not terminal.interrupted[0]
                    ended = True
                    break
                if len(decision):
                    # Motors off exercises real collisions and the new thrust-action mapping.
                    env.set_actions(
                        behavior, ActionTuple(continuous=-np.ones((len(decision), 4), np.float32))
                    )
                env.step()
            assert ended and reported == {float(stage)}, (stage, ended, reported)
            stages.append(
                {
                    "stage": stage,
                    "resets": len(starts),
                    "inverted_starts": sum(s["upright"] < 0 for s in starts),
                    "high_starts": sum(s["height_m"] >= 8 for s in starts),
                    "real_failure_termination": ended,
                }
            )
        assert stages[-1]["inverted_starts"] and stages[-1]["high_starts"]
        assert len(contact_heights) >= 3
        assert all(
            torch.equal(value, initial[key]) for key, value in policy.actor.state_dict().items()
        )
        return {
            "fresh_raw_std": 0.15,
            "fresh_mean": 0,
            "actor_unchanged": True,
            "observations": 23,
            "actions": 4,
            "stages": stages,
            "contact_heights_m": contact_heights,
        }
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--v3-traces",
        type=Path,
        default=Path("artifacts/unity/evaluation/recovery-v3-1000148/deterministic.npz"),
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new report filename")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    options = parse_command_line(
        ["configs/unity/f450-recovery-v4.yaml", "--run-id=validation-only"]
    )
    report = {
        "status": "passed",
        "training_started": False,
        "scope": "Task/bridge regression checks, not learned V4 flight",
        "offline": offline_checks(args, options),
    }
    if args.env:
        report["bridge"] = bridge_checks(args, options)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
