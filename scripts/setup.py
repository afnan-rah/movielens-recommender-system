from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv


REPO_ROOT = Path(__file__).resolve().parents[1]
VENV_DIR = REPO_ROOT / ".venv"


def venv_python_path() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd))
    subprocess.check_call(cmd, cwd=REPO_ROOT)


def ensure_venv(recreate: bool) -> Path:
    if recreate and VENV_DIR.exists():
        print(f"Removing existing venv at {VENV_DIR}")
        import shutil
        shutil.rmtree(VENV_DIR)

    py = venv_python_path()
    if not py.exists():
        print(f"Creating virtual environment at {VENV_DIR}")
        venv.create(VENV_DIR, with_pip=True)
    else:
        print(f"Using existing virtual environment at {VENV_DIR}")
    return py


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap project environment")
    parser.add_argument("--recreate", action="store_true", help="Recreate .venv from scratch")
    parser.add_argument("--no-dev", action="store_true", help="Install runtime deps only")
    parser.add_argument("--build-db", action="store_true", help="Run database build after install")
    parser.add_argument("--run-app", action="store_true", help="Start the app after setup/build")
    args = parser.parse_args()

    py = ensure_venv(recreate=args.recreate)
    dep_spec = ".[dev]" if not args.no_dev else "."

    run([str(py), "-m", "pip", "install", "--upgrade", "pip"])
    run([str(py), "-m", "pip", "install", "-e", dep_spec])

    if args.build_db:
        run([str(py), "scripts/build_db.py"])

    if args.run_app:
        run([str(py), "scripts/run_app.py"])
        return

    print("\nSetup complete.")
    print(f"Next: {py} scripts/build_db.py")
    print(f"Then: {py} scripts/run_app.py")


if __name__ == "__main__":
    main()