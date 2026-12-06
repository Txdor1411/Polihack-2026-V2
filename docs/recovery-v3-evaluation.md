# Recovery V3 evaluation — December 1, 2026

The owner's completed **1,000,148-step** V3 policy stays airborne in the easy
training distribution, but repeatedly oscillates vertically and does not reliably
recover. These are measured failures, not successful hover or recovery.

## Method

Run: `f450-recovery-v3-20261201-185943-082`.
Checkpoint: `F450RecoveryV3-1000148.pt`.
The frozen actor and its normalization were loaded strictly. No trainer or
optimizer was constructed, and no training was started. Actor tensors and the
checkpoint's SHA-256 were unchanged after evaluation.

The existing V3 standalone Unity player ran 40 trials: five trials for each of two
fresh seeds (2201, 2202) at each curriculum level. Actions used the deterministic
mean, matching the playground setting. Each trial had a 60-second limit and the
training scene's ground-contact/low-altitude/distance termination rules. Unlike
the playground, failures therefore stop a trial rather than leaving the aircraft
on the ground. Physics and motor dynamics were not changed.

The observation contract permits reconstructing altitude and vertical speed from
body-frame vectors and world up. Measurements are sampled at approximately 25 Hz.
The same exported ONNX is loaded in the local playground (identical SHA-256).
Its deterministic actions matched the tested PyTorch checkpoint on 916 recorded
observations, with maximum absolute action difference `2.38e-7`. This checks export
parity; it is not a second rollout through Unity's inference engine.

## Results

| Trial distribution | Trials | Reached 60 seconds | Held settled hover for 0.5 seconds |
|---|---:|---:|---:|
| Easy hover, level 0 | 10 | 10 | 0 |
| Small offsets/tilts and pushes, level 0.25 | 10 | 6 | 0 |
| Wider recovery and pushes, level 0.5 | 10 | 2 | 0 |
| Full recovery mixture, level 1 | 10 | 0 | 0 |

Settled means position error <=15 cm, speed <=0.10 m/s, upright dot >0.98,
heading error <=5 degrees and total angular speed <=0.10 rad/s, sustained over
13 decision samples. The harder distributions retain a 20% chance of easy resets;
their survival counts are not isolated push-recovery success rates.

In the ten easy hover trials:

- Mean position error: **42.65 cm**; mean horizontal error: **18.80 cm**.
- Mean speed: **0.473 m/s**; mean absolute vertical speed: **0.406 m/s**.
- Average altitude peak-to-peak swing in the final ten seconds: **1.188 m**.
- Across all trials, altitude ranged from **0.871 to 2.177 m**, with a 2 m target.
- Mean absolute yaw rate: **1.23 degrees/s**; heading error: **1.18 degrees**.
- Only **0.14%** of samples met the instantaneous settled criterion; no trial
  maintained it for half a second.

The full recovery set included five starts above 8 m and three inverted starts
(these groups overlap). All ten trials failed after approximately 0.44–3.16
seconds. Seven reported physical ground-contact endings; the remaining three
ended through other training failure conditions. This small sample does not
establish a population success probability, but clearly fails to demonstrate
reliable recovery.

## Why recovery was not learned

All 488 TensorBoard summaries recorded curriculum level and lesson number **0**.
The run never reached the push, wider-attitude or full-orientation lessons.
Its best reported mean episode return was **15.58**, below the first advancement
threshold of **40**. Completing the configured million steps did not mean
completing the curriculum.

V3 substantially reduced the earlier yaw-spinning failure, but learned a repeated
climb/drop pattern. The traces demonstrate oscillation; they do not prove which
reward term or learning setting caused it. Quiet hover remains the reward's ideal
state, so this should not be described as proof that bouncing is globally optimal.
The code offers some positive proximity credit while moving and no direct motor
slew cost. Those are candidates for the next controlled experiment, not established
causes or guaranteed fixes.

## Next experiment

First establish steady altitude and velocity control, with explicit evaluation
gates for oscillation amplitude, position error and sustained settled time. Then
introduce small pushes, larger attitude errors and airborne drops while retaining
easy hover trials. Show the actual curriculum lesson and flag stalled progression.
Simply lowering the lesson threshold would advance an unstable controller.

Keep this run as the measured V3 result. Any reward/curriculum revision should have
a separate run identity and be validated before the owner starts training. No such
revision or new training run was made during this evaluation.

## Reproduce

From the repository root, with the V3 player already built:

```powershell
uv run --project training/unity --locked python training/unity/evaluate_recovery.py `
  --env artifacts/unity/build/DroneRecoveryV3Training.exe `
  --checkpoint artifacts/unity/results/f450-recovery-v3-20261201-185943-082/F450RecoveryV3/F450RecoveryV3-1000148.pt `
  --output artifacts/unity/evaluation/recovery-v3-repeat/deterministic.json
```

Use a new report path; the evaluator refuses to overwrite an existing report or
trace. Local evidence remains outside Git under
`artifacts/unity/evaluation/recovery-v3-1000148/`: `deterministic.json`, raw
observations and metric traces in `deterministic.npz`, `training-scalars.json`,
`export-parity.json` and `hover-oscillation.png`/`.svg`.
