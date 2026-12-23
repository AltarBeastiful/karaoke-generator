# 04: Break bar alone on screen

Spec: [singing-display](../spec.md)

**What to build:** During a long break the break bar is on screen with no lyrics, then hands over to them.

**Blocked by:** 02, because both change when lines appear

**Status:** ready-for-agent

- [ ] A break, the intro included, gets a bar from 7 s of silence (was 5 s)
- [ ] No lyrics are on screen while the bar fills
- [ ] The bar is full 2 s before the first word and fades out as the lyrics fade in
- [ ] With the break bar off, or for a shorter break, lyrics are timed as before
- [ ] The "instrumental" label keeps its own rules
- [ ] The preview page's break bar shows at the same times as the video's
- [ ] README describes the break bar's new rules
