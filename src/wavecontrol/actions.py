"""The only things WaveControl is allowed to do.

Every gesture ends in one of these actions. Settings can choose from this list but
never add to it, so a damaged or edited settings file cannot make the app do anything else.
"""

from enum import StrEnum
from typing import Protocol


class Action(StrEnum):
    NEXT_SLIDE = "next_slide"
    PREVIOUS_SLIDE = "previous_slide"
    PLAY_PAUSE = "play_pause"
    NEXT_TRACK = "next_track"
    PREVIOUS_TRACK = "previous_track"
    VOLUME = "volume"
    POINTER = "pointer"


def parse_action(text: object) -> Action | None:
    """Turn saved text into an action, or None if it is not on the list."""
    return next((action for action in Action if action.value == text), None)


class ActionPerformer(Protocol):
    """Anything that can carry out an action: the real one or a fake."""

    def perform(self, action: Action) -> None: ...


class RecordingPerformer:
    """Writes actions down instead of doing them. Used by tests and the practice screen."""

    def __init__(self) -> None:
        self.performed: list[Action] = []

    def perform(self, action: Action) -> None:
        self.performed.append(action)
