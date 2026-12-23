# 04: Break bar alone on screen

Spec: [singing-display](../spec.md)

**What to build:** During a long break the break bar is on screen with no lyrics, then hands over to them.

**Blocked by:** 02, because both change when lines appear

**Status:** resolved

- [x] A break, the intro included, gets a bar from 7 s of silence (was 5 s)
- [x] No lyrics are on screen while the bar fills
- [x] The bar is full 2 s before the first word and fades out as the lyrics fade in
- [x] With the break bar off, or for a shorter break, lyrics are timed as before
- [x] The "instrumental" label keeps its own rules
- [x] The preview page's break bar shows at the same times as the video's
- [x] README describes the break bar's new rules

## Comments

The bar sits at its old height again (610), where the third line position (612) is. While it fades out and that line fades in (0.25 s), the two overlap. Lowering the bar between the lower two lines (684) would avoid it.
