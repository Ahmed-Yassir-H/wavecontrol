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
