from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest

from wavecontrol import camera, low_light
from wavecontrol.camera import Webcam
from wavecontrol.low_light import LowLight


class FakeSetting:
    def __init__(self, on: bool = True) -> None:
        self.on = on
        self.changes: list[bool] = []

    def get(self) -> bool:
        return self.on

    def set(self, on: bool) -> None:
        self.on = on
        self.changes.append(on)


def test_setting_is_off_while_used_and_put_back_after(tmp_path: Path) -> None:
    setting, note = FakeSetting(), tmp_path / "folder" / "note.txt"
    low = LowLight(lambda: setting, note)
    low.keep_fast()
    assert not setting.on
    assert note.read_text() == "off"
    low.put_back()
    low.put_back()
    assert setting.changes == [False, True]
    assert note.read_text() == "normal"


def test_a_user_who_turned_it_off_keeps_it_off(tmp_path: Path) -> None:
    setting = FakeSetting(on=False)
    low = LowLight(lambda: setting, tmp_path / "note.txt")
    low.keep_fast()
    low.put_back()
    assert setting.changes == []


def test_setting_is_repaired_after_a_crash(tmp_path: Path) -> None:
    setting, note = FakeSetting(), tmp_path / "note.txt"
    LowLight(lambda: setting, note).keep_fast()  # The app crashes here.
    again = LowLight(lambda: setting, note)
    again.keep_fast()
    again.put_back()
    assert setting.on


def test_camera_without_the_setting_still_works(tmp_path: Path) -> None:
    def missing() -> FakeSetting:
        raise OSError("not supported")

    low = LowLight(missing, tmp_path / "note.txt")
    low.keep_fast()
    low.put_back()
    assert list(tmp_path.iterdir()) == []


def test_webcam_puts_the_setting_back_before_it_is_released(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    order: list[str] = []

    class Capture:
        def __init__(self, *_: Any) -> None: ...
        def isOpened(self) -> bool:
            return True

        def set(self, *_: Any) -> bool:
            return True

        def read(self) -> tuple[bool, Any]:
            return True, np.zeros((2, 2, 3), np.uint8)

        def release(self) -> None:
            order.append("camera released")

    class Noisy(FakeSetting):
        def set(self, on: bool) -> None:
            order.append(f"low light {'on' if on else 'off'}")

    monkeypatch.setattr(cv2, "VideoCapture", Capture)
    monkeypatch.setattr(camera, "access_is_denied", lambda: False)
    fake = LowLight(Noisy, tmp_path / "note.txt")
    monkeypatch.setattr(low_light, "for_camera", lambda _: fake)
    webcam = Webcam()
    assert webcam.read() is not None
    webcam.release()
    assert order == ["low light off", "low light on", "camera released"]
