"""Starts the app: python -m wavecontrol"""

import sys

from PySide6.QtWidgets import QApplication

from wavecontrol.camera import Webcam
from wavecontrol.desktop import DesktopActions
from wavecontrol.files import app_folder
from wavecontrol.low_light import list_cameras
from wavecontrol.tracking import MediaPipeTracker
from wavecontrol.ui.app import App, Outside
from wavecontrol.windows import EmergencyShortcut, WindowsSystem


def main() -> int:
    app = QApplication(sys.argv)
    # Hiding the window must not end the app. Closing it does.
    app.setQuitOnLastWindowClosed(False)
    wave = App(
        Outside(
            open_camera=Webcam,
            list_cameras=list_cameras,
            make_tracker=MediaPipeTracker,
            make_actions=lambda: DesktopActions(WindowsSystem()),
            make_shortcut=EmergencyShortcut,
            folder=app_folder(),
        )
    )
    wave.ended.connect(app.quit)
    wave.start()
    try:
        return app.exec()
    finally:
        wave.close()


if __name__ == "__main__":
    raise SystemExit(main())
