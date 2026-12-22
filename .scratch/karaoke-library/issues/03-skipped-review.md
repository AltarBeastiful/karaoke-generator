# 03: Review on by default, and skipped reviews shown

**What to build:** The form's AI review box is ticked by default. When the review cannot run, the video is still made and the list says the review was skipped and why.

**Blocked by:** 01, 02.

**Status:** resolved

- [x] The box is ticked on the web form and can be unticked; API and command-line defaults stay off
- [x] A missing command, timeout, login error or usage limit still produces the video
- [x] The reason is recorded on the karaoke and shown in the list
- [x] A proposal rejected by the existing checks does not count as a skipped review
- [x] Tested with a fake review command

## Answer

Implemented and merged into `main`; 215 tests pass.
