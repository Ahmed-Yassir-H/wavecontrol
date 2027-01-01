import json
import sys
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from wavecontrol import __version__, low_light, selfcheck
from wavecontrol.model import MODEL_PATH


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="run scripts/get_model.py first")
@pytest.mark.parametrize("broken", [None, "actions", "cameras"])
def test_self_check_finds_what_is_broken(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str | None
) -> None:
    def actions() -> bool:
        if broken == "actions":
            raise ImportError("a package is missing")
        return True

    monkeypatch.setattr(selfcheck, "_actions_can_load", actions)
    cameras = None if broken == "cameras" else ["HP Camera"]
    monkeypatch.setattr(low_light, "list_cameras", lambda: cameras)
    target = tmp_path / "result.json"
    assert selfcheck.self_check(target) is (broken is None)
    result = json.loads(target.read_text())
    assert result["works"] is (broken is None)
    assert result["version"] == __version__
    assert "HP Camera" not in target.read_text()
    if broken == "actions":
        assert "a package is missing" in result["problem"]


def test_microphone_and_chart_libraries_are_never_loaded() -> None:
    import wavecontrol.tracking  # noqa: F401

    for name in ("sounddevice", "matplotlib"):
        assert getattr(sys.modules[name], "__file__", None) is None, "only an empty stand-in"
    assert "_sounddevice" not in sys.modules
