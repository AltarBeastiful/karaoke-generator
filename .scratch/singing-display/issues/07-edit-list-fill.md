# 07: Progressive fill in the Edit timing list

Spec: [singing-display](../spec.md)

**What to build:** Words in the Edit timing list fill progressively while the song plays, so their length can be checked where timings are fixed.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Each word fills from its current start to its end, and never past the next word's start
- [ ] Unsaved edits show in the fill at once
- [ ] Works at ½ and ¾ speed; flagged and selected words stay recognisable
- [ ] Browser test covers a partly filled word
- [ ] README mentions it
