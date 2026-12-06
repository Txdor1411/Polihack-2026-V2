"""Check the recovery Unity/Python contract using fixed actions, without training."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from mlagents_envs.base_env import ActionTuple
from mlagents_envs.environment import UnityEnvironment
from mlagents_envs.side_channel.engine_configuration_channel import EngineConfigurationChannel
from mlagents_envs.side_channel.environment_parameters_channel import EnvironmentParametersChannel
from mlagents_envs.side_channel.stats_side_channel import StatsSideChannel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worker-id", type=int, default=13)
    parser.add_argument(
        "--behavior", choices=["F450RecoveryV2", "F450RecoveryV3"], default="F450RecoveryV2"
    )
    args = parser.parse_args()
    if not args.env.is_file():
        parser.error("Build DroneRecoveryTraining first.")
    if args.output.exists():
        parser.error("Choose a new output file to preserve previous evidence.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    engine, parameters, stats = (
        EngineConfigurationChannel(),
        EnvironmentParametersChannel(),
        StatsSideChannel(),
    )
    engine.set_configuration_parameters(time_scale=20, quality_level=0)
    env = UnityEnvironment(
        file_name=str(args.env.resolve()),
        seed=1201,
        worker_id=args.worker_id,
        no_graphics=True,
        timeout_wait=120,
        side_channels=[engine, parameters, stats],
        log_folder=str(args.output.parent / (args.output.stem + "-logs")),
    )
    lessons = []
    try:
        for level in (0.0, 0.25, 0.5, 1.0):
            parameters.set_float_parameter("recovery_level", level)
            starts = []
            for _ in range(32):
                env.reset()
                names = list(env.behavior_specs)
                if len(names) != 1 or names[0].split("?")[0] != args.behavior:
                    raise RuntimeError(f"Unexpected behavior: {names}")
                behavior = names[0]
                spec = env.behavior_specs[behavior]
                if [s.shape for s in spec.observation_specs] != [(22,)]:
                    raise RuntimeError(f"Expected 22 observations: {spec}")
                if spec.action_spec.continuous_size != 4 or spec.action_spec.discrete_size:
                    raise RuntimeError("Expected four continuous motor actions")
                decisions, _ = env.get_steps(behavior)
                if len(decisions) != 1:
                    raise RuntimeError("Expected one aircraft on reset")
                obs = decisions.obs[0][0]
                if not np.isfinite(obs).all():
                    raise RuntimeError("Non-finite reset observations")
                if not np.isclose(np.linalg.norm(obs[16:19]), 1, atol=1e-4):
                    raise RuntimeError("Heading observation must be a unit vector")
                starts.append((float(np.linalg.norm(obs[:3]) * 5), float(obs[7])))
                stats.get_and_reset_stats()
            actions_sent, terminated, interrupted = 0, False, False
            observed_levels = set()
            for _ in range(1605):
                decision, terminal = env.get_steps(behavior)
                for batch in (decision, terminal):
                    if not np.isfinite(batch.obs[0]).all() or not np.isfinite(batch.reward).all():
                        raise RuntimeError("Non-finite observation or reward during rollout")
                    commands = batch.obs[0][:, 12:16]
                    if np.any(commands < 0) or np.any(commands > 1):
                        raise RuntimeError("Motor commands exceeded physical bounds")
                if len(terminal):
                    terminated = True
                    interrupted = bool(terminal.interrupted[0])
                    break
                if len(decision):
                    # Zero action means nominal balanced throttle; no feedback or optimizer.
                    env.set_actions(
                        behavior,
                        ActionTuple(continuous=np.zeros((len(decision), 4), dtype=np.float32)),
                    )
                    actions_sent += len(decision)
                env.step()
                reported = stats.get_and_reset_stats()
                observed_levels.update(v for v, _ in reported.get("Recovery/Curriculum level", []))
            if not actions_sent or not terminated or observed_levels != {level}:
                raise RuntimeError(f"Action/reset/parameter exchange failed at level {level}")
            lessons.append(
                {
                    "level": level,
                    "resets": len(starts),
                    "max_start_distance_m": max(s[0] for s in starts),
                    "inverted_starts": sum(s[1] < 0 for s in starts),
                    "actions_sent": actions_sent,
                    "episode_ended": terminated,
                    "time_limit": interrupted,
                    "reported_levels": sorted(observed_levels),
                }
            )
            print(f"Level {level}: contract, parameter exchange and episode end passed", flush=True)
        if lessons[0]["max_start_distance_m"] > 0.16 or not lessons[-1]["inverted_starts"]:
            raise RuntimeError("Reset distribution did not progress from gentle to inverted starts")
        report = {
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "status": "passed",
            "scope": "Fixed-action infrastructure checks; no learned recovery evaluation or training",
            "behavior": args.behavior,
            "observations": 22,
            "continuous_actions": 4,
            "lessons": lessons,
        }
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    main()
