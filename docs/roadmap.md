# Roadmap

## Ready

- [x] Python package, isolated environment and dependency lockfile.
- [x] ML dependency smoke check.
- [x] TypeScript web scaffold with a reproducible build.
- [x] VS Code run/debug tasks and repository checks.
- [x] Unity project and independently locked ML-Agents trainer environment.
- [x] Conventional full-hover baseline and six-direction push UI, with 51 passing physics/controller checks.

## Next

- [ ] Capture the [technical brief](technical-brief.md).
- [x] Add the initial quadcopter ML-Agents hover environment; see the flight experiment in the technical brief.
- [ ] Install Unity Web Build Support and test the browser inference route.
- [x] Run a small learning experiment and save its configuration/checkpoints (150,095 decisions).
- [x] Evaluate fresh reset seeds separately from training: 100 episodes in the original still-air distribution; [results](hover-evaluation.md).
- [x] Prepare and validate [Recovery V2](recovery-v2.md): heading reference, spin penalties, position memory, 60-second episodes and recovery curriculum; remove playground cutoffs.
- [x] Owner ran V2 to 501,673 steps; a 449,886-step diagnostic found a ground-spin failure, not successful hover.
- [x] Prepare corrected V3 reward, real ground-contact termination and gentler initial motor exploration; preserve previous checkpoints.
- [x] Owner trained V3 to 1,000,148 steps; [40-trial evaluation](recovery-v3-evaluation.md) found persistent vertical oscillation, no sustained settled hover and failed hardest recovery trials. Curriculum remained at lesson 0.
- [x] Prepare and validate [V4](recovery-v4.md): velocity/braking reward, motor-state observations and measured curriculum gates; 70 Unity checks, 144 bridge resets and preservation of 103 training files verified. No training started.
- [ ] Owner trains V4; evaluate learned hover and recovery separately from setup validation.
- [ ] Evaluate longer episodes, larger offsets/tilts and controlled disturbances against the conventional baseline.
- [ ] Connect a real policy to the browser and validate the control loop.
- [ ] Add checkpoint comparison, one intervention, and a short failure explanation.
- [ ] Validate the custom aircraft interface and document the actual physical milestone.

Target an internal submission-ready release on December 5, 2026. Recheck the [official Northern Challenge requirements](https://fjording.hackclub.com/hackathon) before submitting.

Keep one aircraft, one core task, and one meaningful visitor intervention. Defer accounts, multiplayer, a course editor, and a large game world. The physical aircraft remains part of the project even if the software submission is released first.
