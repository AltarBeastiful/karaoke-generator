# 02: Follow the playhead again

**What to build:** when the song plays out of the timeline's view, a small icon button on the timeline's bar brings the view back to the playhead and follows it again, without moving the song. **F** does the same. An edit's replay still leaves the view on the word. See the spec's "Following" stories and decisions.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] The button shows only while the editor is open, the song plays, the timeline is not following and the playhead is outside its view
- [x] A click or F brings the playhead into view and the sung line into view in the lyrics, keeps the song's position and playing state, and follows until the next scroll or edit
- [x] F works whenever the editor is open, shown button or not
- [x] The button has an accessible name, a colour of its own, covers nothing, and nothing moves when it appears
- [x] F is in the list of keyboard controls
- [x] Works on a phone's layout too
- [x] Tested through the browser tests

## Answer

Built in a98b5bf, with review fixes in 06a6c30.
