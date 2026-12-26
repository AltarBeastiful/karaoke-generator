# Feature backlog

Checked against `main` at 00dc33d on 2026-12-25.

## To do, in suggested order

Sizes are relative (S, M, L). Items without a spec need one before they are built.

| # | Item | Size | Needs | Status |
|---|---|---|---|---|
| 6 | Duet parts in two colours | M | nothing | needs-triage |

The numbers are those of the 2026-12-25 review; 1 to 4 are done and 5 is deferred below.

## Deferred

| # | Item | Until |
|---|---|---|
| 5 | Tempo change in the sing-along player | user feedback asks for it |
| | Line times of timestamped (LRC) lyrics to guide alignment | a test shows a gain |
| | [Upload your own separated tracks](better-separation/issues/03-upload-tracks-new.md) and [replace tracks](better-separation/issues/04-replace-tracks.md) | Modal stops being enough |

## Waiting on the owner

- Real-song checks: [Align again on a badly aligned song](editor-realign/issues/09-try-on-a-badly-aligned-song.md), [long held notes](video-style/issues/01-held-words.md), marking words while listening on a phone.
- [Sing-along player](sing-along-player/spec.md) on a real phone: how the shifted audio sounds, smooth playback, lyrics in time, full screen and the screen staying on.
- [Backing vocals](backing-vocals/spec.md): deploy (the Modal function needs the new model), split a few songs and judge the sound and the time it takes there. One sample split is in `~/.cache/karaoke-bench/backing-listen/`.
- [AI review on the server](karaoke-library/issues/01-ai-review-on-server.md): the hand check is still unticked.
- High quality is now Resurrection ([why, and the word timing it cost](better-separation/spec.md)): deploy, time one song on Modal, and check word timing on a real song.
- Decide: if a Modal call fails, should the server separate with Fast instead of High quality on its own processor?

## Earlier features

| Feature | Spec | Status |
|---|---|---|
| Backing vocals apart from the lead | [backing-vocals](backing-vocals/spec.md) | resolved |
| Sing-along player and key change | [sing-along-player](sing-along-player/spec.md) | resolved |
| Break bar, smooth fill | [break-bar](break-bar/spec.md) (step 1) | resolved |
| Beat grid and beat-synced countdown | [beat-countdown](beat-countdown/spec.md) | wontfix |
| Break bar in musical bars | [break-bar](break-bar/spec.md) (step 2) | wontfix |
| Timing benchmark: runs on 20 hand-timed songs; tempo, flags and pass mark not covered | [timing-benchmark](timing-benchmark/spec.md) | ready-for-human |
| Tap-to-fix timing editor | [timing-editor](timing-editor/spec.md) | resolved |
| Video style: look and cues | [video-style](video-style/spec.md) | one real-song check left |

## Done

- Phone layout of the editor fits a wide font, and CI is green again; the browser tests run in DejaVu, as CI does (ddea176)
- Pipeline: decode, Demucs vocal separation, pause detection, forced alignment, timing rules, ASS subtitles, render (262d630)
- Outputs: 1080p/720p MP4, optional guide vocal, stems, `.ass`, `timing.json` with a review list
- Web API with upload form, job queue, stem cache, optional API key, rights confirmation
- Timing edits through `PUT /jobs/{id}/timing` that re-render without the models
- Browser preview page (read-only)
- Optional LLM review of the lyrics split and flagged timings
- CLI (`make`, `render`, `serve`, `fetch-models`), Dockerfile, CI
- Karaoke layout: progress bar removed, countdown and lead-in fixed, long lines split better (80b6f42)

## Open items without a spec

- A mistimed word can go unflagged.
- Lyrics must be in Latin script.
