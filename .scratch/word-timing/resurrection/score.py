"""Kim against Resurrection vocals, against the hand-timed words. ../venv/bin/python score.py  (saved results only)"""
import json, sys
from pathlib import Path
from run import BENCH, FRENCH, HERE, SONGS, hypersync, timing
sys.path.insert(0, str(BENCH / "hand-report"))
from big_errors import A

HAND = {s["id"]: s["hand"] for s in A if not s["extra"]}
sys.path.insert(0, str(FRENCH))
import csv
def french(n):
    with open(FRENCH / "words" / f"{n}.csv", encoding="utf-8") as f:
        return [[float(r["word_start"]), float(r["word_end"])] for r in csv.DictReader(f)]
HANDS = {(lang, n): HAND[n] if lang == "en" else french(n) for lang, n in SONGS}
load = lambda p: json.loads(p.read_text())
times = lambda doc: [[w["start"], w["end"]] for w in timing.flat_words(doc["lines"])]

def echora(doc, heard):  # Echora alone; a word it gave no time sits after the one before
    out = []
    for t in hypersync._match(timing.flat_words(doc["lines"]), heard):
        out.append(list(t) if t else [out[-1][1]] * 2 if out else [0., 0.])
    return out

def kim(lang, n):
    if lang == "en":
        d = BENCH / "explore-align"
        raw = load(d / "hs-run/app" / f"{n}.raw.json")
        ek = load(d / "ek-run/kim" / f"{n}.json")["times"]
        made = load(d / "ek-run/reviewed/hold" / f"{n}.json")
    else:
        d = FRENCH / "songs" / n
        raw, ek, made = load(d / "mms.json"), load(d / "ek.json"), load(d / "reviewed-hold.json")
    heard = {"lines": [{"words": [{"text": w["text"], "start": t[0], "end": t[2]} if t else
                                  {"text": w["text"], "start": 0, "end": 0, "skipped": True}
                                  for w, t in zip(timing.flat_words(raw["lines"]), ek)]}]}
    return {"app": made, "mms": times(raw), "echora": echora(raw, heard)}

def resurrection(lang, n):
    d = HERE / lang / n
    raw = load(d / "mms.json")
    return {"app": load(d / "reviewed.json"), "mms": times(raw), "echora": echora(raw, load(d / "echora.json"))}

def score(t, h):
    assert len(t) == len(h)
    x = [abs(a[0] - b[0]) for a, b in zip(t, h)]; y = [abs(a[1] - b[1]) for a, b in zip(t, h)]
    lost = run = 0
    for v in [*x, 0]:
        if v > .5: run += 1
        else: lost += run >= 3; run = 0
    return [len(x), sum(a > .3 + 1e-9 or b > .3 + 1e-9 for a, b in zip(x, y)), sum(a > .3 + 1e-9 for a in x),
            sum(a > 1 for a in x), lost, sum(b > .3 + 1e-9 for b in y)]

if __name__ == "__main__":
    have = [s for s in SONGS if (HERE / s[0] / s[1] / "reviewed.json").exists()]
    T = {s: {"Kim": kim(*s), "Resurrection": resurrection(*s)} for s in have}
    for lang in ("en", "fr"):
        S = [s for s in have if s[0] == lang]
        if not S: continue
        print(f"\n{lang}: {len(S)} songs | words, to fix, starts>.3, starts>1, lost, ends>.3")
        for k, label in (("app", "the app, reviewed"), ("echora", "Echora alone, no review"), ("mms", "MMS_FA alone, no review")):
            for v in ("Kim", "Resurrection"):
                print(f"  {label:26} {v:13}", [sum(score(T[s][v][k], HANDS[s])[i] for s in S) for i in range(6)])
        d = [(s[1], score(T[s]["Kim"]["app"], HANDS[s]), score(T[s]["Resurrection"]["app"], HANDS[s])) for s in S]
        print("  Resurrection against Kim, to fix: better", sum(b[1] < a[1] for _, a, b in d), "same",
              sum(b[1] == a[1] for _, a, b in d), "worse", sum(b[1] > a[1] for _, a, b in d))
        for n, a, b in sorted(d, key=lambda r: r[1][1] - r[2][1]):
            print(f"    {n[:42]:42} to fix {a[1]:3} -> {b[1]:3}   starts>1 {a[3]:3} -> {b[3]:3}  of {a[0]}")
