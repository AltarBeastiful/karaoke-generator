# 05: Old cached files are cleared and rebuilt

**What to build:** Vocals and instrumental unused for 30 days are cleared, and rebuilt by themselves when the owner opens the preview. See the "Cache clean-up" and "Rebuilding" decisions in `../spec.md`.

**Blocked by:** 04.

**Status:** resolved

- [x] Making, previewing, saving a timing edit and re-rendering restart the 30 days; listing and downloading do not; the age is a server setting
- [x] Clearing includes the shared stem cache entry, kept while any karaoke sharing it was used recently
- [x] Video, uploaded song, lyrics, timing, subtitles, options and background are kept
- [x] Opening the preview of a cleared karaoke queues one rebuild, says so, and continues into the preview when done
- [x] Rebuilding changes neither timing nor video
- [x] A failed rebuild says why and can be retried; one interrupted by a restart is queued again
- [x] Deleting a karaoke also frees its cache entry unless another karaoke shares it

## Answer

Implemented and merged into `main`; 215 tests pass.
