import threading
import time
from collections.abc import Iterator

import numpy as np
import pytest

from fakes import FakeCamera, FakeTracker, fake_controller, hand, make_engine, wait_until
from made_up_hands import make_hand
from wavecontrol import engine as engine_module
from wavecontrol.actions import Action, RecordingPerformer
from wavecontrol.camera import Camera, CameraError, Image
from wavecontrol.control import Controller, Status
from wavecontrol.engine import Engine, Result, SpeedMeter, State
from wavecontrol.tracking import Hand, ModelError


@pytest.fixture(autouse=True)
def no_threads_left() -> Iterator[None]:
    yield
    names = [thread.name for thread in threading.enumerate()]
    assert "camera" not in names
    assert "tracking" not in names


def test_camera_stays_off_until_asked() -> None:
    camera = FakeCamera()
    engine = make_engine(camera)
    time.sleep(0.05)
    assert engine.state is State.OFF
    assert camera.pictures == 0


@pytest.mark.parametrize("hands", [(), (hand(),), (hand(0.2), hand(0.8))])
def test_finds_no_hand_one_hand_or_two(hands: tuple[Hand, ...]) -> None:
    engine = make_engine(FakeCamera(), FakeTracker(hands))
    engine.start()
    wait_until(lambda: engine.latest is not None)
    assert engine.latest is not None
    assert engine.latest.hands == hands
    assert engine.state is State.ON
    assert engine.stop()


def test_stopping_releases_the_camera_once_and_hides_the_picture() -> None:
    camera, tracker = FakeCamera(), FakeTracker()
    engine = make_engine(camera, tracker)
    engine.start()
    wait_until(lambda: engine.latest is not None)
    assert engine.stop()
    assert camera.released == 1
    assert tracker.closed.is_set()
    assert engine.latest is None
    assert engine.error is None


def test_can_be_turned_on_again() -> None:
    camera = FakeCamera()
    engine = make_engine(camera)
    for times in (1, 2, 3):
        engine.start()
        wait_until(lambda: engine.latest is not None)
        assert engine.stop()
        assert camera.released == times


def test_starting_twice_opens_one_camera() -> None:
    opened = []

    def open_camera() -> Camera:
        opened.append(1)
        return FakeCamera()

    engine = Engine(open_camera, FakeTracker, fake_controller())
    engine.start()
    engine.start()
    wait_until(lambda: engine.latest is not None)
    assert engine.stop()
    assert len(opened) == 1


def test_off_is_only_shown_after_the_camera_is_released() -> None:
    may_release = threading.Event()

    class SlowToRelease(FakeCamera):
        def release(self) -> None:
            may_release.wait(5)
            super().release()

    camera = SlowToRelease()
    engine = make_engine(camera)
    engine.start()
    wait_until(lambda: engine.latest is not None)
    engine.request_stop()
    time.sleep(0.05)
    assert engine.state is State.STOPPING
    may_release.set()
    wait_until(lambda: engine.state is State.OFF)
    assert camera.released == 1


def test_stopping_while_the_camera_is_still_opening_releases_it() -> None:
    camera = FakeCamera()

    def open_slowly() -> Camera:
        time.sleep(0.2)
        return camera

    engine = Engine(open_slowly, FakeTracker, fake_controller())
    engine.start()
    assert engine.state is State.STARTING
    assert engine.stop()
    assert camera.released == 1


def test_unplugged_camera_gives_a_message_and_is_released(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine_module, "SECONDS_WITHOUT_PICTURE", 0.1)
    camera = FakeCamera()
    engine = make_engine(camera)
    engine.start()
    wait_until(lambda: engine.latest is not None)
    camera.unplugged = True
    wait_until(lambda: engine.state is State.OFF)
    assert "stopped sending pictures" in (engine.error or "")
    assert camera.released == 1


def test_a_short_gap_in_pictures_is_not_an_error() -> None:
    camera = FakeCamera()
    engine = make_engine(camera)
    engine.start()
    wait_until(lambda: engine.latest is not None)
    camera.unplugged = True
    time.sleep(0.1)
    camera.unplugged = False
    seen = camera.pictures
    wait_until(lambda: camera.pictures > seen)
    assert engine.state is State.ON
    assert engine.stop()


def test_camera_that_cannot_open_shows_its_message() -> None:
    def cannot_open() -> Camera:
        raise CameraError("in use")

    engine = Engine(cannot_open, FakeTracker, fake_controller())
    engine.start()
    wait_until(lambda: engine.state is State.OFF)
    assert engine.error == "in use"


def test_broken_tracking_releases_the_camera() -> None:
    camera, tracker = FakeCamera(), FakeTracker()
    tracker.broken = True
    engine = make_engine(camera, tracker)
    engine.start()
    wait_until(lambda: engine.state is State.OFF)
    assert "unexpected problem" in (engine.error or "")
    assert camera.released == 1


def test_missing_model_shows_its_message_and_releases_the_camera() -> None:
    camera = FakeCamera()

    def no_model() -> FakeTracker:
        raise ModelError("model missing")

    engine = Engine(lambda: camera, no_model, fake_controller())
    engine.start()
    wait_until(lambda: engine.state is State.OFF)
    assert engine.error == "model missing"
    assert engine.stop()


def test_slow_tracking_skips_old_pictures() -> None:
    camera, tracker = FakeCamera(seconds_per_picture=0.005), FakeTracker(seconds=0.05)
    engine = make_engine(camera, tracker)
    engine.start()
    wait_until(lambda: len(tracker.times) >= 8)
    result = engine.latest
    assert engine.stop()
    assert camera.pictures > 2 * len(tracker.times)
    # With a queue, the delay would keep growing. Here it stays near one tracking step.
    assert result is not None
    assert result.delay < 0.15


def test_low_frame_rate_still_works() -> None:
    engine = make_engine(FakeCamera(seconds_per_picture=0.2))
    engine.start()
    wait_until(lambda: engine.latest is not None)
    assert engine.stop()


def test_tracking_time_always_goes_up() -> None:
    tracker = FakeTracker()
    engine = make_engine(FakeCamera(seconds_per_picture=0), tracker)
    engine.start()
    wait_until(lambda: len(tracker.times) >= 50)
    assert engine.stop()
    assert all(b > a for a, b in zip(tracker.times, tracker.times[1:], strict=False))


@pytest.mark.parametrize(("brightness", "dark"), [(10, True), (128, False)])
def test_poor_light_is_noticed(brightness: int, dark: bool) -> None:
    engine = make_engine(FakeCamera(brightness=brightness))
    engine.start()
    wait_until(lambda: engine.latest is not None)
    result = engine.latest
    assert engine.stop()
    assert result is not None
    assert result.is_dark is dark


def test_picture_is_mirrored_and_red_green_blue() -> None:
    class HalfBlue(FakeCamera):
        def read(self) -> Image:
            time.sleep(0.005)
            image = np.zeros((48, 64, 3), dtype=np.uint8)
            image[:, :32, 0] = 255  # Blue on the camera's left side.
            return image

    engine = make_engine(HalfBlue())
    engine.start()
    wait_until(lambda: engine.latest is not None)
    result = engine.latest
    assert engine.stop()
    assert result is not None
    assert list(result.picture[0, 0]) == [0, 0, 0]
    assert list(result.picture[0, 63]) == [0, 0, 255]


def test_speed_meter() -> None:
    meter = SpeedMeter()
    assert meter.speed() is None
    blank = np.zeros((1, 1, 3), dtype=np.uint8)
    for number in range(11):
        meter.add(Result(blank, (), Status(), 128, number * 0.05, number * 0.05 + 0.03))
    speed = meter.speed()
    assert speed is not None
    assert speed.frames_per_second == pytest.approx(20)
    assert speed.delay == pytest.approx(0.03)


def test_gestures_reach_the_performer_and_the_result() -> None:
    fake = RecordingPerformer()
    tracker = FakeTracker((make_hand("palm"),))
    engine = make_engine(FakeCamera(seconds_per_picture=0.02), tracker, Controller(fake))
    engine.start()
    wait_until(lambda: fake.commands != [])
    assert engine.latest is not None
    assert engine.latest.status.gesture is not None
    assert engine.stop()
    assert fake.actions == [Action.PLAY_PAUSE]


def test_unplugging_the_camera_hides_the_pointer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine_module, "SECONDS_WITHOUT_PICTURE", 0.1)
    fake, camera = RecordingPerformer(), FakeCamera(seconds_per_picture=0.02)
    engine = make_engine(camera, FakeTracker((make_hand("point"),)), Controller(fake))
    engine.start()
    wait_until(lambda: fake.commands != [])
    camera.unplugged = True
    wait_until(lambda: engine.state is State.OFF)
    assert fake.commands[-1].position is None
