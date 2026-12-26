# 03: Sing with a vocal volume slider

**What to build:** **Sing** on the list opens the player: the preview, with its own play and seek controls and a vocal volume from 0 to 100 %. The two tracks are mixed by the player and stay in step.

**Blocked by:** 02

**Status:** resolved

- [x] The list's **Preview** button reads **Sing**
- [x] The vocal volume starts at 0 and is remembered on the device for all songs
- [x] It does not change the video's guide vocal
- [x] Marking words while listening, and the other shortcuts of the preview, still work
- [x] Edit timing plays as before
- [x] With test tones as tracks, a browser test measures that the slider changes what is heard
- [x] Fits a phone

## Answer

The sing-along player mixes the two tracks itself (Web Audio), with a remembered vocal volume. Tested with tones; not tried on a phone.
