# 02: Switch a line between versions

Spec: [../spec.md](../spec.md)

**What to build:** Each changed line of the lyrics has a button on its far left showing its version. Pressing it switches that line between Re-timed, Mine and Saved, and the preview, the timeline and Save follow. Spec stories 12 to 18 and 22.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] The button cycles Re-timed, Mine, Saved, skipping identical versions, and shows the current one
- [ ] A switch restores each word's start, end, pin and flags; words new to the lyrics keep their Re-timed timing
- [ ] Switching to Mine or Saved pins the words whose start differs from Re-timed; switching back removes those pins
- [ ] Where the restored starts collide with a neighbouring line, its words come back too and the button says which, as Revert does
- [ ] Undo takes back a switch, and further Undo the whole re-time
- [ ] Browser tests cover switching, the pins, Save and Undo
