# 03: Put the timeline's bar on one line

**What to build:** Play is only as wide as its label and keycap need, so the timeline's bar stays on one line on a laptop.

**Blocked by:** 02 (the Follow button takes room in the same bar).

**Status:** resolved

- [x] At 1280 px wide, all the bar's controls share one row, with Follow's place counted
- [x] Play does not change width between "Play" and "Pause" so as to move its neighbours
- [x] If a narrower Play is not enough, stop and get the owner's approval before changing anything else in the bar
- [x] The phone layout is unchanged
- [x] Tested through the browser tests

## Answer

Built in a34c51f and c49384e. A narrower Play was not enough, so the owner approved: Mark and Next to check move to the right panel, the extra gaps go and the bar loses its keycaps. The ◀ ▶ buttons also narrowed from 52 to 44 px, and the "To check" count now shares its heading's row.
