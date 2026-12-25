# 03: Upload the Karaoke version

**What to build:** a finished karaoke whose guide vocal is off has **Upload to YouTube**. A dialog offers the title, filled in as `Artist - Title (Karaoke)`, and Public (preselected) or Private. The list shows the upload's progress, then a link to the video. The stored video is uploaded as it is, with a short description, the Music category and "not made for kids". Start by letting the queue treat uploading as it treats aligning again: it leaves the karaoke's status as it found it and keeps its error apart. A karaoke with a guide vocal is refused with the reason until 04.

**Blocked by:** 02

**Status:** resolved

- [x] The request takes a list of named versions, each with its title, and the visibility
- [x] Uploads go ahead of songs not yet started, show how far they are and can be cancelled
- [x] Success, failure and cancel all leave the karaoke and its video as they were
- [x] The link, title, visibility, time and which making of the video it came from are recorded as soon as YouTube accepts it
- [x] A restart finishes an interrupted upload and never repeats a recorded one
- [x] Failures are shown in plain words, including YouTube's daily limit and a connection Google no longer accepts
- [x] Titles over 100 characters or with `<` or `>` are refused in the browser and on the server; the default is shortened to fit and is sensible without an artist or title
- [x] API and browser tests with the stand-in
- [x] With the real module, one Private upload to the owner's channel is checked by hand (needs 01)
- [x] README describes the button and the route

## Comments

- **The hand check against real Google has not been done**: it needs 01. It is the only thing left, hence `ready-for-human`. The real module's upload is tested with Google's addresses answered locally (`tests/test_youtube_google_upload.py`); no test reaches Google.
- A resumed upload skips what is recorded because each record and the removal of that version from the job's `upload_request` are one write. A stop between YouTube accepting the video and that write would still send it again.
- A karaoke whose re-render failed still has its earlier video, and that is what gets uploaded (the spec refuses only a queued or running karaoke, or one with no video).
- Uploading a version again replaces its recorded link; the earlier video stays on the channel.

2026-12-25: the owner confirmed that uploading to their channel works.
