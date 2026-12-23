# 05: Pinned words

**What to build:** Pinned words (see the glossary) are visible and can be unpinned. A pin is the existing "checked" mark. Spec stories 29-34.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

Spec: [../spec.md](../spec.md)

- [ ] Tapping, moving, dragging, nudging or confirming a word pins it; a pushed word is not pinned and a pinned one that is pushed loses its pin
- [ ] "Line earlier" and "Line later", and Shift with the arrows, pin only the line's first word; the others keep the mark they had
- [ ] Pinned words are marked in the lyrics and on the timeline, distinct from flagged and unsaved
- [ ] A word can be unpinned, and a change of pin alone counts as an unsaved change, is listed, can be reverted and is saved
- [ ] Words already marked checked in existing karaoke show as pinned
