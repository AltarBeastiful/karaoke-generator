import json,sys
from pathlib import Path
import numpy as np, soundfile as sf
B=Path.home()/".cache/karaoke-bench"; sys.path[:0]=["/home/remi/projects/karaoke-generator",str(B/"hand-report")]
from karaoke import timing
H=.02
def level(p):
    v,sr=sf.read(p,dtype="float32",always_2d=True); v=v.mean(1); k=int(sr*H); n=len(v)//k
    return np.sqrt((v[:n*k].reshape(n,k)**2).mean(1))
def lengthen(ws,L,dur,part=.5,most=1.):
    out=[]
    for i,(s,e) in enumerate(ws):
        lim=min(e+most, ws[i+1][0] if i+1<len(ws) else dur)
        a,b=int(s/H),max(int(s/H)+1,int(round(e/H))); 
        pk=L[a:b].max() if len(L[a:b]) else 1e9; k=b
        while k<len(L) and k*H<lim and L[k]>=part*pk: k+=1
        out.append([s,max(e,min(lim,k*H)) if k>b else e])
    return out
def score(t,h):
    x=[abs(a[0]-b[0])>.3+1e-9 for a,b in zip(t,h)]; y=[abs(a[1]-b[1])>.3+1e-9 for a,b in zip(t,h)]
    return sum(p or q for p,q in zip(x,y))
if __name__=="__main__":
    import csv
    from big_errors import A
    J=B/"french-jamendo"; songs={"fr":[],"en":[]}
    for n in (J/"songs.txt").read_text().split("\n")[:-1]:
        d=J/"songs"/n; ref=[[float(r["word_start"]),float(r["word_end"])] for r in csv.DictReader(open(J/"words"/f"{n}.csv"))]
        songs["fr"].append((n,json.loads((d/"reviewed-second.json").read_text()),ref,level(d/"vocals-kim.flac")))
    for s in A:
        if s["extra"]: continue
        songs["en"].append((s["id"],json.loads((B/"explore-align/ek-run/reviewed/second"/f"{s['id']}.json").read_text()),s["hand"],level(B/"hand-report/songs"/s["id"]/"vocals-kim.flac")))
    for l,S in songs.items():
        base=[score(t,h) for _,t,h,_ in S]; print(l,"as is",sum(base))
        for part in (.3,.4,.5,.6,.7):
            for most in (.5,1.,2.):
                g=[score(lengthen(t,L,len(L)*H,part,most),h) for _,t,h,L in S]
                print(f"   part {part} most {most}: {sum(g)}  better {sum(a<b for a,b in zip(g,base))} worse {sum(a>b for a,b in zip(g,base))}")
    W=Path.home()/"karaoke-compare/trial/work/Je sais"; R=lambda n:[[w["start"],w["end"]] for w in timing.flat_words(json.loads((W/n).read_text())["lines"])]
    t,e=R("today.json"),R("echora.json"); L=level(W/json.loads((W/"sound.json").read_text())["vocals"]); m=lengthen(e,L,157.25)
    words=[w["text"] for w in timing.flat_words(json.loads((W/"today.json").read_text())["lines"])]
    D=json.loads((W.parents[1]/"data.js").read_text().split("=",1)[1].rstrip(";\n"))[0]["passages"]
    for p,a in zip(D,"T T = T T E E E T T E = T T".split()):
        print("prefers",a,p["at"],"|".join(f"{words[i]} today {t[i][1]:.2f} echora {e[i][1]:.2f}->{m[i][1]:.2f}" for i in range(p["first"],p["last"]+1) if abs(t[i][1]-e[i][1])>.05))
    print("changed words in Je sais",sum(x!=y for x,y in zip(m,e)),"of",len(e))
