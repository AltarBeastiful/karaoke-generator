# 01: Break bar in the video

**What to build:** A rendered video shows a break bar during every qualifying break, between two sections and in a long intro, so the singer can see how long until the lyrics return. Behaviour is defined in the [spec](../spec.md). The break times are computed in one place, so the preview page (03) can use the same ones.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] A bar appears between two sections only when at least 4 s of it would be visible (a silence of at least 10.5 s between sections)
- [ ] No bar inside a section, even with a long silence there, and none over the outro
- [ ] Between sections the bar starts 0.3 s after the previous section's last line clears and ends when the next lyrics actually appear
- [ ] A long intro has a bar starting at 0.3 s, below the artist name when there is a title card and in the central spot otherwise, also only if at least 4 s would be visible
- [ ] Faint track with a highlight-colour fill running left to right over the bar's whole duration, fading in over 0.5 s and out during its last 0.5 s
- [ ] No bar overlaps a lyric line in time
- [ ] The instrumental label's times are unchanged, and there is none in the intro
- [ ] The "no progress bar" test is narrowed to the old full-song bar
- [ ] Frames checked at 25 %, 50 % and 95 % of a break, and one of a long intro with a title card
- [ ] The README's description of the video mentions the break bar
