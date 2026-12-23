# 01: Choose Kim or Duality for a new karaoke

**What to build:** A new karaoke can be separated with the current model (still the default), Kim or Duality, chosen on the form, in the API or with a command-line flag. The better two run on the server's processor. Start by putting the current separation behind one separator interface (song and model in, vocals and instrumental out), then add the second engine behind it.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The form offers the three choices with the current model selected; the API field is optional; the command line has a flag
- [x] An unknown model is refused with a message
- [x] The same song with another model is separated afresh; with the same model it comes from the cache
- [x] A karaoke's details show the model that made its tracks
- [x] Cancelling during a RoFormer separation stops it and leaves nothing half-written
- [x] No progress percentage is shown where the engine gives none
- [x] The server image builds on ARM with both models in it, `diffq` compiled, and PyTorch and torchaudio pinned to matching versions
- [x] Tested through the app with a stand-in separator

Spec: [better separation](../spec.md)

## Answer

Built. The server image was built and run on the ARM server with all three models on a 15 s synthetic clip; quality and word timing on a real song are ticket 07's to check.
