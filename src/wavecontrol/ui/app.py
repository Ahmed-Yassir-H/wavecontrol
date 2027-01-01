"""Puts all parts together. The camera, Windows and the files can be replaced in tests."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QSystemTrayIcon

from wavecontrol.actions import ActionLog
from wavecontrol.camera import Camera
from wavecontrol.control import Controller, Setup
from wavecontrol.custom import CustomGestures
from wavecontrol.desktop import ActionRunner, DesktopActions
from wavecontrol.engine import Engine, State
from wavecontrol.settings import HandChoice, Settings, SettingsStore
from wavecontrol.tracking import HandTracker, Side
from wavecontrol.ui.background import Background
from wavecontrol.ui.live import PracticeDialog
from wavecontrol.ui.main_window import MainWindow
from wavecontrol.ui.settings_dialog import SettingsDialog, find_camera
from wavecontrol.ui.setup import SetupDialog
from wavecontrol.ui.theme import apply_text_size, apply_theme

SIDES: dict[HandChoice, Side | None] = {
    HandChoice.ANY: None,
    HandChoice.LEFT: "left",
    HandChoice.RIGHT: "right",
}


class Shortcut(Protocol):
    name: str
    works: bool

    def close(self) -> None: ...


@dataclass(frozen=True)
class Outside:
    """Everything that reaches the real computer."""

    open_camera: Callable[[int], Camera]
    list_cameras: Callable[[], list[str] | None]
    make_tracker: Callable[[], HandTracker]
    make_actions: Callable[[], DesktopActions]
    make_shortcut: Callable[[str, Callable[[], None]], Shortcut]
    folder: Path


class App(QObject):
    ended = Signal()

    def __init__(self, outside: Outside) -> None:
        super().__init__()
        self._outside = outside
        apply_text_size()
        self.store = SettingsStore(outside.folder / "settings.json")
        self.custom = CustomGestures(outside.folder / "gestures.json")
        self.log = ActionLog()
        self.runner = ActionRunner(outside.make_actions, self.log.report)
        # The camera stays off until the user turns it on.
        self.engine = Engine(
            self._open_camera,
            outside.make_tracker,
            Controller(self.runner, self.store.now.mode),
        )
        self.shortcut = outside.make_shortcut(self.store.now.shortcut, self.stop_everything)
        self.window = MainWindow(self.engine, self.log, self.runner)
        self.background = Background(self.engine, self.log)
        self.settings_dialog: SettingsDialog | None = None
        self.live: SetupDialog | PracticeDialog | None = None

        self._used = self.store.now
        self.store.listen(self._use)
        self._use(self.store.now)
        self.window.mode_chosen.connect(self._remember_mode)
        self.background.mode_chosen.connect(self._remember_mode)
        self.window.settings.clicked.connect(self.open_settings)
        self.window.try_gestures.clicked.connect(self.open_practice)
        self.window.background.clicked.connect(self.window.hide)
        # Without a tray icon there would be no way back to a hidden window.
        self.window.background.setEnabled(QSystemTrayIcon.isSystemTrayAvailable())
        self.window.closed.connect(self.ended)
        self.background.open_window.connect(self._show_window)
        self.background.quit_app.connect(self.window.close)

    def start(self) -> None:
        self.window.show()
        self.background.start()
        if not self.store.now.setup_done:
            self.open_setup()

    def stop_everything(self) -> None:
        """The emergency stop. It may be called from any thread."""
        self.engine.request_stop()
        self.runner.forget()

    def close(self) -> None:
        self.engine.stop()
        self.background.close()
        self.shortcut.close()
        self.runner.close()

    def _cameras(self) -> list[str]:
        return self._outside.list_cameras() or []

    def _open_camera(self) -> Camera:
        return self._outside.open_camera(find_camera(self.store.now, self._cameras()))

    def _use(self, settings: Settings) -> None:
        """Called at the start and after every change."""
        setup = Setup(
            limits=settings.limits(),
            gesture_map=settings.choices,
            side=SIDES[settings.hand],
            smallest_hand=settings.smallest_hand(),
            custom=self.custom,
        )
        if setup != self.engine.controller.setup:
            self.engine.controller.setup = setup
        apply_theme(settings.theme)
        names = {gesture.number: gesture.name for gesture in self.custom.all}
        self.window.show_custom_names(names)
        self.background.show_custom_names(names)
        self._show_shortcut()
        camera = (settings.camera, settings.camera_name)
        if camera != (self._used.camera, self._used.camera_name) and (
            self.engine.state is not State.OFF
        ):
            self.engine.stop()
            self.engine.start()
        self._used = settings

    def _remember_mode(self) -> None:
        self.store.change(replace(self.store.now, mode=self.engine.controller.mode))

    def _show_shortcut(self) -> None:
        name = self.shortcut.name
        self.window.shortcut.setText(
            f"Emergency stop from any app: {name}"
            if self.shortcut.works
            else f"Another program already uses {name}, so the emergency stop does not work. "
            "Choose other keys in the settings."
        )

    def change_shortcut(self, name: str) -> bool:
        """The old shortcut stays until the new one works, so there is always one."""
        new = self._outside.make_shortcut(name, self.stop_everything)
        if not new.works:
            new.close()
            return False
        old, self.shortcut = self.shortcut, new
        old.close()
        self._show_shortcut()
        return True

    def _show_window(self) -> None:
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def open_settings(self) -> None:
        dialog = SettingsDialog(
            self.window, self.engine, self.store, self.custom, self._cameras(), self.change_shortcut
        )
        dialog.setup_wanted.connect(self.open_setup)
        dialog.finished.connect(lambda: self._use(self.store.now))  # Names may have changed.
        self.settings_dialog = dialog
        dialog.setModal(True)
        dialog.open()

    def open_setup(self) -> None:
        self._open(SetupDialog(self.window, self.engine, self.store, self._cameras))

    def open_practice(self) -> None:
        names = {gesture.number: gesture.name for gesture in self.custom.all}
        self._open(PracticeDialog(self.window, self.engine, names))

    def _open(self, dialog: SetupDialog | PracticeDialog) -> None:
        self.live = dialog
        dialog.setModal(True)
        dialog.open()
