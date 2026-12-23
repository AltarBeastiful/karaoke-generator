# Singing display: centred lines, sliding run-up bar, visible word lengths

Status: ready-for-agent

Agreed on 2026-12-23 after watching the video of "In This River" next to the KaraFun "Creep" video. It replaces the layout, cues and preview parts of the [video style spec](../video-style/spec.md); what is not mentioned here still holds. See [ADR 0002](../../docs/adr/0002-showing-the-singer-when-and-where.md).

## Problem Statement

The singer's eyes travel between lines near the top and bottom of the screen, and four lines are on screen almost all the time. Countdown dots repeat what the run-up bar already says. The run-up bar grows and then vanishes at once, which is less smooth than KaraFun's. During a long break the lyrics are up together with the break bar, so the break does not read as one. In the preview and the timing editor, words light up all at once, so a word that fills for too long or too short cannot be seen, and if it could be, its end could not be changed.

## Solution

Lines sit in one block around the middle of the screen, and the next pair comes only shortly before it is needed. The run-up bar slides to the line and shrinks into its first letter. The countdown is gone. A break of 7 s or more shows the break bar alone, then the lyrics. The preview page looks and moves like the video, words fill progressively there and in the edit list, and the editor can change where a word ends.

## User Stories

1. As a singer, I want the lyrics in one block around the middle of the screen, so that my eyes don't travel between the top and bottom edges.
2. As a singer, I want pairs to alternate between the upper and lower half of that block, so that I know where to look next.
3. As a singer, I want a pair never to move once shown, so that I don't lose my place.
4. As a singer, I want the next pair to appear only shortly before I need it, so that I usually read just two lines.
5. As a singer, I want the next pair fully visible 1.5 s before its first word, so that I can read ahead when the singing is continuous.
6. As a singer, I want a sung pair to leave just after the next one starts, so that nothing disappears while I still need it.
7. As a singer, I want no two lines ever in the same position, so that text never overlaps.
8. As a singer, I want a short bar to slide towards a line after a silence, so that I know when to come in.
9. As a singer, I want the bar to touch the first letter exactly as the word starts, so that the cue is precise.
10. As a singer, I want the bar to shrink into the letter after touching it, so that it leaves without a jolt.
11. As a singer, I want no countdown dots or numbers, so that there is one cue on the line.
12. As a singer, I want a long break to show the break bar with no lyrics, so that I can tell it is a break.
13. As a singer, I want the break bar full as the lyrics come back, so that I know what a full bar means.
14. As a singer, I want the lyrics back 2 s before the first word after a break, so that I have time to read and to follow the run-up bar.
15. As a singer, I want no break bar for a break under 7 s, so that a bar never flashes by.
16. As a singer, I want the "instrumental" label to stay in long breaks, so that I know no singing is expected.
17. As a video maker, I want the break bar rules to apply to a long intro too, so that the start of the song behaves the same.
18. As a video maker, with the break bar turned off, I want lyrics around breaks to be timed as today, so that the screen is not left empty.
19. As a video maker, I want the preview to place lines where the video does, so that I can trust it.
20. As a video maker, I want the preview to show the run-up bar, so that I can check the cue without rendering.
21. As a video maker, I want words to fill progressively in the preview, so that I can see how long each one fills.
22. As a video maker, I want words in the edit list to fill progressively too, so that I can check lengths where I fix timings.
23. As a video maker, I want the fill to follow playback at ½ and ¾ speed, so that I can judge it slowly.
24. As a video maker, I want to make the selected word end later or earlier by 50 ms, so that I can fix a wrong length.
25. As a video maker, I want the line replayed after such a nudge, so that I hear the result at once.
26. As a video maker, I want an end to stop at the next word's start, so that two words never fill at once.
27. As a video maker, I want an end I set to be kept by later saves, so that my work is not undone.
28. As a video maker, I want Ctrl+Z to undo a change of end, so that editing ends works like editing starts.
29. As a video maker on a phone, I want Longer and Shorter buttons, so that I can fix lengths without a keyboard.
30. As a video maker, I want a word whose length I changed to stop being flagged, so that the review list only holds what I haven't looked at.
31. As a video maker, I want tap-to-time to keep setting starts only, so that tapping stays as quick as it is.
32. As a video maker, I want an existing karaoke to get the new look when I re-render it, so that I don't have to make it again.

## Implementation Decisions

**Positions**

- Four evenly spaced line positions, centred vertically, about 140 to 150 px apart at 1080p. A pair uses the top two or the bottom two, alternating as today. A line alone in its pair takes the top one of the two.
- After a break that has a break bar, the returning pair takes the top two positions, clear of where the bar was, and the alternation goes on from there. With the bar off, or after a shorter break, pairs alternate as before.
- The title card, "instrumental" label and break bar must stay clear of whatever is on screen with them.

**When lines show and leave**

- Within a section, the next pair is fully in 1.5 s before its first word, no longer as soon as the current pair starts. The position it takes must be free: the existing rules for fast singing still apply.
- A sung pair leaves as today: just after the next one starts, or shortly after its last word before a break.
- After a break that has a break bar, the first pair fades in 2 s before its first word. After any other break, and with the break bar off, the lead-in stays as today (up to 5 s).

**Countdown**

- Removed from the video, with its rules. The 3.5 s threshold goes with it.

**Run-up bar**

- Same trigger as today: a line that follows 1.5 s or more of silence.
- Drawn in the highlight colour, square-ended, transparent at its tail and solid at its front, with a thin dark edge. Height as today.
- Over the 1.5 s before the word, its front travels about 144 px at 1080p and ends touching the first letter. Its tail trails about 66 px behind, never behind the travel's starting point, so the bar comes out of that point. It fades in as it enters.
- From the word's start, the front stays on the letter and the tail catches up with it over about 0.8 s, fading out.
- KaraFun's figures were read off frames of its video, to about 0.05 s and a few pixels.

**Break bar**

- A break needs 7 s of silence or more (today 5 s).
- It runs alone and is full 2 s before the first word, when the lyrics start to fade in, and fades out as they do. Its start stays as today.
- Look, position, colour and the option to turn it off are unchanged. The "instrumental" label keeps its own rules.

**Preview page**

- A 16:9 picture with lines in the same four positions, the same show and hide times, the run-up bar and the break bar. As for the break bar today, Python computes these times once and hands them to the page; the rules are not written again in JavaScript. A save brings them up to date.
- Words fill left to right from their start to their end, in the preview and in the edit list. Flagged words stay outlined.
- In the edit list, unsaved edits show in the fill at once: a word's fill uses its current start and end, and never runs past the next word's start. The server's recalculated ends replace these on save, as today.

**Changing a word's end**

- `↑` makes the selected word end 50 ms later, `↓` 50 ms earlier; the line replays, as after a start nudge. Phone buttons: **Longer** and **Shorter**.
- An end stays between the word's start plus the minimum highlight (0.12 s) and the next word's start, or the end of the song for the last word.
- Changing an end marks the word as checked, and can be undone.
- A word in the timing document records that its end was set by hand. The server keeps such an end through later saves, even when this word or the next one moves. It only shortens it when the next word now starts earlier, and only pushes it along when the word's own start reaches it.
- An end changed by hand in a document sent to the API is treated the same way. Documents saved before this have no such record and behave as today.

## Testing Decisions

Tests check what a viewer or client would see (what is on screen and when, what the page shows, what the API stores), not helper functions.

Three existing seams, no new ones:

1. **Subtitle building** (timing document in, subtitle text out): positions, when each pair shows and hides, no countdown, the run-up bar's path, entry and exit, which breaks get a bar, and that no lyrics are on screen while it fills. The existing tests for slots, pairs, the run-up bar and the break bar are the model. The countdown tests are removed.
2. **The preview page in a real browser** against a running app without the models: lines in the right positions, partial fill part way through a word in the preview and the edit list, the run-up bar, no lyrics during a break bar, and the end nudges by key and by phone button.
3. **The HTTP API** for saving timing: a hand-set end survives a second save that moves the word or its neighbour.

Visual check: frames of a rendered video around a pair change, a run-up bar (entering, touching, shrinking) and a break bar handing over to the lyrics, compared with the KaraFun video.

## Out of Scope

- A countdown number on the break bar.
- Setting a word's end by holding `Space`.
- Title card and "instrumental" label in the preview page.
- A moving backdrop, KaraFun's colours, syllable-by-syllable filling.
- Fixing the mistimed "shall" near 2:00 in "In This River": the video's maker does that in the editor.
- Deploying to the server.

## Further Notes

The README describes the layout, the cues, the break bar, the preview page and the editor's keys, and changes with them.
