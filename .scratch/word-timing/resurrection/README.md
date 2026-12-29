# Resurrection vocals against Kim vocals (2026-12-29)

The 39 hand-timed songs through the app's steps (Echora Hold, AI review pinned to Sonnet 5.6, one run each). Kim rows are
the saved runs. Totals and per song: `results.txt`. Ignore the ends of "Echora alone": the two sides are not clipped alike.

| App, reviewed | Words to fix, Kim | Resurrection | Starts >1 s, Kim | Resurrection |
|---|---|---|---|---|
| English, 5,693 words | 223 | 263 | 48 | 108 |
| French, 5,461 words | 273 | 278 | 23 | 37 |

- Without the review, Echora's starts are about level in English (>1 s: 85 Kim, 78 Resurrection), worse in French (52, 72).
  MMS_FA, which places the words in the app, is worse on Resurrection: English 172 to 246 (French 142 to 148).
- English big errors come mostly from two songs (Pure Mids 18 to 54, Tom Orlando 12 to 24). One French song
  (Christmas avec toi, 31 to 5) hides a loss on the other 18 (242 to 273 to fix).
- Not tried: timing on Kim vocals while keeping Resurrection for the sound. It should give the Kim figures.

`run.py` calls Modal from inside the server's app container, which holds the token. Its data: `~/.cache/karaoke-bench/resurrection`.

## deux, the same way (2026-12-29)

All 39 songs. Totals and per song: `deux_results.txt` (scripts `deux_*.py`, the separation's `deux_modal.py`).

| App, reviewed (words to fix / starts >1 s) | Kim | Resurrection | deux |
|---|---|---|---|
| English | 223 / 48 | 263 / 108 | 244 / 60 |
| French | 273 / 23 | 278 / 37 | 260 / 28 |
| All 39 | 496 / 71 | 541 / 145 | 504 / 88 |

deux's lead on French words to fix is one song (Christmas avec toi, 31 to 8): without it, 252 against Kim's 242.
Kim stays: High quality now times its words on Kim's vocals (`models.TIMED_ON`).
