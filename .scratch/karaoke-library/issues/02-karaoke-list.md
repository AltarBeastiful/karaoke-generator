# 02: Karaoke list page

**What to build:** A page listing every karaoke, newest first, from which the owner can download its video, open its preview or delete it. See the "The list" decisions in `../spec.md`.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Each entry shows title (or the uploaded file's name, or "untitled"), artist, date, status (with stage while running) and flagged-word count
- [x] The list updates by itself while something is queued or running
- [x] Download and preview links work on a server with an access key
- [x] Delete asks for confirmation first
- [x] The upload form and the list link to each other
- [x] The page fits a phone screen
- [x] Browser test covers the entries, the links carrying the key and the delete confirmation

## Answer

Implemented and merged into `main`; 215 tests pass.
