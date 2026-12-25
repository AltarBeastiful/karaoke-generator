# 05: Keep track of what's already on YouTube

**What to build:** a link is marked as out of date once its karaoke's video has been made again, after a timing edit or separating again. The dialog warns before uploading a version that is already on YouTube. Deleting a karaoke that has uploads says its YouTube videos stay. The app never deletes or changes anything on the channel.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] Saving a timing edit and separating again mark earlier links as out of date; a failed or cancelled render does not
- [ ] The warning is shown per version already uploaded, and a new upload replaces its recorded link
- [ ] The delete confirmation mentions the YouTube videos only when there are any
- [ ] The links and marks can be used on a phone
- [ ] API and browser tests
