"""French, Kim vocals, no review. ../venv/bin/python score.py"""
import json
from common import D, NAMES, reference, texts
from karaoke import hypersync, timing
def fill(ts):
    m = []
    for t in ts: m.append(list(t) if t else [m[-1][1]] * 2 if m else [0., 0.])
    return m
def load(n):
    d = D / "songs" / n; doc = json.loads((d / "mms.json").read_text()); words = timing.flat_words(doc["lines"])
    r = {"MMS_FA": [[w["start"], w["end"]] for w in words]}
    if (d / "ek.json").exists(): r["Echora"] = fill([t and [t[0], t[2]] for t in json.loads((d / "ek.json").read_text())])
    if (d / "hs.json").exists(): r["HyperSync"] = fill(hypersync._match(words, json.loads((d / "hs.json").read_text())))
    for k in ("HyperSync", "Echora"):
        if k in r:
            m = r["MMS_FA"]; r[f"MMS_FA starts, {k} ends"] = [[a, max(a + .02, min(y[1] if abs(y[0] - a) <= .3 else b, max(m[i+1][0] if i + 1 < len(m) else doc["duration"], a + .02)))] for i, ((a, b), y) in enumerate(zip(m, r[k]))]
    return r
def score(t, h):
    x = [abs(a[0] - b[0]) for a, b in zip(t, h)]; y = [abs(a[1] - b[1]) for a, b in zip(t, h)]; lost = run = 0
    for v in [*x, 0]:
        if v > .5: run += 1
        else: lost += run >= 3; run = 0
    return [len(x), sum(a > .3 + 1e-9 or b > .3 + 1e-9 for a, b in zip(x, y)), sum(a > .3 + 1e-9 for a in x), sum(a > 1 for a in x), lost, sum(b > .3 + 1e-9 for b in y), sum(b > 1 for b in y)]
if __name__ == "__main__":
    R = {n: load(n) for n in NAMES}; keys = max(R.values(), key=len).keys()
    for full in ([k for k in keys if "HyperSync" not in k], list(keys)):
        S = [n for n in NAMES if all(k in R[n] for k in full)]
        if not S: continue
        print(len(S), "songs: words | to fix | starts>.3 | starts>1 | lost | ends>.3 | ends>1")
        T = {n: {k: score(R[n][k], reference(n)) for k in full} for n in S}
        for k in full: print(f"  {k:30}", [sum(T[n][k][i] for n in S) for i in range(7)])
    print("per song: to fix / starts>1")
    for n in S: print(f"  {n[:40]:40}", {k: (T[n][k][1], T[n][k][3]) for k in full})
