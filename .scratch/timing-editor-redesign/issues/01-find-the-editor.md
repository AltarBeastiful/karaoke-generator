# 01: Find the editor and get back

**What to build:** From the list of karaoke I can see that timing can be edited: a pencil icon beside Preview opens the preview page already in edit mode, and so does the "N to check" text. On that page the button at the top right says what it does: "← Back to preview" in the editor, "Edit timing" in the preview. See user stories 1-9 of the spec.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Every karaoke with a Preview link also has a pencil icon link, named "Edit timing" on hover and to screen readers
- [x] The pencil icon opens the page in edit mode; Preview still opens the plain preview
- [x] "N to check" opens the editor when the karaoke has a player page
- [x] With an access key set, the pencil icon works like the Preview link
- [x] The top-right button label follows the mode, and going back keeps unsaved changes without asking
- [x] Browser tests cover both links and the label

## Answer

Pencil link and "N to check" open the page with #edit; the top-right button label follows the mode.
