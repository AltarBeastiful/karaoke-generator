import json
from score import *
for m in ("second","places"):
    r={s["id"]:json.loads((HERE/"reviewed"/m/f"{s['id']}.json").read_text()) for s in SONGS}
    row(f"Echora {m}, reviewed",r)
    logs=[json.loads((HERE/"reviewed"/m/f"{s['id']}.log.json").read_text())["usage"] for s in SONGS]
    print("  models",{u.get("model") for u in logs},"cost $%.2f"%sum(u.get("cost",0) for u in logs))
    best=S_best={s["id"]:s["s"]["kim:second_aligner"] for s in SONGS}
    f=lambda t,s:(sum(abs(w[0]-h[0])>.3+1e-9 or abs(w[1]-h[1])>.3+1e-9 for w,h in zip(t,s["hand"])),sum(abs(w[0]-h[0])>1 for w,h in zip(t,s["hand"])))
    d=[(s["id"],f(best[s["id"]],s),f(r[s["id"]],s)) for s in SONGS]
    print("  better",sum(b[0]<a[0] for _,a,b in d),"same",sum(b[0]==a[0] for _,a,b in d),"worse",[x for x in d if x[2][0]>x[1][0]],"| more >1s:",[x for x in d if x[2][1]>x[1][1]])
row("best so far", {s["id"]:s["s"]["kim:second_aligner"] for s in SONGS})
