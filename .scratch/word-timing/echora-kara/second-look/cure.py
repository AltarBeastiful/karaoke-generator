import sys,json,copy
sys.path.insert(0,"/home/remi/projects/karaoke-generator/.scratch/word-timing/trial")
import prepare as P
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
N0=P.review.SECOND_NOTE
N1=N0.rstrip("\n")+"""
No fourth item only means that they started the word at about the same time. It does not mean the start is right: aligners
often make the same mistake, above all on short words sung again and again. So check the lines without any fourth
item against their repeats too, exactly as you would with one aligner.

"""
def rev(doc,heard,note=N0):
    llm=P.reviewer(); doc=copy.deepcopy(doc); s=P.hypersync.starts(doc,heard) if heard else None
    real=P.review.TIMING_PROMPT
    ask=(lambda p:llm(p.replace(N0,note))) if note!=N0 else llm
    n=len(doc["changes"]); P.review.review_timing(doc,ask,s); P.check(llm,doc["changes"][n:]); return P.timing.validate(doc),llm.usage
def note(f,h): 
    d,u=rev(f,h,N1); P.hypersync.use_ends(d,h); return {"doc":d,"cost":u.get("cost",0)}
def twice(f,h):
    d,u=rev(f,None); d,v=rev(d,h); P.hypersync.use_ends(d,h); return {"doc":d,"cost":u.get("cost",0)+v.get("cost",0)}
def noted_twice(f,h):
    d,u=rev(f,None); d,v=rev(d,h,N1); P.hypersync.use_ends(d,h); return {"doc":d,"cost":u.get("cost",0)+v.get("cost",0)}
WAYS={"note":note,"twice":twice,"noted_twice":noted_twice}
if __name__=="__main__":
    W=Path.home()/"karaoke-compare/trial/work/Je sais"; f,h=[json.loads((W/n).read_text()) for n in("first.json","heard.json")]
    O=Path("/tmp/claude-1000/s/407539476750/scratchpad/cure"); O.mkdir(exist_ok=True)
    def go(a): k,i=a; P.kept(O/f"{k}-{i}.json",lambda:WAYS[k](f,h))
    with ThreadPoolExecutor(4) as p: list(p.map(go,[(k,i) for k in WAYS for i in range(5)]))
    ws=[w["text"] for w in P.timing.flat_words(f["lines"])]; idx=[i for i in range(1,len(ws)-1) if "bien" in ws[i] and "hein" in ws[i+1].lower()]
    s0=[w["start"] for w in P.timing.flat_words(f["lines"])]; tod=[w["start"] for w in P.timing.flat_words(json.loads((W/"today.json").read_text())["lines"])]
    for x in sorted(O.glob("*.json")):
        d=json.loads(x.read_text()); s=[w["start"] for w in P.timing.flat_words(d["doc"]["lines"])]
        print(x.stem.ljust(14),[[round(s[j]-s[i],2) for j in range(i+1,i+3)] for i in idx],"moved",sum(abs(a-b)>.05 for a,b in zip(s,s0)),"far from today",[(ws[i],s[i],tod[i]) for i in range(len(s)) if abs(s[i]-tod[i])>.3],"$%.2f"%d["cost"])
