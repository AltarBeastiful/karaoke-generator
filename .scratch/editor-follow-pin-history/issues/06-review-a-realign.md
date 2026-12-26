# 06: Keep hand edits through a realign, and make its changes reviewable

**What to build:** aligning again warns before it can replace work done by hand, stops reporting tiny moves as changes, and lets the owner step through the real changes, biggest first. See the spec's "Follow-up: reviewing a realign".

**Blocked by:** 01 (Keep a timing history), 05 (Pin changed).

**Status:** resolved

- [x] With unpinned hand edits, saved or not, Align again first says how many and offers **Pin them and align** (default), **Align anyway** and **Cancel**
- [x] With none, it runs at once
- [x] Pin changed is renamed **Pin my edits** and also pins saved hand edits: ends set by hand and starts a person moved
- [x] Pushed words and words moved only by a re-time or a version switch are not counted or pinned
- [x] After Align again, a start or end that moved by 0.05 s or less keeps its previous time and is not a change; words stay in order
- [x] Previous and next change cover ends as well as starts, biggest move first, and say which and how much
- [x] Tested through the browser tests and the server's tests for aligning again

## Answer

Built in 922a033, with review fixes in 3f95acf. A saved hand-set start stops counting once a saved re-time has replaced it. Songs realigned and saved before this have no record of that, so there it still counts.
