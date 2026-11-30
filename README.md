# Hover School — Reinforcement Learning

**A small flight school for a neural network.**

An in-progress quadcopter project exploring reinforcement learning in simulation, an interactive browser demo, and a custom physical aircraft. The goal is to make the learning visible: compare checkpoints, challenge a policy, and explain the failures that led to improvements.

**Current stage:** Unity + ML-Agents infrastructure with a small connection-check scene, an isolated Python trainer, and the existing web scaffold. No flight policy has been trained, and no sim-to-real result is claimed. The quadcopter's dynamics, observations, actions, and learning design still need to be specified.

The **F450 hover lab** uses the owner's printed-arm geometry and an estimated 0.80 kg aircraft with four thrust points. Press Play to hold a position, then use the push buttons to test recovery in any direction. Start with [the hover lab guide](docs/hover-lab.md). All 51 physics/controller checks pass. The [mass/thrust estimate](hardware/f450-estimate.md) distinguishes published reference data from unmeasured parameters. This conventional baseline is not a trained RL policy.

## Get started

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 24, then run these commands from the repository root:

```sh
uv sync --locked --extra ml
uv run hover-school doctor --require-ml
npm --prefix web ci
npm --prefix web run dev
```

The web scaffold is available at `http://localhost:5173`. It is a starting page, not a flight simulator. The Vite server is bound to the local machine by default.

Open `Hover School Reinforcement Learning.code-workspace` in VS Code. It separates the main Python 3.12 environment from the ML-Agents Python 3.10 environment and includes Unity, trainer, TensorBoard, and web tasks. Press **F5** to run the main Python environment diagnostic.

## Unity + ML-Agents

Install Unity **6000.6.11f1** through Unity Hub. Open `unity/HoverSchool`, or use the **Unity: open project** task. The committed project pins `com.unity.ml-agents` **4.0.3**. The trainer has its own Python **3.10.12** environment and lockfile; do not install it into the root `.venv`.

From the repository root on Windows, close this project's Unity Editor before the command-line build:

```powershell
uv sync --project training/unity --locked
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/unity.ps1 -Action Build
uv run --project training/unity --locked python training/unity/check_connection.py --env artifacts/unity/build/ConnectionCheck.exe
uv run --project training/unity --locked mlagents-learn configs/unity/connection-check.yaml --env=artifacts/unity/build/ConnectionCheck.exe --run-id=connection-001 --results-dir=artifacts/unity/results --no-graphics --torch-device=cpu --seed=42
```

Use a new run ID each time. This scene teaches a sphere to approach a target on one axis to verify the training pipeline. It is **not the quadcopter environment**. See [the Unity setup guide](docs/unity-setup.md) for Editor training, exported models, the integration map, and verification results.

## Development checks

```sh
uv run ruff check .
uv run ruff format --check .
uv run hover-school doctor --require-ml
npm --prefix web run build
```

GitHub Actions runs these checks plus a separate locked ML-Agents trainer import check. It does not build Unity or exercise the Unity/Python bridge; those checks require a licensed Editor and are run locally. Dependency versions are recorded in both Python lockfiles, `web/package-lock.json`, and Unity's `Packages/packages-lock.json`.

## What is included

| Path | Purpose |
|---|---|
| `src/hover_school/` | Installable Python package and environment diagnostic |
| `web/` | Vite + TypeScript starting point for the interactive demo |
| `unity/HoverSchool/` | Unity project, diagnostic agent, scene and build helpers |
| `training/unity/` | Separate Python 3.10 trainer and connection check |
| `configs/unity/` | Small PPO diagnostic configuration; flight config pending |
| `hardware/` | Physical aircraft interface and validation notes |
| `artifacts/` | Local runs and checkpoints, excluded from Git |
| `docs/technical-brief.md` | The open flight observation/action and dynamics contract |
| `docs/roadmap.md` | Milestones and the first implementation tasks |
| `.vscode/` | Editor, task, and debugger configuration |

## Learning environment

The optional `ml` dependency set provides NumPy, Gymnasium, PyTorch, and Matplotlib. PyTorch uses the CPU wheel index on Windows and Linux for a lightweight, consistent starting environment. CUDA training is not configured. Choose and lock a GPU setup once the actual training workload and target machine are known.

The root environment remains useful for analysis and other Python work. Unity supplies the simulation, while `training/unity` runs the compatible ML-Agents trainer. CPU training is configured for the diagnostic. A future GPU environment should be separately locked and verified on its target machine. Flight-specific decisions belong in the [technical brief](docs/technical-brief.md).

## The intended experience

- **Checkpoint time machine:** compare an early policy with later training stages.
- **Gust challenge:** introduce a simulated disturbance and inspect recovery.
- **Failure museum:** show real failed runs, the diagnosis, and what changed.
- **Reality bridge:** map the learned controller to the custom quadcopter and report measured transfer results when available.

The project is being prepared for [Hack Club's Northern Challenge](https://fjording.hackclub.com/hackathon). See the [roadmap](docs/roadmap.md) for scope and [experiment template](docs/experiment-template.md) for recording evidence.
