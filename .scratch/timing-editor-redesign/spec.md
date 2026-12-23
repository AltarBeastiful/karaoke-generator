# Timing editor redesign: clear controls, visible unsaved changes and a timeline

Status: ready-for-agent

## Problem Statement

I can fix word timing on the preview page, but the app makes it hard to find and hard to use. The list of karaoke only offers "Preview", so nothing says timing can be edited. In the editor the button at the top right still reads "Edit timing", so it does not say that it goes back to the preview, and it is not clear how to leave without saving or how to save. After several edits I cannot tell which words are saved and how many changes are waiting. The buttons for moving a word (Earlier, Later, Shorter, Longer) do not show what they will do. Keyboard controls exist but are only mentioned in a faded line of small text. All the controls sit together in one row.

## Solution

Each karaoke in the list gets a pencil icon beside Preview that opens the editor directly. On a computer the editor has the lyrics on the left and a side panel on the right with one section per kind of control: the selected word, playback, words to check, and unsaved changes. Every unsaved change is listed, can be reverted on its own, and jumps to its word when clicked. The selected word's start and end are set by dragging its edges on a zoomed timeline that shows the neighbouring words and the sound wave of the vocals. Buttons carry their keyboard keys. A phone keeps its bottom buttons and gets the new labels, the unsaved count and the timeline.

## User Stories

Finding the editor

1. As a video maker, I want a pencil icon beside Preview on each karaoke in the list, so that I know its timing can be edited.
2. As a video maker, I want the pencil icon to open the editor directly, so that I do not have to switch modes after the page loads.
3. As a video maker, I want the pencil icon to have a name shown on hover and read by screen readers ("Edit timing"), so that an icon alone does not leave me guessing.
4. As a video maker, I want Preview to still open the plain preview, so that I can watch the video as a singer would.
5. As a video maker, I want "N to check" in the list to open the editor, so that I go straight to the flagged words.
6. As a video maker using a server with an access key, I want the pencil icon to work like the Preview link, so that I do not enter the key again.

Moving between preview and editor

7. As a video maker, I want the button at the top right of the editor to read "← Back to preview", so that I know what it does.
8. As a video maker, I want it to read "Edit timing" in the preview, so that I know how to get back.
9. As a video maker, I want going back to the preview to keep my unsaved changes without asking, so that I can check my work and return.
10. As a video maker, I want the preview to show how many changes are unsaved, with Save and Discard, so that I do not forget them.
11. As a video maker, I want the preview to say that the times lines appear and disappear are as last saved, so that I am not misled while changes are unsaved.
12. As a video maker, I want an explicit Discard button, so that I can leave without saving.
13. As a video maker, I want Discard to ask me to confirm, so that one click cannot throw away my work.
14. As a video maker, I want to be warned before closing the page with unsaved changes, so that I do not lose work.

Unsaved changes

15. As a video maker, I want to see the number of unsaved changes at all times, so that I know whether there is something to save.
16. As a video maker, I want that number to count words, so that five nudges on one word count once.
17. As a video maker, I want words pushed by a tap and words confirmed as right to count, so that nothing that will be saved is hidden.
18. As a video maker, I want a list of the changed words with their old and new times, so that I can review before saving.
19. As a video maker, I want to click an entry in that list to jump to its word, so that I can look at it and hear it again.
20. As a video maker, I want changed words to be marked in the lyrics, differently from flagged words, so that I can see where I have been.
21. As a video maker, I want to revert one entry, so that I can drop one change and keep the others.
22. As a video maker, I want a tap and the words it pushed to be one entry ("love, +3 pushed"), so that reverting cannot leave words out of order.
23. As a video maker, I want an entry to say which other words will revert with it before I click, so that nothing changes by surprise.
24. As a video maker, I want Undo to take back one action at a time, so that a wrong step costs nothing.
25. As a video maker, I want a word put back to its saved times to leave the list, so that the list only shows real differences.
26. As a video maker, I want the list and the count to empty after a successful save, so that I know it worked.
27. As a video maker, I want changes made while a save is on its way to stay listed, so that I know they are not saved yet.
28. As a video maker, I want to see whether I am saving, rendering or ready, next to the Save button, so that I know where things stand.
29. As a video maker, I want a failed save or render to say why and keep my changes listed, so that I can try again.

Timeline

30. As a video maker, I want the selected word and its neighbours drawn as blocks over a few seconds, so that I can see how much room there is.
31. As a video maker, I want a playhead moving across the timeline, so that I can see what is being heard.
32. As a video maker, I want to drag a word's left edge to set its start, so that I see the result before I let go.
33. As a video maker, I want to drag a word's right edge to set its end, so that start and end are edited the same way.
34. As a video maker, I want a drag to stop at the neighbouring words, so that I cannot move them by accident.
35. As a video maker, I want the line to replay when I let go, so that I hear the result straight away.
36. As a video maker, I want to zoom the timeline from about 8 s down to 1 s, so that I can be precise when I need to.
37. As a video maker, I want ◀ ▶ buttons and arrow keys that move a start or end by 50 ms, so that I can make exact steps.
38. As a video maker, I want holding Alt to make the step 10 ms, so that I can fine-tune.
39. As a video maker, I want the start and end of the selected word written as numbers, so that I know the exact values.
40. As a video maker, I want "Line earlier" and "Line later" buttons, so that I can move a whole line without knowing the keyboard shortcut.

Sound wave

41. As a video maker, I want the sound wave of the vocals behind the word blocks, so that I can see where a word starts.
42. As a video maker, I want a "Sound wave" switch under Playback, on by default and remembered by the browser, so that I can hide it.
43. As a video maker on a phone, I want the wave without downloading extra audio, so that the editor does not become slow.
44. As a video maker, I want the timeline to work without the wave if it cannot be loaded, so that I can still edit.

Controls

45. As a video maker on a computer, I want the lyrics on the left and a side panel that stays in view on the right, so that the controls do not cover the words.
46. As a video maker, I want the panel split into Selected word, Playback, To check and Unsaved changes, so that I find a control by what it is for.
47. As a video maker, I want "Tap" renamed "Start word now", so that I know what it does.
48. As a video maker, I want each button to show its keyboard key as a keycap, so that I learn the shortcuts while using the buttons.
49. As a video maker, I want a "?" button that opens the full list of keyboard controls, so that I can look them up.
50. As a video maker on a phone, I want no keycaps, so that they do not take up room.

Phone

51. As a video maker on a phone, I want the bottom buttons to stay under my thumbs, so that editing works as before.
52. As a video maker on a phone, I want the new labels and the unsaved count, so that I see the same information as on a computer.
53. As a video maker on a phone, I want to tap the unsaved count to see the list of changes, so that I can review and revert them.
54. As a video maker on a phone, I want to drag the edges on the timeline with my finger without the page scrolling, so that I can set a word precisely.

## Implementation Decisions

This builds on the tap-to-fix timing editor. Its spec still holds where this one does not say otherwise: the timing rules on the server, the checked mark, pushing on a tap, the reaction correction, manual save, and editing while the video renders.

**The list of karaoke**

- Wherever a karaoke has a Preview link, it also gets a pencil icon link to the same page, opened in edit mode. The page takes the starting mode from its address.
- The "N to check" text becomes a link to the editor when the karaoke has a player page.

**Unsaved changes**

- "Unsaved change" is defined in the glossary: a word whose timing, or whether it was confirmed as right, differs from what was last saved.
- The count and the list are worked out by comparing each word with what was last saved, not from the undo history.
- An end that the server recalculates because a start moved is not a change of its own. An end set by hand is.
- Words changed by one action are one entry. Reverting an entry restores its words to their saved values, together with any other words that must come back to keep words in order and the minimum distance apart. The entry names them beforehand.
- A revert can be undone like any other action. Discard reverts everything and empties the undo history.

**Timeline**

- It replaces the Earlier, Later, Shorter and Longer buttons. Start and end each have ◀ ▶ buttons.
- Arrow keys keep their meanings: left and right move the start, with Shift the whole line, up and down end the word later or earlier. Alt changes the step from 50 ms to 10 ms.
- Dragging and stepping follow the existing nudge rules: words stay in order and at least the minimum distance apart, and neighbours are never pushed. Only "Start word now" pushes.
- A whole drag is one undo step. Moving a start or end marks the word checked, as a nudge does today.
- The timeline is drawn by the page's own code. No drawing or audio library is added.

**Sound wave**

- A new route returns the outline of the vocals: one peak loudness value per 10 ms of the song, worked out by the server from the vocals audio. It asks for the access key like the other routes of a karaoke.
- The page fetches it once and never downloads or decodes the vocals audio on its own to draw it.
- This changes the earlier spec's "no new routes" decision. There is still no build step and no new dependency.

**Layout**

- On a wide screen: lyrics on the left, side panel on the right with the four sections. The timeline belongs to the Selected word section and must be wide enough to drag precisely; if the panel is too narrow for that, it goes across the full width above the lyrics.
- On a phone: the existing bottom dock stays, with the new labels. The timeline sits above the lyrics, and the change list opens from the unsaved count.
- Keycaps and the "?" list are hidden on touch screens.

## Testing Decisions

Good tests check what a person or an API client can observe: what is on screen, what the page sends on save and what the server then stores. They do not check how the page script is organised or how the canvas is painted pixel by pixel.

Two seams, both already in use:

1. **The HTTP API**, with the model steps replaced by stubs, for the new wave route: the number of values matches the song's length, a silent stretch is low and a loud one high, the access key is required, and a missing vocals file gives a clear error. Prior art: the existing API tests.
2. **The page in a real browser**, with Playwright, for everything else: the pencil icon opens edit mode, the button label follows the mode, the count and list follow edits, reverts, undo, discard and save, clicking an entry selects its word, dragging an edge and stepping with and without Alt change what is saved, a drag stops at a neighbour, the wave switch is remembered, and the phone-sized viewport can reach the change list and drag an edge. Prior art: the existing edit mode browser tests, which need updating where button names change.

## Out of Scope

- Editing lyric text, splitting or joining lines, or changing sections.
- Making lines appear and disappear according to unsaved changes in the preview.
- Automatic drafts, and editing the same karaoke from two places at once.
- Zooming by pinch, and other phone gestures beyond dragging an edge.
- A sound wave of anything but the vocals.

## Further Notes

- Alt with the left and right arrows is Back and Forward in most browsers. The editor must stop that while in edit mode; check it in real browsers.
- Choices made while writing this spec, not discussed beforehand: Discard asks for confirmation, a revert can be undone, a phone opens the change list from the unsaved count, and the timeline may move out of the side panel if it is too narrow.
- Work on better separation also touches the list of karaoke, so whoever implements this should start from an up-to-date main.
