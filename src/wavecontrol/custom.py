"""Custom gestures: the user shows a hand shape, and a small model learns it on this computer.

Only hand-point numbers are kept, never pictures. The trained model is not saved either: the
usual file format for models can run hidden code when it is opened. Training again from the
numbers takes a fraction of a second.
"""

import threading
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import import_module
from math import cos, hypot, isfinite, radians, sin
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from wavecontrol.files import read_json, write_json
from wavecontrol.gestures import MIDDLE_KNUCKLE, WRIST, falls, read_hand
from wavecontrol.tracking import POINTS_PER_HAND, Hand

Numbers = tuple[float, ...]
NUMBER_COUNT = 2 * (POINTS_PER_HAND - 1)  # x and y of every point except the wrist.
EXAMPLES_NEEDED = 30
MOST_EXAMPLES = 200
MOST_GESTURES = 12
LONGEST_NAME = 30
# Distances are the average shift of a point, in palm sizes.
SMALLEST_LIMIT, BIGGEST_LIMIT = 0.12, 0.25
# Above this share of look-alikes, a new gesture is too similar to an old one.
TOO_SIMILAR = 0.2
BUILT_IN_AT = 0.6


def describe(hand: Hand, aspect: float) -> Numbers:
    """The shape of a hand, whatever its place, its size, and whether it is left or right.

    Direction is kept, because thumbs up and thumbs down are different gestures.
    """
    points = [(p.x * aspect, p.y) for p in hand.points]
    wrist, middle = points[WRIST], points[MIDDLE_KNUCKLE]
    size = max(hypot(middle[0] - wrist[0], middle[1] - wrist[1]), 1e-6)
    side = -1 if hand.side == "left" else 1
    return tuple(
        round(value, 4)
        for x, y in points[1:]
        for value in (side * (x - wrist[0]) / size, (y - wrist[1]) / size)
    )


def is_whole(hand: Hand) -> bool:
    """Points outside the picture are guesses, so such a hand is not a good example."""
    return all(0 <= p.x <= 1 and 0 <= p.y <= 1 for p in hand.points)


@dataclass(frozen=True)
class CustomGesture:
    number: str  # Never changes, so the chosen actions survive a new name.
    name: str
    examples: tuple[Numbers, ...]


@dataclass(frozen=True)
class LookAlike:
    name: str
    share: float  # Of the new examples that look like it.


class Recogniser:
    """Compares a hand with all examples. Never changed after training, so any thread may use it."""

    def __init__(self, gestures: Sequence[CustomGesture]) -> None:
        self._model: Any = None
        self._labels: list[str] = []
        self._limits: dict[str, float] = {}
        if not gestures:
            return
        # Loaded here, because it takes a moment and is only needed with custom gestures.
        from sklearn.neighbors import NearestNeighbors

        shapes, labels = [], []
        for gesture in gestures:
            examples = np.array(gesture.examples)
            self._limits[gesture.number] = _own_limit(examples)
            for degrees in (-10, 0, 10):  # People never hold a hand at exactly the same angle.
                shapes.append(_turn(examples, degrees))
                labels += [gesture.number] * len(examples)
        self._labels = labels
        self._model = NearestNeighbors(n_neighbors=5, algorithm="kd_tree")
        self._model.fit(np.concatenate(shapes))

    def recognise(self, numbers: Numbers) -> tuple[str | None, float]:
        """The gesture and how sure this is, from 0 to 1. None for an unknown shape."""
        if self._model is None:
            return None, 0.0
        distances, places = self._model.kneighbors(np.array([numbers]))
        # Every close example has a vote. Closer ones count more.
        votes: dict[str, float] = {}
        for distance, place in zip(distances[0], places[0], strict=True):
            label = self._labels[place]
            votes[label] = votes.get(label, 0.0) + 1 / (float(distance) + 1e-6)
        number = max(votes, key=lambda label: votes[label])
        share = votes[number] / sum(votes.values())
        # A shape far away from all examples is unknown, whatever the votes say.
        away = float(distances.mean()) / np.sqrt(POINTS_PER_HAND - 1)
        limit = self._limits[number]
        sure = min(share, falls(away, limit, 2 * limit))
        return (number, sure) if sure >= 0.5 else (None, sure)


def _turn(examples: NDArray[np.float64], degrees: float) -> NDArray[np.float64]:
    c, s = cos(radians(degrees)), sin(radians(degrees))
    points = examples.reshape(-1, 2) @ np.array([[c, s], [-s, c]])
    return points.reshape(examples.shape)


def _own_limit(examples: NDArray[np.float64]) -> float:
    """How different the user's own examples are. Careful users get a strict limit."""
    middle = np.median(examples, axis=0)
    away = np.linalg.norm(examples - middle, axis=1) / np.sqrt(POINTS_PER_HAND - 1)
    return float(np.clip(np.percentile(away, 95), SMALLEST_LIMIT, BIGGEST_LIMIT))


def look_alikes(
    hands: Sequence[Hand], aspect: float, existing: Sequence[CustomGesture], names: dict[str, str]
) -> list[LookAlike]:
    """Which gestures does a new one look like? The most similar comes first."""
    counts: dict[str, int] = {}
    recogniser = Recogniser(existing)
    custom_names = {gesture.number: gesture.name for gesture in existing}
    for hand in hands:
        scores = read_hand(hand, aspect).scores
        for gesture, score in scores.items():
            if score >= BUILT_IN_AT:
                counts[names[gesture]] = counts.get(names[gesture], 0) + 1
        number, _ = recogniser.recognise(describe(hand, aspect))
        if number:
            name = custom_names[number]
            counts[name] = counts.get(name, 0) + 1
    found = [LookAlike(name, count / len(hands)) for name, count in counts.items()]
    return sorted((f for f in found if f.share >= TOO_SIMILAR), key=lambda f: -f.share)


class CustomGestures:
    """The saved custom gestures and the model trained from them."""

    def __init__(self, path: Path) -> None:
        self._path = path
        content, damaged = read_json(path)
        self.all, wrong = _read(content)
        self.problem = (
            "Some custom gestures were damaged and could not be loaded."
            if damaged or wrong
            else None
        )
        self.recogniser = Recogniser(())
        self._train_in_background()

    def find(self, hand: Hand, aspect: float) -> tuple[str | None, float]:
        """Used by the controller. The model may be replaced at any time."""
        return self.recogniser.recognise(describe(hand, aspect)) if self.all else (None, 0.0)

    def _train_in_background(self) -> None:
        """Loading the learning library takes a second or two, and must not delay the window."""
        if self.all:
            threading.Thread(target=self._train, name="training", daemon=True).start()

    @staticmethod
    def get_ready() -> None:
        """Load the learning library early, while the user is still choosing a name."""
        threading.Thread(target=lambda: import_module("sklearn.neighbors"), daemon=True).start()

    def _train(self) -> None:
        self.recogniser = Recogniser(self.all)

    def name_problem(self, name: str, taken: Sequence[str], own: str | None = None) -> str | None:
        """Why this name cannot be used, or None."""
        name = name.strip()
        if not name:
            return "Type a name first."
        if len(name) > LONGEST_NAME:
            return f"Use at most {LONGEST_NAME} letters."
        others = [*taken, *(g.name for g in self.all if g.number != own)]
        if name.casefold() in (other.casefold() for other in others):
            return "Another gesture already has this name."
        return None

    def add(self, name: str, examples: Sequence[Numbers]) -> CustomGesture:
        if len(examples) < EXAMPLES_NEEDED:
            raise ValueError("not enough examples")
        if len(self.all) >= MOST_GESTURES:
            raise ValueError("too many gestures")
        used = [int(gesture.number.removeprefix("custom-")) for gesture in self.all]
        gesture = CustomGesture(
            f"custom-{max(used, default=0) + 1}", name.strip(), tuple(examples)[:MOST_EXAMPLES]
        )
        self._change((*self.all, gesture))
        return gesture

    def rename(self, number: str, name: str) -> None:
        self._change(
            tuple(
                CustomGesture(g.number, name.strip(), g.examples) if g.number == number else g
                for g in self.all
            )
        )

    def delete(self, number: str) -> None:
        """Its examples are gone from the file too."""
        self._change(tuple(gesture for gesture in self.all if gesture.number != number))

    def _change(self, gestures: tuple[CustomGesture, ...]) -> None:
        write_json(
            self._path,
            [{"number": g.number, "name": g.name, "examples": g.examples} for g in gestures],
        )
        self.all = gestures
        self._train()


def _read(content: Any) -> tuple[tuple[CustomGesture, ...], bool]:
    """Read what is right, and say whether anything was wrong."""
    if content is None:
        return (), False
    if not isinstance(content, list):
        return (), True
    good: dict[str, CustomGesture] = {}
    for item in content[:MOST_GESTURES]:
        gesture = _read_one(item)
        if gesture and gesture.number not in good:
            good[gesture.number] = gesture
    return tuple(good.values()), len(good) != len(content)


def _read_one(item: Any) -> CustomGesture | None:
    try:
        number, name, examples = item["number"], item["name"], item["examples"]
        shapes = tuple(tuple(float(value) for value in example) for example in examples)
    except (KeyError, TypeError, ValueError):
        return None
    is_good = (
        isinstance(number, str)
        and number.startswith("custom-")
        and number.removeprefix("custom-").isdecimal()
        and len(number) <= 13
        and isinstance(name, str)
        and 0 < len(name) <= LONGEST_NAME
        and EXAMPLES_NEEDED <= len(shapes) <= MOST_EXAMPLES
        and all(len(shape) == NUMBER_COUNT for shape in shapes)
        and all(isfinite(value) and abs(value) < 100 for shape in shapes for value in shape)
    )
    return CustomGesture(number, name, shapes) if is_good else None


class Examples:
    """Collects examples while the user shows a gesture twice.

    People hold a shape a little differently each time. In our recordings, a shape that was shown
    on two occasions was recognised far more often later than one that was shown once.
    """

    BETWEEN = 0.08  # Seconds. Pictures right after each other are almost the same.
    AWAY = 0.4  # Seconds without a hand, between the first and the second time.

    def __init__(self) -> None:
        self.hands: list[Hand] = []
        self._last = float("-inf")
        self._gone_since: float | None = None
        self._was_lowered = False

    def offer(self, time: float, hands: Sequence[Hand]) -> str | None:
        """Take one example if it is a good one. Returns what the user should do, or None."""
        if self.must_lower:
            if hands:
                self._gone_since = None
            elif self._gone_since is None:
                self._gone_since = time
            elif time - self._gone_since >= self.AWAY:
                self._was_lowered = True
            if self.must_lower:
                return "Good. Now lower your hand until it is out of the picture."
        if self._was_lowered and not hands:
            return "Now show the same gesture again."
        if not hands:
            return "No hand in view."
        if len(hands) > 1:
            return "Show only one hand."
        if not is_whole(hands[0]):
            return "Keep your whole hand in the picture."
        if time - self._last >= self.BETWEEN and not self.done:
            self._last = time
            self.hands.append(hands[0])
        return None

    @property
    def must_lower(self) -> bool:
        return len(self.hands) == EXAMPLES_NEEDED // 2 and not self._was_lowered

    @property
    def done(self) -> bool:
        return len(self.hands) >= EXAMPLES_NEEDED

    @property
    def progress(self) -> float:
        return len(self.hands) / EXAMPLES_NEEDED
