# 02: Side panel with labelled controls

**What to build:** On a computer the editor has the lyrics on the left and a panel that stays in view on the right, with a section per kind of control: Selected word, Playback, To check, Unsaved changes. Keyboard controls are advertised on the buttons themselves. A phone keeps its bottom dock with the new labels. See user stories 40, 45-52 of the spec.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The four sections are shown on a wide screen; Unsaved changes holds Undo and Save for now
- [x] "Tap" is renamed "Start word now"
- [x] "Line earlier" and "Line later" buttons move the whole line, like Shift and the arrows
- [x] Each button with a key shows it as a keycap; a "?" button opens the full list of keyboard controls; the faded help line is gone
- [x] Touch screens show no keycaps and no "?", and keep the bottom dock
- [x] Existing edit mode browser tests are updated and pass, including at phone size

## Answer

Side panel with four sections and keycaps; a phone keeps its bottom dock.
