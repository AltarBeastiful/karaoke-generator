# Word timing: handoff (2026-12-27)

Status: needs-triage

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
