"""Where the app keeps its few small files, and how it writes them safely."""

import json
import os
from pathlib import Path
from typing import Any


def app_folder() -> Path:
    """The user's own app-data folder. Nothing in it is ever uploaded."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "WaveControl"


def write_json(path: Path, content: Any) -> None:
    """Write a new file first and then swap, so that a crash cannot leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(json.dumps(content, indent=1), encoding="utf-8")
    new.replace(path)


def read_json(path: Path) -> tuple[Any, bool]:
    """The content and whether the file was damaged. A damaged file is kept beside the new one."""
    try:
        return json.loads(path.read_text(encoding="utf-8")), False
    except FileNotFoundError:
        return None, False
    except (OSError, ValueError):
        try:
            path.replace(path.with_suffix(".damaged"))
        except OSError:
            pass  # It cannot be moved, so it is replaced the next time something is saved.
        return None, True
