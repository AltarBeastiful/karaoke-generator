"""HyperSync on Kim vocals, as the app calls it."""
import json, os, subprocess, time
from common import D, NAMES, texts
E = D.parent / "explore-align"
env = {**os.environ, "PYTHONPATH": str(E / "third/HyperSync"), "HYPERSYNC_MODEL": str(E / "models/hypersync")}
for n in NAMES:
    out, voc = D / "songs" / n / "hs.json", D / "songs" / n / "vocals-kim.flac"
    if out.exists() or not voc.exists(): continue
    t = time.time()
    r = subprocess.run([str(E / "hsvenv/bin/python"), "/home/remi/projects/karaoke-generator/scripts/hypersync_align.py"],
                       input=json.dumps({"audio": str(voc), "lines": texts(n)}), capture_output=True, text=True, env=env)
    if r.returncode: print("RESULT FAILED hs", n, r.stderr[-600:], flush=True); continue
    out.write_text(r.stdout.strip().splitlines()[-1]); print(f"RESULT hs {n} {time.time()-t:.0f}s", flush=True)
