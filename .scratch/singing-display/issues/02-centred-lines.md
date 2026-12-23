# 02: Centred lines, next pair just in time

Spec: [singing-display](../spec.md)

**What to build:** The video shows lines in one block around the middle of the screen, and the next pair only shortly before it is needed, so the singer usually reads two lines.

**Blocked by:** 01, because with the lines closer together the dots would land on the line above

**Status:** ready-for-agent

- [ ] Four evenly spaced positions centred vertically, about 140 to 150 px apart at 1080p
- [ ] Pairs alternate between the top two and bottom two; a line alone takes the top one of its two; a shown pair never moves
- [ ] Within a section the next pair is fully in 1.5 s before its first word, not as soon as the current pair starts, where its position is free
- [ ] A sung pair leaves as today, and no two lines ever share a position, fast passages included
- [ ] The title card, "instrumental" label and break bar stay clear of what is on screen with them
- [ ] Frames around a pair change have been compared with the KaraFun video
- [ ] README describes the new layout
