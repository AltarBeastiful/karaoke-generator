# Upload to YouTube

Status: ready-for-agent

## Problem Statement

To get a karaoke onto YouTube, its owner downloads the video, opens YouTube Studio, uploads it and types the title by hand. A second version with the singer's voice left in, to learn the song or sing along, cannot be had at all: the only video has the instrumental, with a quiet guide vocal at most.

## Solution

The owner connects their YouTube channel once, with a **Connect YouTube** button. From then on every finished karaoke has **Upload to YouTube**, which opens a small dialog: a tick box for each version, **Karaoke** (instrumental only) and **With vocals** (the vocals at full volume), Public or Private, and a title for each version that can be edited. Each ticked version becomes its own YouTube video. The list shows how far the upload is and then links to the videos.

One YouTube video with switchable audio tracks is not possible this way: YouTube's extra tracks are for other languages, are added by hand in YouTube Studio and, as far as we found, have no API.

## User Stories

1. As the owner, I want to connect my YouTube channel once with a button, so that I don't handle tokens or files by hand.
2. As the owner, I want the connection to survive restarts and deploys, so that I connect only once.
3. As the owner, I want to see that a channel is connected, so that I know uploading will work.
4. As the owner, I want to disconnect the channel, so that the app can no longer upload to it.
5. As the owner, I want to be told to connect again when Google no longer accepts the connection, so that I know how to fix a failed upload.
6. As the owner, I want a clear message when I refuse or close Google's consent page, so that I know nothing was connected.
7. As the owner, I want only someone with the API key to be able to connect, disconnect or upload, so that nobody else uses my channel or swaps it for theirs.
8. As the owner, I want the app without Google credentials to look as it does today, so that the command line and other installs are unaffected.
9. As the owner, I want **Upload to YouTube** on every finished karaoke, so that I can publish it without downloading it.
10. As the owner, I want to check and fix the timing before anything is uploaded, so that uploads happen only when I press the button.
11. As the owner, I want a tick box for **Karaoke** and one for **With vocals**, both ticked, so that the usual case takes one press.
12. As a singer, I want the Karaoke video to have the instrumental only, so that I hear just my own voice over it, whatever guide vocal the downloaded video has.
13. As a singer, I want the With vocals video to have the vocals at full volume and the same lyrics on screen, so that I can learn the song.
14. As the owner, I want to choose Public or Private, with Public selected, so that I can hold a video back when I want to.
15. As the owner, I want each title filled in as `Artist - Title (Karaoke)` or `Artist - Title (With vocals)`, so that I rarely type one.
16. As the owner, I want to edit each title before uploading, so that I can name the videos as I like.
17. As the owner, I want a sensible title when the karaoke has no artist or title, so that the dialog is never blank.
18. As the owner, I want a title that YouTube would refuse to be caught in the dialog, so that I don't wait for an upload to fail.
19. As the owner, I want a short description, the Music category and "not made for kids" set for me, so that I don't have to finish the videos in YouTube Studio.
20. As the owner, I want the list to show the upload's steps and how far each is, like any other work, so that I know it is going on.
21. As the owner, I want to cancel an upload, so that I can stop a mistake.
22. As the owner, I want a link to each uploaded video on its karaoke, so that I can open or share it.
23. As the owner, I want a version that uploaded to keep its link when the other fails or I cancel, so that nothing already done is lost.
24. As the owner, I want to upload a failed version on its own, so that the other isn't uploaded twice.
25. As the owner, I want a restart of the server to finish an upload without repeating a finished version, so that my channel gets no duplicates.
26. As the owner, I want the reason an upload failed in plain words, including YouTube's daily limit, so that I know what to do.
27. As the owner, I want a failed or cancelled upload to leave the karaoke and its video as they were, so that uploading is always safe to try.
28. As the owner, I want a link marked as out of date once its karaoke's video has been made again, so that I know YouTube still has the old one.
29. As the owner, I want to be warned before uploading a version that is already on YouTube, so that I don't make a duplicate by accident.
30. As the owner, I want the app never to delete or change anything on my channel, so that I stay in control of it.
31. As the owner, I want the videos made for uploading to be removed afterwards, so that they don't use up the storage limit.
32. As the owner, I want cleared vocals and instrumental to be made again when an upload needs them, so that older karaoke can be uploaded too.
33. As the owner, I want the dialog and links to work on a phone, so that I can publish from anywhere.
34. As someone setting up the server, I want the Google steps written down, so that I can do them once without guessing.

## Implementation Decisions

- **Only the channel is connected.** Google is not a way to sign in to the app; the API key keeps protecting it. Google's own Python libraries are used (`google-auth-oauthlib` for the consent flow, `google-api-python-client` for a resumable upload that reports progress), in the web app's dependencies and imported only when used. No PocketBase or other extra server.
- **One YouTube module** holds everything that talks to Google: the consent address, exchanging the returned code, and uploading one file with a title, description, visibility and progress. The app takes it as an argument, as it takes the separator, so that tests pass a stand-in.
- **Configuration**: the OAuth client ID and secret come from two environment variables. With either unset there is no button and the upload routes refuse.
- **Permission asked**: upload only (`youtube.upload`), with offline access so that there is a refresh token. The channel's name, if shown, comes from what an upload returns, not from a wider permission.
- **Stored connection**: the refresh token is kept in the data folder, readable by the app's user only, never logged and never returned by the API. Disconnecting deletes it.
- **API**:
  - connection status: whether uploading is set up and whether a channel is connected;
  - connect: returns the Google address the browser should go to;
  - callback: where Google sends the browser back. It takes no API key, and accepts only a single-use, short-lived `state` issued by a connect request that had the key. It ends on the list, saying how it went;
  - disconnect;
  - upload for one karaoke: the versions to upload, each with its title, and the visibility. Refused while the karaoke is queued or running, when it has no video, or when no channel is connected.
- **Versions** are named (`karaoke`, `with_vocals`) and handled as a list, so that a backing-vocals version can be added without changing the request's shape.
- **Uploading is a queue action**, ahead of songs not yet started, as a person is waiting. Like aligning again, it leaves the karaoke's status as it found it however it ends, and keeps its error apart.
- **Each version is recorded on the karaoke as soon as YouTube accepts it**: link, title, visibility, time, and which making of the video it came from. A resumed upload skips recorded versions; one interrupted part-way starts that version again from the beginning.
- **What is uploaded**: the stored video is used as it is when its sound already matches the version (Karaoke with the guide vocal off). Otherwise the video is rendered for the upload, at the karaoke's resolution and with its look, into a temporary place, and removed afterwards, also after a failure or cancel. Cleared tracks are made again first, by the same model. The karaoke's own video is never replaced.
- **Out of date** means the karaoke's video has been made again since that version was uploaded, after a timing edit or separating again.
- **Title**: at most 100 characters and no `<` or `>`, checked in the browser and on the server. The default is shortened to fit, keeping the version suffix.
- **Deleting a karaoke** leaves its YouTube videos, and the confirmation says so when it has any.
- **List page**: the connect and disconnect controls, the upload button and dialog, the steps, the links with their out-of-date mark, and the error. Public is preselected every time.
- **Deploy notes** gain: create a Google Cloud project, turn on the YouTube Data API, create a web OAuth client with the server's callback address, set the consent screen to "In production" (in "Testing" the connection expires after 7 days), and put the client ID and secret in the server's env file.

## Testing Decisions

- A good test acts as a browser or API client would and checks what comes back and what YouTube was asked to do, not how the app does it.
- **One new stand-in, one seam**: tests drive the HTTP API of the real app with a stand-in YouTube module that records each upload and can be told to fail, block or refuse the connection. Models and rendering are stood in as they are today, with a stand-in render that lets a test tell which sound went into the video. No test reaches Google.
- Covered there: connecting (including a bad or reused `state` and a missing key), disconnecting, the unset configuration, both versions and one alone, partial failure, cancel, resume after a restart, the karaoke unchanged afterwards, temporary files gone, rebuilt tracks, the out-of-date mark, and what the API never reveals.
- **Browser tests** cover the dialog's defaults and title checks, the already-uploaded warning, the links and the error on the list, on the pattern of the existing browser tests.
- Prior art: the separate-again tests (real pipeline behind the API with a stand-in separator and render), the queue and cancel tests, the browser tests.
- The real Google module is checked by hand once, against the owner's channel, with a Private upload.

## Out of Scope

- Switchable audio tracks in one YouTube video, or two tracks in the downloaded MP4.
- A backing-vocals version (later: it needs a model that splits lead from backing vocals, tried on real songs).
- Signing in to the app with Google, other users or other channels.
- Uploading automatically after a render.
- Deleting, replacing or editing videos on YouTube.
- Thumbnails, playlists, tags, scheduling.
- Uploading from the command line.

## Further Notes

- The user chose Public as the default. Karaoke of commercial songs can be claimed or blocked by YouTube; the rights confirmation in the app does not change that.
- Since 2 November 2026 videos uploaded by unverified API projects are no longer locked to private ([revision history](https://developers.google.com/youtube/v3/revision_history)). The default limit is 100 uploads a day.
- Not checked: whether Google's consent screen needs more for an unverified app with this permission (a warning page is likely), and whether it accepts the server's `sslip.io` address as a callback. Try the Google setup before building the rest.
