# 04: Add With vocals, and render for upload

**What to build:** the dialog has a tick box for **Karaoke** and one for **With vocals**, both ticked, each with its own title. With vocals is the same video with the vocals at full volume. A karaoke with a guide vocal can now be uploaded too: its Karaoke version is instrumental only. Videos made for uploading are rendered at the karaoke's resolution and with its look, and removed afterwards. The karaoke's own video is never replaced. The GLOSSARY gains the word for a version if one is needed.

**Blocked by:** 03

**Status:** resolved

- [x] Both versions, or either alone, can be uploaded, each as its own video
- [x] Karaoke has no vocals whatever the guide vocal setting; With vocals has them at full volume
- [x] Cleared vocals and instrumental are made again first, by the same model
- [x] When one version fails or the upload is cancelled, the other keeps its link, and the failed one can be uploaded alone
- [x] No rendered file for uploading is left after success, failure, cancel or a restart
- [x] API tests tell which sound went into each uploaded video; browser test of the tick boxes
