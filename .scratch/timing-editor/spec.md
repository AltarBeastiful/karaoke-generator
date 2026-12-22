# Tap-to-fix timing editor

Status: resolved

## Problem Statement

Some words come out mistimed: the highlight starts noticeably before or after the word is sung. Some of these are flagged words, others are not flagged at all. Today the only way to fix one is to download the timing document, find the word, change a number by hand and upload it again. You cannot hear the word while doing it, and a new start that is later than the word's old end is rejected.

## Solution

The preview page gets an edit mode. It lists every lyric line, plays the song with its vocals, and lets you set when a word starts by pressing a key or a button as you hear it sung. Small nudges adjust a start afterwards. Saving re-renders the video without running the models again.

It is designed for a computer with a keyboard and mouse, and is usable on a phone.

## User Stories

1. As a video maker, I want to turn on edit mode from the preview page, so that I can fix timing where I notice it.
2. As a video maker, I want to leave edit mode and get the normal two-line preview back, so that I can watch the result as a singer would.
3. As a video maker, I want to see all lyric lines, set apart by section, so that I can reach any word.
4. As a video maker, I want the list to scroll with the song, so that the line being sung stays in view.
5. As a video maker, I want words to light up in the list as they are sung, so that I can spot a mistimed one.
6. As a video maker, I want flagged words to stand out, so that I know which ones to check.
7. As a video maker, I want to select any word by clicking it, flagged or not, so that I can fix an error the pipeline missed.
8. As a video maker, I want to see the selected word and its start time, so that I know what a tap or nudge will change.
9. As a video maker, I want to play from just before the selected word's line, so that I can hear it in context.
10. As a video maker, I want to hear the vocals while editing, so that I can tell when the word is sung.
11. As a video maker, I want to switch to the instrumental only, so that I can check how it will feel to sing along.
12. As a video maker, I want to play at half or three-quarter speed without the pitch changing, so that I can tap fast phrases.
13. As a video maker, I want to press Space when the selected word is sung, so that its start is set at that moment.
14. As a video maker, I want the selection to move to the next word after a tap while the song keeps playing, so that I can tap a whole phrase in one pass.
15. As a video maker, I want each tap moved slightly earlier, so that my reaction time does not make every word late.
16. As a video maker, I want to change that correction and have the browser remember it, so that it matches how I tap.
17. As a video maker, I want to move a word earlier or later by 50 ms with the arrow keys, so that I can fine-tune it.
18. As a video maker, I want to move a whole line with Shift and the arrow keys, so that I can fix a line that is early or late as a block.
19. As a video maker, I want the line to replay from 1 s before it after a nudge, so that I hear the result straight away.
20. As a video maker, I want a nudge to stop at the neighbouring words, so that I cannot reorder words by accident.
21. As a video maker, I want a tap beyond a neighbouring word to be accepted and to push the other words out of the way, so that I can tap through a stretch that is badly off.
22. As a video maker, I want pushed words to be flagged, so that I know their new times still need to be tapped.
23. As a video maker, I want retiming a flagged word to clear its flag, so that the list of things to check shrinks.
24. As a video maker, I want to mark a flagged word as right without moving it, so that it stops asking for my attention.
25. As a video maker, I want a word I have checked to stay unflagged after saving, even if it is a long one, so that I do not check it twice.
26. As a video maker, I want to press Enter to jump to the next flagged word, so that I can work through them quickly.
27. As a video maker, I want to be told when no flagged words are left, so that I know I am done.
28. As a video maker, I want to undo my changes one at a time, so that a wrong tap costs nothing.
29. As a video maker, I want an explicit Save button, so that nothing is re-rendered until I am ready.
30. As a video maker, I want to be warned before leaving with unsaved changes, so that I do not lose work.
31. As a video maker, I want to keep editing while the video re-renders, so that I do not wait about a minute after each save.
32. As a video maker, I want to see when the new video is ready and get a link to it, so that I can download it.
33. As a video maker, I want a failed save or render to say why and keep my changes, so that I can try again.
34. As a video maker, I want words I did not touch to keep their timing, so that fixing one word does not disturb the rest.
35. As a video maker, I want a word's highlight to stretch or shrink sensibly when its start moves, so that I never have to edit end times.
36. As a video maker on a phone, I want to tap a word to select it, so that I can fix timing without a computer.
37. As a video maker on a phone, I want large buttons for tap, earlier, later, replay, mark as right and next flagged word, so that I do not need a keyboard.
38. As a video maker on a phone, I want the edit mode to fit a narrow screen, so that I can read the lyrics without zooming.
39. As a video maker using a server with an access key, I want editing and saving to work from the same link as the preview, so that I do not enter the key again.
40. As someone who edits the timing document by hand, I want an end time I set myself to be kept, so that the editor's rules do not overwrite my work.

## Implementation Decisions

**Where it lives**

- The editor is part of the existing preview page: plain JavaScript, no build step, no new dependency at run time. The normal preview is unchanged.
- Only word starts can be edited. Text, line breaks and sections are untouched.
- No new routes. The page reads the timing document, sends the whole document back through the existing timing update, and follows the job status for the re-render.

**Timing rules applied by the server on a timing update**

- Each submitted word is compared with the stored word in the same position. If a word's start changed and its end did not, the end is recomputed with the pipeline's own end rule (next word, next pause or the longest highlight, whichever comes first). The same applies to the end of the word before it, if that end was not edited.
- This happens before validation, so that a start moved past the old end is accepted.
- If the submitted document no longer has the same lines and words as the stored one, no ends are recomputed.
- The "compare and recompute" rule needs the client's ends to be current. After every successful save, the page therefore takes the server's ends into its own document, keeping any starts changed since the save was sent. Without this, a stale end would look like a hand edit on the next save and be kept.

**Checked words**

- A word in the timing document may carry a "checked" mark. It is set when a person retimes the word or marks it as right, and it clears the word's flags.
- A checked word is left off the review list, including for being long.
- A pushed word gets a "pushed" flag and loses its checked mark.
- The mark is optional, so existing timing documents stay valid.

**Editing behaviour in the page**

- Words stay in order and at least 0.12 s apart. A nudge stops at that distance from a neighbour; if two words are already closer, a nudge does not bring them closer still.
- A tap may go past neighbours in either direction. They are moved just far enough to keep the order and the minimum distance, and are flagged as pushed. No word goes before the start or past the end of the song.
- A line nudge moves every word of the line by the same amount and stops at the neighbouring lines' words.
- The reaction correction defaults to 0.1 s of the listener's time, so it shrinks with playback speed (0.05 s of song at half speed). The value is kept in the browser.
- A tap moves the selection to the next word and does not replay. A nudge replays the line from 1 s before it.
- Space and Enter keep these meanings in edit mode whichever control has focus.

**Sound**

- Edit mode plays the vocal and instrumental stems together by default, with a switch to instrumental only. The page plays them as one track mixed by the server (two players cannot be kept in step: it stutters), and slowing down must keep the pitch.

**Saving**

- Save is manual. It is unavailable while the job is rendering, and available again when that finishes; editing continues meanwhile.
- Undo covers unsaved changes. There are no automatic drafts.

## Testing Decisions

Good tests here check what a person or an API client can observe: what is stored after a timing update, and what the page sends after a sequence of keys or button presses. They do not check how the page script is organised.

Two seams:

1. **The HTTP API**, using the existing test client with the model steps replaced by stubs. It covers: a moved start recomputes that word's end and the previous one; a start moved past the old end is accepted; untouched words keep their times; an end edited by hand is kept; a checked word stays off the review list, long or not; a pushed word appears on it. Prior art: the existing tests for timing updates and the preview page. Timing document validation already has unit tests to extend if a case is awkward to reach through the API.
2. **The page in a real browser**, with Playwright, against a running app with a fixed timing document and no models. It covers: enter edit mode, select a word, nudge it, tap, mark a flagged word as right, jump to the next one, undo, save twice in a row (so the stale-end case is exercised), and check the document the server ends up with. It also checks that the on-screen buttons work at a phone-sized viewport.

The browser test runs in CI, which needs Playwright and a browser installed. It may be skipped on a developer machine without them, but must not be skipped in CI.

## Out of Scope

- Editing lyric text, splitting or joining lines, or changing sections.
- Editing word ends in the page.
- Phone-only features such as swipe gestures.
- Automatic drafts, and editing the same job from two places at once.
- Changing how the command-line re-render treats a hand-edited timing document.
- Finding more mistimed words automatically.
- Recording who changed which word in the change log; a save is logged as one user edit, as today.

## Further Notes

- The 0.1 s reaction correction is a guess, to be tuned by using the editor.
- The stems are uncompressed audio, so loading both on a phone over a mobile connection may be slow. This was not measured.
