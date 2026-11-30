# First drone experiment

This is the earlier manual-controls exercise. The lab now opens with automatic position holding and push buttons; use [the current hover lab guide](hover-lab.md). The old pitch script remains as learning material, but the active lab UI disables it to avoid competing controllers.

Open `Assets/HoverSchool/Scenes/F450PhysicsLab.unity` after it has been generated, or use **Hover School → Physics Lab → Create or open F450 lab**. Your existing `TrainEnv` scene is separate.

1. Press **Play**, then select the **Game** tab. With motors off, the model falls to the ground.
2. Click **Balanced start**. This resets position/velocity and pre-spins all four motors to the estimated weight-balancing force. It is a controlled initial condition, not a flight stabilizer.
3. Increase **All motors** slightly, from about 49% to 55%. Observe upward acceleration.
4. Click **Balanced start** again. Predict what increasing **Front left** alone will do, then try it. Observe tilt and yaw.
5. Stop **Play** when finished. Play-mode slider changes are temporary.

The manual sliders are normalized commands from 0 to 1. About 49% balances this estimated model; the real drone may require a different command. Matching lift to weight gives zero vertical acceleration only while level and still does not cancel an existing vertical velocity.

Air resistance now includes a speed-squared term and follows the aircraft's orientation. The Game panel shows airspeed. With the provisional default parameters, holding full thrust while level approaches about 18.8 m/s upward; that is a simulation equilibrium, not a measured real-drone speed. Stop Play and allow compilation before testing this update.

## What to read together

Start with `Assets/HoverSchool/Scripts/F450Physics.cs`:

```csharp
body.AddForceAtPosition(worldUp * thrust[i], worldMount, ForceMode.Force);
```

Each motor pushes upward relative to the aircraft at its own location. Unity uses the offset from the centre of mass to calculate the turning effect. Tilting the aircraft tilts the force as well.

Then inspect `ThrustAtCommand`: the motor command is converted to newtons before the force reaches Unity. The curve's provenance and all assumed parameters are documented in [the hardware estimate](../hardware/f450-estimate.md).

## Left for us to implement together

- Understand force, torque and coordinate frames using the manual experiment.
- Replace estimated mass, geometry and motor response with measurements.
- Write a conventional attitude/altitude controller and evaluate its behavior.
- Choose the flight-control boundary: motor commands versus commands to the real controller.
- Define observations, actions, reward, reset rules and independent success metrics.
- Implement the ML-Agents flight agent, then train a small policy.

There is no quadcopter RL agent or automatic training in this scene. The previous sphere diagnostic remains separate.

## Verified on November 30, 2026

The scene and prefab were generated in a temporary project copy with Unity 6000.6.11f1, then copied into the development project with matching asset GUIDs. The model's rendered preview was inspected. Seven isolated Unity physics checks passed: free fall, weight balance, full-thrust acceleration, symmetric torque cancellation, left/right motor torque directions, and first-order motor lag. Repeat them with **Hover School → Physics Lab → Run physics checks** outside Play mode.

These checks validate the code against the chosen equations. The actual aircraft mass, thrust curve, inertia and response have not been measured, and no real flight was performed.

After the reported 100 m/s manual flight, the air-resistance update passed **16 checks** in the isolated Unity project: the original seven plus still-air behavior, speed-squared scaling, dissipation, orientation, wind-relative motion, a 100 m/s coast, terminal climb/fall, and drag defaults on the existing prefab. The measured simulated equilibria were 18.80 m/s upward at level full thrust and 11.87 m/s downward with motors off.
