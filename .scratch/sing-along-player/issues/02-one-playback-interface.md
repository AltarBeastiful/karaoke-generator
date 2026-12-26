# 02: Prefactor: one playback interface for the page

**What to build:** Nothing changes for the user. The lyrics, timeline and keyboard shortcuts stop talking to the audio element directly, so that the player of the preview can be a different one.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Preview and Edit timing behave as before
- [x] The existing browser tests pass

## Answer

The page talks to one `player` object, so the sing-along player can swap the audio element for its own.
