"""Evaluate a frozen F450Hover checkpoint in the dedicated Unity training player."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import cattr
import numpy as np
import torch
import yaml
from mlagents.trainers.policy.torch_policy import TorchPolicy
from mlagents.trainers.settings import NetworkSettings
from mlagents.trainers.torch_entities.networks import SimpleActor
from mlagents_envs.environment import UnityEnvironment
from mlagents_envs.side_channel.engine_configuration_channel import EngineConfigurationChannel
from mlagents_envs.side_channel.stats_side_channel import StatsSideChannel


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate_seed(args, seed, settings, checkpoint):
    channel = EngineConfigurationChannel()
    stats = StatsSideChannel()
    channel.set_configuration_parameters(time_scale=args.time_scale, quality_level=0)
    env = UnityEnvironment(
        file_name=str(args.env.resolve()),
        seed=seed,
        worker_id=args.worker_id,
        no_graphics=True,
        timeout_wait=120,
        side_channels=[channel, stats],
        log_folder=str(args.output.parent / f"{args.output.stem}-seed-{seed}"),
    )
    episodes = []
    try:
        env.reset()
        names = list(env.behavior_specs)
        if len(names) != 1 or names[0].split("?")[0] != "F450Hover":
            raise RuntimeError(f"Expected only F450Hover, got {names}")
        behavior = names[0]
        spec = env.behavior_specs[behavior]
        if [o.shape for o in spec.observation_specs] != [(16,)]:
            raise RuntimeError(f"Expected the 16-scalar hover contract, got {spec}")
        if spec.action_spec.continuous_size != 4 or spec.action_spec.discrete_size:
            raise RuntimeError("Expected four continuous motor actions")
        settings.deterministic = args.deterministic
        policy = TorchPolicy(
            seed,
            spec,
            settings,
            SimpleActor,
            {"conditional_sigma": False, "tanh_squash": False},
        )
        # Strict loading prevents evaluating a partially initialized policy.
        policy.actor.load_state_dict(checkpoint["Policy"], strict=True)
        policy.actor.eval()
        pending = {}
        calls = 0
        while len(episodes) < args.episodes_per_seed:
            decision, terminal = env.get_steps(behavior)
            for batch, is_terminal in ((decision, False), (terminal, True)):
                for i, agent_id in enumerate(batch.agent_id):
                    obs = batch.obs[0][i]
                    if not np.isfinite(obs).all() or not np.isfinite(batch.reward[i]):
                        raise RuntimeError("Non-finite observation or reward")
                    episode = pending.setdefault(
                        int(agent_id), {"reward": 0.0, "samples": [], "decisions": 0}
                    )
                    episode["reward"] += float(batch.reward[i])
                    # The observation rotations preserve vector norms. Displacement / 2,
                    # velocity / 3, world up in body coordinates are the agent contract.
                    distance = float(np.linalg.norm(obs[:3]) * 2)
                    speed = float(np.linalg.norm(obs[3:6]) * 3)
                    tilt = float(np.degrees(np.arccos(np.clip(obs[7], -1, 1))))
                    if episode["decisions"]:
                        episode["samples"].append((distance, speed, tilt))
                    if is_terminal:
                        samples = np.asarray(episode.pop("samples"))
                        survived = bool(terminal.interrupted[i])
                        tight = float(np.mean((samples[:, 0] <= 0.15) & (samples[:, 1] <= 0.1)))
                        episode.update(
                            seed=seed,
                            survived_time_limit=survived,
                            mean_error_m=float(samples[:, 0].mean()),
                            max_error_m=float(samples[:, 0].max()),
                            mean_speed_mps=float(samples[:, 1].mean()),
                            max_speed_mps=float(samples[:, 1].max()),
                            max_tilt_deg=float(samples[:, 2].max()),
                            tight_hover_fraction=tight,
                            samples=len(samples),
                        )
                        episodes.append(episode)
                        del pending[int(agent_id)]
                    else:
                        episode["decisions"] += 1
            if len(episodes) >= args.episodes_per_seed:
                break
            if len(decision):
                with torch.no_grad():
                    action = policy.get_action(decision).env_action
                env.set_actions(behavior, action)
            env.step()
            stats.get_and_reset_stats()
            calls += 1
            if calls > args.episodes_per_seed * 1000:
                raise RuntimeError("Episodes did not terminate within the expected horizon")
        for key, value in policy.actor.state_dict().items():
            if not torch.equal(value.cpu(), checkpoint["Policy"][key].cpu()):
                raise RuntimeError(f"Policy or normalization changed during evaluation: {key}")
        print(
            f"Seed {seed}: {len(episodes)} episodes, "
            f"{sum(e['survived_time_limit'] for e in episodes)} full-length",
            flush=True,
        )
        return episodes
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1001, 1002, 1003, 1004])
    parser.add_argument("--episodes-per-seed", type=int, default=25)
    parser.add_argument("--time-scale", type=float, default=20)
    parser.add_argument("--worker-id", type=int, default=11)
    parser.add_argument("--deterministic", action="store_true")
    args = parser.parse_args()
    if args.episodes_per_seed < 1 or args.time_scale <= 0:
        parser.error("Episode count and time scale must be positive")
    for path in (args.env, args.checkpoint, args.config):
        if not path.is_file():
            parser.error(f"File not found: {path}")
    if args.output.exists():
        parser.error("Choose a new output file to preserve previous evaluation evidence")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    before = sha256(args.checkpoint)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    settings = cattr.structure(
        config["behaviors"]["F450Hover"]["network_settings"], NetworkSettings
    )
    episodes = []
    for seed in args.seeds:
        episodes.extend(evaluate_seed(args, seed, settings, checkpoint))
    if sha256(args.checkpoint) != before:
        raise RuntimeError("Checkpoint file changed during evaluation")
    count = len(episodes)
    weights = np.array([e["samples"] for e in episodes])
    summary = {
        "episodes": count,
        "survived": sum(e["survived_time_limit"] for e in episodes),
        "failed": sum(not e["survived_time_limit"] for e in episodes),
        "mean_episode_return": float(np.mean([e["reward"] for e in episodes])),
        "worst_episode_error_m": max(e["max_error_m"] for e in episodes),
        "worst_episode_tilt_deg": max(e["max_tilt_deg"] for e in episodes),
    }
    for key in ("mean_error_m", "mean_speed_mps", "tight_hover_fraction"):
        summary[key] = float(np.average([e[key] for e in episodes], weights=weights))
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "checkpoint": str(args.checkpoint),
        "checkpoint_sha256": before,
        "checkpoint_step": int(checkpoint["global_step"]["_GlobalSteps__global_step"].item()),
        "checkpoint_unchanged": True,
        "policy_and_normalization_unchanged": True,
        "action_mode": "deterministic mean" if args.deterministic else "sampled (training mode)",
        "seeds": args.seeds,
        "time_scale": args.time_scale,
        "scope": "Same 15-second still-air task; fresh reset seeds; no disturbance tests",
        "metric_sampling": "Decision observations (~25 Hz), excluding initial reset observation",
        "summary": summary,
        "episodes": episodes,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
