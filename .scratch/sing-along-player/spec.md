# Sing-along player and key change

Status: ready-for-agent

Backlog items 2 and 3, designed together because both change how audio is played.

## Problem Statement

To sing a karaoke I download its video, and the vocals in it are as loud as I chose when I uploaded the song. I cannot turn them up to learn a part, or down once I know it. A song in the wrong key for my voice stays in that key.

## Solution

The preview page becomes the sing-along player, on a laptop or a phone. It has a vocal volume slider and −/+ buttons for the key, both heard at once while the song plays. The key is saved with the karaoke, and one press makes the video in it. The list's **Preview** button is renamed **Sing**.

## User Stories

1. As a singer, I want to open a finished karaoke from the list with **Sing**, so that I sing without downloading anything.
2. As a singer, I want play, pause and seek controls, so that I can repeat a part.
3. As a singer, I want a vocal volume from 0 to 100 %, so that I can lean on the original voice while learning and drop it later.
4. As a singer, I want the slider to start at 0 and be remembered on my device for all songs, so that I set it once.
5. As a singer, I want the slider to be independent of the video's guide vocal, so that practising does not change the video.
6. As a singer, I want the vocals to stay in step with the instrumental, so that there is no echo or stutter.
7. As a singer, I want −/+ buttons for the key, from −6 to +6 semitones, heard at once while the song plays, so that I can hunt for the key that fits my voice.
8. As a singer, I want to see the offset ("Key +2") and return to the original in one press.
9. As a singer, I want a key change to leave the tempo and the lyric timing as they were.
10. As the owner, I want the key saved with the karaoke as I press, so that it is there next time, on any device.
11. As a singer, I want full screen, and the screen kept awake while the song plays, so that nothing interrupts me.
12. As a phone user, I want the song to load from compressed tracks, so that it starts soon on mobile data.
13. As the owner, I want **Make video in this key**, on the player and the list, whenever the saved key differs from the video's, so that the video I download matches what I sang.
14. As the owner, I want that to replace the video, so that each karaoke keeps one video.
15. As the owner, I want both YouTube upload versions made in the saved key, with the titles as today.
16. As the owner, I want **Edit timing** to keep playing the original key, so that I hear the singing unaltered while I place words.

## Implementation Decisions

**Player**

- The player is the existing preview mode of the preview page, not a new page. **Edit timing** stays where it is and keeps its own audio element, `mix.wav` and speed buttons.
- Two audio elements cannot be kept in step, so the player mixes the two tracks itself (Web Audio), with its own play and seek controls.
- Key change in the browser needs a pitch-shifting library. It is vendored and served by the app with its licence, as `music-metadata.js` is: no build step, nothing fetched from a third party. Choosing it is the first piece of work. It must run in real time on a phone and have a licence that allows this.
- The vocal volume is stored in the browser. Lyrics, run-up bars and the break bar follow the player's position as the preview does today.

**Tracks**

- The server makes compressed copies of the instrumental and vocals on first request. They are cache like `mix.wav`: cleared with the stems and remade when needed. Opening the player on cleared tracks rebuilds them, as today.

**Key**

- A whole number of semitones from −6 to +6, default 0, kept with the karaoke. It is saved without starting any processing.
- It survives a timing save, aligning again and separating again.
- The karaoke also records which key its current video was made in, so the app can tell when the two differ.

**Video and uploads**

- **Make video in this key** queues a re-render, which shifts both the instrumental and the guide vocal with ffmpeg's `rubberband` filter. Key 0 renders as today, with no filter.
- Any later render of the video uses the saved key.
- An upload version is in the saved key. The existing video is reused only if its key and vocal level both match; otherwise the upload renders its own copy.
- The player and the video use different pitch shifters, so the same key may sound slightly different in them.

## Testing Decisions

- As in the redesign, a test drives the app as a browser or a script does.
- API tests with stand-in runners: saving the key and its limits, the video being reported out of key, the re-render, the compressed tracks and their clearing, uploads using the saved key.
- Media tests with ffmpeg and no models: a shifted render changes the pitch of a known tone by the right amount and keeps the duration; key 0 is unchanged.
- Browser tests, the main seam, against a running app without the models: the slider and key being remembered, the controls, **Make video in this key**, the renamed button, a phone-width layout check.
- Sound in the browser: with test tones as the two tracks, the loudness and pitch of what the player puts out are measured, so that the slider and key buttons are shown to change what is heard. The player needs a small hook for the test to listen through.
- A hand check on a real phone: how the shifted audio sounds, and that playback stays smooth.

## Out of Scope

- Tempo change (backlog item 5, deferred).
- Playlists, a "next song" queue, TV use.
- Note names and key detection.
- A key control on the New karaoke form.
- More than one video per karaoke.

## Further Notes

- The browser's pitch shifter is Signalsmith Stretch ([ticket 01](issues/01-choose-the-pitch-library.md)). It delays the sound by about 0.12 s, so the lyrics must be shifted to match.
- The main risk left: it has not been tried on a phone. If it does not run smoothly there, hearing a key change right away has to be decided again.
