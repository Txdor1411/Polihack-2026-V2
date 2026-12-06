# F450 hover evaluation — December 1, 2026

The 150,095-decision checkpoint demonstrates learned hover in the initial still-air
simulation task. It has not yet demonstrated disturbance recovery, long-duration
stability, browser deployment or real flight.

## Measured results

Run: `f450-hover-20261201-012636`, checkpoint `F450Hover/checkpoint.pt`.
The other preserved run, `f450-hover-20261201-164703`, is at 29,592 decisions and
was not used for this evaluation.

| Measure | Last 20 training summaries | Frozen-checkpoint evaluation |
|---|---:|---:|
| Mean target distance | 4.42 cm | 3.94 cm |
| Mean speed | 0.0441 m/s | 0.0428 m/s |
| Samples within 15 cm and at or below 0.10 m/s | 98.33% | 97.95% |
| Mean episode return | 13.87 | 13.95 |
| Episodes reaching the time limit | Not counted from summaries | 100 / 100 |
| Early terminations | Not counted from summaries | 0 / 100 |

The maximum observed distance during evaluation was 18.05 cm; maximum tilt was
7.77 degrees. Averages therefore do not mean the drone always stayed inside the
tight-hover region. Training-summary averages are unweighted across the last 20
summary windows; evaluation averages are weighted by observation sample count.

The training curves show continuing improvements in speed and position near
150k decisions. This is evidence of progress, not proof of convergence or of the
optimal training duration. Physical metrics are available only from approximately
92k decisions onward; avoid comparing raw rewards across undocumented reward changes.

## Method and evidence

- Built `DroneTraining.unity` using **Hover School > Build Drone Training (Windows)**
  in the existing Unity project.
- Used the pinned Python 3.10 / ML-Agents 1.1.0 / PyTorch CPU environment.
- Loaded actor weights strictly, including saved observation normalization, with
  no optimizer or normalization updates. Verified that all loaded actor tensors
  and the checkpoint file remained unchanged.
- Ran 25 episodes for each fresh seed: 1001, 1002, 1003 and 1004. The recorded
  training configuration uses seed 42.
- Used sampled actions, matching the training policy mode, including ML-Agents'
  standard continuous-action clipping/scaling. This does not separately validate
  deterministic-mean actions or Unity's exported ONNX inference path.
- Used the original approximately 15-second episodes, resets within 0.15 m and
  up to 5 degrees of pitch/roll, zero initial velocity and still air.
- Ran the standalone player without graphics at 20x simulation time. Physics
  timing and the 16-observation / four-action contract were unchanged.
- Recorded physical metrics from decision observations (approximately 25 Hz),
  excluding the initial reset observation. A time-limit interruption counted as
  survival; all other terminal events counted as failures.

Local evidence is under `artifacts/unity/evaluation/` (excluded from Git):
`hover-150095-sampled.json` contains all 100 episode records;
`training-scalars.json` contains the training telemetry;
`training-progress.png` plots the physical metrics;
`training-files-sha256.json` records hashes of all 25 preserved training files.

To repeat with a **new output filename**, after building the dedicated player:

```powershell
uv run --project training/unity --locked python training/unity/evaluate_hover.py --env artifacts/unity/build/DroneTraining.exe --checkpoint artifacts/unity/results/f450-hover-20261201-012636/F450Hover/checkpoint.pt --config artifacts/unity/results/f450-hover-20261201-012636/configuration.yaml --output artifacts/unity/evaluation/hover-150095-repeat.json
```

Add `--deterministic` for a separate deterministic-mean policy evaluation.
The evaluator refuses to overwrite an existing report and never writes to the run.
Use the dedicated `DroneTraining` scene: the inspected `TrainEnv` scene has different
Behavior Parameters and no assigned model, so pressing Play there does not replay
this learned policy.

## Next experiment

The [interactive learned-drone playground](play-trained-drone.md) now supports
manual pushes and continuous flight with the exported ONNX policy. Interactive
observations are recorded separately from the benchmark above.

1. Keep this checkpoint as the still-air reference and test longer (60-second)
   episodes to reveal slow drift. Validate deterministic/ONNX inference as well.
2. Measure recovery from repeatable six-direction pushes, then larger starting
   offsets and tilts. Run the same scenarios against the conventional hover
   controller. Record failure rate, peak displacement and time to return inside
   15 cm at or below 0.10 m/s. Define pass thresholds before running the test.
3. Use those failures to choose the next training curriculum. Gradually introduce
   disturbances and broader resets; later vary mass, thrust, motor response,
   sensor noise and delay within justified ranges. More steps on the original
   easy task alone do not measure robustness.

The custom physical quadcopter remains the objective. Its estimated physics and
the physical command/sensor interface still need measurement and validation before
any real-flight claim.
