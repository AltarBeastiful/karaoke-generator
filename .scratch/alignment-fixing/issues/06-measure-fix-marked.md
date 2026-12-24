# 06: Measure how well Fix marked works

Spec: [../spec.md](../spec.md)

**What to build:** With the prompt and rules that ship, mark the worst word of each bad line on the five benchmark songs used in [../notes.md](../notes.md), run the fix, and record the outcome there. It calls the AI for real, so it uses the person's subscription or API money.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] Recorded in notes.md: marked words fixed (within 0.15 s) out of those marked, good words broken, and the cost of the run
- [ ] The shipped prompt and rules are what was measured, not a copy of them
- [ ] The result is compared with the 57 of 97 measured earlier with other words free to move
