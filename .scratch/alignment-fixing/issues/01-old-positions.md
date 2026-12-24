# 01: Show old positions after a re-time

Spec: [../spec.md](../spec.md)

**What to build:** After **Align again**, the timeline shows where the words were: a row of word blocks per version (Saved, Mine, Re-timed) over one sound wave, so I can see how far each word moved. A gear icon opens the editor's settings, where I can hide the Saved or Mine row. Spec stories 4 to 11, 19, 20 and 22.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] After a re-time, the Re-timed row and any row that differs from it are shown and named; identical rows are not
- [x] Words are matched across versions by their earlier selves, also when the re-time divides lines differently
- [x] All rows share one sound wave, and the timeline takes a list of rows so that more waves can be tried later
- [x] On a phone the extra rows cost little height and the timeline stays usable
- [x] The gear icon hides the Saved or Mine row, and the browser remembers it
- [x] The rows stay until Save, Discard or the next re-time, which compares against what there was just before it
- [x] Browser tests with the stubbed aligner cover the rows and the settings

## Answer

Built on branch `alignment-fixing` and merged into `main`, with the code review fixes in 28c8c0c.
