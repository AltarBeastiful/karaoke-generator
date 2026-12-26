# 01: Keep a timing history

**What to build:** the server keeps the timing as it was before a karaoke's first save and as it was after every save, in the karaoke's own folder, without the owner doing anything. See the spec's "Timing history" stories and decisions.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] After the first save the karaoke's folder holds two timing documents, ordered and each with its time: the stored one as it was, and the saved one
- [x] Every later save adds one
- [x] A refused save adds nothing; neither do setting marks, aligning again without saving, separating again or rebuilding
- [x] A karaoke saved before this existed starts its history at its next save
- [x] Deleting the karaoke deletes the history; cleaning up audio or video leaves it
- [x] It counts towards storage like the rest of the timing
- [x] The save's request and response do not change
- [x] The glossary has **Timing history**, and lists "revision" as a word to avoid for Version
- [x] Tested through the API tests

## Answer

Built in dc13994, with review fixes in 06a6c30.
