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

# Speeds are in palm sizes per second and distances in palm sizes.
RESTING_BELOW = 1.2
REST_SECONDS = 0.1
REST_AFTER_TURNING = 0.2  # At 0.15, real and made-up waves started to count as swipes.
TURNED_WITHIN = 1.0  # Seconds before the swipe.
TURNED_DISTANCE = 0.5
DISTANCE_AFTER_TURNING = 1.6  # Times the normal distance.
WAVING_WITHIN = 1.15  # Two turns within this many seconds are a wave.
WAVING_DISTANCE = 0.4
SWIPE_WITHIN = 0.9  # Seconds from the end of the rest.
SWIPE_DISTANCE = 1.0
SWIPE_SPEED = 3.3
SPEED_OVER = 0.1  # Speed is measured over this time, because single pictures are shaky.
LONGEST_GAP = 0.25  # A fast hand is often lost for a few pictures.
# In poor light a fast hand blurs until it cannot be found. If it vanishes while it is clearly
# swiping, that counts too, after this many seconds.
VANISHED_AFTER = 0.1
VANISHED_DISTANCE = 0.6  # Share of the normal distance.


@dataclass(frozen=True)
class _Place:
    time: float
    x: float
    y: float
    size: float
    fingers_open: bool


@dataclass(frozen=True)
class Swipe:
    gesture: Gesture
    rest: float  # How long the hand rested before it, in seconds.


class SwipeDetector:
    def __init__(self, distance: float = SWIPE_DISTANCE) -> None:
        self._distance = distance
        self._places: deque[_Place] = deque()
        self._slow_since: float | None = None
        self._rested_at: float | None = None
        self._rest_length = 0.0

    def reset(self) -> None:
        self._places.clear()
        self._slow_since = None
        self._rested_at = None

    def update(self, time: float, reading: Reading | None) -> Swipe | None:
        if self._places and time - self._places[-1].time > LONGEST_GAP:
            self.reset()
        if reading is None:
            if self._places and time - self._places[-1].time >= VANISHED_AFTER:
                return self._judge(self._places[-1], VANISHED_DISTANCE)
            return None
        now = _Place(time, reading.x, reading.y, reading.size, reading.fingers_open)
        self._places.append(now)
        while time - self._places[0].time > SWIPE_WITHIN + TURNED_WITHIN:
            self._places.popleft()

        before = self._shortly_before(now)
        if before is None:
            return None
        # Only sideways, because people raise the hand and swipe in one flowing movement. While the
        # hand mostly rises, it is still getting ready, even if it already drifts sideways.
        moved = abs(now.x - before.x)
        is_rising = before.y - now.y > moved
        if is_rising or moved / (time - before.time) / now.size < RESTING_BELOW:
            if self._slow_since is None:
                self._slow_since = before.time
            if time - self._slow_since >= REST_SECONDS:
                self._rested_at = time
                self._rest_length = time - self._slow_since
            return None
        self._slow_since = None
        return self._judge(now, 1.0)

    def _shortly_before(self, now: _Place) -> _Place | None:
        earlier = (p for p in reversed(self._places) if now.time - p.time >= SPEED_OVER)
        return next(earlier, None)

    def _judge(self, now: _Place, share: float) -> Swipe | None:
        """Is the movement since the last rest a swipe? Share scales the distance it needs."""
        before = self._shortly_before(now)
        if before is None or self._rested_at is None or now.time - self._rested_at > SWIPE_WITHIN:
            return None
        path = [p for p in self._places if p.time >= self._rested_at]
        # Size at the rest, because a blurred hand is measured badly.
        size = path[0].size
        across, down = now.x - path[0].x, now.y - path[0].y
        travelled = sum(abs(b.x - a.x) for a, b in pairwise(path))
        speed = abs(now.x - before.x) / (now.time - before.time) / size
        # The hand must be open when it starts. Later, blur can hide the fingers.
        first_half = path[: (len(path) + 1) // 2]
        needed = self._distance * share
        if self._rest_length < REST_AFTER_TURNING and self._turned(path[0], across):
            if self._is_waving(path[0]):
                return None
            needed = self._distance * DISTANCE_AFTER_TURNING
        is_swipe = (
            abs(across) >= needed * size
            and speed >= SWIPE_SPEED
            and abs(down) <= 0.6 * abs(across)
            and travelled <= 1.15 * abs(across)  # Straight, without turning back.
            and all(p.fingers_open for p in first_half)
        )
        if not is_swipe:
            return None
        rest = self._rest_length
        # The places are kept, because the next movement may show that this was a wave.
        self._rested_at = None
        self._slow_since = None
        return Swipe(Gesture.SWIPE_RIGHT if across > 0 else Gesture.SWIPE_LEFT, rest)

    def _turned(self, start: _Place, across: float) -> bool:
        """Did the hand just make a big move the other way, before turning into this one?"""
        direction = 1 if across > 0 else -1
        recent = [p for p in self._places if p.time >= start.time - TURNED_WITHIN]
        turning_point = min(recent, key=lambda p: p.x * direction)
        earlier = [p.x * direction for p in recent if p.time <= turning_point.time]
        return max(earlier) - turning_point.x * direction > TURNED_DISTANCE * start.size

    def _is_waving(self, start: _Place) -> bool:
        """Did the hand turn at least twice shortly before this movement?"""
        smallest = WAVING_DISTANCE * start.size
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
        return sum(start.time - turn <= WAVING_WITHIN for turn in turns) >= 2
