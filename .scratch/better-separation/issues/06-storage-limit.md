# 06: 40 GB storage limit

**What to build:** A limit on everything the app stores replaces the 30-day clearing of vocals and instrumental. They are cleared only when space runs out, and nothing that cannot be remade is removed automatically.

**Blocked by:** 01, 04

**Status:** ready-for-agent

- [ ] The limit is 40 GB by default and settable in the environment; the days-unused setting is gone, and failed karaoke are still removed after 7 days
- [ ] Cleared in this order, least recently used first within each: htdemucs tracks, the better models' tracks, uploaded tracks
- [ ] Queued and running karaoke are left alone; videos, uploaded songs and timing are never removed automatically
- [ ] Cleared tracks are remade with the model that made them
- [ ] A karaoke whose uploaded tracks were cleared says so and offers uploading them again
- [ ] New uploads are refused with a message when what cannot be cleared reaches the limit
- [ ] The list shows how much of the limit is used
- [ ] The deployment and main READMEs describe the new rule

Spec: [better separation](../spec.md)
