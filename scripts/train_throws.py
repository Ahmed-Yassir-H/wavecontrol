"""Teaches the throw detector from the training people of IPN HandS.

Usage: uv run python scripts/train_throws.py            check it on people it did not learn from
       uv run python scripts/train_throws.py --save     and write src/wavecontrol/throws.json

It never opens the test people. The data is by Benitez-Garcia et al., licence CC BY 4.0.
"""

import argparse
import json
import random
from collections import deque
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from evaluate import WORKERS
from ipn_data import (
    ASPECT,
    NOTHING,
    THROW_LEFT,
    THROW_RIGHT,
    Segment,
    Video,
    is_complete,
    read_split,
)
from wavecontrol import throws
from wavecontrol.main_hand import MainHand
from wavecontrol.throws import NAMES, ThrowModel, as_row, describe, fast_direction, read_model

TARGET = Path(throws.__file__).with_name(throws.MODEL_FILE)
GROUPS = 5
# Chosen by comparing five versions on training people that each had not learned from.
SETTINGS: dict[str, Any] = {
    "max_iter": 300,
    "max_leaf_nodes": 16,
    "learning_rate": 0.05,
    "min_samples_leaf": 25,
    "l2_regularization": 3.0,
    "max_features": 0.3,
    "random_state": 0,
}
THROW, NO_THROW, UNCLEAR = 1, 0, -1
COOLDOWN, BACK_COOLDOWN = 1.2, 3.0  # Like in the app.
LATE = 0.5  # Like in docs/scoring.md.


@dataclass
class Moments:
    """All moments of one video in which the hand moved fast sideways."""

    person: str
    segments: tuple[Segment, ...]
    times: NDArray[np.float64]
    directions: NDArray[np.int64]
    numbers: NDArray[np.float64]
    labels: NDArray[np.int64]
    sure: NDArray[np.float64]


def find_moments(video: Video, every: int) -> Moments:
    """Every is 1 for all pictures, or 2 for a camera that is half as fast."""
    main_hand = MainHand()
    rows: deque[tuple[float, ...]] = deque()
    times, directions, numbers = [], [], []
    for index, (time, hands) in enumerate(video.pictures()):
        if index % every:
            continue
        reading = main_hand.choose(time, hands, ASPECT)
        if rows and time - rows[-1][0] > throws.LONGEST_GAP:
            rows.clear()
        if reading is None:
            continue
        rows.append(as_row(time, reading, ASPECT))
        while time - rows[0][0] > throws.REMEMBER:
            rows.popleft()
        if len(rows) < 3:
            continue
        path = np.array(rows)
        fast = fast_direction(path)
        if fast:
            times.append(time)
            directions.append(fast[0])
            numbers.append(describe(path, *fast))
    labels = [label(video.segments, t, d) for t, d in zip(times, directions, strict=True)]
    return Moments(
        video.person,
        video.segments,
        np.array(times, np.float64),
        np.array(directions, np.int64),
        np.array(numbers, np.float64).reshape(len(times), len(NAMES)),
        np.array(labels, np.int64),
        np.zeros(len(times)),
    )


def label(segments: Sequence[Segment], time: float, direction: int) -> int:
    for segment in segments:
        if segment.gesture in (THROW_LEFT, THROW_RIGHT):
            wanted = 1 if segment.gesture == THROW_RIGHT else -1
            if segment.start <= time < segment.end + 0.15:
                return THROW if direction == wanted else NO_THROW
            if segment.end <= time < segment.end + 0.4:
                return UNCLEAR  # The end of a throw, or the hand coming back.
    return NO_THROW


def find_all_moments(videos: Sequence[Video]) -> list[Moments]:
    """First all videos at full speed, and then all of them with every second picture."""
    with ProcessPoolExecutor(WORKERS) as pool:
        return [
            moments
            for every in (1, 2)
            for moments in pool.map(partial(find_moments, every=every), videos, chunksize=4)
        ]


def groups_of_people(items: Sequence[Video] | Sequence[Moments]) -> list[set[str]]:
    """Whole people, never single videos."""
    people = sorted({item.person for item in items})
    random.Random(1).shuffle(people)  # noqa: S311 - only for a fair draw
    return [set(people[group::GROUPS]) for group in range(GROUPS)]


def learn(moments: Sequence[Moments]) -> Any:
    from sklearn.ensemble import HistGradientBoostingClassifier

    numbers = np.concatenate([m.numbers for m in moments])
    labels = np.concatenate([m.labels for m in moments])
    clear = labels != UNCLEAR
    return HistGradientBoostingClassifier(**SETTINGS).fit(numbers[clear], labels[clear])


def as_json(model: Any, people: int) -> dict[str, Any]:
    """Only numbers. A saved scikit-learn model could run hidden code when it is opened."""
    trees = []
    for (predictor,) in model._predictors:
        nodes = predictor.nodes
        ends = nodes["is_leaf"].astype(bool)
        trees.append(
            {
                "number": np.where(ends, -1, nodes["feature_idx"]).tolist(),
                "limit": [
                    0.0 if end else float(limit)  # Not rounded: that changes some answers.
                    for end, limit in zip(ends, nodes["num_threshold"], strict=True)
                ],
                "left": nodes["left"].tolist(),
                "right": nodes["right"].tolist(),
                "value": [
                    round(float(value), 6) if end else 0.0
                    for end, value in zip(ends, nodes["value"], strict=True)
                ],
            }
        )
    return {
        "about": "Throw detector of WaveControl, made by scripts/train_throws.py",
        "data": "Training list of IPN HandS by Benitez-Garcia et al., CC BY 4.0, "
        "https://github.com/GibranBenitez/IPN-hand",
        "people": people,
        "names": list(NAMES),
        "start": float(model._baseline_prediction.ravel()[0]),
        "trees": trees,
    }


def readable(model: Any, people: int = 0) -> ThrowModel:
    """The detector as the app would read it."""
    return read_model(json.loads(json.dumps(as_json(model, people))))


def fired(moments: Moments, sure_enough: float) -> Iterator[tuple[float, int]]:
    """The same steps as in the app: one very sure picture, and then a cooldown."""
    last, last_direction = float("-inf"), 0
    steps = zip(moments.times, moments.directions, moments.sure, strict=True)
    for time, direction, sure in steps:
        wait = COOLDOWN if direction == last_direction else BACK_COOLDOWN
        if sure >= sure_enough and time - last >= wait:
            last, last_direction = float(time), int(direction)
            yield last, last_direction


def score(videos: Sequence[Moments], sure_enough: float) -> tuple[float, float]:
    """The share of throws that are found, and false ones per hour of natural movement."""
    good = total = false = 0
    seconds = 0.0
    for video in videos:
        events = list(fired(video, sure_enough))
        used = set()
        for segment in video.segments:
            if segment.gesture == NOTHING:
                seconds += segment.end - segment.start
            elif segment.gesture in (THROW_LEFT, THROW_RIGHT):
                total += 1
                wanted = 1 if segment.gesture == THROW_RIGHT else -1
                for number, (time, direction) in enumerate(events):
                    in_time = segment.start <= time <= segment.end + LATE
                    if in_time and direction == wanted and number not in used:
                        used.add(number)
                        good += 1
                        break
        false += sum(
            any(s.gesture == NOTHING and s.start <= time < s.end for s in video.segments)
            for number, (time, _) in enumerate(events)
            if number not in used
        )
    return good / total, false / seconds * 3600


def check_group(group: int, everything: list[Moments], count: int) -> list[NDArray[np.float64]]:
    """Learn without one group of people, and then try it on exactly these people."""
    aside = groups_of_people(everything)[group]
    model = learn([m for m in everything if m.person not in aside])
    return [
        model.predict_proba(m.numbers)[:, 1] if m.person in aside and len(m.times) else np.zeros(0)
        for m in everything[:count]
    ]


def check(everything: list[Moments], count: int) -> None:
    """Count is the number of videos at full speed, which come first."""
    with ProcessPoolExecutor(min(3, WORKERS)) as pool:
        tried = pool.map(partial(check_group, everything=everything, count=count), range(GROUPS))
        for answers in tried:
            for moments, sure in zip(everything[:count], answers, strict=True):
                if len(sure):
                    moments.sure = sure
    print("On people it did not learn from:")
    for sure_enough in (0.7, 0.8, 0.84, 0.86, 0.88, 0.9, 0.92, 0.95):
        good, false = score(everything[:count], sure_enough)
        print(f"  sure {sure_enough:.2f}: {good:.0%} of throws found, {false:.1f} false per hour")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="write the detector for the app")
    save = parser.parse_args().save
    if not is_complete():
        print("The data is not here yet. Run: uv run python scripts/get_dataset.py")
        return 1
    videos = read_split("train")
    everything = find_all_moments(videos)
    check(everything, len(videos))
    if save:
        model = learn(everything)
        content = as_json(model, len({v.person for v in videos}))
        verify(readable(model), model, everything)
        TARGET.write_text(json.dumps(content, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"Saved {TARGET.name}: {len(content['trees'])} trees, {TARGET.stat().st_size} bytes")
    return 0


def verify(ours: ThrowModel, model: Any, everything: Sequence[Moments]) -> None:
    """Our own reading of the trees must give the same answers as scikit-learn."""
    numbers = np.concatenate([m.numbers for m in everything])[::50]
    expected = model.predict_proba(numbers)[:, 1]
    largest = max(abs(ours.sure(row) - e) for row, e in zip(numbers, expected, strict=True))
    if largest > 1e-4:
        raise ValueError(f"the saved detector answers differently, by up to {largest:.4f}")
    print(f"The saved detector gives the same answers on {len(numbers)} moments")


if __name__ == "__main__":
    raise SystemExit(main())
