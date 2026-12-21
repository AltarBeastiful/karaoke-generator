# 02: Turning the break bar off

**What to build:** A video maker can turn the break bar off from the web upload form, the API or the command line. It is on by default, and the job remembers the choice when re-rendered. See the [spec](../spec.md).

**Blocked by:** 01 (Break bar in the video).

**Status:** resolved

- [x] `break_bar` is a job option, on by default, including for jobs saved before it existed
- [x] The API accepts `break_bar` when creating a job and returns it with the job's options
- [x] Unchecking it in the web upload form sends an explicit off value (an unchecked checkbox alone sends nothing)
- [x] The command line has a flag to turn it off for one song
- [x] With it off, the video has no bar and everything else is unchanged, including after a re-render
- [x] The README's API and command-line descriptions mention the option
