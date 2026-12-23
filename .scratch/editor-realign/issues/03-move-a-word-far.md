# 03: Move a word far

**What to build:** A word can be dragged, or sent to the playhead, however far that is; words in the way are pushed. Spec stories 23-28.

**Blocked by:** 02

**Status:** resolved

Spec: [../spec.md](../spec.md)

- [x] Dragging a whole block sets the word's start, and the view scrolls when the drag reaches its edge
- [x] "Move here" puts the selected word's start at the playhead, without the reaction correction, playing or paused
- [x] Words in the way are pushed and flagged, as by a tap
- [x] Nudges and edge drags still stop at neighbours
- [x] Each drag or "Move here" is one undo step, covered by browser tests including save

## Answer

Built on branch `editor-realign` and merged into `main`, with the code review fixes in c6cd427.
