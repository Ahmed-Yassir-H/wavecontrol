"""Decides when a gesture may trigger an action. This is where accidents are prevented."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from math import dist
from typing import Protocol

from wavecontrol.actions import Action, ActionPerformer, Command
from wavecontrol.gestures import SHAPES, Gesture, Reading, distance
from wavecontrol.main_hand import LEFT_AFTER, SMALLEST, MainHand
from wavecontrol.smoothing import Smooth, SteadyPointer
from wavecontrol.swipes import Swipe, SwipeDetector, SwipeRules
from wavecontrol.throws import ThrowDetector, ThrowModel
from wavecontrol.tracking import Hand, Side


class Mode(StrEnum):
    SLIDES = "slides"
    MUSIC = "music"
    OFF = "off"


# Custom gestures have names such as custom-3.
GestureMap = Mapping[Mode, Mapping[str, Action]]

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
    # For a hand that is raised with this shape. Strangers' resting hands often look like a palm
    # or a fist, but they were nearly always in the picture before, so those must hold longer.
    palm_hold: float = 1.5
    palm_hold_in_view: float = 2.5
    fist_hold: float = 1.0
    fist_hold_in_view: float = 3.0  # A wrong fist turns everything off, so it needs the most care.
    custom_hold: float = 0.7
    pinch_hold: float = 0.3
    point_hold: float = 0.5  # Long enough not to flash while another gesture is formed.
    palm_cooldown: float = 1.5
    fist_cooldown: float = 2.0
    custom_cooldown: float = 1.5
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
    throw_sure: float = 0.88  # How sure the learned detector must be: see throws.py.
    # Volume change for moving the hand by one palm, and the fastest change per second.
    volume_per_palm: float = 0.2
    # A resting pinch drifts a little, in palm sizes. Only a clear movement starts the change.
    volume_starts_at: float = 0.3
    volume_per_second: float = 0.5


SHAPE_GAP = 0.2  # A shape may be lost this long without starting again.
# A shape seen this soon after the hand appears was raised on purpose. People raise the hand first
# and then form the shape, which takes about a second.
RAISED_WITHIN = 1.5
# The camera often loses a resting hand for a moment, in the middle of the picture. That does not
# make it a raised hand. A hand that was lowered disappears near the edge, or stays away longer.
REALLY_GONE_AFTER = 1.0  # Seconds.
NEAR_EDGE = 1.0  # Palm sizes.
# How far a held hand may drift, in palm sizes: the palm, and the middle fingertip. In a small
# wave the palm hardly moves but the fingertips do, so an open palm must be very still.
# Nobody waves with a fist, and a fist looks smaller, so it gets more room.
Drift = tuple[float, float]
PALM_DRIFT: Drift = (0.15, 0.2)
FIST_DRIFT: Drift = (0.5, 0.6)
# A hand on its way to another gesture often looks pinched. A real pinch starts calmly.
PINCH_DRIFT: Drift = (0.3, 0.4)
LONGEST_PAUSE = 0.5  # Without pictures for this long, nothing is known about the hand.
VOLUME_STEP = 0.02
EDGE = 0.15  # The pointer reaches the edge of the screen before the edge of the picture.


def is_near_edge(reading: Reading, aspect: float) -> bool:
    x, y = reading.x, reading.y
    return min(x, aspect - x, y, 1 - y) < NEAR_EDGE * reading.size


def moved(start: Reading, now: Reading, allowed: Drift) -> bool:
    palm, fingertip = distance(start, now), dist(start.fingertip, now.fingertip)
    return palm > allowed[0] * now.size or fingertip > allowed[1] * now.size


class Hold:
    """Measures how long a shape is held. It fires once, then waits until the hand relaxes."""

    def __init__(
        self,
        seconds: float,
        allowed: Drift | None = None,
        if_in_view: float | None = None,
        then_free: bool = False,
    ) -> None:
        """If_in_view is the time for a hand that was in the picture before, in another shape.

        Then_free means that the hand may move after it has been still for long enough.
        """
        self._raised = seconds
        self._in_view = seconds if if_in_view is None else if_in_view
        self._allowed = allowed
        self._then_free = then_free
        self._armed = True
        self._clear()

    def _clear(self) -> None:
        self._seconds: float | None = None  # Decided when the shape begins.
        self._since: float | None = None
        self._last = 0.0
        self._start: Reading | None = None
        self._pictures = 0
        self._is_free = False

    def reset(self) -> None:
        """The hand has left."""
        self._clear()
        self._armed = True

    def wait_for_release(self) -> None:
        self._armed = False

    def update(self, time: float, reading: Reading | None, in_view: float = 0.0) -> float:
        """Give the reading while the shape is seen, or None. Returns progress from 0 to 1.

        In_view is how long the hand has been in the picture, whatever its shape.
        """
        if reading is None:
            if self._since is None or time - self._last > SHAPE_GAP:
                self._clear()
                self._armed = True
                return 0.0
        else:
            if self._seconds is None:
                self._seconds = self._raised if in_view < RAISED_WITHIN else self._in_view
            must_be_still = self._allowed is not None and not self._is_free
            if self._start is None or (
                must_be_still and moved(self._start, reading, self._allowed or (0, 0))
            ):
                self._since = time
                self._start = reading
                self._pictures = 0
            self._last = time
            self._pictures += 1
        if not self._armed or self._since is None or self._seconds is None:
            return 0.0
        # A few pictures are needed, so one wrong picture from a slow camera cannot fire.
        progress = min((self._last - self._since) / self._seconds, self._pictures / 3)
        if progress >= 1 and self._then_free:
            self._is_free = True
        return min(1.0, progress)


class CustomShapes(Protocol):
    """Recognises the user's own gestures: see custom.py."""

    def find(self, hand: Hand, aspect: float) -> tuple[str | None, float]:
        """The number of the gesture and how sure this is, from 0 to 1."""
        ...


@dataclass(frozen=True)
class Setup:
    """Everything the user can change about how gestures are understood."""

    limits: Limits = field(default_factory=Limits)
    gesture_map: GestureMap = field(default_factory=lambda: DEFAULT_MAP)
    side: Side | None = None
    smallest_hand: float = SMALLEST
    custom: CustomShapes | None = None
    throw_model: ThrowModel | None = None  # None means the one that comes with the app.


@dataclass(frozen=True)
class Status:
    """What the interface shows."""

    enabled: bool = True
    gesture: str | None = None  # A Gesture, or the number of a custom one.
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
    started: bool = False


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
        self._real = performer
        # While this is set, for example during practice, commands go here instead.
        self.instead: ActionPerformer | None = None
        # Called with every gesture that did something, so that no short one is overlooked.
        self.when_done: Callable[[str], None] | None = None
        self.wake = False  # Set this to turn gestures on again without a fist.
        self.mode = mode  # The interface may change this at any time.
        self._mode_in_use = mode
        self._enabled = True
        self._last_time: float | None = None
        self._in_view_since: float | None = None
        self._last_seen = float("-inf")
        self._left_at_edge = False
        self._not_before: dict[str, float] = {}
        self._last_swipe: tuple[Gesture, float] | None = None
        self._quiet_until = float("-inf")
        self._pointer = _Pointer()
        self._setup = self.setup = Setup(limits or Limits(), gesture_map)
        self._use(self._setup)

    def _use(self, setup: Setup) -> None:
        self._setup = setup
        self._limits = limits = setup.limits
        self._map = setup.gesture_map
        self._main_hand = MainHand(setup.smallest_hand, setup.side)
        self._swipes = SwipeDetector(limits.swipes)
        self._throws = ThrowDetector(limits.throw_sure, setup.throw_model)
        self._holds = {
            Gesture.OPEN_PALM: Hold(limits.palm_hold, PALM_DRIFT, limits.palm_hold_in_view),
            Gesture.FIST: Hold(limits.fist_hold, FIST_DRIFT, limits.fist_hold_in_view),
            Gesture.PINCH: Hold(limits.pinch_hold, PINCH_DRIFT, then_free=True),
            Gesture.POINT: Hold(limits.point_hold),
        }
        self._custom_hold = Hold(limits.custom_hold, FIST_DRIFT)
        self._custom_shape: str | None = None
        self._forget_hand()

    def _perform(self, command: Command) -> None:
        (self.instead or self._real).perform(command)

    def _forget_hand(self) -> None:
        self._main_hand.reset()
        self._swipes.reset()
        self._throws.reset()
        for hold in (*self._holds.values(), self._custom_hold):
            hold.reset()
        self._scores = {shape: Smooth(0.06) for shape in SHAPES}
        self._height = Smooth(0.06)
        self._volume: _Volume | None = None
        self._hide_pointer()

    def _hide_pointer(self) -> None:
        was_shown = self._pointer.position is not None
        self._pointer = _Pointer()
        if was_shown:
            self._perform(Command(Action.POINTER))

    def reset(self) -> None:
        """Start again, for example when the camera is turned off."""
        self._forget_hand()
        self._enabled = True
        self._last_time = None
        self._in_view_since = None
        self._not_before.clear()
        self._last_swipe = None
        self._quiet_until = float("-inf")

    def update(self, time: float, hands: tuple[Hand, ...], aspect: float) -> Status:
        """Handle one picture. Time is in seconds and must go up."""
        if self.wake:
            self.wake, self._enabled = False, True
        status = self._handle(time, hands, aspect)
        did_something = status.fired or status.switched or status.pointer
        if self.when_done and status.gesture and did_something:
            self.when_done(status.gesture)
        return status

    def _handle(self, time: float, hands: tuple[Hand, ...], aspect: float) -> Status:
        if self.setup is not self._setup:
            self._use(self.setup)
        mode = self.mode
        paused = self._last_time is not None and time - self._last_time > LONGEST_PAUSE
        if paused or mode is not self._mode_in_use:
            self._forget_hand()
        if mode is not self._mode_in_use:
            self._in_view_since = None
        self._mode_in_use = mode
        passed = 0.0 if self._last_time is None else time - self._last_time
        self._last_time = time

        reading = self._main_hand.choose(time, hands, aspect)
        if reading is None and self._main_hand.has_left(time):
            self._forget_hand()
            return Status(enabled=self._enabled)
        if mode is Mode.OFF:
            return Status(enabled=self._enabled)

        if reading is not None:
            gone = time - self._last_seen
            left = gone >= (LEFT_AFTER if self._left_at_edge else REALLY_GONE_AFTER)
            if self._in_view_since is None or left:
                self._in_view_since = time
            self._last_seen = time
            self._left_at_edge = is_near_edge(reading, aspect)
        in_view = time - self._in_view_since if self._in_view_since is not None else 0.0
        shape, confidence = self._best_shape(time, reading)
        progress = {
            gesture: hold.update(time, reading if gesture is shape else None, in_view)
            for gesture, hold in self._holds.items()
        }
        custom, custom_sure = self._custom(reading, aspect) if shape is None else (None, 0.0)
        custom_progress = self._hold_custom(time, reading, custom)
        if progress[Gesture.FIST] >= 1 and time >= self._not_before.get(Gesture.FIST, time):
            return self._switch(time, confidence)
        if not self._enabled:
            shown = shape if shape is Gesture.FIST else None
            return Status(False, shown, confidence if shown else 0.0, progress[Gesture.FIST])

        # Two ways to swipe: with an open palm, or by throwing the hand open.
        swipe = self._swipes.update(time, reading)
        throw = self._throws.update(time, reading, aspect)
        if throw and not swipe:
            swipe = Swipe(throw, self._swipes.rest_before(time))
        if swipe:
            return self._after_swipe(time, swipe)
        if progress[Gesture.OPEN_PALM] >= 1:
            fired = self._fire(time, Gesture.OPEN_PALM)
            if fired:
                self._not_before[Gesture.OPEN_PALM] = time + self._limits.palm_cooldown
                self._holds[Gesture.OPEN_PALM].wait_for_release()
                return Status(True, Gesture.OPEN_PALM, confidence, 1.0, fired)
        if custom and custom_progress >= 1:
            fired = self._fire(time, custom)
            if fired:
                self._not_before[custom] = time + self._limits.custom_cooldown
                self._custom_hold.wait_for_release()
            return Status(True, custom, custom_sure, 1.0, fired)
        changed = self._update_volume(time, passed, reading, progress[Gesture.PINCH])
        self._update_pointer(time, reading, progress[Gesture.POINT])
        if custom:
            return Status(True, custom, custom_sure, custom_progress)
        return Status(
            True,
            shape,
            confidence,
            progress[shape] if shape else 0.0,
            changed,
            pointer=self._pointer.position,
        )

    def _custom(self, reading: Reading | None, aspect: float) -> tuple[str | None, float]:
        """The built-in gestures come first. Only an unknown shape can be a custom one."""
        if self._setup.custom is None or reading is None:
            return None, 0.0
        number, sure = self._setup.custom.find(reading.hand, aspect)
        return (number, sure) if sure >= self._limits.confidence else (None, sure)

    def _hold_custom(self, time: float, reading: Reading | None, custom: str | None) -> float:
        if custom and custom != self._custom_shape:
            self._custom_hold.reset()  # Another gesture must be held from the start.
            self._custom_shape = custom
        return self._custom_hold.update(time, reading if custom else None)

    def _best_shape(self, time: float, reading: Reading | None) -> tuple[Gesture | None, float]:
        smooth = {
            shape: self._scores[shape].update(time, reading.scores[shape] if reading else 0.0)
            for shape in SHAPES
        }
        best = max(smooth, key=lambda shape: smooth[shape])
        # The volume should not stop just because the fingers relax a little.
        if self._volume and self._volume.started and reading and reading.still_pinched:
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

    def _fire(self, time: float, gesture: str) -> Command | None:
        """Perform the gesture's action, unless a cooldown forbids it."""
        action = self._map[self._mode_in_use].get(gesture)
        if action is None or time < max(self._quiet_until, self._not_before.get(gesture, time)):
            return None
        command = Command(action)
        self._perform(command)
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
        if not volume.started:
            if abs(moved) < self._limits.volume_starts_at:
                return None
            volume.started, volume.start_y = True, height  # Counted from here, without a jump.
            return None
        wanted = moved * self._limits.volume_per_palm - volume.sent
        if abs(wanted) < VOLUME_STEP:
            return None
        most = max(self._limits.volume_per_second * passed, 0.01)
        change = round(max(-most, min(most, wanted)), 2)
        volume.sent += change
        command = Command(Action.VOLUME, change=change)
        self._perform(command)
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
        self._perform(Command(Action.POINTER, position=self._pointer.position))
