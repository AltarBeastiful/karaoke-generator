# 08: Edit lyrics

**What to build:** An "Edit lyrics" text box adds, removes and corrects words; applying it aligns again, unsaved until Save. Spec stories 3 and 49-60.

**Blocked by:** 06, 07

**Status:** ready-for-agent

Spec: [../spec.md](../spec.md)

- [ ] The box holds one sung line per line, blank lines between sections; Space types a space there
- [ ] Applying a change aligns again; closing without applying, or with unchanged text, does nothing
- [ ] Unchanged words keep timing, pin and hand-set end going into the alignment; new words come out flagged
- [ ] Refused lyrics say why, and the typed text is kept after a refusal, cancel or failure
- [ ] Added and removed words are counted and listed; one undo brings back the old lyrics and timing
- [ ] While words differ from what is saved, the preview shows the karaoke as last saved and says so
- [ ] Save, then reload, shows the new lyrics; covered by browser tests
