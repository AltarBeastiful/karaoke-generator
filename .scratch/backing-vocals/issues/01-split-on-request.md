# 01: Split the backing vocals, and hear them apart

**What to build:** A button in the player splits the karaoke's vocals into lead and backing; then the player has a volume for each.

**Blocked by:** None

**Status:** resolved

- [x] Lead plus backing is the vocals
- [x] Works for a karaoke made before this
- [x] The tracks are cleared and remade like the other stems
- [x] Separating again splits again
- [x] A browser test hears each slider change only its own track

## Answer

`POST /jobs/{id}/split` and two sliders in the player, offered only with Modal. The model was run on one real song on this machine (Avercage, "Embers": 70 minutes on 12 cores). Not run on Modal; the sound has not been judged.
