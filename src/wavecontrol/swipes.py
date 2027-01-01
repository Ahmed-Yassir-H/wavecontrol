"""Notices a swipe: an open hand rests for a moment, then moves fast and straight sideways.

The rest is what separates a swipe from everyday movement. A hand that enters the picture is
already moving sideways, so it does not count.

A wave also rests for an instant at each side. In our recordings waves were 0.7 to 1.3 palms wide
and turned every 0.3 seconds, while most swipes were 1.4 to 3.7 palms and turned every 0.8. So right
after a turn only a big movement counts, and nothing counts while the hand keeps turning.
"""

from collections import deque
from dataclasses import dataclass
from itertools import pairwise

from wavecontrol.gestures import Gesture, Reading

OPEN_PALM_AT = 0.6


@dataclass(frozen=True)
class SwipeRules:
    """Speeds are in palm sizes per second, distances in palm sizes and times in seconds."""

    distance: float = 1.1
    speed: float = 3.3
    speed_over: float = 0.1  # Speed is measured over this time: single pictures are shaky.
    within: float = 0.9  # From the end of the rest.
    slope: float = 0.6  # How much it may go up or down, compared with sideways.
    # The palm must be open before the movement too, for this share of this time.
    open_before: float = 0.5
    open_before_within: float = 0.5
    resting_below: float = 0.8
    rest: float = 0.1
    # Right after a big move the other way, a short rest is not enough.
    rest_after_turning: float = 0.2  # At 0.15, real and made-up waves counted as swipes.
    turned_within: float = 1.0
    turned_distance: float = 0.65
    distance_after_turning: float = 1.6  # Times the normal distance.
    waving_within: float = 1.15  # Two turns within this time are a wave.
    waving_distance: float = 0.4
    longest_gap: float = 0.25  # A fast hand is often lost for a few pictures.
    # In poor light a fast hand blurs until it cannot be found. If it vanishes while it is
    # clearly swiping, that counts too, after this time.
    vanished_after: float = 0.1
    vanished_distance: float = 0.6  # Times the normal distance.


@dataclass(frozen=True)
class _Place:
    time: float
    x: float
    y: float
    size: float
    palm_open: bool


@dataclass(frozen=True)
class Swipe:
    gesture: Gesture
    rest: float  # How long the hand rested before it, in seconds.


def is_open_palm(reading: Reading) -> bool:
    """Straight fingers are not enough. In other people's everyday movements, the fingers were often
    straight, but the palm rarely faced the camera."""
    return reading.scores[Gesture.OPEN_PALM] >= OPEN_PALM_AT


class SwipeDetector:
    def __init__(self, rules: SwipeRules | None = None) -> None:
        self._rules = rules or SwipeRules()
        self._places: deque[_Place] = deque()
        self._slow_since: float | None = None
        self._rested_at: float | None = None
        self._rest_length = 0.0

    def reset(self) -> None:
        self._places.clear()
        self._slow_since = None
        self._rested_at = None

    def update(self, time: float, reading: Reading | None) -> Swipe | None:
        if self._places and time - self._places[-1].time > self._rules.longest_gap:
            self.reset()
        if reading is None:
            if self._places and time - self._places[-1].time >= self._rules.vanished_after:
                return self._judge(self._places[-1], self._rules.vanished_distance)
            return None
        now = _Place(time, reading.x, reading.y, reading.size, is_open_palm(reading))
        self._places.append(now)
        while time - self._places[0].time > self._rules.within + self._rules.turned_within:
            self._places.popleft()

        before = self._shortly_before(now)
        if before is None:
            return None
        # Only sideways, because people raise the hand and swipe in one flowing movement. While the
        # hand mostly rises, it is still getting ready, even if it already drifts sideways.
        moved = abs(now.x - before.x)
        is_rising = before.y - now.y > moved
        if is_rising or moved / (time - before.time) / now.size < self._rules.resting_below:
            if self._slow_since is None:
                self._slow_since = before.time
            if time - self._slow_since >= self._rules.rest:
                self._rested_at = time
                self._rest_length = time - self._slow_since
            return None
        self._slow_since = None
        return self._judge(now, 1.0)

    def rest_before(self, time: float) -> float:
        """How long the hand rested before the movement of this moment, in seconds."""
        recent = self._rested_at is not None and time - self._rested_at <= self._rules.within
        return self._rest_length if recent else 0.0

    def _shortly_before(self, now: _Place) -> _Place | None:
        earlier = (p for p in reversed(self._places) if now.time - p.time >= self._rules.speed_over)
        return next(earlier, None)

    def _judge(self, now: _Place, share: float) -> Swipe | None:
        """Is the movement since the last rest a swipe? Share scales the distance it needs."""
        before = self._shortly_before(now)
        if (
            before is None
            or self._rested_at is None
            or now.time - self._rested_at > self._rules.within
        ):
            return None
        path = [p for p in self._places if p.time >= self._rested_at]
        # Size at the rest, because a blurred hand is measured badly.
        size = path[0].size
        across, down = now.x - path[0].x, now.y - path[0].y
        travelled = sum(abs(b.x - a.x) for a, b in pairwise(path))
        speed = abs(now.x - before.x) / (now.time - before.time) / size
        # The hand must be open when it starts. Later, blur can hide the fingers.
        first_half = path[: (len(path) + 1) // 2]
        needed = self._rules.distance * share
        if self._rest_length < self._rules.rest_after_turning and self._turned(path[0], across):
            if self._is_waving(path[0]):
                return None
            needed = self._rules.distance * self._rules.distance_after_turning
        is_swipe = (
            abs(across) >= needed * size
            and speed >= self._rules.speed
            and abs(down) <= self._rules.slope * abs(across)
            and travelled <= 1.15 * abs(across)  # Straight, without turning back.
            and all(p.palm_open for p in first_half)
            and self._was_open_before(path[0])
        )
        if not is_swipe:
            return None
        rest = self._rest_length
        # The places are kept, because the next movement may show that this was a wave.
        self._rested_at = None
        self._slow_since = None
        return Swipe(Gesture.SWIPE_RIGHT if across > 0 else Gesture.SWIPE_LEFT, rest)

    def _was_open_before(self, start: _Place) -> bool:
        earliest = start.time - self._rules.open_before_within
        before = [p.palm_open for p in self._places if earliest <= p.time <= start.time]
        return sum(before) >= self._rules.open_before * len(before)

    def _turned(self, start: _Place, across: float) -> bool:
        """Did the hand just make a big move the other way, before turning into this one?"""
        direction = 1 if across > 0 else -1
        recent = [p for p in self._places if p.time >= start.time - self._rules.turned_within]
        turning_point = min(recent, key=lambda p: p.x * direction)
        earlier = [p.x * direction for p in recent if p.time <= turning_point.time]
        return max(earlier) - turning_point.x * direction > self._rules.turned_distance * start.size

    def _is_waving(self, start: _Place) -> bool:
        """Did the hand turn at least twice shortly before this movement?"""
        smallest = self._rules.waving_distance * start.size
        places = [p for p in self._places if p.time <= start.time]
        turns: list[float] = []
        furthest, direction = places[0], 0
        for place in places[1:]:
            moved = place.x - furthest.x
            if direction == 0:
                if abs(moved) > smallest:
                    direction, furthest = (1 if moved > 0 else -1), place
            elif moved * direction > 0:
                furthest = place
            elif abs(moved) > smallest:
                turns.append(furthest.time)
                direction, furthest = -direction, place
        return sum(start.time - turn <= self._rules.waving_within for turn in turns) >= 2
