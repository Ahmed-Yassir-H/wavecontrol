"""The user's choices. Every value is checked when it is read, one by one.

A damaged or edited file can never stop the app or add an action: a wrong value is replaced by
the normal one, and the rest is kept.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Any

from wavecontrol.actions import Action, parse_action
from wavecontrol.control import DEFAULT_MAP, Limits, Mode
from wavecontrol.files import read_json, write_json
from wavecontrol.gestures import Gesture
from wavecontrol.main_hand import SMALLEST
from wavecontrol.swipes import SwipeRules


class HandChoice(StrEnum):
    ANY = "any"
    LEFT = "left"
    RIGHT = "right"


class Theme(StrEnum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


SENSITIVITIES = range(1, 6)
NORMAL_SENSITIVITY = 3
SHORTCUT = re.compile(r"Ctrl\+(?:Alt|Shift)\+[A-Z]")
CUSTOM = re.compile(r"custom-[0-9]{1,6}")

# Gestures that happen once can start any action that happens once. A pinch gives an amount and
# pointing gives a place, so they fit only one action each. The fist always means on and off.
ONCE = (
    Action.NEXT_SLIDE,
    Action.PREVIOUS_SLIDE,
    Action.PLAY_PAUSE,
    Action.NEXT_TRACK,
    Action.PREVIOUS_TRACK,
)
MODES_WITH_GESTURES = (Mode.SLIDES, Mode.MUSIC)
Choices = Mapping[Mode, Mapping[str, Action]]


def possible_actions(gesture: str) -> tuple[Action, ...]:
    if gesture == Gesture.PINCH:
        return (Action.VOLUME,)
    if gesture == Gesture.POINT:
        return (Action.POINTER,)
    if gesture == Gesture.FIST:
        return ()
    return ONCE


@dataclass(frozen=True)
class Settings:
    camera: int = 0
    camera_name: str = ""
    mode: Mode = Mode.SLIDES
    hand: HandChoice = HandChoice.ANY
    sensitivity: int = NORMAL_SENSITIVITY
    theme: Theme = Theme.SYSTEM
    shortcut: str = "Ctrl+Alt+X"
    # How big the user's palm looks at the normal distance, in picture heights. From the setup.
    palm_size: float | None = None
    setup_done: bool = False
    choices: Choices = field(default_factory=lambda: normal_choices())

    def with_choice(self, mode: Mode, gesture: str, action: Action | None) -> "Settings":
        """Let a gesture do another action, or nothing."""
        if action is not None and action not in possible_actions(gesture):
            raise ValueError(f"{gesture} cannot do {action}")
        choices = {m: dict(gestures) for m, gestures in self.choices.items()}
        choices[mode].pop(gesture, None)
        if action is not None:
            choices[mode][gesture] = action
        return replace(self, choices=choices)

    def without_gesture(self, gesture: str) -> "Settings":
        settings = self
        for mode in MODES_WITH_GESTURES:
            settings = settings.with_choice(mode, gesture, None)
        return settings

    def limits(self) -> Limits:
        """Higher sensitivity means shorter holds and smaller swipes, but more accidents."""
        factor = {1: 1.5, 2: 1.2, 3: 1.0, 4: 0.85, 5: 0.7}[self.sensitivity]
        normal, swipes = Limits(), SwipeRules()
        return replace(
            normal,
            confidence=min(0.75, normal.confidence * (1 + (factor - 1) / 2)),
            palm_hold=normal.palm_hold * factor,
            fist_hold=normal.fist_hold * factor,
            palm_hold_in_view=normal.palm_hold_in_view * factor,
            fist_hold_in_view=normal.fist_hold_in_view * factor,
            pinch_hold=normal.pinch_hold * factor,
            point_hold=normal.point_hold * factor,
            custom_hold=normal.custom_hold * factor,
            swipes=replace(swipes, distance=swipes.distance * factor),
            throw_sure=min(0.95, normal.throw_sure * (1 + (factor - 1) / 3)),
        )

    def smallest_hand(self) -> float:
        """Hands much smaller than the user's own belong to people further away."""
        return max(SMALLEST, 0.5 * self.palm_size) if self.palm_size else SMALLEST


def normal_choices() -> dict[Mode, dict[str, Action]]:
    return {mode: {str(g): a for g, a in DEFAULT_MAP[mode].items()} for mode in MODES_WITH_GESTURES}


def as_json(settings: Settings) -> dict[str, Any]:
    return {
        "camera": settings.camera,
        "camera_name": settings.camera_name,
        "mode": settings.mode,
        "hand": settings.hand,
        "sensitivity": settings.sensitivity,
        "theme": settings.theme,
        "shortcut": settings.shortcut,
        "palm_size": settings.palm_size,
        "setup_done": settings.setup_done,
        "choices": {mode: dict(gestures) for mode, gestures in settings.choices.items()},
    }


def from_json(content: Any) -> tuple[Settings, list[str]]:
    """Read what is right. Also returns the names of values that were wrong."""
    if not isinstance(content, dict):
        return Settings(), ["everything"]
    good: dict[str, Any] = {}
    wrong: list[str] = []

    def take(name: str, read: Callable[[Any], Any]) -> None:
        if name in content:
            try:
                good[name] = read(content[name])
            except (ValueError, TypeError, KeyError, AttributeError):
                wrong.append(name)

    take("camera", lambda v: _number(v, 0, 63, int))
    take("camera_name", lambda v: _text(v, 200))
    take("mode", Mode)
    take("hand", HandChoice)
    take("sensitivity", lambda v: _number(v, SENSITIVITIES[0], SENSITIVITIES[-1], int))
    take("theme", Theme)
    take("shortcut", _shortcut)
    take("palm_size", lambda v: None if v is None else _number(v, 0.02, 1.0, float))
    take("setup_done", _yes_or_no)
    take("choices", _choices)
    return Settings(**good), wrong


def _number(value: Any, low: float, high: float, kind: type) -> Any:
    # True and False count as numbers in Python, but not here.
    allowed = (int, float) if kind is float else (int,)
    if isinstance(value, bool) or not isinstance(value, allowed) or not low <= value <= high:
        raise ValueError
    return kind(value)


def _text(value: Any, longest: int) -> str:
    if not isinstance(value, str) or len(value) > longest:
        raise ValueError
    return value


def _yes_or_no(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError
    return value


def _shortcut(value: Any) -> str:
    if not SHORTCUT.fullmatch(_text(value, 20)):
        raise ValueError
    return str(value)


def _choices(value: Any) -> dict[Mode, dict[str, Action]]:
    choices: dict[Mode, dict[str, Action]] = {}
    for mode in MODES_WITH_GESTURES:
        choices[mode] = {}
        for gesture, name in value[mode].items():
            action = parse_action(name)
            known = gesture in set(Gesture) or CUSTOM.fullmatch(gesture)
            if known and action in possible_actions(gesture) and action is not None:
                choices[mode][gesture] = action
    return choices


class SettingsStore:
    """Holds the settings of today, saves every change, and tells others about it."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._listeners: list[Callable[[Settings], None]] = []
        self.problem: str | None = None
        content, damaged = read_json(path)
        if damaged:
            self.now = Settings()
            self.problem = "Your settings file was damaged, so the normal settings are used."
        elif content is None:
            self.now = Settings()
        else:
            self.now, wrong = from_json(content)
            if wrong:
                self.problem = f"Some settings were not valid and were reset: {', '.join(wrong)}."

    def listen(self, listener: Callable[[Settings], None]) -> None:
        self._listeners.append(listener)

    def change(self, settings: Settings) -> None:
        if settings == self.now:
            return
        self.now = settings
        try:
            write_json(self._path, as_json(settings))
            self.problem = None
        except OSError:
            self.problem = "Your settings could not be saved. They work until you close the app."
        for listener in self._listeners:
            listener(settings)
