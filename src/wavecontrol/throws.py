"""Notices a thrown swipe: a relaxed or closed hand opens while it moves fast sideways.

Most people swipe like this, but it is hard to describe with fixed limits. So this detector was
learned from examples: see scripts/train_throws.py and docs/results.md. It is a list of small
decision trees ("is the hand faster than this? were the fingers closed before?"), and each tree
adds a little to the answer. They are saved as plain numbers that cannot run any code.

Learned from the training people of IPN HandS by Benitez-Garcia et al., licence CC BY 4.0.
"""

import json
from collections import deque
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from math import exp, isfinite
from typing import Any

import numpy as np
from numpy.typing import NDArray

from wavecontrol.gestures import Gesture, Reading

MODEL_FILE = "throws.json"
REMEMBER = 1.0  # Seconds.
FAST = 1.8  # Palm sizes per second. Slower movements are never a throw.
SPEED_OVER = 0.1
LONGEST_GAP = 0.25  # Without a hand for longer than this, the path is broken.

# The path is described by where the hand was this long ago, and its shape by fewer moments.
PATH_LAGS = (0.07, 0.14, 0.21, 0.3, 0.4, 0.5, 0.65, 0.8)
SHAPE_LAGS = (0.0, 0.14, 0.3, 0.5)
SHAPE = (
    *("index tip ahead", "index tip below", "middle tip below", "least straight finger"),
    *("index finger straight", "middle or ring finger straight", "thumb gap", "palm width"),
)
NAMES = (
    *("speed", "seen for"),
    *(f"{what}, {lag} s ago" for lag in PATH_LAGS for what in ("moved ahead", "moved down")),
    *(f"{what}, {lag} s ago" for lag in SHAPE_LAGS for what in SHAPE),
    *("moved ahead in 0.5 s", "turned back in 0.5 s", "travelled in 0.5 s", "height in 0.5 s"),
)

# The columns of a path.
TIME, X, Y, SIZE, INDEX_X, INDEX_Y, MIDDLE_Y, LEAST, INDEX, OTHERS, GAP, WIDTH = range(12)
Path = NDArray[np.float64]


def as_row(time: float, reading: Reading, aspect: float) -> tuple[float, ...]:
    reach = reading.reach
    return (
        *(time, reading.x, reading.y, reading.size),
        *(reading.pointing_at[0] * aspect, reading.pointing_at[1], reading.fingertip[1]),
        *(min(reach), reach[0], max(reach[1:3]), reading.gap, reading.palm_width),
    )


def fast_direction(path: Path) -> tuple[int, float] | None:
    """1 or -1 while the hand moves fast to the right or left, and the speed. Otherwise None."""
    now = path[-1]
    earlier = path[path[:, TIME] <= now[TIME] - SPEED_OVER]
    if not len(earlier) or now[TIME] - earlier[-1, TIME] > LONGEST_GAP:
        return None
    passed = now[TIME] - earlier[-1, TIME]
    speed = float((now[X] - earlier[-1, X]) / passed / np.median(path[-12:, SIZE]))
    return (1 if speed > 0 else -1, abs(speed)) if abs(speed) >= FAST else None


def describe(path: Path, direction: int, speed: float) -> NDArray[np.float64]:
    """The last second in numbers, in the order of NAMES. Lengths are in palm sizes.

    Everything is turned so that the hand moves ahead. So left and right are learned together.
    The place and the size of the hand are left out, because they depend on the camera.
    """
    now = path[-1]
    size = float(np.median(path[-12:, SIZE]))

    def ago(column: int, lags: tuple[float, ...]) -> NDArray[np.float64]:
        moments = now[TIME] - np.array(lags)
        return np.asarray(np.interp(moments, path[:, TIME], path[:, column]), np.float64)

    ahead = direction * (now[X] - ago(X, PATH_LAGS)) / size
    down = (now[Y] - ago(Y, PATH_LAGS)) / size
    x, y = ago(X, SHAPE_LAGS), ago(Y, SHAPE_LAGS)
    shape = (
        direction * (ago(INDEX_X, SHAPE_LAGS) - x) / size,
        (ago(INDEX_Y, SHAPE_LAGS) - y) / size,
        (ago(MIDDLE_Y, SHAPE_LAGS) - y) / size,
        *(ago(column, SHAPE_LAGS) for column in (LEAST, INDEX, OTHERS, GAP, WIDTH)),
    )
    recent = path[path[:, TIME] >= now[TIME] - 0.5]
    line = direction * recent[:, X] / size
    return np.array(
        [
            speed,
            # Rounded, because tiny differences in the clock say nothing about the hand.
            round(float(now[TIME] - path[0, TIME]), 2),
            *np.stack([ahead, down], axis=1).ravel(),
            *np.stack(shape, axis=1).ravel(),
            line[-1] - line.min(),
            line.max() - line[-1],
            np.abs(np.diff(line)).sum(),
            np.ptp(recent[:, Y]) / size,
        ]
    )


@dataclass(frozen=True)
class Tree:
    """A node asks: is this number at most the limit? Then it goes left, and otherwise right.

    A node that asks nothing has -1 as its number, and gives its value.
    """

    number: tuple[int, ...]
    limit: tuple[float, ...]
    left: tuple[int, ...]
    right: tuple[int, ...]
    value: tuple[float, ...]

    def answer(self, numbers: list[float]) -> float:
        node = 0
        while (number := self.number[node]) >= 0:
            node = self.left[node] if numbers[number] <= self.limit[node] else self.right[node]
        return self.value[node]


@dataclass(frozen=True)
class ThrowModel:
    start: float
    trees: tuple[Tree, ...]

    def sure(self, numbers: NDArray[np.float64]) -> float:
        """How sure it is that this is a throw, from 0 to 1."""
        values = numbers.tolist()
        return 1 / (1 + exp(-self.start - sum(tree.answer(values) for tree in self.trees)))


def read_model(content: Any) -> ThrowModel:
    """Every tree is checked, so that a damaged file cannot lead to an endless search."""
    if content["names"] != list(NAMES):
        raise ValueError("the model was made for other numbers")
    trees = []
    for item in content["trees"]:
        tree = Tree(*(tuple(item[key]) for key in ("number", "limit", "left", "right", "value")))
        size = len(tree.number)
        for node, number in enumerate(tree.number):
            leads_on = node < tree.left[node] < size and node < tree.right[node] < size
            if not (number == -1 or (0 <= number < len(NAMES) and leads_on)):
                raise ValueError("the model is damaged")
        if not all(isfinite(value) for value in (*tree.limit, *tree.value)):
            raise ValueError("the model is damaged")
        trees.append(tree)
    return ThrowModel(float(content["start"]), tuple(trees))


@cache
def shipped_model() -> ThrowModel:
    text = files("wavecontrol").joinpath(MODEL_FILE).read_text(encoding="utf-8")
    return read_model(json.loads(text))


class ThrowDetector:
    def __init__(self, sure_enough: float, model: ThrowModel | None = None) -> None:
        self._sure_enough = sure_enough
        self._model = model or shipped_model()
        self._rows: deque[tuple[float, ...]] = deque()

    def reset(self) -> None:
        self._rows.clear()

    def update(self, time: float, reading: Reading | None, aspect: float) -> Gesture | None:
        """One very sure picture is enough. The controller makes sure that it only counts once."""
        if self._rows and time - self._rows[-1][TIME] > LONGEST_GAP:
            self.reset()
        if reading is None:
            return None
        self._rows.append(as_row(time, reading, aspect))
        while time - self._rows[0][TIME] > REMEMBER:
            self._rows.popleft()
        if len(self._rows) < 3:
            return None
        path = np.array(self._rows)
        fast = fast_direction(path)
        if fast is None:
            return None
        direction, speed = fast
        if self._model.sure(describe(path, direction, speed)) < self._sure_enough:
            return None
        return Gesture.SWIPE_RIGHT if direction > 0 else Gesture.SWIPE_LEFT
