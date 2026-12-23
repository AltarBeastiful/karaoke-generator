# 05: Separate an existing karaoke again

**What to build:** A finished karaoke can be separated with another model, including back to the current one, keeping lyrics, timing and edits. It is a queued action of its own: new tracks, then a re-render.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] The model is chosen from the list or the API
- [ ] The video re-renders afterwards, and the timing document is unchanged
- [ ] The earlier video and tracks stay until the new ones are ready, also after a failure or cancel
- [ ] The details show the new model
- [ ] Refused while the karaoke is queued or running
- [ ] The preview and its editor play the new tracks

Spec: [better separation](../spec.md)
