# 05: Pinned words

**What to build:** Pinned words (see the glossary) are visible and can be unpinned. A pin is the existing "checked" mark. Spec stories 29-34.

**Blocked by:** None (can start immediately)

**Status:** resolved

Spec: [../spec.md](../spec.md)

- [x] Tapping, moving, dragging, nudging or confirming a word pins it; a pushed word is not pinned and a pinned one that is pushed loses its pin
- [x] "Line earlier" and "Line later", and Shift with the arrows, pin only the line's first word; the others keep the mark they had
- [x] Pinned words are marked in the lyrics and on the timeline, distinct from flagged and unsaved
- [x] A word can be unpinned, and a change of pin alone counts as an unsaved change, is listed, can be reverted and is saved
- [x] Words already marked checked in existing karaoke show as pinned

## Answer

Built on branch `editor-realign` and merged into `main`, with the code review fixes in c6cd427.
