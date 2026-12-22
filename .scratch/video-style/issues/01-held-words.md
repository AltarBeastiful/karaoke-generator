# 01: Held words fill for as long as they're sung

**What to build:** A long note keeps filling until the voice stops, instead of finishing after 2 s. Behaviour is defined in the [spec](../spec.md).

**Blocked by:** None (can start immediately).

**Status:** ready-for-human

- [x] A word held longer than 2 s fills until the next pause or the next word
- [x] A word never fills past the next pause or overlaps the next word
- [x] A word over 3 s is flagged for review
- [x] Retiming a word in the editor recomputes ends by the same rule; an end set by hand is kept
- [x] Existing karaoke keep their saved ends
- [ ] Checked on a song with a long note, and on one with a quiet instrumental after a line
- [x] The README matches the behaviour

## Comments

2026-12-22: built and merged. Left to check on a real song (the models are not installed on the dev machine): a long note, and a quiet instrumental after a line. If bleed hides the pause, the word now fills until the next word and is flagged.
