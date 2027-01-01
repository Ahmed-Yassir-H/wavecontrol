"""Tests the app with a volunteer. Usage: uv run python scripts/volunteer_test.py

Read docs/volunteers.md first. Nothing on the computer changes during the test. Only anonymous
numbers are kept, and the volunteer can still delete them at the end.
"""

import argparse
import queue
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from statistics import median, quantiles

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from volunteers import (
    BACKGROUND,
    FOLDER,
    HAND,
    LIGHT,
    ON_HAND,
    Group,
    Session,
    TestRun,
    load,
    make_steps,
    next_person,
    save,
)
from wavecontrol.actions import ActionLog
from wavecontrol.camera import Camera, Webcam
from wavecontrol.control import Controller
from wavecontrol.engine import Engine, Result
from wavecontrol.gestures import Gesture
from wavecontrol.tracking import HandTracker, MediaPipeTracker
from wavecontrol.ui.preview import Preview
from wavecontrol.ui.setup import TIPS
from wavecontrol.ui.theme import apply_text_size, button, fit_to_screen, heading, paragraph
from wavecontrol.ui.words import GESTURES

CONSENT = (
    "Thank you for helping! Please read this first.\n\n"
    "- This tests an app, not you. It takes about 8 minutes.\n"
    "- The camera is on during the test. Pictures stay in memory for a moment and are never "
    "saved or sent.\n"
    "- Kept are only: a number instead of your name, the month, the light and background, which "
    "hand you used, whether you wear something on it, and which gestures the app recognised.\n"
    "- The results of all people together may be published.\n"
    "- You can stop at any time, without giving a reason. At the end you can still delete "
    "everything. After that it cannot be found again, because your name is not stored."
)
GROUPS = {
    Group.TEST: "Test: only for the final numbers",
    Group.TUNING: "Tuning: to find and fix problems",
    Group.DEVELOPER: "Developer: a trial run that never counts",
}
DETAILS, ASKING, PRACTICE, RUNNING, FINISHED = range(5)


def version() -> str:
    found = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        check=False,
    )
    return found.stdout.strip() or "unknown"


def box(name: str, choices: dict[str, str]) -> QComboBox:
    made = QComboBox()
    made.setAccessibleName(name)
    made.setMinimumHeight(36)
    for value, text in choices.items():
        made.addItem(text, value)
    return made


class VolunteerTest(QDialog):
    def __init__(
        self,
        open_camera: Callable[[], Camera],
        make_tracker: Callable[[], HandTracker],
        folder: Path = FOLDER,
        repeats: int = 5,
        everyday_seconds: float = 180,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__()
        self._folder = folder
        self._clock = clock
        self._sessions = load(folder)
        # Always the normal settings, and never a real action.
        self.engine = Engine(open_camera, make_tracker, Controller(ActionLog()))
        # Gestures arrive from the tracking thread.
        self._done: queue.Queue[tuple[str, float]] = queue.Queue()
        self.engine.controller.when_done = lambda gesture: self._done.put((gesture, clock()))
        self._repeats, self._everyday_seconds = repeats, everyday_seconds
        self.run: TestRun | None = None
        self.saved: Path | None = None
        self._last: Result | None = None
        self._delays: list[float] = []
        self._first_time = self._last_time = 0.0

        self.setWindowTitle("WaveControl volunteer test")
        self.pages = QStackedWidget()
        for page in (
            self._details(),
            self._asking(),
            self._practice(),
            self._running(),
            self._finished(),
        ):
            self.pages.addWidget(page)
        self.preview = Preview()
        self.preview.hide()
        self.next = button("Next")
        self.next.clicked.connect(self._next)
        self.stop = button("Stop the test")
        self.stop.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(self.stop)
        buttons.addStretch()
        buttons.addWidget(self.next)
        both = QHBoxLayout()
        both.setSpacing(20)
        both.addWidget(self.pages, stretch=1)
        both.addWidget(self.preview, stretch=1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.addLayout(both, stretch=1)
        layout.addLayout(buttons)
        fit_to_screen(self, 980, 600)
        self._allow_next()
        self._timer = self.startTimer(15)

    @staticmethod
    def _page(title: str, *widgets: QWidget) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(heading(title))
        for widget in widgets:
            layout.addWidget(widget)
        layout.addStretch()
        return page

    def _details(self) -> QWidget:
        new = next_person(self._sessions)
        known = {s.person: f"{s.person} again ({s.group})" for s in self._sessions}
        self.person = box("Person", {new: f"{new}: a new person"} | known)
        self.person.currentIndexChanged.connect(self._person_chosen)
        # Nothing is chosen at first. A trial run must never count as a test person by accident.
        choices = {"": "Choose a group"} | {str(g): text for g, text in GROUPS.items()}
        self.group = box("Group", choices)
        self.group.currentIndexChanged.connect(self._allow_next)
        self.light = box("Light", {value: value for value in LIGHT})
        self.light.setCurrentIndex(1)
        self.background = box("Background", {value: value for value in BACKGROUND})
        self.hand = box("Hand", {value: value for value in HAND})
        self.on_hand = box("On the hand", {value: value for value in ON_HAND})
        form_holder = QWidget()
        form = QFormLayout(form_holder)
        form.setVerticalSpacing(10)
        for name, field in (
            ("Person", self.person),
            ("Group", self.group),
            ("Light", self.light),
            ("Background", self.background),
            ("Hand", self.hand),
            ("On the hand", self.on_hand),
        ):
            form.addRow(name, field)
        return self._page(
            "For the helper",
            paragraph("Write down nowhere which person has which number."),
            form_holder,
        )

    def _person_chosen(self) -> None:
        """A person can never change the group."""
        for session in self._sessions:
            if session.person == self.person.currentData():
                self.group.setCurrentIndex(self.group.findData(str(session.group)))
                self.group.setEnabled(False)
                return
        self.group.setEnabled(True)

    def _asking(self) -> QWidget:
        self.agree = QCheckBox("I have read this, and I agree")
        self.agree.toggled.connect(self._allow_next)
        return self._page("For the volunteer", paragraph(CONSENT), self.agree)

    def _practice(self) -> QWidget:
        tips = [paragraph(f"{GESTURES[g]}: {TIPS[Gesture(g)]}") for g in GESTURES]
        self.noticed = paragraph("The app sees: nothing yet")
        self.noticed.setAccessibleName("What the app sees")
        return self._page(
            "Practise for about a minute",
            paragraph("Raise your hand for each gesture, and lower it afterwards."),
            *tips,
            self.noticed,
        )

    def _running(self) -> QWidget:
        self.task = heading("")
        self.task.setMinimumHeight(140)
        self.left = paragraph()
        self.bar = QProgressBar()
        self.bar.setAccessibleName("Progress of the test")
        return self._page("Do what it says here", self.task, self.left, self.bar)

    def _finished(self) -> QWidget:
        self.question = paragraph(
            "That was it. Thank you!\n\nThe camera is off. May we keep your anonymous results? "
            "If not, press Delete my results."
        )
        return self._page("Finished", self.question)

    def _next(self) -> None:
        page = self.pages.currentIndex()
        if page == FINISHED:
            self.saved = save(self._session(), self._folder)
            self.accept()
            return
        self.show_page(page + 1)

    def show_page(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        self._allow_next()
        self.next.setVisible(page != RUNNING)
        self.next.setText(
            {PRACTICE: "Start the test", FINISHED: "Keep my results"}.get(page, "Next")
        )
        self.stop.setText("Delete my results" if page == FINISHED else "Stop the test")
        self.preview.setVisible(page in (PRACTICE, RUNNING))
        if page == PRACTICE:
            self.engine.start()
        elif page == RUNNING:
            self._forget_gestures()
            self._delays.clear()
            seed = len(self._sessions)
            self.run = TestRun(make_steps(self._repeats, self._everyday_seconds, seed))
        elif page == FINISHED:
            self.engine.stop()

    def _allow_next(self) -> None:
        page = self.pages.currentIndex()
        missing = {DETAILS: not self.group.currentData(), ASKING: not self.agree.isChecked()}
        self.next.setEnabled(not missing.get(page, False))

    def _forget_gestures(self) -> None:
        while not self._done.empty():
            self._done.get_nowait()

    def timerEvent(self, event: object) -> None:
        result = self.engine.latest
        if result is None:
            self.preview.show_message(self.engine.error or "Camera starting...")
        elif result is not self._last:
            self._last = result
            self.preview.show_result(result)
            if self.run:
                if not self._delays:
                    self._first_time = result.captured_at
                self._last_time = result.captured_at
                self._delays.append(result.delay * 1000)
        page = self.pages.currentIndex()
        if page == PRACTICE:
            while not self._done.empty():
                gesture, _ = self._done.get_nowait()
                self.noticed.setText(f"The app sees: {GESTURES[gesture]}")
        elif page == RUNNING and self.run and result is not None:
            self._go_on(self.run)
        self.engine.controller.wake = True  # A fist must not hide the next gestures.

    def _go_on(self, run: TestRun) -> None:
        while not self._done.empty():
            run.saw(*self._done.get_nowait())
        now = self._clock()
        if run.tick(now):
            self.bar.setValue(round(100 * run.progress))
            if run.step is None:
                self.show_page(FINISHED)
                return
            self.task.setText(run.step.text)
        self.left.setText(f"{run.left(now):.0f} seconds")

    def _session(self) -> Session:
        if self.run is None:
            raise ValueError("the test did not run")
        passed = self._last_time - self._first_time
        return Session(
            person=self.person.currentData(),
            group=Group(self.group.currentData()),
            month=time.strftime("%Y-%m"),
            version=version(),
            light=self.light.currentData(),
            background=self.background.currentData(),
            hand=self.hand.currentData(),
            on_hand=self.on_hand.currentData(),
            trials=tuple(self.run.trials),
            everyday_seconds=round(self.run.everyday_seconds, 1),
            everyday=dict(self.run.everyday),
            pictures_per_second=round((len(self._delays) - 1) / passed, 1) if passed > 0 else 0.0,
            delay_ms=round(median(self._delays), 1),
            slow_delay_ms=round(quantiles(self._delays, n=20)[-1], 1),
        )

    def done(self, result: int) -> None:
        """Every way of closing the window releases the camera."""
        self.killTimer(self._timer)
        self.engine.stop()
        super().done(result)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5, help="how often each gesture is asked")
    parser.add_argument("--everyday", type=float, default=180, help="seconds of everyday movement")
    options = parser.parse_args()
    app = QApplication(sys.argv)
    apply_text_size()
    window = VolunteerTest(
        Webcam, MediaPipeTracker, repeats=options.repeats, everyday_seconds=options.everyday
    )
    window.finished.connect(app.quit)
    window.show()
    window.raise_()
    app.exec()
    print(f"Saved as {window.saved.name}" if window.saved else "Nothing was saved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
