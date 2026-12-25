# Marking words while listening, to check them afterwards

Status: ready-for-agent

## Problem Statement

To correct a karaoke I have to listen to the whole song and pause at every mistake, because **W** marks the
selected word, not the one being sung: I have to stop and click the word first. My marks are lost when I reload
the page, so I cannot listen at one time and fix at another. Having the AI fix marked words is not reliable
enough to leave the work to it.

## Solution

I press one key, or one button, while the song plays, and the word I just heard is **marked**. I do not stop.
Marks are kept with the karaoke. Afterwards one key takes me through the marked and flagged words in song order,
selecting each and playing its line, and I fix them myself. **Fix marked** stays for when I want the AI to try.

The two actions have visible buttons that show their keys, in the preview and in the editor.

## User Stories

Marking while listening

1. As a person checking a karaoke, I want **W** to mark the word just sung while the song plays, so that I never have to stop.
2. As a person checking a karaoke, I want my reaction time allowed for, so that the mark lands on the word I meant and not the next one.
3. As a person listening at a lower speed, I want the allowance to match the speed, so that marking is as accurate as at full speed.
4. As a person checking a karaoke, I want a press during a silence to mark the last word sung, so that a late press still counts.
5. As a person checking a karaoke, I want a press before any word is sung to do nothing, so that no unrelated word gets marked.
6. As a person checking a karaoke, I want pressing twice on the same word to leave it marked, so that a double press is harmless.
7. As a person checking a karaoke, I want to see at once which word was marked, so that I trust the press and keep listening.
8. As a person checking a karaoke, I want to mark in the preview, so that I can do it while watching the screen as a singer would.
9. As a person fixing timings, I want to mark in the editor too, so that I do not have to change views.

Marking while paused

10. As a person fixing timings, I want **W** to mark or unmark the selected word while the song is paused, so that I can correct a mistaken mark.
11. As a person fixing timings, I want Shift-click to keep marking a stretch of words, so that a bad passage is quick to mark.
12. As a person fixing timings, I want marking a pinned word to leave it pinned, so that a quick mark never changes my timing.

Keeping marks

13. As a person fixing timings, I want a mark saved as soon as I make it, without pressing Save, so that closing the page loses nothing.
14. As a person fixing timings, I want to see my marks on another device or another day, so that I can listen on my phone and fix at my desk.
15. As a person fixing timings, I want marking not to count as an unsaved change and not to render the video again, so that it costs nothing.
16. As a person fixing timings, I want to be told when a mark could not be saved, so that I do not believe it is kept.
17. As a person fixing timings, I want moving or pinning a marked word to clear its mark, so that what I have dealt with leaves the list.
18. As a person fixing timings, I want that clearing to become permanent only when I Save, so that Undo or Discard brings the mark back.
19. As a person fixing timings, I want **Align again** to keep marks, so that I still check the words whose result I have not heard.
20. As a person changing the lyrics, I want marks to stay on the words that are still there, so that an unrelated edit loses none.

Going through them

21. As a person fixing timings, I want **Enter** to take me to the next marked or flagged word in song order, so that there is one list of things to check.
22. As a person fixing timings, I want that word selected, shown and its line played, so that I hear the problem without another action.
23. As a person fixing timings, I want it to go round to the start of the song, so that I miss none.
24. As a person fixing timings, I want to see how many words are left to check, so that I know how far I am.
25. As a person watching the preview, I want **Next to check** to open the editor on the next word, so that I can start fixing at once.
26. As a person fixing timings, I want marked words to look different from flagged words, so that my complaints are not mixed with the app's doubts.

Buttons and keys

27. As a person checking a karaoke, I want a **Mark** button and a **Next to check** button, each showing its key, so that I discover the keys without opening a list.
28. As a person watching the preview, I want those buttons under the video, so that they are in reach.
29. As a person fixing timings, I want those buttons beside **Play**, so that they stay in reach wherever I have scrolled.
30. As a person on a phone, I want both buttons large and without key hints, so that I can tap them while listening.
31. As a person using the keyboard, I want both keys listed in the keyboard controls, so that the list is complete.

Fix marked

32. As a person fixing timings, I want **Fix marked** to work on the marks I made while listening, so that I can try the AI before doing it by hand.
33. As a person fixing timings, I want **Fix marked** to unpin a marked pinned word only when I run it, so that pins hold until then.
34. As a person fixing timings, I want the words the AI did not move to stay marked, so that they are still on my list.
35. As a person fixing timings, I want the words the AI moved to lose their mark once I Save, so that I can still switch a line back and keep its mark.

## Implementation Decisions

- There is one kind of mark. **Mark** replaces the **Mark wrong** button, and **Next to check** replaces **Next flagged**. Neither is duplicated.
- While the song plays, **W** and **Mark** only add a mark. While it is paused they toggle the selected word's.
- While the song plays, the word taken is the one being sung 0.5 s before the press, measured in listening time, so it is scaled by the playback speed. It is a fixed value, separate from the tap correction.
- A mark is now stored with the karaoke: an optional per-word field of the timing document, so that it follows its word through saves and lyric changes.
- Marks are written by their own server action, which changes only the marks of the stored document. It does not queue a render, and works while one runs.
- Making or removing a mark by hand is written at once. A mark cleared by moving, pinning or fixing a word is written with the next Save.
- A mark on a word that is not saved yet (added by new lyrics) is kept by the page and stored with the next Save.
- Marks never count as unsaved changes.
- Marking no longer unpins. **Fix marked** unpins the marked words it moves, and the moved words end up pinned as before.
- **Enter** and **Next to check** visit the union of marked and flagged words, starting after the selected one, and play the line as **Replay line** does.
- **W** and **Enter** also work in the preview. **Enter** there switches to the editor first.
- The "How to fix a song" help and the keyboard controls say the above.

## Testing Decisions

Tests check what a person sees or what the server answers, never the page's internal state. Two existing seams,
no new ones:

- **Browser tests of the editor and preview**, with a stubbed aligner and a stand-in AI command: which word a press marks while playing (at full and lower speed, in a silence, before the first word), pressing twice, toggling while paused, pins untouched, marks still there after a reload, clearing and getting it back with Undo and Discard, the order Enter visits words, and both buttons in both views and on a narrow screen. Prior art: the marking browser tests, several of which change with the new rules.
- **API tests**: the mark action stores and removes marks, queues no render, refuses words that do not exist, and marks survive a save, a lyrics change and Align again. Prior art: the timing and align API tests.

## Out of Scope

- Making the AI fix better, or changing the aligner.
- Pointing at low-confidence stretches.
- Buttons to mark a whole line or section.
- Notes on a mark, or different kinds of mark.
- Adjusting the 0.5 s in the settings. Change the constant if presses often land on the wrong word.
- Play and pause keys in the preview.

## Further Notes

- Earlier measurements and the reasons marking must be exact for **Fix marked** are in [the alignment fixing notes](../alignment-fixing/notes.md).
- This reverses two decisions of [the alignment fixing spec](../alignment-fixing/spec.md): that a mark is state of the page only, and that marking a pinned word unpins it.
