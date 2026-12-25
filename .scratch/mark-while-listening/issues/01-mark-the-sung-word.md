# 01: Mark the word just sung, without pausing

**What to build:** While the song plays, a person presses **W** or a **Mark** button and the word they just heard
is marked, without stopping; they are told which word it took. This works in the preview and in the editor. See
[the spec](../spec.md), stories 1 to 12, 27 to 31 and 33.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] While playing, a press marks the word sung 0.5 s of listening time earlier (0.25 s of the song at half speed)
- [ ] A press in a silence marks the last word sung; before the first word it does nothing
- [ ] While playing, a press only adds a mark, so pressing twice leaves the word marked
- [ ] While paused, **W** and **Mark** toggle the selected word, and Shift-click still marks a stretch
- [ ] The person sees which word was marked, in the preview too
- [ ] Marking a pinned word leaves it pinned; **Fix marked** unpins only the words it moves
- [ ] One **Mark** button showing **W** replaces **Mark wrong**: under the video in the preview, beside **Play** in the editor
- [ ] On a phone the button is large and has no key hint
- [ ] The keyboard controls and "How to fix a song" say the above
- [ ] Browser tests cover these
