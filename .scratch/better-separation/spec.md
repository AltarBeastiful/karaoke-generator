# Better separation: two better models and a storage limit (your own tracks: deferred)

Status: ready-for-agent

## Problem Statement

The instrumental still has some of the singing in it, and some of the music is damaged. I cannot choose a better separation model: the server has one, and the better ones take about five to ten times as long on my computer and would be slower still on the server. If I separate a song myself with another tool, there is no way to use the result. And a karaoke I already made cannot be separated again without losing my lyrics and timing edits. Slow separations are costly to redo, yet vocals and instrumental are cleared after 30 days whether or not there is room for them.

## Solution

Each new karaoke can be separated with the current model (still the default), Kim Mel-Band RoFormer or unwa's InstVoc Duality v2. When Modal is set up, the two better ones run there on a GPU; otherwise, and when Modal fails, they run on the server's processor. (Deferred: uploading vocals and an instrumental that I made with any tool.) An existing karaoke can be separated again and keeps its lyrics and timing. A limit of 40 GB replaces the 30-day clearing.

## User Stories

Choosing a model

1. As the owner, I want to choose the separation model on the form, so that a song that matters gets a cleaner instrumental.
2. As the owner, I want the current model selected by default, so that nothing gets slower unless I ask.
3. As the owner, I want the choices named so that I can tell the fast one from the better ones, so that I do not need to know model file names.
4. As a command-line user, I want a flag for the model, so that I can choose it without the form.
5. As a script author, I want the model as an optional field of the API, so that existing callers keep working.
6. As the owner, I want an unknown model refused with a message, so that a typo does not silently give the default.
7. As the owner, I want a karaoke's details to show which model made its tracks and where it ran, so that I can compare results.
8. As the owner, I want the steps and the queue to behave as they do today with any model, so that nothing new has to be learned.
9. As the owner, I want to cancel a karaoke that is separating with a better model, so that a long mistake does not block the queue.
10. As the owner, I want the same song with a different model separated afresh, so that I never get the other model's cached tracks.

Modal

11. As the owner, I want Kim and Duality to run on Modal when I have set it up, so that they take a short time instead of a very long one.
12. As the owner, I want the current model to keep running on my server, so that my songs leave it only when I choose a better model.
13. As the owner, I want the server's processor used when Modal is not set up, so that the app works without an account.
14. As the owner, I want the server's processor used when Modal fails or my spending limit is reached, so that I still get my karaoke.
15. As the owner, I want to be told when that happened and why, so that I can fix it.
16. As the owner, I want cancelling to stop the work on Modal too, so that I do not pay for a result I do not want.
17. As the owner, I want written steps to set up Modal, with a spending limit, so that I can do it once without surprises.
18. As the owner, I want to know what a song took and roughly cost on Modal, so that I can tell how far the free credit goes.

Uploading my own tracks

19. As the owner, I want to attach vocals and an instrumental when I make a karaoke, so that the server skips separation.
20. As the owner, I want to replace the tracks of a finished karaoke with my own, so that I can improve one I already made.
21. As the owner, I want both files required, so that the karaoke is never half mine.
22. As the owner, I want a track whose length differs from the song by more than a second refused with a message, so that the lyrics cannot drift.
23. As the owner, I want any audio format the song upload accepts, so that I need not convert my tool's output.
24. As the owner, I want uncompressed WAV tracks of the longest allowed song accepted, so that a size limit does not stop me.
25. As the owner, I want my tracks to be what the video, the preview and the downloads use, so that nothing falls back to the server's own.
26. As another user, I want the README to say which tool to use on my system, so that I can make the tracks on my own computer.

Separating again

27. As the owner, I want to separate an existing karaoke with another model, so that I need not upload the song and lyrics again.
28. As the owner, I want its lyrics, word timings and my edits kept exactly, so that replacing the tracks undoes nothing.
29. As the owner, I want the video re-rendered by itself afterwards, so that the new instrumental is in it.
30. As the owner, I want the earlier video and tracks kept until the new ones are ready, so that a failure or a cancel loses nothing.
31. As the owner, I want to go back to the current model the same way, so that a worse result is easy to undo.

Storage

32. As the owner, I want a limit of 40 GB on everything the app stores, so that the server's disk does not fill.
33. As the owner, I want vocals and instrumental kept as long as there is room, so that slow work is not thrown away.
34. As the owner, I want the least recently used cleared first, so that what I work on stays.
35. As the owner, I want the current model's tracks cleared before the better models', so that the cheap ones to remake go first.
36. As the owner, I want tracks I uploaded cleared only after everything the server can remake, so that my work is the last to go.
37. As the owner, I want to be told when my uploaded tracks were cleared and offered to upload them again, so that they are not silently replaced by a worse model's.
38. As the owner, I want cleared tracks remade with the model that made them, so that the preview matches the video.
39. As the owner, I want videos, uploaded songs and timing never removed automatically, so that nothing I cannot remake is lost.
40. As the owner, I want new uploads refused with a message when those alone reach the limit, so that I know to delete something.
41. As the owner, I want the list to show how much of the limit is used, so that I see it coming.

**Deferred on 2026-12-23:** uploading your own tracks (stories 19 to 26, 36 and 37) is not built for now; Modal covers the need. The decisions about it below are kept for later.

## Implementation Decisions

**Separator**

- One separator interface takes a decoded song and a model and gives vocals and instrumental. It reports progress where the engine can, and can be cancelled. The current Demucs code, the RoFormer models through `audio-separator`, and Modal all sit behind it.
- The models offered are `htdemucs` (default), `vocals_mel_band_roformer.ckpt` (Kim) and `melband_roformer_instvox_duality_v2.ckpt` (Duality v2), through `audio-separator` 0.49.1 with its default settings. The choice is a short name in the karaoke's options.
- The shared stem cache is already keyed by model and song; uploaded tracks belong to their karaoke only and are never shared through it.
- RoFormer separation reports no fraction unless the library offers one cleanly; no number is made up.

**Modal**

- Used only for Kim and Duality, and only when its token is set in the server's environment. The same separation code runs there and on the server.
- A deploy step in this repo publishes the function; the models are kept on Modal's side, so a call downloads nothing.
- A call that fails for any reason falls back to the server's processor, and the karaoke says why, as it does for a skipped AI review.
- Cancelling the karaoke cancels the remote call.

**Server image**

- The image carries both models (about 2.6 GB more), so a job never downloads one.
- `audio-separator` installs on the ARM server, where `diffq` has to be compiled. Installing it replaced PyTorch with a newer version than torchaudio's, so both must be pinned.

**Uploaded tracks**

- The web page and the API take both tracks, with a new karaoke or for an existing one. Each must be within 1 s of the song's length.
- The size limits (app and reverse proxy) allow two uncompressed tracks of the longest song.
- The project builds no local app or script. The README recommends Ultimate Vocal Remover 6 on Windows and Mac, and UVR5-UI on Linux with NVIDIA until UVR 6 for Linux is out. UVR 5.6 cannot run Kim or Duality.

**Replacing tracks**

- Redoing the separation and uploading tracks are one kind of queued action: new tracks, then a re-render. Timing is not touched.
- A cancel or failure leaves the earlier tracks and video, as cancelling a re-render does today.

**Storage limit**

- 40 GB by default, settable in the environment, counting everything in the data folder. It replaces the setting for days unused; the clearing of failed karaoke after 7 days stays.
- Clearing order: `htdemucs` tracks, then the better models' tracks, then uploaded tracks; least recently used first within each. Queued and running karaoke are left alone.

**Access**

- Other people use the same server with the same API key. There are no accounts.

## Testing Decisions

- A good test drives the app as a browser or a script does and checks what comes back or is on screen, not how it is done.
- Main seam: the app created with a stand-in separator, extending today's stand-in runners. It covers model choice, the cache, uploaded tracks, separating again, cancelling, the Modal fallback (a stand-in remote that fails) and the storage limit.
- Pages: in a real browser against a running app without the models, as the list, form and preview tests are.
- Command line: the model flag, in the existing command-line tests.
- Real Modal and the real models are not tested automatically. One manual run on the owner's Modal account and on the server's processor measures time and cost, and checks whether word timing differs with the new vocals.

## Out of Scope

- Keeping backing vocals (a "karaoke" model).
- BS-RoFormer 1297: too slow.
- A local app, a local command that uploads, or double-click installers.
- Accounts or separate keys per user.
- Running `htdemucs` on Modal.

## Further Notes

- Open until measured: the form's names and time estimates for the choices, and whether Duality is worth offering on the server's processor. A benchmark was started on the server on 2026-12-23 (container `karaoke-bench`); Kim had no result after 24 minutes. Remove the container once read.
- Not discussed, open to change: remaking cleared tracks with the model that made them (story 38), and falling back without asking when Modal fails (story 14 was agreed; the message in story 15 is an addition).
- Free GPU services other than Modal were looked at: Colab's free tier forbids this use, Hugging Face ZeroGPU gives 5 minutes a day, and Kaggle's terms could not be read.
- Earlier decisions and measurements are in [the session summary](summary.md). Where it differs (a local command that separates and uploads), this spec replaces it.

**Measured on Modal, 2026-12-23** (owner's account, T4 GPU, the app's own separator called from a one-off container on the server; synthetic audio, which times the same as a song of that length):

| 235 s song (under 4 min) | Kim | Duality |
|---|---|---|
| Time the server waits | 65 s | 99 s |
| of which the function | 53 s | 91 s |
| Cost (estimate) | about $0.02 | about $0.025 |
| Sent / received (FLAC) | 19 / 50 MB | 19 / 75 MB |

- A 10 s clip took 27 s with either model, so a short song is mostly starting up.
- Modal's billing report charged $0.056 for all the test runs together (two 10 s, two of 235 s and one cancelled after 20 s), 249 s of T4 time: about $0.00022 per GPU second with CPU, memory and network. The per-song costs are worked out from that rate and each call's time plus starting up and the 10 s it stays warm; they are not billed separately. The $30 monthly credit covers over a thousand songs.
- Cancelling stopped the call, and no container was left running.
- The first deploy took about 4 minutes, mostly Modal building its image with the models.

**Measured on the server's processor, 2026-12-23** (ARM, 2 cores, one-off container, `audio-separator` 0.49.1 with default settings, the same 235 s song): Kim took 1732 s (28 min 52 s) with a peak of 3.27 GB. Duality was not measured there: the run was stopped.

**Word timing with the new vocals, 2026-12-23.** One 235 s song already on the server, 180 words. The same lyrics were aligned with the app's pause detection and alignment on its `htdemucs` vocals and on Kim and Duality vocals made on Modal. Realigning the `htdemucs` vocals gave the karaoke's stored word starts (all within 20 ms). A word "moves" by the larger of the changes to its start and its end.

| Compared | Median move | 9 words in 10 within | Moved >100 ms | Moved >300 ms | Moved >1 s |
|---|---|---|---|---|---|
| `htdemucs` to Kim | 20 ms | 1.6 s | 46 | 33 | 24 |
| `htdemucs` to Duality | 20 ms | 1.6 s | 48 | 35 | 23 |
| Kim to Duality | 0 ms | 60 ms | 15 | 10 | 7 |

- Most words stay put, but about 1 in 5 moves by more than 300 ms from the `htdemucs` timing, some by many seconds (at most 34 s). Kim and Duality agree much better with each other.
- This does not say which timing is right: nobody checked the words by ear. The alignment's mean confidence was the same (0.264) with all three vocals.
- Separating again keeps the existing timing, so this matters for new karaoke only.


## 2026-12-26: High quality moved from Duality to BS-RoFormer Instrumental Resurrection

The owner listened to Duality, Resurrection and becruily's deux on six songs and chose Resurrection: it keeps the backing vocals a little better, with good levels. Duality is retired; karaoke made with it keep their tracks, and are remade with Resurrection if those are cleared or separated again. This replaces the Duality parts above.

Word starts against hand-timed words, Duality → Resurrection vocals (same aligner, on the owner's computer). Resurrection's vocals are the song minus its instrumental.

| Song | Within 0.3 s | More than 1 s off |
|---|---|---|
| Cortez, Feel (pop) | 98.3% → 98.9% | 3 → 2 of 355 |
| Avercage, Embers (rock) | 84.7% → 82.5% | 17 → 25 of 189 |
| The Rinn, Voices (metal) | 98.5% → 94.1% | 0 → 7 of 203 |

Not measured: all 20 benchmark songs, and the time Resurrection takes on Modal. On the computer's processor it was slower than Duality (33 against 27 minutes for a 5 minute song).

## Bringing Duality back

Kept close on purpose (owner, 2026-12-26): it does better than Resurrection on some parts. Add it beside Resurrection rather than reverting 50efe3e, which would also remove Resurrection from karaoke made with it since:

1. `karaoke/models.py`: put `"duality": Model("InstVoc Duality v2", "melband_roformer_instvox_duality_v2.ckpt")` back in `MODELS`, and take "duality" out of `RETIRED`.
2. Put it back where 50efe3e took it out: `git show 50efe3e -- karaoke/pages karaoke/web.py karaoke/api.py README.md`.
3. Deploy, so that the Modal function has the model (about 1.7 GB).
