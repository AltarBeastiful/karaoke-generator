# Feature backlog

Checked against `main` at 80b6f42 on 2026-12-21.

## To do, in suggested order

| # | Feature | Spec | Size | Needs | Status |
|---|---|---|---|---|---|
| 1 | Break bar, smooth fill | [break-bar](break-bar/spec.md) (step 1) | 1/2 day | nothing | resolved |
| 2 | Beat grid and beat-synced countdown | [beat-countdown](beat-countdown/spec.md) | 1 day | nothing | wontfix |
| 3 | Break bar in musical bars | [break-bar](break-bar/spec.md) (step 2) | 1/2 day | 2 | wontfix |
| 4 | Timing benchmark | [timing-benchmark](timing-benchmark/spec.md) | 1/2 day + checking songs | nothing | ready-for-human |
| 5 | Tap-to-fix timing editor | [timing-editor](timing-editor/spec.md) | 1 day | nothing | resolved |
| 6 | Video style: look and cues | [video-style](video-style/spec.md) | not sized | nothing | ready-for-agent |

The smooth break bar is a quick visible win. Beats and the segmented bar were dropped on 2026-12-22. The benchmark comes before any further timing rules.

## Done

- Pipeline: decode, Demucs vocal separation, pause detection, forced alignment, timing rules, ASS subtitles, render (262d630)
- Outputs: 1080p/720p MP4, optional guide vocal, stems, `.ass`, `timing.json` with a review list
- Web API with upload form, job queue, stem cache, optional API key, rights confirmation
- Timing edits through `PUT /jobs/{id}/timing` that re-render without the models
- Browser preview page (read-only)
- Optional LLM review of the lyrics split and flagged timings
- CLI (`make`, `render`, `serve`, `fetch-models`), Dockerfile, CI
- Karaoke layout: progress bar removed, countdown and lead-in fixed, long lines split better (80b6f42)

## Open items without a spec

From the first build session; nothing since shows they were resolved.

- The LLM review has only been run with a stand-in script, never with real Claude.
- The Docker image has never been built.
- A mistimed word can go unflagged ("right" on the test song, 0.25 to 0.5 s early).
- Lyrics must be in Latin script.
