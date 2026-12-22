# Break bar

Status: resolved (step 1; step 2 dropped with the beat grid)

When the bar shows and ends has changed since: see [video-style](../video-style/spec.md).

This spec covers step 1, the smooth bar. Step 2 is kept under Further Notes.

## Problem Statement

During a long break the singer sees an empty screen, at most with the instrumental label. They can't tell how long is left, so they either stare at the screen waiting or get caught off guard when the lyrics return.

## Solution

A break bar: a thin rounded bar that fills gradually during a long break and is full when the next lyrics appear. The singer reads at a glance how long until the lyrics return. The lead-in and countdown then take over, so the two indicators never compete. The bar is in the video and in the preview page, and can be turned off.

## User Stories

1. As a singer, I want a bar that fills during a long break, so that I can see how long until the lyrics return.
2. As a singer, I want the bar to be full when the next lyrics appear, so that I know what a full bar means.
3. As a singer, I want the bar gone once the lyrics are up, so that I only have the lyrics and countdown to follow.
4. As a singer, I want the bar to appear shortly after the last line clears, so that it doesn't distract me while I finish singing.
5. As a singer, I want the bar to fade in and out, so that it doesn't flash onto the screen.
6. As a singer, I want a bar during a long intro, so that I know when to get ready.
7. As a singer, I want the intro bar clear of the title and artist name, so that I can read all of them.
8. As a singer, I want no bar in a short break, so that the screen doesn't flicker with a bar too brief to read.
9. As a singer, I want no bar during the outro, so that I'm not led to expect more lyrics.
10. As a singer, I want no bar inside a section, so that it never covers lyrics already on screen.
11. As a singer, I want the instrumental label to keep appearing in long breaks as it does today, so that I know no singing is expected.
12. As a video maker, I want the break bar on by default, so that I get it without configuring anything.
13. As a video maker, I want to turn the break bar off in the web form, so that I can have a cleaner screen.
14. As an API user, I want a `break_bar` field when creating a job, so that I can choose it from a script.
15. As a command-line user, I want a flag to turn the break bar off, so that I can choose it for one song.
16. As a video maker, I want the bar in my highlight colour, so that it matches the sung words.
17. As a video maker, I want the preview page to show the same bar at the same times as the video, so that I can trust the preview.
18. As a video maker, I want the preview page to hide the lyrics while the bar runs, so that it looks like the video.
19. As a video maker, I want the bar to follow my timing edits after a re-render, so that it stays correct.
20. As a video maker, I want `break_bar` remembered for a job, so that a re-render keeps my choice.

## Implementation Decisions

**Which silences get a bar**

- Only a break: the intro, or the silence between two sections. Never inside a section, even if edited timings leave a long silence there, and never over the outro.
- Only when at least 4 s of bar would be visible. Between sections this means a silence of at least 10.5 s. The countdown alone is enough for shorter ones.

**Timing**

- Between sections, the bar starts 0.3 s after the previous section's last line clears (1.5 s after the last word).
- It ends when the next section's lyrics actually appear, taken from the same line display windows the lyrics use, not recomputed from the first word. Normally that is one lead-in before singing.
- The intro bar starts with the title card (0.3 s), or at the same time when there is no title card.
- It fades in over 0.5 s. It fades out over its last 0.5 s of filling, so nothing of it remains when the lyrics appear.

**Look and placement**

- A faint track with a fill in the highlight colour, filling left to right.
- Between sections it sits in the middle of the screen, where lyrics usually are.
- In the intro it sits below the artist name when there is a title card, otherwise in the central spot.
- The video draws it with ASS vector drawings, the fill revealed by an animated clip.

**Instrumental label**

- Unchanged: its own threshold (silence over 11 s) and its own timing (2 s after the last word to 6 s before the next one). It is not tied to the bar, so it appears 0.5 s after the bar, leaves 1 s before it, and a break of 10.5 to 11 s has a bar with no label.
- There is no label in the intro.

**Preview page**

- Python computes the break bar times once, and both the subtitles and the preview page use them. The rule is not written again in JavaScript.
- The times reflect the job's current timing document each time the page is loaded.
- While a bar runs, the page hides the lyrics, and brings them back when the bar ends.
- With `break_bar` off, the preview page behaves as it does today.

**Option**

- `break_bar`, on by default, in the job options, the API form, the web upload form and the command line. Jobs saved before this option existed get the default.
- The web form must send an explicit off value: an unchecked checkbox sends nothing, which would leave the default on.
- Turning it off removes only the bar.

## Testing Decisions

Tests check what a viewer or client would see (event times, what is on screen, what the API returns), not helper functions.

Two existing seams, no new ones:

1. **Subtitle building**: timing document and style in, subtitle text out. Parse the bar events, as the countdown tests parse theirs.
   - Bars appear for a break above the threshold and for a long intro; none for a shorter break, a long silence inside a section, or the outro.
   - No bar overlaps any lyric line in time, and it ends when the next lyrics show.
   - The fill animation runs from the bar's start to its end.
   - The instrumental label's times are the same with the bar on and off.
   - With the option off, there is no bar.
2. **HTTP API**, using the test client with a stand-in pipeline, as the existing API tests do.
   - `break_bar` is accepted, stored with the job, and on by default.
   - The preview page carries the same break times as the video, and none when the option is off.

The existing test asserting there is no progress bar also forbids clips and vector drawings. It must be narrowed to say there is no full-song bar.

Visual check: frames at 25 %, 50 % and 95 % of a break, and one of a long intro with a title card.

## Out of Scope

- Splitting the bar into one segment per musical bar (step 2).
- Any change to the countdown, the lead-in, section rules or the instrumental label.
- A bar over the outro or inside a section.
- A full-song progress bar.
- Countdown, title card or lead-in in the preview page.

## Further Notes

### Step 2: one segment per musical bar

Needs the beat grid ([beat-countdown](../beat-countdown/spec.md)). Split the bar into segments, one per bar of music (4 beats). Each segment fills in time with the music, so a singer reads it as "3 bars to go". Segment boundaries come from the beat grid. With no trusted grid, it stays the smooth bar.

Test: the segment count equals the number of musical bars in the break, and boundaries fall on beats.
