# Lyric finder

Status: resolved

The upload form finds the lyrics of the chosen song, so they need not be pasted.

## Decisions

- Source: LRCLIB only, no scraping and no transcription.
- Artist and title come from the file's tags, else its "Artist - Title" name, without extras such as "(Official Video)".
- Found lyrics appear in the lyrics box to be read and edited before the job starts.
- Matches are listed in a small list: the same artist and title first, then by closeness to the audio's duration.
- A match is filled in on its own only when the names agree and the duration is within 5 s. Otherwise the uploader picks.
- A title tag without an artist tag takes the artist from an "Artist - Title" file name with that same title.
- Words only. LRCLIB's line timings are ignored; the alignment does all the timing.
- What the uploader typed is never overwritten unless they pick a match.
- Nothing found: paste the lyrics, as before.
- Web form and API only, not the command line.

## Out of scope: downloading audio

Dropped on 2026-12-22. YouTube refused `yt-dlp` on the server ("Sign in to confirm you're not a bot"),
also with a PO token provider, while the same download worked from a home connection.
A tunnel through a home computer was rejected. Songs are downloaded by hand and uploaded.
