"""Carries out the allowed actions on the real computer.

There is one fixed key for each action, and no way to send any other key or to type text.
"""

import logging
import queue
import threading
import time
from collections.abc import Callable
from enum import Enum
from typing import Protocol

from wavecontrol.actions import Action, Command

log = logging.getLogger(__name__)


class Key(Enum):
    """The only keys that this app can press, with their Windows key codes."""

    PAGE_UP = 0x21
    PAGE_DOWN = 0x22
    NEXT_TRACK = 0xB0
    PREVIOUS_TRACK = 0xB1
    PLAY_PAUSE = 0xB3


SLIDE_KEYS = {Action.NEXT_SLIDE: Key.PAGE_DOWN, Action.PREVIOUS_SLIDE: Key.PAGE_UP}
MEDIA_KEYS = {
    Action.PLAY_PAUSE: Key.PLAY_PAUSE,
    Action.NEXT_TRACK: Key.NEXT_TRACK,
    Action.PREVIOUS_TRACK: Key.PREVIOUS_TRACK,
}

# Slide keys go to the window in front, so it must be one that can show slides.
SLIDE_APPS = frozenset(
    {
        *("powerpnt.exe", "soffice.bin", "soffice.exe", "simpress.exe"),
        *("acrobat.exe", "acrord32.exe", "sumatrapdf.exe", "foxitpdfreader.exe"),
        *("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"),
    }
)


class System(Protocol):
    """What the actions need from the computer. Tests use a fake one."""

    def app_in_front(self) -> str:
        """File name of the program whose window is in front, in small letters."""
        ...

    def is_modifier_held(self) -> bool:
        """True while Ctrl, Alt, Shift or the Windows key is down."""
        ...

    def press(self, key: Key) -> bool: ...

    def get_volume(self) -> float: ...

    def set_volume(self, volume: float) -> None: ...


class DesktopActions:
    def __init__(self, system: System) -> None:
        self._system = system

    def perform(self, command: Command) -> str | None:
        """Do it. Returns why it was not done, or None if all went well."""
        action = command.action
        if action is Action.POINTER:
            return None  # The interface draws the pointer.
        if action is Action.VOLUME:
            volume = self._system.get_volume() + command.change
            self._system.set_volume(min(1.0, max(0.0, volume)))
            return None
        # With Ctrl or Alt held, the same key would mean something else.
        if self._system.is_modifier_held():
            return "a key was held down"
        if action in SLIDE_KEYS:
            if self._system.app_in_front() not in SLIDE_APPS:
                return "click on your slides first"
            pressed = self._system.press(SLIDE_KEYS[action])
        else:
            pressed = self._system.press(MEDIA_KEYS[action])
        return None if pressed else "Windows did not accept the key"


# An action that waited longer than this would surprise the user.
TOO_OLD = 0.5
Report = Callable[[Command, str | None], None]


class ActionRunner:
    """Performs actions on their own thread, so a slow one never delays the hand tracking."""

    def __init__(
        self, make_actions: Callable[[], DesktopActions], report: Report, practice: bool = False
    ) -> None:
        self._make_actions = make_actions
        self._report = report
        self.practice = practice  # The interface may change this at any time.
        self._waiting: queue.Queue[tuple[float, Command] | None] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="actions", daemon=True)
        self._thread.start()

    def perform(self, command: Command) -> None:
        if command.action is Action.POINTER:
            return
        if self.practice:
            self._report(command, None)
        else:
            self._waiting.put((time.monotonic(), command))

    def forget(self) -> None:
        """Drop everything that has not been done yet."""
        while True:
            try:
                self._waiting.get_nowait()
            except queue.Empty:
                return

    def close(self) -> None:
        self.forget()
        self._waiting.put(None)
        self._thread.join(2)

    def _run(self) -> None:
        actions: DesktopActions | None = None
        while (item := self._waiting.get()) is not None:
            asked_at, command = item
            if time.monotonic() - asked_at > TOO_OLD:
                continue
            try:
                # Made here, because Windows ties the volume control to one thread.
                actions = actions or self._make_actions()
                problem = actions.perform(command)
            except Exception:
                log.exception("An action failed")
                actions = None  # Start fresh, for example after the speakers were changed.
                problem = "it did not work this time"
            self._report(command, problem)
