# 04: Mark words as wrong

Spec: [../spec.md](../spec.md)

**What to build:** I can mark the selected word as wrong with a button or the W key, and Shift-click to mark a stretch. A marked word looks different from a flagged word. See **Marked word** in the glossary and spec stories 23 to 27.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The button and W mark and unmark the selected word, and W is in the keyboard controls list
- [x] Shift-click marks a stretch of words
- [x] Marked words are told apart from flagged words in the lyrics and on the timeline
- [x] Moving or pinning a word by hand clears its mark, and marking a pinned word unpins it
- [x] A mark is state of the page: not stored in the timing document and not an unsaved change
- [x] Browser tests cover marking and clearing

## Answer

Built on branch `alignment-fixing` and merged into `main`, with the code review fixes in 28c8c0c.
