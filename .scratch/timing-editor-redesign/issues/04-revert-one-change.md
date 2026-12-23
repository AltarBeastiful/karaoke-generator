# 04: Revert a single change

**What to build:** I can drop one unsaved change and keep the others. Words changed by one action are one entry, such as "love, +3 pushed", and revert together, so words cannot end up out of order. See user stories 21-24 of the spec.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] Each entry has its own revert
- [ ] A tap and the words it pushed are one entry
- [ ] When other words must revert too, to keep order and the minimum distance, the entry names them before the click
- [ ] A revert can be undone; Undo still takes back one action at a time
- [ ] Browser tests cover a plain revert, a pushed group, a dependent revert, and what is then saved
