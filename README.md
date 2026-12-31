# WaveControl

Control slides, volume and music with hand gestures in front of your webcam. All video is processed on your own computer and never saved or sent.

**Status:** early development, milestone 1 of 7. The project setup works. The camera and gestures are not built yet.

## Set up (Windows 11)

You need [Git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/), which also installs the right Python version.

```powershell
uv sync
uv run python scripts/get_model.py
uv run python -m wavecontrol
```

## Run the checks

```powershell
uv run python scripts/check.py
```

No check needs a camera, and none of them changes your real volume or slides.

To scan for secrets and personal data before every push, install [gitleaks](https://github.com/gitleaks/gitleaks) and run this once:

```powershell
git config core.hooksPath .githooks
```

## Privacy

- WaveControl can only do seven things: next or previous slide, play/pause, next or previous track, volume and pointer. The list is fixed in [actions.py](src/wavecontrol/actions.py).
- Newer versions of MediaPipe send usage reports to Google, so this project uses the last version without them. A test checks this. See [decisions](docs/decisions.md).

## Credits

Hand tracking uses [MediaPipe](https://github.com/google-ai-edge/mediapipe) and its hand model by Google, under the Apache 2.0 licence. WaveControl's own code is under the [MIT licence](LICENSE).
