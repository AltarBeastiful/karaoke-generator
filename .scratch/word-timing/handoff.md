# Word timing: handoff (2026-12-28)

Status: needs-triage

## Where things stand

**HyperSync as a second aligner** is in the app, committed and pushed, **off by default** and not set up on the server.
Today's aligner (MMS_FA) places the words; the AI review is shown where HyperSync starts a word more than 0.3 s away;
a word takes HyperSync's end where the two agree on its start. Turn on with `KARAOKE_HYPERSYNC_CMD` (README,
"A second aligner"). Code: `karaoke/hypersync.py`, `scripts/hypersync_align.py`, `tests/test_hypersync.py`.

| 20 hand-timed English songs, 5,693 words, 0.3 s | Words to fix | Starts >1 s | Lost places |
|---|---|---|---|
| App today (Kim) | 696 | 122 | 15 |
| **Kim with HyperSync** (the app's code, one review run) | **296** | **71** | **9** |
| Kim, HyperSync ends only (no review needed) | 372 | 122 | 15 |
| deux with HyperSync (one run; the app has no deux choice) | 312 | 66 | 6 |

The session's goal (30% better, big start errors kept down) was met: 57% fewer words to fix, all 20 songs better on it.

## What the user thinks

- Does not trust HyperSync to place words: good overall, but errs on parts you cannot miss. Verified on Toi et Moi:
  "mais" (0:47) and "l'bonheur" are late under every HyperSync setting; MMS_FA is right. Keep MMS_FA's starts.
- Cares about big start errors, and about what is left to fix by hand after the AI review.
- Listens mostly to French songs. "HyperSync as a second aligner" is what we call the feature; rows named
  "HyperSync on deux vocals" in the report are HyperSync placing words itself.

## Open

- **French is not measured.** Toi et Moi's reference leans to MMS_FA. "Je sais" (Shy'M, job 75633c03a6d97305) is in the
  report unchecked; if the user corrects its timing, it becomes a real reference. Listen at 1:05 and 2:30.
- Not asked for yet: set HyperSync up on the server (needs its own Python environment there); add deux as a separation
  choice; use HyperSync in **Align again** and **Fix marked** (both go back to the app's own ends).
- HILA is the one song with more starts >1 s (1 to 6).
- Text bugs, still unfixed: digits ("1999") reach the aligner empty, "(x2)" is aligned as a word, œ and æ are dropped.
- Two tests fail on `main` without these changes: `test_a_finger_drags_an_edge_on_a_phone_...[small]` and `[sideways]`.
- `todos.md` has an uncommitted edit of the user's: leave it.
- HyperSync and MMS_FA weights are non-commercial.

## Tried, not worth it (details in the report's experiments table)

- HyperSync's unused decoding options and line-start hints: `beta_stage1` 0.7 helps a little, none fixes lost places.
- omniASR (Apache-2.0) in the review: more big errors. On its own it beat MMS_FA on deux vocals (starts >1 s: 134
  against 174, no review), should a free-licence aligner be wanted.
- Mode 3 (trim when quieter) adds nothing on HyperSync's ends. Lead/backing split: worse.
- Bug fixed along the way: HyperSync's confidence is a sum of logits (-5 to 25), not 0 to 1. Older report rows
  "HyperSync ... with AI review" told the review the raw figure.

## Where things are

- Report: `~/karaoke-compare/hand-timed/index.html`; data rebuilt by `~/.cache/karaoke-bench/hand-report/build.py`;
  experiments table in `experiments.js`.
- Metrics: `hand-report/big_errors.py`, `fuse.py`, `headtohead.py`. Notes: `research-metrics-and-hypersync.md` here.
- Runs, under `~/.cache/karaoke-bench/explore-align/hs-run/`: `app_path.py` (the 296), `views.py` (review with any
  aligners), `sweep.py` / `score_sweep.py`, `raw_align.py`; `hand-report/add_french*.py` (Je sais).
- Pythons: `explore-align/hsvenv` (HyperSync, transformers; needs `PYTHONPATH=explore-align/third/HyperSync`),
  `karaoke-bench/venv` (the app's ML). Models in `explore-align/models/hypersync` and `karaoke-bench/models/omniasr`.
- All benchmark scripts and results are under `~/.cache`: copy out what must survive a cleanup.
- Modal: run only a few calls at once (workspace limit 10 GPUs).
