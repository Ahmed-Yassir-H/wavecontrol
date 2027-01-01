# WaveControl

Control slides, volume and music with hand gestures in front of your webcam. Everything runs on your own computer, and no picture is ever saved or sent.

![A hand swipes to the next slide twice, points with a laser dot, and pauses the music with an open palm](docs/images/demo.gif)

*The hand in this demo is painted, so no real person is shown. The app and the hand tracking are real.*

**[Watch it with real hands](https://ahmedyassir.vercel.app/p/wavecontrol-1)** (21 seconds) or **[download it for Windows](https://github.com/Ahmed-Yassir-H/wavecontrol/releases/latest)**.

## The problem

When you present or play music, your hands are often not at the keyboard. A webcam could see your hands instead. But a tool that reacts to every movement is worse than none, and video of your room is private. So WaveControl works offline and can do only seven harmless things.

The hard part is not seeing a hand. It is knowing when a movement is **meant** as a command, for people who all move differently.

## Results

| | Goal | Measured |
|---|---|---|
| Swipes recognised, 13 people the app had never seen | 95% | **75%** (95% range 60% to 86%) |
| False swipes per hour, same people | fewer than 2 | **5.0** (3 in 36 minutes) |
| Delay from picture to hand points, developer's laptop | under 150 ms | **20 ms** |
| Pictures per second, developer's laptop | at least 20 | **30** |

The first two goals were missed. They were measured once, on recorded hand points from a public data set, not live. The other gestures have not been tested with other people yet, except pointing, which was recognised in only 40% of its pictures. Everything, including what went wrong, is in [results](docs/results.md).

## Install (Windows 11)

Download `WaveControl-1.0.0-windows-setup.exe` from the [releases page](https://github.com/Ahmed-Yassir-H/wavecontrol/releases) and open it. You need no administrator rights and no Python. The app takes about 380 MB.

Windows may say "Windows protected your PC", because this free project has no paid certificate. Choose **More info > Run anyway** only if you got the file from this page.

To remove the app, open **Settings > Apps > Installed apps** in Windows. It asks if your own gestures and settings should go too.

The first start opens a short setup: camera, hand, distance and practice. Nothing on your computer changes during it. Then click **Turn camera on**. The camera is off until you do, and closing the window releases it.

## Gesture guide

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

## How it works

```mermaid
flowchart TD
    cam[Webcam<br>30 pictures per second] --> track[Hand tracking<br>MediaPipe: 21 points]
    track --> main[Main hand<br>follow one, ignore others]
    main --> shape[Hand shape<br>palm, fist, point, pinch]
    main --> swipe[Swipes<br>one rule and one learned detector]
    main --> own[Your own gestures<br>nearest examples]
    shape --> safe[Safety<br>hold times, cooldowns, on and off]
    swipe --> safe
    own --> safe
    safe --> act[Fixed list of 7 actions]
    act --> win[Windows<br>5 keys and the volume]
    stop[Emergency stop<br>Ctrl+Alt+X] -.-> cam
```

The camera and the tracking each have their own thread, so the window never freezes. Only the newest picture is kept, so the delay cannot grow. The reasons behind the design are in [decisions](docs/decisions.md).

### What we built, and what we did not

| Built here | Made by others |
|---|---|
| Hand shapes, swipe rule, and the learned swipe detector | Hand tracking and its model: MediaPipe by Google |
| Accident prevention: hold times, cooldowns, raised hands | Training data: IPN HandS |
| Custom gestures, settings, background mode, emergency stop | Learning library: scikit-learn |
| Scoring rules, volunteer test, long test, privacy tests | Camera pictures: OpenCV. Windows and buttons: Qt |

## Limitations

- **People differ.** For one of the 13 test people, no swipe worked at all.
- **Pointing is weak**, and palm, fist and pinch have not been tested with other people yet.
- **Light matters.** In poor light a fast hand becomes a blur, and gestures are missed.
- Gloves, objects in the hand and hands far from the camera have not been tested.
- Only Windows 11, and only tested on one laptop. Slides were tested in a browser, not yet in PowerPoint.
- The app needs the webcam for itself. During a video call, one of the two may get no picture.
- It is not a medical or accessibility product, and must not control anything where a mistake is dangerous.

## For developers

You need [Git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/), which also installs the right Python version.

```powershell
uv sync
uv run python scripts/get_model.py
uv run python -m wavecontrol
```

To test your own webcam with simple instructions (about one minute, only numbers are shown):

```powershell
uv run python scripts/webcam_test.py
```

### Run the checks

```powershell
uv run python scripts/check.py
```

No check needs a camera, and none of them changes your real volume or slides.

### Build the installer

You need [NSIS](https://nsis.sourceforge.io), which is free. The built app is tested before the installer is made. With `--try-installer` it is also installed, tested and removed again.

```powershell
uv run --group build python scripts/build_app.py
```

The demo above is made by `uv run --group build python scripts/make_demo.py`.

### Measure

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
- The installed app contains no library that can use the microphone.
- Pictures stay in memory only. A test runs the app and confirms that it writes nothing to disk and makes no network connections.
- WaveControl can only do seven things: next or previous slide, play/pause, next or previous track, volume and pointer. The list is fixed in [actions.py](src/wavecontrol/actions.py), and it can press only five keys, listed in [desktop.py](src/wavecontrol/desktop.py).
- Newer versions of MediaPipe send usage reports to Google, so this project uses the last version without them. A test checks this. See [decisions](docs/decisions.md).

## Credits

Swipes were learned and measured with [IPN HandS](https://github.com/GibranBenitez/IPN-hand/blob/master/README_HandS.md), hand points of 50 people by Gibran Benitez-Garcia, Jesus Olivares-Mercado, Gabriel Sanchez-Perez and Hiroki Takahashi ([paper](https://doi.org/10.3390/app15116321)), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). `throws.json` was made from it, and the tests contain a few short clips.

Hand tracking uses [MediaPipe](https://github.com/google-ai-edge/mediapipe) and its hand model by Google, under the Apache 2.0 licence. WaveControl's own code is under the [MIT licence](LICENSE).

The app also uses OpenCV, NumPy, SciPy, scikit-learn, Qt for Python (LGPL 3.0), pycaw and comtypes. The installed app includes all their licences in `THIRD_PARTY_NOTICES.txt`.
