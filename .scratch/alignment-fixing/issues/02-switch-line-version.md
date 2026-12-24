# 02: Switch a line between versions

Spec: [../spec.md](../spec.md)

**What to build:** Each changed line of the lyrics has a button on its far left showing its version. Pressing it switches that line between Re-timed, Mine and Saved, and the preview, the timeline and Save follow. Spec stories 12 to 18 and 22.

**Blocked by:** 01

**Status:** resolved

- [x] The button cycles Re-timed, Mine, Saved, skipping identical versions, and shows the current one
- [x] A switch restores each word's start, end, pin and flags; words new to the lyrics keep their Re-timed timing
- [x] Switching to Mine or Saved pins the words whose start differs from Re-timed; switching back removes those pins
- [x] Where the restored starts collide with a neighbouring line, its words come back too and the button says which, as Revert does
- [x] Undo takes back a switch, and further Undo the whole re-time
- [x] Browser tests cover switching, the pins, Save and Undo

## Answer

Built on branch `alignment-fixing` and merged into `main`, with the code review fixes in 28c8c0c.
