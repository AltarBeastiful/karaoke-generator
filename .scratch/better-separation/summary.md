# Better separation: session summary (2026-12-23)

Decisions and findings for the work that is not specced yet. The web redesign, the queue and cancelling are in [the redesign spec](../web-redesign/spec.md) and are not repeated here.

## Goal

A cleaner **Instrumental**: less of the singing left in it, less damage to the music. Keeping backing vocals is a different feature, needing a "karaoke" model, and is left for later.

## Decisions

**Models**

- Offer two better models beside the current `htdemucs`, which stays the default: Kim Mel-Band RoFormer and unwa's InstVoc Duality v2.
- By the owner's ear, Duality seems to keep more detail, and Kim "is not bad as well".
- The model is chosen per song: on the upload form and with a command-line flag.
- BS-RoFormer 1297 is not offered: too slow.

**Where they run**

- On the server, and on the owner's own computer.
- **Dropped on 2026-12-23** (Modal is used instead; uploading tracks you made yourself is deferred, see [the spec](spec.md)): a local command separates the song, uploads it with its vocals and instrumental as a new karaoke with the same options as the form, and prints the link. The server skips separation.
- An existing karaoke can have its separation redone, on the server or locally (locally: dropped, as above), keeping its lyrics and timing edits.

**Storage**

- A limit of 40 GB on everything the app stores replaces the 30-day clearing of vocals and instrumental.
- When full, vocals and instrumental are cleared, least recently used first, those from `htdemucs` before those from the slow models. Videos, uploads and timing are never removed automatically. If those alone reach the limit, new uploads are refused with a message.
- The list shows how much of the limit is used.

## Measurements

One song of 3 min 55 s, on the owner's computer (16 threads, no usable GPU):

| Model | File for `audio-separator` | Model size | Time | Peak memory |
|---|---|---|---|---|
| `htdemucs` (run through the app's code) | | | 1 min 38 s | 2.0 GB |
| Kim | `vocals_mel_band_roformer.ckpt` | 871 MB | 9 min 47 s | 3.0 GB |
| Duality v2 | `melband_roformer_instvox_duality_v2.ckpt` | 1.7 GB | 19 min 19 s | 3.7 GB |
| BS-RoFormer 1297 | `model_bs_roformer_ep_317_sdr_12.9755.ckpt` | 610 MB | stopped, about 1 h 30 projected | 2.5 GB when stopped |

- The server (2 ARM cores, 9 GB for the app) has not been measured. Expect several times these times. Memory should fit.
- The RoFormer models ran through `audio-separator` 0.49.1 on Python 3.13 with CPU PyTorch. It needed `audioread` installed by hand. Its defaults were used.

## Open

- Measure both models on the server, including whether `audio-separator` installs on ARM.
- What the choices are called on the form, with honest times for each.
- Whether the Docker image carries both models (about 2.6 GB more) or downloads them on first use.
- Whether word timing changes with the new vocals. Pause detection and alignment both read them; this was not tested.

## Not chosen

Renting a GPU, or a hosted service such as MVSEP, was only priced: cents per song, with the GPU times assumed rather than measured.
