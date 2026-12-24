# Comparing a re-time, and having the AI fix marked words

Status: ready-for-agent

## Problem Statement

Loud, layered and backing singing leaves some words mistimed, and putting them right takes too many actions.

After **Align again** I cannot tell what it did. One list entry says how many words changed and where each starts now, not where it started before. The timeline shows no old positions. I can only keep everything or take everything back. It also moves words I had dragged or nudged without pinning them.

When I can see that a word is wrong, I have no way to say so and have it fixed. I must place it by hand.

## Solution

After a re-time the editor shows its changes in place, in up to three versions: **Saved**, **Mine** and **Re-timed**. The timeline draws a row of word blocks per version over one sound wave. Each changed line of the lyrics has a button that switches that line between versions, and the preview plays the chosen one.

I can also mark words as wrong and press **Fix marked**, which has the AI move only those words and shows the result in the same comparison.

The comparison is built first, as it helps **Align again** without any new AI work.

## User Stories

Comparing

1. As a person fixing timings, I want a short hint beside **Align again** saying that it re-times every word that is not pinned, so that I know what I am about to do.
2. As a person fixing timings, I want a summary after a re-time (words moved, lines touched, moves of more than 0.5 s), so that I know how much to check.
3. As a person fixing timings, I want Previous change and Next change buttons, so that I can go through the changes without hunting for them.
4. As a person fixing timings, I want the old positions shown under the new ones on the timeline, so that I can see how far each word moved.
5. As a person fixing timings, I want Saved, Mine and Re-timed told apart and named, so that I know which row is which.
6. As a person fixing timings, I want a row to appear only when it differs from the others, so that I am not shown two identical rows.
7. As a person fixing timings, I want all rows drawn against one sound wave, so that I can see which position fits the singing.
8. As a person on a phone, I want the extra rows to cost little height, so that the timeline stays usable.
9. As a person fixing timings, I want a gear icon opening the editor's settings, so that display choices are in one place.
10. As a person fixing timings, I want to hide the Saved row or the Mine row from those settings, so that I compare only what I care about.
11. As a person fixing timings, I want that choice remembered in my browser, so that I set it once.
12. As a person fixing timings, I want a button on the far left of each changed line showing its current version, so that the control is where the change is.
13. As a person fixing timings, I want that button to switch the line between versions, so that I can reject a re-time on one line and keep it on others.
14. As a person fixing timings, I want the preview, the timeline and Save to follow the chosen version, so that what I hear is what I will get.
15. As a person fixing timings, I want switching a line back to Mine or Saved to pin the words that differ from Re-timed, so that the next re-time leaves my choice alone.
16. As a person fixing timings, I want switching back to Re-timed to remove the pins the switch added, so that trying a version leaves no trace.
17. As a person fixing timings, I want to be told when switching a line also had to move words of a neighbouring line, so that nothing changes unnoticed.
18. As a person fixing timings, I want Undo to take back a version switch, and further Undo to take back the whole re-time.
19. As a person fixing timings, I want the comparison to stay until I Save, Discard or re-time again, so that I can check at my own pace.
20. As a person fixing timings, I want a new re-time to compare against what I had just before it, so that I judge that run alone.
21. As a person fixing timings, I want my other unsaved changes still listed as before, so that only the re-time entry is replaced by the summary.
22. As a person who edited the lyrics, I want new words to keep their Re-timed timing whichever version the line is on, since they have no earlier one.

Asking for a re-time

23. As a person fixing timings, I want to mark the selected word as wrong with a button or the W key, so that marking is one action.
24. As a person fixing timings, I want Shift-click to mark a stretch of words, so that a bad passage is quick to mark.
25. As a person fixing timings, I want marked words to look different from flagged words, so that my complaints are not mixed with the app's doubts.
26. As a person fixing timings, I want to unmark a word the same way I marked it.
27. As a person fixing timings, I want a word's mark cleared when I move or pin it myself, since I have dealt with it.
28. As a person fixing timings, I want **Fix marked** to move only marked words, so that good words cannot be broken.
29. As a person fixing timings, I want **Fix marked** to leave **Align again** as it is, so that I can choose between them.
30. As a person fixing timings, I want the result of **Fix marked** shown in the same comparison, so that I check it the same way.
31. As a person fixing timings, I want the words the AI moved to be pinned and unmarked, so that a later **Align again** keeps them.
32. As a person fixing timings, I want marked words the AI did not move to stay marked, with a message to use **Move here** and then **Align again**, so that I know what is left.
33. As a person fixing timings, I want **Fix marked** to work even on a karaoke made without the AI review, since pressing it is itself the request.
34. As a person fixing timings, I want to be told why when the AI cannot be reached, and to have nothing changed.
35. As a person fixing timings, I want to see that the fix is running and to be able to cancel it, as with **Align again**.

## Implementation Decisions

Comparison

- A version is per line. Saved is the line as last saved, Mine the line just before the last re-time, Re-timed the line as that run left it. It covers each word's start, end, pin and flags.
- Words are matched across versions by the earlier-self mapping a re-time result already carries, not by line number, since a re-time may divide lines differently. Removed words are not shown.
- The line button cycles Re-timed, Mine, Saved, skipping versions identical to one already offered.
- A switch is an ordinary edit on the undo history. Where the restored starts collide with a neighbouring line, it follows the existing Revert rule: the neighbour's words come back too and the button says which.
- The comparison is state of the page only. It need not survive a reload. A page that takes a result after a reload may have only Saved and Re-timed.
- The "Aligned again" entry of the unsaved changes list goes. The summary and Previous/Next replace it. Undo and Discard behave as before.
- The timeline takes a list of rows over one sound wave, so that two or three waves can be tried later without reworking it.
- The gear opens the editor's settings. To begin with they hold only the two row switches.

Marked words and Fix marked

- A mark is state of the page, sent with the request. It is not stored in the timing document and does not count as an unsaved change.
- Marking a pinned word unpins it.
- **Fix marked** is a queued action on the server, like Align again: it takes the unsaved document and the marked words, stores nothing, and returns a proposed document with the same earlier-self mapping. It does not run the aligner.
- The AI is given the lines holding marked words, with their starts and two curves of the vocals (loudness and sound change) every 40 ms. It may move marked words only. Any other change in its answer is dropped, as are moves that break word order or land in a pause.
- It does not depend on the karaoke's "AI review" option.
- A moved word becomes pinned and loses its mark. Switching its line back removes that pin and pins what Story 15 says instead.

## Testing Decisions

Tests check what a person sees or what the server answers, never the page's internal state. Two existing seams, no new ones:

- **Browser tests of the editor**, with a stubbed aligner and a stand-in AI command: comparison rows, the line button, the summary, settings, marking and Fix marked. Prior art: the Align again and lyrics browser tests.
- **API tests**, with the stand-in AI command: Fix marked moves only marked words, rejects bad moves, works with the review option off, stores nothing, and says why when the command cannot run. Prior art: the Align again tests of the AI review.

The quality of the AI's fixes is not tested here. It is measured with the benchmark songs, see [notes.md](notes.md).

## Out of Scope

- Pointing the person at low-confidence stretches.
- Making a drag pin the word, or Align again keep unpinned hand moves.
- Keeping the model's output so that Align again takes seconds.
- Aligning the neighbours again after a fix, which is untested.
- A list-based review of a re-time.
- Separate sound waves per version. Only the layout leaves room for them.
- Buttons to mark a whole line or section.

## Further Notes

- The experiment behind Fix marked is `flagged.py` and `flagged2.py` (see [notes.md](notes.md)). The first tells the model the other words are probably right and lets only marked words move, which is the variant agreed. With one mark on each bad line it was measured only with other words free to move: 57 of 97 marked words fixed. Re-measure with the agreed prompt before relying on those figures.
- A moved word may still be wrong. The app cannot know that; the person sees it in the comparison and marks it again.
- A run costs about $1 at API prices for five songs when every wrong word is marked.
