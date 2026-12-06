# Recovery V4 — hover, braking and recovery

Prepared December 1, 2026. **The owner starts training manually.** This is a new
task and fresh model, not an update to the saved V3 weights. Learned hover and
recovery must be evaluated after training; passing setup checks does not prove them.

## Start the next run

1. Stop Play in Unity when ready.
2. Select **Hover School > Recovery training > Open V4 hover and recovery**.
3. Double-click **Train-Recovery-In-Unity.cmd** in the repository root.
4. Wait for **Listening**, then press Play.
5. Watch the lesson and skill-pass panel as well as the flight. Stop with Ctrl+C
   in the trainer terminal, wait for the save, then stop Play.

The new scene is `Assets/HoverSchool/Scenes/DroneRecoveryV4Training.unity`.
The behavior is `F450RecoveryV4`, with run prefix `f450-recovery-v4-`.
The launcher resumes only this version; all V1/V2/V3 runs remain available.
The first launch starts fresh because V4 changes observations and action meaning.
For standalone training, close the project in Unity and run
**Start-Recovery-Training.cmd**.

Inspect without starting anything:

```powershell
.\scripts\train-hover.ps1 -Task RecoveryV4 -InEditor -DryRun
# Check launch prerequisites without building or starting training:
.\scripts\train-hover.ps1 -Task RecoveryV4 -InEditor -CheckReady
```

If the standalone launcher reports that the project is already open, use
**Train-Recovery-In-Unity.cmd** for the open Editor. **Start-Recovery-Training.cmd**
builds a separate player and requires this Unity project to be closed. The launcher
checks the actual project lock before trying to build; a leftover unlocked file
does not block it. Do not delete the lock file while Unity is running.

Use the project wrapper, not raw `mlagents-learn`: V4 requires its measured-skill
curriculum and conservative actor initialization. The simulator checks a wrapper
handshake so raw training cannot silently substitute reward-based progression.

## Changes aimed at the measured V3 failure

V3's [40-trial evaluation](recovery-v3-evaluation.md) found persistent vertical
oscillation and no curriculum advancement. V4 addresses specific task weaknesses:

- Penalize velocity error continuously. The reference approach velocity is
  `clamp_magnitude(1.2 * position_error, 2 m/s)`; it decreases near the target.
  Additional near-target speed and vertical-speed costs encourage braking.
  This reference is used only to calculate reward: no PID commands are applied.
- Remove the three integral-error observations, which abruptly reset during fast
  motion or large error. Add the four actual motor thrust states instead so the
  policy can observe the simulated 80 ms motor response.
- Request thrust directly and invert the existing thrust curve to obtain throttle.
  Zero action supports weight; -1 switches a motor off; +1 requests full thrust.
  Physics, drag, mass, inertia and motor response remain unchanged.
- Penalize abrupt thrust-target changes, retain the uncapped rotation cost, and
  provide upright-alignment reward throughout a full flip. Hover proximity credit
  remains unavailable while inverted. There is no tilt termination.
- Remove V3's distance-progress bonus. Advancement is evaluated independently of
  reward magnitude, rather than lowering the old reward threshold.

The resulting reward rate is:

```text
near = 1 / (1 + (distance / 0.5)^2)
approach = 1 / (1 + (distance / 3)^2)
level = clamp01(upright_dot)
alignment = (clamp(upright_dot, -1, 1) + 1) / 2
desired_velocity = clamp_magnitude(1.2 * position_error, 2)
rate = level^2 * (0.65*near + 0.20*approach) + 0.15*alignment
       - 0.30*|velocity - desired_velocity|^2
       - 0.20*near*|velocity|^2 - 0.25*near*vertical_velocity^2
       - 0.12*angular_speed - 0.10*(1-alignment)
       - 0.05*(1-clamp(heading_dot,-1,1))
       - 0.005*sum((change_in_normalized_thrust_target / 0.04)^2)
```

Rewards accumulate with the 0.02 s physics interval. Thrust-change cost is applied
when a new command changes the target; the intermediate repeated action has zero
change. Ideal quiet hover earns 1/s. Ground contact, low altitude or the 50 m
training reset radius ends an episode with -10. Playground testing keeps distance,
altitude, tilt, contact and time cutoffs disabled, with manual reset available.

## Six lessons with measured advancement

| Lesson | Main training distribution | Duration |
|---|---|---:|
| 1: Quiet hover | Small position/attitude errors, no pushes | 20 s |
| 2: Vertical braking | Altitude offsets up to 0.5 m, vertical speed up to 0.6 m/s | 20 s |
| 3: Small pushes | Small resets, random 0.5–2 N pushes | 30 s |
| 4: Tilt and position | Up to 45° Euler tilt components, 1.5 m offsets, pushes up to 4 N | 30 s |
| 5: Large attitude | Up to 90° Euler tilt components, starts 5–8 m high, pushes up to 8 N | 30 s |
| 6: Full orientation | Uniform random rotation, starts 8–12 m high, velocity/spin perturbations | 30 s |

Later lessons keep a 20% mixture of earlier reset distributions. Pushes last
0.20 s and stop seven seconds before episode end, leaving a quiet assessment
window. Full motor authority is retained in every lesson.

To advance, **at least 32 of the last 40 complete episodes must pass**. A pass
requires surviving the full episode and meeting all criteria over its final five
seconds:

- Position error never exceeds 35 cm.
- At least 80% of samples are within 25 cm and below 0.25 m/s.
- RMS speed is at most 0.20 m/s; altitude peak-to-peak is at most 25 cm.
- Tilt stays within 12°; mean heading error is at most 10°.
- RMS total angular speed is at most 0.35 rad/s.

These are training gates with exploration noise, not the stricter final evaluation
criterion of 15 cm and 0.10 m/s. Crashes, incomplete episodes and resets cannot
pass. The trainer derives metrics from unnormalized environment observations across
trajectory fragments; PPO still trains on the task reward above.

The HUD shows the actual lesson, recent pass percentage, and trial count. The
terminal/HUD flags a lesson with 200,000 decisions without advancement, repeating
the terminal warning at 50,000-decision intervals. It does not force advancement
or declare recovery learned when the step budget ends. Resume restores the saved
lesson through ML-Agents' training status; the assessment window and stall timer
restart so fresh evidence is required.

## Contract and optimization

The 23 observations are body-frame target displacement /5 (3), velocity /5 (3),
world up (3), angular velocity /10 (3), previous throttle commands (4), desired
heading (3), and actual thrust /maximum thrust (4). Four continuous outputs control
FL, FR, BR, BL independently. PID remains disabled.

The network remains three 128-unit layers with observation normalization. Fresh
actors have zero means and raw Gaussian standard deviation 0.15 (approximately
0.05 after ML-Agents' action scaling). Checkpoint loading overrides initialization.
PPO uses learning rate 0.00015, clip 0.15, batch 256, buffer 4096, three epochs,
gamma 0.995, horizon 256 and a three-million-decision budget. Learning rate, clip
and entropy coefficient remain constant so later lessons retain update capacity.
The budget is a cap, not evidence that all lessons were completed.

## Validation and evidence

The Python curriculum regression rejects all ten recorded V3 oscillatory hover
trials. It checks every lesson transition, crash/partial-episode rejection,
trajectory fragmentation, reward independence, restored lesson state and stall
warnings. Unity checks exercise thrust mapping, braking reward, inversion shaping,
all reset distributions and legacy contact rules. The recorded V3 trajectory is
also scored by the actual C# reward implementation.

The bridge check uses fixed motor commands and constructs a fresh policy without
registering an optimizer. It checks the 23/4 contract, initialization, all six
reset stages and real ground-contact termination. It does not train a policy.

```powershell
uv run --project training/unity --locked python training/unity/check_recovery_v4.py `
  --env artifacts/unity/build/DroneRecoveryV4Training.exe `
  --output artifacts/unity/recovery-v4-validation/bridge-repeat.json
```

Local validation reports, the isolated build log and preservation hashes are under
`artifacts/unity/recovery-v4-validation/`, excluded from Git. The original 103
training files are checked against their pre-change SHA-256 manifest. The build
uses an isolated source copy so validation does not require controlling the
owner's open Editor or other applications.

Verified during preparation: final Windows player build succeeded; 19 legacy V2,
22 V3 and 29 V4 Unity checks passed. The live bridge completed 144 resets across
all six stages, including ten inverted starts in the final stage, and verified
physical contact termination. The older V3 contact regression also passed with
its frozen checkpoint unchanged. All 103 original training files matched their
hashes; no V4 run directory or checkpoint was created. Targeted Python lint and
format checks passed. No computer-use tools were used.
