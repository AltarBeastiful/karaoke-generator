# 04: Failures and leftovers are cleaned up

**What to build:** Nothing piles up from processing: the decoded copy of a song goes as soon as processing ends, and a karaoke that never produced a video is removed after 7 days. See the "Cache clean-up" decisions in `../spec.md`.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] The decoded copy is removed after success and after failure, including existing leftovers
- [x] A failed karaoke with no video is removed entirely after 7 days; the age is a server setting
- [x] A karaoke that has a video is never removed, even if its latest re-render failed
- [x] Queued and running karaoke are never touched
- [x] Clean-up runs at startup and periodically
- [x] API tests run the clean-up at a chosen time

## Answer

Implemented and merged into `main`; 215 tests pass.
