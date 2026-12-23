# 04: Slide-in before a line

**What to build:** After a pause, a small block slides in from the left and touches the line's first letter as that word starts. Behaviour is defined in the [spec](../spec.md).

**Blocked by:** 03: it depends on where and when lines appear.

**Status:** resolved

- [x] Shown for every line that follows 1.5 s or more of silence, the first line of the song included
- [x] Never shown in the middle of a line or after a shorter silence
- [x] It always takes 1.5 s, at the same speed, and arrives exactly on the word's start
- [x] Its line is on screen for the whole slide
- [x] It stays on screen for long lines that fill the width
- [x] It ends on the same instant as the last countdown dot
- [x] Frames checked at the start, middle and end of a slide
- [x] The README matches the behaviour

## Comments

2026-12-23: the moving block became a run-up bar that extends to the word, as in KaraFun.
