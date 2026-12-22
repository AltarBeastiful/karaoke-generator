# 04: Tap to time

**What to build:** While the song plays, the video maker presses Space as each word is sung, and can tap a whole phrase in one pass. See `../spec.md`, "Editing behaviour in the page".

**Blocked by:** 02, 03

**Status:** ready-for-agent

- [ ] Space sets the selected word's start and selects the next word while the song keeps playing, without replaying
- [ ] The tap is moved earlier by 0.1 s of listener's time (0.05 s of song at half speed)
- [ ] The correction can be changed on the page and is remembered by the browser
- [ ] A tap past neighbours pushes them just far enough to keep order and 0.12 s spacing, within the song's bounds
- [ ] Pushed words get a "pushed" flag and lose their checked mark
- [ ] A tapped word is checked and loses its flags
- [ ] One undo reverses a tap together with the words it pushed
- [ ] API and Playwright tests cover tapping, pushing and saving
