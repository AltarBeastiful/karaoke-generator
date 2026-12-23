# 04: One tap per line

**What to build:** L, and a "Start line now" button, start the current line and select the first word of the next. Spec stories 8-11.

**Blocked by:** 01

**Status:** resolved

Spec: [../spec.md](../spec.md)

- [x] One press sets the start of the selected word's line's first word and selects the next line's first word
- [x] Overtaken words are pushed and flagged; the reaction correction applies
- [x] One press is one undo step
- [x] The button is in the panel and in the phone's bottom buttons, and the list of keyboard controls names L

## Answer

Built on branch `editor-realign` and merged into `main`, with the code review fixes in c6cd427.
