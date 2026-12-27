# Metrics that show big word-start errors, and what HyperSync leaves unused (2026-12-27)

Paths: `HS/` = `~/.cache/karaoke-bench/explore-align/third/HyperSync/` (commit 36edbe2, 2026-12-14),
`RUN/` = `~/.cache/karaoke-bench/explore-align/hs-run/`. "Measured here" = CPU arithmetic on saved outputs, 20 hand-timed
English songs, 5,693 words, starts only, deux vocals. No model was run.

## Do next, in this order

1. **Fix the confidence passed to the AI review.** HyperSync's `confidence` is not 0 to 1: it is the sum of the chosen
   onset and offset logits (`HS/hypersync/decoder.py`, end of `_fine_10ms_banded_3state_viterbi`). Measured: -4.9 to 25.5,
   99.8% above 1. `RUN/hs_deux.py` sends it as is, and the review prompt says "Confidence is 0 to 1: very low means...
   guessing" (`karaoke/review.py`). So every HyperSync "with review" result so far had a misleading confidence.
2. **Use that confidence, and full-mix/deux disagreement, to flag words.** Both find the big errors well (table below).
3. **Try decoder options on cached model outputs** (one forward pass a song, then decoding is cheap).
4. Change the headline metrics as below.

## 1. Metrics

### What is published

| Metric | Definition | Source |
|---|---|---|
| Mean (AAE) and median (MedAE) absolute error | mean / median of abs(predicted start - true start) | [mir_eval `alignment.py`](https://github.com/mir-evaluation/mir_eval/blob/main/mir_eval/alignment.py) |
| PCO | share of starts with abs error <= window, default 0.3 s | same |
| PCS | time where predicted and true start-to-next-start segments overlap, over the time from first to last true start (MIREX 2020 style) | same |
| Perceptual score | mean over words of `skewnorm.pdf(pred - true, a=1.1224, loc=-0.2227, scale=0.2978) / 1.6857`. Negative offset = highlight early. About 0.96 at 0, 0.59 at -0.3 s, 0.33 at +0.3 s, 0 at 1 s | same; [Lizé Masclef et al., ISMIR 2021](https://archives.ismir.net/ismir2021/paper/000052.pdf) |
| Asymmetric PCO | share with error in [-0.3, +0.2] s | Lizé Masclef §5 |

- Human tolerance in karaoke (same paper, §4.1): half the listeners notice at **0.33 s early** or **0.22 s late**. Every word
  was shifted by the same amount, so it is not a test of one wrong word among right ones. The 0.3 s MIREX window had no
  perception study behind it (§1).
- TV lip sync, a different task: [ITU-R BT.1359-1](https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.1359-1-199811-I!!PDF-E.pdf)
  detectable at sound 45 ms ahead / 125 ms behind the picture, acceptable 90 / 185 ms. Same direction: a late picture is
  noticed sooner. Do not use these numbers as karaoke thresholds.
- Not verified: the MIREX wiki itself (its certificate had expired); definitions come from mir_eval. No subtitle-specific
  threshold study was checked.

### What applies here

The user corrects wrong starts by hand, so count things to fix. The perceptual score, PCO and median cannot tell a 1 s
error from a 30 s one; the mean is moved by a handful of words (measured, deux raw: median 36 ms, mean 197 ms). Suggested,
starts only (my recommendation, not from the literature):

| Show | deux raw | deux + review |
|---|---|---|
| Visibly wrong: early > 0.3 s or late > 0.2 s | 306 | 267 |
| Off > 0.5 s | 178 | 137 |
| Off > 1 s (early / late) | 115 (74 / 41) | 89 (51 / 38) |
| Off > 2 s | 68 | 54 |
| Runs of consecutive words off > 0.5 s | 65 | 44 |

Add per song: count > 1 s and the worst word. Measured, deux + review: Pure Mids 24 of the 89, Embers 18, Fire Inside 16,
Back In Time 12, so four songs hold 70 of 89. First words of lines are only slightly worse than others (> 0.3 s: 4.7% vs
3.6%). Toi et Moi's reference leans to MMS_FA (handoff), so do not rank aligners on it.

## 2. HyperSync

No paper found; the sources are its [repository](https://github.com/HyperAGILab/HyperSync) and
[model card](https://huggingface.co/HyperAGI/HyperSync-420M) (local copies read). All its scores are self-reported.

- **Input:** built for the stereo full mix. Its own 10-song A/B (README §3, BS-RoFormer) says separation helps a lot on
  buried vocals, little elsewhere, and recommends a lead-vocal separator for dense harmonies. That fits our result
  (deux 94.7 vs mix 93.9, handoff).
- **French:** supported, no language flag. Its worst language on JamendoLyrics: 92.7% within 0.3 s, mean 0.259 s, against
  English 94.7%, 0.180 s (model card).
- **Chunking:** none needed; it decodes the whole song (`HS/hypersync/api.py`). The fine 10 ms pass only searches
  **±1.2 s** around the coarse 80 ms pass (`band_radius_frames=120`), so a big error is a coarse-pass error. One word lasts
  at most 4.8 s.

### Not used by the runner scripts (they call `align(..., use_lrc=False)` and nothing else)

| Option | What it does | Note |
|---|---|---|
| `.lrc` line times (`use_lrc=True`) | soft anchor on line starts; corrects a global shift up to 0.8 s and drops inconsistent hints | The authors' biggest lever on bad songs (README §3, Nevada blind 2.65 s vs +LRC 0.24 s). The app deliberately ignores LRCLIB timings (`karaoke/finder.py`). Not testable fairly with line times taken from our reference |
| `decoder_kwargs={"stage1_fusion_mode": "blend" or "dynamic"}` | coarse pass mixes the 10 ms and 80 ms outputs; released model uses `"m80"` only | a `decoder.py` comment calls blend "best" (for which version is unclear) |
| `use_fb_islands`, `use_multi_corridor`, `stage15_reanchor` | widen the search where the coarse pass is unsure | all switched off for this model (`api.py`, `model_config.json`); aimed at exactly the lost segments, but presumably off for a reason |
| `adaptive_beta`, `beta_stage1`, `band_radius_frames`, `char_skip_pen` | vocal/silence balance, search width | untested |
| `syllabify=False` | align whole words | untested |
| `model.set_inference_extrapolation(overlap_frontend=True, ...)` | overlapping windows in the front end, long-song position scaling | changes the forward pass |

Text handling: numbers and short acronyms are spelled out (`text_encoder.py`, `expand_spoken_token`; English reading of
digits in French songs not checked). Lines with a colon (<= 32 characters) or a " - " are treated as credits and are
cheap to skip (`is_meta_line_prior`). No words were skipped in the saved runs apart from two lone "?" in Toi et Moi.

### Flagging words for review (measured here, on raw deux output)

| Flag | Words flagged | Errors > 0.3 s caught | Errors > 1 s caught | Precision (> 0.3 s) |
|---|---|---|---|---|
| lowest 5% confidence (below about 10.2) | 5% | 61% | 72% | 55% |
| lowest 10% (below about 12.6) | 10% | 81% | 86% | 36% |
| full-mix and deux starts differ > 0.3 s | 3.6% | 48% | 63% | 59% |
| lowest 5% confidence or that difference | 6.5% | 75% | 83% | 52% |

This is the strongest lead for hand correction. Limits: English only, percentile cut-offs seen on the same songs, and the
full-mix pass costs a second run.

## 3. Anything better on word starts, with code and weights?

**None found with evidence that it beats HyperSync on singing.** Searches were short, so this is not exhaustive.

| Candidate | Licence | Onset evidence |
|---|---|---|
| [Huang et al., MTL+BDR](https://github.com/jhuang448/LyricsAlignment-MTL) | MIT repository | English 0.23 s, 94% < 0.3 s: slightly worse than HyperSync's claim; a possible independent second opinion |
| [TIFA 1.0](https://github.com/openvpi/TIFA/releases/tag/v1.0.0) | weights CC BY-NC-SA 4.0 | only HyperSync's own comparison (worse); no French |
| [Echora](https://huggingface.co/hcX02/echora-mms-300m-multilingual-lyrics-forced-aligner) | personal, non-commercial | no usable figure; no French |

Figures and licences in this table are carried over from `explore-align/report.md`, not re-checked today. Better published
numbers without weights (Durand, AIST) are listed there. HyperSync's own weights are CC BY-NC-SA 4.0, code Apache-2.0,
and its checkpoint may have been picked using JamendoLyrics (same report; not verified).
