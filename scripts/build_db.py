from pathlib import Path
import sys
import os

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def maybe_reexec_with_venv() -> None:
    if os.environ.get("MOVIELENS_SKIP_REEXEC") == "1":
        return
    if os.name == "nt":
        venv_python = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    else:
        venv_python = REPO_ROOT / ".venv" / "bin" / "python"
    if venv_python.exists() and Path(sys.executable).resolve() != venv_python.resolve():
        env = os.environ.copy()
        env["MOVIELENS_SKIP_REEXEC"] = "1"
        os.execve(str(venv_python), [str(venv_python), __file__, *sys.argv[1:]], env)

from src.build_db import main


if __name__ == "__main__":
    maybe_reexec_with_venv()
    main()
