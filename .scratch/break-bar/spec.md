# Break bar

Status: ready-for-agent

## Goal

During instrumental breaks, show at a glance how long until singing resumes: a bar that fills gradually, easier to read than the "♪ instrumental ♪" label alone.

## What it looks like

- **Where:** a thin rounded bar in the middle of the screen, where the lyrics usually are, with the existing "♪ instrumental" label above it.
- **When it shows:** just after the last line of the previous section clears.
- **Hand-off:** it is full at the exact moment the next lyrics come back on screen (5 s before singing). The bar fades out and the lyrics plus countdown take over, so the two indicators never compete.
- **Intro:** also used under the title card during a long intro. Not used for the outro.
- **Short breaks:** none when there would be less than 4 s of visible bar; the countdown alone is enough there.

## Step 1: smooth bar

- **Drawing:** ASS vector drawings (`\p1`): a faint track and a highlight-coloured fill, revealed left to right with an animated `\clip` (`\t`). This is the technique of the removed full-song progress bar, limited to each break. Fade in and out 0.5 s.
- **Timing:** start = previous section's last line hide time + 0.3 s; end = the next section's show time (first word − `LEAD_IN`).
- **Preview page:** the same bar in `/jobs/{id}/player` (`karaoke/web.py`), so the preview matches the video.
- **Option:** `break_bar` (default on) in `Options`, the API form and the CLI.

## Step 2: one segment per musical bar

Needs the beat grid ([beat-countdown](../beat-countdown/spec.md)). Split the bar into segments, one per bar of music (4 beats). Each segment fills in time with the music, so a singer reads it as "3 bars to go". Segment boundaries come from the beat grid. With no trusted grid, it stays the smooth bar.

## Changes

- `karaoke/subtitles.py`: build the break windows, drawings and clip animation; reuse the section logic that places the "instrumental" label.
- `karaoke/web.py`: draw the bar in the player.
- `karaoke/pipeline.py`, `karaoke/api.py`, `karaoke/cli.py`: the `break_bar` option.

## Tests

- Bars appear only for breaks above the threshold, and for a long intro.
- No bar overlaps any lyric line in time: it ends when the next lyrics show.
- The fill animation runs from the bar's start to its end.
- Step 2: the segment count equals the number of musical bars in the break, and boundaries fall on beats.
- Visual check: frames at 25 %, 50 % and 95 % of a break in the test song.
