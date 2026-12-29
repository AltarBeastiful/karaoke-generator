"""Kim, Resurrection and deux vocals against the hand-timed words. ../venv/bin/python score.py  (saved results only)"""
import importlib.util, sys
from pathlib import Path
B = Path(__file__).resolve().parent.parent

def load_module(name, path):
    sys.modules.pop("run", None)
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    sys.path.remove(str(path.parent)); return m

R = load_module("res", B / "resurrection/score.py")
load = R.load
def deux(lang, n):
    d = B / "deux" / lang / n; raw = load(d / "mms.json")
    return {"app": load(d / "reviewed.json"), "mms": R.times(raw), "echora": R.echora(raw, load(d / "echora.json"))}

VOCALS = {"Kim": R.kim, "Resurrection": R.resurrection, "deux": deux}
T = {s: {v: f(*s) for v, f in VOCALS.items()} for s in R.SONGS}
tot = lambda S, v, k: [sum(R.score(T[s][v][k], R.HANDS[s])[i] for s in S) for i in range(6)]
for lang in ("en", "fr"):
    S = [s for s in R.SONGS if s[0] == lang]
    print(f"\n{lang}: {len(S)} songs | words, to fix, starts>.3, starts>1, lost, ends>.3")
    for k, label in (("app", "the app, reviewed"), ("echora", "Echora alone, no review"), ("mms", "MMS_FA alone, no review")):
        for v in VOCALS:
            print(f"  {label:26} {v:13}", tot(S, v, k))
    d = [(s[1], *(R.score(T[s][v]["app"], R.HANDS[s]) for v in ("Kim", "deux"))) for s in S]
    print("  deux against Kim, to fix: better", sum(b[1] < a[1] for _, a, b in d), "same",
          sum(b[1] == a[1] for _, a, b in d), "worse", sum(b[1] > a[1] for _, a, b in d))
    for n, a, b in sorted(d, key=lambda r: r[1][1] - r[2][1]):
        if a[1] != b[1] or a[3] != b[3]:
            print(f"    {n[:42]:42} to fix {a[1]:3} -> {b[1]:3}   starts>1 {a[3]:3} -> {b[3]:3}")
