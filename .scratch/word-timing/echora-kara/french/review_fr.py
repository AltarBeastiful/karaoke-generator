"""The app's AI review on the French songs, with Echora in each role (see ek-run/review_run.py). review_fr.py second|places|today|hs
today: the app as it is (MMS_FA, no second aligner). hs: HyperSync as second aligner, as the app does it."""
import copy, json, sys, traceback
from concurrent.futures import ThreadPoolExecutor
from common import D, NAMES
import benchmark as B
from karaoke import align, hypersync, review, timing

def run(mode, n):
    out = D / "songs" / n / f"reviewed-{mode}.json"
    if out.exists(): return
    try:
        doc = json.loads((D / "songs" / n / "mms.json").read_text()); words = timing.flat_words(doc["lines"])
        times = json.loads((D / "songs" / n / "ek.json").read_text())
        heard = {"lines": [{"words": [{"text": w["text"], "start": t[0], "end": t[2]} if t else {"text": w["text"], "start": 0, "end": 0, "skipped": True}
                                      for w, t in zip(words, times)]}]}
        if mode == "hs": heard = json.loads((D / "songs" / n / "hs.json").read_text())
        second = None if mode == "today" else hypersync.starts(doc, heard)
        if mode == "places":
            second = [w["start"] for w in words]
            it, aligned, last = iter(times), [], 0.0
            for ln in B.lines_of(n):
                aligned.append([])
                for w in ln.words:
                    t = next(it) or [last, last, last, None]
                    s = max(t[0], last + .01) if last else t[0]; last = s
                    aligned[-1].append(align.TimedWord(w.text, round(s, 3), round(max(t[2], s + timing.MIN_GAP), 3), None if t[3] is None else round(min(1, max(0, t[3])), 3)))
            doc = timing.build(B.lines_of(n), aligned, doc["pauses"], doc["duration"])
        llm = review.CommandLLM(timeout=1200)
        made = review.review_timing(copy.deepcopy(doc), llm, second)
        if reason := review.skipped(made["changes"]): raise RuntimeError(f"AI review skipped: {reason}")
        made = timing.validate(made)
        if mode != "today": hypersync.use_ends(made, heard)
        out.with_suffix(".log").write_text(json.dumps({"changes": made["changes"], "usage": llm.usage}))
        out.write_text(json.dumps([[w["start"], w["end"]] for w in timing.flat_words(made["lines"])]))
        print("RESULT", mode, n, flush=True)
    except Exception:
        traceback.print_exc(); print("RESULT FAILED", mode, n, flush=True)

with ThreadPoolExecutor(3) as pool: list(pool.map(lambda n: run(sys.argv[1], n), NAMES))
print("RESULT ALL DONE", sys.argv[1])
