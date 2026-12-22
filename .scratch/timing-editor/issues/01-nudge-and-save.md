# 01: Nudge a word and save

**What to build:** The preview page gets an edit mode that lists every lyric line, set apart by section. The video maker selects any word, moves it or its whole line with the arrow keys, undoes mistakes and saves. The server recalculates end times, the video re-renders, and the page says when the new one is ready. See `../spec.md`, "Timing rules applied by the server", "Editing behaviour in the page" and "Saving".

The page script currently sits inside a Python string; moving it somewhere easier to work on is a reasonable first step, as long as there is still no build step.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Edit mode can be turned on and off; the normal two-line preview is unchanged
- [ ] All lines are listed, words light up as they are sung, and flagged words stand out
- [ ] A clicked word is selected and its start time shown
- [ ] ← and → move the word by 50 ms and Shift+arrow moves the line, stopping 0.12 s from neighbours
- [ ] Undo steps back through unsaved changes
- [ ] Save is unavailable while the job renders; editing continues meanwhile
- [ ] The page shows when the new video is ready, with a link; a failed save or render says why and keeps the changes
- [ ] Leaving with unsaved changes warns first
- [ ] Editing and saving work from a link that carries the access key
- [ ] A moved start recalculates that word's end and the previous word's end, unless that end was edited; a start past the old end is accepted
- [ ] Untouched words keep their times, and nothing is recalculated if lines or words differ from the stored document
- [ ] After a save the page takes the server's ends, so a second save does not keep stale ones
- [ ] API tests cover the server rules; a Playwright test selects, nudges, undoes and saves twice, and runs in CI without being skipped
