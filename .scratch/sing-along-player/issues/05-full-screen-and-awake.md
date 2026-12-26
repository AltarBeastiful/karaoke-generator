# 05: Full screen and screen kept awake

**What to build:** The singer can put the player full screen, and the screen stays on while the song plays.

**Blocked by:** 03

**Status:** resolved

- [x] Full screen keeps the lyrics and controls usable, and can be left
- [x] The screen is kept awake while playing and released when paused
- [x] Where the browser cannot do either, the player works as before

## Answer

Full screen button and screen wake lock. The wake lock is stubbed in tests; neither was tried on a phone.
