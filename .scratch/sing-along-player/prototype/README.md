# PROTOTYPE: pitch-shifting libraries (ticket 01)

Question: which library should change the key in the sing-along player, judged by ear and on a phone?

    python3 -m http.server 8765 --bind 127.0.0.1 -d .scratch/sing-along-player/prototype

`songs/<name>/` holds `instrumental.m4a`, `vocals.m4a` and, for the reference, the same shifted by ffmpeg's rubberband
(`instrumental-6.m4a` … `instrumental6.m4a`). It is not in git: the songs are copyrighted. A phone needs HTTPS.

Candidates: Signalsmith Stretch 1.3.2 (MIT), @soundtouchjs/audio-worklet 2.1.1 (MPL-2.0).
Left out: the Rubber Band WebAssembly builds (GPL).
