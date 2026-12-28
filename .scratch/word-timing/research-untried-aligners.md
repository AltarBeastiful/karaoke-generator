# Aligners not tried yet: which to run, and in what order (2026-12-28)

Desk research: cards, configs, code, licences and papers were read; **no model was run**. "Measured here" = arithmetic on
results already saved under `~/karaoke-compare`. Published scores are the authors' own unless marked *independent*.
**Verified** = read in the source linked. **Inferred** and **not found** are said as such.

## Short answer

1. **Run Echora Kara 700M MuQ first.** It is not on the first list, and is not the "Echora (MMS)" on it. It is trained on singing,
   states French support, and publishes word starts on **the same 20 English songs and 5,693 words as our benchmark**.
2. **A French reference exists.** JamendoLyrics has 19 French songs with word starts and ends (5,461 words). French can be measured now.
3. **No published figure proves that any model beats the current best (296 words to fix).** That figure counts starts and ends, after the AI
   review; nobody else publishes that. Echora Kara is the only candidate whose published starts look better than those of
   the aligners we have, before review. Its word ends are unpublished.

Why Echora Kara, on the same 5,693 words, starts only:

| | Off > 0.3 s | Off > 0.5 s | Source |
|---|---|---|---|
| Echora Kara 700M, full mix, **no review** | 3.3%, about 188 words | 2.5%, about 142 | [its card](https://huggingface.co/hcxlabs/echora-kara-700m-muq) |
| HyperSync, full mix, no review | 300 | 220 | measured here |
| HyperSync, deux vocals, no review | 256 | 177 | measured here |
| App today (MMS_FA on Kim), **after review** | 218 | 163 | measured here |
| **Current best** (Kim with HyperSync), **after review** | **149** | **102** | measured here |

The songs are comparable: HyperSync's card says 94.7% within 0.3 s in English, and our run gave 300 wrong of 5,693, also 94.7%.
But Echora's authors chose the checkpoint and one decoder weight "with this benchmark in view", so expect a little worse on other songs.

## Ranked shortlist

| # | Run | Role | Why | Drop it if |
|---|---|---|---|---|
| 1 | **Echora Kara 700M MuQ** | (b) opinion on starts, then (a) placer, (c) ends to be measured | Best published starts on our songs; French 96.5% within 0.3 s, against 92.7% for HyperSync (both authors' own) | See the thresholds below |
| 2 | **Huang multilingual** (successor of "Huang MTL+BDR") | (b) third opinion | MIT, 57 MB, takes separated vocals, French trained and scored. A small network trained from DALI, not a speech model tuned: its mistakes may differ (inferred) | It is right on fewer than 15 of the 71 remaining starts > 1 s |
| 3 | **Sylla-600M v1** | (c) word ends, (b) | Trained to hold each letter while it is sung. *Independent* test: clearly better than MMS_FA on line starts | Its ends, taken where starts agree, leave more than 372 words to fix (HyperSync's ends without review) |
| 4 | FuseAlign v2 | (c) ends only, given our starts as anchors | Very precise ends on speech, French measured, Apache-2.0 | Same test as Sylla. Speech only: held notes are the risk |

Watch, do not run yet: **Affogato** (MIT, 87M parameters, claims 96.30% on JamendoLyrics). No code, language list or training
description, so its phoneme input would have to be guessed.

### Order of work, cheapest first

1. **Echora on the full mix**, scored raw. This checks our setup: expect about 188 starts off by > 0.3 s. Over 220 means the setup
   is wrong (check language and flags). If it cannot get under 256, drop it as a placer.
2. **Echora on Kim vocals.** The card gives no figures for a separated track, only that the Echora app uses one with the same settings.
   Keep the better input.
3. **Free questions on the saved results, before paying for any review:**
   - Of the current best's 71 starts > 1 s, how many does Echora place within 0.3 s? Fewer than 15: not worth a review run.
   - Where MMS_FA and HyperSync disagree, how often does Echora side with the right one?
   - Ends: replace HyperSync's by Echora's where starts agree within 0.3 s. Beat **372**, or keep HyperSync's ends. Score `end_ms` and `acoustic_end_ms`.
4. **Review runs, only if step 3 passes:** (i) Echora instead of HyperSync as second aligner; (ii) both shown, HyperSync's ends;
   (iii) Echora places, HyperSync's ends, MMS_FA shown. Keep a variant only if it has **under 280 words to fix and no more than 71 starts
   > 1 s**. Two earlier runs of one setup gave 89 and 92, so small gains are noise. omniASR as a third opinion gave 289 and 79:
   fewer fixes, more big mistakes. That is the failure to look for.
5. Then Huang (step 3 only), then Sylla (ends only).

The thresholds are my proposals, not from the literature.

### Cheap French check

- **Data:** [JamendoLyrics MultiLang](https://huggingface.co/datasets/jamendolyrics/jamendolyrics), French subset: 19 songs, audio included,
  `annotations/words/*.csv` with `word_start,word_end`. Annotations MIT; each song has its own Creative Commons licence.
- **Do:** separate with Kim, run MMS_FA (the app's), HyperSync and Echora with `--lang fr`, score starts and ends without review. No
  hand-timing needed. This also tests the HyperSync feature already in the app, never measured in French.
- **Smaller still:** 5 songs first: Une Vie De Roi, Confession (hip-hop), Mère nature, l'abandon, Libre.
- **Expect (authors' own, full mix, starts within 0.3 s):** Echora 700M 96.5%, HyperSync 92.7%. Huang gives only a mean error: 0.15 s averaged
  over songs; HyperSync's 0.259 s is averaged over words, so those two do not compare.
- **Then by ear:** "mais" (0:47) and "l'bonheur" in Toi et Moi, and Je sais at 1:05 and 2:30. An aligner late on "mais" fails the user's own test.
- **Limit:** both HyperSync and Echora report on these songs and may have been tuned on them. MMS_FA was not.
- **A second English set:** [JamendoLyrics++](https://github.com/tikick/JamendoLyricspp), 80 more songs with word starts and ends. Less used by
  these authors, so a better test of tuning (Sylla's authors do report on it).

## Run recipes for the top 3

All files below answered a download request on 2026-12-28; the weights themselves were not downloaded.

### 1. Echora Kara 700M MuQ

**Files**
- [`hcxlabs/echora-kara-700m-muq`](https://huggingface.co/hcxlabs/echora-kara-700m-muq), revision `7c0cda1`: `model.safetensors`, 1,444,645,928 bytes, plus small JSON files.
- [`OpenMuQ/MuQ-large-msd-iter`](https://huggingface.co/OpenMuQ/MuQ-large-msd-iter), revision `0562a57`: `model.safetensors`, 1,333,825,096 bytes. **Required**, fetched on first use. The repo
  also has a 1.33 GB `pytorch_model.bin` duplicate.
- Code: [hcx-labs/echora-kara](https://github.com/hcx-labs/echora-kara), commit `36924a8` (2026-11-23), needed for the 700M model.

**Install** ([pyproject](https://github.com/hcx-labs/echora-kara/blob/main/pyproject.toml)): Python >= 3.12; pinned `torch==2.13.0` (CUDA 13), `torchaudio==2.11.0`, `numpy==2.5.2`,
`transformers>=5.15.1,<5.17`, `muq==0.1.0`. System: ffmpeg and espeak-ng **1.51 or 1.52** (this machine has 1.52.0). Use its own environment.

```sh
git clone https://github.com/hcx-labs/echora-kara && cd echora-kara && git checkout 36924a8
uv venv -p 3.12 && . .venv/bin/activate && uv pip install -e ".[fusion]"
sh scripts/fetch_resources.sh                      # CMUdict, Japanese dictionaries, language identification
export ECHORA_KARA_LID_MODEL=$PWD/resources/lid.176.ftz
hf download hcxlabs/echora-kara-700m-muq --local-dir models/echora-kara-700m-muq

# one absolute folder per song, with i.txt = one sung line per line
ECHORA_KARA_TEXT_BONUS=0.4 ECHORA_KARA_IN_LINE_GAP_COST=0.2 \
echora-kara-align --path_io /abs/work/song --input_audio /abs/song.flac --input_text i.txt \
  --model yohane --hf_model_path $PWD/models/echora-kara-700m-muq --fusion on --label_rules v3-sung --lang en \
  --head_correct 0 --tail_correct 0 --timing_offset_ms 0 \
  --min_token_ms 100 --min_letter_ms 40 --duration_pace_ratio 0.9 --vocal_activity_weight 2.0 \
  --exact_frame_clock --blank_free_tokens --background_decoding --inline_backing
```

The flags are the card's; the `.[fusion]` install is from the repo README. For many songs, `python -m echora_kara.inference.worker` keeps the models
loaded: one JSON line `{"argv": [...]}` per song.

**Input:** whole song, any sample rate ffmpeg or libsndfile reads (made mono, 16 kHz; MuQ 24 kHz). It works in 45 s chunks, then makes one pass over the song. Lyrics are plain text; it
spells numbers and French words by sound itself.

**Output:** `o.alignment.json`: `alignment.lines[].tokens[]` with `text`, `start_ms`, `end_ms`, `acoustic_start_ms`, `acoustic_end_ms`, `ctc_score`. 20 ms steps.

**Fitting it to `karaoke/hypersync.py`:** a script like `scripts/hypersync_align.py` that prints each token as a "word" with `text`, `start`, `end` in seconds. `_match` already
joins words by their letters. Small job (inferred, not tried).

**GPU memory:** not stated; about 694M parameters run. CPU works, "slowly".

**Pitfalls**
- `--fusion on` is required: without it the program refuses this checkpoint.
- `--path_io` must be absolute; a relative path is read from the package's own folder.
- Give `--lang`. With `auto`, "Latin words are spelled letter by letter", which the model follows poorly.
- Omit `--label_rules v3-sung` and it uses other rules (`v1`), giving poor results without an error.
- Tokens are **syllables**, not words. Group them.
- `(bracketed)` text is treated as backing vocals and may overlap the lead. Decide whether the app's lyrics should keep their brackets.
- A line with nothing it can pronounce raises an error for the whole song.
- `end_ms` stretches a word by up to 0.2 s over a following gap in the line, and a line's last word by up to 1.2 s while it is still heard. `acoustic_end_ms` skips the first.
- `ctc_score`: range not checked. Do not tell the review it is 0 to 1 (the HyperSync bug).
- The card's figures come from the Echora app, which has one correction not in this code, worth "about 3 ms on the mean".

**If MuQ will not install:** [Echora Kara 300M](https://huggingface.co/hcxlabs/echora-kara-300m) (1,415,269,412 bytes, same command without `--fusion on`): English 95.9%
within 0.3 s, 3.1% off > 0.5 s; French 94.7%, 4.1%.

### 2. Huang multilingual

**Files:** everything is in [jhuang448/LyricsAlignment-Multilingual](https://github.com/jhuang448/LyricsAlignment-Multilingual) (commit `ca1a392`, 2025-10-18): `checkpoints/checkpoint_Baseline`, 57,491,286 bytes.

**Install:** Python 3.9, `requirements.txt` (`torch==2.1.2`, `torchaudio==2.1.2`, `numpy==1.19.5`, `librosa==0.8.1`, `pandas==1.1.5`), plus phonemizer and espeak-ng.

```sh
python phonemize.py      # first put your songs in its lang_dict, e.g. {"song": "French"}
python eval.py --sepa_dir=VOCALS/ --annot_dir=ANNOT/ --load_model=./checkpoints/checkpoint_Baseline \
  --pred_dir=PRED/ --model=baseline --cuda --ext .wav
```

**Input:** separated vocals, whole song; `song.words.txt`, one word per line. The code resamples to 16 kHz then 22.05 kHz itself.
**Output:** `PRED/song_align.csv`, `start,end,[phonemes]` in seconds, one row per word, in order. Steps of 34.8 ms.
**GPU memory:** not stated. The older MTL+BDR model took 65.5 s a song on an 8 GB RTX 2070 SUPER ([*independent*](https://github.com/zbynekdrlik/songplayer/blob/main/eval/lyrics/reports/CHAMPION.md)).

**Pitfalls** (from the code)
- `phonemize.py` has its folder and song list written in; edit both.
- Row text is phonemes, so match rows to words by order. A word that is only punctuation could break this.
- **The last word of a song lasts until the end of the audio.** Ignore that end.
- Songs with an existing output file are skipped. Tiny random noise is added: fix the numpy seed.
- The alignment is a plain Python loop, so slow on long songs.

### 3. Sylla-600M v1

**Files:** [`radiant-lyrics/sylla-600m-v1`](https://huggingface.co/radiant-lyrics/sylla-600m-v1), revision `0a228ac`: `model.safetensors`, 2,325,850,852 bytes; `bg_head.safetensors` 3.8 MB (backing vocals, optional).

**Install:** `transformers` and `torch`; loads as `Wav2Vec2BertForCTC`. No versions stated. **The authors' aligner ("Lockstep", in "Radiant-AI-CTC") was not found in public.**
We must write the alignment step: a CTC Viterbi pass over the letters of the known lyrics.

**Input:** 16 kHz mono. Windows of at most 30 s with 2 s of context each side, as the [base model's card](https://huggingface.co/mrfakename/w2v-bert-2.0-music-lyrics-ctc) says. Lyrics
lowercase, no punctuation, accents kept, `|` between words and at both ends.
**Output:** 20 ms frames, 921 symbols. A word's end is its last letter's last frame.

**Pitfalls**
- It holds letters, so the usual reading of CTC spikes does not apply; do not add our "last letter + 0.2 s".
- An [*independent* test](https://github.com/belambert/lyrics-aligner) gained slightly from an optional "skip" symbol between words at cost 1.
- Plain Viterbi will not reproduce the authors' 95.9% exactly.
- 5 minutes for 55 songs on an M4 Pro laptop (same test). GPU memory not stated.
- Weights are GPL-3.0: fine to run here, a condition if we ever ship them.

## Comparison

Roles: **a** places words, **b** flags bad starts, **c** gives ends. Scores on different data are not comparable: only rows marked **J** share JamendoLyrics, and even
there averaging differs.

| Model | Trained on | French | Licence, weights / code | Real ends? Step | Published accuracy | a / b / c |
|---|---|---|---|---|---|---|
| **Echora Kara 700M** | Songs, full mix | Stated, scored | CC BY-NC 4.0 / AGPL-3.0 | Partly; 20 ms | **J** starts < 0.3 s: EN 96.7%, FR 96.5% | yes / **yes** / test |
| **Huang multilingual** | Songs (DALI), separated | Stated, scored | MIT repo | Next space heard; 35 ms | **J** EN 95%, 0.21 s; FR 0.15 s mean | no / **yes** / no |
| **Sylla-600M** | Songs | Stated by its benchmark | GPL-3.0 / aligner not found | **Yes**, letters held; 20 ms | **J** 4 languages: 95.9%, 0.22 s | maybe / yes / **test** |
| **FuseAlign v2** | Speech | Scored on French speech | Apache-2.0 both | **Yes**; 1 ms | Speech: TIMIT 7.45% of words off > 50 ms | no / no / **test** |
| Affogato | Not stated | Not stated | MIT / no code | Not stated; 20 ms | **J** 96.30%, median 28 ms, mean 132 ms | later |
| Tune Studio | Songs (669 charts) | No (scored EN, DE) | CC BY-NC 4.0 | Syllable starts only; 20 ms | Own charts: syllable F1 0.875 at 100 ms | no / maybe / no |
| Song-MMS v4 | Singing (3 languages) | No | CC BY-NC-SA 4.0 | **Yes**, end detector; 20 ms | Clips: EN ends 53 ms mean | no / no / maybe EN |
| Huang MTL+BDR | Songs (DALI) | No | MIT repo | As its successor | **J** EN 94%, 0.23 s | replaced by successor |
| Nyra | Speech | Stated, not scored | Non-commercial / MIT | **Yes**; 10 ms | Speech: Buckeye 18.4 ms mean | no / no / weak |
| Qwen3 ForcedAligner | Speech | Stated, scored | Apache-2.0 | **Yes**; 80 ms | Speech: FR 41.7 ms | no / no / no |
| 13fragments XLS-R | Speech, 10 languages | **Not trained**; inferred | Apache-2.0 | CTC spikes; 20 ms | Speech: 27 ms median | no / no / no |
| Echora MMS (v8) | Songs, separated | No | "Personal, non-commercial" | CTC; 20 ms | None usable | replaced by Kara |
| TIFA 1.0 | Singing and speech | No | CC BY-NC-SA 4.0 / MIT | **Yes** | HyperSync's: 0.214 s by line, 14.4 s whole song | no / no / no |
| SingAlign | Singing | No | CC BY-NC-SA 4.0 / not found | **Yes**, phonemes | 4 held-out singers, clips | no / no / no |
| schufo | Songs (MUSDB18) | No | MIT repo | Starts only | *Independent*, arias: 30% < 0.3 s | no / no / no |
| Millefeuille (SOFA) | 17 h of **French singing** | **Yes, only** | Non-commercial / MIT | **Yes**, phonemes | None | no / no / maybe FR |

## Per model

### Echora Kara 700M MuQ (new)

- [Card](https://huggingface.co/hcxlabs/echora-kara-700m-muq), [code](https://github.com/hcx-labs/echora-kara). Last activity 2026-11-23. By the maker of the "Echora MMS" on the first list; the Echora app now uses this one.
- **Built from** omniASR 300M (Apache-2.0), tuned on songs, plus MuQ, a music model (CC BY-NC 4.0, hence non-commercial). omniASR alone was tried here and beat MMS_FA on its own.
- **Published, full mix, word starts, 79 songs:**

  | | Median | Mean | < 0.3 s | > 0.5 s |
  |---|---|---|---|---|
  | English | 35.4 ms | 138.8 ms | 96.7% | 2.5% |
  | French | 50.7 ms | 106.5 ms | 96.5% | 2.1% |
  | All four languages | 36.9 ms | 98.4 ms | 97.6% | 1.6% |

- **Ends:** no figure. The decoder lets a held note stay on its word, and the training used timed spans, so ends are more than CTC spikes. Quality unknown.
- **Contamination:** checkpoint and text weight chosen with this benchmark in view (card). Its test songs are held out by artist; whether JamendoLyrics songs were removed from training is **not
  stated**. Folder names in its [training script](https://github.com/hcx-labs/echora-kara/blob/main/scripts/train_700m_muq.sh) suggest Apple Music lyrics (inferred).
- **Weak spots it admits:** French is its weakest language; quick words after a held note squeezed late; loud backing over a quiet lead can pull the lead seconds late; "oh" and "ah" lines.
- **For us:** the last two are where the app also loses its place, so it may share those mistakes. Step 3 of the plan answers that.

### Huang multilingual (new) and Huang MTL+BDR

- The [MTL+BDR README](https://github.com/jhuang448/LyricsAlignment-MTL) itself says to prefer the multilingual model "as it performs better".
- **MTL+BDR:** 0.23 s mean, 94% within 0.3 s on Jamendo English ([paper](https://arxiv.org/abs/2202.01646), Table 4), as believed. Its boundary step changes nothing for words there: MTL alone scores the same.
- **Multilingual:** trained on DALI v2 in English, French, Spanish, German and Italian. Jamendo English 0.21 s, 95%; mean error EN 0.21, ES 0.14, DE 0.08, **FR 0.15 s**; overall 0.15 s, 96%
  ([ISMIR 2025 demo](https://ismir2025program.ismir.net/lbd_412.html), Tables 1 and 2).
- **Warning from the authors:** on 45 other songs with Demucs vocals it falls to 0.74 s and 92%; they say it struggles "to generalize to unseen songs". Hence third opinion, not placer.
- *Independent*: one [karaoke project](https://github.com/zbynekdrlik/songplayer/blob/main/eval/lyrics/reports/2026-11-21-review.md) found MTL+BDR, Sylla and Sylla's base model level on line starts (32.0, 31.7, 32.3%), and says its own reference is too noisy to rank them.
- Overlap of DALI with our 20 songs: not stated.

### Sylla-600M v1 (new)

- [Card](https://huggingface.co/radiant-lyrics/sylla-600m-v1), 2026-10-16. Built on a [lyrics model](https://huggingface.co/mrfakename/w2v-bert-2.0-music-lyrics-ctc) (MIT) whose card says its own word ends "are not reliable"; Sylla was retrained so that
  "syllable ends come straight from the CTC path". No end figure is published.
- **Published:** 95.9% within 0.3 s and 0.22 s mean on all 79 songs; 95.7% and 0.39 s on the 80 songs of JamendoLyrics++. No split by language.
- ***Independent*, against MMS_FA**, 55 recordings, **line** starts ([belambert](https://github.com/belambert/lyrics-aligner)), Demucs vocals: within 0.5 s 89.6% against 80.8%; within 1 s 94.9% against 88.0%. The only outside evidence found that a
  singing-trained model beats MMS_FA. That project's plain MMS_FA is not our tuned version.
- Training songs are commercial recordings; overlap with Jamendo not stated.

### FuseAlign v2

- [Card](https://huggingface.co/Zyphra/zyphra-fusealign-v2) and [code](https://github.com/Zyphra/fusealign-multilingual), 2026-12-18. Apache-2.0 throughout. One 1.34 GB file. **It now has its own package**: `pip install git+...`, `load_aligner()`.
- **French:** trained on 73 languages; scored on French read speech: 7.24% of words off by > 50 ms, against 12.35% for Qwen3. That reference is another aligner's output, not hand timing.
- **Ends:** a real start and end per word, 1 ms steps, and a probability that the word is there at all.
- **Whole songs:** over 30 s it needs approximate word times. By default it runs Whisper; we can give it our own (`asr_words`), which suits an ends-only role.
- **Risk:** no singing in its data or tests. Each word is placed on its own, with no order repair. Ignore words marked `placed=False`: their times are evenly spaced filler.

### Nyra

- [Card](https://huggingface.co/nyralabs/nyra_forced_aligner_multilingual), 2026-12-14; [paper](https://arxiv.org/abs/2610.22583). Code MIT; model **and its timings** under a non-commercial research licence.
- French is supported (5 MB file); "accuracy is reported for English only". Whole recordings work in one call. Easy install: `pip install nyra-forced-aligner`.
- Best on conversational speech among those it compares: 18.4 ms mean on Buckeye, against 52.7 ms for MMS_FA. FuseAlign v2 reports 18.8 ms with the same scorer.
- Commits to one path through the whole recording with speech sound models: long held vowels are the risk (inferred). FuseAlign is the better first pick for ends.

### Qwen3 ForcedAligner

- [Card](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B), Apache-2.0, 5 minutes at most, 80 ms steps. French 41.7 ms mean on speech ([paper](https://arxiv.org/abs/2601.18220)).
- 0.521 s on songs, line by line, by [HyperSync's authors](https://github.com/HyperAGILab/HyperSync), a competitor. HyperSync reuses part of a Qwen3 speech model, so it would not be a very independent opinion. Drop.
- [Qwen3-ForcedAligner-Ultra](https://huggingface.co/17slever17/Qwen3-ForcedAligner-Ultra) and [Nemotron Ultra V2](https://huggingface.co/17slever17/Nemotron-3.5-ForcedAligner-Ultra-V2) refine to 10 ms and list French; speech only.

### 13fragments XLS-R

- [Card](https://huggingface.co/13fragments/xls-r-300m-forced-aligner), 2026-11-24, Apache-2.0. Trained on 94 hours of read speech in 10 languages; **French is not one**.
- Its card says FuseAlign is more accurate in all 25 test languages. omniASR's card puts it level with omniASR (23 against 24 ms), which was tried here. Nothing to gain. Drop.

### Echora MMS

- [Card](https://huggingface.co/hcX02/echora-mms-300m-multilingual-lyrics-forced-aligner), v8, 2026-10-12. No French, no usable score. Replaced by Echora Kara. Drop.

### TIFA

- [Code](https://github.com/openvpi/TIFA) MIT; [weights](https://github.com/openvpi/TIFA/releases/tag/v1.0.0) CC BY-NC-SA 4.0. Mandarin, English, Japanese, Cantonese. The authors give "~1 minute" as its limit, so failing on whole songs is by design.
- Could only refine English ends, line by line. HyperSync's authors measured its ends as worse than theirs (0.233 against 0.209 s). Drop.

### SingAlign

- [Card](https://huggingface.co/pymaster/SingAlign), CC BY-NC-SA 4.0. Its code repository answered "not found" today, so it cannot be run as documented. Drop.

### schufo lyrics-aligner

- [Code](https://github.com/schufo/lyrics-aligner), MIT, last change 2023. Trained on MUSDB18, 39 English phonemes, starts only.
- *Independent*, Italian arias: 30% within 0.3 s, against 55.4% for MMS_FA ([LREC 2026](https://www.lsv.uni-saarland.de/wp-content/uploads/2026/04/LREC_2026_Audio_Lyrics_Alignment-11.pdf)). English model on Italian, so harsh, but nothing suggests it would help. Drop.

### Others found in the wider search

| Found | Verdict |
|---|---|
| [Affogato](https://huggingface.co/neulus/affogato) (2026-12-20, MIT, 353 MB ONNX) | Best claimed median (28.4 ms). Which languages, how it was trained and how to turn text into its 122 phonemes: not stated. Ask the author or wait |
| [Millefeuille b001](https://github.com/imsupposedto/SOFA-Models/releases/tag/millefeuille_b001) (2024, 377 MB) | **The only French singing aligner found.** Phoneme starts and ends, with a French dictionary, for the [SOFA](https://github.com/qiuqiao/SOFA) labelling tool. No accuracy given; made for short clips of clean voice (inferred). Try for French ends only if the French check shows ends are the problem |
| [Song-MMS-Aligner](https://huggingface.co/xin33468/song-mms-aligner) (2026-12-14, 1.26 GB) | MMS_FA tuned on singing with a separate **word-end detector**. English word ends 53 ms mean on clean studio clips. No French. Next in line for English ends |
| [Tune Studio aligner](https://huggingface.co/tuneperfect/tunestudio-aligner) (2026-12-27) | MMS tuned on 669 songs plus a syllable-start detector. Starts only |
| [Base model of Sylla](https://huggingface.co/mrfakename/w2v-bert-2.0-music-lyrics-ctc) (MIT) | 91.0% within 0.3 s, 0.94 s mean on JamendoLyrics, by Sylla's authors. Weaker; ends not reliable |
| [Kugiri](https://huggingface.co/boonyakorn-tan/kugiri) | A second pass that corrects starts and line ends, the idea we want, but Japanese only |
| HubertFA, [Silasimo's SOFA and HubertFA models](https://huggingface.co/Silasimo/HubertFA-GTSinger) | English only as published, phoneme labelling of clips |
| [STARS](https://arxiv.org/abs/2507.06670) | Its results are on Chinese data; other languages are named as future work |
| [Cohere Transcribe 2](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) (Apache-2.0, French) | Forced alignment at 10 ms on speech; less precise there than FuseAlign and Nyra |
| [french_mfa](https://huggingface.co/MontrealCorpusTools/french_mfa) | French **speech**, Montreal Forced Aligner |
| [ETH](https://github.com/tikick/LyricsAlignment) (2024) | Small checkpoints are public after all. English, 0.20 s and 94%; no licence stated. Behind the shortlist |
| [vey-lrc](https://github.com/veyhq/vey-lrc-bot) | Predicts starts and ends at 10 ms, but no weights are published |
| Sonata Verse, Phonsa, wellCh4n lyric-aligner | Copies MMS_FA; Chinese and Japanese only; matches lyrics to notes |
| Durand et al., AIST word-end models | Still no weights found |
| MIREX | No results page for 2024 to 2026 found |

**No separate, downloadable word-end corrector for French singing was found.**

## Corrections to the first list

- **Huang: "no French" is out of date.** True of MTL+BDR; its multilingual successor supports French, and its author recommends it.
- **Echora: the listed model is the old one.** Echora Kara has French and full published figures.
- **SingAlign was not trained on 4 singers.** It was *tested* on 4. English training: 21.4 hours from 13 singers, plus 1,845 hours with lyrics only.
- **FuseAlign: French is measured, not just probable**, and loading code now ships with it.
- **13fragments: French was not in its training.**
- **"French is not measured" need not stay so**: JamendoLyrics has a French reference with word ends.
- Confirmed: Huang's 94%; Nyra's French and licence; FuseAlign ahead of MMS_FA on speech (16 against 21 ms median, [omniASR card](https://huggingface.co/SajayR/omniasr-ctc-300m-forced-aligner)); 13fragments level with omniASR; Qwen3's 0.52 s; TIFA on
  whole songs; schufo far behind on arias.
- `research-metrics-and-hypersync.md` section 3 ("none found with evidence that it beats HyperSync on singing") no longer holds: Echora Kara publishes better starts on the same songs, by its authors.

## Open questions

1. **Echora's word ends**: nobody has published them. HyperSync may well stay the source of ends.
2. **Same mistakes?** If Echora is wrong where MMS_FA and HyperSync are wrong, it adds little, however good its average.
3. **Tuning on our songs.** HyperSync, Echora and Sylla all report on JamendoLyrics. A win on the 20 songs should be confirmed on JamendoLyrics++ or the user's own songs.
4. **Kim vocals or full mix** for Echora: trained on mixes; no figures on a separated track.
5. **Licences.** Echora, HyperSync and MMS_FA are all non-commercial. Fine for personal use. The permissive route would be omniASR with Huang (MIT) and FuseAlign.
6. Not checked: GPU memory for any of the top 3; how Echora writes back the app's odd cases ("1999", "(x2)", œ).
