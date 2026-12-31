# Results

Only real measurements are written here, including the bad ones.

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
