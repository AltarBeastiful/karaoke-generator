# 05: Pin changed

**What to build:** a **Pin changed** button next to Pin pins at once every word the owner moved by hand and has not saved. See the spec's "Pin changed" stories and decisions.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Pins every unsaved, unpinned word whose start or end differs from what was saved and that a person's own edit moved: drag, nudge, stretch, whole-line move
- [x] Leaves words only pushed aside, only moved by a re-time, only switched to another version, or only added by new lyrics
- [x] A word a re-time moved and a person then moved by hand is pinned
- [x] One undo step takes all of it back
- [x] A pinned word loses its mark, as with Pin
- [x] Off, with the reason on hover, when there is nothing to pin; off while words are being re-timed
- [x] On a phone it goes with the Align again row, not among the bottom buttons
- [x] Tested through the browser tests

## Answer

Built in 41b9126, with review fixes in 06a6c30.
