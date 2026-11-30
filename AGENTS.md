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
