"""Turns the volunteer sessions into a report. Usage: uv run python scripts/benchmark.py [--save]

Only people of the group "test" count. With --save, the report is written to docs/benchmark.md.
"""

import argparse
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from statistics import median

from volunteers import FOLDER, NOTHING, Group, Session, load
from wavecontrol.gestures import Gesture
from wavecontrol.ui.words import GESTURES

TARGET = Path(__file__).resolve().parents[1] / "docs" / "benchmark.md"
ENOUGH_PEOPLE = 10
# Smaller groups are not shown on their own, so that nobody can be recognised.
SMALLEST_GROUP = 5
NAMES = {**GESTURES, NOTHING: "Nothing"}


def share(sessions: Sequence[Session], gesture: str | None = None) -> float | None:
    trials = [t for s in sessions for t in s.trials if gesture in (None, t.asked)]
    return sum(t.asked == t.seen for t in trials) / len(trials) if trials else None


def likely_range(sessions: Sequence[Session], gesture: str | None = None) -> tuple[float, float]:
    """The middle 95% when people are drawn at random again and again. Not for single trials,
    because the trials of one person resemble each other."""
    people = defaultdict(list)
    for session in sessions:
        people[session.person].append(session)
    draw = random.Random(1)  # noqa: S311 - only for statistics
    results = []
    for _ in range(2000):
        chosen = [s for person in draw.choices(list(people), k=len(people)) for s in people[person]]
        results.append(share(chosen, gesture) or 0.0)
    results.sort()
    return results[50], results[1949]


def percent(value: float | None) -> str:
    return "-" if value is None else f"{value:.0%}"


def table(rows: Sequence[Sequence[str]]) -> list[str]:
    head, *body = ["| " + " | ".join(row) + " |" for row in rows]
    return [head, "|" + "---|" * len(rows[0]), *body, ""]


def report(sessions: Sequence[Session]) -> str:
    counted = [session for session in sessions if session.group is Group.TEST]
    people = {session.person for session in counted}
    lines = ["# Benchmark with volunteers", ""]
    if not counted:
        return "\n".join([*lines, "No test people yet. See [volunteers.md](volunteers.md).", ""])
    if len(people) < ENOUGH_PEOPLE:
        lines += [f"**Only {len(people)} of at least {ENOUGH_PEOPLE} people so far.**", ""]
    versions = sorted({session.version for session in counted})
    low, high = likely_range(counted)
    hours = sum(session.everyday_seconds for session in counted) / 3600
    mistakes = sum((Counter(session.everyday) for session in counted), Counter[str]())
    everyday = f"{sum(mistakes.values()) / hours:.1f}" if hours else "-"
    lines += [
        f"{len(people)} people, {len(counted)} sessions, "
        f"{sum(len(s.trials) for s in counted)} tries, "
        f"{60 * hours:.0f} minutes of everyday movement. Version: {', '.join(versions)}.",
        "",
        *table(
            [
                ("", "Goal", "Result"),
                (
                    "Gestures recognised",
                    "95%",
                    f"{percent(share(counted))} ({low:.0%} to {high:.0%})",
                ),
                ("False triggers per hour", "under 2", everyday),
                ("Processing delay", "under 150 ms", delay_of(counted)),
                ("Pictures per second", "at least 20", speed_of(counted)),
            ]
        ),
        "The range shows where the result would probably be with other people (95%).",
        "",
        "## Each gesture",
        "",
    ]
    rows = [("Gesture", "Tries", "Recognised", "Range", "Time until the app reacted")]
    for gesture in Gesture:
        trials = [t for s in counted for t in s.trials if t.asked == gesture]
        times = [t.seconds for t in trials if t.asked == t.seen and t.seconds is not None]
        if trials:
            a, b = likely_range(counted, gesture)
            waited = f"{median(times):.1f} s" if times else "-"
            rows.append(
                (
                    NAMES[gesture],
                    str(len(trials)),
                    percent(share(counted, gesture)),
                    f"{a:.0%} to {b:.0%}",
                    waited,
                )
            )
    lines += table(rows)
    lines += [
        "The time includes reading and reacting, so it is longer than the delay of the app.",
        "",
    ]
    lines += ["## What the app saw", "", "Each row is what the person was asked to do.", ""]
    seen_names = [*map(str, Gesture), NOTHING]
    pairs = Counter((t.asked, t.seen) for s in counted for t in s.trials)
    lines += table(
        [
            ("Asked", *(NAMES[seen] for seen in seen_names)),
            *((NAMES[a], *(str(pairs[(a, seen)]) for seen in seen_names)) for a in Gesture),
        ]
    )
    lines += ["## False triggers in everyday movement", ""]
    if mistakes and hours:
        found = [(NAMES[g], str(n), f"{n / hours:.1f}") for g, n in mistakes.most_common()]
        lines += table([("Gesture", "Times", "Per hour"), *found])
    else:
        lines += ["None.", ""]
    lines += conditions(counted)
    return "\n".join(lines)


def delay_of(sessions: Sequence[Session]) -> str:
    return (
        f"{median(s.delay_ms for s in sessions):.0f} ms "
        f"(95% of pictures under {max(s.slow_delay_ms for s in sessions):.0f} ms in every session)"
    )


def speed_of(sessions: Sequence[Session]) -> str:
    speeds = [s.pictures_per_second for s in sessions]
    return f"{median(speeds):.0f} (slowest session {min(speeds):.0f})"


def conditions(sessions: Sequence[Session]) -> list[str]:
    readers: dict[str, Callable[[Session], str]] = {
        "Light": lambda s: s.light,
        "Background": lambda s: s.background,
        "Hand": lambda s: s.hand,
        "On the hand": lambda s: s.on_hand,
    }
    rows = [("Condition", "People", "Recognised")]
    for name, read in readers.items():
        for value in sorted({read(s) for s in sessions}):
            part = [s for s in sessions if read(s) == value]
            people = len({s.person for s in part})
            result = percent(share(part)) if people >= SMALLEST_GROUP else "too few people"
            shown = str(people) if people >= SMALLEST_GROUP else f"under {SMALLEST_GROUP}"
            rows.append((f"{name}: {value}", shown, result))
    return ["## Conditions", "", *table(rows)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="write docs/benchmark.md")
    parser.add_argument("--group", type=Group, default=Group.TEST, help="look at another group")
    options = parser.parse_args()
    sessions = load(FOLDER)
    if options.group is not Group.TEST:
        if options.save:
            parser.error("only test people can be saved as the benchmark")
        from dataclasses import replace

        print(f"THIS IS THE GROUP {options.group.upper()}, NOT A RESULT\n")
        sessions = [replace(s, group=Group.TEST) for s in sessions if s.group is options.group]
    text = report(sessions)
    if options.save:
        TARGET.write_text(text, encoding="utf-8", newline="\n")
        print(f"Saved {TARGET}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
