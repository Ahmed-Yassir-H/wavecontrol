# Results

Only real measurements are written here, including the bad ones.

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

The person sometimes lowered the hand between swipes, so 100% is not expected. In poor light this webcam slows down, and a fast hand becomes a blur that cannot be found. A fixed, shorter exposure kept 30 pictures per second, but the picture became very dark (brightness 38 instead of 136). We do not change camera settings, because that could affect other apps.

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
