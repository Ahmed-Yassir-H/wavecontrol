"""The whole app with its screens. The camera, Windows, and the user's files are all fake."""

import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QScreen
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QDialog,
    QLineEdit,
    QListWidget,
    QProgressBar,
    QSlider,
    QWidget,
)
from pytestqt.qtbot import QtBot

from fakes import FakeCamera, FakeTracker
from made_up_hands import make_hand
from test_custom import numbers
from test_desktop import FakeSystem
from wavecontrol.actions import Action
from wavecontrol.camera import Camera
from wavecontrol.control import Limits, Mode
from wavecontrol.custom import Examples
from wavecontrol.desktop import DesktopActions, Key
from wavecontrol.engine import State
from wavecontrol.gestures import Gesture
from wavecontrol.settings import HandChoice, Settings, SettingsStore, Theme
from wavecontrol.tracking import Hand
from wavecontrol.ui import record, theme
from wavecontrol.ui.app import App, Outside
from wavecontrol.ui.live import PracticeDialog
from wavecontrol.ui.record import RecordDialog
from wavecontrol.ui.settings_dialog import SettingsDialog
from wavecontrol.ui.setup import CAMERA, DISTANCE, PRACTICE, READY, WELCOME, SetupDialog


class FakeShortcut:
    def __init__(self, name: str, works: bool) -> None:
        self.name = name
        self.works = works
        self.closed = False

    def close(self) -> None:
        self.closed = True


class World:
    """Everything outside the app."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.system = FakeSystem()
        self.tracker = FakeTracker()
        self.cameras = ["First camera", "Second camera"]
        self.opened: list[tuple[int, FakeCamera]] = []
        self.taken_shortcuts: set[str] = set()
        self.shortcuts: list[FakeShortcut] = []

    def show(self, *hands: Hand) -> None:
        self.tracker.hands = hands

    def outside(self) -> Outside:
        def open_camera(number: int) -> Camera:
            self.opened.append((number, FakeCamera(seconds_per_picture=0.015)))
            return self.opened[-1][1]

        def make_shortcut(name: str, _: Callable[[], None]) -> FakeShortcut:
            self.shortcuts.append(FakeShortcut(name, name not in self.taken_shortcuts))
            return self.shortcuts[-1]

        def make_tracker() -> FakeTracker:
            old, self.tracker = self.tracker, FakeTracker(self.tracker.hands)
            del old
            return self.tracker

        return Outside(
            open_camera=open_camera,
            list_cameras=lambda: self.cameras,
            make_tracker=make_tracker,
            make_actions=lambda: DesktopActions(self.system),
            make_shortcut=make_shortcut,
            folder=self.folder,
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    # Most tests start after the setup.
    SettingsStore(tmp_path / "settings.json").change(replace(Settings(), setup_done=True))
    return World(tmp_path)


@pytest.fixture
def app(world: World, qtbot: QtBot) -> Iterator[App]:
    made = App(world.outside())
    qtbot.addWidget(made.window)
    made.start()
    yield made
    for dialog in (made.live, made.settings_dialog):
        if dialog:
            dialog.reject()
    made.close()
    assert made.engine.state is State.OFF


def saved(world: World) -> Settings:
    return SettingsStore(world.folder / "settings.json").now


def choose(box: QComboBox, value: object) -> None:
    """As if the user picked it."""
    number = box.findData(value)
    assert number >= 0
    box.setCurrentIndex(number)
    box.activated.emit(number)


def settings_of(app: App) -> SettingsDialog:
    app.open_settings()
    assert app.settings_dialog
    return app.settings_dialog


# Starting and ending


def test_first_start_opens_the_setup_with_the_camera_off(tmp_path: Path, qtbot: QtBot) -> None:
    world = World(tmp_path)
    app = App(world.outside())
    qtbot.addWidget(app.window)
    app.start()
    assert isinstance(app.live, SetupDialog)
    assert app.live.isVisible()
    qtbot.wait(50)
    assert world.opened == []
    app.live.skip.click()
    assert saved(world).setup_done
    app.close()


def test_later_starts_do_not_open_the_setup(app: App) -> None:
    assert app.live is None
    assert app.window.isVisible()


def test_real_actions_work_in_the_main_window(app: App, world: World, qtbot: QtBot) -> None:
    world.show(make_hand("palm"))
    app.window.button.click()
    qtbot.waitUntil(lambda: world.system.pressed == [Key.PLAY_PAUSE])


def test_mode_is_remembered(app: App, world: World) -> None:
    choose(app.window.mode, Mode.MUSIC)
    app.window.mode.setCurrentIndex(app.window.mode.findData(Mode.MUSIC))
    assert saved(world).mode is Mode.MUSIC


def test_emergency_stop_releases_the_camera(app: App, world: World, qtbot: QtBot) -> None:
    app.window.button.click()
    qtbot.waitUntil(lambda: app.engine.state is State.ON)
    app.stop_everything()
    qtbot.waitUntil(lambda: app.engine.state is State.OFF)
    assert world.opened[0][1].released == 1


# Settings


def test_general_settings_are_used_and_saved(app: App, world: World) -> None:
    dialog = settings_of(app)
    choose(dialog.hand, HandChoice.LEFT)
    dialog.sensitivity.setValue(5)
    choose(dialog.theme, Theme.DARK)
    now = saved(world)
    assert (now.hand, now.sensitivity, now.theme) == (HandChoice.LEFT, 5, Theme.DARK)
    setup = app.engine.controller.setup
    assert setup.side == "left"
    assert setup.limits.palm_hold < Limits().palm_hold


def test_only_the_chosen_hand_is_followed(app: App, world: World, qtbot: QtBot) -> None:
    choose(settings_of(app).hand, HandChoice.LEFT)
    world.show(make_hand("palm", side="right"))
    app.window.button.click()
    qtbot.wait(2200)
    assert world.system.pressed == []
    world.show(make_hand("palm", side="left"))
    qtbot.waitUntil(lambda: world.system.pressed == [Key.PLAY_PAUSE])


def test_camera_can_be_changed_while_it_is_on(app: App, world: World, qtbot: QtBot) -> None:
    app.window.button.click()
    qtbot.waitUntil(lambda: app.engine.state is State.ON)
    dialog = settings_of(app)
    dialog.camera.setCurrentIndex(1)
    dialog.camera.activated.emit(1)
    qtbot.waitUntil(lambda: app.engine.state is State.ON and len(world.opened) == 2)
    assert [number for number, _ in world.opened] == [0, 1]
    assert world.opened[0][1].released == 1
    assert saved(world).camera_name == "Second camera"


def test_camera_is_found_by_name_when_the_order_changes(
    app: App, world: World, qtbot: QtBot
) -> None:
    app.store.change(replace(app.store.now, camera=1, camera_name="Second camera"))
    world.cameras = ["Second camera", "First camera"]
    app.window.button.click()
    qtbot.waitUntil(lambda: len(world.opened) == 1)
    assert world.opened[0][0] == 0


def test_a_gesture_can_do_something_else(app: App, world: World, qtbot: QtBot) -> None:
    dialog = settings_of(app)
    choose(dialog.choices[(Mode.SLIDES, Gesture.OPEN_PALM)], Action.NEXT_SLIDE)
    choose(dialog.choices[(Mode.SLIDES, Gesture.SWIPE_LEFT)], None)
    dialog.accept()
    assert Gesture.SWIPE_LEFT not in saved(world).choices[Mode.SLIDES]
    world.show(make_hand("palm"))
    app.window.button.click()
    qtbot.waitUntil(lambda: world.system.pressed == [Key.PAGE_DOWN])


def test_every_gesture_offers_only_actions_that_fit(app: App) -> None:
    dialog = settings_of(app)
    offered: dict[str, list[Action | None]] = {
        gesture: [box.itemData(i) for i in range(box.count())]
        for (mode, gesture), box in dialog.choices.items()
        if mode is Mode.SLIDES
    }
    assert offered[Gesture.PINCH] == [None, Action.VOLUME]
    assert offered[Gesture.POINT] == [None, Action.POINTER]
    assert Action.VOLUME not in offered[Gesture.OPEN_PALM]
    assert Gesture.FIST not in offered


def test_back_to_normal_keeps_own_gestures(app: App) -> None:
    app.custom.add("Peace", numbers("peace"))
    changed = app.store.now.with_choice(Mode.SLIDES, "custom-1", Action.NEXT_TRACK)
    app.store.change(changed.with_choice(Mode.SLIDES, Gesture.OPEN_PALM, None))
    settings_of(app)._back_to_normal()
    assert app.store.now.choices[Mode.SLIDES][Gesture.OPEN_PALM] is Action.PLAY_PAUSE
    assert app.store.now.choices[Mode.SLIDES]["custom-1"] is Action.NEXT_TRACK


def test_emergency_shortcut_can_be_changed(app: App, world: World) -> None:
    dialog = settings_of(app)
    choose(dialog.shortcut_letter, "Q")
    assert [(s.name, s.closed) for s in world.shortcuts] == [
        ("Ctrl+Alt+X", True),
        ("Ctrl+Alt+Q", False),
    ]
    assert saved(world).shortcut == "Ctrl+Alt+Q"
    assert "Ctrl+Alt+Q" in app.window.shortcut.text()


def test_taken_shortcut_is_explained_and_the_old_one_stays(app: App, world: World) -> None:
    world.taken_shortcuts = {"Ctrl+Alt+Q"}
    dialog = settings_of(app)
    choose(dialog.shortcut_letter, "Q")
    assert "already uses Ctrl+Alt+Q" in dialog.shortcut_problem.text()
    assert not world.shortcuts[0].closed
    assert dialog.shortcut_letter.currentData() == "X"
    assert saved(world).shortcut == "Ctrl+Alt+X"


def test_damaged_settings_are_explained(tmp_path: Path, qtbot: QtBot) -> None:
    (tmp_path / "settings.json").write_text("{broken")
    app = App(World(tmp_path).outside())
    qtbot.addWidget(app.window)
    assert "damaged" in settings_of(app).problem.text()
    app.close()


# Custom gestures


@pytest.fixture
def quick_recording(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(record, "COUNTDOWN", 0.05)
    monkeypatch.setattr(Examples, "BETWEEN", 0.0)


def own_names(app: App) -> list[str]:
    return [gesture.name for gesture in app.custom.all]


def new_gesture(app: App) -> RecordDialog:
    dialog = app.settings_dialog or settings_of(app)
    dialog.new.click()
    assert isinstance(dialog.live, RecordDialog)
    return dialog.live


def show_twice(world: World, qtbot: QtBot, dialog: RecordDialog) -> None:
    hands = world.tracker.hands
    qtbot.waitUntil(lambda: "lower your hand" in dialog.help.text())
    world.show()
    qtbot.waitUntil(lambda: "again" in dialog.help.text())
    world.show(*hands)


def test_record_a_gesture_and_use_it(
    app: App, world: World, qtbot: QtBot, quick_recording: None
) -> None:
    world.show(make_hand("peace"))
    dialog = new_gesture(app)
    dialog.name.setText("Peace")
    choose(dialog.actions_in[Mode.SLIDES], Action.NEXT_SLIDE)
    qtbot.waitUntil(lambda: app.engine.state is State.ON)
    dialog.record.click()
    show_twice(world, qtbot, dialog)
    qtbot.waitUntil(lambda: dialog.saved is not None, timeout=15000)
    assert app.engine.state is State.OFF, "the camera was off before"
    assert world.system.pressed == []

    assert app.settings_dialog
    assert app.settings_dialog.list.item(0).text() == "Peace"
    assert saved(world).choices[Mode.SLIDES]["custom-1"] is Action.NEXT_SLIDE
    app.settings_dialog.accept()
    app.window.button.click()
    qtbot.waitUntil(lambda: world.system.pressed == [Key.PAGE_DOWN])
    qtbot.waitUntil(lambda: "Peace" in app.window.gesture.text())


def test_a_similar_gesture_gives_a_warning_first(
    app: App, world: World, qtbot: QtBot, quick_recording: None
) -> None:
    world.show(make_hand("palm"))
    dialog = new_gesture(app)
    dialog.name.setText("My palm")
    dialog.record.click()
    show_twice(world, qtbot, dialog)
    qtbot.waitUntil(lambda: dialog.keep.isVisible(), timeout=15000)
    assert 'looks like "Open palm"' in dialog.warning.text()
    assert own_names(app) == []
    dialog.keep.click()
    assert own_names(app) == ["My palm"]


def test_name_problem_is_shown_beside_the_name(app: App) -> None:
    dialog = new_gesture(app)
    dialog.record.click()
    assert "name" in dialog.name_problem.text()
    assert dialog._examples is None
    dialog.name.setText("Fist")
    dialog.record.click()
    assert "already" in dialog.name_problem.text()


def test_cancelled_recording_saves_nothing(app: App, world: World, qtbot: QtBot) -> None:
    dialog = new_gesture(app)
    qtbot.waitUntil(lambda: app.engine.state is State.ON)
    dialog.reject()
    assert app.engine.state is State.OFF
    assert not (world.folder / "gestures.json").exists()


def test_rename_and_delete_in_the_settings(app: App, world: World) -> None:
    app.custom.add("Peace", numbers("peace"))
    app.store.change(app.store.now.with_choice(Mode.MUSIC, "custom-1", Action.PLAY_PAUSE))
    dialog = settings_of(app)
    dialog.rename_to("custom-1", "Fist")
    assert "already" in dialog.problem.text()
    dialog.rename_to("custom-1", "Victory")
    assert dialog.list.item(0).text() == "Victory"
    dialog.delete_number("custom-1")
    assert dialog.list.count() == 0
    assert json.loads((world.folder / "gestures.json").read_text()) == []
    assert "custom-1" not in saved(world).choices[Mode.MUSIC]


# Practice and setup never do anything real


def test_practice_does_nothing_real_and_puts_everything_back(
    app: App, world: World, qtbot: QtBot
) -> None:
    app.engine.set_mode(Mode.OFF)
    world.show(make_hand("palm"))
    app.window.try_gestures.click()
    dialog = app.live
    assert isinstance(dialog, PracticeDialog)
    qtbot.waitUntil(lambda: "Play/pause" in dialog.would.text())
    world.show(make_hand("pinch", y=0.6))
    qtbot.wait(600)
    world.show(make_hand("pinch", y=0.5))
    qtbot.waitUntil(lambda: "Volume" in dialog.would.text())
    dialog.accept()
    assert world.system.pressed == []
    assert world.system.volume == 0.5
    assert app.engine.state is State.OFF
    assert app.engine.controller.mode is Mode.OFF
    assert app.engine.controller.instead is None


def test_a_hold_that_began_in_practice_does_not_end_in_a_real_action(
    app: App, world: World, qtbot: QtBot
) -> None:
    app.window.button.click()
    qtbot.waitUntil(lambda: app.engine.state is State.ON)
    app.window.try_gestures.click()
    world.show(make_hand("palm"))
    qtbot.wait(1000)
    assert app.live
    app.live.accept()
    qtbot.wait(1000)  # Together longer than the hold time.
    assert world.system.pressed == []
    assert app.engine.state is State.ON, "the camera was on before"
    qtbot.waitUntil(lambda: world.system.pressed == [Key.PLAY_PAUSE])


def test_gestures_are_on_again_after_a_fist_in_practice(
    app: App, world: World, qtbot: QtBot
) -> None:
    app.window.button.click()
    app.window.try_gestures.click()
    dialog = app.live
    assert isinstance(dialog, PracticeDialog)
    world.show(make_hand("fist"))
    qtbot.waitUntil(lambda: "Gestures are off" in dialog.gesture.text())
    world.show()
    dialog.accept()
    qtbot.waitUntil(lambda: bool(app.engine.latest and app.engine.latest.status.enabled))


def test_whole_setup(app: App, world: World, qtbot: QtBot) -> None:
    app.open_setup()
    dialog = app.live
    assert isinstance(dialog, SetupDialog)
    assert dialog.pages.currentIndex() == WELCOME
    assert not dialog.preview.isVisible()
    assert app.engine.state is State.OFF

    dialog.next.click()
    assert dialog.pages.currentIndex() == CAMERA
    qtbot.waitUntil(lambda: dialog.preview.result is not None)
    dialog.camera.setCurrentIndex(1)
    dialog.camera.activated.emit(1)
    qtbot.waitUntil(lambda: [number for number, _ in world.opened][-1] == 1)

    dialog.next.click()
    assert dialog.pages.currentIndex() == DISTANCE
    world.show(make_hand("palm", size=0.25))
    qtbot.waitUntil(lambda: "Measured" in dialog.measured_text.text())
    assert saved(world).palm_size == pytest.approx(0.25, abs=0.01)
    assert app.engine.controller.setup.smallest_hand == pytest.approx(0.125, abs=0.01)

    dialog.next.click()
    assert dialog.pages.currentIndex() == PRACTICE
    qtbot.waitUntil(lambda: "done" in dialog.ticks[Gesture.OPEN_PALM].text())
    assert "done" not in dialog.ticks[Gesture.FIST].text()

    dialog.next.click()
    assert dialog.pages.currentIndex() == READY
    qtbot.waitUntil(lambda: app.engine.state is State.OFF)
    dialog.next.click()
    assert not dialog.isVisible()
    assert world.system.pressed == []
    assert saved(world).setup_done


def test_setup_without_a_camera_explains_it(app: App, world: World, qtbot: QtBot) -> None:
    from wavecontrol.camera import CameraError

    def no_camera() -> Camera:
        raise CameraError("No camera was found. Connect one, then try again.")

    world.cameras = []
    app.engine._open_camera = no_camera
    app.open_setup()
    dialog = app.live
    assert isinstance(dialog, SetupDialog)
    dialog.next.click()
    qtbot.waitUntil(lambda: "No camera was found" in dialog.preview.message)
    assert dialog.next.isEnabled(), "the setup can still be finished"


def test_closing_a_live_window_early_releases_the_camera(
    app: App, world: World, qtbot: QtBot
) -> None:
    app.open_setup()
    assert app.live
    assert isinstance(app.live, SetupDialog)
    app.live.next.click()
    qtbot.waitUntil(lambda: app.engine.state is State.ON)
    qtbot.keyClick(app.live, Qt.Key.Key_Escape)  # type: ignore[no-untyped-call]
    assert app.engine.state is State.OFF
    assert world.opened[0][1].released == 1


# Accessible for everyone


def contrast(first: str, second: str) -> float:
    """As defined by the WCAG accessibility rules."""

    def light(colour: str) -> float:
        parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    bright, dark = sorted((light(first), light(second)), reverse=True)
    return (bright + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("colour", [theme.RED, theme.GREY, theme.AMBER, theme.GREEN])
def test_white_text_is_easy_to_read(colour: str) -> None:
    assert contrast(theme.WHITE, colour) >= 4.5


def test_every_control_has_a_name_and_can_be_reached_with_the_keyboard(app: App) -> None:
    app.custom.add("Peace", numbers("peace"))
    dialogs: list[QWidget] = [app.window, settings_of(app)]
    dialogs.append(new_gesture(app))
    app.open_setup()
    assert app.live
    dialogs.append(app.live)
    controls = (QAbstractButton, QComboBox, QLineEdit, QListWidget, QSlider)
    checked = 0
    for dialog in dialogs:
        for control in dialog.findChildren(QWidget):
            if isinstance(control, (*controls, QProgressBar)) and not is_inside_qt(control):
                text = control.text() if isinstance(control, QAbstractButton) else ""
                assert text or control.accessibleName(), control
                if isinstance(control, controls):
                    assert control.focusPolicy() & Qt.FocusPolicy.TabFocus, control
                checked += 1
    assert checked > 40
    assert all(isinstance(dialog, QDialog) for dialog in dialogs[1:])


def is_inside_qt(control: QWidget) -> bool:
    """Parts that Qt adds itself, such as the arrows of a tab bar."""
    parent = control.parentWidget()
    return control.objectName().startswith("qt_") or (
        parent is not None and type(parent).__name__ in ("QTabBar", "QComboBox", "QListWidget")
    )


@pytest.mark.parametrize("choice", list(Theme))
def test_light_and_dark_mode_can_be_used(app: App, choice: Theme) -> None:
    app.store.change(replace(app.store.now, theme=choice))
    app.window.grab()
    settings_of(app).grab()


# The user's laptop is 1920x1080 at 150%, which leaves 1280x672. A small one is 1366x768 at 125%.
@pytest.mark.parametrize(("width", "height"), [(1280, 672), (1092, 566)])
def test_every_window_fits_on_a_small_screen(
    app: App, monkeypatch: pytest.MonkeyPatch, width: int, height: int
) -> None:
    space = QRect(0, 0, width, height)
    monkeypatch.setattr(QScreen, "availableGeometry", lambda _: space)
    app.custom.add("Peace", numbers("peace"))
    theme.fit_to_screen(app.window, 760, 720)
    windows: list[tuple[str, QWidget]] = [("main", app.window)]
    settings = settings_of(app)
    windows.append(("settings", settings))
    recorder = new_gesture(app)
    recorder.record.click()  # Shows a problem, which needs more room.
    theme.show_notice(recorder.warning, "A long warning that needs several lines. " * 4)
    recorder.keep.show()
    windows.append(("record", recorder))
    recorder.reject()
    app.open_practice()
    assert app.live
    windows.append(("practice", app.live))
    app.live.reject()
    app.open_setup()
    setup = app.live
    assert isinstance(setup, SetupDialog)
    for page in range(setup.pages.count()):
        setup.show_page(page)
        theme.show_notice(setup.measured_text, "Measured. Sit a little closer if you can.")
        windows.append((f"setup {page + 1}", setup))
        check_fit(f"setup {page + 1}", setup, space)
    for name, window in windows:
        check_fit(name, window, space)


def check_fit(name: str, window: QWidget, space: QRect) -> None:
    window.ensurePolished()
    needed = window.minimumSizeHint()
    room = (space.width() - 16, space.height() - 48)  # Without the frame and the title bar.
    assert needed.width() <= room[0], (name, needed, room)
    assert needed.height() <= room[1], (name, needed, room)
    assert window.width() <= room[0], (name, window.size(), room)
    assert window.height() <= room[1], (name, window.size(), room)
