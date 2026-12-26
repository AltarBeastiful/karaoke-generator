# Backing vocals apart from the lead

Status: resolved

Backlog item 4. The decisions below come from a self-grilling: the owner asked for it and accepted every recommendation in advance.

## Problem Statement

The sing-along player turns all the singing up or down together. I want to keep the backing vocals while the lead singer is silent, as a karaoke does.

## User Stories

1. As a singer, I want to split the backing vocals from the lead on a karaoke, old or new, from the player.
2. As a singer, I want separate **Lead** (starts at 0) and **Backing** (starts at 100 %) volumes, remembered on my device.
3. As the owner, I want a **Backing vocals in the video** setting, saved with the karaoke, and the video remade on request when it differs.
4. As the owner, I want YouTube uploads to follow that setting, with the titles as today.

## Implementation Decisions

- The vocals track is split, not the song ([ADR 0003](../../docs/adr/0003-split-backing-from-the-vocals.md)): lead is what the model finds, backing is the vocals minus it.
- Model: BS-RoFormer Karaoke by frazer & becruily, named in one place (`models.py`).
- Split on request only, as a queued job, and offered only with Modal, as the other RoFormer models are: on a 12-core machine a 4-minute song took 70 minutes. As for them, the server does the work when a call to Modal fails.
- `lead.wav` and `backing.wav` are cache, kept with the stems in the cache entry: cleared with them and remade when needed. The karaoke records that it was split, so a rebuild splits again, and so does separating again.
- The player loads compressed copies, like the other tracks. Before a split it has one **Vocals** slider; after, **Lead** and **Backing**. Lead uses the remembered value of the vocals slider.
- The video setting defaults to off. When on, the backing vocals are part of the instrumental of the video, and the guide vocal is the lead only. The video records what it was made with. The key shifts everything together.
- A setting saved while a render runs is not the one that render records.

## Testing Decisions

- As for the sing-along player: API tests with a stand-in splitter, media tests with tones and ffmpeg, browser tests that listen to the player's output.
- The model itself is checked by running it on real songs; the owner judges the sound.

## Out of Scope

- Splitting every new karaoke automatically, or choosing this on the New karaoke form.
- Choosing among karaoke models in the app.
- Duets (backlog item 6).
