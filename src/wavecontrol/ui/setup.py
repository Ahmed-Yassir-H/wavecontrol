"""First-time setup: camera, hand, distance and practice. Nothing real can happen here."""

from collections.abc import Callable
from dataclasses import replace
from statistics import median

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from wavecontrol.engine import Engine, Result, SpeedMeter
from wavecontrol.gestures import Gesture, read_hand
from wavecontrol.settings import HandChoice, SettingsStore
from wavecontrol.ui.live import LiveDialog
from wavecontrol.ui.settings_dialog import HANDS, choice_box, find_camera
from wavecontrol.ui.theme import (
    GREEN,
    button,
    fit_to_screen,
    heading,
    notice,
    paragraph,
    show_notice,
)
from wavecontrol.ui.words import GESTURES

MEASURE_PICTURES = 40
TIPS = {
    Gesture.SWIPE_RIGHT: "Show your open palm and swipe right, or throw your closed hand open.",
    Gesture.SWIPE_LEFT: "The same to the left.",
    Gesture.OPEN_PALM: "Raise an open palm and hold it still for 1.5 seconds.",
    Gesture.PINCH: "Keep thumb and index finger together, and move up or down.",
    Gesture.POINT: "Point with your index finger, and move the red dot.",
    Gesture.FIST: "Raise a fist and hold it for 1 second. Again turns the gestures back on.",
}
WELCOME, CAMERA, DISTANCE, PRACTICE, READY = range(5)


class SetupDialog(LiveDialog):
    def __init__(
        self,
        parent: QWidget | None,
        engine: Engine,
        store: SettingsStore,
        cameras: Callable[[], list[str]],
    ) -> None:
        super().__init__(parent, engine)
        self._store = store
        self._cameras = cameras
        self._sizes: list[float] = []
        self._meter = SpeedMeter()
        self.setWindowTitle("WaveControl setup")

        self.step = paragraph()
        self.pages = QStackedWidget()
        for page in (
            self._welcome(),
            self._camera(),
            self._distance(),
            self._practice(),
            self._ready(),
        ):
            self.pages.addWidget(page)
        self.back = button("Back")
        self.back.clicked.connect(lambda: self.show_page(self.pages.currentIndex() - 1))
        self.skip = button("Skip the setup")
        self.skip.clicked.connect(self._finish)
        self.next = button("Next")
        self.next.clicked.connect(self._next)
        buttons = QHBoxLayout()
        buttons.addWidget(self.skip)
        buttons.addStretch()
        buttons.addWidget(self.back)
        buttons.addWidget(self.next)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(self.step)
        # Text on the left and the picture on the right, because many screens are not very high.
        right = QVBoxLayout()
        right.addWidget(self.preview, stretch=1)
        right.addWidget(self.permission)
        both = QHBoxLayout()
        both.setSpacing(20)
        both.addWidget(self.pages, stretch=1)
        both.addLayout(right, stretch=1)
        layout.addLayout(both, stretch=1)
        layout.addLayout(buttons)
        fit_to_screen(self, 940, 560)
        self.show_page(WELCOME)

    @staticmethod
    def _page(title: str, text: str, *widgets: QWidget) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(heading(title))
        layout.addWidget(paragraph(text))
        for widget in widgets:
            layout.addWidget(widget)
        layout.addStretch()
        return page

    def _welcome(self) -> QWidget:
        return self._page(
            "Control slides and music with your hands",
            "This takes about two minutes, and nothing on your computer changes during it.\n\n"
            "Your camera pictures stay in memory for a moment. They are never saved or sent. The "
            "camera is off now, and WaveControl always shows when it is on.",
        )

    def _camera(self) -> QWidget:
        names = self._cameras()
        self.camera = choice_box(
            "Camera",
            dict(enumerate(names)) or {0: "No camera was found"},
            find_camera(self._store.now, names),
        )
        self.camera.activated.connect(self._camera_chosen)
        self.light = notice("Advice about light")
        return self._page(
            "Choose your camera",
            "You should see yourself on the right. The light of your camera is on now.",
            self.camera,
            self.light,
        )

    def _distance(self) -> QWidget:
        self.hand = choice_box("Hand", HANDS, self._store.now.hand)
        self.hand.activated.connect(
            lambda: self._store.change(
                replace(self._store.now, hand=HandChoice(self.hand.currentData()))
            )
        )
        self.measured = QProgressBar()
        self.measured.setAccessibleName("Measuring your hand")
        self.measured.setRange(0, MEASURE_PICTURES)
        self.measured_text = notice("Result of the measurement")
        return self._page(
            "Your hand and your distance",
            "Sit where you normally sit, and hold up an open hand until the bar is full. Hands "
            "that look much smaller belong to people behind you, and will be ignored.",
            self.hand,
            self.measured,
            self.measured_text,
        )

    def _practice(self) -> QWidget:
        self.ticks: dict[str, QLabel] = {}
        widgets = []
        for gesture in GESTURES:
            label = paragraph()
            self.ticks[gesture] = label
            widgets.append(label)
        self._show_ticks()
        return self._page(
            "Practise the gestures",
            "Raise your hand for each gesture, and lower it afterwards. A hand that stays in the "
            "picture must hold longer, because resting hands often look like a gesture.",
            *widgets,
        )

    def _ready(self) -> QWidget:
        return self._page(
            "You are ready",
            "Turn the camera on in the main window when you want to use gestures.\n\n"
            f"Emergency stop: {self._store.now.shortcut} turns the camera off from any app.\n\n"
            "For slides, click on your slides first, so that they are in front. Good light in "
            "front of you helps most.",
        )

    def show_page(self, number: int) -> None:
        self.pages.setCurrentIndex(number)
        needs_camera = number in (CAMERA, DISTANCE, PRACTICE)
        self.preview.setVisible(needs_camera)
        if needs_camera:
            self.turn_camera_on()
        else:
            self._engine.request_stop()
            self.permission.hide()
        self.done_gestures.clear()
        self.step.setText(f"Step {number + 1} of {self.pages.count()}")
        self.back.setEnabled(number > WELCOME)
        self.skip.setVisible(number != READY)
        self.next.setText("Finish" if number == READY else "Next")
        self.next.setFocus()

    def _next(self) -> None:
        if self.pages.currentIndex() == READY:
            self._finish()
        else:
            self.show_page(self.pages.currentIndex() + 1)

    def _finish(self) -> None:
        self._store.change(replace(self._store.now, setup_done=True))
        self.accept()

    def _camera_chosen(self, number: int) -> None:
        self._engine.stop()
        self._store.change(
            replace(self._store.now, camera=number, camera_name=self.camera.itemText(number))
        )
        self.turn_camera_on()

    def on_no_picture(self) -> None:
        self._meter = SpeedMeter()

    def on_result(self, result: Result) -> None:
        page = self.pages.currentIndex()
        if page == CAMERA:
            self._meter.add(result)
            text = None
            if result.is_dark:
                text = "It is quite dark. Turn on a light in front of you."
            elif self._meter.is_slow:
                text = "Your camera is slow, usually because of poor light. Swipes may be missed."
            show_notice(self.light, text)
        elif page == DISTANCE:
            self._measure(result)
        elif page == PRACTICE and self.done_gestures:
            self._show_ticks()

    def _measure(self, result: Result) -> None:
        if len(self._sizes) >= MEASURE_PICTURES or len(result.hands) != 1:
            return
        height, width = result.picture.shape[:2]
        reading = read_hand(result.hands[0], width / height)
        if reading.scores[Gesture.OPEN_PALM] < 0.6:
            return
        self._sizes.append(reading.size)
        self.measured.setValue(len(self._sizes))
        if len(self._sizes) == MEASURE_PICTURES:
            size = round(median(self._sizes), 3)
            self._store.change(replace(self._store.now, palm_size=size))
            advice = "Measured. "
            if size < 0.12:
                advice += "Your hand looks small, so sit a little closer if you can."
            elif size > 0.4:
                advice += "Your hand looks very big, so sit a little further away if you can."
            else:
                advice += "This is a good distance."
            show_notice(self.measured_text, advice, GREEN)

    def _show_ticks(self) -> None:
        """A word as well as a sign, so that it does not depend on seeing the colour."""
        for gesture in set(self.done_gestures):
            self.ticks[gesture].setProperty("done", True)
        for gesture, label in self.ticks.items():
            done = bool(label.property("done"))
            label.setText(
                f"\N{CHECK MARK} {GESTURES[gesture]}: done"
                if done
                else f"\N{WHITE CIRCLE} {GESTURES[gesture]}: {TIPS[Gesture(gesture)]}"
            )
            label.setTextFormat(Qt.TextFormat.PlainText)
