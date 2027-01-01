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

## 16. Big swipes count right after a turn, small ones do not

This replaces part of decision 11. Size and rhythm separate swipes from waves better than resting alone. Two quick turns in a row are a wave, whatever their size. A swipe the other way within 3 seconds counts only after a clear rest, because it is usually the hand coming back.

## 17. Only five keys

`desktop.py` holds a fixed list: Page Up, Page Down, play/pause, next track and previous track. No other key can be sent. Slide keys go only to known slide, PDF and browser apps, and no key is sent while Ctrl, Alt, Shift or the Windows key is held.

## 18. Actions have their own thread and expire

A slow action never delays the hand tracking. An action that waited longer than half a second is dropped, because a late key press would surprise the user.

## 19. The emergency shortcut is Ctrl+Alt+X, on its own thread

It works even if the window is stuck. The plan said Ctrl+Alt+F12, but Microsoft reserves F12 for debugging tools, and many laptops need the Fn key for it. Windows reports only this one combination to the app, so the app does not listen to the keyboard.

## 20. Tests cannot reach the real computer

A guard replaces the Windows functions in every test and fails the test if something still tries to use them. Another test reads the app's own code and fails if it finds a way to run programs, delete files, save pictures or use the network.

## 21. The webcam may not slow down in dim light

`low_light.py` turns off low-light compensation while the app uses the camera. Pictures are a little darker, but almost twice as many arrive, and a fast hand is blurred less. Other apps share this setting, so it is put back when the camera is released. A small note in the user's app-data folder allows a repair after a crash. The note contains one word and nothing about the user.

## 22. A rising hand is getting ready

People raise the hand and swipe in one curve. While the hand mostly moves up, it counts as resting, even if it already drifts sideways.

## 23. Public data for tuning: IPN HandS

[IPN HandS](https://github.com/GibranBenitez/IPN-hand/blob/master/README_HandS.md) by Benitez-Garcia et al. has hand points for 200 webcam videos of 50 people, including about 200 swipes each way and many natural movements. The licence is CC BY 4.0, and the points come from MediaPipe, like ours. It contains numbers only. We looked at two others: Jester needs an account and is offered for research, and HaGRID is mostly still hand shapes and hundreds of gigabytes.

The rules will be tuned on its training list and measured once on its test list.

## 24. Settings are checked one value at a time

A wrong value is replaced by the normal one, and the rest is kept. Actions are read from the fixed list, so an edited file cannot add one. A damaged file is kept beside the new one, so nothing is lost without a trace. Files are written completely before they replace the old ones.

## 25. Each gesture offers only actions that fit

A pinch gives an amount, so it can only change the volume. Pointing gives a place, so it can only move the laser. All others happen once, and can start any action that happens once. The fist always turns gestures on and off, so there is always a way out.

## 26. Custom gestures: nearest examples, trained again at every start

scikit-learn compares a hand with the five most similar examples. This works with 30 examples, needs no long training, and can say "unknown" when a shape is far from everything. The model is not saved, because the usual file format for models can run hidden code when it is opened. Training again takes a few milliseconds, once the library is loaded.

A gesture is shown twice, with the hand lowered in between, because people hold a shape a little differently each time. More tolerance instead would have accepted too many everyday shapes: see the [results](results.md).

Built-in gestures always win over custom ones. That is why the app warns when a new gesture looks like a built-in one. The limits (20% look-alikes, and how far is "far") are first guesses and will be checked with volunteers.

Only still hand shapes are supported. Custom movements would need far more examples.

## 27. Practice cannot do anything real

While the setup, practice or recording window is open, commands go to a list instead of the computer. Closing it also forgets half-finished holds, so none of them can end in a real action.

## 28. Text and picture side by side

The first version of the setup was too high for a laptop with 150% text size, and its buttons were hidden. A test now checks that every window fits on a small screen.

## 29. Two ways to swipe: one rule, and one learned detector

The public data showed that most people do not swipe like the developer. They start with a relaxed or closed hand, and open it while they throw it to the side. Fixed limits found only 13% of these throws. So a second detector was learned from the 37 training people: 300 small decision trees that look at the last second of movement.

- **Why trees?** They were clearly better than a simple weighted sum, they are fast, and they can be saved as plain numbers. We read the trees with our own few lines of code, so no saved model can run hidden code.
- **Why not only the learned detector?** It finds none of the developer's open-hand swipes, because the data has no such swipes. So the open-hand rule stays.
- **How sure must it be?** 88%. By the rule written beforehand, this is the value that finds the most throws with at most 2 false ones per hour.
- **What it does not know:** the place and the size of the hand, because they depend on the camera, and the time between two pictures. It did not learn from the developer's recordings either, because those must never leave the laptop.

## 30. An open-hand swipe needs a real open palm

Before, straight fingers were enough. In the natural movement of strangers, fingers were often straight, but the palm rarely faced the camera. Asking for a palm that faces the camera, before and during the swipe, removed about nine in ten false open-hand swipes and cost 2 of the developer's 41.

## 31. Raise your hand for each gesture

Resting hands often look like a fist or an open palm. But hands that were *raised* in this shape nearly always meant it. So a raised fist needs 1 second and a raised palm 1.5 seconds. If the hand was already in the picture in another shape, a palm needs 2.5 seconds and a fist 3. A wrong fist turns everything off, so it gets the most care.

The camera often loses a resting hand for a moment, in the middle of the picture. That does not make it a raised hand. A hand counts as raised again if it disappeared near the edge, or was gone for a full second.

A hand on its way to another gesture often looks pinched. So a pinch must start calmly, and the volume changes only after a clear movement up or down.

A live try showed that people raise the hand first and then form the shape. So there are 1.5 seconds for that. For the training people this raised false fists from 10 to 12 per hour, and false play/pause from 1 to 2.

Longer holds can feel slow, so the status label says "keep holding" as soon as a gesture is noticed.

Pointing no longer has to go upwards, because many people point at the screen.

## 32. Volunteers stay anonymous by design

The tool never asks for a name, and keeps no pictures, no hand points and no exact date. So nobody can be found in the results, not even by us. The price is that a person cannot ask for deletion later. That is why everybody decides at the end of the session, after seeing what was done.

A person is in one group forever: test, tuning or developer. Nothing is preselected, because the first trial run was nearly counted as a test person by accident.

## 33. Painted hands for the long test

The hand tracking recognises a painted open palm and a pointing finger. So the complete app, from the picture to the action, can run for 30 minutes without a camera, and also on GitHub. Painted hands prove that the parts work together. They say nothing about accuracy.

## 34. NSIS for the installer, and no administrator rights

PyInstaller puts Python and all libraries into one folder, and NSIS packs that folder into one setup file. Both are free. The app is installed only for the current user, so it never needs administrator rights. The folder cannot be chosen, because the uninstaller deletes it completely.

The build script starts the finished app without a camera and checks the hand tracking, the learned detector, the custom gestures and the volume parts. A library that is missing in the package is found there, and not by the first user.

The app is not signed, because certificates cost money. So Windows warns about an unknown publisher.

## 35. What is left out of the installed app

MediaPipe brings a microphone library and a chart library, which this app never uses. They are replaced by empty stand-ins. OpenCV's video library is left out too. The app is smaller, and it has no library for using the microphone.

## 36. Only one copy at a time

Two running copies would fight over the camera, and a gesture could count twice. The second copy says that the app is already running. After a crash, the next start works normally.

## 37. A painted hand in the demo

The demo is recorded by a script from the real app, with the real hand tracking. Only the hand is painted. So nobody's face or room is published, and anyone can make the demo again. The script saves nothing if the app misses a gesture.
