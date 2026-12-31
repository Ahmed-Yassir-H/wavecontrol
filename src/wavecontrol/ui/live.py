"""Windows with a live picture in which gestures never do anything real."""

from collections import deque
from collections.abc import Mapping
from dataclasses import replace

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget

from wavecontrol.actions import ActionLog
from wavecontrol.camera import access_is_denied
from wavecontrol.control import Mode
from wavecontrol.engine import Engine, Result, State
from wavecontrol.gestures import Gesture
from wavecontrol.ui.preview import Preview
from wavecontrol.ui.theme import button, fit_to_screen, heading, paragraph
from wavecontrol.ui.words import STATUS, gesture_name

CAMERA_SETTINGS = QUrl("ms-settings:privacy-webcam")


class LiveDialog(QDialog):
    """Turns the camera on if needed, and puts everything back when it closes."""

    def __init__(self, parent: QWidget | None, engine: Engine) -> None:
        super().__init__(parent)
        self._engine = engine
        self.preview = Preview()
        self.permission = button("Open the Windows camera settings")
        self.permission.clicked.connect(lambda: QDesktopServices.openUrl(CAMERA_SETTINGS))
        self.permission.hide()
        self.log = ActionLog()
        self.done_gestures: deque[str] = deque(maxlen=100)
        self._last: Result | None = None
        self._was_on = engine.state is not State.OFF
        self._mode_before = engine.controller.mode
        self._is_open = True

        controller = engine.controller
        controller.instead = self.log  # From here on, nothing real can happen.
        controller.when_done = self.done_gestures.append
        controller.wake = True
        if controller.mode is Mode.OFF:
            controller.mode = Mode.SLIDES
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._look)
        self._timer.start(15)
        self.finished.connect(self._put_back)

    def turn_camera_on(self) -> None:
        self._engine.start()

    def _look(self) -> None:
        result = self._engine.latest
        if result is None:
            self._last = None
            self.preview.show_message(self._engine.error or STATUS[self._engine.state])
            self.permission.setVisible(bool(self._engine.error) and access_is_denied())
            self.on_no_picture()
        elif result is not self._last:
            self._last = result
            self.permission.hide()
            self.preview.show_result(result)
            self.on_result(result)

    def on_result(self, result: Result) -> None:
        """Called for every new picture."""

    def on_no_picture(self) -> None:
        """Called while there is no picture."""

    def _put_back(self) -> None:
        if not self._is_open:
            return
        self._is_open = False
        self._timer.stop()
        controller = self._engine.controller
        if not self._was_on:
            # Stopped before real actions are possible again.
            self._engine.stop()
        # A new setup forgets half-finished holds, so that none of them ends in a real action.
        controller.setup = replace(controller.setup)
        controller.mode = self._mode_before
        controller.when_done = None
        controller.wake = True
        controller.instead = None


class PracticeDialog(LiveDialog):
    """Try every gesture, also the custom ones."""

    def __init__(self, parent: QWidget | None, engine: Engine, custom: Mapping[str, str]) -> None:
        super().__init__(parent, engine)
        self._custom = custom
        self.setWindowTitle("Practice")
        self.gesture = heading("No gesture")
        self.gesture.setAccessibleName("Detected gesture")
        self.would = paragraph()
        close = button("Close")
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(paragraph("Try your gestures. Nothing on your computer changes."))
        layout.addWidget(self.preview, stretch=1)
        layout.addWidget(self.permission)
        layout.addWidget(self.gesture)
        layout.addWidget(self.would)
        layout.addWidget(close)
        fit_to_screen(self, 620, 640)
        self.turn_camera_on()

    def on_result(self, result: Result) -> None:
        status = result.status
        if status.gesture is None:
            text = "No gesture"
        else:
            name = gesture_name(status.gesture, self._custom)
            is_swipe = status.gesture in (Gesture.SWIPE_LEFT, Gesture.SWIPE_RIGHT)
            text = name if is_swipe else f"{name}, {status.confidence:.0%} sure"
        if not status.enabled:
            text = "Gestures are off. Hold a fist to turn them on."
        self.gesture.setText(text)
        self.would.setText("This would do:  " + ("  >  ".join(self.log.lines) or "nothing yet"))
