# 05: Break bar fills until singing starts

**What to build:** On a break, the bar fills until the first word and stays up with the lyrics, so the bar, the countdown and the slide-in all finish together. Behaviour is defined in the [spec](../spec.md).

**Blocked by:** 03: the bar has to sit clear of the pairs.

**Status:** ready-for-agent

- [ ] Shown on the intro and on every break of 5 s or more, none for a shorter one
- [ ] None inside a section or over the outro
- [ ] Full exactly on the first word
- [ ] Stays on screen during the lead-in, clear of every line, the countdown, the title card and the instrumental label
- [ ] No minimum visible time or start delay removes it from a 5 s break
- [ ] The preview page shows the bar at the same times as the video, with the lyrics visible during the lead-in
- [ ] Turning the break bar off still removes only the bar
- [ ] Frames checked during a break, during its lead-in and on a long intro
- [ ] The README matches the behaviour
