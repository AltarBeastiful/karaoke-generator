# 06: Align again

**What to build:** An "Align again" button places the unpinned words around the pinned ones and shows the result as unsaved changes. See the spec's "Aligning with pins", "Server" and "The page", and stories 35-48 and 63.

**Blocked by:** 05

**Status:** ready-for-agent

Spec: [../spec.md](../spec.md)

- [ ] Pinned starts are kept exactly and words between two pins stay between them; with no pins the result is that of a new karaoke (tested with made-up emissions)
- [ ] Too many letters for a stretch is an error that names the words on either side
- [ ] The server takes the page's document, queues the work ahead of songs not yet started, and returns the result separately without touching stored timing, video or review list
- [ ] It is refused when a save would be; cancel and failure leave the karaoke's status as it was
- [ ] The page shows queued or progress, locks editing, keeps playback, offers Cancel and warns before closing
- [ ] The result is one undo step and one entry in the unsaved list; earlier unsaved edits are kept; hand-set ends of pinned words are kept
- [ ] Words the aligner is unsure of are flagged, and realigned words lose old flags
- [ ] HTTP API and browser tests with a stubbed aligner
