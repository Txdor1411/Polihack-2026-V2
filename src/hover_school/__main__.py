"""Check the development environment without claiming a trained flight policy."""

import argparse
import json
import platform
from importlib.metadata import PackageNotFoundError, version


def doctor(require_ml: bool = False) -> int:
    """Report dependencies and exercise the installed numerical libraries."""
    packages = {}
    for name in ("numpy", "gymnasium", "torch", "matplotlib"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None

    report = {
        "project": "Hover School — Reinforcement Learning",
        "python": platform.python_version(),
        "platform": platform.system(),
        "packages": packages,
        "ml_smoke_check": "not installed",
        "flight_policy": "not implemented",
    }
    if all(packages.values()):
        try:
            import gymnasium as gym
            import numpy as np
            import torch

            state = np.zeros(4, dtype=np.float32)
            space = gym.spaces.Box(low=-1.0, high=1.0, shape=(4,), dtype=np.float32)
            result = torch.eye(4) @ torch.from_numpy(state)
            if not space.contains(result.numpy()):
                raise ValueError("Numerical smoke check produced an unexpected result")
            report["ml_smoke_check"] = "passed"
            report["cuda_available"] = torch.cuda.is_available()
        except Exception as error:
            report["ml_smoke_check"] = f"failed: {error}"
            print(json.dumps(report, indent=2))
            return 1

    print(json.dumps(report, indent=2))
    return int(require_ml and not all(packages.values()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Hover School development tools")
    parser.add_argument("command", choices=["doctor"], nargs="?", default="doctor")
    parser.add_argument(
        "--require-ml", action="store_true", help="Fail if ML dependencies are missing"
    )
    args = parser.parse_args()
    return doctor(require_ml=args.require_ml)


if __name__ == "__main__":
    raise SystemExit(main())
