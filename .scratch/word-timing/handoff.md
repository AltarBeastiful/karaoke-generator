# Word timing: handoff (2026-12-27)

Status: needs-triage

## Report (2026-12-28)

HyperSync versions have their own button row. Second French song added: "Je sais" (Shy'M), job 75633c03a6d97305, not
hand-checked, so compared with the saved karaoke and left out of totals. Made with `hand-report/add_french.py` and
`add_french_deux.py`. Both new paths agree with the saved starts but for 5 (Kim) and 11 (deux) words over 0.3 s. deux
with HyperSync on the 20 songs: 312 words to fix, 66 starts over 1 s off; the app has no deux choice.

## Now in the app, off by default (2026-12-28)

`KARAOKE_HYPERSYNC_CMD` (README, "A second aligner"; `karaoke/hypersync.py`): the app's starts stay, HyperSync gives the
ends where it agrees on the start, and the AI review is shown where it does not. Not deployed, not set up on the server.

| 20 songs | Words to fix | Starts >1 s |
|---|---|---|
| App today (Kim) | 696 | 122 |
| + HyperSync ends, on Kim vocals (all 20 songs better) | 372 | 122 |
| + review shown HyperSync, ends (the app's code on Kim vocals, one run; `hs-run/app_path.py`) | **296** | **71** |

HILA alone has more starts over 1 s off (1 to 6). omniASR in the review: not worth it (`hs-run/views.py`).

- HyperSync itself places "mais" (0:47, Toi et Moi) and "l'bonheur" late, under every decoding option; the app's aligner does not.
- **Align again** and Fix marked do not use HyperSync: they go back to the app's own ends.
- No decoding option of HyperSync's fixes its lost places; `beta_stage1` 0.7 is the best (`hs-run/score_sweep.py`).

## Latest: HyperSync on deux, big start mistakes (20 songs, one run each)

| AI review on HyperSync + deux | Words to fix | Starts >0.5 s | >1 s | Line starts >1 s |
|---|---|---|---|---|
| as before (run twice) | 355, 355 | 137, 139 | 89, 92 | 18, 19 |
| confidence fixed | 357 | 135 | 78 | 16 |
| confidence fixed, shown MMS_FA's start where they differ by >0.3 s | 306 | 102 | 67 | 11 |

- **Bug found:** HyperSync's confidence is a sum of logits (-5 to 25), and the review is told 0 to 1. All older HyperSync
  "with review" rows have it. The fix used: `1 / (1 + exp(-(c - 12) / 2))`.
- **New failure with the second opinion:** Tom Orlando, 3:19, the review took MMS_FA's starts 15-25 s away from
  HyperSync's right ones. Untried: a guard on very long moves, or asking for the reason per line.
- Still lost: Pure Mids ("aw ah" chants, 24 starts >1 s in both), Fire Inside's ending.
- Mode 3 changes next to nothing on HyperSync (words to fix 306 to 309 with the second opinion).
- Report: new section "1b. Big mistakes in word starts", with the worst places to click and hear.
- Scripts: `hs-run/hs_second.py` (`base`, `fixed`, `second`), `mms_raw.py`, `level_more.py`; `hand-report/big_errors.py`.
- Metrics and unused HyperSync options: `research-metrics-and-hypersync.md` (decoder options are the next untried lead).

## Where the user is

- Wants **better metrics** before deciding anything. Looking at HyperSync in the report, they see big start mistakes
  (and some end ones) that the averages hide, and find the start ones potentially a real problem.
- Cares about what is left to fix by hand **after the AI review**, and about big visible errors.
- Last interest: deux (and HyperSync on deux's vocals). Nothing has been approved for the app; nothing was deployed or
  changed in the code.

Where the user looked (French test song "Toi et Moi", HyperSync on deux vocals, both with and without review):
about 1:25 "l'bonheur" starts over 0.3 s off; about 3:45-4:00 "paire", "hommes", "être" have starts 0.15-0.3 s off and
several ends off. Caveat: that song's reference is mostly the old Duality karaoke's own starts (MMS_FA), so it leans
towards the current aligner. Listen before calling either side wrong.

## Metric ideas (not tried)

Starts apart from ends; counts over 0.5 s and 1 s; worst error per song; runs of consecutive wrong words; first word
of a line weighted higher; signed error (early against late); seconds of wrong highlight.

## Results so far (20 hand-timed English songs, 0.3 s, average of starts and ends; words to fix)

| Version | Average | Words to fix | Starts >1 s | AI review |
|---|---|---|---|---|
| Kim today | 91.0 | 696 | 122 | yes |
| Resurrection today (app "High quality") | 88.7 | 796 | 216 | yes |
| deux today | 90.5 | 751 | 126 | yes |
| Kim + mode 3 (end a word 15 dB under its loud part for 0.1 s) | 93.3 | 483 | 106 | yes |
| HyperSync, full mix | 93.9 | 409 | 106 | yes |
| HyperSync, deux vocals | 94.7 | 355 | 89 | yes |
| HyperSync, deux vocals + mode 3 | 94.8 | 358 | 86 | yes |

- Lead/backing split (two ways): worse overall. Rejected.
- Mode 3 helps today's aligner; adds nothing on HyperSync. Known failure: cuts a word at a brief quiet spot
  (deux, "particulier", 0:27 of the French song). Untested fix: trim only if the voice does not come back.
- HyperSync: weights CC BY-NC-SA; its authors may have picked the released checkpoint using these songs. MMS_FA (used
  today) and deux are non-commercial too.
- Agents' untested-with-review leads: learned word ends; "last letter, then level drop"; full-mix second listen.

## Leads from the advice check (Duality vocals, no AI review; missing lines, digits and "(x2)" are simulated)

- Optional `<star>` gap between lines: nothing on complete lyrics, clear gain when lines are missing from the sheet.
- Forbid a word straddling a pause: 95.0 to 96.2% of starts, almost all from one song.
- Text bugs: digits ("1999") become empty; "(x2)" is aligned as a word; French œ and æ are dropped ("cœur" to "cur");
  "Couplet 1", "Pont", "(bis)" are kept as if sung.

## Where things are

- Report: `~/karaoke-compare/hand-timed/index.html` (previous page: `old.html`); experiments list in `experiments.js`.
  Data rebuilt by `~/.cache/karaoke-bench/hand-report/build.py`.
- Scripts and results: `~/.cache/karaoke-bench/hand-report/` (`split_eval.py`, `trim_eval.py`, `trim.py`, `hssum.py`).
- HyperSync: `~/.cache/karaoke-bench/explore-align/hs-run/` (`hs_run.py`, `hs_ai.py`, `hs_deux.py`, `hs_deux3.py`),
  Python in `../hsvenv`, model in `../models/hypersync`.
- Agent reports: `~/.cache/karaoke-bench/explore-adaptive/report.md`, `explore-align/report.md`,
  `explore-advice/report.md` (outside MMS_FA advice; finished early, unfinished parts and commands are listed there).
- All of it is under `~/.cache`: copy out what should survive a cache cleanup.
- Modal: run only a few calls at once (workspace limit 10 GPUs).
