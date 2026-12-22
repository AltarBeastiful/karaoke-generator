# 03: Work through the flagged words

**What to build:** The video maker goes from one flagged word to the next, fixes it or marks it as right, and it stays cleared after saving. See `../spec.md`, "Checked words".

**Blocked by:** 01

**Status:** resolved

- [x] Enter jumps to the next flagged word, whichever control has focus
- [x] A flagged word can be marked as right without moving it
- [x] Retiming or marking a word sets its optional "checked" mark and clears its flags
- [x] A checked word stays off the review list after saving, including a long one
- [x] Existing timing documents without the mark are still valid
- [x] The page says when no flagged words are left
- [x] Undo restores a cleared flag
- [x] API and Playwright tests cover marking, saving and the review list
