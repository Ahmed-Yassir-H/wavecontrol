"""Where the hand model is, and a check that it is the right file."""

import hashlib
import sys
from pathlib import Path

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
# The installed app brings the model along. Otherwise it is in the project folder.
_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
MODEL_PATH = _ROOT / "models" / "hand_landmarker.task"


def is_genuine(data: bytes) -> bool:
    """True if these are exactly the bytes of the model this app was built with."""
    return hashlib.sha256(data).hexdigest() == MODEL_SHA256
