# Timing editor: play and pause, a scrollable sound wave, aligning again and editing lyrics

Status: ready-for-agent

## Problem Statement

Fixing timing in the editor is still slow and awkward.

Space, which plays and pauses everywhere else, sets a word's start here, and nothing on screen offers play and pause except the browser's audio bar. The sound wave of the vocals only appears once a word is selected, shows a few seconds around it, and clicking it does nothing.

A word that is far from where it belongs cannot be dragged or nudged there, because both stop at its neighbours. When a whole stretch of words is misaligned, moving them one by one is painful, and tapping each one is hard even at half speed.

Some songs also come out with lyrics missing, and the editor cannot add or correct a word.

## Solution

Space plays and pauses, with a button that shows it. "Start word now" moves to the S key, and L starts a whole line with one tap.

The sound wave is always shown. It scrolls through the whole song, zooms, and plays from wherever it is clicked.

A word can be dragged, or sent to the playhead, however far that is. Words in the way are pushed.

"Align again" runs the aligner once more, keeping every pinned word where a person put it and placing the others around them. So fixing a bad stretch means marking where a few lines start and letting the aligner do the rest.

"Edit lyrics" opens the lyrics as text. Applying a change aligns again, so missing words get timings without being tapped one by one.

Nothing is stored until Save, and the video is only rendered then.

## User Stories

Playing and pausing

1. As a video maker, I want Space to play and pause in edit mode, so that it works as it does in any player.
2. As a video maker, I want Space to play and pause whichever button or control has focus, so that it never presses that button instead.
3. As a video maker, I want Space to type a space while I am in the lyrics text box, so that editing text works normally.
4. As a video maker, I want a large play and pause button beside the sound wave, so that I can see how to play without reading help.
5. As a video maker, I want that button to show its Space keycap, so that I learn the key from the button.
6. As a video maker on a phone, I want play and pause among the bottom buttons, so that it is under my thumb.

Tapping

7. As a video maker, I want "Start word now" on the S key, so that I can still tap words one by one.
8. As a video maker, I want "Start line now" on the L key and as a button, so that one tap places a whole line's start.
9. As a video maker, I want "Start line now" to select the first word of the next line, so that I can tap line after line while the song plays.
10. As a video maker, I want a line tap to push words it overtakes, so that I can tap through a stretch that is badly off.
11. As a video maker, I want the reaction correction to apply to line taps too, so that they are not late.

The sound wave

12. As a video maker, I want the sound wave shown before I select any word, so that I can look through the song first.
13. As a video maker, I want to scroll it through the whole song with the mouse wheel, a swipe or by dragging its background, so that I can get anywhere.
14. As a video maker, I want to zoom from about 30 seconds on screen down to 1 second, with the zoom buttons, Ctrl and the wheel, or a pinch, so that I can both find a passage and be precise.
15. As a video maker, I want zooming to keep the moment under the pointer in place, so that I do not lose it.
16. As a video maker, I want a click on the sound wave to play from that moment, so that I can hear any spot at once.
17. As a video maker, I want a click on a word block to also select that word, so that what I hear and what I edit match.
18. As a video maker, I want dragging the background to scroll and not to play, so that looking around does not move playback.
19. As a video maker, I want the view to follow the playhead while the song plays, so that I do not scroll by hand.
20. As a video maker, I want following to stop when I scroll myself and resume when I next press play or click, so that the view does not jump away from what I am looking at.
21. As a video maker, I want selecting a word in the lyrics to bring it into view on the sound wave, so that the two stay connected.
22. As a video maker, I want the sound wave switch to still hide the wave, leaving blocks, scrolling and clicking, so that the choice I made is kept.

Moving a word far

23. As a video maker, I want to drag a whole word block to another spot, so that I can move it without setting its two edges.
24. As a video maker, I want the view to scroll when I drag a block to its edge, so that I can carry a word further than what is on screen.
25. As a video maker, I want a "Move here" button that puts the selected word at the playhead, so that I can find the spot by ear and send the word there.
26. As a video maker, I want words in the way of such a move to be pushed and flagged, so that the move is never blocked and I know what still needs placing.
27. As a video maker, I want nudges and edge drags to keep stopping at neighbours, so that a fine adjustment cannot disturb other words.
28. As a video maker, I want one drag or "Move here" to be one undo step, so that a wrong move costs nothing.

Pinned words

29. As a video maker, I want a word to become pinned when I tap, move, drag, nudge or confirm it, so that aligning again keeps my work.
30. As a video maker, I want "Line earlier" and "Line later" to pin only the line's first word, so that a rough move does not fix every word of the line.
31. As a video maker, I want pushed words not to be pinned, and a pinned word that gets pushed to lose its pin, so that made-up times never guide the aligner.
32. As a video maker, I want pinned words marked on the sound wave and in the lyrics, so that I can see what will stay put.
33. As a video maker, I want to unpin a word, so that the aligner may place it again.
34. As a video maker, I want words I confirmed or retimed before this feature to count as pinned, so that earlier work is safe.

Aligning again

35. As a video maker, I want an "Align again" button, so that the aligner places the unpinned words for me.
36. As a video maker, I want every pinned word to keep its start exactly, so that I can trust the pins.
37. As a video maker, I want the words between two pins to be placed only between them, so that one pin per line is enough to hold that line in place.
38. As a video maker, I want "Align again" to work with no pins at all, so that I can simply retry.
39. As a video maker, I want to see that it is queued or how far it has got, so that I know it is working.
40. As a video maker, I want to cancel it and get the editor back as it was, so that I am not stuck waiting.
41. As a video maker, I want editing locked while it runs and playback still working, so that no edit is lost when the result arrives.
42. As a video maker, I want the result to show as unsaved changes, so that I can play it and check it before keeping it.
43. As a video maker, I want one undo to take the whole result back, so that a bad result costs nothing.
44. As a video maker, I want my other unsaved edits to be taken into account and kept, so that I do not have to save first.
45. As a video maker, I want a pinned word to keep an end I set by hand, so that my held notes survive.
46. As a video maker, I want words the aligner is unsure of to be flagged, so that I know where to look.
47. As a video maker, I want a clear message naming the stretch when the words between two pins cannot fit there, so that I can move or remove a pin.
48. As a video maker, I want a failed alignment to leave everything as it was and say why, so that I can try again.

Editing the lyrics

49. As a video maker, I want an "Edit lyrics" button that opens all the lyrics in a text box, one sung line per line with a blank line between sections, so that I can paste a missing verse in one go.
50. As a video maker, I want to add, delete and correct words and lines there, so that the lyrics match what is sung.
51. As a video maker, I want words I did not change to keep their timing and pins until the aligner moves the unpinned ones, so that correcting a typo does not lose my work.
52. As a video maker, I want applying a change to align again by itself, so that new words get timings without another step.
53. As a video maker, I want new words to be flagged, so that I check them.
54. As a video maker, I want to close the box without applying, so that nothing changes.
55. As a video maker, I want closing with the text unchanged to do nothing, so that opening it to read is harmless.
56. As a video maker, I want to be told why lyrics cannot be accepted, keeping my typed text, so that I can fix it.
57. As a video maker, I want a cancelled or failed alignment after a lyrics change to keep my typed text, so that I do not retype it.
58. As a video maker, I want the new lyrics and timings to stay unsaved until I press Save, so that I can still back out.
59. As a video maker, I want one undo to bring back the old lyrics and timings, so that I can change my mind.
60. As a video maker, I want added and removed words counted and listed as unsaved changes, so that nothing that will be saved is hidden.

Saving

61. As a video maker, I want Save to store new lyrics and render the video with them, so that the added words appear in the karaoke.
62. As a video maker, I want reloading the page after saving to show the new lyrics, so that I know they were kept.
63. As a video maker, I want to be warned before closing the page while an alignment is running or unsaved, so that I do not lose it.

## Implementation Decisions

This builds on the timing editor and its redesign. Their specs still hold where this one does not say otherwise. It reverses their "no editing of lyric text" rule, and replaces Space as the tap key.

**Keys and controls**

- Space plays and pauses in edit mode. S is "Start word now", L is "Start line now". Enter, the arrows, Alt, Ctrl+Z and "?" keep their meanings. Single-letter keys do nothing while a text field has focus. The "?" list is updated.
- The browser's audio bar stays.

**Sound wave and timeline**

- The timeline is shown whenever edit mode is on. It is no longer tied to a selected word, though the start and end controls still are.
- The zoom steps run from about 30 s to 1 s. It is still drawn by the page's own code, with no added library.
- A press that does not move is a click (move the playhead there, without starting a paused song, and select if on a block; changed after first use, 2026-12-24, overriding story 16). A press that moves is a drag: on the background it scrolls, on a block it moves the word, on an edge of the selected block it sets the start or end as today.

**Moving and pinning**

- Dragging a block and "Move here" set the start and push neighbours exactly as a tap does. "Move here" uses the playhead as it is, without the reaction correction.
- A pinned word is the existing "checked" mark. No new field.
- Changed after first use (2026-12-24), and overriding stories 29 and 30: only tapping, "Move here" and pinning ("Pin", the P key) pin a word. Dragging, nudging and line moves leave the pin as it was, since a word is often moved just to look at it.
- "Line earlier" and "Line later" (and Shift with the arrows) mark only the line's first word checked. Other words of the line keep whatever mark they had and move with it.
- Because pinning is now visible, a change of the mark alone is an unsaved change, including unpinning a word that was never flagged.

**Aligning with pins**

- The pinned starts cut the song into stretches. Each stretch's words are aligned only against that stretch's audio, and the pinned word that opens a stretch starts at its pin. With no pins this is the same pass a new karaoke gets.
- Too many letters for a stretch's audio is an error that names the words on either side.
- The same pause hints, word end rule, long line splitting and flag reasons apply as for a new karaoke. A realigned word loses its old flags. A word that is new since the last save is flagged as added.
- Sections come from the blank lines in the lyrics and from long silences, as for a new karaoke.
- The AI review does not run. Changed 2026-12-24: the timing review runs on the result when the karaoke was made with the AI review, and never moves a pinned word.

**Server**

- A new route takes the page's current document, with the new lyrics when they were edited, and returns at once. The work goes through the existing queue like other processing, ahead of songs that have not started, as a re-render does. Its status, progress and cancel are the existing ones.
- The result is a proposal: a second route returns it. It does not touch the stored timing, the video or the review list. A later run replaces it.
- Cancelling or failing leaves the karaoke's status as it was before.
- It is refused when a timing save would be: while the karaoke is queued or running, or when the vocals have been cleared and not yet rebuilt.
- A timing save now accepts a document whose lines and words differ from the stored one. In that case, word ends not set by hand are recalculated for every word, the lyrics the karaoke records as used are updated, and the change log still records one user edit. The originally uploaded lyrics are kept.

**The page**

- A result, and a lyrics change, is one action on the undo history that restores the whole document as it was before.
- A word is matched to its earlier self by its place in a comparison of the old and new word sequences, so that unchanged words keep their timing, pin and hand-set end.
- In the list of unsaved changes, what one alignment or lyrics change did is one entry, without a revert of its own: Undo or Discard takes it back.
- While lines or words differ from what is saved, the preview shows the karaoke as last saved and says so.

## Testing Decisions

Good tests check what a person or an API client can observe: what is on screen, what the page sends, what the server stores and what times the aligner returns. They do not check how the page script is organised or how the canvas is painted.

Three seams, all already in use:

1. **The HTTP API**, with the model steps replaced by stubs: the proposal does not change the stored timing, cancel and failure restore the status, the refusals, and saving a document with added and removed words (ends, review list, recorded lyrics, render queued).
2. **The page in a real browser**, with Playwright, against a stubbed aligner: keys and focus, the play button, scrolling, zooming and click-to-play, dragging a block past its neighbours, "Move here", line taps, pins, Align again with lock, progress and undo, editing lyrics, save and reload, and the phone-sized viewport. Existing tests that tap with Space need updating.
3. **The aligner with made-up emissions**, as the existing alignment tests do: pinned words keep their starts, words stay between their pins, no pins gives the same result as before, and a stretch that cannot hold its words raises the error.

## Out of Scope

- Selecting several words and dragging them as a group.
- Pins on word ends, or on lines as a thing of their own.
- Transcribing missing lyrics: the words are always typed or pasted by a person.
- Aligning again from the command line.
- Running the AI review on a realigned song.
- Making the preview's lines follow unsaved changes.
- Automatic drafts, and editing the same karaoke from two places at once.

## Further Notes

- Choices made while writing this spec, not discussed beforehand: no per-entry revert for an alignment or lyrics change, the preview staying as last saved while words differ, the error for a stretch too short for its words, and "Align again" going ahead of waiting songs in the queue. A song already being processed still has to finish first.
- How long an alignment takes on the server's processor was not measured. It should be before deciding the progress wording.
- Whether pins alone are enough to fix a badly aligned stretch has not been tried on a real song. Try it early, on one that came out wrong.
