# 02: Centred lines, next pair just in time

Spec: [singing-display](../spec.md)

**What to build:** The video shows lines in one block around the middle of the screen, and the next pair only shortly before it is needed, so the singer usually reads two lines.

**Blocked by:** 01, because with the lines closer together the dots would land on the line above

**Status:** resolved

- [x] Four evenly spaced positions centred vertically, about 140 to 150 px apart at 1080p
- [x] Pairs alternate between the top two and bottom two; a line alone takes the top one of its two; a shown pair never moves
- [x] Within a section the next pair is fully in 1.5 s before its first word, not as soon as the current pair starts, where its position is free
- [x] A sung pair leaves as today, and no two lines ever share a position, fast passages included
- [x] The title card, "instrumental" label and break bar stay clear of what is on screen with them
- [x] Frames around a pair change have been compared with the KaraFun video
- [x] README describes the new layout

## Comments

Lines are at y 324, 468, 612, 756. Lyrics are still up with the break bar until ticket 04, so the bar moved from 610/650 to 684, between the lower two lines. Once the bar runs alone, ticket 04 should put it back at 610 (650 under a title card), as the spec keeps its position unchanged.
