"""All settings on three pages. Every change is used and saved at once."""

from collections.abc import Callable
from dataclasses import replace
from string import ascii_uppercase

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QScrollArea,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from wavecontrol.actions import Action
from wavecontrol.control import Mode
from wavecontrol.custom import LONGEST_NAME, MOST_GESTURES, CustomGestures
from wavecontrol.engine import Engine
from wavecontrol.gestures import Gesture
from wavecontrol.settings import (
    MODES_WITH_GESTURES,
    HandChoice,
    Settings,
    SettingsStore,
    Theme,
    normal_choices,
    possible_actions,
)
from wavecontrol.ui.live import PracticeDialog
from wavecontrol.ui.record import NOTHING, RecordDialog
from wavecontrol.ui.theme import RED, button, fit_to_screen, notice, paragraph, show_notice
from wavecontrol.ui.words import ACTIONS, GESTURES, MODES, gesture_name

HANDS = {
    HandChoice.ANY: "Either hand",
    HandChoice.RIGHT: "Right hand only",
    HandChoice.LEFT: "Left hand only",
}
THEMES = {Theme.SYSTEM: "Same as Windows", Theme.LIGHT: "Light", Theme.DARK: "Dark"}
SENSITIVITY = {
    1: "Very low: long holds and big swipes, fewest accidents",
    2: "Low",
    3: "Normal",
    4: "High",
    5: "Very high: quick, but more accidents",
}
STARTS = ("Ctrl+Alt", "Ctrl+Shift")


def choice_box[T](name: str, choices: dict[T, str], now: T) -> QComboBox:
    box = QComboBox()
    box.setAccessibleName(name)
    box.setMinimumHeight(36)
    for value, text in choices.items():
        box.addItem(text, value)
    box.setCurrentIndex(list(choices).index(now))
    return box


class SettingsDialog(QDialog):
    setup_wanted = Signal()

    def __init__(
        self,
        parent: QWidget | None,
        engine: Engine,
        store: SettingsStore,
        custom: CustomGestures,
        cameras: list[str],
        change_shortcut: Callable[[str], bool],
    ) -> None:
        """Change_shortcut tries a new shortcut and says whether Windows accepted it."""
        super().__init__(parent)
        self._engine = engine
        self._store = store
        self._custom = custom
        self._change_shortcut = change_shortcut
        self.setWindowTitle("Settings")
        self.live: PracticeDialog | RecordDialog | None = None

        self.problem = notice("Problem with the settings")
        show_notice(self.problem, store.problem or custom.problem)
        self.pages = QTabWidget()
        self.pages.setAccessibleName("Pages of the settings")
        self.pages.addTab(self._general_page(cameras), "&General")
        self.gestures_page = QScrollArea()
        self.gestures_page.setWidgetResizable(True)
        self.gestures_page.setFrameShape(QScrollArea.Shape.NoFrame)
        self.gestures_page.viewport().setAutoFillBackground(False)
        self.pages.addTab(self.gestures_page, "G&estures")
        self.pages.addTab(self._custom_page(), "&My gestures")
        close = button("Close")
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(self.problem)
        layout.addWidget(self.pages)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self._show_gestures()
        self._show_custom()
        fit_to_screen(self, 640, 600)

    def _change(self, settings: Settings) -> None:
        self._store.change(settings)
        show_notice(self.problem, self._store.problem)

    # The first page

    def _general_page(self, cameras: list[str]) -> QWidget:
        now = self._store.now
        self.camera = QComboBox()
        self.camera.setAccessibleName("Camera")
        self.camera.setMinimumHeight(36)
        self.camera.addItems(cameras or ["No camera was found"])
        self.camera.setEnabled(bool(cameras))
        self.camera.setCurrentIndex(find_camera(now, cameras))
        self.camera.activated.connect(self._camera_chosen)
        self.hand = choice_box("Hand", HANDS, now.hand)
        self.hand.activated.connect(
            lambda: self._change(replace(self._store.now, hand=HandChoice(self.hand.currentData())))
        )
        self.sensitivity = QSlider(Qt.Orientation.Horizontal)
        self.sensitivity.setAccessibleName("Sensitivity")
        self.sensitivity.setRange(min(SENSITIVITY), max(SENSITIVITY))
        self.sensitivity.setPageStep(1)
        self.sensitivity.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.sensitivity.setMinimumHeight(36)
        self.sensitivity.setValue(now.sensitivity)
        self.sensitivity_text = paragraph(SENSITIVITY[now.sensitivity])
        self.sensitivity.valueChanged.connect(self._sensitivity_chosen)
        self.theme = choice_box("Colours", THEMES, now.theme)
        self.theme.activated.connect(
            lambda: self._change(replace(self._store.now, theme=Theme(self.theme.currentData())))
        )
        start, letter = now.shortcut.rsplit("+", 1)
        self.shortcut_start = choice_box(
            "Keys of the emergency stop", {s: s for s in STARTS}, start
        )
        self.shortcut_letter = choice_box(
            "Letter of the emergency stop", {c: c for c in ascii_uppercase}, letter
        )
        self.shortcut_start.activated.connect(self._shortcut_chosen)
        self.shortcut_letter.activated.connect(self._shortcut_chosen)
        self.shortcut_problem = notice("Problem with the shortcut")
        keys = QHBoxLayout()
        keys.addWidget(self.shortcut_start)
        keys.addWidget(QLabel("+"))
        keys.addWidget(self.shortcut_letter)
        keys.addStretch()
        again = button("Run the setup again")
        again.clicked.connect(self._run_setup)

        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(20, 20, 20, 20)
        form.setVerticalSpacing(14)
        form.addRow("Camera", self.camera)
        form.addRow("Hand", self.hand)
        form.addRow("Sensitivity", self.sensitivity)
        form.addRow("", self.sensitivity_text)
        form.addRow("Colours", self.theme)
        form.addRow("Emergency stop", keys)
        form.addRow("", self.shortcut_problem)
        form.addRow("", again)
        return page

    def _camera_chosen(self, number: int) -> None:
        self._change(
            replace(self._store.now, camera=number, camera_name=self.camera.itemText(number))
        )

    def _sensitivity_chosen(self, value: int) -> None:
        self.sensitivity_text.setText(SENSITIVITY[value])
        self._change(replace(self._store.now, sensitivity=value))

    def _shortcut_chosen(self) -> None:
        name = f"{self.shortcut_start.currentData()}+{self.shortcut_letter.currentData()}"
        if name == self._store.now.shortcut or self._change_shortcut(name):
            show_notice(self.shortcut_problem, None)
            self._change(replace(self._store.now, shortcut=name))
            return
        old = self._store.now.shortcut
        show_notice(
            self.shortcut_problem, f"Another program already uses {name}. {old} still works.", RED
        )
        start, letter = old.rsplit("+", 1)
        self.shortcut_start.setCurrentIndex(self.shortcut_start.findData(start))
        self.shortcut_letter.setCurrentIndex(self.shortcut_letter.findData(letter))

    def _run_setup(self) -> None:
        self.accept()
        self.setup_wanted.emit()

    # The second page

    def _show_gestures(self) -> None:
        names = {gesture.number: gesture.name for gesture in self._custom.all}
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(20, 20, 20, 20)
        grid.setVerticalSpacing(10)
        grid.setHorizontalSpacing(12)
        for column, mode in enumerate(MODES_WITH_GESTURES, start=1):
            title = QLabel(MODES[mode])
            title.setStyleSheet("font-weight: 600;")
            grid.addWidget(title, 0, column)
        self.choices: dict[tuple[Mode, str], QComboBox] = {}
        for row, gesture in enumerate((*Gesture, *names), start=1):
            name = gesture_name(gesture, names)
            grid.addWidget(QLabel(name), row, 0)
            if gesture == Gesture.FIST:
                grid.addWidget(paragraph("Always turns the gestures on and off"), row, 1, 1, 2)
                continue
            for column, mode in enumerate(MODES_WITH_GESTURES, start=1):
                actions: dict[Action | None, str] = {None: NOTHING}
                actions |= {action: ACTIONS[action] for action in possible_actions(gesture)}
                now = self._store.now.choices[mode].get(gesture)
                box = choice_box(f"{name} in {MODES[mode]} mode", actions, now)
                box.activated.connect(
                    lambda _, m=mode, g=gesture, b=box: self._action_chosen(m, g, b)
                )
                grid.addWidget(box, row, column)
                self.choices[(mode, gesture)] = box
        normal = button("Back to the normal choices")
        normal.clicked.connect(self._back_to_normal)
        grid.addWidget(normal, grid.rowCount(), 0, 1, 3)
        grid.setRowStretch(grid.rowCount(), 1)
        self.gestures_page.setWidget(page)
        page.setAutoFillBackground(False)  # The same background as the other pages.

    def _action_chosen(self, mode: Mode, gesture: str, box: QComboBox) -> None:
        action = box.currentData()
        self._change(self._store.now.with_choice(mode, gesture, Action(action) if action else None))

    def _back_to_normal(self) -> None:
        """Only for the built-in gestures. The user's own ones keep their actions."""
        choices = normal_choices()
        for mode in MODES_WITH_GESTURES:
            own = self._store.now.choices[mode].items()
            choices[mode] |= {g: a for g, a in own if g not in set(Gesture)}
        self._change(replace(self._store.now, choices=choices))
        self._show_gestures()

    # The third page

    def _custom_page(self) -> QWidget:
        self.list = QListWidget()
        self.list.setAccessibleName("My gestures")
        self.list.setStyleSheet("font-size: 14px;")
        self.list.currentRowChanged.connect(self._row_chosen)
        self.empty = paragraph(
            "You have no gestures of your own yet. Press New gesture and show the app a hand shape."
        )
        self.new = button("New gesture")
        self.new.clicked.connect(self._new_gesture)
        self.test = button("Test")
        self.test.clicked.connect(self._test_gestures)
        self.rename = button("Rename")
        self.rename.clicked.connect(self._rename_gesture)
        self.delete = button("Delete")
        self.delete.clicked.connect(self._delete_gesture)
        buttons = QHBoxLayout()
        for one in (self.new, self.test, self.rename, self.delete):
            buttons.addWidget(one)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        layout.addWidget(
            paragraph(
                "Your gestures are learned on this computer. Only hand-point numbers are kept, "
                "never pictures. Choose what they do on the Gestures page."
            )
        )
        layout.addWidget(self.empty)
        layout.addWidget(self.list)
        layout.addLayout(buttons)
        return page

    def _show_custom(self) -> None:
        self.list.clear()
        for gesture in self._custom.all:
            item = QListWidgetItem(gesture.name)
            item.setData(Qt.ItemDataRole.UserRole, gesture.number)
            self.list.addItem(item)
        has_some = bool(self._custom.all)
        self.empty.setVisible(not has_some)
        self.list.setVisible(has_some)
        self.new.setEnabled(len(self._custom.all) < MOST_GESTURES)
        self.test.setEnabled(has_some)
        if has_some:
            self.list.setCurrentRow(0)
        self._row_chosen(self.list.currentRow())

    def _row_chosen(self, row: int) -> None:
        self.rename.setEnabled(row >= 0)
        self.delete.setEnabled(row >= 0)

    def _new_gesture(self) -> None:
        dialog = RecordDialog(self, self._engine, self._custom)
        dialog.accepted.connect(lambda: self._recorded(dialog))
        self._open(dialog)

    def _recorded(self, dialog: RecordDialog) -> None:
        if dialog.saved is None:
            return
        settings = self._store.now
        for mode in MODES_WITH_GESTURES:
            settings = settings.with_choice(mode, dialog.saved.number, dialog.chosen(mode))
        self._change(settings)
        self._show_custom()
        self._show_gestures()

    def _test_gestures(self) -> None:
        names = {gesture.number: gesture.name for gesture in self._custom.all}
        self._open(PracticeDialog(self, self._engine, names))

    def _open(self, dialog: PracticeDialog | RecordDialog) -> None:
        self.live = dialog  # Kept, because Python would otherwise throw the window away.
        dialog.setModal(True)
        dialog.open()

    def _selected(self) -> tuple[str, str]:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole), item.text()

    def _rename_gesture(self) -> None:
        number, old = self._selected()
        name, accepted = QInputDialog.getText(
            self, "Rename", f'New name for "{old}" (at most {LONGEST_NAME} letters)', text=old
        )
        if accepted:
            self.rename_to(number, name)

    def rename_to(self, number: str, name: str) -> None:
        problem = self._custom.name_problem(name, list(GESTURES.values()), own=number)
        show_notice(self.problem, problem, RED)
        if problem is None:
            self._custom.rename(number, name)
            self._show_custom()
            self._show_gestures()

    def _delete_gesture(self) -> None:
        number, name = self._selected()
        answer = QMessageBox.question(
            self, "Delete", f'Delete "{name}" and its examples? This cannot be undone.'
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.delete_number(number)

    def delete_number(self, number: str) -> None:
        self._custom.delete(number)
        self._change(self._store.now.without_gesture(number))
        self._show_custom()
        self._show_gestures()


def find_camera(settings: Settings, cameras: list[str]) -> int:
    """By name first, because the order changes when a camera is connected."""
    if settings.camera_name in cameras:
        return cameras.index(settings.camera_name)
    return settings.camera if settings.camera < len(cameras) else 0
