"""Notices a swipe: an open hand rests for a moment, then moves fast and straight sideways.

The rest is what separates a swipe from everyday movement. A hand that enters the picture is
already moving, so it does not count. In a wave the hand pauses for an instant at each side, so
right after a big move the other way, a longer rest is needed.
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

    def update(self, time: float, reading: Reading | None) -> Gesture | None:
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
        moved = ((now.x - before.x) ** 2 + (now.y - before.y) ** 2) ** 0.5
        if moved / (time - before.time) / now.size < RESTING_BELOW:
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

    def _judge(self, now: _Place, share: float) -> Gesture | None:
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
        is_swipe = (
            abs(across) >= self._distance * share * size
            and speed >= SWIPE_SPEED
            and abs(down) <= 0.6 * abs(across)
            and travelled <= 1.15 * abs(across)  # Straight, without turning back.
            and all(p.fingers_open for p in first_half)
        )
        if not is_swipe or (
            self._rest_length < REST_AFTER_TURNING and self._turned(path[0], across)
        ):
            return None
        self.reset()
        return Gesture.SWIPE_RIGHT if across > 0 else Gesture.SWIPE_LEFT

    def _turned(self, start: _Place, across: float) -> bool:
        """Did the hand just make a big move the other way, before turning into this one?"""
        direction = 1 if across > 0 else -1
        recent = [p for p in self._places if p.time >= start.time - TURNED_WITHIN]
        turning_point = min(recent, key=lambda p: p.x * direction)
        earlier = [p.x * direction for p in recent if p.time <= turning_point.time]
        return max(earlier) - turning_point.x * direction > TURNED_DISTANCE * start.size
