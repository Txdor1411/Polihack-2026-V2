# Play with the trained drone

To use the original evaluated **Hover V1 model at 150,095 steps**, stop Play and
select **Hover School > Play original hover (150k)**, then press Play. This explicitly
loads `F450Hover` with 16 observations and all recovery-version flags disabled.
The general **Play trained drone** menu still selects the most recently exported
model, which can be a recovery experiment. Check the panel for **Hover V1 / 150095 steps**.

1. Open this repository's `unity/HoverSchool` project in Unity.
2. Select **Hover School > Play trained drone**. The menu imports the most recently
   saved numbered F450 ONNX checkpoint and opens a local playground scene.
3. Press **Play**, then click inside the **Game** view. Use its buttons or the keys below.

| Control | Action |
|---|---|
| W / S | Forward / back push |
| A / D | Left / right push |
| E / Q | Up / down push |
| R | Reset the flight and cancel pending pushes |
| T | Start an airborne recovery trial with a random full orientation |
| Space | Pause / resume |
| Strength slider | Set push strength from 1 to 10 N |
| Motors off | Stop the motors until Reset |

Each press applies force at the centre of mass for **0.20 simulated seconds**.
Release and press a key again for another push. Directions use the initial
aircraft heading; the target remains fixed. A new push replaces any remaining
push rather than stacking forces. Reset uses the same small randomized starts
as the training task, clears motion and pre-spins the motors.

Start at **1 N**, wait for the drone to settle, and try each direction. Then raise
the force. The panel shows target distance, speed, height, heading error, yaw spin, elapsed flight time,
peak error since the last push and recovery time. Recovery means staying within
15 cm of the target at or below 0.10 m/s for half a second; the displayed time
includes the push and that settling interval.
For Recovery V2/V3/V4, settling additionally requires heading within 5 degrees, total
angular speed at or below 0.10 rad/s, and upright alignment above 0.98.

This mode uses **Inference Only**, the exported checkpoint, CPU inference and
deterministic actions. It runs without a Python trainer or PPO updates. The
conventional PID-style controller is disabled. The original training and PID lab
scenes retain their own behavior.

Flights continue without a time limit. **Distance, altitude and tilt cutoffs are
disabled in the playground** for both model versions. Ground collisions remain
physical; the camera follows wider excursions. Press Reset whenever needed.
The random recovery button places the drone 6–10 m above the target with a random
full orientation, horizontal offset and initial motion, then times its recovery.
Strong pushes and inverted starts are outside the first model's training conditions.

The 150,095-step Hover V1 model has no desired-heading observation and was trained
on short, gentle starts. Removing the cutoffs does not teach its saved weights new
skills. The [V2 experiment](recovery-v2.md) later developed ground spinning.
[Recovery V3](recovery-v3-evaluation.md) reduced spinning but developed vertical
oscillation and never advanced to recovery lessons. [V4](recovery-v4.md) is prepared
with revised braking and measured curriculum gates; its learned behavior still
needs evaluation after the owner trains it. Recovery from every position
is not guaranteed; some states lack enough altitude or thrust to recover.

The generated scene and imported model live in
`Assets/HoverSchool/LocalPlayground/`, which is ignored by Git. Run the menu again
after a later training session to import its latest saved model. The importer
recognizes Hover V1 and Recovery V2/V3/V4 and selects the matching observation
contract. Check the version and step labels in the panel. Keep the results/checkpoints
in local `artifacts`, as before.

## First verification

On December 1, the 150,095-step model imported successfully and performed live
ONNX inference in Unity. The panel displayed steady near-target hover; push
commands and an outside-target-area failure were observed during interactive
testing, followed by reset. Repeated approximately 5.6 N pushes could cause
failure under the original cutoff rules. Those cutoffs were removed later on
December 1. These observations are not a controlled six-direction recovery benchmark.

The separate [100-episode evaluation](hover-evaluation.md) used sampled actions
in the original still-air task. It should not be read as a guarantee of push
recovery or long-duration deterministic inference.
