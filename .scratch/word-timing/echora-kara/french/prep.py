"""Kim vocals, then the app's aligner (MMS_FA), unreviewed. ../venv/bin/python prep.py SHARD OF"""
import json, sys, time, traceback
from common import D, NAMES
import benchmark as B, soundfile as sf, numpy as np, torch
from karaoke import align, media, separate, timing, vad
torch.set_num_threads(8)
k, of = map(int, sys.argv[1:])
for n in NAMES[k::of]:
    d = D / "songs" / n; d.mkdir(parents=True, exist_ok=True)
    try:
        t = time.time(); voc = d / "vocals-kim.flac"; wav = d / "song.wav"
        if not voc.exists():
            media.decode(D / "mp3" / f"{n}.mp3", wav, 900)
            v, _, sr = separate.run_model(wav, "kim")
            peak = np.abs(v).max(); part = d / "part.flac"
            sf.write(part, v * (.99 / peak if peak > .99 else 1), sr, subtype="PCM_16"); part.rename(voc)
        if not (d / "mms.json").exists():
            v, sr = sf.read(voc, dtype="float32"); lines = B.lines_of(n); pauses = vad.pauses(v, sr)
            (d / "mms.json").write_text(json.dumps(timing.build(lines, align.align(v, sr, lines, pauses), pauses, len(v) / sr)))
        print(f"RESULT prep {n} {time.time()-t:.0f}s", flush=True)
    except Exception:
        traceback.print_exc(); print("RESULT FAILED prep", n, flush=True)
