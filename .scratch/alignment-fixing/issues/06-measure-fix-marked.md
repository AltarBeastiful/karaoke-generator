# 06: Measure how well Fix marked works

Spec: [../spec.md](../spec.md)

**What to build:** With the prompt and rules that ship, mark the worst word of each bad line on the five benchmark songs used in [../notes.md](../notes.md), run the fix, and record the outcome there. It calls the AI for real, so it uses the person's subscription or API money.

**Blocked by:** 05

**Status:** resolved

- [x] Recorded in notes.md: marked words fixed (within 0.15 s) out of those marked, good words broken, and the cost of the run
- [x] The shipped prompt and rules are what was measured, not a copy of them
- [x] The result is compared with the 57 of 97 measured earlier with other words free to move

## Answer

Measured in 11b820a, recorded in [../notes.md](../notes.md): 67 of 97 marked words fixed, no good word broken, $0.75.
