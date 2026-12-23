# 05: Timeline for a word's start and end

**What to build:** The selected word and its neighbours are drawn as blocks over a few seconds, with a moving playhead. I drag the word's edges to set its start and end, or step them exactly. It replaces the Earlier, Later, Shorter and Longer buttons. See user stories 30-39, 54 of the spec.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Dragging the left edge sets the start and the right edge the end; a drag stops at neighbouring words and never pushes them
- [ ] Letting go replays the line; a whole drag is one undo step and marks the word checked
- [ ] Start and end each have ◀ ▶ buttons of 50 ms, the arrow keys keep their meanings, and Alt makes every step 10 ms
- [ ] Alt with left or right does not go back or forward in the browser
- [ ] The timeline zooms from about 8 s down to 1 s, and the selected word's start and end are written as numbers
- [ ] If the side panel is too narrow to drag precisely, the timeline goes across the full width above the lyrics
- [ ] On a phone it sits above the lyrics and dragging an edge does not scroll the page
- [ ] No library is added; browser tests cover dragging, stepping with and without Alt, stopping at a neighbour, and phone size
