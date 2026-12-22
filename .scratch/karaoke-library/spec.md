# Karaoke list, cache clean-up and AI review on the server

Status: ready-for-agent

## Problem Statement

The AI review is meant to use my Claude subscription, but on my server it does nothing: there is no Claude CLI there. Once a karaoke is made I have no page to find it again: I only have the links shown right after making it. And every karaoke keeps large files for ever, including a decoded copy of the song left behind when processing fails.

## Solution

The server runs the AI review with my Claude subscription, ticked by default on the form. A new page lists every karaoke, with links to download, preview and fix it, and a button to delete it. Karaoke are kept until I delete them. Only their bulky cached files are cleared after a while, and rebuilt by themselves when needed.

## User Stories

1. As the owner, I want the AI review to run on my server with my Claude subscription, so that I do not pay for API tokens.
2. As the owner, I want to set this up once with a long-lived token, so that I do not log in on the server again and again.
3. As the owner, I want the review ticked by default on the form, so that every song benefits without me remembering.
4. As the owner, I want to untick it for one song, so that I can spare my usage limit.
5. As the owner, I want the video to be made even when the review cannot run, so that an expired token or a usage limit never costs me a song.
6. As the owner, I want the list to say a review was skipped and why, so that I notice when the token needs renewing.
7. As the owner, I want a page listing every karaoke, newest first, so that I can find one I made earlier.
8. As the owner, I want each entry to show its title, artist and date, so that I can tell them apart.
9. As the owner, I want an entry without a title to show the uploaded file's name, so that no entry is anonymous.
10. As the owner, I want to see whether a karaoke is queued, running (and at which stage), done or failed, so that I know what is happening.
11. As the owner, I want the list to update while something is being processed, so that I do not reload the page.
12. As the owner, I want to see how many words are flagged, so that I know which karaoke still need a check.
13. As the owner, I want to download a karaoke's video from the list, so that I can sing it.
14. As the owner, I want to open its preview from the list, so that I can check or fix its timing.
15. As the owner, I want to delete a karaoke after confirming, so that I never lose one by a stray click.
16. As the owner, I want a link between the upload form and the list, so that I can move between them.
17. As the owner, I want the list protected by the same access key as everything else, so that strangers cannot see my songs.
18. As the owner on a phone, I want the list to fit the screen, so that I can use it anywhere.
19. As the owner, I want karaoke kept until I delete them, so that nothing I made disappears.
20. As the owner, I want the separated vocals and instrumental cleared 30 days after they were last used, so that disk use stays low.
21. As the owner, I want to open the preview or timing editor of an old karaoke and have those files rebuilt, so that every karaoke stays editable.
22. As the owner, I want to be told the files are being rebuilt and have the page carry on by itself, so that I do not think it is broken.
23. As the owner, I want rebuilding to leave my timing and video untouched, so that my corrections are safe.
24. As the owner, I want using a karaoke to restart its 30 days, so that songs I work on stay quick to open.
25. As the owner, I want the decoded copy of a song removed as soon as processing ends, even by failure, so that it does not pile up.
26. As the owner, I want a karaoke that never produced a video removed after 7 days, so that failures do not accumulate.
27. As the owner, I want a karaoke whose re-render or rebuild failed to be kept, so that a passing error never deletes a finished song.
28. As the owner, I want to change the 30 and 7 days with server settings, so that I can adjust to my disk.
29. As the owner, I want deleting a karaoke to free all its disk space, including cached files, so that deleting really helps.

## Implementation Decisions

**AI review on the server**

- The server image includes the Claude Code CLI (x86_64 and aarch64). It is logged in with `CLAUDE_CODE_OAUTH_TOKEN`, made with `claude setup-token` and kept in the server's env file next to the access key. No `ANTHROPIC_API_KEY`.
- Lyrics are user input, so the review command runs with all built-in tools turned off (`--tools ""`) and without saving sessions.
- The checkbox is ticked by default on the form. The API and command-line defaults stay off.
- "Could not run" (command missing, timeout, login or usage limit error) is recorded on the karaoke and shown in the list. A proposal that ran and was rejected by the existing checks is not a skipped review.
- The deployment notes that say the review does not work on the server are updated.

**The list**

- A new page served by the web app, plain HTML and script like the existing ones, built on the existing list, delete and file routes. It takes the access key the same way the other pages do (a field, or `?key=` in the link) and passes it on in its links.
- The uploaded file's name is stored with a new karaoke, for use when there is no title. Older ones without either show as untitled.

**Cache clean-up**

- Kept until deletion: video, uploaded song, lyrics, timing, subtitles, options, background.
- Cached: the separated vocals and instrumental, including the shared stem cache entry. Cleared 30 days after last use. Making, previewing, saving a timing edit and re-rendering count as use; listing and downloading the video do not.
- Identical songs share one cache entry; it goes only when no karaoke used it recently.
- The decoded copy of the song is removed whenever processing ends, by success or failure.
- A karaoke with no video whose processing failed is removed entirely after 7 days. One that has a video is never removed automatically.
- Clean-up runs at startup and periodically while the server runs. It never touches a queued or running karaoke.
- Two settings, in days: cache age (default 30) and failed age (default 7).

**Rebuilding**

- Opening the preview of a karaoke whose cache was cleared queues a rebuild in the same queue as other work: decode the uploaded song and separate it again. No alignment, no review, no re-render.
- The page shows that it is rebuilding, then continues into the normal preview. A second request while one is pending does not queue another.
- A failed rebuild says why and leaves the video and timing as they were; it can be retried.
- A rebuild interrupted by a restart is queued again, like other work.

## Testing Decisions

Good tests check what a person or API client can observe: which files can still be fetched, what the list shows, what is left on disk after clean-up. They do not check how the clean-up is organised.

Seams:

1. **The HTTP API** (the main one), with the model steps replaced by stubs as the existing tests do, plus a stub for rebuilding and a way to run the clean-up at a chosen time. Covers: what is cleared and kept at each age, failed versus finished karaoke, running ones untouched, rebuild on preview, delete freeing the cache, the skipped-review field.
2. **The list page in a real browser** with Playwright, like the existing edit-mode tests: entries shown, download and preview links carry the key, delete asks first.
3. **The review command**, replaced by a fake script as the existing review tests do: a failing command still yields a video and a recorded reason.

The server image and the real login are checked by hand: make one song with the review on and see that it ran.

## Out of Scope

- Herdr or any management of interactive Claude sessions.
- Replacing the app's access key with a login.
- Several users, or using the subscription for other people's songs.
- Retrying a failed karaoke from the list.
- Search, sorting or renaming in the list.
- Transposing, backing vocals and the other items on the backlog.

## Further Notes

- The human step: run `claude setup-token` and put the token in the server's env file.
- The token expires eventually; the skipped-review note in the list is how that shows.
- Rebuild time on the server was not measured; separation is the slow part.
- When this spec was written, the lyric finder and the move to the `second` server were uncommitted in the working tree. Start from a tree that has them.
