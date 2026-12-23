# Showing the singer when and where to sing

A good karaoke display lets someone who doesn't know the song come in on time. We show every word as sung, fill each word for as long as the voice holds it, and give cues that grow with the silence before a word: a run-up bar (1.5 s), a countdown as well (3.5 s), and a break bar as well (a break of 5 s). All of them finish on the first word. Lines are shown in pairs, read top then bottom, alternating between the upper and lower half of the screen; the next pair comes early and the sung one leaves late, except before a break, where it clears. The exact rules are in the [video style spec](../../.scratch/video-style/spec.md).

## Considered Options

- **Two lines, each replaced as soon as it is sung (the first layout):** rejected, because the eye sometimes has to jump from the lower line back up. We did not establish that either layout is the more common one.
- **A countdown synced to the beat:** rejected. One dot per second is predictable and needs no beat detection; the KaraFun video counts in seconds too.
- **Filling syllable by syllable:** not now. Judge again once held words fill for their full length.
