"""Word timing accuracy over many songs, against hand-made word times.

The songs are the English part of JamendoLyrics (Creative Commons, fetched to
~/.cache/karaoke-bench, or KARAOKE_BENCH_DIR). Run by hand, with the `ml` extra installed:

    python scripts/benchmark.py fetch      # once: songs, lyrics, reference times
    python scripts/benchmark.py prepare    # once: separate each song, keep what the model hears
    python scripts/benchmark.py score      # align as the app does and measure; seconds, to repeat

`score --json before.json`, then `score --against before.json` after a change, names the songs that got better or worse.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from karaoke import align, lyrics, media, separate, timing, vad  # noqa: E402

DIR = Path(os.environ.get("KARAOKE_BENCH_DIR") or Path.home() / ".cache" / "karaoke-bench")
SOURCE = "https://huggingface.co/datasets/jamendolyrics/jamendolyrics/resolve/main/"


def names() -> list[str]:
    return (DIR / "songs.txt").read_text(encoding="utf-8").split("\n")[:-1]


def fetch() -> None:
    def get(path: str, to: Path) -> None:
        if not to.exists():
            to.parent.mkdir(parents=True, exist_ok=True)
            for attempt in range(5):
                try:
                    urllib.request.urlretrieve(SOURCE + urllib.parse.quote(path), to.with_suffix(".part"))
                    break
                except OSError:  # a dropped connection
                    if attempt == 4:
                        raise
                    time.sleep(10)
            to.with_suffix(".part").rename(to)

    get("subsets/en/metadata.jsonl", DIR / "metadata.jsonl")
    songs = [json.loads(ln)["name"] for ln in (DIR / "metadata.jsonl").read_text(encoding="utf-8").split("\n") if ln]
    (DIR / "songs.txt").write_text("".join(n + "\n" for n in songs), encoding="utf-8")
    for n in songs:
        get(f"subsets/en/mp3/{n}.mp3", DIR / "mp3" / f"{n}.mp3")
        get(f"annotations/words/{n}.csv", DIR / "words" / f"{n}.csv")
        get(f"lyrics/{n}.txt", DIR / "lyrics" / f"{n}.txt")
        print(n, flush=True)


def prepare(model: str) -> None:
    for n in names():
        d = DIR / "songs" / n
        d.mkdir(parents=True, exist_ok=True)
        if (d / "slow.npy").exists():
            continue
        song = d / "song.wav"
        duration = media.decode(DIR / "mp3" / f"{n}.mp3", song, 900)
        _, vocals = separate.separate(song, DIR / "stems", model)
        import soundfile as sf

        audio, sr = sf.read(vocals, dtype="float32")
        np.save(d / "vocals.npy", align.emissions(audio, sr))
        (d / "info.json").write_text(json.dumps({"duration": duration, "pauses": vad.pauses(audio, sr)}))
        np.save(d / "slow.npy", align.emissions(audio, round(sr * align.SLOW)))  # as the aligner hears it
        print(n, flush=True)


def lines_of(name: str) -> list[lyrics.Line]:
    """The lyrics as lines of words. Not through `lyrics.parse`, which refuses a line too long for a screen."""
    text = (DIR / "lyrics" / f"{name}.txt").read_text(encoding="utf-8")
    return [lyrics.Line(s, 0, [lyrics.Word(w, lyrics.normalise(w)) for w in s.split()])
            for s in text.split("\n") if s.split()]


def reference(name: str) -> list[float]:
    with open(DIR / "words" / f"{name}.csv", encoding="utf-8") as f:
        return [float(r["word_start"]) for r in csv.DictReader(f)]


def aligned(name: str) -> list[float]:
    """Every word's start, by the same steps as a new karaoke."""
    d = DIR / "songs" / name
    info = json.loads((d / "info.json").read_text())
    pauses = [tuple(p) for p in info["pauses"]]
    emitted = iter([np.load(d / "vocals.npy"), np.load(d / "slow.npy")])
    heard, align.emissions = align.emissions, lambda *a, **k: next(emitted)
    try:
        words = align.align(None, 1, lines_of(name), pauses)  # the model's output is saved: no audio is heard
    finally:
        align.emissions = heard
    doc = timing.build(lines_of(name), words, pauses, info["duration"])
    return [w["start"] for w in timing.flat_words(doc["lines"])]


def measure(starts: list[float], truth: list[float]) -> dict:
    if len(starts) != len(truth):
        raise SystemExit(f"{len(starts)} words aligned, {len(truth)} in the reference")
    err = np.abs(np.array(starts) - np.array(truth))
    return {"words": len(err), "median": float(np.median(err)), "mean": float(err.mean()),
            "within_0.1": float((err <= 0.1).mean()), "within_0.3": float((err <= 0.3).mean()),
            "over_1": int((err > 1).sum())}


def report(results: dict[str, dict]) -> None:
    keys = ["median", "mean", "within_0.1", "within_0.3"]
    print(f"{'song':48} words " + " ".join(f"{k:>10}" for k in keys))
    for n, r in results.items():
        print(f"{n[:48]:48} {r['words']:5} " + " ".join(f"{r[k]:10.3f}" for k in keys))
    print(f"{'average over songs':48} {'':5} "
          + " ".join(f"{np.mean([r[k] for r in results.values()]):10.3f}" for k in keys))
    print(f"words more than 1 s off: {sum(r['over_1'] for r in results.values())}")


def compare(before: dict[str, dict], after: dict[str, dict]) -> None:
    """What changed since `before`, naming every song with another share of words within 0.1 or 0.3 s."""
    for k in ("within_0.1", "within_0.3"):
        was, now = (np.mean([r[n][k] for n in after]) for r in (before, after))
        print(f"{k}: {was:.1%} -> {now:.1%}, {(now - was) / (1 - was):.1%} fewer words outside")
        for word, sign in (("better", 1), ("worse", -1)):
            songs = [f"{n} {before[n][k]:.1%} -> {after[n][k]:.1%}"
                     for n in after if sign * (after[n][k] - before[n][k]) > 1e-9]
            print(f"  {len(songs)} {word}" + "".join(f"\n    {s}" for s in songs))
    print(f"words more than 1 s off: {sum(before[n]['over_1'] for n in after)} -> {sum(r['over_1'] for r in after.values())}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["fetch", "prepare", "score"])
    ap.add_argument("--model", default="resurrection", help="separation model (default: resurrection)")
    ap.add_argument("--json", type=Path, help="also write the scores here")
    ap.add_argument("--against", type=Path, help="compare with the scores written here earlier")
    a = ap.parse_args()
    if a.step == "fetch":
        fetch()
    elif a.step == "prepare":
        prepare(a.model)
    else:
        results = {n: measure(aligned(n), reference(n)) for n in names() if (DIR / "songs" / n / "slow.npy").exists()}
        if a.json:
            a.json.write_text(json.dumps(results, indent=1))
        report(results)
        if a.against:
            compare(json.loads(a.against.read_text()), results)


if __name__ == "__main__":
    main()
