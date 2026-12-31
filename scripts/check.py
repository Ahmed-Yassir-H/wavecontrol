"""Runs every check at the same time. Usage: uv run python scripts/check.py"""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def python(*args: str) -> list[str]:
    return [sys.executable, "-m", *args]


SCREENS = ("tests/test_app.py", "tests/test_background.py", "tests/test_main_window.py")

CHECKS = {
    "Package list is current": ["uv", "lock", "--check"],
    "Lint": python("ruff", "check", "."),
    "Format": python("ruff", "format", "--check", "."),
    "Types": python("mypy"),
    "Personal data": [sys.executable, "scripts/check_private.py"],
    # Run beside the other tests to save time.
    "Privacy tests": python("pytest", "-q", "tests/test_privacy.py"),
    "Screen tests": python("pytest", "-q", *SCREENS),
    "Other tests": python(
        "pytest", "-q", *(f"--ignore={path}" for path in ("tests/test_privacy.py", *SCREENS))
    ),
}


def run(name: str) -> bool:
    start = time.monotonic()
    result = subprocess.run(CHECKS[name], cwd=ROOT, capture_output=True, check=False)
    passed = result.returncode == 0
    lines = [f"{'PASS' if passed else 'FAIL'}  {name} ({time.monotonic() - start:.1f}s)"]
    if not passed or name.endswith("tests"):
        lines.append((result.stdout + result.stderr).decode("utf-8", errors="replace").strip())
    # Some Windows consoles cannot show every symbol that the tools print.
    encoding = sys.stdout.encoding or "utf-8"
    print("\n".join(lines).encode(encoding, errors="replace").decode(encoding), flush=True)
    return passed


def main() -> int:
    with ThreadPoolExecutor(4) as pool:
        return 0 if all(list(pool.map(run, CHECKS))) else 1


if __name__ == "__main__":
    raise SystemExit(main())
