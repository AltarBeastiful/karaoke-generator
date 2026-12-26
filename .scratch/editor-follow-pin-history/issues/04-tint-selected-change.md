# 04: Tint the selected word's unsaved change

**What to build:** selecting a word that has an unsaved change tints its entry in the list of unsaved changes and brings the entry into view in that list.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] The entry holding the selected word is tinted, also when the entry covers several words
- [x] With a stretch selected, it is the entry of the selected word
- [x] No entry is tinted when the selected word is unchanged
- [x] The list scrolls to the entry; the page does not scroll
- [x] On a phone the tint is there when the list is opened
- [x] Tested through the browser tests

## Answer

Built in bc4bfc4, with review fixes in 06a6c30.
