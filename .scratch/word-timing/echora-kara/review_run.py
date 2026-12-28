"""The app's AI review with Echora Kara, on Kim vocals. Run with ../../venv/bin/python review_run.py second|places
second: MMS_FA places, the review sees Echora's starts, Echora's ends where they agree (HyperSync's role in the app).
places: Echora places, the review sees MMS_FA's starts, Echora's ends where the word stayed put."""
import copy, json, sys, traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hs-run"))
from mms_raw import B, TOI, align, lines_and_voice, review, timing  # noqa
from karaoke import hypersync


def run(mode, name):
    out = HERE / "reviewed" / mode
    out.mkdir(parents=True, exist_ok=True)
    if (out / f"{name}.json").exists():
        return
    try:
        doc = json.loads((HERE.parent / "hs-run/app" / f"{name}.raw.json").read_text())  # MMS_FA on Kim, unreviewed
        words = timing.flat_words(doc["lines"])
        times = json.loads((HERE / "kim" / f"{name}.json").read_text())["times"]
        assert len(times) == len(words)
        heard = {"lines": [{"words": [{"text": w["text"], "start": t[0], "end": t[2]} if t else
                                      {"text": w["text"], "start": 0, "end": 0, "skipped": True}
                                      for w, t in zip(words, times)]}]}
        second = hypersync.starts(doc, heard)
        if mode == "places":
            second = [w["start"] for w in words]
            lines, _ = lines_and_voice(name)
            it, aligned, last = iter(times), [], 0.0
            for ln in lines:
                aligned.append([])
                for w in ln.words:
                    t = next(it) or [last, last, last, None]
                    # the app needs starts in order; Echora may lay backing words over the lead
                    s = max(t[0], last + .01) if last else t[0]
                    last = s
                    conf = None if t[3] is None else round(min(1, max(0, t[3])), 3)
                    aligned[-1].append(align.TimedWord(w.text, round(s, 3), round(max(t[2], s + timing.MIN_GAP), 3), conf))
            doc = timing.build(lines, aligned, doc["pauses"], doc["duration"])
        llm = review.CommandLLM(timeout=1200)
        reviewed = review.review_timing(copy.deepcopy(doc), llm, second)
        if reason := review.skipped(reviewed["changes"]):
            raise RuntimeError(f"AI review skipped: {reason}")
        made = timing.validate(reviewed)
        hypersync.use_ends(made, heard)
        (out / f"{name}.log.json").write_text(json.dumps({"changes": reviewed["changes"], "usage": llm.usage}))
        (out / f"{name}.json").write_text(json.dumps([[w["start"], w["end"]] for w in timing.flat_words(made["lines"])]))
        print(f"RESULT {mode} {name}", flush=True)
    except Exception:
        traceback.print_exc()
        print("RESULT FAILED", mode, name, flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda n: run(mode, n), sys.argv[2:] or [*B.names(), TOI]))
    print("RESULT ALL DONE", mode)
