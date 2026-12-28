"""Echora Kara against the saved runs, without any review. Free: only saved results are read."""
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "hand-report"))
from big_errors import A
from fuse import fuse

SONGS = [s for s in A if not s["extra"]]
HSKIM = {s["id"]: json.loads((HERE.parent / "hs-run/on/kim" / f"{s['id']}.align.json").read_text())["times"] for s in SONGS}
RAWKIM = {}
for s in SONGS:
    d = json.loads((HERE.parent / "hs-run/app" / f"{s['id']}.raw.json").read_text())
    RAWKIM[s["id"]] = [[w["start"], w["end"]] for ln in d["lines"] for w in ln["words"]]


def ek(kind, end=1):
    out = {}
    for s in SONGS:
        t = json.loads((HERE / kind / f"{s['id']}.json").read_text())["times"]
        assert len(t) == len(s["hand"]), s["id"]
        made = []
        for w in t:
            made.append([w[0], w[end]] if w else [made[-1][1]] * 2 if made else [0., 0.])
        out[s["id"]] = made
    return out


def row(tag, runs):
    a = e = both = a5 = a1 = lost = ea = 0
    n = 0
    for s in SONGS:
        run = 0
        for w, h in [*zip(runs[s["id"]], s["hand"]), (None, None)]:
            bad = w is not None and abs(w[0] - h[0]) > .3 + 1e-9
            if w is not None:
                x, y = abs(w[0] - h[0]), abs(w[1] - h[1])
                n += 1; a += bad; e += y > .3 + 1e-9; both += bad or y > .3 + 1e-9; a5 += x > .5; a1 += x > 1; ea += y > 1
            if bad:
                run += 1
            else:
                lost += run >= 3; run = 0
    print(f"{tag:46} fix {both:4} | starts >0.3 {a:4} >0.5 {a5:4} >1 {a1:4} lost {lost:3} | ends >0.3 {e:4} >1 {ea:4} | {n}")


if __name__ == "__main__":
    S = lambda k: {s["id"]: s["s"][k] for s in SONGS}
    on = lambda st, en: {s["id"]: fuse(s, st[s["id"]], en[s["id"]]) for s in SONGS}
    K = {k: ek(k) for k in ("mix", "kim")}
    Q = {k: ek(k, 2) for k in ("mix", "kim")}
    today, best = S("kim:today"), S("kim:second_aligner")
    print("PLACING EVERY WORD, NO REVIEW")
    row("MMS_FA, Kim", RAWKIM); row("HyperSync, mix", S("hypersync:raw")); row("HyperSync, Kim", HSKIM); row("HyperSync, deux", S("hsdeux:raw"))
    for k in K:
        row(f"Echora, {k}", K[k]); row(f"Echora, {k}, acoustic ends", Q[k]); row(f"Echora, {k} + HyperSync (Kim) ends", on(K[k], HSKIM))
    print("ENDS ONLY, today's starts (after today's review)")
    row("app today", today); row("+ HyperSync ends (Kim)", on(today, HSKIM)); row("+ HyperSync ends (deux)", on(today, S("hsdeux:raw")))
    for k in K:
        row(f"+ Echora {k} ends", on(today, K[k])); row(f"+ Echora {k} acoustic ends", on(today, Q[k]))
    print("BEST SO FAR (after its review)")
    row("Kim with HyperSync", best)
    for k in K:
        good = big = 0
        for s in SONGS:
            for w, x, h in zip(best[s["id"]], K[k][s["id"]], s["hand"]):
                if abs(w[0] - h[0]) > 1:
                    big += 1; good += abs(x[0] - h[0]) <= .3
        print(f"  of its {big} starts > 1 s off, Echora {k} has {good} right")
        r = [0, 0, 0]
        for s in SONGS:
            for m, y, x, h in zip(RAWKIM[s["id"]], HSKIM[s["id"]], K[k][s["id"]], s["hand"]):
                gm, gy = abs(m[0] - h[0]) <= .3, abs(y[0] - h[0]) <= .3
                if gm != gy:
                    r[0] += 1; r[1] += abs(x[0] - h[0]) <= .3
                elif not gm:
                    r[2] += abs(x[0] - h[0]) <= .3
        print(f"  where just one of MMS_FA and HyperSync is right ({r[0]}), Echora {k} is right {r[1]}; where both are wrong, right {r[2]}")
