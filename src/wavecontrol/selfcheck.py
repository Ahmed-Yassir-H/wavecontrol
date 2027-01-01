"""Tries the important parts once, without the camera: WaveControl.exe --self-check result.json

The installer script uses this to make sure that the built app really works. It changes nothing
on the computer, and its settings go to a temporary folder.
"""

import json
import tempfile
import time
from pathlib import Path

import numpy as np

from wavecontrol import __version__, low_light
from wavecontrol.actions import ActionLog
from wavecontrol.camera import Image
from wavecontrol.control import Controller
from wavecontrol.custom import EXAMPLES_NEEDED, NUMBER_COUNT, CustomGestures
from wavecontrol.engine import Engine, State
from wavecontrol.throws import shipped_model
from wavecontrol.tracking import MediaPipeTracker


class _GreyCamera:
    def read(self) -> Image:
        time.sleep(0.03)
        return np.full((480, 640, 3), 128, np.uint8)

    def release(self) -> None: ...


def _actions_can_load() -> bool:
    """Loads the parts for volume and keys, without using them."""
    from wavecontrol.desktop import DesktopActions
    from wavecontrol.windows import WindowsSystem

    DesktopActions(WindowsSystem())
    return True


def self_check(target: Path) -> bool:
    """Writes what was found, and says whether everything works."""
    from PySide6.QtWidgets import QSystemTrayIcon

    from wavecontrol.ui.main_window import MainWindow

    result: dict[str, object] = {"version": __version__}
    try:
        result["trees"] = len(shipped_model().trees)
        with tempfile.TemporaryDirectory() as folder:
            gestures = CustomGestures(Path(folder) / "gestures.json")
            example = tuple(float(number % 7) / 7 for number in range(NUMBER_COUNT))
            gestures.add("Example", [example] * EXAMPLES_NEEDED)
            result["learned"] = gestures.recogniser.recognise(example)[0] == "custom-1"
        log = ActionLog()
        engine = Engine(_GreyCamera, MediaPipeTracker, Controller(log))
        window = MainWindow(engine, log)
        window.grab()
        engine.start()
        end = time.monotonic() + 60
        while engine.latest is None and engine.error is None and time.monotonic() < end:
            time.sleep(0.05)
        result["tracking"] = engine.latest is not None
        result["problem"] = engine.error
        result["released"] = engine.stop() and engine.state is State.OFF
        result["tray"] = QSystemTrayIcon.isSystemTrayAvailable()
        result["actions"] = _actions_can_load()
        # Only asks for the list. This does not turn a camera on.
        result["cameras_can_be_listed"] = low_light.list_cameras() is not None
        needed = ("trees", "learned", "tracking", "released", "actions", "cameras_can_be_listed")
        works = all(result[name] for name in needed)
    except Exception as error:
        result["problem"] = f"{type(error).__name__}: {error}"
        works = False
    result["works"] = works
    target.write_text(json.dumps(result), encoding="utf-8")
    return works
