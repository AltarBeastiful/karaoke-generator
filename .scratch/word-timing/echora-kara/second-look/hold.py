"""Echora Hold: Echora as second aligner, its cut-short words lengthened as scripts/echora_align.py does.
Echora Double-Check: the same after a second AI review that is not shown Echora. No model or review is run here."""
import importlib.util, json, sys
from pathlib import Path
B = Path.home() / ".cache/karaoke-bench"; REPO = Path.home() / "projects/karaoke-generator"
sys.path.insert(0, str(REPO))
from karaoke import hypersync, timing
spec = importlib.util.spec_from_file_location("ea", REPO / "karaoke/aligners/echora_align.py"); ea = importlib.util.module_from_spec(spec); spec.loader.exec_module(ea)
def held(times, raw, level):
    words = [{"text": "a", "start": s, "end": e} for s, e in times]
    heard = [{"text": "a", "start": t[0] if t else 0, "end": t[2] if t else 0, "skipped": not t} for t in raw]
    assert len(words) == len(heard)
    for w in heard:
        if not w["skipped"]: ea.lengthen(w, level)
    hypersync.use_ends({"duration": len(level) * ea.FRAME, "lines": [{"words": words}]}, {"lines": [{"words": heard}]})
    return [[w["start"], w["end"]] for w in words]
def make(raw, voice, reviewed, double, out):
    level = ea.loudness(str(voice))
    out("hold").write_text(json.dumps(held(json.loads(reviewed.read_text()), raw, level)))
    if double.exists():
        t = [[w["start"], w["end"]] for w in timing.flat_words(json.loads(double.read_text())["doc"]["lines"])]
        out("double").write_text(json.dumps(held(t, raw, level)))
J, E = B / "french-jamendo", B / "explore-align/ek-run"
for n in (J / "songs.txt").read_text().split("\n")[:-1]:
    d = J / "songs" / n
    make(json.loads((d / "ek.json").read_text()), d / "vocals-kim.flac", d / "reviewed-second.json", B / "echora-after" / f"fr-{n}.json", lambda m: d / f"reviewed-{m}.json")
for m in ("hold", "double"): (E / "reviewed" / m).mkdir(exist_ok=True)
for n in [*(B / "songs.txt").read_text().split("\n")[:-1], "Toi_et_Moi"]:  # Je sais is left out: it is being judged blind
    make(json.loads((E / "kim" / f"{n}.json").read_text())["times"], B / "hand-report/songs" / n / "vocals-kim.flac",
         E / "reviewed/second" / f"{n}.json", B / "echora-after" / f"en-{n}.json", lambda m: E / "reviewed" / m / f"{n}.json")
