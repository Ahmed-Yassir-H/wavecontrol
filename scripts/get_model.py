"""Downloads Google's hand model once. Usage: uv run python scripts/get_model.py"""

import urllib.request

from wavecontrol.model import MODEL_PATH, MODEL_URL, is_genuine


def main() -> int:
    if MODEL_PATH.exists() and is_genuine(MODEL_PATH.read_bytes()):
        print("The hand model is already here.")
        return 0
    print("Downloading the hand model (7.8 MB)...")
    with urllib.request.urlopen(MODEL_URL, timeout=60) as reply:  # noqa: S310 - fixed https address
        data: bytes = reply.read()
    if not is_genuine(data):
        print("Stopped: the file is not the one this app expects. Nothing was saved.")
        return 1
    MODEL_PATH.parent.mkdir(exist_ok=True)
    MODEL_PATH.write_bytes(data)
    print(f"Saved to {MODEL_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
