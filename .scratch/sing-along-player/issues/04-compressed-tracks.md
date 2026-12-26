# 04: The player loads compressed tracks

**What to build:** The player starts much sooner on mobile data: the server makes compressed copies of the two tracks on first request.

**Blocked by:** 03

**Status:** resolved

- [x] The copies are a few MB for a 4-minute song
- [x] They are cleared with the tracks and made again when needed
- [x] The vocals and instrumental are still in step

## Answer

`instrumental.mp3` and `vocals.mp3`, 128 kbps, made on first request (about 3.8 MB each for 4 minutes). The padding was checked in Chromium only.
