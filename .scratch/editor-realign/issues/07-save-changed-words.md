# 07: Save a changed set of words

**What to build:** A timing save accepts a document whose lines and words differ from the stored one, and the video is rendered with them. Spec stories 61-62.

**Blocked by:** None (can start immediately)

**Status:** resolved

Spec: [../spec.md](../spec.md)

- [x] Saving with added and removed words and lines succeeds and queues a render
- [x] Every end not set by hand is recalculated; ends set by hand are kept
- [x] The review list and the recorded lyrics follow the new words; the uploaded lyrics are kept and the change log records one user edit
- [x] Invalid documents are still refused; covered by HTTP API tests

## Answer

Built on branch `editor-realign` and merged into `main`, with the code review fixes in c6cd427.
