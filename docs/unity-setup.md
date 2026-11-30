# Unity and ML-Agents setup

Unity owns the simulation, observations, rewards and episode resets. The separate Python process owns neural-network training. The repository's existing Vite site and main Python tools remain alongside them.

```mermaid
flowchart LR
    Unity[Unity environment] -->|observations and rewards| Trainer[ML-Agents / Python 3.10]
    Trainer -->|actions| Unity
    Trainer --> ONNX[ONNX policy]
    ONNX -. planned .-> Web[Unity Web build inside Vite]
    ONNX -. separate validation .-> Real[Physical aircraft adapter]
```

## Pinned stack

| Component | Version / location |
|---|---|
| Unity Editor | 6000.6.11f1, recorded in `unity/HoverSchool/ProjectSettings/ProjectVersion.txt` |
| Unity ML-Agents package | 4.0.3 |
| Inference Engine | 2.6.1, resolved by Unity's package lockfile |
| Trainer Python | Exactly 3.10.12, managed by uv |
| `mlagents` / `mlagents-envs` | 1.1.0 / 1.1.0 |
| PyTorch | 2.5.1, CPU wheels on Windows/Linux |
| NumPy / protobuf | 1.23.5 / 3.20.3 |
| Trainer environment | `training/unity/.venv` |
| Trainer dependency lock | `training/unity/uv.lock` |

The published trainer needs older Python/NumPy versions than the root project. PyTorch is pinned within Unity's documented compatibility range to keep ONNX export reproducible. Setuptools stays below 81 because this trainer imports `pkg_resources`. Do not merge the two environments. See [Unity's installation guide](https://github.com/Unity-Technologies/ml-agents/blob/develop/com.unity.ml-agents/Documentation~/Installation.md) and [published trainer metadata](https://pypi.org/project/mlagents/1.1.0/).

## Open and build

Install the matching Editor with Windows Build Support in Unity Hub. Add `unity/HoverSchool` as a project. Open `Assets/HoverSchool/Scenes/ConnectionCheck.unity`, or use **Hover School → Open Connection Check**. The package manager restores the committed dependencies.

From the repository root:

```powershell
uv sync --project training/unity --locked
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/unity.ps1 -Action Open
```

VS Code's workspace has a second folder, **ML-Agents trainer (Python 3.10)**, with its own interpreter setting. Task commands explicitly select the appropriate environment. The Unity extension and Visual Studio Editor package support C# editing; Unity generates the ignored solution/project files. [VS Code's Unity guide](https://code.visualstudio.com/docs/other/unity)

For a native training player, close the Editor for this project, then run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/unity.ps1 -Action Build
```

The script discovers the Editor from the pinned version. For a custom installation, pass `-EditorPath` or set `UNITY_EDITOR`. Builds go to `artifacts/unity/build/ConnectionCheck.exe`, logs to `artifacts/unity/build.log`. When the Editor is already open, use **Hover School → Build Connection Check (Windows)** instead of opening a second Editor process.

## Check the actual connection

```powershell
uv run --project training/unity --locked python training/unity/check_connection.py --env artifacts/unity/build/ConnectionCheck.exe --output artifacts/unity/connection-check.json
```

This launches a headless Unity player, verifies the behavior/observation/action contract, sends actions through the low-level API, checks finite values, and requires episode completion. It uses a hand-written proportional action; passing it does not demonstrate learned control. It closes the player when finished.

## Short PPO run and export

```powershell
uv run --project training/unity --locked mlagents-learn configs/unity/connection-check.yaml --env=artifacts/unity/build/ConnectionCheck.exe --run-id=connection-001 --results-dir=artifacts/unity/results --no-graphics --torch-device=cpu --seed=42
```

Choose a new run ID for a new experiment. Use `--resume` only to continue that run, preserving its configuration and compatible scene. A finished run contains checkpoints, TensorBoard data, and `ConnectionCheck.onnx` in its run directory. The 512-step diagnostic is intentionally short; its reward is not a flight score or evidence of convergence.

To train through the Editor, omit `--env` and `--no-graphics`, start the trainer, then press **Play** in the connection-check scene. Keep Behavior Type at **Default**. Without a trainer or model, the scene uses its clearly documented proportional heuristic.

```powershell
uv run --project training/unity --locked tensorboard --logdir artifacts/unity/results --host 127.0.0.1
```

TensorBoard runs locally at `http://127.0.0.1:6006`. Stop trainer/TensorBoard terminals with Ctrl+C. See [ML-Agents training instructions](https://unity-technologies.github.io/ml-agents/Training-ML-Agents/) for the CLI.

## Diagnostic contract

The scene is a sphere moving along a line toward a target, with no aircraft dynamics. Observations are `[x / 4, target_x / 4]`. One continuous action in `[-1, 1]` moves the sphere by at most 0.2 Unity units per decision; x is clamped to `[-4, 4]`. The reward is `-0.01 * abs(normalized_error)` per step, plus 1 when error falls below 0.05. Episodes end at the target or after 64 steps. PPO uses two 32-unit layers for this diagnostic only.

The flight task will need its own agent, dynamics, observations, action mapping, evaluation and configuration. Existing `src/hover_school` tools can later consume telemetry and evaluate exported flight policies. This diagnostic does not command hardware.

## Repository and deployment boundaries

Commit `Assets` and their `.meta` files, `Packages` and `ProjectSettings`. Unity caches, environments, native builds, logs and model output remain ignored. Do not commit `Library` or the two `.venv` directories. The private Obsidian vault stays outside the public repository.

GitHub Actions checks Python/web code and restores/imports the locked trainer on Linux. It does not run a licensed Unity Editor. The native build and Unity/Python connection are local checks.

Web Build Support is not installed on the setup machine yet. Browser inference, Vite embedding, JavaScript controls and physical deployment are separate upcoming work. The proposed browser receives a trained model; Python training stays on a development machine. GPU training is also not configured; benchmark the full environment/trainer pipeline before choosing CUDA settings.
