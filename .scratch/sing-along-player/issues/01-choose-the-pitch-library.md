# 01: Choose the pitch-shifting library

**What to build:** A throwaway page, usable on a phone, plays the instrumental and vocals of a real song and changes their key from −6 to +6 semitones with each candidate library. The owner listens and picks one, or none.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Each candidate's licence is stated and allows serving it from this app
- [ ] The page works on a phone over HTTPS, with the song's own tracks
- [x] The owner has picked a library, or has decided what happens to hearing a key change right away

## Comments

Prototype on branch `prototype/pitch-libraries` (`.scratch/sing-along-player/prototype/`; its README says how to run it). The songs are not in git.

Compares Signalsmith Stretch (MIT) with SoundTouchJS's worklet (MPL-2.0), and ffmpeg's `rubberband` as in the video. Rubber Band builds for the browser are GPL and were left out.

Measured in desktop Chromium on a test tone: both reach the right pitch at −6, +2 and +6; both delay the sound by about 0.12 s (the player has to shift the lyrics to match); Signalsmith takes less than half the processing time. Not yet judged: the sound, and how either runs on a phone.

## Answer

**Signalsmith Stretch** (MIT). On a desktop computer both candidates sounded good to the owner; Signalsmith has the simpler licence and needs less processing time.

Not tried on a phone. The phone check in ticket 06 covers it.
