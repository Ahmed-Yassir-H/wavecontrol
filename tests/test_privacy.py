"""Proves that the app saves no pictures and does not use the network."""

import importlib.metadata
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from wavecontrol.model import MODEL_PATH

LIBRARY_FILES = {".dll", ".pyd", ".so", ".dylib"}
ONE_PICTURE = 640 * 480 * 3
needs_model = pytest.mark.skipif(not MODEL_PATH.exists(), reason="run scripts/get_model.py first")


def mediapipe_files() -> list[Path]:
    # Finds the folder without starting the library.
    spec = importlib.util.find_spec("mediapipe")
    assert spec is not None and spec.origin is not None
    folder = Path(spec.origin).parent
    return [path for path in folder.rglob("*") if path.suffix in LIBRARY_FILES]


def test_mediapipe_is_the_version_we_checked() -> None:
    assert importlib.metadata.version("mediapipe") == "0.10.33"


def test_mediapipe_has_no_usage_reporting() -> None:
    files = mediapipe_files()
    assert any("mediapipe" in path.name for path in files), "the library itself was not checked"
    for path in files:
        content = path.read_bytes().lower()
        for word in (b"clearcut", b"play.googleapis.com"):
            assert word not in content, f"{path.name} contains {word.decode()}"


def run_app(folder: Path, *options: str) -> dict[str, Any]:
    script = Path(__file__).with_name("privacy_run.py")
    # -B stops Python from saving its own cache of program code on the first run. That cache
    # holds no pictures, and without it the rule can stay simple: no file may be written at all.
    run = subprocess.run(
        [sys.executable, "-B", str(script), *options],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    line = next(line for line in run.stdout.splitlines() if line.startswith("REPORT "))
    report: dict[str, Any] = json.loads(line.removeprefix("REPORT "))
    print(report)
    return report


@needs_model
def test_running_app_saves_nothing_and_uses_no_network(tmp_path: Path) -> None:
    report = run_app(tmp_path)
    assert report["processed"] >= 10, "too few pictures to prove anything"
    assert report["written"] == []
    assert report["network"] == []
    assert report["connections"] == []
    # The whole program, libraries included, wrote less than a tenth of one picture to disk.
    assert report["disk_bytes"] < ONE_PICTURE / 10
    assert list(tmp_path.iterdir()) == []


@needs_model
def test_a_leak_would_be_noticed(tmp_path: Path) -> None:
    report = run_app(tmp_path, "--leak")
    assert report["written"] == ["leak.txt"]
    assert report["network"] != []
    assert report["connections"] != []
    # The picture is saved by a library outside Python, so only the disk count can see it.
    assert report["disk_bytes"] > ONE_PICTURE / 2
    assert (tmp_path / "leak.png").exists()
