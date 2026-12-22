# 03: Work through the flagged words

**What to build:** The video maker goes from one flagged word to the next, fixes it or marks it as right, and it stays cleared after saving. See `../spec.md`, "Checked words".

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Enter jumps to the next flagged word, whichever control has focus
- [ ] A flagged word can be marked as right without moving it
- [ ] Retiming or marking a word sets its optional "checked" mark and clears its flags
- [ ] A checked word stays off the review list after saving, including a long one
- [ ] Existing timing documents without the mark are still valid
- [ ] The page says when no flagged words are left
- [ ] Undo restores a cleared flag
- [ ] API and Playwright tests cover marking, saving and the review list
