"""Starts the app: python -m wavecontrol"""

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from wavecontrol.camera import Webcam
from wavecontrol.desktop import DesktopActions
from wavecontrol.files import app_folder
from wavecontrol.low_light import list_cameras
from wavecontrol.tracking import MediaPipeTracker
from wavecontrol.ui.app import App, Outside
from wavecontrol.ui.background import make_icon
from wavecontrol.ui.theme import GREY
from wavecontrol.windows import EmergencyShortcut, WindowsSystem


def only_copy(folder: Path) -> QLockFile | None:
    """The lock of the running app, or nothing if another copy has it. A crash does not keep it."""
    lock = QLockFile(str(folder / "running.lock"))
    lock.setStaleLockTime(0)
    return lock if lock.tryLock(100) else None


def main() -> int:
    app = QApplication(sys.argv)
    app.setWindowIcon(make_icon(GREY))
    if len(sys.argv) == 3 and sys.argv[1] == "--self-check":
        from wavecontrol.selfcheck import self_check

        return 0 if self_check(Path(sys.argv[2])) else 1

    # Two copies would fight over the camera and the emergency stop.
    folder = app_folder()
    folder.mkdir(parents=True, exist_ok=True)
    lock = only_copy(folder)
    if lock is None:
        QMessageBox.information(
            None,
            "WaveControl",
            "WaveControl is already running. Look for its icon beside the clock.",
        )
        return 0

    # Hiding the window must not end the app. Closing it does.
    app.setQuitOnLastWindowClosed(False)
    wave = App(
        Outside(
            open_camera=Webcam,
            list_cameras=list_cameras,
            make_tracker=MediaPipeTracker,
            make_actions=lambda: DesktopActions(WindowsSystem()),
            make_shortcut=EmergencyShortcut,
            folder=folder,
        )
    )
    wave.ended.connect(app.quit)
    wave.start()
    try:
        return app.exec()
    finally:
        wave.close()
        lock.unlock()


if __name__ == "__main__":
    raise SystemExit(main())
