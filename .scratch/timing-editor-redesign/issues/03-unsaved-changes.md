# 03: See what is unsaved

**What to build:** I always know how many words have unsaved changes and which. The Unsaved changes section counts them and lists each with its old and new times; clicking an entry jumps to the word. I can discard them all, and the preview reminds me they exist. See user stories 10-20, 25-29, 52, 53 of the spec, and "Unsaved change" in the glossary.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] The count is of words, worked out by comparing with what was last saved, not from the undo history
- [ ] A word put back to its saved values leaves the list; an end the server recalculated is not a change of its own
- [ ] Words pushed by a tap and words confirmed as right are counted and listed
- [ ] Clicking an entry selects the word and brings it into view
- [ ] Changed words are marked in the lyrics, differently from flagged words
- [ ] Saving, rendering and ready are shown next to Save; a failed save or render says why and keeps the list
- [ ] After a successful save the list is empty, except for changes made while the save was on its way
- [ ] Discard asks to confirm, reverts everything and empties the undo history
- [ ] The preview shows the count with Save and Discard, and says lines appear and disappear as last saved
- [ ] Closing the page with unsaved changes still warns
- [ ] On a phone, tapping the count opens the list
- [ ] Browser tests cover the count, the list, the jump, discard and save
