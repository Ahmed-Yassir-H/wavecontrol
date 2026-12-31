"""Opens the webcam, reads pictures into memory, and lets the webcam go again."""

import sys
from typing import Protocol

import cv2
import numpy as np
from numpy.typing import NDArray

from wavecontrol import low_light

Image = NDArray[np.uint8]


class CameraError(Exception):
    """A camera problem, with a message that can be shown to the user."""


class Camera(Protocol):
    """Anything that gives pictures: the real webcam or a fake one."""

    def read(self) -> Image | None:
        """The next picture (blue, green, red), or None if there was none."""
        ...

    def release(self) -> None: ...


class Webcam:
    def __init__(self, number: int = 0, width: int = 640, height: int = 480) -> None:
        if access_is_denied():
            raise CameraError(
                "Windows is blocking the camera. Open Settings > Privacy & security > Camera, "
                "and allow desktop apps to use it."
            )
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        self._capture = cv2.VideoCapture(number, backend)
        if not self._capture.isOpened():
            self._capture.release()
            if low_light.list_cameras() == []:
                raise CameraError("No camera was found. Connect one, then try again.")
            raise CameraError(
                "The camera could not be opened. Another app may be using it, such as a video "
                "call. Close that app, then try again."
            )
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        # Keep one picture waiting at most, so the preview does not lag behind.
        self._capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._low_light = low_light.for_camera(number)
        if self._low_light:
            self._low_light.keep_fast()

    def read(self) -> Image | None:
        worked, picture = self._capture.read()
        return np.asarray(picture, dtype=np.uint8) if worked else None

    def release(self) -> None:
        try:
            if self._low_light:
                self._low_light.put_back()
        finally:
            self._capture.release()


def access_is_denied() -> bool:
    """True if a Windows privacy setting stops desktop apps from using the camera."""
    if sys.platform != "win32":
        return False
    import winreg

    folder = (
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam"
    )
    places = (
        (winreg.HKEY_LOCAL_MACHINE, folder),
        (winreg.HKEY_CURRENT_USER, folder),
        (winreg.HKEY_CURRENT_USER, folder + r"\NonPackaged"),
    )
    for root, path in places:
        try:
            with winreg.OpenKey(root, path) as key:
                if winreg.QueryValueEx(key, "Value")[0] == "Deny":
                    return True
        except OSError:
            continue  # Not set, so this place does not block anything.
    return False
