"""Exercise the actual Unity player/Python bridge; this is not a flight controller."""

import argparse
import json
from pathlib import Path

import numpy as np
from mlagents_envs.base_env import ActionTuple
from mlagents_envs.environment import UnityEnvironment
from mlagents_envs.side_channel.engine_configuration_channel import EngineConfigurationChannel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path, required=True, help="Built ConnectionCheck executable")
    parser.add_argument("--steps", type=int, default=128)
    parser.add_argument("--worker-id", type=int, default=0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.env.is_file():
        parser.error(f"Unity player not found: {args.env}. Build the connection scene first.")
    if args.steps < 64:
        parser.error("Use at least 64 steps so the check exercises episode resets.")

    channel = EngineConfigurationChannel()
    channel.set_configuration_parameters(time_scale=20, width=640, height=360, quality_level=0)
    env = UnityEnvironment(
        file_name=str(args.env.resolve()),
        seed=42,
        worker_id=args.worker_id,
        no_graphics=True,
        timeout_wait=60,
        side_channels=[channel],
    )
    episodes = 0
    actions_sent = 0
    try:
        env.reset()
        names = list(env.behavior_specs)
        if len(names) != 1 or not names[0].startswith("ConnectionCheck?"):
            raise RuntimeError(f"Unexpected diagnostic behaviors: {names}")
        behavior = names[0]
        spec = env.behavior_specs[behavior]
        if [s.shape for s in spec.observation_specs] != [(2,)]:
            raise RuntimeError(f"Expected two diagnostic observations, got {spec}")
        if spec.action_spec.continuous_size != 1 or spec.action_spec.discrete_size != 0:
            raise RuntimeError(f"Expected one continuous diagnostic action, got {spec}")
        for _ in range(args.steps):
            decision, terminal = env.get_steps(behavior)
            episodes += len(terminal)
            for step in (decision, terminal):
                if not all(np.isfinite(observation).all() for observation in step.obs):
                    raise RuntimeError("Unity returned non-finite observations")
                if not np.isfinite(step.reward).all():
                    raise RuntimeError("Unity returned non-finite rewards")
            if len(decision):
                observations = decision.obs[0]
                # A proportional diagnostic controller, NOT a trained policy.
                action = np.clip((observations[:, 1] - observations[:, 0]) * 8, -1, 1)
                env.set_actions(
                    behavior, ActionTuple(continuous=action[:, None].astype(np.float32))
                )
                actions_sent += len(decision)
            env.step()
        _, terminal = env.get_steps(behavior)
        episodes += len(terminal)
        if actions_sent == 0 or episodes == 0:
            raise RuntimeError("The bridge did not exchange actions and complete an episode")
        report = {
            "status": "passed",
            "task": "connection diagnostic, not quadcopter flight",
            "behavior": behavior,
            "observations": 2,
            "continuous_actions": 1,
            "steps": args.steps,
            "actions_sent": actions_sent,
            "episodes_completed": episodes,
        }
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        env.close()


if __name__ == "__main__":
    main()
