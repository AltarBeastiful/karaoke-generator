# 05: Pin changed

**What to build:** a **Pin changed** button next to Pin pins at once every word the owner moved by hand and has not saved. See the spec's "Pin changed" stories and decisions.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Pins every unsaved, unpinned word whose start or end differs from what was saved and that a person's own edit moved: drag, nudge, stretch, whole-line move
- [ ] Leaves words only pushed aside, only moved by a re-time, only switched to another version, or only added by new lyrics
- [ ] A word a re-time moved and a person then moved by hand is pinned
- [ ] One undo step takes all of it back
- [ ] A pinned word loses its mark, as with Pin
- [ ] Off, with the reason on hover, when there is nothing to pin; off while words are being re-timed
- [ ] On a phone it goes with the Align again row, not among the bottom buttons
- [ ] Tested through the browser tests
