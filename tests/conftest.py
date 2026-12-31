import os
import sys

import pytest

# Tests never open real windows.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def the_real_computer_is_out_of_reach(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may press real keys, change the real volume or register a real shortcut."""
    if sys.platform != "win32":
        return
    from wavecontrol import low_light, windows

    class Forbidden:
        def __getattr__(self, name: str) -> None:
            raise AssertionError(f"a test tried to use the real computer: {name}")

    monkeypatch.setattr(windows, "user32", Forbidden())

    def no_system(self: object) -> None:
        raise AssertionError("a test tried to use the real computer")

    def no_setting(self: object, number: int) -> None:
        raise AssertionError("a test tried to change the real camera setting")

    monkeypatch.setattr(windows.WindowsSystem, "__init__", no_system)
    monkeypatch.setattr(low_light.DirectShowSetting, "__init__", no_setting)

    def no_list() -> list[str]:
        raise AssertionError("a test tried to list the real cameras")

    monkeypatch.setattr(low_light, "camera_names", no_list)
