"""Measure a frozen recovery policy in Unity; no trainer or optimizer is created."""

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
from mlagents_envs.side_channel.environment_parameters_channel import EnvironmentParametersChannel
from mlagents_envs.side_channel.stats_side_channel import StatsSideChannel


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metrics(obs):
    up = obs[6:9]
    delta, velocity, omega = obs[:3] * 5, obs[3:6] * 5, obs[9:12] * 10
    vertical_error = float(np.dot(delta, up))
    horizontal_forward = np.sqrt(max(0.0, 1.0 - float(up[2]) ** 2))
    heading = float(np.degrees(np.arccos(np.clip(obs[18] / max(1e-8, horizontal_forward), -1, 1))))
    return [
        float(np.linalg.norm(delta)),
        float(np.linalg.norm(velocity)),
        2.0 - vertical_error,
        float(np.dot(velocity, up)),
        float(np.degrees(np.arccos(np.clip(up[1], -1, 1)))),
        heading,
        float(np.linalg.norm(omega)),
        float(np.degrees(np.dot(omega, up))),
        float(np.sqrt(max(0.0, np.dot(delta, delta) - vertical_error**2))),
    ]


def summarize_episode(samples, initial, interrupted, reward, contacts, seed, level, index):
    values = np.asarray(samples)
    distance, speed, height, vy, tilt, heading, omega, yaw, horizontal = values.T
    settled = (distance <= 0.15) & (speed <= 0.1) & (tilt < np.degrees(np.arccos(0.98)))
    settled &= (heading <= 5) & (omega <= 0.1)
    streak, first_settled = 0, None
    for i, good in enumerate(settled):
        streak = streak + 1 if good else 0
        if streak >= 13:  # At least 0.5 seconds at the 25 Hz decision rate.
            first_settled = (i + 1) * 0.04
            break
    tail = values[-250:] if len(values) >= 250 else values
    vertical_signs = np.sign(vy[np.abs(vy) > 0.05])
    reversals = int(np.count_nonzero(np.diff(vertical_signs)))
    return {
        "seed": seed,
        "level": level,
        "episode": index,
        "initial": dict(zip(METRIC_COLUMNS, initial)),
        "duration_s_approx": len(samples) * 0.04,
        "survived_60s": bool(interrupted),
        "physical_ground_contact": bool(contacts),
        "reward": reward,
        "mean_error_m": float(distance.mean()),
        "mean_speed_mps": float(speed.mean()),
        "mean_horizontal_error_m": float(horizontal.mean()),
        "mean_abs_vertical_speed_mps": float(np.abs(vy).mean()),
        "min_height_m": float(height.min()),
        "max_height_m": float(height.max()),
        "last_10s_height_peak_to_peak_m": float(np.ptp(tail[:, 2])),
        "last_10s_mean_error_m": float(tail[:, 0].mean()),
        "last_10s_mean_speed_mps": float(tail[:, 1].mean()),
        "vertical_reversals_above_005_mps": reversals,
        "mean_abs_yaw_rate_dps": float(np.abs(yaw).mean()),
        "mean_heading_error_deg": float(heading.mean()),
        "mean_angular_speed_rps": float(omega.mean()),
        "settled_fraction": float(settled.mean()),
        "first_sustained_settle_s": first_settled,
        "samples": len(samples),
    }


METRIC_COLUMNS = [
    "distance_m",
    "speed_mps",
    "height_m",
    "vertical_speed_mps",
    "tilt_deg",
    "heading_error_deg",
    "angular_speed_rps",
    "yaw_rate_dps",
    "horizontal_error_m",
]


def evaluate(args, seed, level, settings, checkpoint):
    engine, parameters, stats = (
        EngineConfigurationChannel(),
        EnvironmentParametersChannel(),
        StatsSideChannel(),
    )
    engine.set_configuration_parameters(time_scale=args.time_scale, quality_level=0)
    parameters.set_float_parameter("recovery_level", level)
    label = f"seed-{seed}-level-{level:g}"
    env = UnityEnvironment(
        file_name=str(args.env.resolve()),
        seed=seed,
        worker_id=args.worker_id,
        no_graphics=True,
        timeout_wait=120,
        side_channels=[engine, parameters, stats],
        log_folder=str(args.output.parent / (args.output.stem + "-logs") / label),
    )
    episodes, traces = [], {}
    try:
        env.reset()
        names = list(env.behavior_specs)
        if len(names) != 1 or names[0].split("?")[0] != args.behavior:
            raise RuntimeError(f"Unexpected behaviors: {names}")
        behavior = names[0]
        spec = env.behavior_specs[behavior]
        if [o.shape for o in spec.observation_specs] != [(22,)]:
            raise RuntimeError("Expected the 22-observation recovery contract")
        if spec.action_spec.continuous_size != 4 or spec.action_spec.discrete_size:
            raise RuntimeError("Expected four continuous motor actions")
        settings.deterministic = not args.sampled
        policy = TorchPolicy(
            seed, spec, settings, SimpleActor, {"conditional_sigma": False, "tanh_squash": False}
        )
        policy.actor.load_state_dict(checkpoint["Policy"], strict=True)
        policy.actor.eval()
        pending = {}
        reported_levels = set()
        contacts = 0
        for _ in range(args.episodes_per_seed * 1600 + 100):
            decision, terminal = env.get_steps(behavior)
            recorded = stats.get_and_reset_stats()
            contacts += sum(v > 0 for v, _ in recorded.get("Recovery/Ground contact endings", []))
            reported_levels.update(v for v, _ in recorded.get("Recovery/Curriculum level", []))
            for batch, ended in ((decision, False), (terminal, True)):
                for i, agent_id in enumerate(batch.agent_id):
                    obs = batch.obs[0][i]
                    if not np.isfinite(obs).all() or not np.isfinite(batch.reward[i]):
                        raise RuntimeError("Non-finite simulation state")
                    row = metrics(obs)
                    key = int(agent_id)
                    if key not in pending:
                        pending[key] = {"initial": row, "samples": [], "obs": [], "reward": 0.0}
                    else:
                        pending[key]["samples"].append(row)
                    episode = pending[key]
                    episode["obs"].append(obs.copy())
                    episode["reward"] += float(batch.reward[i])
                    if ended:
                        result = summarize_episode(
                            episode["samples"],
                            episode["initial"],
                            terminal.interrupted[i],
                            episode["reward"],
                            contacts,
                            seed,
                            level,
                            len(episodes),
                        )
                        episodes.append(result)
                        traces[f"{label}-episode-{len(episodes) - 1}-metrics"] = np.asarray(
                            episode["samples"]
                        )
                        traces[f"{label}-episode-{len(episodes) - 1}-observations"] = np.asarray(
                            episode["obs"]
                        )
                        del pending[key]
                        contacts = 0
            if len(episodes) >= args.episodes_per_seed:
                break
            if len(decision):
                with torch.no_grad():
                    action = policy.get_action(decision).env_action
                if not np.isfinite(action.continuous).all():
                    raise RuntimeError("Non-finite actions")
                env.set_actions(behavior, action)
            env.step()
        if len(episodes) != args.episodes_per_seed or reported_levels != {level}:
            raise RuntimeError(f"Incomplete episodes or wrong curriculum: {reported_levels}")
        for key, value in policy.actor.state_dict().items():
            if not torch.equal(value.cpu(), checkpoint["Policy"][key].cpu()):
                raise RuntimeError(f"Policy or normalization changed: {key}")
        print(json.dumps({"seed": seed, "level": level, **aggregate(episodes)}), flush=True)
        return episodes, traces
    finally:
        env.close()


def aggregate(episodes):
    result = {
        "episodes": len(episodes),
        "survived_60s": sum(e["survived_60s"] for e in episodes),
        "ground_contacts": sum(e["physical_ground_contact"] for e in episodes),
        "ever_settled_05s": sum(e["first_sustained_settle_s"] is not None for e in episodes),
        "inverted_starts": sum(e["initial"]["tilt_deg"] > 90 for e in episodes),
        "high_drop_starts": sum(e["initial"]["height_m"] >= 8 for e in episodes),
    }
    for key in [
        "mean_error_m",
        "mean_speed_mps",
        "mean_horizontal_error_m",
        "mean_abs_vertical_speed_mps",
        "mean_abs_yaw_rate_dps",
        "settled_fraction",
        "last_10s_height_peak_to_peak_m",
        "mean_heading_error_deg",
        "reward",
    ]:
        result[key] = float(np.mean([e[key] for e in episodes]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path("configs/unity/f450-recovery-v3.yaml"))
    parser.add_argument("--behavior", default="F450RecoveryV3")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=[2201, 2202])
    parser.add_argument("--levels", type=float, nargs="+", default=[0, 0.25, 0.5, 1])
    parser.add_argument("--episodes-per-seed", type=int, default=5)
    parser.add_argument("--time-scale", type=float, default=20)
    parser.add_argument("--worker-id", type=int, default=27)
    parser.add_argument("--sampled", action="store_true")
    args = parser.parse_args()
    if (
        args.episodes_per_seed < 1
        or args.time_scale <= 0
        or any(not 0 <= v <= 1 for v in args.levels)
    ):
        parser.error("Require positive episode count/time scale and levels within [0, 1]")
    for path in (args.env, args.checkpoint, args.config):
        if not path.is_file():
            parser.error(f"Missing file: {path}")
    if args.output.exists() or args.output.with_suffix(".npz").exists():
        parser.error("Choose new report and trace paths to preserve earlier evidence")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    before = sha256(args.checkpoint)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    settings = cattr.structure(
        config["behaviors"][args.behavior]["network_settings"], NetworkSettings
    )
    episodes, traces = [], {}
    for level in args.levels:
        for seed in args.seeds:
            results, arrays = evaluate(args, seed, level, settings, checkpoint)
            episodes.extend(results)
            traces.update(arrays)
    if sha256(args.checkpoint) != before:
        raise RuntimeError("Checkpoint changed during evaluation")
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "checkpoint": str(args.checkpoint),
        "checkpoint_sha256": before,
        "checkpoint_step": int(checkpoint["global_step"]["_GlobalSteps__global_step"].item()),
        "checkpoint_and_actor_unchanged": True,
        "training_started": False,
        "action_mode": "sampled" if args.sampled else "deterministic mean (playground mode)",
        "player_sha256": sha256(args.env),
        "metric_columns": METRIC_COLUMNS,
        "scope": "60-second training-scene trials with actual Unity physics, reset distributions and pushes. "
        "Ground contact ends a trial; interactive playground instead allows manual reset. "
        "State sampled at 25 Hz; summaries average episodes, including short failures.",
        "levels": {
            str(level): aggregate([e for e in episodes if e["level"] == level])
            for level in args.levels
        },
        "episodes": episodes,
    }
    np.savez_compressed(args.output.with_suffix(".npz"), **traces)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["levels"], indent=2), flush=True)


if __name__ == "__main__":
    main()
