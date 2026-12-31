"""Decides when a gesture may trigger an action. This is where accidents are prevented."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from math import dist

from wavecontrol.actions import Action, ActionPerformer, Command
from wavecontrol.gestures import SHAPES, Gesture, Reading, distance
from wavecontrol.main_hand import MainHand
from wavecontrol.smoothing import Smooth, SteadyPointer
from wavecontrol.swipes import Swipe, SwipeDetector, SwipeRules
from wavecontrol.tracking import Hand


class Mode(StrEnum):
    SLIDES = "slides"
    MUSIC = "music"
    OFF = "off"


GestureMap = Mapping[Mode, Mapping[Gesture, Action]]

# A held fist is not listed: it always turns the gestures on and off.
DEFAULT_MAP: GestureMap = {
    Mode.SLIDES: {
        Gesture.SWIPE_RIGHT: Action.NEXT_SLIDE,
        Gesture.SWIPE_LEFT: Action.PREVIOUS_SLIDE,
        Gesture.OPEN_PALM: Action.PLAY_PAUSE,
        Gesture.PINCH: Action.VOLUME,
        Gesture.POINT: Action.POINTER,
    },
    Mode.MUSIC: {
        Gesture.SWIPE_RIGHT: Action.NEXT_TRACK,
        Gesture.SWIPE_LEFT: Action.PREVIOUS_TRACK,
        Gesture.OPEN_PALM: Action.PLAY_PAUSE,
        Gesture.PINCH: Action.VOLUME,
    },
    Mode.OFF: {},
}


@dataclass(frozen=True)
class Limits:
    """Times are in seconds."""

    confidence: float = 0.6
    palm_hold: float = 1.0
    fist_hold: float = 1.0
    pinch_hold: float = 0.3
    point_hold: float = 0.3
    palm_cooldown: float = 1.5
    fist_cooldown: float = 2.0
    swipe_cooldown: float = 1.2
    # Moving the hand back after a swipe looks like a swipe the other way. It only counts if the
    # hand has clearly rested first.
    swipe_back_cooldown: float = 3.0
    rest_before_swipe_back: float = 0.4
    # People rest an open hand between swipes. That must not count as play/pause.
    palm_after_swipe: float = 4.0
    # Shortest time between any two different actions.
    between_actions: float = 0.5
    swipes: SwipeRules = SwipeRules()  # noqa: RUF009 - it cannot be changed
    # Volume change for moving the hand by one palm, and the fastest change per second.
    volume_per_palm: float = 0.2
    volume_per_second: float = 0.5


SHAPE_GAP = 0.2  # A shape may be lost this long without starting again.
# How far a held hand may drift, in palm sizes: the palm, and the middle fingertip. In a small
# wave the palm hardly moves but the fingertips do, so an open palm must be very still.
# Nobody waves with a fist, and a fist looks smaller, so it gets more room.
Drift = tuple[float, float]
PALM_DRIFT: Drift = (0.15, 0.2)
FIST_DRIFT: Drift = (0.5, 0.6)
LONGEST_PAUSE = 0.5  # Without pictures for this long, nothing is known about the hand.
VOLUME_STEP = 0.02
EDGE = 0.15  # The pointer reaches the edge of the screen before the edge of the picture.


def moved(start: Reading, now: Reading, allowed: Drift) -> bool:
    palm, fingertip = distance(start, now), dist(start.fingertip, now.fingertip)
    return palm > allowed[0] * now.size or fingertip > allowed[1] * now.size


class Hold:
    """Measures how long a shape is held. It fires once, then waits until the hand relaxes."""

    def __init__(self, seconds: float, allowed: Drift | None = None) -> None:
        self._seconds = seconds
        self._allowed = allowed
        self._armed = True
        self._clear()

    def _clear(self) -> None:
        self._since: float | None = None
        self._last = 0.0
        self._start: Reading | None = None
        self._pictures = 0

    def reset(self) -> None:
        """The hand has left."""
        self._clear()
        self._armed = True

    def wait_for_release(self) -> None:
        self._armed = False

    def update(self, time: float, reading: Reading | None) -> float:
        """Give the reading while the shape is seen, or None. Returns progress from 0 to 1."""
        if reading is None:
            if self._since is None or time - self._last > SHAPE_GAP:
                self._clear()
                self._armed = True
                return 0.0
        else:
            if self._start is None or (
                self._allowed is not None and moved(self._start, reading, self._allowed)
            ):
                self._since = time
                self._start = reading
                self._pictures = 0
            self._last = time
            self._pictures += 1
        if not self._armed or self._since is None:
            return 0.0
        # A few pictures are needed, so one wrong picture from a slow camera cannot fire.
        progress = min((self._last - self._since) / self._seconds, self._pictures / 3)
        return min(1.0, progress)


@dataclass(frozen=True)
class Status:
    """What the interface shows."""

    enabled: bool = True
    gesture: Gesture | None = None
    confidence: float = 0.0
    hold: float = 0.0
    fired: Command | None = None
    switched: bool = False  # The fist has just turned the gestures on or off.
    pointer: tuple[float, float] | None = None


@dataclass
class _Volume:
    start_y: float
    size: float
    sent: float = 0.0


@dataclass
class _Pointer:
    x: SteadyPointer = field(default_factory=SteadyPointer)
    y: SteadyPointer = field(default_factory=SteadyPointer)
    position: tuple[float, float] | None = None


class Controller:
    def __init__(
        self,
        performer: ActionPerformer,
        mode: Mode = Mode.SLIDES,
        limits: Limits | None = None,
        gesture_map: GestureMap = DEFAULT_MAP,
    ) -> None:
        self._performer = performer
        self._limits = limits or Limits()
        self._map = gesture_map
        self.mode = mode  # The interface may change this at any time.
        self._mode_in_use = mode
        self._enabled = True
        self._main_hand = MainHand()
        self._swipes = SwipeDetector(self._limits.swipes)
        self._holds = {
            Gesture.OPEN_PALM: Hold(self._limits.palm_hold, PALM_DRIFT),
            Gesture.FIST: Hold(self._limits.fist_hold, FIST_DRIFT),
            Gesture.PINCH: Hold(self._limits.pinch_hold),
            Gesture.POINT: Hold(self._limits.point_hold),
        }
        self._last_time: float | None = None
        self._not_before: dict[Gesture, float] = {}
        self._last_swipe: tuple[Gesture, float] | None = None
        self._quiet_until = float("-inf")
        self._forget_hand()

    def _forget_hand(self) -> None:
        self._main_hand.reset()
        self._swipes.reset()
        for hold in self._holds.values():
            hold.reset()
        self._scores = {shape: Smooth(0.06) for shape in SHAPES}
        self._height = Smooth(0.06)
        self._volume: _Volume | None = None
        self._hide_pointer()

    def _hide_pointer(self) -> None:
        shown = getattr(self, "_pointer", None)
        self._pointer = _Pointer()
        if shown is not None and shown.position is not None:
            self._performer.perform(Command(Action.POINTER))

    def reset(self) -> None:
        """Start again, for example when the camera is turned off."""
        self._forget_hand()
        self._enabled = True
        self._last_time = None
        self._not_before.clear()
        self._last_swipe = None
        self._quiet_until = float("-inf")

    def update(self, time: float, hands: tuple[Hand, ...], aspect: float) -> Status:
        """Handle one picture. Time is in seconds and must go up."""
        mode = self.mode
        paused = self._last_time is not None and time - self._last_time > LONGEST_PAUSE
        if paused or mode is not self._mode_in_use:
            self._forget_hand()
        self._mode_in_use = mode
        passed = 0.0 if self._last_time is None else time - self._last_time
        self._last_time = time

        reading = self._main_hand.choose(time, hands, aspect)
        if reading is None and self._main_hand.has_left(time):
            self._forget_hand()
            return Status(enabled=self._enabled)
        if mode is Mode.OFF:
            return Status(enabled=self._enabled)

        shape, confidence = self._best_shape(time, reading)
        progress = {
            gesture: hold.update(time, reading if gesture is shape else None)
            for gesture, hold in self._holds.items()
        }
        if progress[Gesture.FIST] >= 1 and time >= self._not_before.get(Gesture.FIST, time):
            return self._switch(time, confidence)
        if not self._enabled:
            shown = shape if shape is Gesture.FIST else None
            return Status(False, shown, confidence if shown else 0.0, progress[Gesture.FIST])

        swipe = self._swipes.update(time, reading)
        if swipe:
            return self._after_swipe(time, swipe)
        if progress[Gesture.OPEN_PALM] >= 1:
            fired = self._fire(time, Gesture.OPEN_PALM)
            if fired:
                self._not_before[Gesture.OPEN_PALM] = time + self._limits.palm_cooldown
                self._holds[Gesture.OPEN_PALM].wait_for_release()
                return Status(True, Gesture.OPEN_PALM, confidence, 1.0, fired)
        changed = self._update_volume(time, passed, reading, progress[Gesture.PINCH])
        self._update_pointer(time, reading, progress[Gesture.POINT])
        return Status(
            True,
            shape,
            confidence,
            progress[shape] if shape else 0.0,
            changed,
            pointer=self._pointer.position,
        )

    def _best_shape(self, time: float, reading: Reading | None) -> tuple[Gesture | None, float]:
        smooth = {
            shape: self._scores[shape].update(time, reading.scores[shape] if reading else 0.0)
            for shape in SHAPES
        }
        best = max(smooth, key=lambda shape: smooth[shape])
        # The volume should not stop just because the fingers relax a little.
        if self._volume and reading and reading.still_pinched:
            return Gesture.PINCH, max(smooth[Gesture.PINCH], self._limits.confidence)
        if smooth[best] < self._limits.confidence:
            return None, smooth[best]
        return best, smooth[best]

    def _switch(self, time: float, confidence: float) -> Status:
        self._enabled = not self._enabled
        self._holds[Gesture.FIST].wait_for_release()
        self._not_before[Gesture.FIST] = time + self._limits.fist_cooldown
        self._quiet_until = time + self._limits.between_actions
        self._swipes.reset()
        self._volume = None
        self._hide_pointer()
        return Status(self._enabled, Gesture.FIST, confidence, 1.0, switched=True)

    def _fire(self, time: float, gesture: Gesture) -> Command | None:
        """Perform the gesture's action, unless a cooldown forbids it."""
        action = self._map[self._mode_in_use].get(gesture)
        if action is None or time < max(self._quiet_until, self._not_before.get(gesture, time)):
            return None
        command = Command(action)
        self._performer.perform(command)
        self._quiet_until = time + self._limits.between_actions
        return command

    def _after_swipe(self, time: float, swipe: Swipe) -> Status:
        limits = self._limits
        came_back = (
            self._last_swipe is not None
            and self._last_swipe[0] is not swipe.gesture
            and time - self._last_swipe[1] < limits.swipe_back_cooldown
            and swipe.rest < limits.rest_before_swipe_back
        )
        fired = None if came_back else self._fire(time, swipe.gesture)
        if fired:
            self._last_swipe = (swipe.gesture, time)
            # One cooldown for both directions.
            for gesture in (Gesture.SWIPE_LEFT, Gesture.SWIPE_RIGHT):
                self._not_before[gesture] = time + limits.swipe_cooldown
            self._not_before[Gesture.OPEN_PALM] = time + limits.palm_after_swipe
            self._holds[Gesture.OPEN_PALM].wait_for_release()
        return Status(True, swipe.gesture, 1.0, 1.0, fired)

    def _update_volume(
        self, time: float, passed: float, reading: Reading | None, hold: float
    ) -> Command | None:
        if reading is None:
            return None
        height = self._height.update(time, reading.y)
        if hold < 1 or self._map[self._mode_in_use].get(Gesture.PINCH) is not Action.VOLUME:
            self._volume = None
            return None
        if self._volume is None:
            self._volume = _Volume(height, reading.size)
            return None
        volume = self._volume
        moved = (volume.start_y - height) / volume.size
        wanted = moved * self._limits.volume_per_palm - volume.sent
        if abs(wanted) < VOLUME_STEP:
            return None
        most = max(self._limits.volume_per_second * passed, 0.01)
        change = round(max(-most, min(most, wanted)), 2)
        volume.sent += change
        command = Command(Action.VOLUME, change=change)
        self._performer.perform(command)
        return command

    def _update_pointer(self, time: float, reading: Reading | None, hold: float) -> None:
        if hold < 1 or self._map[self._mode_in_use].get(Gesture.POINT) is not Action.POINTER:
            if self._pointer.position is not None:
                self._hide_pointer()
            return
        if reading is None:
            return
        x, y = (min(1.0, max(0.0, (v - EDGE) / (1 - 2 * EDGE))) for v in reading.pointing_at)
        self._pointer.position = (self._pointer.x.update(time, x), self._pointer.y.update(time, y))
        self._performer.perform(Command(Action.POINTER, position=self._pointer.position))
