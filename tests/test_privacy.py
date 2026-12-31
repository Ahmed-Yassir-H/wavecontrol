"""Proves that the hand-tracking library has no usage reporting code."""

import importlib.metadata
import importlib.util
from pathlib import Path

LIBRARY_FILES = {".dll", ".pyd", ".so", ".dylib"}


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
