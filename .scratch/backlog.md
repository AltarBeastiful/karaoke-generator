# Feature backlog

Checked against `main` at 00dc33d on 2026-12-25.

## To do, in suggested order

Sizes are relative (S, M, L). Items without a spec need one before they are built.

| # | Item | Size | Needs | Status |
|---|---|---|---|---|
| 1 | Fix the phone layout of the editor and get CI green | S | nothing | ready-for-agent |
| 2 | Sing-along player: play in the browser with a vocal volume slider | M | nothing; design with 3 | needs-triage |
| 3 | Transpose: change key in that player and in the rendered video | M | 2 | needs-triage |
| 4 | Backing vocals on or off (a model that splits lead from backing; try models first) | L | nothing | needs-triage |
| 6 | Duet parts in two colours | M | nothing | needs-triage |

The numbers are those of the 2026-12-25 review; 5 is deferred below.

- **1:** CI has failed since 96b0b45 (2026-12-24). At 71595f0, 7 browser tests of the phone layout fail, mostly with the phone sideways or small. A wider font on CI may be the cause; not reproduced.
- **2 and 3:** both change how audio is played, so design them together.

## Deferred

| # | Item | Until |
|---|---|---|
| 5 | Tempo change in the sing-along player | user feedback asks for it |
| | Line times of timestamped (LRC) lyrics to guide alignment | a test shows a gain |
| | [Upload your own separated tracks](better-separation/issues/03-upload-tracks-new.md) and [replace tracks](better-separation/issues/04-replace-tracks.md) | Modal stops being enough |

## Waiting on the owner

- [YouTube setup](youtube-upload/issues/01-google-setup.md): finish Google's branding page and publish the app, then [one Private test upload](youtube-upload/issues/03-upload-karaoke-version.md).
- Real-song checks: [Align again on a badly aligned song](editor-realign/issues/09-try-on-a-badly-aligned-song.md), [long held notes](video-style/issues/01-held-words.md), marking words while listening on a phone.
- [AI review on the server](karaoke-library/issues/01-ai-review-on-server.md): the hand check is still unticked.
- Decide: if a Modal call fails, should the server separate with Fast instead of High quality on its own processor?

## Earlier features

| Feature | Spec | Status |
|---|---|---|
| Break bar, smooth fill | [break-bar](break-bar/spec.md) (step 1) | resolved |
| Beat grid and beat-synced countdown | [beat-countdown](beat-countdown/spec.md) | wontfix |
| Break bar in musical bars | [break-bar](break-bar/spec.md) (step 2) | wontfix |
| Timing benchmark: runs on 20 hand-timed songs; tempo, flags and pass mark not covered | [timing-benchmark](timing-benchmark/spec.md) | ready-for-human |
| Tap-to-fix timing editor | [timing-editor](timing-editor/spec.md) | resolved |
| Video style: look and cues | [video-style](video-style/spec.md) | one real-song check left |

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

- A mistimed word can go unflagged.
- Lyrics must be in Latin script.
