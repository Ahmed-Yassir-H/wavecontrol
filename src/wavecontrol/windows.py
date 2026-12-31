"""The few Windows functions this app uses. Nothing here listens to the keyboard."""

import ctypes
import logging
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes
from pathlib import PureWindowsPath

from wavecontrol.desktop import Key

log = logging.getLogger(__name__)

if sys.platform != "win32":
    raise ImportError("WaveControl can only control Windows for now")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _KeyInput(ctypes.Structure):
    _fields_ = (
        ("key", wintypes.WORD),
        ("scan", wintypes.WORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra", ctypes.c_size_t),
    )


class _MouseInput(ctypes.Structure):
    """Never used. Windows needs it to know the right size of an input."""

    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("data", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra", ctypes.c_size_t),
    )


class _AnyInput(ctypes.Union):
    _fields_ = (("key", _KeyInput), ("mouse", _MouseInput))


class _Input(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("data", _AnyInput))


KEYBOARD, EXTENDED, KEY_UP = 1, 0x1, 0x2
SHIFT, CTRL, ALT, LEFT_WINDOWS, RIGHT_WINDOWS = 0x10, 0x11, 0x12, 0x5B, 0x5C
QUERY_LIMITED = 0x1000

user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)


class WindowsSystem:
    """Create and use this on one thread only: the volume control belongs to its thread."""

    def __init__(self) -> None:
        import comtypes
        from pycaw.pycaw import AudioUtilities

        comtypes.CoInitialize()
        self._speakers = AudioUtilities.GetSpeakers

    def app_in_front(self) -> str:
        number = wintypes.DWORD()
        user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(number))
        process = kernel32.OpenProcess(QUERY_LIMITED, False, number.value)
        if not process:
            return ""
        try:
            length = wintypes.DWORD(1024)
            path = ctypes.create_unicode_buffer(length.value)
            found = kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(length))
            return PureWindowsPath(path.value).name.lower() if found else ""
        finally:
            kernel32.CloseHandle(process)

    def is_modifier_held(self) -> bool:
        keys = (SHIFT, CTRL, ALT, LEFT_WINDOWS, RIGHT_WINDOWS)
        return any(user32.GetAsyncKeyState(key) < 0 for key in keys)

    def press(self, key: Key) -> bool:
        both = (_Input * 2)()
        for item, flags in zip(both, (EXTENDED, EXTENDED | KEY_UP), strict=True):
            item.type = KEYBOARD
            item.data.key = _KeyInput(key.value, 0, flags, 0, 0)
        sent = user32.SendInput(2, both, ctypes.sizeof(_Input))
        return bool(sent == 2)

    def get_volume(self) -> float:
        # Asked every time, because the user may switch from speakers to headphones.
        return float(self._speakers().EndpointVolume.GetMasterVolumeLevelScalar())

    def set_volume(self, volume: float) -> None:
        self._speakers().EndpointVolume.SetMasterVolumeLevelScalar(volume, None)


_MODIFIERS = {"Alt": 0x1, "Ctrl": 0x2, "Shift": 0x4}
_NO_REPEAT = 0x4000  # While the keys are held.
_WM_HOTKEY, _WM_QUIT = 0x0312, 0x0012


class EmergencyShortcut:
    """Asks Windows to report one key combination, from any app.

    It has its own thread, so it still works when the window is busy or stuck.
    """

    def __init__(self, name: str, when_pressed: Callable[[], None]) -> None:
        """A name looks like Ctrl+Alt+X."""
        self.name = name
        *modifiers, letter = name.split("+")
        self._modifiers = _NO_REPEAT | sum(_MODIFIERS[modifier] for modifier in modifiers)
        self._letter = ord(letter)
        self._when_pressed = when_pressed
        self._ready = threading.Event()
        self._thread_number = 0
        self.works = False
        self._thread = threading.Thread(target=self._listen, name="shortcut", daemon=True)
        self._thread.start()
        self._ready.wait(2)

    def _listen(self) -> None:
        self._thread_number = kernel32.GetCurrentThreadId()
        message = wintypes.MSG()
        # Makes sure that this thread can receive messages before others send them.
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
        self.works = bool(user32.RegisterHotKey(None, 1, self._modifiers, self._letter))
        self._ready.set()
        if not self.works:
            return
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == _WM_HOTKEY:
                    try:
                        self._when_pressed()
                    except Exception:
                        log.exception("The emergency shortcut failed")
        finally:
            user32.UnregisterHotKey(None, 1)

    def close(self) -> None:
        user32.PostThreadMessageW(self._thread_number, _WM_QUIT, 0, 0)
        self._thread.join(2)
