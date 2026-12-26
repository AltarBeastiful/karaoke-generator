# Editor: follow the playhead, pin changed words, keep a timing history

Status: ready-for-agent

## Problem Statement

While fixing a long song by hand:

- After I move a word's start or end, the song replays but the timeline stays on the word. That is good for listening again, but there is no obvious way to make the timeline follow the song again.
- With many unsaved changes, I cannot tell which entry of the list is the word I have selected.
- Before aligning again I want to pin everything I fixed by hand, and doing it one word at a time is too slow.
- The timeline's bar of buttons wraps onto a second line, although Play is wider than it needs to be.
- Saving overwrites the timing. What the aligner and the AI made, and what I then changed, is lost, so it cannot be used to measure or improve alignment.

## Solution

- A small **Follow** button appears on the timeline's bar when the song plays out of view. It, or **F**, takes the timeline back to the playhead and follows it again, without moving the song.
- Selecting a word with an unsaved change tints its entry in the list of unsaved changes.
- A **Pin changed** button pins at once every word I moved by hand and have not saved.
- Play is narrower, and the bar stays on one line.
- The server keeps the timing from before the first save and as it was at every save since.

## User Stories

Following:

1. As an editor, I want an edit's replay to leave the timeline on the word, as now, so that I can hear it several times and drag it again.
2. As an editor, I want a Follow button when the playing song is out of the timeline's view, so that I see that the timeline is not following and can fix it in one press.
3. As an editor, I want the button gone while the timeline follows, while the song is paused and while the playhead is in view, so that it is there only when it helps.
4. As an editor, I want Follow to leave the song where it is and keep it playing, so that I lose no place.
5. As an editor, I want F to do the same, so that my hand stays on the keyboard.
6. As an editor, I want the timeline to keep following after Follow until I scroll it or edit again, so that it behaves as when I pressed play.
7. As an editor, I want Follow to bring the line being sung into view in the lyrics too, so that both show the same place.
8. As an editor, I want the button to be a small icon in a colour of its own, so that I notice it without it taking room.
9. As an editor, I want the button to cover no word, time or control, and to move nothing when it appears, so that what I am about to click stays put.
10. As an editor, I want F in the list of keyboard controls, so that I can learn it.
11. As a screen reader user, I want the button to have a name, so that I know what it does.

Unsaved changes:

12. As an editor, I want the entry of the selected word tinted in the list of unsaved changes, so that I know what I changed about it.
13. As an editor, I want an entry of several words tinted when any of them is selected, so that a pushed word leads me to the edit that pushed it.
14. As an editor, I want the list to scroll to the tinted entry, without scrolling the page, so that I do not have to search.
15. As an editor, I want no entry tinted when the selected word is unchanged, so that the tint means something.
16. As a phone user, I want the tint there when I open the list, so that it works on both layouts.

Pin changed:

17. As an editor, I want a Pin changed button next to Pin, so that I find it where I pin.
18. As an editor, I want it to pin every word whose start or end I changed by hand and have not saved, so that aligning again keeps my work.
19. As an editor, I want it to cover drags, nudges, stretches and whole-line moves, so that every way of moving by hand counts.
20. As an editor, I want words only pushed aside to stay unpinned, so that made-up times are not held in place.
21. As an editor, I want words moved only by Align again or Fix marked, or added by new lyrics, to stay unpinned, so that I do not confirm what I have not looked at.
22. As an editor, I want a word that the aligner moved and I then moved by hand to be pinned, so that my correction holds.
23. As an editor, I want it to be one undo step, so that one Ctrl Z takes it all back.
24. As an editor, I want a pinned word to lose its mark, as with Pin, so that the two buttons agree.
25. As an editor, I want the button off, with the reason on hover, when there is nothing to pin, so that I am not left guessing.
26. As an editor, I want it off while words are being re-timed, as Pin is, so that nothing changes under a run.
27. As a phone user, I want the button reachable without adding to the buttons under my thumbs.

Bar:

28. As an editor on a laptop, I want the timeline's bar on one line, so that the timeline and lyrics keep the height.

Timing history:

29. As the owner, I want the timing as stored before my first save kept, so that the aligner's and the AI's work can be compared with mine.
30. As the owner, I want the timing kept as it is after each save, so that I can see how my fixes progressed.
31. As the owner, I want this to happen without doing anything, so that the dataset builds up as I work.
32. As the owner, I want a refused save to add nothing, so that the history holds only real timings.
33. As the owner, I want the history deleted with its karaoke, so that nothing is left behind.
34. As the owner of a karaoke saved before this existed, I want its history to start at the next save, so that it keeps working.

## Implementation Decisions

- "Following" stays what it is today: scrolling the timeline by hand and an edit's replay stop it, and pressing play starts it again. Only the new button and F are added.
- Follow is shown when the editor is open, the song plays, the timeline is not following and the playhead is outside its view. F works whenever the editor is open, shown or not.
- The button sits in the timeline's bar, in a place reserved for it so that nothing moves when it appears. It does not overlay the track. It is an icon with an accessible name, in a colour no other control uses.
- The tint is on the list entry, not on the word in the lyrics, which already has its underline for an unsaved change. With a stretch selected, the entry is that of the selected word.
- Pin changed pins the words that are unsaved, not yet pinned, whose start or end differs from what was saved, and that a person's own edit moved. Words that only carry the "pushed" mark, only a re-time's move, only a version switch or only new lyrics are left.
- Aligning again keeps an end set by hand only on a pinned word. So a word changed only at its end is pinned too, which also pins its start where it is.
- On a phone, Pin changed goes with the Align again row, not among the buttons at the bottom.
- No new view for comparing before and after aligning again: the existing version rows and previous/next change do that.
- The history is kept by the server in the karaoke's own folder, and written in the save of the timing, under the same lock. The first save writes the stored timing as it was, then the new one; later saves add the new one. Each is a whole timing document, ordered, with its time.
- Only a person's save adds to the history. Setting marks, aligning again without saving, separating again and rebuilding do not.
- No API or screen to read or restore the history yet. The existing save request and response do not change.
- The history counts towards storage like the rest of the karaoke's timing, and clean-up of audio or video leaves it.
- A narrower Play is the agreed way to get one line. If it is not enough, any other change to the bar is shown to the owner and approved before it is made.
- The glossary gains **Timing history** for this. "Revision" is listed there as a word to avoid for Version, which is a different thing.

## Testing Decisions

- Tests check what a person sees or what the server has stored, not the page's internal state or function names.
- Two existing seams, no new one:
  - The browser tests of the player page, for Follow, the tint, Pin changed and the one-line bar. The compare, fix and mark browser tests are prior art.
  - The API tests, for the history: save through the request the page uses, then read the karaoke's folder.
- Follow: it appears only in the case above, F and a click bring the playhead into view without changing the song's position, and nothing in the bar moves when it appears.
- Pin changed: one word moved by each kind of edit, one only pushed, one only re-timed; then undo.
- Bar: at 1280 px wide, all the bar's controls share one row.
- History: none before a save, two after the first, three after the second, none added by a refused save or by setting marks.

## Out of Scope

- Browsing, comparing or restoring past timings in the page.
- A tool that turns the history into a dataset or a benchmark.
- Recovering timings overwritten before this existed.
- A keyboard shortcut for Pin changed.
- Following in the preview, which has no timeline.

## Further Notes

- Timing documents hold the song's lyrics: copies taken off the server stay out of git.
- Saving ends "unsaved", so Pin changed cannot help with edits saved before it exists.

## Follow-up: reviewing a realign (ticket 06)

Added after the owner aligned a hand-fixed song again with no pins. All 23 hand-set ends were replaced and 5 moved starts moved back, with nothing saying so. 316 of the 322 starts reported as moved had shifted by 0.05 s or less, which buried the real changes. These points replace what is said above wherever they differ.

35. As an editor, I want Align again to tell me first how many words I edited by hand are not pinned, saved or not, so that I do not lose work without knowing.
36. As an editor, I want to choose **Pin them and align** (the default), **Align anyway** or **Cancel**, so that I can still see what aligning does without pins.
37. As an editor, I want **Pin my edits**, the new name of Pin changed, to pin every word I ever moved by hand, saved or not.
38. As an editor, I want a start or an end that a realign moves by 0.05 s or less to keep its previous time, so that only real differences are changes.
39. As an editor, I want previous and next change to go through changed ends as well as starts, biggest first, saying how much each moved (as in "end +0.42 s"), so that I check what matters.

Decisions:

- A saved hand edit is known from the stored timing: an end set by hand carries "end_set", and the change record of each save lists the words a person gave another start. No new data is needed for edits saved already.
- Words only pushed aside, or only moved by a re-time or a version switch, are still not hand edits.
- With no unpinned hand edit, Align again runs at once, as now.
- The 0.05 s rule is for Align again. A time kept this way must still leave the words in order.
- The server's tests for aligning again cover the 0.05 s rule; the browser tests cover the warning, Pin my edits and the stepping.
