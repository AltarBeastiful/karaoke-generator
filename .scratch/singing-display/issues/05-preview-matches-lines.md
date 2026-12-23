# 05: Preview matches the video's lines

Spec: [singing-display](../spec.md)

**What to build:** The preview page shows lines where and when the video does, and words fill progressively.

**Blocked by:** 02, 04

**Status:** ready-for-agent

- [ ] A 16:9 picture with the same four positions, show and hide times and break bar as the video
- [ ] Python computes the times once and hands them to the page; a save brings them up to date
- [ ] Words fill left to right from start to end, at every playback speed; flagged words stay outlined
- [ ] Browser tests cover positions, a partly filled word and no lyrics during a break bar
- [ ] README describes the preview
