# 06: Change the key while singing

**What to build:** −/+ buttons from −6 to +6 semitones, heard at once while the song plays, with the offset shown ("Key +2") and one press back to the original. The key is saved with the karaoke as it is pressed.

**Blocked by:** 01, 03

**Status:** resolved

- [x] Tempo and lyric timing do not change
- [x] The lyrics are shifted to match the pitch shifter's delay (about 0.12 s with Signalsmith Stretch, see ticket 01)
- [x] The key is there on another device
- [x] It survives a timing save, aligning again and separating again
- [x] Edit timing plays the original key
- [x] A browser test measures that the pitch of what is heard changes
- [ ] The owner has checked the sound and smoothness on a phone

## Answer

Signalsmith Stretch, vendored. Changing the key needs HTTPS or localhost. The owner's phone check is still to do.
