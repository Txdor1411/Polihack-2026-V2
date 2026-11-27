# Technical brief

The owner will provide the RL specifications. These fields remain open; a library installation is not a design decision.

| Field | Decision |
|---|---|
| Core flight task and numerical success criterion | Pending |
| Simulator and physics update interval | Pending |
| Observation vector, ordering, units, frames | Pending |
| Action vector, limits, units, update rate | Pending |
| Control handled by the NN versus flight controller | Pending |
| Real sensor source for every observation | Pending |
| Reward and termination conditions | Pending |
| Reset distribution and evaluation conditions | Pending |
| Algorithm and network | Pending |
| Browser simulation/inference route | Pending |
| Physical command and failsafe interface | Pending |

Before training, validate a conventional baseline and inspect the environment's units, resets, and control response. Before browser or physical deployment, compare preprocessing and action scaling and then validate closed-loop behavior in the target environment.
