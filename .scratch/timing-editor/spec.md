# Tap-to-fix timing editor

Status: ready-for-agent

## Goal

Fixing a mistimed word should take seconds in the browser instead of editing `timing.json` by hand.

## What it looks like

In the preview page (`/jobs/{id}/player`):

- **Select:** click a word to select it. Flagged words are already outlined.
- **Tap:** while the music plays, press Space when the selected word is sung, which sets its start. Enter moves to the next flagged word.
- **Nudge:** ← and → move the selected word by 50 ms; Shift+arrow moves the whole line.
- **Loop:** the edited line plays from 1 s before it, so you hear the result straight away.
- **Save:** sends the document to `PUT /jobs/{id}/timing`, which validates it and re-renders without the AI models (about a minute). The page shows when the new video is ready.

## Changes

- `karaoke/web.py`: editing in the player script; plain JavaScript, no build step.
- No API change: `PUT /timing` already validates and logs edits as `by: user`.
- Word end times are recomputed on the server after an edit, with the pipeline's rule, so moving a start leaves no overlaps.

## Tests

- API: an edit that moves one word keeps the document valid, and neighbouring end times are adjusted.
- Browser: a Playwright test loads the player with a fixed timing file, selects a word, nudges it, saves, then checks the PUT body.
