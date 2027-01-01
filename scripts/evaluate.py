"""Measures the gestures on people from a public dataset. The rules are in docs/scoring.md.

Usage: uv run python scripts/evaluate.py            training people, as often as needed
       uv run python scripts/evaluate.py --final    test people, meant to be used once

The throw detector of the app learned from the training people, so it knows them. To be fair, each
of them is judged by another detector that learned only from the others.
"""

import argparse
import os
import random
import subprocess
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from statistics import median

from ipn_data import (
    ASPECT,
    FOLDER,
    FPS,
    NOTHING,
    POINTING,
    THROW_LEFT,
    THROW_RIGHT,
    Video,
    is_complete,
    read_split,
)
from wavecontrol.actions import Action, Command
from wavecontrol.control import Controller, Limits, Mode
from wavecontrol.gestures import Gesture
from wavecontrol.throws import ThrowModel

ROOT = Path(__file__).resolve().parents[1]
USES = FOLDER / "test-uses.txt"
# Half the processor threads, so the computer stays usable.
WORKERS = max(1, (os.cpu_count() or 2) // 2)
LATE = 0.5  # Seconds after the end of a throw in which an action still belongs to it.
WANTED = {THROW_LEFT: Action.PREVIOUS_SLIDE, THROW_RIGHT: Action.NEXT_SLIDE}
SWIPES = frozenset(WANTED.values())


@dataclass
class Score:
    """Counts for one or more videos. Scores can be added together."""

    # (what the person did, what the app did) for every throw.
    throws: Counter[tuple[str, str]] = field(default_factory=Counter)
    false_natural: Counter[str] = field(default_factory=Counter)
    false_other: Counter[str] = field(default_factory=Counter)
    seconds_natural: float = 0
    seconds_other: float = 0
    waits: list[float] = field(default_factory=list)
    pointing_pictures: int = 0
    pointing_found: int = 0

    def __add__(self, other: "Score") -> "Score":
        return Score(
            self.throws + other.throws,
            self.false_natural + other.false_natural,
            self.false_other + other.false_other,
            self.seconds_natural + other.seconds_natural,
            self.seconds_other + other.seconds_other,
            self.waits + other.waits,
            self.pointing_pictures + other.pointing_pictures,
            self.pointing_found + other.pointing_found,
        )

    @property
    def total(self) -> int:
        return sum(self.throws.values())

    @property
    def correct(self) -> float:
        """Share of throws that were recognised with the right direction."""
        good = sum(count for (did, seen), count in self.throws.items() if did == seen)
        return good / self.total if self.total else 0.0

    def swipes_per_hour(self) -> float:
        """False swipes in natural movement."""
        count = sum(self.false_natural[action] for action in SWIPES)
        return count / self.seconds_natural * 3600 if self.seconds_natural else 0.0


class _Watcher:
    """Writes down what happens and when. It never touches the computer."""

    def __init__(self) -> None:
        self.now = 0.0
        self.events: list[tuple[float, str]] = []
        self._pointing = False
        self._last_volume = float("-inf")

    def perform(self, command: Command) -> None:
        name: str | None = command.action
        if command.action is Action.POINTER:
            was, self._pointing = self._pointing, command.position is not None
            name = "pointer starts" if self._pointing and not was else None
        elif command.action is Action.VOLUME:
            # Changes that follow each other quickly are one use of the volume.
            name = "volume starts" if self.now - self._last_volume > 0.5 else None
            self._last_volume = self.now
        if name:
            self.events.append((self.now, name))


def play(
    video: Video, limits: Limits, model: ThrowModel | None = None
) -> tuple[list[tuple[float, str]], list[str | None]]:
    watcher = _Watcher()
    controller = Controller(watcher, Mode.SLIDES, limits)
    controller.setup = replace(controller.setup, throw_model=model)
    seen = []
    for moment, hands in video.pictures():
        watcher.now = moment
        status = controller.update(moment, hands, ASPECT)
        seen.append(status.gesture)
        if status.switched:
            watcher.events.append((moment, "fist switch"))
            controller.wake = True  # Turned on again at once: see docs/scoring.md.
    return watcher.events, seen


def score_video(video: Video, limits: Limits, model: ThrowModel | None = None) -> Score:
    events, seen = play(video, limits, model)
    score = Score()
    used: set[int] = set()
    for segment in video.segments:
        length = segment.end - segment.start
        if segment.gesture == NOTHING:
            score.seconds_natural += length
        else:
            score.seconds_other += length
        if segment.gesture == POINTING:
            part = seen[round(segment.start * FPS) : round(segment.end * FPS)]
            score.pointing_pictures += len(part)
            score.pointing_found += part.count(Gesture.POINT)
        if segment.gesture not in WANTED:
            continue
        wanted = WANTED[segment.gesture]
        near = [
            (number, moment, name)
            for number, (moment, name) in enumerate(events)
            if segment.start <= moment <= segment.end + LATE
            and name in SWIPES
            and number not in used
        ]
        best = next((e for e in near if e[2] == wanted), near[0] if near else None)
        if best:
            used.add(best[0])
        score.throws[(wanted, best[2] if best else "missed")] += 1
        if best and best[2] == wanted:
            score.waits.append(best[1] - segment.start)

    for number, (moment, name) in enumerate(events):
        if number in used:
            continue
        natural = any(s.start <= moment < s.end and s.gesture == NOTHING for s in video.segments)
        (score.false_natural if natural else score.false_other)[name] += 1
    return score


def score_people(
    videos: Sequence[Video], limits: Limits, workers: int, model: ThrowModel | None = None
) -> dict[str, Score]:
    people: dict[str, Score] = {}
    with ProcessPoolExecutor(workers) as pool:
        scores = pool.map(partial(score_video, limits=limits, model=model), videos, chunksize=4)
        for video, score in zip(videos, scores, strict=True):
            people[video.person] = people.get(video.person, Score()) + score
    return people


def score_training_people(
    videos: Sequence[Video], limits: Limits, workers: int
) -> dict[str, Score]:
    """Nobody is judged by a detector that learned from them."""
    from train_throws import find_all_moments, groups_of_people, learn, readable

    everything = find_all_moments(videos)
    people: dict[str, Score] = {}
    for aside in groups_of_people(videos):
        model = readable(learn([m for m in everything if m.person not in aside]))
        theirs = [video for video in videos if video.person in aside]
        people |= score_people(theirs, limits, workers, model)
    return people


def likely_range(people: Sequence[Score], rounds: int = 2000) -> tuple[float, float]:
    """The middle 95% of results when people are drawn at random again and again."""
    draw = random.Random(1)  # noqa: S311 - only for statistics
    results = []
    for _ in range(rounds):
        chosen = draw.choices(people, k=len(people))
        good = sum(p.correct * p.total for p in chosen)
        total = sum(p.total for p in chosen)
        results.append(good / total if total else 0.0)
    results.sort()
    return results[round(0.025 * rounds)], results[round(0.975 * rounds) - 1]


def report(people: dict[str, Score]) -> str:
    whole = sum(people.values(), Score())
    low, high = likely_range(list(people.values()))
    names = {Action.PREVIOUS_SLIDE: "swipe left", Action.NEXT_SLIDE: "swipe right"}
    lines = [
        f"{len(people)} people, {whole.total} swipes, "
        f"{(whole.seconds_natural + whole.seconds_other) / 3600:.1f} hours",
        f"correct: {whole.correct:.1%} (95% range {low:.0%} to {high:.0%})",
        "",
        f"{'person did':14}{'seen left':>11}{'seen right':>12}{'missed':>9}",
    ]
    for did, name in names.items():
        row = [whole.throws[(did, seen)] for seen in (*names, "missed")]
        lines.append(f"{name:14}{row[0]:11}{row[1]:12}{row[2]:9}")
    each = sorted(person.correct for person in people.values())
    lines += [
        "",
        f"per person: lowest {each[0]:.0%}, middle {median(each):.0%}, highest {each[-1]:.0%}",
    ]
    if whole.waits:
        waits = sorted(whole.waits)
        late = waits[round(0.95 * (len(waits) - 1))]
        lines.append(
            f"time from the start of a throw: middle {median(waits):.2f} s, 95% {late:.2f} s"
        )
    if whole.pointing_pictures:
        lines.append(f"pointing recognised: {whole.pointing_found / whole.pointing_pictures:.0%}")
    for title, counts, seconds in (
        ("natural movement", whole.false_natural, whole.seconds_natural),
        ("other gestures", whole.false_other, whole.seconds_other),
    ):
        lines += ["", f"false triggers in {title} ({seconds / 60:.0f} minutes), per hour:"]
        lines += [
            f"  {name:16}{count / seconds * 3600:7.1f}  ({count})"
            for name, count in counts.most_common()
        ] or ["  none"]
    return "\n".join(lines)


def allow_final_test(again: bool, uses: Path = USES, folder: Path = ROOT) -> str | None:
    """Write down this use of the test people. Returns why it is not allowed, or None."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=folder, capture_output=True, text=True, check=True
        ).stdout.strip()

    if git("status", "--porcelain"):
        return "Save the settings in Git first, so that they cannot change afterwards."
    if uses.exists() and not again:
        return f"The test people were already used:\n{uses.read_text(encoding='utf-8')}"
    with uses.open("a", encoding="utf-8") as file:
        file.write(
            f"{time.strftime('%Y-%m-%d %H:%M')} commit {git('rev-parse', '--short', 'HEAD')}\n"
        )
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", action="store_true", help="use the test people")
    parser.add_argument("--again", action="store_true", help="use them although it was done before")
    options = parser.parse_args()
    if not is_complete():
        print("The data is not here yet. Run: uv run python scripts/get_dataset.py")
        return 1
    if options.final:
        problem = allow_final_test(options.again)
        if problem:
            print(problem)
            return 1
    if options.final:
        people = score_people(read_split("test"), Limits(), WORKERS)
    else:
        people = score_training_people(read_split("train"), Limits(), WORKERS)
    print(report(people))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
