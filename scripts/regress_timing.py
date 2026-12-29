"""Check that a change to the timing rules makes no hand-timed song worse, with no model or review run.

It replays what the aligners and the review said of each song through the app's own code: Echora's words are
lengthened, the reviewed words take its ends, and words are flagged for review. Songs and lyrics are not in the
repository: they are in ~/karaoke-compare/regress (KARAOKE_REGRESS_DIR), one file a song, with its baseline.

    python scripts/regress_timing.py collect   # once: gather the songs from the benchmark's saved results
    python scripts/regress_timing.py           # compare with the baseline; fails if a song got worse
    python scripts/regress_timing.py --save    # the present scores become the baseline
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from karaoke import hypersync  # noqa: E402

spec = importlib.util.spec_from_file_location("echora_align", REPO / "karaoke/aligners/echora_align.py")
echora = importlib.util.module_from_spec(spec)
spec.loader.exec_module(echora)

DIR = Path(os.environ.get("KARAOKE_REGRESS_DIR") or Path.home() / "karaoke-compare" / "regress")
OFF = 0.3  # seconds from the hand timing, beyond which a word needs fixing
# of each score, whether more of it is worse
SCORES = {"to_fix": True, "starts_over_1s": True, "flags_wrong": True, "flags_right": False}


def replay(song: dict) -> dict:
    """The song's scores with the code as it is."""
    words = [{"text": t, "start": s, "end": e, "flags": []} for t, (s, e) in zip(song["words"], song["reviewed"])]
    heard = [{"text": t, "start": h[0] if h else 0, "end": h[1] if h else 0, "skipped": not h}
             for t, h in zip(song["words"], song["echora"])]
    level = np.array(song["level"], dtype="float32")
    for w in heard:
        if not w["skipped"]:
            echora.lengthen(w, level)
    doc = {"duration": len(level) * echora.FRAME, "lines": [{"words": words}]}
    hypersync.use_ends(doc, {"lines": [{"words": heard}]})
    hypersync.flag_disagreements(doc, {"lines": [{"words": heard}]})
    hand = np.array(song["hand"])
    off = np.abs(np.array([[w["start"], w["end"]] for w in words]) - hand)
    flagged = np.array(["aligners_differ" in w["flags"] for w in words])
    wrong_start = off[:, 0] > OFF
    return {"to_fix": int((off > OFF).any(axis=1).sum()), "starts_over_1s": int((off[:, 0] > 1).sum()),
            "flags_right": int((flagged & wrong_start).sum()), "flags_wrong": int((flagged & ~wrong_start).sum())}


def collect() -> None:
    """Gather the 39 hand-timed songs from where the benchmark left them."""
    bench = Path(os.environ.get("KARAOKE_BENCH_DIR") or Path.home() / ".cache" / "karaoke-bench")
    page = Path.home() / "karaoke-compare/hand-timed/data"
    load = lambda name: json.loads((page / name).read_text().split("=", 1)[1].strip().rstrip(";"))
    DIR.mkdir(parents=True, exist_ok=True)
    for language, data in (("en", "all.js"), ("fr", "fr.js")):
        for s in load(data):
            if s.get("extra"):
                continue
            name = s["id"]
            if language == "fr":
                folder = bench / "french-jamendo/songs" / name
                raw, reviewed, voice = folder / "ek.json", folder / "reviewed-second.json", folder / "vocals-kim.flac"
                said = json.loads(raw.read_text())
            else:
                run = bench / "explore-align/ek-run"
                raw, reviewed = run / "kim" / f"{name}.json", run / "reviewed/second" / f"{name}.json"
                voice = bench / "hand-report/songs" / name / "vocals-kim.flac"
                said = json.loads(raw.read_text())["times"]
            song = {"words": s["words"], "hand": s["hand"], "reviewed": json.loads(reviewed.read_text()),
                    "echora": [[t[0], t[2]] if t else None for t in said],
                    "level": [round(float(x), 5) for x in echora.loudness(str(voice))]}
            assert len({len(song[k]) for k in ("words", "hand", "reviewed", "echora")}) == 1, name
            (DIR / f"{language}-{name}.json").write_text(json.dumps(song, separators=(",", ":")))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", nargs="?", choices=["collect"])
    p.add_argument("--save", action="store_true")
    a = p.parse_args()
    if a.what == "collect":
        collect()
    songs = sorted(f for f in DIR.glob("??-*.json"))
    if not songs:
        sys.exit(f"no songs in {DIR}: run with `collect` first")
    now = {f.stem: replay(json.loads(f.read_text())) for f in songs}
    for language in ("en", "fr"):
        of = [v for k, v in now.items() if k.startswith(language)]
        print(language, len(of), "songs:", ", ".join(f"{score} {sum(v[score] for v in of)}" for score in SCORES))
    baseline = DIR / "baseline.json"
    if a.save or not baseline.exists():
        baseline.write_text(json.dumps(now, indent=1))
        print(f"baseline saved in {baseline}")
        return 0
    before = json.loads(baseline.read_text())
    worse = [f"{name}: {score} {before[name][score]} -> {got[score]}" if name in now else f"{name}: missing"
             for name in before for score, more_is_worse in SCORES.items()
             for got in [now.get(name)] if got is None or (got[score] - before[name][score]) * (1 if more_is_worse else -1) > 0]
    print("\n".join(worse) or "no song is worse than the baseline")
    return 1 if worse else 0


if __name__ == "__main__":
    sys.exit(main())
