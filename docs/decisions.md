# Technical decisions

Newest last.

## 1. MediaPipe 0.10.33, not the newest version

MediaPipe 0.10.35 and later contain Clearcut, code that reports usage to Google. The maintainers [confirmed it](https://github.com/google-ai-edge/mediapipe/issues/6291) and do not plan an off switch. They say camera input is never sent, but WaveControl promises no network requests at all.

We scanned the Windows packages on 31 December 2026: no Clearcut code in 0.10.21 to 0.10.33, and Clearcut code in 0.10.35, 1.0.0 and 1.5.0. `tests/test_privacy.py` scans the installed library, so an upgrade cannot bring it back unnoticed.

The cost is that we get no more fixes. If that becomes a problem, OpenCV Zoo publishes the same hand models under Apache 2.0.

## 2. A fixed list of actions

Gestures can only trigger the actions in `actions.py`. Settings choose from the list and cannot add to it. There is no code for running commands, deleting files or typing text.

## 3. No keyboard-listening library

Libraries such as `keyboard` and `pynput` watch every key the user presses. Windows can send single keys and register one shortcut without that, so we will call Windows directly.

## 4. The hand model is checked before it is saved

`scripts/get_model.py` compares the download with a known SHA-256 fingerprint. A changed or damaged file is refused. The model is not stored in Git.

## 5. Checks before every push

Gitleaks looks for passwords and tokens. `scripts/check_private.py` looks through the whole history for private email addresses, home folders, camera pictures and recordings.

## 6. Two threads, and only the newest picture

One thread reads the camera and one finds hands, so the window never freezes. There is no queue. If hand tracking is slow, old pictures are skipped, so the delay cannot grow.

## 7. "Camera off" is only shown when it is true

The status changes to "Camera off" after the camera has really been released. Until then it says "Camera turning off...". Every way of stopping, including errors and closing the window, goes through the same clean-up code.

## 8. DirectShow for the webcam on Windows

The first picture arrived about 1.2 seconds after turning the camera on. We did not compare it with the other Windows option, Media Foundation.

## 9. Privacy is tested from outside Python

Hand tracking runs in a library that Python cannot watch. The privacy test therefore starts the app as a separate program and asks the operating system how much it wrote to disk and which connections it has. A deliberate leak proves that the test can fail.
