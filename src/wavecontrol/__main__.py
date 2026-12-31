"""Starts the app: python -m wavecontrol"""

import sys

from PySide6.QtWidgets import QApplication

from wavecontrol.camera import Webcam
from wavecontrol.engine import Engine
from wavecontrol.tracking import MediaPipeTracker
from wavecontrol.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    # The camera stays off until the user turns it on.
    engine = Engine(Webcam, MediaPipeTracker)
    window = MainWindow(engine)
    window.show()
    try:
        return app.exec()
    finally:
        engine.stop()


if __name__ == "__main__":
    raise SystemExit(main())
