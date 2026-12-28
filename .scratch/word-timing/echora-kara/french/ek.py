"""Echora Kara on Kim vocals, settings of ek_run.py. ../explore-align/ekvenv/bin/python ek.py"""
import json, sys, time, traceback
from common import D, NAMES, texts
sys.path.insert(0, str(D.parent / "explore-align/ek-run"))
import ek_run as R
import re
for n in NAMES:
    out, voc = D / "songs" / n / "ek.json", D / "songs" / n / "vocals-kim.flac"
    if out.exists() or not voc.exists(): continue
    try:
        t = time.time(); w = D / "songs" / n / "ek"; w.mkdir(exist_ok=True); L = texts(n)
        (w / "i.txt").write_text("\n".join(L) + "\n")
        R.main(["--path_io", str(w), "--input_audio", str(voc), "--input_text", "i.txt", "--model", "yohane",
                "--hf_model_path", str(R.EXPL / "models/echora-kara-700m-muq"), "--fusion", "on", "--fusion_model", str(R.EXPL / "models/muq"),
                "--label_rules", "v3-sung", "--lang", "fr", "--head_correct", "0", "--tail_correct", "0", "--timing_offset_ms", "0",
                "--min_token_ms", "100", "--min_letter_ms", "40", "--duration_pace_ratio", "0.9", "--vocal_activity_weight", "2.0",
                "--exact_frame_clock", "--blank_free_tokens", "--background_decoding", "--inline_backing"])
        got = json.loads((w / "o.alignment.json").read_text())["alignment"]["lines"]; assert len(got) == len(L)
        times = [x for s, g in zip(L, got) for x in R.onto(s.split(), g["tokens"])]
        out.write_text(json.dumps(times)); print(f"RESULT ek {n} {time.time()-t:.0f}s, {sum(x is None for x in times)} of {len(times)} without a time", flush=True)
    except Exception:
        traceback.print_exc(); print("RESULT FAILED ek", n, flush=True)
