"""What is kept about a volunteer, and the steps of the test. No names, pictures or hand points.

The files are in the volunteers folder, which Git ignores and the push check forbids.
"""

import json
import random
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from wavecontrol.files import write_json
from wavecontrol.gestures import Gesture

FOLDER = Path(__file__).resolve().parents[1] / "volunteers"
NOTHING = "nothing"


class Group(StrEnum):
    """A person stays in one group forever, so nobody is used for both improving and testing."""

    TEST = "test"  # Only for the final numbers.
    TUNING = "tuning"  # For finding and fixing problems.
    DEVELOPER = "developer"  # Never counted.


LIGHT = ("bright", "normal", "dim")
BACKGROUND = ("plain", "busy")
HAND = ("right", "left")
ON_HAND = ("nothing", "jewellery, henna or tattoo")


@dataclass(frozen=True)
class Trial:
    asked: str
    seen: str  # The first gesture that did something, or "nothing".
    seconds: float | None  # From the word NOW until then. Includes the person's own reaction.


@dataclass(frozen=True)
class Session:
    person: str  # Only a number, such as P07.
    group: Group
    month: str  # No exact date, so that nobody can look up who was there.
    version: str  # Which version of the app.
    light: str
    background: str
    hand: str
    on_hand: str
    trials: tuple[Trial, ...]
    everyday_seconds: float
    everyday: dict[str, int] = field(default_factory=dict)  # Gestures that fired by mistake.
    pictures_per_second: float = 0.0
    delay_ms: float = 0.0
    slow_delay_ms: float = 0.0  # 95% of the pictures were faster than this.


def session_from(content: dict[str, Any]) -> Session:
    trials = tuple(Trial(**trial) for trial in content["trials"])
    values: dict[str, Any] = content | {"trials": trials, "group": Group(content["group"])}
    session = Session(**values)
    names = {*map(str, Gesture), NOTHING}
    if not all(trial.asked in names and trial.seen in names for trial in trials):
        raise ValueError("unknown gesture")
    return session


def load(folder: Path = FOLDER) -> list[Session]:
    sessions = [
        session_from(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(folder.glob("P*.json"))
    ]
    groups: dict[str, Group] = {}
    for session in sessions:
        if groups.setdefault(session.person, session.group) is not session.group:
            raise ValueError(f"{session.person} is in two groups")
    return sessions


def save(session: Session, folder: Path = FOLDER) -> Path:
    for old in load(folder):
        if old.person == session.person and old.group is not session.group:
            raise ValueError(f"{session.person} is already in the group {old.group}")
    number = 1
    while (path := folder / f"{session.person}-{number}.json").exists():
        number += 1
    write_json(path, asdict(session))
    return path


def next_person(sessions: Sequence[Session]) -> str:
    used = [int(session.person[1:]) for session in sessions]
    return f"P{max(used, default=0) + 1:02}"


# The steps of the test

ASK = {
    Gesture.SWIPE_RIGHT: "Swipe to the RIGHT",
    Gesture.SWIPE_LEFT: "Swipe to the LEFT",
    Gesture.OPEN_PALM: "Raise an OPEN PALM and hold it still",
    Gesture.PINCH: "PINCH thumb and index finger, and move up or down",
    Gesture.POINT: "POINT with your index finger",
    Gesture.FIST: "Raise a FIST and hold it",
}
EVERYDAY = (
    "Read this aloud: The weather today is mild, and the birds are singing in the trees.",
    "Scratch your face and touch your hair",
    "Drink something, or pretend to",
    "Type on the keyboard, or pretend to",
    "Explain how you make tea, and use your hands",
    "Rest your chin on your hand",
    "Look something up on your phone",
    "Wave to a friend",
)
REST_SECONDS, READY_SECONDS, NOW_SECONDS = 2.5, 1.5, 6.0
# Volume and laser send many signals. Signals this close together belong to one gesture.
SAME_GESTURE = 1.0


@dataclass(frozen=True)
class Step:
    text: str
    seconds: float
    asked: str | None = None
    is_everyday: bool = False


def make_steps(repeats: int, everyday_seconds: float, seed: int) -> list[Step]:
    """All gestures in a random order, so that nobody knows what comes next."""
    wanted = [gesture for gesture in ASK for _ in range(repeats)]
    random.Random(seed).shuffle(wanted)  # noqa: S311 - only for the order
    steps = []
    for gesture in wanted:
        steps.append(Step("Lower your hand out of the picture", REST_SECONDS))
        steps.append(Step(f"Get ready: {ASK[gesture]}", READY_SECONDS))
        steps.append(Step(f"NOW: {ASK[gesture]}", NOW_SECONDS, asked=gesture))
    steps.append(Step("Lower your hand", REST_SECONDS))
    for text in EVERYDAY:
        steps.append(Step(text, everyday_seconds / len(EVERYDAY), is_everyday=True))
    return steps


class TestRun:
    """Goes through the steps and writes down what the app saw. The clock is given from outside."""

    __test__ = False  # Not a test for pytest.

    def __init__(self, steps: Sequence[Step]) -> None:
        self._steps = steps
        self._index = 0
        self._began: float | None = None
        self._seen: tuple[str, float] | None = None
        self._began_at: dict[str, float] = {}  # When each gesture started, and its last signal.
        self._last_signal: dict[str, float] = {}
        self.trials: list[Trial] = []
        self.everyday: dict[str, int] = {}
        self.everyday_seconds = 0.0

    @property
    def step(self) -> Step | None:
        return self._steps[self._index] if self._index < len(self._steps) else None

    @property
    def progress(self) -> float:
        return self._index / len(self._steps)

    def left(self, now: float) -> float:
        step = self.step
        if step is None or self._began is None:
            return 0.0
        return max(0.0, step.seconds - (now - self._began))

    def saw(self, gesture: str, now: float) -> None:
        """The app reacted to a gesture."""
        is_new = now - self._last_signal.get(gesture, float("-inf")) > SAME_GESTURE
        self._last_signal[gesture] = now
        if is_new:
            self._began_at[gesture] = now
        step = self.step
        if step is None or self._began is None:
            return
        if step.asked and self._seen is None:
            # The end of the gesture before is not an answer.
            is_leftover = self._began_at[gesture] < self._began and gesture != step.asked
            if not is_leftover:
                self._seen = (gesture, now - self._began)
        elif step.is_everyday and is_new:
            self.everyday[gesture] = self.everyday.get(gesture, 0) + 1

    def tick(self, now: float) -> bool:
        """Call this often. True when a new step begins."""
        step = self.step
        if step is None:
            return False
        if self._began is None:
            self._began = now
            return True
        # A gesture that was seen ends its step early, so that nobody has to wait.
        enough = step.asked and self._seen and now - self._began > self._seen[1] + 0.5
        if now - self._began < step.seconds and not enough:
            return False
        if step.asked:
            seen, seconds = self._seen or (NOTHING, None)
            self.trials.append(
                Trial(step.asked, seen, None if seconds is None else round(seconds, 2))
            )
        if step.is_everyday:
            self.everyday_seconds += now - self._began
        self._index += 1
        self._began, self._seen = now, None
        return True
