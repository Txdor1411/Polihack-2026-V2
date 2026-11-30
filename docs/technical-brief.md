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
