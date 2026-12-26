# 07: Make the video in the saved key

**What to build:** When the saved key differs from the video's, the player and the list offer **Make video in this key**, which replaces the video. Both YouTube upload versions are made in the saved key.

**Blocked by:** 06

**Status:** resolved

- [x] Instrumental and guide vocal are shifted and the length is unchanged
- [x] Key 0 renders as before
- [x] Any later render uses the saved key
- [x] An upload reuses the existing video only if its key and vocal level both match
- [x] Upload titles are as before

## Answer

**Make video in this key** re-renders with ffmpeg's `rubberband`; the video records its key. Checked with test tones, not by ear.
