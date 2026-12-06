# Hover School — Reinforcement Learning

This repository contains the implementation scaffold for an RL quadcopter project.

- Read `README.md`, `docs/technical-brief.md`, and `docs/roadmap.md` before implementation.
- Unity with ML-Agents is the approved simulation/training route. The flight observation/action contract, dynamics, algorithm and network still await the owner's technical details. The ConnectionCheck task uses PPO only to verify infrastructure.
- Distinguish working code, planned behavior, and measured results. Never fabricate training, checkpoints, flight data, or personal work hours.
- Preserve the custom physical quadcopter as part of the project objective.
- Use `uv` and the committed lockfile for Python; use `npm ci` in `web` for JavaScript dependencies.
- Run checks appropriate to a change. Do not add tests that only mirror scaffold code.
- Keep secrets, local environment directories, large datasets, recordings, and model checkpoints out of Git.
- The Obsidian planning vault is maintained separately. Do not publish private notebook contents or machine-specific paths by copying them into this repository.
- Keep public demo infrastructure separate from physical drone control.
- The owner wants to learn step by step. The November 30 request authorizes a physical model and manual experiment; leave stabilization, flight observations/rewards and flight-agent training for guided work with the owner. Do not automatically start another training run.
- Later on November 30, the owner explicitly requested direct implementation of a full hover controller and a push-force UI. That conventional baseline is now implemented; see docs/hover-lab.md. The owner's latest explicit request takes precedence over the earlier incremental lesson scope. RL architecture and training still require guided work, not automatic training runs.
- Latest November 30 instruction supersedes the earlier lesson-only restriction: the owner explicitly asked the assistant to "implement everything and just start training" and wants to watch it live. Complete the simulation flight agent, training setup and validation directly, then start a real visible training run. Keep the conventional hover baseline separate, record the actual configuration/results, and do not claim learned hover or real-flight success before it is demonstrated.
- December 1 superseding instruction: prepare the separate Recovery V2 task for yaw hold, reduced drift and broad attitude recovery, but **do not start training**; the owner will start it. Preserve both V1 runs. Playground distance/altitude/tilt cutoffs are removed; physical collisions remain. See docs/recovery-v2.md for the new contract, validation and manual launch steps.
- Later December 1: the owner ran V2 and stopped at 501,673 steps after rapid ground spinning was diagnosed. Prepare the corrected V3 reward/contact setup and next run; **the owner starts training manually**. Preserve all V1/V2 checkpoints. Use docs/recovery-v3.md and the V3 launchers; do not silently resume V2 or claim learned V3 success from contract checks.
- Latest December 1: after V3 reached 1,000,148 steps, a 40-trial evaluation found vertical oscillation and no curriculum advancement. Prepare and validate V4, preserving all V1/V2/V3 checkpoints; **the owner starts training manually**. Use docs/recovery-v4.md and V4 launchers. Do not claim learned recovery from setup checks. The owner requests command-line/code work without computer use or control of app windows.
