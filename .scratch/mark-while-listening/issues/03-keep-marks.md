# 03: Keep marks with the karaoke

**What to build:** A person marks words while listening, closes the page, and finds them marked later or on another
device, without having pressed Save. See [the spec](../spec.md), stories 13 to 20, 34 and 35, and its
implementation decisions.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] A mark made or removed by hand is stored at once, and is there after a reload
- [ ] Storing it renders nothing, works while a render runs, and is not an unsaved change
- [ ] The person is told when a mark could not be stored
- [ ] A mark cleared by moving, pinning or fixing a word is stored as cleared only on Save; Undo and Discard bring it back
- [ ] Marks follow their words through Save, lyric changes and **Align again**
- [ ] A mark on a word not yet saved is stored with the next Save
- [ ] Words the AI did not move stay marked
- [ ] API tests and browser tests cover these
