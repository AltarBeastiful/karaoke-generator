# 03: Upload the Karaoke version

**What to build:** a finished karaoke whose guide vocal is off has **Upload to YouTube**. A dialog offers the title, filled in as `Artist - Title (Karaoke)`, and Public (preselected) or Private. The list shows the upload's progress, then a link to the video. The stored video is uploaded as it is, with a short description, the Music category and "not made for kids". Start by letting the queue treat uploading as it treats aligning again: it leaves the karaoke's status as it found it and keeps its error apart. A karaoke with a guide vocal is refused with the reason until 04.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] The request takes a list of named versions, each with its title, and the visibility
- [ ] Uploads go ahead of songs not yet started, show how far they are and can be cancelled
- [ ] Success, failure and cancel all leave the karaoke and its video as they were
- [ ] The link, title, visibility, time and which making of the video it came from are recorded as soon as YouTube accepts it
- [ ] A restart finishes an interrupted upload and never repeats a recorded one
- [ ] Failures are shown in plain words, including YouTube's daily limit and a connection Google no longer accepts
- [ ] Titles over 100 characters or with `<` or `>` are refused in the browser and on the server; the default is shortened to fit and is sensible without an artist or title
- [ ] API and browser tests with the stand-in
- [ ] With the real module, one Private upload to the owner's channel is checked by hand (needs 01)
- [ ] README describes the button and the route
