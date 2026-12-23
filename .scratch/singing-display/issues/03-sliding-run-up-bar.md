# 03: Sliding run-up bar

Spec: [singing-display](../spec.md)

**What to build:** The run-up bar slides in towards the line, touches the first letter as the word starts, then shrinks into it, as in KaraFun.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Same trigger as before: a line that follows 1.5 s or more of silence
- [x] Highlight colour, square ends, transparent tail and solid front, thin dark edge, same height as before
- [x] Over the 1.5 s before the word the front travels about 144 px and ends touching the first letter; the tail trails about 66 px, never behind the starting point; it fades in
- [x] From the word's start the front stays put and the tail catches up over about 0.8 s, fading out
- [x] The whole travel stays on screen for the longest lines
- [x] Frames of the bar entering, touching and shrinking have been compared with the KaraFun video
- [x] README describes the new movement

## Comments

- Frames were compared with the KaraFun video on a hand-made timing document.
- ASS has no gradient: the bar is a stack of 22 boxes. One side effect is that its fades are not linear: it stays brighter for longer while fading, then goes.
