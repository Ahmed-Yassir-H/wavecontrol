"""Runs the camera and the hand tracking beside the interface, so the window never freezes.

One thread reads the camera and a second one finds hands and gestures. Only the newest
picture is kept: if the computer is slow, old ones are skipped instead of building up a delay.
Pictures only ever live in memory.
"""

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from statistics import median

import cv2
import numpy as np

from wavecontrol.camera import Camera, CameraError, Image
from wavecontrol.control import Controller, Mode, Status
from wavecontrol.tracking import Hand, HandTracker, ModelError

log = logging.getLogger(__name__)

# A camera that sends nothing for this long counts as unplugged.
SECONDS_WITHOUT_PICTURE = 2.0
# Average brightness, from 0 (black) to 255 (white), below which hands are hard to see.
DARK_BELOW = 50.0
# Webcams slow down in poor light. Below this many pictures per second, fast swipes are missed.
SLOW_BELOW = 20.0


class State(Enum):
    OFF = "off"
    STARTING = "starting"
    ON = "on"
    STOPPING = "stopping"


@dataclass(frozen=True)
class Result:
    """One processed picture. Mirrored, so it looks like a mirror to the user."""

    picture: Image
    hands: tuple[Hand, ...]
    status: Status
    brightness: float
    captured_at: float
    finished_at: float

    @property
    def delay(self) -> float:
        """Seconds between receiving the picture and knowing the gesture."""
        return self.finished_at - self.captured_at

    @property
    def is_dark(self) -> bool:
        return self.brightness < DARK_BELOW


@dataclass(frozen=True)
class Speed:
    frames_per_second: float
    delay: float


class SpeedMeter:
    """Measures the last second or so."""

    def __init__(self, size: int = 30) -> None:
        self._results: deque[tuple[float, float]] = deque(maxlen=size)

    def add(self, result: Result) -> None:
        self._results.append((result.finished_at, result.delay))

    @property
    def is_full(self) -> bool:
        return len(self._results) == self._results.maxlen

    @property
    def is_slow(self) -> bool:
        speed = self.speed()
        return self.is_full and speed is not None and speed.frames_per_second < SLOW_BELOW

    def speed(self) -> Speed | None:
        if len(self._results) < 2:
            return None
        seconds = self._results[-1][0] - self._results[0][0]
        if seconds <= 0:
            return None
        delay = median(delay for _, delay in self._results)
        return Speed((len(self._results) - 1) / seconds, delay)


class _Session:
    """One period with the camera on. A new one is made each time, so nothing old is left over."""

    def __init__(
        self,
        open_camera: Callable[[], Camera],
        make_tracker: Callable[[], HandTracker],
        controller: Controller,
    ) -> None:
        self._open_camera = open_camera
        self._make_tracker = make_tracker
        self._controller = controller
        self._stop = threading.Event()
        self._news = threading.Condition()
        self._waiting: tuple[float, Image] | None = None
        self.latest: Result | None = None
        self.error: str | None = None
        self.camera_open = False
        self._threads = (
            threading.Thread(target=self._read_camera, name="camera", daemon=True),
            threading.Thread(target=self._find_hands, name="tracking", daemon=True),
        )
        for thread in self._threads:
            thread.start()

    @property
    def state(self) -> State:
        if not self.running:
            return State.OFF
        if self._stop.is_set():
            return State.STOPPING
        return State.ON if self.camera_open else State.STARTING

    @property
    def running(self) -> bool:
        return any(thread.is_alive() for thread in self._threads)

    def request_stop(self) -> None:
        self._stop.set()
        with self._news:
            self._news.notify_all()

    def wait(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        for thread in self._threads:
            thread.join(max(0.0, end - time.monotonic()))

    def _fail(self, message: str) -> None:
        if self.error is None and not self._stop.is_set():
            self.error = message
        self.request_stop()

    def _read_camera(self) -> None:
        camera: Camera | None = None
        try:
            camera = self._open_camera()
            self.camera_open = True
            last_picture = time.monotonic()
            while not self._stop.is_set():
                picture = camera.read()
                now = time.monotonic()
                if picture is not None:
                    last_picture = now
                    with self._news:
                        self._waiting = (time.perf_counter(), picture)
                        self._news.notify()
                elif now - last_picture > SECONDS_WITHOUT_PICTURE:
                    self._fail(
                        "The camera stopped sending pictures. Check that it is connected."
                        if self.latest
                        else "The camera sends no pictures. Another app may be using it, or its "
                        "privacy cover may be closed."
                    )
                else:
                    self._stop.wait(0.01)
        except CameraError as error:
            self._fail(str(error))
        except Exception:
            log.exception("The camera failed")
            self._fail("The camera stopped because of an unexpected problem.")
        finally:
            if camera is not None:
                camera.release()
            self.camera_open = False
            self.request_stop()

    def _find_hands(self) -> None:
        tracker: HandTracker | None = None
        try:
            tracker = self._make_tracker()
            started = time.perf_counter()
            last_milliseconds = -1
            while True:
                with self._news:
                    self._news.wait_for(lambda: self._waiting is not None or self._stop.is_set())
                    if self._stop.is_set() or self._waiting is None:
                        return
                    captured_at, picture = self._waiting
                    self._waiting = None
                mirrored = cv2.cvtColor(cv2.flip(picture, 1), cv2.COLOR_BGR2RGB)
                rgb: Image = np.ascontiguousarray(mirrored, dtype=np.uint8)
                # The tracker refuses a time that does not go up.
                milliseconds = max(last_milliseconds + 1, int((captured_at - started) * 1000))
                last_milliseconds = milliseconds
                hands = tracker.find_hands(rgb, milliseconds)
                # Every 8th dot is enough to judge the light.
                brightness = float(rgb[::8, ::8].mean())
                height, width = rgb.shape[:2]
                status = self._controller.update(captured_at, hands, width / height)
                self.latest = Result(
                    rgb, hands, status, brightness, captured_at, time.perf_counter()
                )
        except ModelError as error:
            self._fail(str(error))
        except Exception:
            log.exception("Hand tracking failed")
            self._fail("Hand tracking stopped because of an unexpected problem.")
        finally:
            if tracker is not None:
                tracker.close()
            # Hides the pointer and forgets half-finished gestures.
            self._controller.reset()
            self.request_stop()


class Engine:
    """Turns the camera and the hand tracking on and off."""

    def __init__(
        self,
        open_camera: Callable[[], Camera],
        make_tracker: Callable[[], HandTracker],
        controller: Controller,
    ) -> None:
        self._open_camera = open_camera
        self._make_tracker = make_tracker
        self.controller = controller
        self._session: _Session | None = None

    @property
    def state(self) -> State:
        """OFF is only reported once the camera has really been released."""
        return self._session.state if self._session else State.OFF

    @property
    def error(self) -> str | None:
        return self._session.error if self._session else None

    @property
    def latest(self) -> Result | None:
        """The newest result while the camera is on."""
        if self._session is None or self._session.state is not State.ON:
            return None
        return self._session.latest

    def start(self) -> None:
        if self.state is State.OFF:
            self._session = _Session(self._open_camera, self._make_tracker, self.controller)

    def switch(self) -> None:
        """Turn the camera on if it is off, and off if it is on."""
        if self.state is not State.OFF:
            self.request_stop()
        elif self.controller.mode is not Mode.OFF:
            self.start()

    def set_mode(self, mode: Mode) -> None:
        self.controller.mode = mode
        if mode is Mode.OFF:
            self.request_stop()  # Off means that the camera is off too.

    def request_stop(self) -> None:
        """Ask the camera to stop, without waiting for it. Any thread may call this."""
        if self._session:
            self._session.request_stop()

    def stop(self, seconds: float = 5.0) -> bool:
        """Stop and wait. True if the camera has been released."""
        self.request_stop()
        if self._session:
            self._session.wait(seconds)
        return self.state is State.OFF
