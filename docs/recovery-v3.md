# Recovery V3: corrected hover reward and ground contacts

Prepared on December 1 and subsequently trained by the owner to **1,000,148 steps**.
The [frozen-model evaluation](recovery-v3-evaluation.md) found persistent altitude
oscillation and failed recovery. The run never advanced beyond its first lesson.
V1, V2 and V3 checkpoints remain available. No further training was started during
evaluation; the launch steps below describe the existing V3 task.

## Reproduce the legacy V3 task

The recovery `.cmd` launchers now select [V4](recovery-v4.md). Use the explicit
V3 task below only to reproduce this historical experiment.

1. Stop Unity Play.
2. Select **Hover School > Recovery training > Open corrected V3 scene**.
3. Run `.\scripts\train-hover.ps1 -Task RecoveryV3 -InEditor` from the repository root.
4. Wait for **Listening**, then press Play.
5. To stop, press Ctrl+C in the trainer terminal, wait for saving, then stop Play.

The scene is `Assets/HoverSchool/Scenes/DroneRecoveryV3Training.unity`, behavior
`F450RecoveryV3`. The first launch starts a fresh `f450-recovery-v3-*` run. Later
launches resume only V3. The 501,673-step V2 policy is not loaded for training.
For a separate player, close the Unity project and use `.\scripts\train-hover.ps1 -Task RecoveryV3`.

```powershell
# Inspect selection without building or training:
.\scripts\train-hover.ps1 -Task RecoveryV3 -InEditor -DryRun
```

Use the project launchers: they select the pinned `uv` environment and
`train_with_hud.py`, including V3's conservative initial exploration. Calling raw
`mlagents-learn` directly bypasses that initialization. Install dependencies with
`uv sync --project training/unity --locked` if necessary.

## What changed and why

The [V2 diagnostic](recovery-v2.md) exposed two defects: its spin cost stopped
increasing above 0.8 rad/s, and a body centre above 15 cm could evade the crash
condition despite physical contact. The corrective task is versioned separately
so saved models can still be reproduced against their original rules.

V3 keeps V2's 22 body-frame observations, full four-motor mapping, three-layer
128-unit network, 50 Hz physics, 25 Hz decisions, 60-second horizon, position-error
memory and four-stage reset/push curriculum. The conventional controller remains
disabled. The custom physical F450 is still part of the project objective;
simulation parameters remain estimates, not measured aircraft calibration.

The new reward rate is:

```text
near = 1 / (1 + (distance / 0.25)^2)
still = 1 / (1 + (speed / 0.10)^2)
approach = 1 / (1 + (distance / 2)^2)
level = clamp01(dot(body_up, world_up))
heading = clamp01((dot(body_forward, target_heading) + 1) / 2)
calm = 1 / (1 + (angular_speed / 0.5)^2)

hover = (0.60*near*still + 0.25*near + 0.15*approach)
        * level^2 * calm * (0.25 + 0.75*heading)
rate = hover - 0.15*angular_speed - 0.10*(1 - level)
```

Ideal quiet hover earns 1 per simulated second. Rotation reduces hover credit and
incurs a cost that keeps increasing: there is no high-speed plateau. A sideways or
inverted aircraft receives no positive hover credit. The existing bounded distance
progress term remains: `0.30 * clamp(previous_distance - distance, -0.25, 0.25)`.

`GroundContactSensor` latches real Unity collision events from the Rigidbody's
compound colliders against surfaces marked `TrainingGround`. Both ground and
launch pad are marked in the V3 scene. The next agent action ends the episode with
−1, regardless of centre height, pitch or roll. Reset clears the contact latch.
The low-altitude and 50 m training fallbacks remain; airborne inverted states are
allowed. **Playground testing still has no automatic contact, distance, altitude,
tilt or time cutoff.**

Fresh V3 actors start with zero action means (nominal balanced throttle) and raw
Gaussian standard deviation 0.35, instead of 1. ML-Agents' /3 conversion makes the
initial environment-action deviation approximately 0.117. This reduces initial
random motor kicks without limiting the action range or adding PID assistance.
Means and variance remain trainable. Initialization occurs before checkpoint
loading, so resuming restores learned parameters and normalization.

The config keeps the 4,096 buffer, 256 batch, three epochs, gamma 0.995 and
1,000,000-decision budget. Entropy coefficient starts at 0.0005 and decays; clipping
epsilon also decays from 0.2. Curriculum return thresholds are 40, 38 and 34 with
at least 50 episode returns. These are starting choices, not a guarantee of success.
Harder lessons retain gentle starts. Full airborne orientation recovery remains a
later lesson, after hover earns sufficient return.

## Check the result before trusting it

Follow position error, heading error, yaw rate, angular speed and settled fraction.
New diagnostics record ground-contact endings and centre height on contact.
Long episodes alone do not prove hovering. Evaluate saved models deterministically
before interpreting training exploration, and test fixed pushes/inverted starts
only after ordinary hover is reliable.

Build with **Hover School > Recovery training > Build corrected V3 player**.
This runs the legacy checks and V3 reward checks before building. The player bridge
and regression checks below do no learning and create no trained model:

```powershell
uv run --project training/unity --locked python training/unity/check_recovery.py --behavior F450RecoveryV3 --env artifacts/unity/build/DroneRecoveryV3Training.exe --output artifacts/unity/recovery-v3-validation/bridge-next.json
uv run --project training/unity --locked python training/unity/check_recovery_v3.py --env artifacts/unity/build/DroneRecoveryV3Training.exe --checkpoint artifacts/unity/results/f450-recovery-v2-20261201-180038-436/F450RecoveryV2/F450RecoveryV2-449886.pt --output artifacts/unity/recovery-v3-validation/contact-next.json
```

The contact regression deliberately replays the frozen bad V2 policy in V3 to
exercise actual collision callbacks above the old cutoff. It also checks fresh
actor initialization, restoration of saved parameters, and contact-latch resets.
Choose a new report filename on each repeat to preserve evidence.

## Validation completed December 1

- Windows V3 player built successfully; 19 legacy contract checks and 22 V3 reward/
  termination checks passed.
- Six frozen-policy collision trials all ended after 26–29 decisions (about one
  simulated second), at centre heights 0.186–0.230 m. The former 60-second ground
  spin no longer counts as a continuing flight. Each reset cleared the latch.
- The Unity/Python bridge passed at all four curriculum levels, including 128
  reset samples and full-orientation starts. Fresh actor initialization and later
  restoration of checkpoint weights/normalization passed; no optimization ran.
- All 55 files across the two V1 runs and the V2 run matched their preservation
  hashes. Zero V3 training runs and zero active trainer processes were verified.
- Targeted Python lint/format checks passed. These checks do not claim that V3 has
  learned to fly; the first real training run and its evaluation remain pending.

Local reports: `artifacts/unity/recovery-v3-validation/summary.json`,
`reward-checks.txt`, `contact-regression.json`, `bridge.json`, and
`training-files-before.json`. Checkpoints and reports remain excluded from Git.
