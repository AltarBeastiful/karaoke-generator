# 08: Change where a word ends

Spec: [singing-display](../spec.md)

**What to build:** In the editor, a word's end can be moved, and the end set stays through later saves.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] `↑` ends the selected word 50 ms later, `↓` earlier, and the line replays; phone buttons **Longer** and **Shorter** do the same and fit a narrow screen
- [x] An end stays between the start plus 0.12 s and the next word's start (the song's end for the last word)
- [x] The change marks the word as checked and `Ctrl`+`Z` undoes it
- [x] The timing document records an end set by hand; later saves keep it, shortening it only when the next word now starts earlier and pushing it only when the word's own start reaches it
- [x] An end changed by hand in a document sent to the API is kept the same way; documents without the record behave as before
- [x] Tap-to-time still sets starts only
- [x] API and browser tests cover it; README documents the keys and buttons
