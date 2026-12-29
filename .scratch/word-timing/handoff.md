# Word timing: handoff (2026-12-28)

Status: needs-triage

## Where things stand

**Echora Hold is now the default second aligner** (2026-12-28, the user's decision, taken with round 2 of the trial unanswered). The new-karaoke form has
**Word timing: Best** (Echora) **/ Faster** (HyperSync); `aligner` in the API and `--aligner` on the command line. Both run on a GPU at Modal
(`align_echora`, `align_hypersync` in `karaoke/modal_app.py`); a local command (`KARAOKE_ECHORA_CMD`, `KARAOKE_HYPERSYNC_CMD`) is used instead when set.
The scripts moved to `karaoke/aligners/`. Images checked under a temporary Modal app: Echora's times on HILA equal the benchmark's (all 322 words within
0.04 s), 53 s for Echora and 42 s for HyperSync, cold start included. Deployed on 2026-12-29; no real karaoke has been made with it on the server yet.
What follows was written before that: where it says the app's code is unchanged, or that the aligner is off by default, it no longer is.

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

## Echora: the command is made, the blind trial waits for the listener (2026-12-28)

`spec.md` is built. The app's code did not change, and Echora is off unless `KARAOKE_HYPERSYNC_CMD` runs it.

- **Command:** `scripts/echora_align.py`, tests in `tests/test_echora.py`, installing it in the README ("Echora instead"). Its times equal the saved
  benchmark's exactly on Pluie d'entre deux saisons and HILA (Kim vocals, language detected).
- **Language detection** is right on the lyrics of all 39 benchmark songs. When it recognises neither language, Echora would spell words letter by
  letter: the command refuses that and asks for `ECHORA_LANG`.
- **Left behind on a cancel or a timeout:** the app kills the command outright, so its small working folder
  (`/tmp/karaoke-echora-*`, under 1 MB) then stays until a run a day or more later removes it.
- **Trial:** `trial/prepare.py` makes both versions, `trial/index.html` is the page. Songs go in `~/karaoke-compare/trial/songs` (audio, and a `.txt` of the same
  name with the lyrics). Only Je sais is there, already prepared (14 passages): **the user has no other song, so the trial runs on it alone**.
  To add one later (not Toi et Moi), run `~/.cache/karaoke-bench/venv/bin/python .scratch/word-timing/trial/prepare.py` and open `~/karaoke-compare/trial/index.html`.
- `key.js` there says which version is which. Do not open it, or tell the user what is in it, before the page has shown the result.
- **Still to do:** write the outcome here, whichever way it goes.

## Round 1 of the trial: Echora did not pass on Je sais (2026-12-28)

One song, 14 passages: today preferred in 8, Echora in 4, same in 2. No "cannot miss" was marked, but the user said Echora had some. Two causes:

- **Words cut short**, most passages. `scripts/echora_align.py` now lengthens a word while the voice stays above half its loudest moment, by 1 s at most.
  After the review, words to fix: French 294 to 273 (9 songs better, none worse), English 237 to 223 (6 better, 3 worse). The rule was chosen on these songs;
  on Je sais, unseen, it repairs "tuer" and "hein", helps two "bien," in part, and leaves three of the four ends preferred as Echora's.
- **"bien, hein, hein" (1:20, 2:07) starts 0.3 to 0.7 s early.** MMS_FA is wrong there too. The review repairs it from the repeats in 5 runs of 5, but in 1 of 5
  when shown Echora, which agrees with the mistake. **Not solved.** Tried, with `echora-kara/second-look/`:

| After the review, with lengthening: to fix (starts >1 s) | Je sais "hein" repaired | French | English |
|---|---|---|---|
| Echora second, one review (**kept**) | 1 of 5 runs | 273 (23) | 223 (48) |
| ... then a second review without Echora | 5 of 5 | 275 (18) | 248 (73) |
| A review without Echora, then one with it | 5 of 5 | 291 (24) | only 6 songs run |
| One review, told that agreement proves nothing | 3 of 5 | not run | not run |

Also found: "Hein, hein" at 150.8 s in today's app and round 1's Echora is in near silence; the voice is at 147.98 and 148.45.
In the hand-timed report these are **Echora Hold** (the first row, what the command now does) and **Echora Double-Check** (the second). They are rebuilt by
`hand-report/hold.py` (copy in `second-look/`), then `build.py` and `publish.py`. The report's figures for Double-Check are 276 (17) and 247 (73). Je sais has no
Echora rows there, so that the blind trial stays blind.
Round 1 is kept in `~/karaoke-compare/trial/round-1`; round 2, with the lengthening, is on the page.

## Echora Kara 700M: tested 2026-12-28, beats HyperSync

Top pick of `research-untried-aligners.md`. Kim vocals, same 20 songs, 0.3 s; one review run each, reviewer pinned to Sonnet 5.6
(as other runs of that night; the logs do not name the model for the two English reference runs, "today" and HyperSync).

| | Words to fix | Starts >0.3 s | Starts >1 s |
|---|---|---|---|
| Kim with HyperSync, reviewed (best before) | 296 | 149 | 71 |
| Echora alone, **no review** (`acoustic_end_ms`) | 290 | 172 | 85 |
| **Echora as second aligner** (HyperSync's role), reviewed | **237** | 110 | 48 |
| **Echora places**, MMS_FA shown to the review | **232** | 107 | 45 |

- The last two are level (one run each). As second aligner: 14 songs better, 3 worse (Embers 32 to 40), none with more starts >1 s.
- The full mix gave 188 starts >0.3 s off, exactly the card's figure, so the setup is right. Its authors chose the checkpoint with
  these songs in view: confirm on other songs before trusting the size of the gain.
- Toi et Moi: "mais" and "l'bonheur" are right, where HyperSync was late. Words to fix 0 as second aligner, 3 when it places.
- About 2 minutes an English song and 1 minute a French one on this CPU. Weights CC BY-NC 4.0, code AGPL-3.0.
- The user then asked for the command and the trial of `spec.md`; turning Echora on waits for the trial.
- **Trap:** the review uses Claude Code's default model unless `KARAOKE_LLM_CMD` names one. Pin it when comparing runs.
- Scripts copied to `echora-kara/` here; they run from `~/.cache/karaoke-bench/explore-align/ek-run` (Python: `../ekvenv`,
  models in `../models/echora-kara-700m-muq` and `../models/muq`).

### French: 19 JamendoLyrics songs, 5,461 words, Kim vocals (2026-12-28)

**After the AI review**, one run each, Sonnet 5.6. The reference is the app today, reviewed like the rest: the user asked for reviewed
scores to be compared with reviewed scores only, always against the current alignment.

| | Words to fix | Starts >0.3 s | Starts >1 s | Lost places |
|---|---|---|---|---|
| App today | 621 | 268 | 128 | 21 |
| HyperSync as second aligner | 398 | 227 | 86 | 13 |
| **Echora as second aligner** | **294** | 138 | 23 | 5 |
| **Echora places**, MMS_FA shown to the review | **270** | 106 | 26 | 5 |

Without the review: MMS_FA 648, HyperSync 547, Echora 303 (starts >1 s: 142, 180, 52).

- Echora in either role against the app today: 17 songs better, 1 the same, 1 worse (1 word to fix, then 2).
- One song (Les files d'attente, 67 against 39) makes the whole difference between the two roles.
- Without "Christmas avec toi", HyperSync 301, Echora 258 and 242, and starts >1 s are level (24, 23, 26).
- Independent check and recommendation: `conclusions.md`. Its steps 1 and 2 (an Echora command, and a blind trial on the user's songs) are
  specified in `spec.md`; no app code changes.
- HyperSync's and Echora's authors both report scores on these songs.
- In the report under Songs: French. Data and scripts: `~/.cache/karaoke-bench/french-jamendo` (`score.py`, `publish.py`; copies in `echora-kara/french/`).

## What the user thinks

- Does not trust HyperSync to place words: good overall, but errs on parts you cannot miss. Verified on Toi et Moi:
  "mais" (0:47) and "l'bonheur" are late under every HyperSync setting; MMS_FA is right. Keep MMS_FA's starts.
- Cares about big start errors, and about what is left to fix by hand after the AI review.
- Listens mostly to French songs. "HyperSync as a second aligner" is what we call the feature; rows named
  "HyperSync on deux vocals" in the report are HyperSync placing words itself.

## Open

- **High quality times its words on Kim's vocals** since 2026-12-29 (deployed): Resurrection's own were worse, deux close but
  not better: `resurrection/README.md`. Not yet tried on a real song on the server.
- **French is measured** (above). Toi et Moi's reference leans to MMS_FA. "Je sais" (Shy'M, job 75633c03a6d97305) is in the
  report unchecked; if the user corrects its timing, it becomes a real reference. Listen at 1:05 and 2:30.
- Not asked for yet: set HyperSync up on the server (needs its own Python environment there); add deux as a separation
  choice; use a second aligner in **Fix marked** (the words it moves, and the word before each, get the app's own ends).
- **Align again** uses the second aligner since 2026-12-29, as a new karaoke does, and reuses the answer kept in the job's
  `heard.json` (tests: `tests/test_align_second.py`). Not measured with pinned words.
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
