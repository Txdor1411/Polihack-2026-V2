# Technical brief

Unity with ML-Agents is the owner-approved simulation/training route. The owner will provide the flight specifications below. `ConnectionCheck` is only an infrastructure diagnostic; its observations, action and PPO settings do not specify the quadcopter controller.

| Field | Decision |
|---|---|
| Core flight task and numerical success criterion | Pending |
| Simulator | Unity 6000.6.11f1 + ML-Agents 4.0.3 |
| Initial manual aircraft model | F450, four thrust points, estimated 0.80 kg, 450 mm diagonal, 1045 props; see [assumptions and sources](../hardware/f450-estimate.md) |
| Conventional baseline | Position/altitude hold, pitch/roll/yaw stabilization and bounded force-push tests; [hover lab](hover-lab.md). 51 simulation checks passed; no real-flight calibration |
| Flight physics update interval and decision interval | Pending |
| Observation vector, ordering, units, frames | Pending |
| Action vector, limits, units, update rate | Pending |
| Control handled by the NN versus flight controller | Pending |
| Real sensor source for every observation | Pending |
| Reward and termination conditions | Pending |
| Reset distribution and evaluation conditions | Pending |
| Algorithm and network | Pending |
| Browser simulation/inference route | Proposed Unity Web inference inside Vite; not implemented or validated |
| Physical command and failsafe interface | Pending |

Before training, validate a conventional baseline and inspect the environment's units, resets, and control response. Before browser or physical deployment, compare preprocessing and action scaling and then validate closed-loop behavior in the target environment.

See [Unity setup](unity-setup.md) for the isolated trainer, diagnostic task and repeatable commands.

## First F450 hover experiment

The DroneTraining scene uses the existing F450 rigid body in still air. The policy sees 16 scalars: target displacement divided by 2 m, velocity divided by 3 m/s, world up, angular velocity divided by 6 rad/s (each vector expressed in body coordinates), then the four previous motor commands. There is no yaw target. PPO outputs four independent continuous values in simulation motor order FL, FR, BR, BL. Each adjusts the model's nominal hover throttle by up to 0.18. This is a deliberately bounded first hover task.

Physics runs at approximately 50 Hz and decisions at 25 Hz. Episodes start within 0.15 m of the 2 m target with up to 5 degrees of initial pitch and roll, zero velocities and balanced initial thrust. At each physics step, the reward rate is 0.30 × proximity + 0.65 × proximity × stillness + 0.05 × upright alignment. Proximity is 1 / (1 + (distance / 0.35 m)²) and stillness is 1 / (1 + (speed / 0.15 m/s)²). TensorBoard records speed, target distance and the fraction of samples within 15 cm at or below 0.10 m/s. Compare these physical measures across reward versions. Height below 0.15 m, displacement above 2 m or up-vector alignment below 0.35 ends the episode with a penalty of 1. The time limit is 750 physics steps (about 15 seconds).

Double-click **Start-Hover-Training.cmd** with this project closed in Unity to build the scene and launch a graphical training player. To train inside the Editor, open `unity/HoverSchool` from this repository, open `Assets/HoverSchool/Scenes/DroneTraining.unity`, and leave Play off. Double-click **Train-In-Unity.cmd** in the repository root, or run `.\scripts\train-hover.ps1 -InEditor` from PowerShell. When the trainer reports that it is listening, press Play. Stop training with Ctrl+C in the trainer terminal and wait for the save to finish. The next launch resumes the matching task run with the most recently written numbered checkpoint in the selected results directory (step number breaks timestamp ties). To select a specific run, pass -RunId to scripts/train-hover.ps1. Use -ResultsDir for checkpoints stored in another project copy, or -NewRun to explicitly start from scratch.

The HUD shows the trainer's actual decision steps, completed PPO updates, current or last epoch within an update, and the episode number. Each update makes three passes through its rollout. The flight panel displays speed, altitude, distance from target, step reward, cumulative episode return and the most recent penalty. The charts track speed over ten simulated seconds and return over forty completed episodes; Hide collapses the panel.

The PPO config in `configs/unity/f450-hover.yaml` requests 150,000 decisions at 4x simulation time. The trainer writes summaries every 512 decisions and checkpoints every 10,000. A frozen 150,095-step checkpoint passed the [100-episode still-air evaluation](hover-evaluation.md); this does not establish heading hold or disturbance recovery.

## Recovery V2

The first December 1 revision used a
separate 22-observation behavior, full motor command range, explicit heading and
angular-speed objectives, bounded position-error memory, 60-second episodes and
a four-stage push/attitude curriculum. See the [complete V2 contract, validation
and legacy launch steps](recovery-v2.md). V1 weights and both saved runs are preserved.
The owner trained V2 to 501,673 steps. A frozen 449,886-step diagnostic found rapid
near-ground spinning, so that run is retained as a failed experiment. Playground testing removes
distance, altitude and tilt cutoffs for both versions.

## Corrected Recovery V3

V3 retains the 22 observations, four-motor full-range mapping, 60-second horizon
and recovery reset curriculum. Hover credit now requires upright, slow rotation;
a linear angular-speed penalty continues increasing beyond V2's 0.8 rad/s cap.
Physical collision callbacks from the aircraft's compound colliders detect contact
with marked ground/launch-pad surfaces and end training episodes with a −1 penalty.
The playground keeps manual reset control.

The launcher selects a separate `F450RecoveryV3` behavior and `f450-recovery-v3-*`
run prefix. Fresh actors start with zero action means and raw Gaussian standard
deviation 0.35 through the project trainer wrapper; subsequent checkpoint loading
overrides that initialization. Full motor authority remains available. See
[the V3 guide](recovery-v3.md) for formulas, validation and manual launch steps.
No V3 learning run has been started by the assistant.

## Recovery V4 preparation

The owner's completed V3 policy exhibited vertical oscillation in a 40-trial
evaluation and never advanced beyond lesson 0. [V4](recovery-v4.md) replaces the
integral memory with actual motor thrust states (23 observations), maps outputs
to thrust before applying the existing throttle curve, and rewards velocity
tracking/braking with direct speed costs. Mass, inertia, drag and motor lag stay
unchanged; no conventional controller assists the policy.

Six lessons advance on measured stability in complete episodes, independently of
PPO return. The HUD exposes lesson, pass rate and stalled progression. V4 starts
fresh under its own behavior/run identity; all prior models remain available.
Only setup/bridge validation is authorized here. The owner starts training and
learned hover/recovery must be demonstrated afterward.
