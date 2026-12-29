# karaoke-generator

Turn a song you own and its lyrics into a karaoke video, automatically:

- the **instrumental** and **vocal** tracks, separated;
- **word-by-word lyric timing**, with the words that need a human check flagged;
- a **1080p or 720p MP4** laid out like a usual karaoke track: lines shown two at a time, read top then bottom, in one block around the middle of the screen, the pairs alternating between its upper and lower half (after a break bar the returning pair takes the upper half, clear of where the bar was, and the alternation goes on from there); words light up as they are sung; the next pair is fully in 1.5 s before its first word where its position is free, so that usually two lines are up, and a sung pair stays until the next one has started (before a break it clears shortly after its last word); before every line that follows 1.5 s or more of silence, a short bar slides towards the line for 1.5 s, coming out of a point a little to its left, touches its first letter as that word starts, then shrinks into it over 0.8 s; on the intro and on every break between sections of 7 s or more, a break bar fills with no lyrics on screen, is full 2 s before the first word and fades out as the lyrics fade in (none inside a section or over the outro; with the bar turned off, the lyrics come up to 5 s before the first word, as after a shorter break); optional quiet guide vocal;
- the editable `.ass` subtitle file, `timing.json`, and a sing-along page in the browser.

It runs as a small web API (FastAPI) or from the command line. You supply the audio; nothing is downloaded from streaming sites. You paste the lyrics, or let the upload form look them up on [LRCLIB](https://lrclib.net); no lyrics are transcribed or invented.

## What is AI and what is not

| Step | AI? | What runs |
|---|---|---|
| Decode the upload | no | ffmpeg |
| Separate vocals / instrumental | **yes** | [Demucs](https://github.com/facebookresearch/demucs) `htdemucs`, or a RoFormer model [you choose](#separation-models) |
| Find pauses in the singing | no | level threshold on the vocal stem (`karaoke/vad.py`) |
| Time every word | **yes, partly** | Meta's MMS forced-alignment model (torchaudio) gives per-frame letter probabilities for the vocal track, heard once as it is and once slowed down; a CTC Viterbi pass (`karaoke/align.py`, plain numpy) places the known letters over the whole song |
| Timing rules | no | words don't straddle pauses, a word fills for as long as it is held (until the next pause or the next word), line splitting, sections (`karaoke/align.py`, `karaoke/timing.py`) |
| Tidy the lyrics split, check flagged words | **optional LLM**, off by default | any CLI that reads a prompt on stdin (default: headless Claude Code) — see below |
| Retime the words you marked (**Fix marked**) | **LLM**, when you press it, with the AI review on or off | the same command as the review (`karaoke/fix.py`); see [Fixing timing in the browser](#fixing-timing-in-the-browser) |
| Subtitles, background, video | no | `karaoke/subtitles.py`, `karaoke/media.py`, ffmpeg + libass |

## Quick start

Requirements: Python 3.10+, ffmpeg built with libass, fontconfig. Inter is used if installed, otherwise DejaVu Sans.

```bash
pip install -e ".[ml]"           # the [ml] extra pulls in PyTorch, torchaudio, Demucs and audio-separator
karaoke fetch-models              # optional: download the models now (~4 GB)

# one song from the command line
karaoke make song.mp3 lyrics.txt -o out --title "My Song" --artist "Me" --guide 0.12
# -> out/karaoke.mp4, out/karaoke.ass, out/timing.json, out/instrumental.wav, out/vocals.wav
# add --no-break-bar to leave out the break bar (on by default)
# add --model kim or --model resurrection for a better, much slower separation

# edit out/timing.json by hand, then re-render without re-running the models
karaoke render out

# the web app and API (your karaoke at http://127.0.0.1:8000/)
karaoke serve --port 8000
```

`lyrics.txt` is one sung line per line. Whatever [square brackets] hold is information rather than lyrics (`[Guitar solo]`, `[spoken]`), and is neither shown nor timed; words in (parentheses) are lyrics like any other. Timestamped (LRC) lyrics can be pasted as they are: their times and headers are dropped. Blank lines, lines that held only brackets and labels like `Chorus:` start a new on-screen section; they are optional, because sections are also detected from gaps in the singing.

Model weights are fetched on first use from `dl.fbaipublicfiles.com` (Demucs), GitHub (RoFormer models, through [audio-separator](https://github.com/nomadkaraoke/python-audio-separator)) and `download.pytorch.org` (alignment model). `diffq`, which audio-separator needs, has no wheel for Python 3.12: installing the `[ml]` extra there needs a C compiler.

### Separation models

Each new karaoke is separated with the model chosen on the form (**Separation**), in the API (`model`) or on the command line (`--model`):

| Form | `model` | |
|---|---|---|
| Fast | `htdemucs` | Demucs |
| High quality | `resurrection` | unwa's BS-RoFormer Instrumental Resurrection |
| Alternative | `kim` | Kim Mel-Band RoFormer |

With High quality the words are timed on Kim's vocals, which time them better (on hand-timed songs, with the AI review, 48 starts more than 1 s off in English instead of 108, and 23 in French instead of 37), while what you hear is Resurrection's. That takes a second separation, about a minute more on Modal; if it fails there, the words are timed on Resurrection's vocals and the making record says why. Without Modal (on the command line) both run on this computer.

The RoFormer models sound better and take many times longer on a processor: on the 2-core server, Kim took 29 minutes for a song of just under 4 minutes. The percentage shown with the step counts the chunks of the song done, on the server as on Modal. On Modal, for a song of that length, Alternative took about 65 s; High quality has not been timed there since it moved to Resurrection.

On the server, High quality and Alternative can be chosen only when Modal is set up. High quality is then the default, on the form and in the API; without Modal it is Fast. The command line offers all three, on its own computer, with Fast as the default. With `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET` set, the server runs the two RoFormer models on a GPU at [Modal](https://modal.com) instead (setup: [deploy/README.md](deploy/README.md#modal)); `htdemucs` stays on the server. When a call to Modal fails for any reason, the server's processor does the work, and the list and the karaoke's details say why. Cancelling the karaoke cancels the call. The command line always uses the computer it runs on.

A finished karaoke can be separated again with another model, or back with the current one: **⋯** on the list, or `POST /jobs/{id}/separate`. The lyrics, word timings and your edits are kept and the video is rendered again. The earlier video and tracks stay until the new ones are ready, also if it fails or you cancel.

### Docker

```bash
docker build -t karaoke-generator .          # bakes the models into the image
docker run -p 8000:8000 -v $PWD/data:/data -e KARAOKE_API_KEY=change-me karaoke-generator
```

The image includes the Claude Code CLI for the optional AI review. To let it use your Claude subscription, run `claude setup-token` once on a computer with a browser, then give the token it prints to the container as `CLAUDE_CODE_OAUTH_TOKEN`, best in an env file that is not in the repository (`docker run --env-file ~/karaoke-generator.env ...`). The token lasts a year. Leave `ANTHROPIC_API_KEY` unset: it would be used instead of the token and billed per use.

## API

| Method | Path | |
|---|---|---|
| `POST` | `/lyrics/search` | multipart form, all optional: `title`, `artist`, and either `audio` (file) or what was read from it: `tag_artist`, `tag_title`, `filename`, `duration` (seconds). The upload form reads these in the browser, so searching does not upload the song. Returns the `artist` and `title` searched for (yours, else from the file's tags, else from its `Artist - Title` name), `guessed` and up to 8 `matches` with their `lyrics`: those under that artist and title first, then by closeness to the audio's duration. A match is `exact` when the names agree and the duration is within 5 s; the upload form fills in only an exact one and otherwise lists them to pick from, and a picked match also gives its artist if you typed none. When neither is yours and no tag says which part of an `Artist - Title` text is which, both orders are looked up, the one with more results wins (the written one on a tie), `guessed` is `true` and the form offers to swap the two. Only the artist and title are sent to LRCLIB |
| `POST` | `/jobs` | multipart form: `audio` (file), `lyrics` (text), `rights_confirmed=true` (required), optional `title`, `artist`, `guide_vocal` (0–0.6), `resolution` (`1080p`/`720p`), `llm_review` (bool), `highlight`, `text_color` (`#RRGGBB`), `break_bar` (bool, on by default; `false` turns the break bar off), `model` (`resurrection`, `htdemucs` or `kim`; `resurrection` by default, `htdemucs` when Modal is not set up, and then the only one accepted), `aligner` (`echora`, the default, or `hypersync`, quicker: the [second aligner](#a-second-aligner-optional), when one is set up), `background` (image file). Returns `202` with the job. |
| `GET` | `/jobs/{id}` | `status` (`queued`/`running`/`done`/`failed`/`cancelled`), `stage`, `fraction` (of the current step, where it can be measured), `started` and `elapsed` while running, `position` in the queue, `cancelling`, `cancelled_at` (when it was last cancelled), `error`, `review` (flagged words), `changes`, `review_skipped` (why the AI review could not run, else `null`), `fixing` (the last `align` job was **Fix marked**), `files`, `player` |
| `POST` | `/jobs/{id}/cancel` | stops a queued or running job (`409` for any other). A new karaoke ends as `cancelled`; a re-render, rebuild or separating again puts back the outcome it had, and saved timing edits stay. A step that reports rarely takes a moment to stop, with `cancelling` true meanwhile |
| `GET` | `/jobs/{id}/timing` | the timing document |
| `PUT` | `/jobs/{id}/timing` | corrected timing document, whose words may differ → validated, then **re-render only** (no AI, ~1 min). A word's `marked` is `true` to mark it, `false` to take its mark off, and left out to keep the stored one |
| `PUT` | `/jobs/{id}/marks` | `{"mark": [[place, text], …], "unmark": [[place, text], …]}` (each word by its place counted through the song from 0 and its text, either list may be left out): sets or removes `"marked": true` on those words of the stored timing, and changes nothing else. Nothing is rendered or queued, and it works while a job runs. `204`; `400` for a word that is not there; `409` if a text is not the one at its place, with those places in `refused`, and then nothing is changed |
| `POST` | `/jobs/{id}/align` | `{"timing": the document as edited, "lyrics": new text or null}`: the words are timed again around the pinned ones (`"checked": true`). With `"marked": [word, …]` (places counted through the song from 0) it is **Fix marked** instead: the LLM gives those words, and no others, a new start, `lyrics` is ignored and the aligner does not run. `202` with the job (`action` `align`), queued ahead of songs not yet started; refused (`409`) when a save would be. Nothing stored changes, and the job's status is put back however it ends, with `align_error` saying why there is no result |
| `GET` | `/jobs/{id}/align` | the timing document that alignment proposes, until the next one (`404` if there is none). After **Fix marked** it also says how many marked words moved (`fixed`) and lists those that did not (`unfixed`, places counted through the song). `PUT` it, without those two, to `/timing` to keep it |
| `POST` | `/jobs/{id}/separate` | form field `model`: new tracks by that model, then a re-render; the timing document is unchanged. `202` with the job (`action` `separate`); `409` while it is queued or running, or if it never got as far as timing |
| `GET` | `/jobs/{id}/details` | how it was made (`making`: each step's time, model, and the AI review's cost and tokens), what the review changed, the video options as saved, the song's numbers, flagged words by reason, the lowest-confidence word and how many words you retimed. `null` where nothing was saved |
| `GET` | `/stock-backgrounds/{name}.jpg` | a ready-made background the form offers (`brick-wall`, `stage-lights`), if its file is in `karaoke/backgrounds/`; send `stock_background={name}` with a new job to use it |
| `GET` | `/jobs/{id}/wave` | the sound wave of the vocals: `{"peaks": [...]}`, the loudest sample (0 to 1) of every 10 ms |
| `GET` | `/jobs/{id}/files/{name}` | `karaoke.mp4`, `karaoke.ass`, `timing.json`, `instrumental.wav`, `vocals.wav`, `mix.wav` (the two together), `instrumental.mp3`, `vocals.mp3`, `lead.mp3`, `backing.mp3` (smaller copies, made when first asked for), `lyrics_used.txt` |
| `GET` | `/jobs/{id}/player` | the sing-along player: an instant browser rendering of the video, as a 16:9 picture: the instrumental, with the vocals as loud as the singer chooses, in the karaoke's key, and the lines of `timing.json` in the same four positions, shown and hidden at the same times, each word filling from its start to its end, flagged words outlined, the sliding run-up bar and the break bar. A save brings it up to date. The title card and "instrumental" label are only in the video. **Edit timing** lists every line so you can move word starts and ends and re-render |
| `PUT` | `/jobs/{id}/key` | the key the song is sung in, as `{"key": 2}`: a whole number of semitones from −6 to 6, 0 being the original. Saved at any time without processing anything, and kept through saves, aligning and separating again; `GET /jobs/{id}` returns it as `key`, and the key the video is in as `video_key` |
| `POST` | `/jobs/{id}/split` | tell the backing vocals apart from the lead (`lead.wav` and `backing.wav`, which add up to the vocals). `202` with the job (`action` `split`); `409` while it is queued or running, or if it never got as far as timing, `400` without Modal. However it ends, the karaoke stays as it was; `split_error` says why it failed |
| `PUT` | `/jobs/{id}/backing` | whether the video has the backing vocals, as `{"on": true}`; `409` before a split. `GET /jobs/{id}` returns `split`, `backing`, and `video_backing`, what the video has |
| `POST` | `/jobs/{id}/render` | make the video again, in the saved key and with or without the backing vocals as saved (no AI; vocals and instrumental are both shifted, the length is unchanged). `202` with the job (`action` `render`); `409` while it is queued or running, or if it never got as far as timing |
| `GET` | `/` (also `/list`) | the list: the karaoke being processed (its steps, how far the current one is, the time elapsed), the waiting ones in order, then the finished ones, newest first. Cancel what is queued or running; **Connect YouTube** and **Disconnect** your channel, when the server has a [Google OAuth client](#configuration). With a channel connected, a finished karaoke has **Upload to YouTube**: a dialog with a tick box for **Karaoke** (instrumental only) and **With vocals** (the vocals at full volume), both ticked, a title for each, filled in as `Artist - Title (Karaoke)`, and Public (preselected) or Private; the list shows how far the upload is, then a link to each video (marked **out of date** once the video has been made again; uploading again, which the dialog warns about, makes another video and links to that one), or why it failed; download, **Sing** (the sing-along player), edit timing (the pencil icon, or **N to check**, opens the player page in edit mode), and under **⋯** the **Details** (what `/jobs/{id}/details` returns), **Separate again** and delete. Takes `?key=`, which the browser remembers |
| `GET` | `/new` | the form for a new karaoke |
| `GET` | `/storage` | `used` (bytes everything stored takes) and `limit`. `POST /jobs` answers `507` when what cannot be cleared reaches the limit |
| `GET` | `/jobs` · `DELETE /jobs/{id}` · `GET /health` | |
| `POST` | `/jobs/{id}/youtube` | `{"versions": [{"name": "karaoke", "title": "..."}], "visibility": "public" or "private"}`: upload to the connected channel, in the Music category and as not made for kids. Each version becomes its own video: `karaoke` has no vocals whatever the guide vocal setting, `with_vocals` has them at full volume. Each version is in the saved key. The karaoke's own video is sent when it already sounds like that, is in that key and shows the timing as saved (it does not after a re-render that failed or was cancelled); otherwise one is rendered for the upload, at its resolution and with its look, and removed afterwards, after making cleared vocals and instrumental again with the same model. A version that fails ends the upload; those already sent stay recorded. Disconnecting the channel, or connecting again, stops the video being sent. A title has at most 100 characters and no `<` or `>`. `202` with the job (`action` `upload`, `stage` `uploading`, or `decoding`, `separating` and `rendering` while a video is made); it can be cancelled. `409` while the karaoke is queued or running, without a video, or with no channel connected. However it ends, the karaoke stays as it was. The job's `youtube` has, per version, the `link`, `title`, `visibility`, `time` and `made` (which making of the video was sent) and `outdated` (the video has been made again since, after a timing edit or separating again); `upload_error` says why the last upload failed, `uploading_version` names the version an upload is on (`null` otherwise), `youtube_titles` the titles to offer. Deleting a karaoke leaves its videos on YouTube |
| `GET` | `/about`, `/privacy` | what the app is and its privacy policy, public (no API key), for Google's consent screen. `404` without the two [variables](#configuration) |
| `GET` | `/youtube` | `available` (whether uploading to YouTube is set up) and `connected` (whether a channel is connected) |
| `POST` | `/youtube/connect` | `url`: the Google page the browser should go to, to connect the channel. Only permission to upload is asked for |
| `GET` | `/youtube/callback` | where Google sends the browser back: `{your address}/youtube/callback` must be listed as a redirect URI of the OAuth client. Takes no API key, only a `state` that `connect` gave, once and within 10 minutes. Ends on the list, saying how it went |
| `DELETE` | `/youtube` | disconnects the channel: the stored token is deleted. The other YouTube routes, this one too, answer `409` without the two [variables](#configuration) |

```bash
curl -H "X-API-Key: $KEY" -F audio=@song.mp3 -F lyrics="<lyrics.txt" -F rights_confirmed=true \
     -F title="My Song" -F artist="Me" http://localhost:8000/jobs
curl -H "X-API-Key: $KEY" http://localhost:8000/jobs/<id>
```

### Configuration

| Variable | Default | |
|---|---|---|
| `KARAOKE_DATA` | `./data` | jobs and the stem cache |
| `KARAOKE_API_KEY` | unset | when set, required as `X-API-Key` header (or `?key=` for browser links). A browser that gave it keeps it in a cookie for a year and is not asked again |
| `KARAOKE_FAILED_DAYS` | `7` | days after which a failed karaoke with no video is removed |
| `KARAOKE_STORAGE_GB` | `40` | limit on everything in the data folder, in GB of 10⁹ bytes; see [Storage](#storage) |
| `KARAOKE_MAX_SECONDS` | `720` | longest accepted song |
| `KARAOKE_MAX_UPLOAD_MB` | `80` | largest accepted upload |
| `KARAOKE_LLM_CMD` | `claude -p --output-format json --tools "" --strict-mcp-config --no-session-persistence` | command used when a karaoke asks for `llm_review`, and by **Fix marked** |
| `KARAOKE_LLM_TIMEOUT` | `600` | seconds |
| `KARAOKE_ECHORA_CMD`, `KARAOKE_HYPERSYNC_CMD` | unset | commands that run a [second aligner](#a-second-aligner-optional) on this computer, in place of Modal |
| `KARAOKE_HYPERSYNC_TIMEOUT` | `900` | seconds a second aligner may take |
| `KARAOKE_DEMUCS_MODEL` | `htdemucs` | the Demucs model the `htdemucs` choice runs: any Demucs model name |
| `AUDIO_SEPARATOR_MODEL_DIR` | `~/.cache/audio-separator` | where the RoFormer models are kept |
| `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET` | unset | a [Modal](deploy/README.md#modal) token: with both set, `kim`, `resurrection` and the [second aligners](#a-second-aligner-optional) run there |
| `KARAOKE_YOUTUBE_CLIENT_ID`, `KARAOKE_YOUTUBE_CLIENT_SECRET` | unset | a Google OAuth client (type "Web application") of a project with the YouTube Data API on: with both set, the list offers **Connect YouTube**. The channel's refresh token is kept in `youtube.json` in the data folder, readable by the app's user only |
| `KARAOKE_VERSION` | the checkout's git commit | the app version shown in a karaoke's details; set when the Docker image is built (`--build-arg KARAOKE_VERSION=...`) |

Stems are cached by model and a hash of the decoded audio, so re-timing or re-styling a song never separates it again, and another model separates it afresh.

### Storage

Everything in the data folder counts towards a limit of 40 GB (`KARAOKE_STORAGE_GB`), and the list shows how much of it is used. Vocals and instrumental, and the lead and backing vocals of a split karaoke, are kept while there is room. When there is not, they are cleared: those made by `htdemucs` first, then those of the better models, the least recently used first within each. Those of queued and running karaoke are left alone. Opening the player of a cleared karaoke makes them again with the same model. Videos, uploaded songs and timing are never removed automatically; once they alone reach the limit, new uploads are refused until you delete a karaoke. A failed karaoke with no video is still removed after 7 days.

Each full run also writes `making.json` beside the timing document: the app version and, per step, its duration and model, and for the separation where it ran. Re-rendering leaves it alone; separating again and remaking cleared tracks replace the separation step.

Each save of the timing is also kept, in the karaoke's `history/` folder: `00001.json` is the timing as it was before the first save, and every save adds the next, each `{"at": time, "timing": document}`. It is deleted only with its karaoke. It holds the song's lyrics, so copies taken off the server stay out of git.

## The timing document and the review list

`timing.json` holds every word's `start`/`end` (seconds), the detected `pauses`, display `section`s, a `review` list and a `changes` log (who changed what: `llm` or `user`). Words are flagged for review when:

- `split_across_pause`: the aligner put part of a word before a clear pause and the rest after; the pipeline already moved the start to where the pause ends, but it is worth a look;
- `not_alignable`: the word has no Latin letters (e.g. a number), so it was placed next to its neighbours;
- `aligners_differ`: Echora, the [second aligner](#a-second-aligner-optional), starts the word more than 0.3 s from where it starts. On hand-timed songs about half of these starts were wrong (41% in English, 58% in French), and they were over half of all the wrong ones. The timing is not changed by it.
- `long_word`: a single word fills for more than 3 seconds. A held note can be that long; check that the voice really holds it.

The aligner is a speech model applied to singing. On the test song every word was within about 0.1 s of a hand-checked timing except one, which came out 0.25–0.5 s off depending on the run and was **not** flagged. Listen in `/player`, fix such words in `timing.json`, `PUT` it back.

`scripts/benchmark.py` measures word starts on 20 songs with hand-made times (the English part of JamendoLyrics). Averaged over the songs, 85% of words start within 0.1 s and 94.5% within 0.3 s; the worst song has 74% within 0.3 s, so loud or layered singing still needs the editor.

## Fixing timing in the browser

The list is the app's one page: a karaoke, or the form for a new one, opens over it, and **← Back** or the browser's own Back returns to it (asking first if something would be lost). Each row has **Sing**, then icons to edit the timing, download the video and, with a channel connected, upload to YouTube. **Sing** opens the sing-along player: the lyrics over the song (loaded as compressed copies, to start soon on mobile data), with **Play** / **Pause**, a slider for the position in the song and a **Vocals** volume from 0 to 100 %. The vocals start at 0 and your choice is remembered on the device for every song; it does not change the video's guide vocal. **Split backing vocals**, among the sound controls where the **Backing** volume then appears, tells the backing vocals apart from the lead (BS-RoFormer Karaoke by frazer & becruily; offered only when Modal is set up, as on a processor it takes over an hour a song); the singing is then on two volumes, **Lead**, starting at 0, and **Backing**, starting at 100 %. Ticking **Backing vocals in the video** keeps them in the video: press **Make video with backing vocals** to remake it, and YouTube uploads follow the setting (**With vocals** has all the singing either way). The guide vocal is then the lead alone. **−** and **+** under **Key** change the key by semitones, from −6 to +6, heard at once while the song plays, with the tempo and the lyric timing as they were; the button between them shows the offset (**Key +2**) and goes back to the original in one press. The key is kept with the karaoke as you press, so it is there on any device; **Edit timing** keeps playing the original key. The video keeps the key it was made in until you press **Make video in this key**, under the lyrics or on the list, which is offered whenever the two differ and replaces the video (about a minute, no AI; cleared tracks are made again first). Every later render (a timing save, separating again) and both YouTube versions use the saved key. The video and the player shift the pitch in different ways, so the same key can sound slightly different in them. Changing the key needs HTTPS (or `localhost`). `Space` plays and pauses and `←` / `→` go back or forward 2 s. The button with the four corners among those controls puts the player full screen, and it or `Esc` leaves it (there is no such button where the browser cannot, as on an iPhone). Full screen, the controls fade after 3 s of the song playing untouched, and a move, tap or key brings them back. The gear among the controls opens the settings, where **Mark** and **Next to check** can be taken out of the player (their keys still work). While the song plays the screen is kept awake, where the browser can do that. On that page, **Edit timing** lists every line, and **← Back to preview** returns, keeping unsaved changes. Editing plays the song with its vocals (the microphone icon at the top of the panel turns them off), at 100%, 75% or 50% speed (beside **Play**) with the pitch kept, and the list follows the song. In the list each word fills from its start to its end as it is sung, never past the next word's start, so you can check how long it lasts; edits you have not saved show at once. **Replay line** (the round arrow beside **Play**) plays the selected word's line from 1 s before it, as does a change of timing. The timeline above the lyrics shows the words as blocks over a stretch of the song, with a moving playhead. Scroll it through the whole song with the mouse wheel, a swipe or by dragging its background; click or tap anywhere on it to put the playhead there, which on a block also selects its word; a playing song goes on from that moment and a paused one stays paused. While the song plays the view follows the playhead, until you scroll it yourself, and again after your next play or click (the replay after a change of timing leaves it on the word). Click a word in the lyrics and the timeline brings it into view, with its start and end written as numbers. Drag its left edge to set the start or its right edge to set the end; an edge stops at the neighbouring words. Drag a whole block to move the word, start and end together, as far as you like: the view scrolls while you hold it at either end of the timeline. It holds where it meets a neighbour; pull further and the words in the way are pushed (with **Alt** or **Ctrl** held it does not hold at all). Dragging the left edge into the word before holds there too. To work on several words, Shift-click a second block on the timeline, or Ctrl-click a word in the list: drag the stretch to move it, or one of its edges to stretch or squeeze all its words together. Double-click a word, in the list or on the timeline, to play from it. **Move word here** does the same to the selected word, putting its start at the playhead, playing or paused, with no reaction correction: find the spot by ear, then send the word there. Each drag is one undo step and replays the line when you let go, as **Move word here** does. **−** and **+**, `Ctrl` and the wheel, or a pinch zoom from 30 s down to 1 s; `Ctrl` with the wheel and a pinch keep the moment under the pointer where it is. The sound wave of the vocals is drawn behind the words, to show where one starts; the sound wave icon beside the microphone hides it and the browser remembers that. `←` / `→` go back or forward 2 s in the song. `Ctrl`+`←` / `→` (`⌘` on a Mac, or **◀ ▶** beside **Start**) move the selected word's start by 50 ms and `Shift`+arrow moves the whole line; words stay in order and at least 0.12 s apart. `Ctrl`+`Shift`+`→` (or **▶** beside **End**) makes the selected word end 50 ms later and `Ctrl`+`Shift`+`←` (**◀**) 50 ms earlier, no sooner than 0.12 s after its start and no later than the next word's start (the end of the song for the last word). With `Alt` held, on a key or a button, every step is 10 ms. `Ctrl`+`Z` undoes. `Space` plays and pauses, whatever has the focus, as the large **Play** button by the timeline does. While the song plays, press `S` as the selected word is sung: its start is set there and the next word is selected, so a whole phrase can be tapped in one pass. `L` (or **Start line now**) does the same for a whole line: the first word of the selected word's line starts there, and the next line's first word is selected (on the last line, its own). Each tap counts as 0.1 s earlier than you pressed, in your own time (so 0.05 s of song at half speed), to make up for reaction time; **Tap correction**, in the settings, changes that and the browser remembers it. A tap past neighbouring words pushes them out of the way, and they are flagged (`"pushed"`) until you place them too. `Enter` (or **Next to check**, beside **Mark** in both views) goes to the next marked or flagged word in song order, going round to the start, and plays its line; from the player it opens **Edit timing** on that word (unless **Edit timing**, **Save** or **Discard** has the focus, which **Enter** then presses). The panel says how many words are left to check; retiming it (its start or its end) or pinning it clears its flag. A pinned word is one whose start a person has placed or confirmed on purpose (`"checked": true` on the word, which also keeps it off the review list). Tapping (a line tap pins the line's first word), **Move word here** and **Pin** (`P`) pin a word. Nudging and dragging do not, so a word can be moved just to look at it; a pinned word stays pinned when nudged or dragged. `Shift`+arrow (or **Line earlier** / **Line later**) pins nothing, and clears only the line's first word's flag (and the `"pushed"` flag of any other word of the line); a word pushed out of the way loses its pin. Pinned words carry a green dot in the lyrics and on the timeline, and **Unpin** (`P` again) removes it. While the song plays, **Mark** (`W`), beside **Play** and under the video in the player, marks the word you just heard without stopping: the one sung 0.5 s before the press in your own time (so 0.25 s of song at half speed), or in a silence the last one sung. The page says which word it took, and pressing again leaves it marked. While the song is paused, **Mark** marks the selected word, or takes its mark back; `Shift`-click a word to mark every word from the selected one to it, or to unmark them if all are marked already. A marked word has an amber tint and cross, in the lyrics and on the timeline. Marking leaves a pinned word pinned; a word you then move or pin yourself loses its mark, though one only pushed out of the way keeps it. Marks are kept with the karaoke, so they are there after a reload and on another device. A mark you set or take back is stored at once, without **Save**: it does not count as an unsaved change, renders nothing and works while a video renders. If it cannot be stored the page says so and tries again with your next mark; if the lyrics were changed elsewhere since you opened the page, it stores no mark on a word that has moved, and asks you to reload. A mark made while a save is on its way is stored at once too, or, when that save changes the words, as soon as it has arrived. A save changes only the marks you changed on that page, so it leaves those made on another device. A mark cleared because you moved or pinned its word, or because **Fix marked** moved it, is stored as cleared only when you **Save**, so **Undo**, **Discard** and the move's **Revert** bring it back; the mark of a word new to the lyrics is stored by the next **Save** too. Marks stay on their words through saves, new lyrics and **Align again**. **Fix marked** (beside **Align again**) has the AI give the marked words a better start, and moves no other word. It is shown the lines holding them, with their starts and how loud the vocals are and how much their sound changes, and never hears the audio; it does not run the aligner. It uses the same command as the [AI review](#optional-ai-review) and works on a karaoke made without it. A move that would break the order of the words or land in a pause is dropped. A marked word that is pinned is unpinned only if **Fix marked** moves it. The moved words are pinned and unmarked, and the result is unsaved, compared and undone like that of aligning again, as described below. A marked word that did not move stays marked: place it with **Move word here**, then **Align again**. While it runs you can **Cancel** it, and if the AI cannot be reached the page says why and nothing changes. **Align again** runs the aligner once more: every pinned word keeps its start and the end you set, the words between two pins are placed only between them, and words it is unsure of are flagged (with no pins it is the alignment of a new karaoke). The [second aligner](#a-second-aligner-optional), when one is set up, then does what it does for a new karaoke. So a badly aligned stretch is fixed by pinning where a few lines start. A hint by the button says so. Dragging and nudging pin nothing, so if words you have moved by hand are not pinned, saved or not, **Align again** (and **Apply** under **Edit lyrics**) first says how many and offers **Pin them and align**, **Align anyway** and **Cancel**. **Pin my edits**, beside **Pin**, pins them at any time: every word whose start or end you have set by hand, not those only pushed aside or moved by a re-time or a version switch, nor one whose saved hand time a re-time has since replaced. A start or end that aligning again would move by 0.05 s or less keeps its earlier time. While it waits or runs the page shows how far it is, offers **Cancel**, keeps playing but takes no edit, and warns before closing. The result is unsaved and one **Undo** takes it back. A summary above the list of unsaved changes (by **Align again** on a phone) says how many words moved, start or end, on how many lines and how many by more than 0.5 s, and its **◀ ▶** (**Previous change** / **Next change**, beside the unsaved count on a phone) select those words one after another, the furthest moved first. Beside the selected word it then says how far it moved, as in "end +0.42 s". The list does not repeat them: it holds your own edits, earlier and later, while its count takes in every changed word. Until you **Save**, **Discard**, align again or fix marked words, the timeline shows where the words were, in thinner rows under the blocks and over the same sound wave: **Mine**, just before aligning, and **Saved**, as last saved. Each line that aligning changed has a button at its left naming the version it is on: press it to switch the line between **Re-timed**, **Mine** and **Saved**, which the timeline, the player and **Save** then follow. The words that go to **Mine** or **Saved** elsewhere than aligning put them are pinned, so that the next **Align again** leaves them there; words new to the lyrics stay as re-timed. If a neighbouring line has to switch too, so that its words do not collide, the button says which, and **Undo** takes a switch back. A switch that replaces an edit you made since the re-time says so. Back on **Re-timed**, a line leaves nothing of the switch listed and its marked words are marked again; a neighbouring line that switched with it stays until you switch it back too. While a line is switched, **Re-timed** has a row of its own on the timeline. A row shows only if some word is elsewhere in it than in the **Re-timed** words and the rows above; a page reloaded while aligning runs has only **Saved**. The gear (above the panel, or beside **Edit lyrics** on a phone) opens the settings, where either row can be hidden; the browser remembers that. While it makes other lines than the saved ones, the player shows the karaoke as last saved. If the words between two pins cannot fit there, a message names them: move or unpin one. **Edit lyrics** opens all the lyrics in a text box, one sung line per line with a blank line between sections. **Apply** aligns them again by itself: words you did not change keep their pins and the ends you set, and new words are flagged. The added and removed words are listed with the rest of the unsaved changes, in one entry, and one **Undo** brings the old lyrics and timing back. **Close**, or applying the text as it was, does nothing. If the lyrics are refused, or the alignment fails or is cancelled, the box still holds what you typed, until you **Save**, **Discard** or **Align again**. **Save** sends the document to `PUT /jobs/{id}/timing` and the page links to the new video when it is ready. **Unsaved changes** counts the words added or removed, and those whose timing, or whether they were confirmed as right (their pin), is not as last saved (lines or sections divided otherwise, with no word changed, count as one), and lists their old and new times; clicking one selects the word, and changed words are underlined in the lyrics. Each entry has its own **Revert**, which keeps the other changes and can be undone. Words changed by one action are one entry, such as "love, +3 pushed", and revert together. If other words must revert too, to keep words in order and 0.12 s apart, the entry names them before you click. If the save or its render fails, they stay listed. **Discard**, after asking, reverts them all and empties the undo history. The player shows the count with **Save** and **Discard**; its lines appear and disappear as last saved. On a phone, tap the count for the list and **Discard**. On a computer the controls are in a panel to the right of the lyrics, in four parts (**Selected word**, **To check**, **Alignment** and **Unsaved changes**, whose list takes the height the others leave); each button that has a key shows it, and **?** lists them all. On a phone, tap a word and use the large buttons at the bottom: **Play** / **Pause** (the `Space` key), **Start word now** (the `S` key), **Start line now** (the `L` key), **Move word here**, **Line earlier**, **Line later** (`Shift`+`←` / `→`), **Replay line**, **Pin** (the `P` key), **Undo**, **Save** and, larger than the rest, **Mark** (the `W` key) and **Next to check**. **Align again**, **Edit lyrics** and **Fix marked** are above the lyrics. The timeline stays at the top there, starts at 2 s, and dragging an edge or a block does not scroll the page. On a timing update a start moved by 1 s or less keeps the ends already there, its word's and the word before's, as long as they still fit (an end is cut where the next word now starts). Otherwise, or where the word ran into the next one, the server recalculates the end: the word fills until the next pause or the next word, however long that is. Other words keep their saved ends. An end you set yourself, here or in a document sent to the API, is recorded on the word (`"end_set": true`) and kept through later saves: it is only shortened when the next word now starts before it, and pushed along when the word's own start reaches it. Tapping sets starts only. A document sent to the API may also add, remove or correct words and lines. Then every end without `"end_set": true` is recalculated, so mark the ends you set yourself; the lyrics recorded as used (`lyrics_used.txt`) follow the new words, and the uploaded lyrics are kept.

### Getting the best result

The **?** beside **To check** explains marking, pinning and going through the words to check. The **?** beside **Alignment** says the same as this:

1. A passage far off (more than half a second): place its first word with **S** or **Move word here**, then **Align again**.
2. Mark every word that is still off, and only those: play the song and press `W` or **Mark** as you hear one, without stopping. A word you do not mark never moves; a word you mark is moved even if it was right.
3. Press **Fix marked**, listen, mark what is still off and press it once more. A third time seldom helps.
4. A word still off, or that did not move: place it yourself.

## Optional AI review

Off by default. With `llm_review=true` (or `karaoke make --llm-review`), the pipeline asks an LLM for two narrow things and **checks every answer before using it**:

1. **Lyrics split** — re-break pasted lyrics into one sung phrase per line and blocks. Accepted only if the words are exactly the uploader's words in the same order (only line breaks, case and punctuation may change).
2. **Timing fixes** — the whole song at once, with each word's confidence and the pauses, so a line the aligner guessed can be timed from a copy of it that it heard well. New starts are accepted line by line, only if the words stay in order and none lands in a pause. Pinned words never move, and every moved word is flagged (`llm_fixed`) for you to check. It also runs on **Align again** for a karaoke made with the review.

Anything rejected or failing leaves the automatic result untouched, and the video is still made; accepted and rejected proposals are logged in `changes`. When the review could not run at all (command missing, timeout, login or usage limit error), the karaoke's `review_skipped` field and the list at `/list` say why. An answer that ran but was rejected does not count. The review is ticked by default on the upload form; the API and the command line leave it off.

The model is reached through a command that reads the prompt on stdin and prints the answer, so any CLI works. The default is headless Claude Code (`claude -p`), which uses whatever login that CLI has, for example your Claude subscription (in Docker, the `CLAUDE_CODE_OAUTH_TOKEN` [above](#docker)). **Fix marked** in the editor asks through the same command. Since the lyrics are user input, it runs with no built-in tools and no MCP servers and saves no session; a replacement `KARAOKE_LLM_CMD` should be as limited. That suits a server you run for yourself. If other people will use the service, run Claude Code with an API key (`ANTHROPIC_API_KEY`) instead, and check Anthropic's usage terms. The LLM never hears the audio: it reasons from the same numbers a person would read in `timing.json`.

## A second aligner (optional)

A second aligner listens to the song again and helps in two ways:

- **Word ends.** The app's aligner places each word's start but only guesses where it stops. Where the second aligner starts a word within 0.3 s of the app's start, the word takes its end.
- **Big mistakes.** With the AI review on, the review is shown where the second aligner starts a word more than 0.3 s away, and decides.

There are two, and a new karaoke chooses between them under **Word timing**:

- **Best**, the default: [Echora Kara](https://github.com/hcx-labs/echora-kara). Echora often ends a word while the voice still holds it, so such a word is lengthened, by 1 s at most.
- **Faster**: [HyperSync](https://github.com/HyperAGILab/HyperSync), the second best.

With Kim vocals and the AI review, on hand-timed songs:

| | App alone | Faster | Best |
|---|---|---|---|
| 20 English songs: words to fix | 696 | 296 | 223 |
| English: starts more than 1 s off | 122 | 71 | 48 |
| 19 French songs: words to fix | 621 | 398 | 273 |
| French: starts more than 1 s off | 128 | 86 | 23 |

Each is one run of the review. Echora's authors chose their model with these very songs in view, and the lengthening rule was chosen on them too, so expect less on others. On a laptop without a GPU, Echora took about 1 minute a French song and 2 minutes an English one, HyperSync 34 to 60 s a French one.

**With [Modal](deploy/README.md#modal)** there is nothing to install: both run there on a GPU, on the vocals. Echora's code is AGPL-3.0, so it runs as a program of its own. Its weights and those of MuQ, which it needs, are CC BY-NC 4.0, and HyperSync's are CC BY-NC-SA 4.0: none is for commercial use.

Without Modal, install either or both on the computer that runs the app. A command set this way is used in place of Modal.

### Echora on this computer

To install it, with [uv](https://docs.astral.sh/uv/), Python 3.12 and espeak-ng 1.51 or 1.52 (`apt install espeak-ng`):

```bash
git clone https://github.com/hcx-labs/echora-kara ~/echora-kara && cd ~/echora-kara
git checkout 36924a8
uv venv -p 3.12 && uv pip install -e ".[fusion]" transformers==5.16.1
. .venv/bin/activate && sh scripts/fetch_resources.sh   # dictionaries, and the model that recognises the language
# the two models, 2.7 GB; making a karaoke never downloads them
hf download hcxlabs/echora-kara-700m-muq --revision 7c0cda150c8be886ed5ff2f903460f112cf4c7a2 --local-dir models/echora
hf download OpenMuQ/MuQ-large-msd-iter --revision 0562a57814f6f8bbd9fdea0a25921a2fce1a841a --local-dir models/muq
```

Then, for the app:

```bash
export ECHORA_ALIGN=~/echora-kara/.venv/bin/echora-kara-align
export ECHORA_MODEL=~/echora-kara/models/echora
export ECHORA_MUQ_MODEL=~/echora-kara/models/muq
export KARAOKE_ECHORA_CMD="/path/to/the/app's/python /path/to/this/repository/karaoke/aligners/echora_align.py"
```

It recognises by itself whether the lyrics are French or English, and a line of the other language inside a song. If it cannot tell, or is wrong, set `ECHORA_LANG` to `fr` or `en`. Other languages are not supported.

### HyperSync on this computer

It needs its own PyTorch:

```bash
python -m venv ~/hypersync-env
git clone https://github.com/HyperAGILab/HyperSync && ~/hypersync-env/bin/pip install ./HyperSync
export KARAOKE_HYPERSYNC_CMD="$HOME/hypersync-env/bin/python $PWD/karaoke/aligners/hypersync_align.py"
```

### Either one

It runs when a karaoke is made, and its answer is kept with the karaoke. **Align again** in the editor uses that answer, and asks it again only when the lyrics, the separated vocals or the chosen aligner changed, or none was kept. If the chosen one is not set up, the other runs. If it fails, the karaoke is still made or aligned, with the app's own ends: the making record, or the message after **Align again**, says why.

## Performance

Measured on a 4-CPU cloud server without a GPU, for a 2-minute song:

| Step | Time |
|---|---|
| Demucs separation | ~45 s |
| Alignment (model + Viterbi) | ~20 s |
| Whole pipeline, 1080p, first run (includes loading the models) | ~2 min |
| Whole pipeline, 720p | ~1.5 min |

A GPU brings separation down to a few seconds. Re-rendering after a timing edit skips both models.

## Limits

- Lyrics must be in Latin script (accents are fine); romanise other scripts first.
- One machine, one job at a time (two would not fit in memory): jobs wait in a queue, re-renders, aligning again and uploads ahead of new songs, and are stored as folders. Swap `karaoke/jobs.py` for Redis/RQ or Celery to spread work over several machines.
- Only upload music and lyrics you have the rights to; the API requires `rights_confirmed=true`.

## Development

```bash
pip install -e ".[dev]"        # no PyTorch needed for the unit tests
playwright install chromium    # for the browser tests; without it they are skipped (never in CI)
pytest
# where DejaVu is installed (fonts-dejavu-core), the browser tests lay the pages out in it alone, as CI does
# full pipeline on a real song (needs [ml], ffmpeg and the models):
KARAOKE_E2E_AUDIO=song.mp3 KARAOKE_E2E_LYRICS=lyrics.txt pytest -m slow
```
