"""Verify V3 initialization and replay the old spinning policy against real ground contacts.

No training, optimizer steps, checkpoint creation or checkpoint modification.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import torch
from mlagents.trainers.behavior_id_utils import BehaviorIdentifiers
from mlagents.trainers.learn import parse_command_line
from mlagents.trainers.torch_entities.distributions import GaussianDistribution
from mlagents_envs.environment import UnityEnvironment
from mlagents_envs.side_channel.engine_configuration_channel import EngineConfigurationChannel
from mlagents_envs.side_channel.stats_side_channel import StatsSideChannel

from hover_initialization import INITIAL_ACTION_STD, initialize_hover_policy
from train_with_hud import VisiblePPO


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True, help="Frozen V2 spinning policy")
    parser.add_argument("--config", type=Path, default=Path("configs/unity/f450-recovery-v3.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new report filename.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    before = sha256(args.checkpoint)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    options = parse_command_line([str(args.config), "--run-id=validation-only"])
    settings = options.behaviors["F450RecoveryV3"]
    settings.network_settings.deterministic = True
    os.environ["HOVER_TRAINING_STATUS"] = str(args.output.parent / "unused-hud.json")
    torch.set_num_threads(1)
    engine, stats = EngineConfigurationChannel(), StatsSideChannel()
    engine.set_configuration_parameters(time_scale=20, quality_level=0)
    env = UnityEnvironment(
        file_name=str(args.env.resolve()),
        seed=881,
        worker_id=24,
        no_graphics=True,
        timeout_wait=90,
        side_channels=[engine, stats],
        log_folder=str(args.output.parent / "contact-player-logs"),
    )
    try:
        env.reset()
        behavior = next(iter(env.behavior_specs))
        if behavior.split("?")[0] != "F450RecoveryV3":
            raise RuntimeError(f"Expected V3 player, got {behavior}")
        spec = env.behavior_specs[behavior]
        # Construct only. Never register the policy with an optimizer or call learn/update.
        trainer = VisiblePPO(
            "F450RecoveryV3",
            50,
            settings,
            False,
            False,
            881,
            str(args.output.parent / "initialization-only"),
        )
        policy = trainer.create_policy(BehaviorIdentifiers.from_name_behavior_id(behavior), spec)
        distribution = next(
            m for m in policy.actor.modules() if isinstance(m, GaussianDistribution)
        )
        assert torch.all(distribution.mu.weight == 0) and torch.all(distribution.mu.bias == 0)
        assert torch.allclose(distribution.log_sigma.exp(), torch.full((1, 4), INITIAL_ACTION_STD))
        fresh = {k: v.clone() for k, v in policy.actor.state_dict().items()}
        initialize_hover_policy(policy, "F450RecoveryV2")
        assert all(torch.equal(v, fresh[k]) for k, v in policy.actor.state_dict().items())
        # This is diagnostic inference only: reproduce a known bad action policy.
        policy.actor.load_state_dict(checkpoint["Policy"], strict=True)
        policy.actor.eval()
        assert all(
            torch.equal(v.cpu(), checkpoint["Policy"][k].cpu())
            for k, v in policy.actor.state_dict().items()
        )
        episodes, contact_heights = [], []
        decisions_this_episode, resets_seen = 0, 0
        for _ in range(500):
            decision, terminal = env.get_steps(behavior)
            for batch in (decision, terminal):
                assert np.isfinite(batch.obs[0]).all() and np.isfinite(batch.reward).all()
            if len(terminal):
                assert not terminal.interrupted[0], "Crash incorrectly ran until time limit"
                assert 2 < decisions_this_episode < 100, (
                    "Contact/reset loop or lingering ground spin"
                )
                obs = terminal.obs[0][0]
                height = float(2 - np.dot(obs[:3] * 5, obs[6:9]))
                episodes.append(
                    {
                        "decisions": decisions_this_episode,
                        "centre_height_m": height,
                        "time_limit": False,
                        "terminal_reward": float(terminal.reward[0]),
                    }
                )
                decisions_this_episode = 0
            if len(episodes) == 6:
                break
            if len(decision):
                if decisions_this_episode == 0:
                    assert np.linalg.norm(decision.obs[0][0][:3]) * 5 < 0.16
                    resets_seen += 1
                with torch.no_grad():
                    action = policy.get_action(decision).env_action
                env.set_actions(behavior, action)
                decisions_this_episode += 1
            env.step()
            recorded = stats.get_and_reset_stats()
            contact_heights.extend(
                v for v, _ in recorded.get("Recovery/Contact centre height (m)", [])
            )
        assert len(episodes) == 6 and resets_seen == 6
        assert len(contact_heights) >= 3, (
            "Physical collision callbacks did not terminate enough trials"
        )
        assert sum(h > 0.15 for h in contact_heights) >= 3, (
            "Old height-cutoff loophole not exercised"
        )
        assert all(
            torch.equal(v.cpu(), checkpoint["Policy"][k].cpu())
            for k, v in policy.actor.state_dict().items()
        )
        assert sha256(args.checkpoint) == before
        report = {
            "status": "passed",
            "training_started": False,
            "fresh_initial_mean_action": 0,
            "fresh_raw_action_std": INITIAL_ACTION_STD,
            "fresh_environment_action_std_approx": INITIAL_ACTION_STD / 3,
            "loaded_checkpoint_overrides_initialization": True,
            "checkpoint_step": int(checkpoint["global_step"]["_GlobalSteps__global_step"].item()),
            "checkpoint_sha256": before,
            "checkpoint_and_actor_unchanged": True,
            "contact_heights_m": contact_heights,
            "episodes": episodes,
            "scope": "Regression of known ground-spin failure, not a learned V3 hover evaluation",
        }
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        env.close()


if __name__ == "__main__":
    main()
