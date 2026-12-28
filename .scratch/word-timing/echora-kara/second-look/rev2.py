import cure, sys, json
from cure import *
def after(f,h):
    d,u=rev(f,h); d,v=rev(d,None); P.hypersync.use_ends(d,h); return {"doc":d,"cost":u.get("cost",0)+v.get("cost",0)}
B=Path.home()/".cache/karaoke-bench"; O=B/"echora-after"; O.mkdir(exist_ok=True)
W=Path.home()/"karaoke-compare/trial/work/Je sais"
def job(a):
    l,n=a
    try:
        if l=="js": f,h=[json.loads((W/x).read_text()) for x in("first.json","heard.json")]
        else:
            if l=="fr":
                d=B/"french-jamendo/songs"/n; f=json.loads((d/"mms.json").read_text()); T=json.loads((d/"ek.json").read_text())
            else:
                f=json.loads((B/"explore-align/hs-run/app"/f"{n}.raw.json").read_text()); T=json.loads((B/"explore-align/ek-run/kim"/f"{n}.json").read_text())["times"]
            h={"lines":[{"words":[{"text":w["text"],"start":t[0],"end":t[2]} if t else {"text":w["text"],"start":0,"end":0,"skipped":True} for w,t in zip(P.timing.flat_words(f["lines"]),T)]}]}
        P.kept(O/f"{l}-{n}.json",lambda:after(f,h)); print("ok",l,n,flush=True)
    except Exception as e: print("FAILED",l,n,str(e)[-120:],flush=True)
fr=(B/"french-jamendo/songs.txt").read_text().split("\n")[:-1]; en=(B/"songs.txt").read_text().split("\n")[:-1]
with ThreadPoolExecutor(6) as p: list(p.map(job,[("js",str(i)) for i in range(5)]+[("fr",n) for n in fr]+[("en",n) for n in en]))
print("ALL DONE")
