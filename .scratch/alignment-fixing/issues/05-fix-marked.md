# 05: Fix marked

Spec: [../spec.md](../spec.md)

**What to build:** **Fix marked** has the AI move only the marked words, and shows the result in the same comparison as Align again. It is a queued action on the server that stores nothing and does not run the aligner. The AI gets the lines holding marked words with their starts, and curves of the vocals' loudness and sound change every 40 ms. The experiment script `~/.cache/karaoke-bench/flagged.py` has the prompt that was tried. Spec stories 28 to 35.

**Blocked by:** 02, 04

**Status:** resolved

- [x] Only marked words move; other changes in the answer are dropped, as are moves that break word order or land in a pause
- [x] It works on a karaoke made without the AI review option
- [x] Moved words are pinned and unmarked; switching their line back removes that pin
- [x] Marked words that did not move stay marked, with a message to use Move here, then Align again
- [x] While it runs this is shown and it can be cancelled, as Align again
- [x] When the AI cannot be reached the page says why and nothing changes
- [x] Align again behaves as before
- [x] API tests with a stand-in AI command and browser tests cover the above

## Answer

Built on branch `alignment-fixing` and merged into `main`, with the code review fixes in 28c8c0c.
