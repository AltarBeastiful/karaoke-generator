# 07: Measure the models and name the choices

**What to build:** The form shows names and time estimates based on measurements, and Duality is offered on the server's processor only if the owner still wants it at its measured time.

**Blocked by:** 02

**Status:** resolved

**Names picked by the owner on 2026-12-23:** Fast (`htdemucs`), High quality (Duality), Alternative (Kim).

- [x] Times and peak memory for Kim and Duality on the server's processor, and times and cost on Modal, recorded in the spec
- [x] Word timing compared between htdemucs vocals and the new vocals on one song, and the result recorded
- [x] The owner picks the names and decides about Duality on the processor
- [x] The form and README show them

Spec: [better separation](../spec.md)

## Comments

Measured and recorded in the spec (Duality was not measured on the server processor: the benchmark was stopped by the owner). Left for the owner: pick the three names, and decide whether Duality is offered on the processor; then the form and README get them. Word timing moved by more than 300 ms for about 1 word in 5 against htdemucs, not checked by ear.

## Answer

The owner decided on 2026-12-23: High quality and Alternative are offered only when Modal is set up, so neither runs on the server processor by choice (a failed Modal call still falls back to it). High quality is then the default for a new karaoke, and Fast without Modal; this replaces stories 2 and 13 of the spec where they differ. Time estimates are in the README, not on the form.
