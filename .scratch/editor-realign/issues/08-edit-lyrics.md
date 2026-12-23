# 08: Edit lyrics

**What to build:** An "Edit lyrics" text box adds, removes and corrects words; applying it aligns again, unsaved until Save. Spec stories 3 and 49-60.

**Blocked by:** 06, 07

**Status:** resolved

Spec: [../spec.md](../spec.md)

- [x] The box holds one sung line per line, blank lines between sections; Space types a space there
- [x] Applying a change aligns again; closing without applying, or with unchanged text, does nothing
- [x] Unchanged words keep timing, pin and hand-set end going into the alignment; new words come out flagged
- [x] Refused lyrics say why, and the typed text is kept after a refusal, cancel or failure
- [x] Added and removed words are counted and listed; one undo brings back the old lyrics and timing
- [x] While words differ from what is saved, the preview shows the karaoke as last saved and says so
- [x] Save, then reload, shows the new lyrics; covered by browser tests

## Answer

Built on branch `editor-realign` and merged into `main`, with the code review fixes in c6cd427.
