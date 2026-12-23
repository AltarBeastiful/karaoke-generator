# 06: Sound wave on the timeline

**What to build:** The sound wave of the vocals is drawn behind the word blocks, so I can see where a word starts. The server works out its outline, so the page downloads no extra audio. I can hide it. See user stories 41-44 of the spec.

**Blocked by:** 05

**Status:** resolved

- [x] A new route returns one peak loudness value of the vocals per 10 ms, and asks for the access key like a karaoke's other routes
- [x] A missing vocals file gives a clear error, and the timeline then works without the wave
- [x] The page fetches it once and does not download or decode the vocals audio to draw it
- [x] A "Sound wave" switch under Playback is on by default and remembered by the browser
- [x] API tests cover the length, a silent and a loud stretch, the key and the missing file; a browser test covers the switch

## Answer

GET /jobs/{id}/wave returns one peak per 10 ms; drawn behind the blocks, with a remembered switch.
