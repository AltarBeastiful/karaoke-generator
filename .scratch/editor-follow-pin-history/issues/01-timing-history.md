# 01: Keep a timing history

**What to build:** the server keeps the timing as it was before a karaoke's first save and as it was after every save, in the karaoke's own folder, without the owner doing anything. See the spec's "Timing history" stories and decisions.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] After the first save the karaoke's folder holds two timing documents, ordered and each with its time: the stored one as it was, and the saved one
- [ ] Every later save adds one
- [ ] A refused save adds nothing; neither do setting marks, aligning again without saving, separating again or rebuilding
- [ ] A karaoke saved before this existed starts its history at its next save
- [ ] Deleting the karaoke deletes the history; cleaning up audio or video leaves it
- [ ] It counts towards storage like the rest of the timing
- [ ] The save's request and response do not change
- [ ] The glossary has **Timing history**, and lists "revision" as a word to avoid for Version
- [ ] Tested through the API tests
