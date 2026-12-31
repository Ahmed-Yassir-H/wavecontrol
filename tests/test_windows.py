"""The Windows functions, with Windows itself replaced by a stand-in."""

import ctypes
import sys
import threading
from types import SimpleNamespace
from typing import Any

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

from wavecontrol import windows
from wavecontrol.desktop import Key
from wavecontrol.windows import EmergencyShortcut, WindowsSystem

SYSTEM = object.__new__(WindowsSystem)  # Without the sound part, which needs real speakers.


def test_the_guard_against_real_actions_works() -> None:
    with pytest.raises(AssertionError, match="real computer"):
        WindowsSystem()
    with pytest.raises(AssertionError, match="real computer"):
        SYSTEM.press(Key.PLAY_PAUSE)


@pytest.mark.parametrize("key", list(Key))
def test_press_sends_the_key_down_and_up(monkeypatch: pytest.MonkeyPatch, key: Key) -> None:
    sent: list[tuple[int, int, int]] = []

    def send_input(count: int, items: Any, size: int) -> int:
        assert size == ctypes.sizeof(windows._Input) == (40 if sys.maxsize > 2**32 else 28)
        sent.extend((i.type, i.data.key.key, i.data.key.flags) for i in items)
        return count

    monkeypatch.setattr(windows, "user32", SimpleNamespace(SendInput=send_input))
    assert SYSTEM.press(key)
    assert sent == [(1, key.value, 0x1), (1, key.value, 0x3)]


def test_a_blocked_key_is_noticed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(windows, "user32", SimpleNamespace(SendInput=lambda *_: 0))
    assert not SYSTEM.press(Key.PLAY_PAUSE)


def test_held_modifier_is_noticed(monkeypatch: pytest.MonkeyPatch) -> None:
    held = {windows.CTRL}
    state = SimpleNamespace(GetAsyncKeyState=lambda key: -32768 if key in held else 0)
    monkeypatch.setattr(windows, "user32", state)
    assert SYSTEM.is_modifier_held()
    held.clear()
    assert not SYSTEM.is_modifier_held()


def fake_shortcut_user32(accepted: bool) -> SimpleNamespace:
    real = ctypes.WinDLL("user32")
    calls: list[str] = []

    def register(*details: Any) -> bool:
        calls.append(f"register {details[2:]}")
        return accepted

    return SimpleNamespace(
        calls=calls,
        # Messages between our own threads are harmless, so these are real.
        PeekMessageW=real.PeekMessageW,
        GetMessageW=real.GetMessageW,
        PostThreadMessageW=real.PostThreadMessageW,
        RegisterHotKey=register,
        UnregisterHotKey=lambda *_: calls.append("unregister"),
    )


def test_emergency_shortcut_calls_back_and_is_given_back(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = fake_shortcut_user32(accepted=True)
    monkeypatch.setattr(windows, "user32", fake)
    pressed = threading.Event()
    shortcut = EmergencyShortcut("Ctrl+Alt+X", pressed.set)
    assert shortcut.works
    fake.PostThreadMessageW(shortcut._thread_number, windows._WM_HOTKEY, 1, 0)
    assert pressed.wait(2)
    shortcut.close()
    assert not shortcut._thread.is_alive()
    assert fake.calls == [f"register {(0x4003, ord('X'))}", "unregister"]


def test_shortcut_that_is_already_taken_is_noticed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(windows, "user32", fake_shortcut_user32(accepted=False))
    shortcut = EmergencyShortcut("Ctrl+Shift+Q", lambda: None)
    assert not shortcut.works
    shortcut.close()
