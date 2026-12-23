# 03: Upload your own tracks with a new karaoke

**What to build:** Vocals and an instrumental made with any tool can be attached to a new karaoke, on the form or through the API, and the server skips separation.

**Blocked by:** None (can start immediately)

**Status:** needs-triage

**Deferred** by the owner on 2026-12-23: Modal is used for now. Do not start it without being asked.

- [ ] Both files are needed, or neither
- [ ] A track more than 1 s longer or shorter than the song is refused with a message
- [ ] Any audio format the song upload accepts is accepted
- [ ] Two uncompressed WAV tracks of the longest song fit under the app's and the reverse proxy's limits
- [ ] The video, preview and downloads use the uploaded tracks, and they are never shared through the stem cache
- [ ] The README recommends UVR 6 on Windows and Mac and UVR5-UI on Linux with NVIDIA, and says UVR 5.6 cannot run Kim or Duality

Spec: [better separation](../spec.md)
