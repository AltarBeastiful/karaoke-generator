# 03: Lines shown in pairs

**What to build:** Lines appear two at a time, read top then bottom, alternating between the upper and lower half of the screen. Behaviour is defined in the [spec](../spec.md).

**Blocked by:** 02: the text size decides where four lines fit.

**Status:** ready-for-agent

- [ ] Successive pairs alternate between the upper and lower half
- [ ] The next pair is fully visible at least 1 s before its first word where the singing allows
- [ ] A sung pair stays until the next one has started being sung, then fades
- [ ] Before a break, the sung pair clears shortly after its last word
- [ ] Two lines never occupy the same position at once, even in fast passages
- [ ] A section with an odd number of lines shows its last line alone
- [ ] The countdown and the break bar still don't overlap any line
- [ ] The README matches the behaviour
