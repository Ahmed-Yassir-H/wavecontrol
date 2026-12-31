import sys
from typing import Any

import cv2
import pytest

from wavecontrol import camera, low_light
from wavecontrol.camera import CameraError, Webcam


class FakeCapture:
    def __init__(self, *_: Any) -> None:
        self.released = False
        FakeCapture.last = self

    last: "FakeCapture"

    def isOpened(self) -> bool:
        return False

    def release(self) -> None:
        self.released = True


@pytest.fixture(autouse=True)
def never_open_the_real_webcam(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cv2, "VideoCapture", FakeCapture)


def test_blocked_camera_explains_where_to_allow_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(camera, "access_is_denied", lambda: True)
    with pytest.raises(CameraError, match="Privacy & security"):
        Webcam()


@pytest.mark.parametrize(
    ("cameras", "message"),
    [
        ([], "No camera was found"),
        (["HP Camera"], "Another app"),
        (None, "Another app"),  # The cameras could not be listed.
    ],
)
def test_missing_or_busy_camera_is_explained_and_released(
    monkeypatch: pytest.MonkeyPatch, cameras: list[str] | None, message: str
) -> None:
    monkeypatch.setattr(camera, "access_is_denied", lambda: False)
    monkeypatch.setattr(low_light, "list_cameras", lambda: cameras)
    with pytest.raises(CameraError, match=message):
        Webcam()
    assert FakeCapture.last.released


@pytest.mark.skipif(sys.platform != "win32", reason="reads the Windows settings")
@pytest.mark.parametrize(("value", "denied"), [("Deny", True), ("Allow", False)])
def test_windows_privacy_setting(monkeypatch: pytest.MonkeyPatch, value: str, denied: bool) -> None:
    import winreg

    monkeypatch.setattr(winreg, "QueryValueEx", lambda *_: (value, 1))
    assert camera.access_is_denied() is denied


@pytest.mark.skipif(sys.platform != "win32", reason="reads the Windows settings")
def test_missing_privacy_setting_does_not_block(monkeypatch: pytest.MonkeyPatch) -> None:
    import winreg

    def missing(*_: Any) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(winreg, "OpenKey", missing)
    assert camera.access_is_denied() is False
