"""Stops the webcam from slowing down in dim light, while this app uses it.

Many webcams take fewer pictures per second in dim light, to make each one brighter. A fast hand
then becomes a blur that cannot be found. Windows calls this "low-light compensation". It is
turned off while the camera is on, and put back afterwards, because other apps share it.
"""

import ctypes
import logging
import sys
from collections.abc import Callable, Iterator
from itertools import islice
from pathlib import Path
from typing import Any, Protocol

from wavecontrol.files import app_folder

log = logging.getLogger(__name__)


class Setting(Protocol):
    """The camera's low-light setting: the real one or a fake."""

    def get(self) -> bool: ...

    def set(self, on: bool) -> None: ...


def note_file() -> Path:
    return app_folder() / "low-light.txt"


class LowLight:
    """Not every camera has this setting. If anything goes wrong, the camera just works as usual."""

    def __init__(self, open_setting: Callable[[], Setting], note: Path) -> None:
        self._open_setting = open_setting
        self._note = note
        self._setting: Setting | None = None

    def keep_fast(self) -> None:
        try:
            setting = self._open_setting()
            # If the app crashed last time, the setting is still off, but it was on before.
            if not (setting.get() or self._was_left_off()):
                return
            # Written first, so that a crash at any moment can be repaired.
            self._write("off")
            setting.set(False)
            self._setting = setting
        except Exception:
            log.info("This camera has no low-light setting to change", exc_info=True)

    def put_back(self) -> None:
        if self._setting is None:
            return
        try:
            self._setting.set(True)
            self._write("normal")
        except Exception:
            log.warning("The low-light setting could not be put back", exc_info=True)
        self._setting = None

    def _was_left_off(self) -> bool:
        return self._note.exists() and self._note.read_text(encoding="utf-8") == "off"

    def _write(self, text: str) -> None:
        self._note.parent.mkdir(parents=True, exist_ok=True)
        self._note.write_text(text, encoding="utf-8")


if sys.platform == "win32":
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT
    from comtypes.persist import IPropertyBag

    _LOW_LIGHT, _MANUAL = 19, 2
    _DEVICE_LIST = "{62BE5D10-60EB-11d0-BD3B-00A0C911CE86}"
    _CAMERAS = "{860BB310-5D01-11d0-BD3B-00A0C911CE86}"
    _FILTER = "{56a86895-0ad4-11ce-b03a-0020af0ba770}"
    _long, _pointer = ctypes.c_long, ctypes.POINTER

    # Descriptions of the few DirectShow parts that are needed, as Windows defines them.
    class _Moniker(comtypes.IUnknown):
        _iid_ = GUID("{0000000f-0000-0000-C000-000000000046}")
        _methods_ = (
            *(COMMETHOD([], HRESULT, f"unused{number}") for number in range(5)),
            COMMETHOD(
                [],
                HRESULT,
                "BindToObject",
                (["in"], ctypes.c_void_p),
                (["in"], ctypes.c_void_p),
                (["in"], _pointer(GUID)),
                (["out"], _pointer(_pointer(comtypes.IUnknown))),
            ),
            COMMETHOD(
                [],
                HRESULT,
                "BindToStorage",
                (["in"], ctypes.c_void_p),
                (["in"], ctypes.c_void_p),
                (["in"], _pointer(GUID)),
                (["out"], _pointer(_pointer(comtypes.IUnknown))),
            ),
        )

    class _Monikers(comtypes.IUnknown):
        _iid_ = GUID("{00000102-0000-0000-C000-000000000046}")
        _methods_ = (
            COMMETHOD(
                [],
                HRESULT,
                "Next",
                (["in"], ctypes.c_ulong),
                (["out"], _pointer(_pointer(_Moniker))),
                (["out"], _pointer(ctypes.c_ulong)),
            ),
        )

    class _DeviceList(comtypes.IUnknown):
        _iid_ = GUID("{29840822-5B84-11D0-BD3B-00A0C911CE86}")
        _methods_ = (
            COMMETHOD(
                [],
                HRESULT,
                "CreateClassEnumerator",
                (["in"], _pointer(GUID)),
                (["out"], _pointer(_pointer(_Monikers))),
                (["in"], ctypes.c_ulong),
            ),
        )

    class _CameraControl(comtypes.IUnknown):
        _iid_ = GUID("{C6E13370-30AC-11d0-A18C-00A0C9118956}")
        _methods_ = (
            COMMETHOD([], HRESULT, "unused"),
            COMMETHOD([], HRESULT, "Set", (["in"], _long), (["in"], _long), (["in"], _long)),
            COMMETHOD(
                [],
                HRESULT,
                "Get",
                (["in"], _long),
                (["out"], _pointer(_long)),
                (["out"], _pointer(_long)),
            ),
        )

    def _cameras() -> Iterator[Any]:
        """All cameras, in the same order as in OpenCV. This does not turn them on."""
        comtypes.CoInitialize()
        devices = comtypes.CoCreateInstance(GUID(_DEVICE_LIST), _DeviceList)
        found = devices.CreateClassEnumerator(ctypes.byref(GUID(_CAMERAS)), 0)
        while found:  # Windows gives nothing at all if there is no camera.
            camera, count = found.Next(1)
            if not count:
                return
            yield camera

    def camera_names() -> list[str]:
        names = []
        for number, camera in enumerate(_cameras(), start=1):
            try:
                bag = camera.BindToStorage(None, None, ctypes.byref(IPropertyBag._iid_))
                name = bag.QueryInterface(IPropertyBag).Read("FriendlyName", pErrorLog=None)
            except comtypes.COMError:
                name = None
            names.append(str(name or f"Camera {number}"))
        return names

    class DirectShowSetting:
        """Create and use this on one thread only. The number is the same as in OpenCV."""

        def __init__(self, number: int) -> None:
            camera = next(islice(_cameras(), number, None), None)
            if camera is None:
                raise LookupError("no such camera")
            device = camera.BindToObject(None, None, ctypes.byref(GUID(_FILTER)))
            self._control = device.QueryInterface(_CameraControl)

        def get(self) -> bool:
            return bool(self._control.Get(_LOW_LIGHT)[0])

        def set(self, on: bool) -> None:
            self._control.Set(_LOW_LIGHT, int(on), _MANUAL)


def list_cameras() -> list[str] | None:
    """The names of all cameras, or None if they cannot be listed."""
    if sys.platform != "win32":
        return None
    try:
        return camera_names()
    except Exception:
        log.warning("The cameras could not be listed", exc_info=True)
        return None


def for_camera(number: int) -> LowLight | None:
    if sys.platform != "win32":
        return None
    return LowLight(lambda: DirectShowSetting(number), note_file())
