# Testing with volunteers

A simple guide for testing WaveControl with at least 10 people. One session takes about 10 minutes.

## Before you start

1. **Decide the group of each person, once.** You must choose it on the first page, and the tool keeps it forever.
   - **Test:** only for the final numbers. At least 10 people. Do not change the app because of what you see with them.
   - **Tuning:** for finding problems. You may improve the app afterwards, and then test with new people.
   - **Developer:** you. It never counts.
2. **Save your work in Git** and do not change the app until all test people are done. The report shows the version.
3. **Ask people from different groups:** ages, hand sizes, skin tones, left- and right-handed. Ask for nothing that you do not need.
4. Only test adults. For anyone younger, a parent would have to agree too, and this guide does not cover that.

## Plan for variety

Write down only how many people you still need, never who they are.

| | Aim for at least |
|---|---|
| Bright light, normal light, dim light | 5 people each |
| Plain background, busy background | 5 people each |
| Right hand, left hand | 5 people each |
| With rings, bracelets, henna or tattoos on the hand | 5 people |

One person can do two sessions, for example in bright and in dim light. Choose the same person number again. The report shows a condition only when at least 5 people tried it, so that nobody can be recognised.

## Each session

1. Let the person sit about an arm's length from the laptop, with the light in front of them.
2. Run:

   ```powershell
   uv run python scripts/volunteer_test.py
   ```

3. Fill in the first page yourself.
4. Let the person **read the consent page alone**, and answer questions. They must tick the box themselves. If they are not sure, thank them and stop.
5. Let them practise for about a minute. You may explain the gestures here.
6. During the test, **do not help and do not comment**. If a gesture fails, that is the result.
7. At the end, the person decides whether to keep the results.

## What is kept

A number, the month, the version, light, background, hand, whether something is on the hand, what was asked and what the app saw, reaction times, mistakes in everyday movement, and speed. **No name, no picture, no hand points and no exact date.**

The files are in the `volunteers` folder on your laptop. Git ignores it, and the check before every push stops if one of its files gets in.

## The report

```powershell
uv run python scripts/benchmark.py
```

It shows how often each gesture was recognised, a confusion matrix, false triggers per hour, delay and speed. To publish it, add `--save`, which writes `docs/benchmark.md`.

## Honest results

- Publish the result even if it misses the goals.
- Never leave out a person because the app worked badly for them. Leave out a session only if the test itself broke, for example because somebody called, and write down why.
- Never repeat a session because the result was bad.
- Say how many people took part. With 10 people, the real value can still be quite far away. The report shows the likely range.
- Everyday movement is tested for only 3 minutes per person. With 10 people that is half an hour, so "fewer than 2 per hour" cannot be proven. That would take many hours.
