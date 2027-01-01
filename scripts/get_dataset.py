"""Downloads the IPN HandS hand points, for tuning and testing. Usage: python scripts/get_dataset.py

Numbers only: 21 points per hand for 200 videos of 50 people. No videos and no faces.
By Benitez-Garcia et al., licence CC BY 4.0. Kept in the data folder, which Git ignores.
https://github.com/GibranBenitez/IPN-hand/blob/master/README_HandS.md
"""

import hashlib
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "data" / "ipn_hands"
ADDRESS = "https://drive.usercontent.google.com/download?export=download&confirm=t&id="
# Name, Google Drive number, and fingerprint. The second one is as published by the authors.
FILES = (
    (
        "IPN_HandS_annotations.zip",
        "1HybcqZqnNKZGgJJXCMjj6tLFbpsNP_a1",
        # The authors list another fingerprint (4686a2eb...) for this file. Theirs was uploaded
        # minutes before they wrote the list, is undamaged, and fits the hand points, so we
        # accepted it on 1 January 2027. This is the fingerprint of the file that we used.
        "520dfbf3d52ecab6535d8841bba55e94d6b512596ed1cff4505d2c1345bcbaec",
    ),
    (
        "IPN_HandS_landmarks_MPHands.zip",
        "1Y-3_MUHJ6OYpv-BNof5vYDRR4YNgrGQ2",
        "e511bb2b902207b82a296190daadc30a057f3abc16f628579542d2b1274ce598",
    ),
)


def fingerprint(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main() -> int:
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, number, expected in FILES:
        path = FOLDER / name
        if path.exists() and fingerprint(path) == expected:
            print(f"{name}: already here")
            continue
        print(f"{name}: downloading...", flush=True)
        part = path.with_suffix(".part")
        with (
            urllib.request.urlopen(ADDRESS + number, timeout=60) as reply,  # noqa: S310 - https
            part.open("wb") as file,
        ):
            is_page = reply.headers.get_content_type() == "text/html"
            while block := reply.read(1 << 20):
                file.write(block)
        if is_page:
            part.unlink()
            print("Google's daily limit for this file is reached. Try again tomorrow.")
            return 1
        if fingerprint(part) != expected:
            part.unlink()
            print("Stopped: the file is not the one we used. Nothing was kept.")
            return 1
        part.replace(path)
        print(f"{name}: saved and verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
