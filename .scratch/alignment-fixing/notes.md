# Fixing alignment by hand: measurements and experiments

Background to [spec.md](spec.md), which says what was agreed. The ideas list below is from before that.

## Goal for the next session

Some songs will always need hand fixing (loud, layered or backing singing). Make that easy: the person should
spend as few actions as possible to get a song right.

## Where things stand (2026-12-24)

### Aligner

| State | Change | median | mean | within 0.1 s | within 0.3 s | worst song, 0.3 s |
|---|---|---|---|---|---|---|
| before this session | vocal track only | 0.053 s | 0.78 s | 75.1% | 88.7% | 63% |
| earlier this session (`a84fbbc`) | plus the whole song at 0.15, starts 20 ms early | 0.046 s | 0.47 s | 79.8% | 91.3% | 69% |
| deployed, then AI review | | 0.045 s | 0.39 s | 81.6% | 93.4% | 69% |
| **deployed** (`271fcf5`) | the whole-song listen replaced by the vocals slowed to 75% at 0.4 | 0.044 s | 0.39 s | 82.0% | 93.7% | 72% |

Averages over the 20 English JamendoLyrics songs, word starts against hand-made times.

To do:
- [x] Deployed 2026-12-24.
- [ ] Time it on the server (2 cores). The slowed pass is 1.33 times as long as a normal one, so expect about
  17% longer than `a84fbbc`. Not measured.

With the AI review on top of the slowed listen: median 0.043 s, mean 0.33 s, within 0.1 s 83.0%, within 0.3 s
94.7%. Within 0.3 s, against before this session: 16 songs better, 2 the same, 2 worse (HILA 94.1 to 93.2%, Tom
Orlando 94.2 to 93.8%).

The person's song ("In This River", 180 words, against a reference rebuilt from repeated lines and not checked by
ear), words within 0.3 s: 156 before this session, 168 deployed, 176 with the slowed listen, 178 with the AI review.

Also done: the AI timing review now sees the whole song and also runs on **Align again**; `scripts/benchmark.py`
(`fetch`, `prepare`, `score`) measures accuracy. Its saved data predates the slowed listen except `slow.npy`.

### What fails

- The model mostly fails where it cannot hear the words: backing syllables, repeated refrains, heavy choruses.
  Accuracy goes with the model's confidence (rank correlation +0.75), hardly with tempo or words per second.
- Small offsets (0.15 to 0.5 s) are visible on the spectrogram, but the AI review gets numbers only, no audio.

### Experiments on fixing

**Pins** (simulated on 20 songs, pinning the true start of the worst line's first word, then Align again):

| pins | 0 | 1 | 3 | 5 | 10 |
|---|---|---|---|---|---|
| within 0.3 s | 91.3% | 91.8% | 94.2% | 95.0% | 95.4% |

**Flag, then the AI retimes** (5 songs; the prompt gets the flagged lines with loudness and sound-change curves
of the vocals every 40 ms; flags taken from the reference, so kinder than a person's):

| flagged | marked words fixed (within 0.15 s) | unmarked wrong words fixed | good words broken |
|---|---|---|---|
| every wrong word | 108 of 180 | none left unmarked | none: only flagged words could move |
| worst word of each bad line | 57 of 97 | 3 of 83 | 22 of 429 |
| a section's first word, when off | 7 of 9 | 0 of 43 | 3 of 178 |

- With every wrong word flagged, offsets of 0.15 to 0.5 s: 97 of 132 fixed, median error 0.20 s to 0.06 s.
  Above 0.5 s: 11 of 48. Those want a pin and Align again.
- About $1 at API prices for the five songs, per run.
- The person expects to flag mostly the first word of a section that is a bit off. The AI fixes what is marked
  and seldom its neighbours.

**Tried, not worth it:** snapping starts to sound onsets (every detector and window broke more words than it
fixed), snapping to pause ends, letting gaps absorb unlisted singing, decoder temperature and blank bias, the AI
reading the curves with nothing flagged (26 fixed, 14 broken, five songs).

### Fix marked as shipped (2026-12-24)

`karaoke.fix.fix_marked` (merge `7f5785d`) with `review.CommandLLM` (claude-sonnet-5-6), the worst word of each
bad line marked on the same five songs from the same saved documents. One run, about $0.75 at API prices in 7
calls (about $1.15 in the experiment).

| | marked words fixed (within 0.15 s) | unmarked wrong words fixed | good words broken |
|---|---|---|---|
| experiment, other words free to move | 57 of 97 | 3 of 83 | 22 of 429 |
| **shipped**, only marked words move | 67 of 97 | 0 (cannot move) | 0 (cannot move) |

- Marked words within 0.3 s: 67 before, 75 after. Median error 0.23 s to 0.08 s. 78 came closer, 11 went further.
- 6 marked words stayed where they were, all because the order or pause rule dropped the AI's move.
- By song: HILA 13 of 19, Quentin_Hannappe 3 of 3, Avercage 18 of 31, Color_Out 18 of 28, Cortez 15 of 16.
- The marks come from the reference, so every marked word really is wrong: kinder than a person's.
- The gain over 57 is one run against one run, and the wording, the curves and the rules all differ from the
  experiment's, so it does not say which of them made it.
- **Bug found, not fixed:** `fix.curves` raises `ValueError` when 44.1 kHz vocals are a whole number of 40 ms
  steps long (`n_fft` is odd, 5645, and the padding is one sample short). Quentin_Hannappe's are; it was measured
  with the last sample dropped.
- Script: `~/.cache/karaoke-bench/fix_marked.py`; marks, answers and new documents in `fixed/` beside it (it reads
  those back instead of asking again).

## The editor today

- A word is pinned by **Move here**, tapping `S` (word) or `L` (line), or `P`. Dragging and nudging do not pin,
  so **Align again** moves those words back.
- **Align again** keeps pinned words and re-times the rest. Flagging something as wrong does not exist.

## Ideas to discuss (none built or agreed)

- A "wrong" flag on words, a line or a section, and a button that has the AI retime only the flagged ones.
- Flag several at once (select a stretch), since the AI seldom fixes unmarked words.
- After the AI fixes a flagged word, pin it and align again, so its neighbours follow. Untested.
- Point the person at low-confidence stretches, which no rule flags today.
- Make dragging a word optionally pin it.
- Keep the model's output per song, so Align again takes seconds.

## Experiment scripts

Not in the repository, in `~/.cache/karaoke-bench/` (run with `venv/bin/python`): `flagged.py` (all wrong words),
`flagged2.py` (one per line), `flagged4.py` (section's first word), `curve.py` (nothing flagged), `pins.py`,
`onset.py`, `tempo.py`. They start from the saved documents in `ai/` or from `mix.npy`, and were written against
the aligner as deployed: those that call `align.align(..., backing=...)` need updating.

## Marking again (2026-12-24)

Same five songs, starting from the first Fix marked run. 609 words in the lines concerned; "wrong" is over 0.15 s.

| | wrong words left |
|---|---|
| before any fix | 180 |
| after one run, worst word of each bad line marked | 113 |
| then the same words marked again: second, third run | 106, 104 |
| instead, every wrong word marked: second, third run | 66, 56 |

Marking every wrong word is what counts; one more run is worth it, a third little. Second and third runs cost $1.35.
The page's "How to fix a song" help says so. The script is `~/.cache/karaoke-bench/again.py`.

## Marking few words and guessing the rest (2026-12-24)

The person marks only the first wrong word of each bad line (97 clicks, 180 wrong words). None of these pays off.

| then | marked | wrong left | good words broken |
|---|---|---|---|
| Fix marked, those words only | 97 | 113 | 0 |
| the rest of the line too, the guessed ones called "maybe wrong" | 447 | 119 | 9 |
| the rest of the line too, all called wrong (2 songs of 5) | 160 | n/a | 88 |
| Fix marked, then Align again (moved words pinned) | | 121 | 26 |
| Move here on the marked words (true times) | | 83 | 0 |
| the same, then Align again | | 90 | 28 |
| Move here, and the same shift for the rest of the line | | 201 | 162 |

- A rule reaches every wrong word (the rest of the line) but also 267 good ones. The model's confidence does not
  tell them apart well enough (49% of guessed marks good at best).
- Told a word is wrong, the model moves it even when it was right. So marks must be exact.
- Scripts in `~/.cache/karaoke-bench/`: `guess.py`, `guess_ai.py`, `maybe_ai.py`, `delta.py`, `follow.py`.
