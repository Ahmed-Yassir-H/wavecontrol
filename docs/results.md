# Results

Only real measurements are written here, including the bad ones.

## Milestone 7: the installer (1 January 2027)

The finished installer was tried on the developer's laptop by `scripts/build_app.py --try-installer`, without the camera.

| | Measured |
|---|---|
| Setup file | 102 MB |
| Installed app | 379 MB |
| Time until the app runs | under 1 second |

- After installing, the app found the hand tracking, the learned detector, custom gestures, the volume and the list of cameras. It opened no network connection in its first 5 seconds.
- After removing it, no program files, Start menu entry or registry entry were left.
- **Not tested yet:** a computer that never had Python or this project on it, another laptop, and the installed app with a real webcam.

## Milestone 6: long test and a trial run (1 January 2027)

### 30 minutes without a leak or a slowdown

The complete app ran for 30 minutes with the real hand tracking on painted hands, on the HP Pavilion x360. The window was hidden and shown, the mode changed, and the camera restarted every 5 minutes.

| | After 2 minutes | After 30 minutes |
|---|---|---|
| Memory reserved | 518 MB | 518 MB |
| Delay, middle value | 25.3 ms | 24.7 ms |
| Pictures per minute | 1801 | 1801 |
| Processor | 19% | 19% |

- About 270 MB of this memory belongs to the measuring script. The app itself uses about 250 MB.
- It handled 54,000 pictures and 300 actions, all of them fake, without an error, and released the camera.
- A first run also passed, but its memory number could hide a leak, because Windows had moved unused memory away. That is why it was measured again in a better way.

### A trial run of the volunteer test

One session with the developer, at commit `d2bb2b7`, in normal light. **It does not count**: the developer knows the app, and one person proves nothing.

| Gesture | Right |
|---|---|
| Swipe right | 5 of 5 |
| Swipe left | 4 of 5 |
| Open palm | 5 of 5 |
| Point | 4 of 5 |
| Pinch | 3 of 5 |
| Fist | 3 of 5 |

30 pictures per second, 20 ms delay (95% under 22 ms), and one false laser dot in 2 minutes of everyday movement.

What changed because of it:

- Fists took up to 4.7 seconds, because people raise the hand first and then close it. Now there is time for that. This has not been tried live again.
- One fist was counted as "point", because the laser of the step before was still on. The tool now ignores such leftovers, so these numbers are a little unfair to the app.
- The test group was preselected, so the trial was nearly counted. Now it must be chosen.

**There are no results from volunteers yet.** The [guide](volunteers.md) explains how to get them.

## Final test on 13 unseen people (1 January 2027)

These are our first fair results for other people. The app was frozen at commit `2fcbd7d`, and the 13 test people of IPN HandS were used once, by the rules in [scoring.md](scoring.md). The app works on recorded hand points here, not on live video.

The history of this project was tidied up once, on 2 January 2027. Some commit messages and documents became shorter, and every commit got a new number, so the numbers on this page and in [scoring.md](scoring.md) were updated. The rules, the app, the results, and the order and dates of all commits stayed the same.

| | Goal | Result |
|---|---|---|
| Swipes recognised, with the right direction | 95% | **75%** (95% range 60% to 86%), missed |
| False swipes per hour of natural movement | fewer than 2 | **5.0** (3 in 36 minutes), missed |

| The person did | Seen as left | Seen as right | Missed |
|---|---|---|---|
| Swipe left (52) | 37 | 2 | 13 |
| Swipe right (52) | 0 | 41 | 11 |

- **People differ a lot.** The middle person had 88% recognised, the best 100%, and the worst 0%.
- **Time** from the start of a swipe until it counts: 0.50 seconds for the middle swipe. This leaves out the delay of camera and hand tracking.
- **Pointing** was recognised in 40% of its pictures. This is weak.
- **Other false triggers** per hour of natural movement: fist 6.6 (4 times), volume 8.3 (5), laser 3.3 (2), play/pause none.
- With only 36 minutes of natural movement, one more or one less mistake changes these numbers a lot.
- In these recordings people make gestures all the time and keep their hands in view. Everyday use may be calmer or not. We have not measured it.
- Open palm, fist and pinch are not in the data as gestures, so nobody knows yet how well they work for other people.

### How we got there, on the 37 training people

Every person is judged by a detector that did not learn from them.

| | Before | After |
|---|---|---|
| Swipes recognised | 13% | 66% |
| Swipes seen in the wrong direction | 19 of 288 | 1 of 288 |
| False swipes per hour | 38 | 3.8 |
| False play/pause per hour | 16 | 1.1 |
| False fist per hour | 109, counted too often | 10, half of them from one person |
| Accidental volume per hour | 45 | 10 |
| Pointing recognised | 35% | 46% |

The hold times and the open-hand rule were chosen with all training people, so their "after" numbers are a little too good.

What we learned on the way:

- The first rules fitted only the developer. Other people start with a closed hand and open it while they swipe.
- A detector that learned only from these people found **none** of the developer's swipes. So the app now accepts both ways.
- Judging only the path of the hand, without the fingers, did not work: 4 to 18% at the same number of mistakes.
- Three detectors that vote, and more varied training data, were not better than one simple detector.

## Milestone 5: settings and custom gestures (1 January 2027)

**Live try:** the developer went through the setup and used swipes, open palm, pinch, point and fist in the app. The first try failed: on a laptop with 150% text size the setup was too high, and its buttons were hidden. This was fixed and tried again. **No custom gesture was recorded in the live try**, so recording one has only been tested with made-up hands.

**Custom gestures on real hand points:** point, fist, open palm and pinch were treated as if they were custom gestures. They were taught from some recording sessions and tested on the others. All are from the same person, and the choice to teach twice was made after seeing these numbers, so they are practice scores.

| Share of pictures recognised | Taught once | Taught on two occasions |
|---|---|---|
| Point | 42% | 89% |
| Fist | 93% | 99% |
| Open palm | 100% | 100% |
| Pinch | 20% | 82% |

- The app therefore asks for every gesture twice. In the app both are shown within seconds, so the gain will probably be smaller than between two sessions.
- With both taught, 18% of pinch pictures were taken for another gesture. Similar shapes are hard to tell apart, which is why the app warns about them.
- In everyday movement (waving, talking, drinking, touching the face), 7.5% of pictures in which the built-in rules saw nothing were taken for one of the four taught shapes. None was held long enough to start an action. The recordings have only a few minutes of such movement, so this says little about false triggers per hour.
- Recognising a custom gesture takes about 0.3 ms per picture. Loading the learning library takes 2 to 3 seconds, in the background.

## Faster camera (31 December 2026)

Swipes felt slow and were often missed. The cause was the webcam: in dim light it lowers its own speed. Windows calls this low-light compensation. The app now turns it off while it uses the camera, and puts it back afterwards. Measured in the same room, one after the other:

| Low-light compensation | Pictures per second | Brightness |
|---|---|---|
| On, as before | 17 | 134 |
| Off | 30 | 92 |
| Put back | 17 | 110 |

A short live session followed, in the same dim room, with the same person and fake actions. The swipes were counted afterwards from the recorded movement.

| | Before, dim light | With the faster camera |
|---|---|---|
| Swipe right | 1 of 5 | about 6 of 7 |
| Swipe left | 3 of 5 | 4 of 8 |
| Actions from waving | not tested | 0 |

The missed left swipes were made in one curve, with the hand still rising. The rule now accepts that. Replaying the same recording gives 7 of 8 left swipes. That is a **practice score**, because the rule was changed after looking at it. Waving still triggers nothing in all recordings.

From the start of the movement, a swipe takes about 0.4 seconds to count, because the hand must first travel one palm width. The new camera speed did not change that much: it mainly makes swipes less likely to be missed. Play/pause still fires when an open hand rests for a second.

## Milestone 4: real actions (31 December 2026)

One live session with the developer, on the practice page `scripts/try_it.html`, in poor evening light (17 pictures per second). The rules were **not** tuned on this session, so it is the first fair look, but it is one person and very few tries.

| Gesture | Real result |
|---|---|
| Swipe right, next slide | **1 of 5** |
| Swipe left, previous slide | 3 of 5 |
| Swipe right, next track | 3 of 3 |
| Pinch, volume | Worked up and down |
| Open palm, play/pause | Worked |
| Fist, gestures off and on | Worked, and nothing happened while they were off |
| Point, laser | Recognised in 56 pictures. How it looked on screen was not checked |
| Emergency shortcut | Camera released in 0.3 seconds |

- **Unwanted:** play/pause fired twice while an open hand was resting between swipes.
- In the right-swipe step, the camera found a hand in only 42% of pictures. In this light a fast hand is too blurred to find, and better rules cannot fix that. The status pill now asks for more light.
- The computer's volume was higher after one step than the app asked for. Repeating the same steps gave exactly the right volume, so it was probably changed by hand.
- Slides were tested in a browser. PowerPoint has not been tested yet.

### Better swipe rules

Milestone 3 missed most right swipes. The recordings showed that waves were 0.7 to 1.3 palms wide and turned every 0.3 seconds, while most swipes were 1.4 to 3.7 palms wide and turned every 0.8. Replaying the three older recordings, which were used for tuning:

| | Before | After |
|---|---|---|
| Swipe right | 5 of about 15 | 9 of about 15 |
| Swipe left | 12 of about 15 | 11 of about 15 |
| Actions from waving | 0 | 0 |

About 4 of the missed right swipes were made with one pointing finger, which is the laser gesture.

## Milestone 3: gestures with fake actions (31 December 2026)

Three guided sessions with the same person, who is also the developer. The rules were tuned on these recordings, so the numbers below are **practice scores, not accuracy**. A fair test with other people follows in milestone 6. The final rules were checked by replaying the recordings, not with a new live session.

| Gesture | Replay with the final rules |
|---|---|
| Swipe left | 12 of about 15 |
| Swipe right | **5 of about 15** |
| Open palm, held | Fired once in all 3 holds |
| Fist, held | Recognised in all 5 fist steps |
| Pinch, up and down | Volume followed the hand in both sessions where it was done as asked |
| Point | Laser shown in all 3 sessions |

"About", because the number of swipes was asked for, not counted. In the first session most right swipes were made with one pointing finger, which is the laser gesture and is not meant to count.

### Unwanted actions in the recordings

- Waving, scratching the face, typing and drinking: none. In the typing step the hands were not in view, so typing is only tested with made-up hands.
- Twice, a swipe the other way was counted when the hand moved back.
- Play/pause fired several times while an open hand was resting in view. That is what the rule says, but it can surprise people.
- False triggers per hour are not measured yet. These sessions are far too short for that.

### Light matters most

| Session | Pictures per second | Hand found during swipes |
|---|---|---|
| 1, evening light | 16 | 48% right, 62% left |
| 2, evening light | 17 | 47% right, 62% left |
| 3, brighter | 27 to 29 | 81% right, 79% left |

The person sometimes lowered the hand between swipes, so 100% is not expected. In poor light this webcam slows down, and a fast hand becomes a blur that cannot be found. A fixed, shorter exposure kept 30 pictures per second, but the picture became very dark (brightness 38 instead of 136). That is why we did not use it. A better way was found later: see the faster camera above.

More sensitive tracking did not help. On the same pictures during swipes, the normal settings found the hand in 81% and 79%, sensitive settings in 80% and 80%, and searching every picture in 75% and 75%.

### Speed

The gesture rules take about 0.02 ms per picture. The delay stays about the same as in milestone 2.

## Milestone 2: first webcam test (31 December 2026)

One person, one room, good light, and the built-in 640x480 webcam of an HP Pavilion x360 (Intel i5-1135G7). Each step was measured for 5 seconds with `scripts/webcam_test.py`. This shows that the parts work together. It is **not** an accuracy result.

| Step | Pictures per second | Delay, middle value | Delay, 95% are faster than | Hands found |
|---|---|---|---|---|
| No hands | 30 | 14 ms | 15 ms | 0 in every picture |
| Right hand | 30 | 23 ms | 26 ms | 1 in every picture, always labelled right |
| Both hands | 30 | 20 ms | 23 ms | 2 in every picture, one left and one right |

The first picture appeared 1.2 seconds after turning the camera on.

**What delay means here:** the time from receiving a picture until the hand points are known. It does not include the camera's own delay or drawing on the screen. Recognising gestures will add a little in milestone 3.

### What went wrong

- **First run:** hands were found in at most 2% of pictures, because the person missed the instructions. The test now waits for a Start button.
- **Second run:** the right hand was labelled left in all 151 pictures. MediaPipe names hands as if the picture were not mirrored. This was fixed, and the third run confirmed it.
- **Moving hand: not known yet.** In the second run, no hand was found in 70% of pictures while the hand was meant to be moving. In the third run hands were found in every picture, but two were in view, so the step was not done as planned. It may have been out of view, or moving too fast. This must be tested properly in milestone 3, because swipes depend on it.
- **Left hand alone** was not measured cleanly in the third run for the same reason. In the second run, one or two hands were found in 90% of pictures.

## Privacy (made-up pictures, 31 December 2026)

The app ran with the real hand-tracking library and random pictures for 4 seconds:

- 124 pictures processed, 0 bytes written to disk, no files opened for writing, and no network connections.
- A second run that saves a picture and opens a connection on purpose is caught by the same test.
