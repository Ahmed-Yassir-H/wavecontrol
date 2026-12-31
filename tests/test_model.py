import pytest

from wavecontrol.model import MODEL_PATH, MODEL_URL, is_genuine


def test_wrong_file_is_refused() -> None:
    assert not is_genuine(b"")
    assert not is_genuine(b"something else")


def test_model_address_is_secure() -> None:
    assert MODEL_URL.startswith("https://storage.googleapis.com/")


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="run scripts/get_model.py first")
def test_downloaded_model_is_genuine() -> None:
    assert is_genuine(MODEL_PATH.read_bytes())
