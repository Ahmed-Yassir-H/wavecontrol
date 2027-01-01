# WaveControl

Control slides, volume and music with hand gestures in front of your webcam. All video is processed on your own computer and never saved or sent.

**Status:** early development, milestone 6 of 7. Gestures control real slides, music and volume. On 13 people it had never seen, it recognised 75% of swipes, with about 5 false ones per hour. Our goals are 95% and 2: see [results](docs/results.md).

## Set up (Windows 11)

You need [Git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/), which also installs the right Python version.

```powershell
uv sync
uv run python scripts/get_model.py
uv run python -m wavecontrol
```

The first start opens a short setup: camera, hand, distance and practice. Nothing on your computer changes during it.

Then click **Turn camera on**. The camera is off until you do, and closing the window releases it.

### Gestures

| Gesture | Slides | Music |
|---|---|---|
| Swipe right or left: with an open palm, or by throwing a closed hand open | Next or previous slide | Next or previous track |
| Open palm, raised and held still for 1.5 seconds | Play/pause | Play/pause |
| Pinch thumb and index finger, then move up or down | Volume | Volume |
| Point with the index finger | Laser pointer | Nothing |
| Fist, raised and held for 1 second | Gestures on or off | Gestures on or off |

You can change what each gesture does under **Settings > Gestures**.

### Your own gestures

Under **Settings > My gestures**, press **New gesture** and show a hand shape twice, for about 2 seconds each time. The app learns it on your computer, and warns you if it looks too much like another gesture. You can test, rename and delete your gestures. Only still hand shapes work, not movements.

### Settings

Camera, left or right hand, sensitivity, light or dark mode, and the keys of the emergency stop.

### Good to know

Slide gestures go to the window in front, if it is PowerPoint, LibreOffice, a PDF reader or a browser. Music and volume work from any app. Tick **Practice only** to try gestures without changing anything.

**Keep running in background** hides the window. A small label stays on screen and shows if the camera is on, and the tray icon brings the window back. Closing the window ends the app and releases the camera. **Ctrl+Alt+X** turns the camera off from any app. You can choose other keys in the settings.

To practise with slides and music, open [scripts/try_it.html](scripts/try_it.html) in your browser. It works offline.

Tips: use good light. Raise your hand for each gesture and lower it afterwards. A hand that stays in the picture must hold a palm or a fist longer, because resting hands often look like a gesture. The app follows one hand and ignores others.

To test your own webcam with simple instructions (about one minute, only numbers are shown):

```powershell
uv run python scripts/webcam_test.py
```

First real measurements are in [results](docs/results.md).

## Run the checks

```powershell
uv run python scripts/check.py
```

No check needs a camera, and none of them changes your real volume or slides.

## Measure

| What | Command |
|---|---|
| Test with a volunteer: read the [guide](docs/volunteers.md) first | `uv run python scripts/volunteer_test.py` |
| Report with confusion matrix | `uv run python scripts/benchmark.py` |
| Memory leaks and slowdowns, 30 minutes | `uv run python scripts/long_test.py` |
| Swipes on public data, see [scoring](docs/scoring.md) | `uv run python scripts/evaluate.py` |

To scan for secrets and personal data before every push, install [gitleaks](https://github.com/gitleaks/gitleaks) and run this once:

```powershell
git config core.hooksPath .githooks
```

## Privacy

- While the camera is on, the app stops the webcam from slowing down in dim light. It puts that setting back afterwards.
- Your settings and your own gestures are kept in `%LOCALAPPDATA%\WaveControl`. Gestures are saved as hand-point numbers, never as pictures.
- Pictures stay in memory only. A test runs the app and confirms that it writes nothing to disk and makes no network connections.
- WaveControl can only do seven things: next or previous slide, play/pause, next or previous track, volume and pointer. The list is fixed in [actions.py](src/wavecontrol/actions.py), and it can press only five keys, listed in [desktop.py](src/wavecontrol/desktop.py).
- Newer versions of MediaPipe send usage reports to Google, so this project uses the last version without them. A test checks this. See [decisions](docs/decisions.md).

## Credits

Swipes were learned and measured with [IPN HandS](https://github.com/GibranBenitez/IPN-hand/blob/master/README_HandS.md), hand points of 50 people by Gibran Benitez-Garcia, Jesus Olivares-Mercado, Gabriel Sanchez-Perez and Hiroki Takahashi ([paper](https://doi.org/10.3390/app15116321)), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). `throws.json` was made from it, and the tests contain a few short clips.

Hand tracking uses [MediaPipe](https://github.com/google-ai-edge/mediapipe) and its hand model by Google, under the Apache 2.0 licence. WaveControl's own code is under the [MIT licence](LICENSE).
