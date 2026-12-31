"""The main window: camera status, mode, live preview, and what the gestures do."""

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from wavecontrol.actions import ActionLog
from wavecontrol.control import Mode, Status
from wavecontrol.desktop import ActionRunner
from wavecontrol.engine import Engine, Result, SpeedMeter, State
from wavecontrol.gestures import Gesture
from wavecontrol.ui.preview import Preview
from wavecontrol.ui.theme import BUTTON_HEIGHT, GREY, RED, button, fit_to_screen
from wavecontrol.ui.words import MODES, STATUS, gesture_name

PRIVACY = "Pictures stay in memory. Nothing is saved or sent."
DARK = "It is quite dark. Turn on a light, or face a window, so your hand is easier to see."
SLOW = "The camera is slow, which makes swipes harder to see. More light usually helps."
STATUS_STYLE = "font-weight: 600; padding: 4px 12px; border-radius: 12px; color: white; "
# How long a swipe stays on screen, in pictures of the timer (15 ms each).
SHOW_SWIPE_FOR = 50


class MainWindow(QMainWindow):
    closed = Signal()
    mode_chosen = Signal()

    def __init__(
        self, engine: Engine, action_log: ActionLog, runner: ActionRunner | None = None
    ) -> None:
        """Without a runner, actions are only written down."""
        super().__init__()
        self._engine = engine
        self._log = action_log
        self._runner = runner
        self._meter = SpeedMeter()
        self._last: Result | None = None
        self._shown_state: State | None = None
        self._shown_mode: Mode | None = None
        self._keep_swipe = 0
        self._custom_names: dict[str, str] = {}
        self.setWindowTitle("WaveControl")

        self.camera_status = QLabel()
        self.camera_status.setAccessibleName("Camera status")
        self.mode = QComboBox()
        self.mode.setAccessibleName("Mode")
        for mode, name in MODES.items():
            self.mode.addItem(name, mode)
        self.mode.setCurrentIndex(self.mode.findData(engine.controller.mode))
        self.mode.currentIndexChanged.connect(self._change_mode)
        self.mode.setMinimumHeight(BUTTON_HEIGHT)
        self.button = button("")
        self.button.clicked.connect(self._switch_camera)
        self.preview = Preview()

        self.gesture = QLabel()
        self.gesture.setAccessibleName("Detected gesture")
        self.gesture.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.hold = QProgressBar()
        self.hold.setAccessibleName("How long the gesture has been held")
        self.hold.setRange(0, 100)
        self.hold.setTextVisible(False)
        self.hold.setFixedWidth(200)
        self.last_actions = QLabel()
        self.last_actions.setAccessibleName("Last actions")
        self.last_actions.setWordWrap(True)
        self.practice = QCheckBox("Practice only: nothing on your computer changes")
        self.practice.setChecked(runner is None or runner.practice)
        self.practice.setEnabled(runner is not None)
        self.practice.toggled.connect(self._change_practice)
        self.settings = button("Settings")
        self.try_gestures = button("Practise")
        self.try_gestures.setToolTip("Try your gestures. Nothing on your computer changes.")
        self.background = button("Keep running in background")
        self.background.setToolTip("Hides this window. The status stays on your screen.")
        self.shortcut = QLabel()
        self.details = QLabel(PRIVACY)
        self.details.setWordWrap(True)

        top = QHBoxLayout()
        top.addWidget(self.camera_status)
        top.addStretch()
        top.addWidget(QLabel("Mode"))
        top.addWidget(self.mode)
        top.addWidget(self.button)
        middle = QHBoxLayout()
        middle.addWidget(self.gesture, stretch=1)
        middle.addWidget(self.hold)
        layout = QVBoxLayout()
        layout.addLayout(top)
        layout.addWidget(self.preview, stretch=1)
        layout.addLayout(middle)
        layout.addWidget(self.last_actions)
        layout.addWidget(self.details)
        bottom = QHBoxLayout()
        bottom.addWidget(self.settings)
        bottom.addWidget(self.try_gestures)
        bottom.addStretch()
        bottom.addWidget(self.background)
        layout.addWidget(self.practice)
        layout.addLayout(bottom)
        layout.addWidget(self.shortcut)
        page = QWidget()
        page.setLayout(layout)
        self.setCentralWidget(page)

        fit_to_screen(self, 760, 720)

        # The window asks for the newest result. A slow window can never build up a queue.
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(15)
        self.refresh()

    def show_custom_names(self, names: dict[str, str]) -> None:
        self._custom_names = names

    def _switch_camera(self) -> None:
        self._engine.switch()
        self.refresh()

    def _change_mode(self) -> None:
        self._engine.set_mode(Mode(self.mode.currentData()))
        self.refresh()
        self.mode_chosen.emit()

    def _change_practice(self, practice: bool) -> None:
        if self._runner:
            self._runner.practice = practice
            self._runner.forget()

    def refresh(self) -> None:
        state, mode = self._engine.state, self._engine.controller.mode
        if state is not self._shown_state or mode is not self._shown_mode:
            self._show_state(state, mode)
        self.last_actions.setText("Last actions:  " + ("  >  ".join(self._log.lines) or "none yet"))
        result = self._engine.latest
        if state is State.ON and result is not None:
            self._keep_swipe = max(0, self._keep_swipe - 1)
            if result is not self._last:
                self._last = result
                self._meter.add(result)
                if self.isVisible():  # Nothing needs drawing while the window is hidden.
                    self.preview.show_result(result)
                    self._show_gesture(result.status)
                    self.details.setText(self._describe(result))
        else:
            self._last = None
            self.gesture.setText("")
            self.hold.setValue(0)
            self.preview.show_message(self._engine.error or STATUS[state])

    def _show_state(self, state: State, mode: Mode) -> None:
        if state is State.STARTING:
            self._meter = SpeedMeter()
        self._shown_state, self._shown_mode = state, mode
        self.mode.blockSignals(True)  # The mode may have been changed in the tray menu.
        self.mode.setCurrentIndex(self.mode.findData(mode))
        self.mode.blockSignals(False)
        self.camera_status.setText(STATUS[state])
        colour = GREY if state is State.OFF else RED
        self.camera_status.setStyleSheet(f"{STATUS_STYLE} background: {colour};")
        self.button.setText("Turn camera on" if state is State.OFF else "Turn camera off")
        self.button.setEnabled(
            state is not State.STOPPING and not (state is State.OFF and mode is Mode.OFF)
        )
        if state is State.OFF:
            self.details.setText(
                "Choose Slides or Music to use gestures." if mode is Mode.OFF else PRIVACY
            )

    def _show_gesture(self, status: Status) -> None:
        is_swipe = status.gesture in (Gesture.SWIPE_LEFT, Gesture.SWIPE_RIGHT)
        if is_swipe:
            self._keep_swipe = SHOW_SWIPE_FOR
        elif self._keep_swipe:
            return  # A swipe is over in an instant, so its name stays for a moment.
        self.hold.setValue(round(status.hold * 100))
        if status.gesture is None:
            text = "No gesture"
        elif is_swipe:
            text = gesture_name(status.gesture, self._custom_names)
        else:
            name = gesture_name(status.gesture, self._custom_names)
            text = f"{name}, {status.confidence:.0%} sure"
        if not status.enabled:
            text = f"Gestures are off. Hold a fist to turn them on.  {text}"
        self.gesture.setText(text)

    def _describe(self, result: Result) -> str:
        count = len(result.hands)
        parts = [{0: "No hand in view", 1: "1 hand"}.get(count, f"{count} hands, using one")]
        speed = self._meter.speed()
        advice = DARK if result.is_dark else ""
        if speed:
            parts.append(f"{speed.frames_per_second:.0f} pictures per second")
            parts.append(f"{speed.delay * 1000:.0f} ms delay")
            if not advice and self._meter.is_slow:
                advice = SLOW
        text = "  |  ".join(parts)
        return f"{text}\n{advice}" if advice else text

    def closeEvent(self, event: QCloseEvent) -> None:
        """Closing the window always releases the camera."""
        self._timer.stop()
        self._engine.stop()
        event.accept()
        self.closed.emit()
