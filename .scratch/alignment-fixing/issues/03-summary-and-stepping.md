# 03: Say what a re-time did

Spec: [../spec.md](../spec.md)

**What to build:** A short hint by **Align again** says it re-times every word that is not pinned. After a re-time a summary says what moved, and Previous change and Next change buttons step through it, in place of the "Aligned again" entry of the unsaved changes list. Spec stories 1 to 3 and 21.

**Blocked by:** 01

**Status:** resolved

- [x] The hint is shown by Align again
- [x] The summary gives words moved, lines touched and moves of more than 0.5 s
- [x] Previous change and Next change select the changed words and bring them into view
- [x] The "Aligned again" list entry is gone; other unsaved changes are listed as before, and Undo and Discard behave as before
- [x] Browser tests cover the summary and the buttons

## Answer

Built on branch `alignment-fixing` and merged into `main`, with the code review fixes in 28c8c0c.
