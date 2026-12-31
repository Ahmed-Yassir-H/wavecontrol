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

## 10. Simple rules instead of machine learning for the default gestures

Finger positions are compared with the size of the palm. The rules are easy to explain and test, and need no training data. Custom gestures in milestone 5 will use scikit-learn.

## 11. A swipe starts from a short rest

A hand that enters the picture is already moving, so it is ignored. After a big move the other way, a longer rest is needed (0.2 seconds). At 0.15 seconds, waving started to count as swiping. The price is that fast back-and-forth swipes are missed: the hand should be lowered between swipes.

## 12. A swipe may end with the hand vanishing

A fast hand often blurs until it cannot be found. If it vanishes while clearly swiping, the swipe counts.

## 13. Open palm needs one second, and a very still hand

People rest an open hand before and between swipes. So play/pause needs a longer hold than first planned (1 second instead of 0.7), and waits 4 seconds after a swipe. Both the palm and the fingertip must be still, because in a small wave only the fingers move.

## 14. Actions are fake by default

The gesture code only knows "something that performs actions". Tests and the app use a version that writes them down. The real one is added in milestone 4.

## 15. Recordings contain only hand points

They are kept in a folder that Git ignores and the push check forbids.
