# 04: Slide-in before a line

**What to build:** After a pause, a small block slides in from the left and touches the line's first letter as that word starts. Behaviour is defined in the [spec](../spec.md).

**Blocked by:** 03: it depends on where and when lines appear.

**Status:** ready-for-agent

- [ ] Shown for every line that follows 1.5 s or more of silence, the first line of the song included
- [ ] Never shown in the middle of a line or after a shorter silence
- [ ] It always takes 1.5 s, at the same speed, and arrives exactly on the word's start
- [ ] Its line is on screen for the whole slide
- [ ] It stays on screen for long lines that fill the width
- [ ] It ends on the same instant as the last countdown dot
- [ ] Frames checked at the start, middle and end of a slide
- [ ] The README matches the behaviour
