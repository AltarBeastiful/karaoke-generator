# Web redesign: the setlist, a visible queue and a compact form

Status: ready-for-agent

## Problem Statement

The site opens on the upload form, and my karaoke are a link away. When a song is processing I see only a word such as "separating": not how far it is, how long it has run, or which songs are waiting behind it. I cannot stop a job I started by mistake, and a quick re-render waits behind every song queued before it. The upload form stacks everything in one tall column, and both pages look plain.

## Solution

The site opens on the setlist: the karaoke being processed at the top, then the waiting ones in order, then the finished ones. The running one shows its steps, how far the current step is and the time elapsed, and its title fills amber as the step progresses, like a sung word. Anything waiting or running can be cancelled, and a re-render goes ahead of songs that have not started. A "New karaoke" button opens a form that fits one desktop screen, with the lyrics beside the options and the video options folded away. The browser remembers the access key.

## User Stories

1. As the owner, I want the site to open on my list, so that I see my karaoke and what is running without a click.
2. As the owner, I want a "New karaoke" button on the list, so that the form is one click away.
3. As the owner, I want a way back to the list from the form, so that I can leave without submitting.
4. As the owner, I want old links to the list and links carrying the access key to keep working, so that my bookmarks survive.
5. As the owner, I want the browser to remember the access key, so that I type it once.
6. As the owner, I want to be asked for the key when it is missing or wrong, so that I can fix it on the page I am on.
7. As the owner, I want the running karaoke shown large at the top, so that I see at a glance what the server is doing.
8. As the owner, I want its steps shown in order, with finished ones in pale mint green, the current one in bold amber and later ones grey, so that I know where it is.
9. As the owner, I want the AI review steps listed only when that karaoke uses the review, so that the steps match what will happen.
10. As the owner, I want a percentage and a bar for the current step when it can be measured, so that I can judge the wait.
11. As the owner, I want no percentage for a step that cannot be measured, so that I am never shown a made-up number.
12. As the owner, I want the elapsed time of the running job, so that I notice one that is stuck.
13. As the owner, I want the running title to fill amber with the step's progress, so that the page feels like the karaoke it makes.
14. As the owner, I want the waiting karaoke numbered in the order they will run, so that I know when mine starts.
15. As the owner, I want only one job processed at a time, so that the server does not run out of memory.
16. As the owner, I want a re-render after a timing edit to run before songs that have not started, so that a one-minute job is not stuck behind long ones.
17. As the owner, I want a re-render never to interrupt the running job, so that no work is thrown away.
18. As the owner, I want the queue to keep its order after a server restart, so that nothing jumps or disappears.
19. As the owner, I want to cancel a waiting job, so that a mistake costs nothing.
20. As the owner, I want to cancel the running job, so that a long mistake does not block everything.
21. As the owner, I want to confirm before the running job is cancelled, so that a stray click does not throw away work.
22. As the owner, I want a cancelled re-render to keep the earlier video and my saved timing, so that cancelling loses nothing.
23. As the owner, I want a cancelled new karaoke to show as cancelled with a delete button, so that I know it stopped and can clear it.
24. As the owner, I want the page to update by itself while anything is queued or running, so that I do not reload it.
25. As the owner, I want finished karaoke newest first with title and artist, so that I find the one I want.
26. As the owner, I want a karaoke without a title to show its file name, so that none is anonymous.
27. As the owner, I want Download and Preview on each finished karaoke, so that the usual actions are one click away.
28. As the owner, I want details and delete behind a "more" button, so that rows stay calm.
29. As the owner, I want delete to ask first, so that I never lose a karaoke by accident.
30. As the owner, I want to see how many words are to check, so that I know which karaoke need attention.
31. As the owner, I want failed karaoke to show what went wrong, and a skipped AI review to say why, so that I can act on it.
32. As the owner, I want an empty list to invite me to make my first karaoke, so that the first visit is clear.
33. As the owner, I want the lyrics box beside the options on a wide screen, so that the form fits without scrolling.
34. As the owner, I want to drop a song onto the form or click to choose it, so that adding it is easy.
35. As the owner, I want title and artist side by side, so that they take one row.
36. As the owner, I want the lyric finder to work as it does today, so that the redesign loses nothing.
37. As the owner, I want guide vocal as buttons showing every choice, so that I pick with one click.
38. As the owner, I want the AI review tick to stay visible and ticked by default, so that I can spare my usage limit for one song.
39. As the owner, I want resolution, background and break bar folded under "Video options", so that the form shows what I usually change.
40. As the owner, I want to see the default background under "Video options", so that I know what the video will look like.
41. As the owner, I want to choose another background and see it there before submitting, so that I pick the right image.
42. As the owner, I want to go back to the default background, so that a wrong pick is undone.
43. As the owner, I want no rights checkbox, so that I do not repeat what users of this URL have already agreed to in writing.
44. As the owner, I want submitting to show the upload and then take me to the list with my song in the queue, so that I see it was accepted and when it will run.
45. As the owner, I want errors shown on the form with everything I typed kept, so that I can correct and resubmit.
46. As the owner on a phone, I want both pages to fit one column, so that I can use them anywhere.
47. As a keyboard user, I want every control reachable with visible focus, so that the pages work without a mouse.

## Implementation Decisions

**Look**

- The chosen design is "A, Setlist" from the prototype, on branch `prototype/web-redesign` (`.scratch/web-redesign/prototype-mockups.html`, only the A views and their later changes are decisions).
- Dark purple and amber: background `#17101f`, surface `#231833`, line `#3d2e58`, text `#f6f0e6`, muted `#ad9fc2`, amber `#ffc840`, finished step `#c3e8c0`. Finished steps carry no check mark.
- Headings in Bricolage Grotesque, text in Inter. The app serves the font files itself, so the pages ask nothing of a third party.
- No build step: plain HTML, CSS and script, as the preview page is.

**Pages**

- `/` is the list, `/new` is the form, `/list` still reaches the list.
- The key from `?key=` or typed by the owner is remembered in the browser and used on both pages and in their download and preview links.
- The form still sends `rights_confirmed=true`; the API keeps requiring it, so command-line and script callers are unchanged.
- The default background shown on the form is served by the app and made by the same code that makes the video's, so the two cannot drift apart.

**Queue**

- The job store owns an explicit queue with one worker, in place of the plain thread pool: first in, first out, except that re-renders go ahead of waiting runs and rebuilds. A restart restores that order.
- A job reports what the page needs: when it started, its place in the queue, its current step and, when known, the fraction of that step done.
- The progress callback given to a runner takes the step and an optional fraction. Separation reports from Demucs' per-segment callback, alignment from its chunks, rendering from ffmpeg's progress output. Decoding and the AI review report no fraction.
- Frequent progress reports must not change a karaoke's `updated` time or rewrite its file on every segment, since clean-up and the list's details go by it.

**Cancelling**

- A new route cancels a queued or running job; cancelling a job that is neither is refused.
- Cancelling is cooperative: the next progress report raises, and the steps that run another program (ffmpeg, the AI review command) stop that program. A step that reports rarely may take a moment to stop, and the page says "cancelling".
- A cancelled first run ends as cancelled and is cleaned up like a failed one with no video. A cancelled re-render or rebuild puts back the outcome the karaoke had before; saved timing edits stay.
- Cancelling never leaves a half-written video, stem or cache entry.

## Testing Decisions

- A good test drives the app the way the browser or a script does and checks what comes back or what is on screen, not how the queue or the page is built.
- The main seam is the existing one: the app created with stand-in runners, as in the API tests, with a gate to hold a job mid-run. It covers order, re-renders jumping ahead, restart, cancelling, reported step and fraction, and the new routes.
- The pages are tested in a real browser against a running app without the models, as the preview editor's tests are: the key being remembered, the queue updating, cancel with its confirmation, the folded video options, the background preview and reset, and submit landing on the list. Also a phone-width layout check.
- Fractions and cancelling inside the real steps are tested where those steps already are (media and pipeline tests), with ffmpeg and without the models.

## Out of Scope

- The better separation model and the Fast/Best choice (the form has no separation control until then), redoing separation of an existing karaoke, and the command that separates on your own computer.
- The 40 GB storage limit and the usage line shown in the mock-up.
- Search and a "To check" filter on the list.
- Restyling the preview and timing editor page.

## Further Notes

- Two choices here were not discussed and are open to change: what a cancelled new karaoke turns into (story 23), and submitting going straight to the list instead of showing progress on the form (story 44).
- The times shown in the mock-up are invented.
