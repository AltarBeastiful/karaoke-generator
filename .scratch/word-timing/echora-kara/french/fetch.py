import json, sys
from pathlib import Path
import os
os.environ["KARAOKE_BENCH_DIR"]=str(Path(__file__).resolve().parent)
sys.path.insert(0,"/home/remi/projects/karaoke-generator/scripts")
import urllib.request, urllib.parse
D=Path(__file__).resolve().parent
S="https://huggingface.co/datasets/jamendolyrics/jamendolyrics/resolve/main/"
def get(p,to):
    if to.exists(): return
    to.parent.mkdir(parents=True,exist_ok=True); part=to.with_name(to.name+".part")
    urllib.request.urlretrieve(S+urllib.parse.quote(p),part); part.rename(to)
get("subsets/fr/metadata.jsonl",D/"metadata.jsonl")
names=[json.loads(l)["name"] for l in (D/"metadata.jsonl").read_text().split("\n") if l]
(D/"songs.txt").write_text("".join(n+"\n" for n in names))
for n in names:
    get(f"subsets/fr/mp3/{n}.mp3",D/"mp3"/f"{n}.mp3"); get(f"annotations/words/{n}.csv",D/"words"/f"{n}.csv"); get(f"lyrics/{n}.txt",D/"lyrics"/f"{n}.txt")
print(len(names),names)
