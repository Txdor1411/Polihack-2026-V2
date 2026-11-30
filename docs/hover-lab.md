# Hover and push lab

Open F450PhysicsLab and press Play. The lab automatically starts a conventional position-hold controller at a two-metre hover point. No Inspector mode switches are required.

- **Forward / Back / Left / Right / Up / Down:** apply a real force at the body's centre of mass for 0.20 seconds. Adjust strength from 1 to 10 N. The target remains fixed, so the drone should return to the cyan ring.
- **Reset hover:** reset to the starting position and yaw, clear motion, pre-spin motors and resume hovering.
- **Hover here:** capture the current location as a new target without clearing position, velocity or angular velocity.
- **Motors off:** stop motor commands and cancel a pending push. Reset hover restores the demonstration.

The panel reports position error, total speed, current/target height, and HOLDING POSITION / PUSHING / RECOVERING / MOTORS OFF. The camera includes both the aircraft and its target so displacement remains visible.

## How it works

`HoverController.cs` uses position error and linear velocity to request horizontal and vertical acceleration. Desired acceleration and gravity determine attitude and collective thrust. Quaternion attitude feedback and angular-rate damping control pitch, roll and yaw. Vertical thrust compensates for tilt. A constrained four-motor mixer prioritizes tilt control over yaw while keeping motor forces within their limits; the existing nonlinear motor curve and 0.08-second motor response remain active.

During ordinary control, recovery happens through motor forces only. Position and velocity are explicitly reset only by Reset hover. The earlier `PitchController.cs` exercise is preserved, but the lab disables it to prevent competing motor commands. `F450LabUI` attaches the hover controller at runtime so the existing scene works without manual component setup.

This is a conventional baseline for the RL project, not a trained policy. Aircraft mass, inertia, drag and thrust remain estimates. Push recovery in this simulation is not a real-flight calibration or guarantee of recovery from arbitrary disturbances. Persistent wind/force rejection and actuator failures are not validated here.

## Verified November 30, 2026

All **51** isolated Unity checks passed: 16 physics, 11 legacy pitch/speed, and 24 full-hover checks. Hover cases include hands-off stability, 5 N and 10 N pushes in all six directions, angular impulses about all three axes, a diagonal push with yaw changed 90 degrees, repeated pushes, three-axis initial motion with drag disabled, capture of a new hover point, exclusive motor ownership, motors off, and reset.

With the maximum 10 N / 0.20 s horizontal pushes, peak displacement was about 1.29 m and final position error after ten simulated seconds was below 0.002 m. The maximum downward push reached about 1.32 m height before returning to the 2 m target. The tests check finite, bounded motor commands throughout. Reports are in ignored `artifacts/hardware/hover-checks.txt`, `controller-checks.txt`, and `physics-checks.txt`.

The actual Unity Game view was also inspected: hover started automatically, the previous pitch controller was disabled, the push UI was visible, a sideways push returned to the marker, and a downward push triggered altitude recovery. No training or physical-drone commands were run.

Repeat automated checks outside Play through **Hover School → Physics Lab → Run hover recovery checks**. They run in isolated preview scenes and leave the current scene unchanged.
