# Beat grid and beat-synced countdown

Status: wontfix

Dropped on 2026-12-22: the countdown stays at one dot per second. See [video-style](../video-style/spec.md).

## Goal

Countdown dots that vanish on the beat of the music, the way commercial karaoke counts in, instead of once per second.

## What it looks like

- After a break, the lyrics come up as now. Then 4 dots (one bar in 4/4) sit above the start of the line and vanish one per counting unit. The last one goes exactly on the first sung word.
- The counting unit is one beat, or two beats when a beat is shorter than 0.6 s, so the dots stay readable. At the test song's ~129 bpm (a beat every 0.47 s) they fall every 0.93 s.
- When the beat can't be trusted (rubato, no percussion), fall back to one dot per second.

## Approach

Plain signal processing on the instrumental stem, with no new model or dependency. New module `karaoke/beats.py`:

1. **Onset strength:** spectral flux of the instrumental (STFT, hop 256 samples).
2. **Tempo:** autocorrelation of the onset curve with a soft prior around 120 bpm, refined with parabolic interpolation. A coarse check on the test song gave 126–132 bpm in every 20 s window (strength 0.37–0.57).
3. **Beat positions:** dynamic programming over the onset curve (Ellis 2007, "Beat tracking by dynamic programming"), about 60 lines of numpy.
4. **Confidence:** autocorrelation strength plus how regular the beats are. Below a threshold, no beat grid.

Countdown times are anchored on the first word: dots vanish at `first_word - k × unit`, each snapped to the nearest detected beat within 80 ms. A line that starts off the beat (a pickup) still ends exactly on its first word.

## Changes

- `karaoke/beats.py`: new.
- `karaoke/pipeline.py`: run beat tracking after separation; store `tempo`, `beats` and `beat_confidence` in `timing.json`.
- `karaoke/subtitles.py`: countdown uses the beat grid when present.
- `Options`, API form and CLI: `countdown` = `auto` (default) / `beats` / `seconds`, and `beats_per_bar` (default 4; 3 for waltzes).

## Tests

- Synthetic click tracks at 90, 129 and 160 bpm: tempo within 1 %, beats within 20 ms.
- Noise or silence: low confidence, so the countdown falls back to seconds.
- Countdown events fall on beats and the last one on the first word.
- By ear: render the test song and one song with a loose tempo, and listen.

## Risks

- Half or double tempo errors: the 120 bpm prior and the two-beat unit make most of these harmless.
- Meter: detecting 3/4 automatically is harder, so start with `beats_per_bar` as an option.
- Songs without a steady pulse: the confidence fallback covers them.
- If numpy tracking is too weak on real songs, try `librosa.beat` (about 100 MB of dependencies) or a neural beat tracker, only if the [benchmark](../timing-benchmark/spec.md) shows a need.
