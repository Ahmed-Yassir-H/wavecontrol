# How we score the gestures on public data

Written on 31 December 2026, **before** the data could be downloaded and before any result was seen. Changes after that date are listed at the end, with the reason.

## The data

[IPN HandS](https://github.com/GibranBenitez/IPN-hand/blob/master/README_HandS.md) by Benitez-Garcia et al. (CC BY 4.0) has hand points for 200 webcam videos at 30 pictures per second. We use the unedited MediaPipe points, not the corrected ones, because the app also gets unedited points.

The authors' lists put 37 people in training and 13 in testing. Nobody is in both. We checked this with the names of the videos.

## What is measured

| Ours | Theirs |
|---|---|
| Swipe left, swipe right | Throw left, throw right |
| Point | Pointing with one finger |

Open palm, fist and pinch have no matching gesture in this data, so it says nothing about how well they are recognised. It can still show when they fire by accident.

Left and right are as the person sees them, so the points are mirrored, like in the app.

## Rules

1. Each video is played through the same code as the app, in Slides mode, at 30 pictures per second.
2. A throw is **correct** if the right swipe action happens between its start and 0.5 seconds after its end. It is **wrong** if only the opposite one happens, and **missed** if neither does.
3. Every other slide or play/pause action, and every fist switch, is a **false trigger**. This includes a second action for the same throw.
4. False triggers are reported per hour of video, separately for natural movement ("non-gesture") and for the other gestures in the data.
5. Volume and pointer starts are counted separately, because they do less harm.
6. Pointing is scored as the share of its pictures that are recognised as Point.
7. A 95% range is given by drawing people at random again and again, because one person's swipes resemble each other.

After a fist switch the gestures stay off, which would hide later mistakes and swipes. For scoring only, they are turned on again at once.

## Choosing the settings

- Only training people are used. 8 of the 37 are kept aside to check that the settings also work for people they were not chosen on.
- Among settings with at most 2 false swipes per hour in natural movement, take the one with the most correct swipes. If none reaches 2 per hour, take the one with the fewest false swipes among those with at least 80% of the best score.
- All other tests must still pass, including waving.

## The final test

The 13 test people are used **once**, with settings that are already saved in Git. The tool writes down each use. The result is published whatever it is.

## Limits of this data

- Throwing gestures are not exactly our swipes, and people were not told to rest first.
- The people knew that they were being recorded.
- It cannot replace the volunteer test with our own app in milestone 6.

## Changes

All of these were made on 1 January 2027, after looking at the **training** people only and before the test people were used.

1. **The label file.** Its fingerprint differs from the one on the authors' page. We used the file from their own link, because it is undamaged and fits the hand points: all 148 training videos have the right length, and the hand moves the way the label says in 99% of the left and 97% of the right throws.
2. **One resting fist was counted again and again.** After a fist switch, the tool started the app's memory from zero, so the same fist could fire every second. Now the gestures are only turned on again, as rule 7 says, and one fist counts once.
3. **A detector was learned, in addition to choosing settings.** With the settings of 31 December, only 13% of the throws of the training people were found, because their hands are closed at the start and open during the movement. No setting could fix that.
4. **Five groups instead of 8 people kept aside.** The training people are divided into five groups. Each group is judged by a detector that learned only from the other four. So every training person is used for checking once, and nobody is judged by a detector that learned from them.
5. **The open-hand swipe stays, although it finds none of these throws.** The app's own tests and its developer's recordings need it. Its settings are chosen so that it makes few mistakes in the natural movement of the training people and still finds most of the developer's swipes. So the limit of 2 false swipes per hour is used for the learned detector alone, and the result of both together is reported.
6. **Hold times, pinch and pointing** were also adjusted with the training people: see decisions 30 and 31.

The learned detector is judged fairly on the training people, but the changes in points 5 and 6 were chosen with all of them. So the false triggers of the training people are a little too good. Only the test people can show the real number.

## Use of the test people

Used once, on 1 January 2027, at commit `2fcbd7d`. The [results](results.md) were published as they were. Any later change can only be judged with other people, such as our own volunteers.
