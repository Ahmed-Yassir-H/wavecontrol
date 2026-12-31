"""The only things WaveControl is allowed to do.

Every gesture ends in one of these actions. Settings can choose from this list but
never add to it, so a damaged or edited settings file cannot make the app do anything else.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, Protocol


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


@dataclass(frozen=True)
class Command:
    """One action, with the details that volume and pointer need."""

    action: Action
    # Volume only: how much louder or quieter. 0.1 means 10 percentage points louder.
    change: float = 0.0
    # Pointer only: place on the screen, from 0 to 1. None hides the pointer.
    position: tuple[float, float] | None = None


class ActionPerformer(Protocol):
    """Anything that can carry out a command: the real one or a fake."""

    def perform(self, command: Command) -> None: ...


class RecordingPerformer:
    """Writes commands down instead of doing them. Used by tests and the practice screen."""

    def __init__(self) -> None:
        self.commands: list[Command] = []

    def perform(self, command: Command) -> None:
        self.commands.append(command)

    @property
    def actions(self) -> list[Action]:
        return [command.action for command in self.commands]


class ActionLog:
    """The last few actions in words, for the interface. It never touches the computer."""

    NAMES: ClassVar[dict[Action, str]] = {
        Action.NEXT_SLIDE: "Next slide",
        Action.PREVIOUS_SLIDE: "Previous slide",
        Action.PLAY_PAUSE: "Play/pause",
        Action.NEXT_TRACK: "Next track",
        Action.PREVIOUS_TRACK: "Previous track",
    }

    def __init__(self, length: int = 4) -> None:
        self._length = length
        self._volume = 0.0
        self.count = 0
        # Replaced as a whole, never changed, because the interface reads it from another thread.
        self.lines: tuple[str, ...] = ()

    def perform(self, command: Command) -> None:
        self.report(command, None)

    def report(self, command: Command, problem: str | None) -> None:
        """Write down what was done, or why it was not done."""
        if command.action is Action.POINTER:
            return  # The interface draws the pointer.
        lines = self.lines
        if command.action is Action.VOLUME and problem is None:
            same = bool(lines) and lines[-1].startswith("Volume ")
            self._volume = command.change + (self._volume if same else 0.0)
            lines, text = lines[:-1] if same else lines, f"Volume {self._volume:+.0%}"
        else:
            text = self.NAMES.get(command.action, "Change volume")
            if problem:
                text = f"{text} not done: {problem}"
        self.lines = (*lines, text)[-self._length :]
        self.count += 1
