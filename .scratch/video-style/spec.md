# Karaoke video style: look and cues

Status: ready-for-agent

Its layout, cues and preview parts have been replaced by [singing-display](../singing-display/spec.md) (2026-12-23).

Agreed on 2026-12-22 after comparing two videos: an earlier output of this generator (Daniel Norgren, "Whatever Turns You On"), taken as the house style, and a KaraFun video (Radiohead, "Creep"), taken for its cues. The KaraFun timings below were read off the frames (about 0.2 s precision), without listening.

## Lyrics and timing

- **Accurate text:** every sung word appears as sung, in order, repeats written out, "oh oh" included, nothing censored. Backing vocals appear only if they are in the supplied lyrics.
- **Word starts:** 95 % of words start within 0.1 s of a hand-checked timing, and none is off by more than 0.3 s without being flagged. Measured by the [timing benchmark](../timing-benchmark/spec.md).
- **Held words:** a word fills for as long as the voice holds it, with no 2 s limit (`MAX_WORD` today). It still stops at the next pause or the next word.
- **Fill:** one even fill per word, no syllable timing. Judge long words again once the limit is gone.

## Cues

Times are before the first word after the silence.

| Silence before the word | Run-up bar | Countdown | Break bar |
|---|---|---|---|
| under 1.5 s | no | no | no |
| 1.5 s or more, start of a line | yes | no | no |
| 3.5 s or more | yes | yes | no |
| a break of 5 s or more | yes | yes | yes |

- **Run-up bar:** a short bar anchored left of a line that extends towards it. It always takes 1.5 s, at the same speed, and its front edge touches the first letter exactly when that word starts. Never in the middle of a line. (Until 2026-12-23 this was a "run-up bar", a moving block: a misreading of KaraFun.)
- **Countdown:** unchanged: three dots above the start of the line, one per second, the last gone on the first word. Not synced to the beat.
- **Break bar:** fills until the **first word**, not until the lyrics appear as it does today. It applies to the intro and between sections. It stays on screen with the lyrics during the lead-in, so it must sit clear of both lines (today's position is on the lower one). Today's 4 s minimum visible time and its start delay must not remove it from a 5 s break.
- At the first word, the bar is full, the last dot goes and the run-up bar touches the letter, all at once.

## Layout

- **Pairs:** lines are shown two at a time, read top then bottom. Successive pairs alternate between the upper and lower half of the screen.
- **Early:** the next pair is fully visible at least 1 s before its first word, while the current pair may still be being sung.
- **Late:** a sung pair stays until the next one has started being sung, then fades. Four lines can be on screen for a moment. Before a break there is no next pair to wait for: it clears shortly after its last word, as today.

## Look

- Text about 15 % bigger than today (`LYRIC_SIZE` 88), with a thicker dark outline. Long lines still shrink to fit. White for unsung, amber for sung.
- The backdrop is today's default (`make_background`, the one in the Norgren video), still. The user's own image stays an option. No moving backdrop.
- A long break keeps the "instrumental" label as well as the break bar.

## Unchanged and not decided

- The preview page keeps showing the break bar at the same times as the video. Whether it also gets pairs and the run-up bar was not discussed.
- `break_bar` off still removes only the bar.
