from rule import *
import csv
from big_errors import A
J=B/"french-jamendo"; O=B/"echora-twice"
def st(d): return [[w["start"],w["end"]] for w in timing.flat_words(d["lines"])]
data=[]
for n in (J/"songs.txt").read_text().split("\n")[:-1]:
    d=J/"songs"/n; ref=[[float(r["word_start"]),float(r["word_end"])] for r in csv.DictReader(open(J/"words"/f"{n}.csv"))]
    data.append(("fr",n,ref,json.loads((d/"reviewed-today.json").read_text()),json.loads((d/"reviewed-second.json").read_text()),d/"vocals-kim.flac"))
for s in A:
    if not s["extra"]: data.append(("en",s["id"],s["hand"],s["s"]["kim:today"],json.loads((B/"explore-align/ek-run/reviewed/second"/f"{s['id']}.json").read_text()),B/"hand-report/songs"/s["id"]/"vocals-kim.flac"))
def big(t,h): return sum(abs(a[0]-b[0])>1 for a,b in zip(t,h))
def s3(t,h): return sum(abs(a[0]-b[0])>.3+1e-9 for a,b in zip(t,h))
rng=np.random.default_rng(1)
for l in("fr","en"):
    R={k:[] for k in("today","once","once+rule","twice","twice+rule")}; names=[]
    for a,n,h,t,e,v in data:
        f=O/f"{l}-{n}.json"
        if a!=l or not f.exists(): continue
        L=level(v); w=st(json.loads(f.read_text())["doc"]); names.append(n)
        for k,x in (("today",t),("once",e),("once+rule",lengthen(e,L,len(L)*H)),("twice",w),("twice+rule",lengthen(w,L,len(L)*H))): R[k].append((score(x,h),s3(x,h),big(x,h)))
    print(l,len(names),"songs: to fix, starts>.3, starts>1")
    b=[x[0] for x in R["once"]]
    for k,v in R.items():
        g=[x[0] for x in v]; d=np.array(g)-np.array(b); bs=[d[rng.integers(0,len(d),len(d))].sum() for _ in range(5000)]
        print(f"  {k:11}",[sum(x[i] for x in v) for i in range(3)],"vs once: better",(d<0).sum(),"worse",(d>0).sum(),"95%",np.percentile(bs,[2.5,97.5]).astype(int))
    print("  worst for twice+rule:",sorted([(x[0]-y[0],x[2]-y[2],n[:25]) for x,y,n in zip(R["twice+rule"],R["once"],names)],reverse=True)[:4])
print("cost $%.2f"%sum(json.loads(f.read_text())["cost"] for f in O.glob("*.json")))
