# 02: Scroll, zoom and click the sound wave

**What to build:** The timeline is always shown in edit mode, scrolls through the whole song, zooms and plays from wherever it is clicked. Spec stories 12-22.

**Blocked by:** None (can start immediately)

**Status:** resolved

Spec: [../spec.md](../spec.md)

- [x] The wave and word blocks show before any word is selected
- [x] Mouse wheel, swipe and dragging the background scroll through the whole song, without moving playback
- [x] Zoom goes from about 30 s to 1 s by the zoom buttons, Ctrl and the wheel, or a pinch, keeping the moment under the pointer in place
- [x] A press that does not move plays from that moment, and on a block also selects its word
- [x] The view follows the playhead until scrolled by hand, and again after the next play or click
- [x] Selecting a word in the lyrics brings it into view
- [x] Dragging the selected block's edges still sets its start and end; the sound wave switch still hides only the wave
- [x] Works at a phone-sized viewport, covered by browser tests

## Answer

Built on branch `editor-realign` and merged into `main`, with the code review fixes in c6cd427.
