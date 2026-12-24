# Timing benchmark

Status: ready-for-human

Changed 2026-12-24: `scripts/benchmark.py` measures word starts on the 20 English songs of JamendoLyrics, whose word times were made by hand, so no song has to be checked first. The songs stay outside the repository. It does not yet cover the tempo, the flags or the pass mark below.

## Goal

Measure word timing across several songs, so changes to the timing rules (and the beat grid) are judged by numbers rather than one song.

## Approach

- **Songs:** 3–5 songs you own, in different styles (fast, slow, sparse, dense, with backing vocals). They stay outside the repository.
- **Reference timings:** for each song, a hand-checked `timing.json`: run the pipeline, fix the words in the preview page (the [timing editor](../timing-editor/spec.md) makes this quick), and save it as the reference.
- **Script:** `scripts/benchmark.py` runs the pipeline on every song and reports, per song:
  - word-start error (mean, 90th percentile, max);
  - words off by more than 0.2 s, and how many of those were flagged for review;
  - tempo found versus a tapped reference.
- **Before/after:** each timing change reports its result next to the previous one, and ships only if it makes no song worse.

## Pass mark

95 % of words start within 0.1 s of the reference, and none is off by more than 0.3 s without being flagged ([video-style](../video-style/spec.md)). The report says whether each song passes.

## What it answers

- Whether the "word does not straddle a pause" rule helps beyond the test song.
- How many bad words go unflagged. If many, improve the aligner next: re-align each line in a short window, or try a model tuned for singing.

## Tests

The script runs the `slow` end-to-end path, so it is run by hand, not in CI. Its scoring maths gets a small unit test.

2026-12-24, `scripts/benchmark.py` on 20 songs (word starts, averaged over songs):

| | median | mean | within 0.1 s | within 0.3 s |
|---|---|---|---|---|
| vocal track only | 0.053 s | 0.78 s | 75.1% | 88.7% |
| with the whole song at 0.15, starts 20 ms early | 0.046 s | 0.47 s | 79.8% | 91.3% |
| the same, then the AI review | 0.045 s | 0.39 s | 81.6% | 93.4% |
| vocals, and vocals slowed to 75% at 0.4, in place of the whole song (no AI) | 0.044 s | 0.39 s | 82.0% | 93.7% |

Tried and dropped: snapping starts to pause ends, temperature, blank bias, no pause penalty.
