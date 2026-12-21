# 03: Break bar in the preview page

**What to build:** The preview page shows the break bar at the same times as the video and hides the lyrics while it runs, so a video maker can trust the preview. See the [spec](../spec.md).

**Blocked by:** 01 (Break bar in the video), 02 (Turning the break bar off).

**Status:** resolved

- [x] The page gets its break times from the same Python computation as the video; the rule is not rewritten in JavaScript
- [x] The times reflect the job's current timing document each time the page is loaded
- [x] While a bar runs the lyrics are hidden, and they return when it ends, also after seeking
- [x] With `break_bar` off, the page behaves as it does today
- [x] An API test checks the page carries the video's break times, and none with the option off
- [x] Hiding, filling and seeking checked in a browser
