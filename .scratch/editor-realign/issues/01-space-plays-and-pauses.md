# 01: Space plays and pauses

**What to build:** In edit mode Space plays and pauses, and a large play and pause button showing its keycap says so. "Start word now" moves to S. Spec stories 1-7.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

Spec: [../spec.md](../spec.md)

- [ ] Space plays and pauses whichever button or control has focus, and never presses it
- [ ] A large play and pause button beside the timeline shows the Space keycap and follows the player's state; on a phone it is among the bottom buttons
- [ ] S starts the selected word as Space did; single-letter keys do nothing while a text field has focus
- [ ] The browser's audio bar stays, and the list of keyboard controls is updated
- [ ] Browser tests that tapped with Space use S, and new ones cover play and pause and focus
