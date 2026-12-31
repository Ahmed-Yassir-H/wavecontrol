"""Teach the app a new gesture."""

import time

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from wavecontrol.actions import Action, parse_action
from wavecontrol.control import Mode
from wavecontrol.custom import (
    LONGEST_NAME,
    CustomGesture,
    CustomGestures,
    Examples,
    describe,
    look_alikes,
)
from wavecontrol.engine import Engine, Result
from wavecontrol.settings import MODES_WITH_GESTURES, ONCE
from wavecontrol.ui.live import LiveDialog
from wavecontrol.ui.theme import RED, button, fit_to_screen, notice, paragraph, show_notice
from wavecontrol.ui.words import ACTIONS, GESTURES, MODES

COUNTDOWN = 3.0
NOTHING = "Nothing"


def action_box(name: str) -> QComboBox:
    box = QComboBox()
    box.setAccessibleName(name)
    box.setMinimumHeight(36)
    box.addItem(NOTHING, None)
    for action in ONCE:
        box.addItem(ACTIONS[action], action)
    return box


class RecordDialog(LiveDialog):
    def __init__(self, parent: QWidget | None, engine: Engine, custom: CustomGestures) -> None:
        super().__init__(parent, engine)
        self._custom = custom
        self._examples: Examples | None = None
        self._starts_at = 0.0
        self._aspect = 4 / 3
        self.saved: CustomGesture | None = None
        self.setWindowTitle("New gesture")

        self.name = QLineEdit()
        self.name.setMaxLength(LONGEST_NAME)
        self.name.setMinimumHeight(36)
        self.name.setPlaceholderText("For example: Thumbs up")
        self.name.setAccessibleName("Name of the gesture")
        self.name_problem = notice("Problem with the name")
        self.name.textEdited.connect(lambda: show_notice(self.name_problem, None))
        self.actions_in: dict[Mode, QComboBox] = {
            mode: action_box(f"Action in {MODES[mode]} mode") for mode in MODES_WITH_GESTURES
        }
        self.help = paragraph(
            "Choose a still hand shape and press Record. You show it twice, for about 2 seconds "
            "each time. Move and tilt your hand a little. Only hand-point numbers are saved, "
            "never pictures."
        )
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Recording progress")
        self.progress.setRange(0, 100)
        self.warning = notice("Warning")
        self.record = button("Record")
        self.record.clicked.connect(self._start)
        self.keep = button("Keep it anyway")
        self.keep.clicked.connect(self._keep)
        self.keep.hide()
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)

        form = QFormLayout()
        form.setVerticalSpacing(10)
        form.addRow("&Name", self.name)
        form.addRow("", self.name_problem)
        for mode, box in self.actions_in.items():
            form.addRow(f"In {MODES[mode]} mode", box)
        buttons = QHBoxLayout()
        buttons.addWidget(cancel)
        buttons.addStretch()
        buttons.addWidget(self.keep)
        buttons.addWidget(self.record)
        # Text on the left and the picture on the right, because many screens are not very high.
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(12)
        left.addLayout(form)
        left.addWidget(self.help)
        left.addWidget(self.progress)
        left.addWidget(self.warning)
        left.addStretch()
        right.addWidget(self.preview, stretch=1)
        right.addWidget(self.permission)
        both = QHBoxLayout()
        both.setSpacing(16)
        both.addLayout(left, stretch=1)
        both.addLayout(right, stretch=1)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addLayout(both, stretch=1)
        layout.addLayout(buttons)
        fit_to_screen(self, 940, 560)
        custom.get_ready()
        self.turn_camera_on()

    def _start(self) -> None:
        problem = self._custom.name_problem(self.name.text(), list(GESTURES.values()))
        show_notice(self.name_problem, problem, RED)
        if problem:
            self.name.setFocus()
            return
        show_notice(self.warning, None)
        self.keep.hide()
        self.record.setEnabled(False)
        self.name.setEnabled(False)
        self.progress.setValue(0)
        self._examples = Examples()
        self._starts_at = time.monotonic() + COUNTDOWN

    def on_no_picture(self) -> None:
        if self._examples and self._engine.error:
            self._stop_recording()
            show_notice(self.warning, "Recording stopped, because there is no picture.", RED)

    def on_result(self, result: Result) -> None:
        if self._examples is None or self._examples.done:
            return
        left = self._starts_at - time.monotonic()
        if left > 0:
            self.help.setText(f"Get ready: {left:.0f}")
            return
        height, width = result.picture.shape[:2]
        self._aspect = width / height
        problem = self._examples.offer(result.captured_at, result.hands)
        self.help.setText(problem or "Recording. Move and tilt your hand a little.")
        self.progress.setValue(round(self._examples.progress * 100))
        if self._examples.done:
            self._check()

    def _stop_recording(self) -> None:
        self._examples = None
        self.record.setEnabled(True)
        self.name.setEnabled(True)

    def _check(self) -> None:
        """Warn if the new gesture looks like an old one."""
        if self._examples is None:
            return
        alike = look_alikes(self._examples.hands, self._aspect, self._custom.all, GESTURES)
        if not alike:
            self._keep()
            return
        worst = alike[0]
        text = f'This looks like "{worst.name}" in {worst.share:.0%} of the examples.'
        if worst.name in GESTURES.values():
            text += f" {worst.name} would win, so your gesture would often not work."
        else:
            text += " The app may mix them up."
        show_notice(self.warning, f"{text} It is better to record a different shape.")
        self.help.setText("Record again, or keep it anyway.")
        self.record.setText("Record again")
        self.record.setEnabled(True)
        self.name.setEnabled(True)
        self.keep.show()

    def _keep(self) -> None:
        if self._examples is None:
            return
        problem = self._custom.name_problem(self.name.text(), list(GESTURES.values()))
        if problem:
            show_notice(self.name_problem, problem, RED)
            return
        numbers = [describe(hand, self._aspect) for hand in self._examples.hands]
        try:
            self.saved = self._custom.add(self.name.text(), numbers)
        except OSError:
            self._stop_recording()
            show_notice(self.warning, "The gesture could not be saved on this computer.", RED)
            return
        self.accept()

    def chosen(self, mode: Mode) -> Action | None:
        return parse_action(self.actions_in[mode].currentData())
