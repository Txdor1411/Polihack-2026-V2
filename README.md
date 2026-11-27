# Hover School — Reinforcement Learning

**A small flight school for a neural network.**

An in-progress quadcopter project exploring reinforcement learning in simulation, an interactive browser demo, and a custom physical aircraft. The goal is to make the learning visible: compare checkpoints, challenge a policy, and explain the failures that led to improvements.

**Current stage:** development environment and project scaffold. No flight policy has been trained, and no sim-to-real result is claimed. The simulator, observation/action spaces, and learning algorithm are still to be specified.

## Get started

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 24, then run these commands from the repository root:

```sh
uv sync --locked --extra ml
uv run hover-school doctor --require-ml
npm --prefix web ci
npm --prefix web run dev
```

The web scaffold is available at `http://localhost:5173`. It is a starting page, not a flight simulator. The Vite server is bound to the local machine by default.

Open `Hover School Reinforcement Learning.code-workspace` in VS Code. The workspace selects `.venv`, recommends the Python and Ruff extensions, and includes tasks for setup, environment checks, formatting, and the web development server. Press **F5** to run the Python environment diagnostic.

## Development checks

```sh
uv run ruff check .
uv run ruff format --check .
uv run hover-school doctor --require-ml
npm --prefix web run build
```

GitHub Actions runs these checks on pushes and pull requests. Dependency versions are recorded in `uv.lock` and `web/package-lock.json`.

## What is included

| Path | Purpose |
|---|---|
| `src/hover_school/` | Installable Python package and environment diagnostic |
| `web/` | Vite + TypeScript starting point for the interactive demo |
| `configs/` | Future training and evaluation configuration |
| `hardware/` | Physical aircraft interface and validation notes |
| `artifacts/` | Local runs and checkpoints, excluded from Git |
| `docs/technical-brief.md` | The open observation/action and simulator contract |
| `docs/roadmap.md` | Milestones and the first implementation tasks |
| `.vscode/` | Editor, task, and debugger configuration |

## Learning environment

The optional `ml` dependency set provides NumPy, Gymnasium, PyTorch, and Matplotlib. PyTorch uses the CPU wheel index on Windows and Linux for a lightweight, consistent starting environment. CUDA training is not configured. Choose and lock a GPU setup once the actual training workload and target machine are known.

Installing these libraries does not select a reinforcement-learning algorithm or a physics simulator. Those decisions belong in the [technical brief](docs/technical-brief.md).

## The intended experience

- **Checkpoint time machine:** compare an early policy with later training stages.
- **Gust challenge:** introduce a simulated disturbance and inspect recovery.
- **Failure museum:** show real failed runs, the diagnosis, and what changed.
- **Reality bridge:** map the learned controller to the custom quadcopter and report measured transfer results when available.

The project is being prepared for [Hack Club's Northern Challenge](https://fjording.hackclub.com/hackathon). See the [roadmap](docs/roadmap.md) for scope and [experiment template](docs/experiment-template.md) for recording evidence.
