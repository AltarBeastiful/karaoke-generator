# 05: Separate an existing karaoke again

**What to build:** A finished karaoke can be separated with another model, including back to the current one, keeping lyrics, timing and edits. It is a queued action of its own: new tracks, then a re-render.

**Blocked by:** 01

**Status:** resolved

- [x] The model is chosen from the list or the API
- [x] The video re-renders afterwards, and the timing document is unchanged
- [x] The earlier video and tracks stay until the new ones are ready, also after a failure or cancel
- [x] The details show the new model
- [x] Refused while the karaoke is queued or running
- [x] The preview and its editor play the new tracks

Spec: [better separation](../spec.md)

## Answer

Built: "Separate again" in the list and `POST /jobs/{id}/separate`. Not run with real models or ffmpeg.
