"""Check that this computer has what the project needs, and name what is missing."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = 'Activate the virtual environment, then run: pip install -e ".[dev]"'
MODULES = {
    "serial": INSTALL,
    "pytest": INSTALL,
    "coverage": INSTALL,
    "tkinter": "Install Python with Tk. On Debian or Ubuntu: apt install python3-tk",
}
# Live mode is the only part that uses Tk, and it only runs on Windows.
OPTIONAL = set() if sys.platform == "win32" else {"tkinter"}


def find_problems(version=sys.version_info, modules=MODULES, root=ROOT) -> list[str]:
    """Return one line for each missing thing, with how to fix it."""
    problems = []
    if tuple(version[:2]) < (3, 10):
        problems.append("Python 3.10 or newer is needed. Get it from python.org.")
    for name, fix in modules.items():
        if name not in OPTIONAL and importlib.util.find_spec(name) is None:
            problems.append(f"{name} is missing. {fix}")
    if not (root / "constitution" / "VERSION").exists():
        problems.append(
            "The constitution folder is empty. Run: git submodule update --init"
        )
    return problems


def main() -> int:
    """Print the result and return the exit code."""
    problems = find_problems()
    for problem in problems:
        print(f"MISSING  {problem}")
    if not problems:
        print("OK  Everything this project needs is here.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
