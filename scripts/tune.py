"""Tries many swipe settings on the training people and picks one by the rules in docs/scoring.md.

Usage: uv run python scripts/tune.py [--tries 60]

It never opens the test people, and it only prints its choice. A person decides whether to use it.
"""

import argparse
import random
from collections.abc import Sequence
from dataclasses import asdict, replace

from evaluate import WORKERS, Score, report, score_people
from ipn_data import Video, is_complete, read_split
from wavecontrol.control import Limits
from wavecontrol.swipes import SwipeRules

KEPT_ASIDE = 8
MOST_FALSE_PER_HOUR = 2.0
CHOICES: dict[str, tuple[float, ...]] = {
    "distance": (0.7, 0.8, 0.9, 1.0, 1.2, 1.4),
    "speed": (2.5, 3.0, 3.3, 3.6, 4.0, 5.0),
    "slope": (0.4, 0.5, 0.6, 0.8, 1.0),
    "resting_below": (0.8, 1.2, 1.6, 2.0),
    "rest": (0.05, 0.1, 0.15, 0.2),
    "rest_after_turning": (0.2, 0.25, 0.3),  # Shorter ones let waving through.
    "distance_after_turning": (1.4, 1.6, 1.8, 2.0),
    "vanished_distance": (0.5, 0.6, 0.8, 1.0),
}


def split_people(videos: Sequence[Video], kept_aside: int) -> tuple[list[Video], list[Video]]:
    """Whole people are kept aside, never single videos."""
    people = sorted({video.person for video in videos})
    random.Random(1).shuffle(people)  # noqa: S311 - only for a fair draw
    aside = set(people[:kept_aside])
    return (
        [video for video in videos if video.person not in aside],
        [video for video in videos if video.person in aside],
    )


def candidates(tries: int) -> list[SwipeRules]:
    """The settings of today, and others that differ from them in one to three values."""
    draw = random.Random(2)  # noqa: S311 - only for a fair draw
    found = [SwipeRules()]
    while len(found) < tries:
        names = draw.sample(sorted(CHOICES), draw.randint(1, 3))
        rules = replace(SwipeRules(), **{name: draw.choice(CHOICES[name]) for name in names})
        if rules not in found:
            found.append(rules)
    return found


def choose(results: Sequence[tuple[SwipeRules, float, float]]) -> SwipeRules:
    """Each result has the rules, the share of correct swipes, and false swipes per hour."""
    calm = [result for result in results if result[2] <= MOST_FALSE_PER_HOUR]
    if calm:
        return max(calm, key=lambda result: (result[1], -result[2]))[0]
    best = max(result[1] for result in results)
    good = [result for result in results if result[1] >= 0.8 * best]
    return min(good, key=lambda result: (result[2], -result[1]))[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tries", type=int, default=60)
    tries = parser.parse_args().tries
    if not is_complete():
        print("The data is not here yet. Run: uv run python scripts/get_dataset.py")
        return 1
    tuning, aside = split_people(read_split("train"), KEPT_ASIDE)
    results = []
    for number, rules in enumerate(candidates(tries), start=1):
        whole = sum(score_people(tuning, Limits(swipes=rules), WORKERS).values(), Score())
        results.append((rules, whole.correct, whole.swipes_per_hour()))
        print(f"{number:3} correct {whole.correct:6.1%}  false/hour {whole.swipes_per_hour():6.1f}")
    chosen = choose(results)
    changed = {k: v for k, v in asdict(chosen).items() if v != asdict(SwipeRules())[k]}
    print(f"\nChosen changes: {changed or 'none, the settings of today are best'}")
    for title, rules in (("today", SwipeRules()), ("chosen", chosen)):
        print(f"\n== {title}, on {KEPT_ASIDE} training people who were kept aside")
        print(report(score_people(aside, Limits(swipes=rules), WORKERS)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
