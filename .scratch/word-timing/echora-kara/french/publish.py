"""Put every finished French song in the report, and keep doing so until all have all three aligners.
../venv/bin/python publish.py [--watch]"""
import json, subprocess, sys, time
from pathlib import Path
import numpy as np, soundfile as sf
from common import D, NAMES, reference, texts
from score import load
PAGE = Path.home() / "karaoke-compare/hand-timed"
KEYS = {"MMS_FA": "kim:mms", "HyperSync": "hypersync:frkim", "Echora": "echora:raw",
        "MMS_FA starts, HyperSync ends": "kim:mms_hs", "MMS_FA starts, Echora ends": "kim:mms_ek"}
REVIEWED = {"today": "kim:today", "hs": "kim:second_aligner", "second": "kim:ek_second", "places": "echora:placed"}
def peaks(x, sr):
    m, hop = np.abs(x).max(axis=1), sr // 100
    p = np.array([m[i:i + hop].max() for i in range(0, len(m), hop)])
    return np.round(p / (p.max() or 1) * 56).astype(int).tolist()
def mp3(src, to):
    part = to.with_suffix(".part.mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-b:a", "160k", str(part)], check=True, stdin=subprocess.DEVNULL); part.rename(to)
def media(n):
    """The sounds and the voice's outline, once a song."""
    js = PAGE / "data" / f"{n}.js"
    if js.exists(): return
    d, out = D / "songs" / n, PAGE / "audio" / n; out.mkdir(parents=True, exist_ok=True)
    voc, sr = sf.read(d / "vocals-kim.flac", dtype="float32", always_2d=True)
    mix, sr2 = sf.read(d / "song.wav", dtype="float32", always_2d=True)
    assert sr == sr2, (sr, sr2)
    k = min(len(voc), len(mix)); inst = d / "inst.wav"
    sf.write(inst, np.clip(mix[:k] - voc[:k], -1, 1), sr)
    mp3(d / "song.wav", out / "mix.mp3"); mp3(d / "vocals-kim.flac", out / "voc-kim.mp3"); mp3(inst, out / "inst-kim.mp3"); inst.unlink()
    js.write_text(f"SONG[{json.dumps(n)}] = {json.dumps({'id': n, 'peaks-kim': peaks(voc, sr)})};\n")
r = lambda x: round(x, 3)
def publish():
    songs = []
    for n in NAMES:
        got = load(n)
        if "Echora" not in got: continue
        hand = reference(n); L = texts(n)
        for k, v in got.items(): assert len(v) == len(hand), (n, k)
        media(n)
        got = {KEYS[k]: v for k, v in got.items()}
        for m, k in REVIEWED.items():
            f = D / "songs" / n / f"reviewed-{m}.json"
            if f.exists(): got[k] = json.loads(f.read_text())
        songs.append({"id": n, "name": n.replace("_-_", " - ").replace("_", " "), "extra": False, "unchecked": False,
                      "duration": sf.info(D / "songs" / n / "song.wav").duration, "words": [w for t in L for w in t.split()],
                      "lines": [len(t.split()) for t in L], "hand": [[r(a), r(b)] for a, b in hand],
                      "s": {k: [[r(a), r(b)] for a, b in v] for k, v in got.items()}})
    part = PAGE / "data/fr.part"
    part.write_text(f"var FR = {json.dumps(songs, separators=(',', ':'))};\n"); part.rename(PAGE / "data/fr.js")
    return len(songs), sum("hypersync:frkim" in s["s"] for s in songs)
state = lambda: sorted(str(p) for p in D.glob("songs/*/*.json"))
seen = None
while True:
    if (now := state()) != seen:
        time.sleep(1)
        try:
            got = publish()
        except (ValueError, OSError) as e:  # a file still being written: next time round
            if "--watch" not in sys.argv: raise
            print("again:", repr(e)[:200], flush=True); time.sleep(10); continue
        seen = now
        print("RESULT published: %d songs, %d with HyperSync" % got, flush=True)
        if got[1] == len(NAMES): break
    if "--watch" not in sys.argv: break
    time.sleep(10)
