# Recovery V2: preserved experiment

Status on December 1: the owner trained this version to **501,673 steps**, then
stopped. Three deterministic diagnostic episodes of the 449,886-step checkpoint
showed about 2,770°/s yaw, about 2 m target error and about 98% of observations
below 0.30 m height. It had not advanced beyond lesson 0. The spin penalty capped
at 0.8 rad/s, and the centre-height crash rule missed some sideways ground contacts.
This is a preserved failed experiment. Use [V4](recovery-v4.md) for the
next run. All V1/V2 checkpoints are retained; real-flight success remains unvalidated.

## Reproduce the legacy V2 task

The recovery `.cmd` launchers now select V4. To explicitly run this historical
task, use the commands below; these are not instructions to start the next model.

1. Stop Play in Unity.
2. Select **Hover School > Recovery training > Open V2 scene**.
3. Run `.\scripts\train-hover.ps1 -Task RecoveryV2 -InEditor` from the repository root.
4. Wait for the trainer to say **Listening**, then press Play in Unity.
5. To stop, press Ctrl+C in the trainer terminal and wait for checkpoint/export
   saving to finish before stopping Unity Play.

The first launch starts a separate `f450-recovery-v2-*` run. Later launches resume
the most recently saved V2 run. V1 checkpoints are incompatible with the new
observations and action scaling and are never used to initialize V2. The old
`Train-In-Unity.cmd` still selects the original Hover V1 task.

For a separate graphical player, close this Unity project and run
`.\scripts\train-hover.ps1 -Task RecoveryV2`. It builds the legacy V2 player.
Install the trainer with `uv sync --project training/unity --locked` if necessary.

To inspect the choice without building or training:

```powershell
.\scripts\train-hover.ps1 -Task RecoveryV2 -InEditor -DryRun
```

After saving a V2 checkpoint, stop Play and select **Hover School > Play trained
drone**. The importer chooses the most recently saved numbered ONNX export across
both tasks and configures the matching observation count. Check its version label.
Use the [push controls](play-trained-drone.md), **T** for a random airborne pose,
and **R** to reset. Testing has no distance, altitude, tilt or time cutoff; ground
collisions and finite motor thrust remain.

## Why the task changed

V1 observes world-up, which cannot distinguish rotation about the vertical axis.
It has no heading target or explicit spin penalty. Its 15-second, still-air episodes
also do not establish long-term position hold or recovery from large disturbances.

V2 supplies a fixed desired heading, penalizes rotation, rewards position and speed
more tightly, and remembers accumulated position error near hover. The memory is
an input to the network, not PID motor assistance. Episodes last up to 60 simulated
seconds so persistent drift has more consequence. Dynamics, mass and motor lag
are unchanged. Success still depends on learning and subsequent evaluation.

## Versioned simulation contract

Scene: `Assets/HoverSchool/Scenes/DroneRecoveryTraining.unity`.
Behavior: `F450RecoveryV2`. Physics: 50 Hz; decisions: 25 Hz with actions held
between decisions. The policy controls all four motors; conventional controllers
remain disabled.

The 22 observations, in order, are:

| Indices | Values in body coordinates unless stated otherwise |
|---|---|
| 0–2 | Target displacement / 5 m |
| 3–5 | Linear velocity / 5 m/s |
| 6–8 | World-up unit vector |
| 9–11 | Angular velocity / 10 rad/s |
| 12–15 | Previous motor commands, FL / FR / BR / BL, each 0–1 |
| 16–18 | Fixed desired-heading unit vector |
| 19–21 | Integrated world position error, rotated into body coordinates, / 2 m·s |

Position-error memory is clamped to magnitude 2 m·s and cleared during resets,
offsets at least 1 m, speed at least 1 m/s, or upright alignment at most 0.7.
Each of four actions is clamped to −1…1: −1 turns that motor off, 0 requests nominal
balanced hover throttle, and +1 requests full throttle. This expands V1's narrow
hover ±0.18 command range to permit attitude recovery.

Reward is accrued per physics second. With distance `d`, speed `v`, upright dot
product `u`, heading dot product `h` and angular speed `w`:

```text
near = 1 / (1 + (d / 0.25)^2)
still = 1 / (1 + (v / 0.10)^2)
approach = 1 / (1 + (d / 2)^2)
level = clamp01((u + 1) / 2)
heading = clamp01((h + 1) / 2)
rate = .35*near*still + .20*near + .10*approach
       + .10*level + .25*level*heading - .20*clamp01(w / .8)
```

Each physics step also adds `0.30 * clamp(previous_distance - distance, -0.25, 0.25)`.
An ideal settled 60-second episode earns approximately 60. Training resets with
a −1 penalty below 0.15 m altitude or beyond 50 m target distance, and rejects
non-finite physics. There is **no training tilt termination**. Those training
resets keep failed episodes useful; the playground has no corresponding cutoff.

## Curriculum and inspection

The proposed PPO configuration is `configs/unity/f450-recovery-v2.yaml`: 128-unit,
three-layer normalized MLP, batch 256, rollout buffer 4096, learning rate 0.0003,
three epochs, gamma 0.995, horizon 256, and up to 1,000,000 decisions. Summaries
are written every 2,048 decisions and checkpoints every 25,000. These settings
are initial choices, not a measured sufficient training budget.

| Lesson | Level | Initial radius / angles | Pushes | Return threshold to advance |
|---|---|---|---|---|
| Heading and stillness | 0 | 0.15 m; pitch/roll ±5°, yaw ±10° | None | 52 |
| Small pushes | 0.25 | 0.75 m; pitch/roll ±23.75°, yaw ±95° | 1–2.5 N | 48 |
| Wide recovery | 0.5 | About 2.17 m; pitch/roll ±42.5°, yaw ±180° | 1–5 N | 42 |
| Full orientation recovery | 1 | Up to 5 m; pitch/roll ±80°, yaw ±180°; full random orientations also sampled | 1–10 N | Final lesson |

Advancement uses smoothed return with at least 50 episode returns and a reset
between lessons. Harder stages retain 20% gentle starts. At the final level, 30%
of the remaining starts sample a uniform full orientation, including upside down,
and spawn 6–10 m above the target. Other starts are clamped to at least 1 m altitude.
Initial velocity reaches 2 m/s and angular velocity 3 rad/s as difficulty increases.
Pushes act at the centre of mass for 0.20 seconds every 4–8 seconds.

Watch target error, speed, heading error, yaw rate, angular speed and the
`Recovery/Settled fraction` in TensorBoard. Do not equate return or automatic
lesson advancement with proven recovery. After training, evaluate deterministic
60-second hover, yaw drift, fixed six-direction pushes and a reproducible grid
of displaced/inverted starts, reporting both successes and crashes. Physical
thrust and available altitude make recovery from literally every state impossible.

## Validation completed

- Unity Editor contract checks: **19 passed**, including yaw observability,
  reward sensitivity, bounded motor mapping, position-memory anti-windup,
  preserved V1 observation contract, recovery reset coverage and removed playground
  cutoffs. Run **Hover School > Recovery training > Run V2 contract checks**.
- Windows V2 player built successfully.
- The locked Python bridge exchanged 22 observations and four actions at all four
  curriculum values. It checked 128 resets, including seven inverted starts in
  the final level's 32 samples, finite data, bounded motor commands, parameter
  propagation and episode termination. These fixed-action rollouts crashed as
  expected; they are infrastructure checks, not learned flight results.
- Live playground testing exercised the button and T shortcut, including a start
  10.66 m from the target with up alignment −0.91. Inference continued beyond the
  old distance/tilt cutoffs, and R reset restored a gentle start. This verifies
  controls and cutoff removal, not successful recovery by the old model.
- All 25 saved files across both original runs matched their recorded SHA-256
  hashes; no V2 run directory was created. Targeted Python lint/format checks passed.

To repeat the bridge check after **Build V2 player**, use a new output filename:

```powershell
uv run --project training/unity --locked python training/unity/check_recovery.py --env artifacts/unity/build/DroneRecoveryTraining.exe --output artifacts/unity/recovery-connection-next.json
```

Local evidence is in `artifacts/unity/recovery-checks.txt` and
`artifacts/unity/recovery-connection.json`, with preservation and playground checks
in `artifacts/unity/recovery-validation.json`; generated artifacts remain outside Git.
