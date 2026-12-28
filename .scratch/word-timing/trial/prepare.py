"""Prepare the blind trial of Echora (../spec.md): every song timed as the app does today, and with Echora second.

    ~/.cache/karaoke-bench/venv/bin/python .scratch/word-timing/trial/prepare.py [folder]

`folder` (~/karaoke-compare/trial unless given) has songs/, with for each song its audio and a .txt of the same name
holding its lyrics. Then open index.html in it. Run again after adding a song: finished steps are kept.
key.js there says which version is which: do not open it before the end. This never prints it.
"""
import copy
import hashlib
import json
import os
import random
import shlex
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
from karaoke import align, hypersync, lyrics, media, pipeline, review, separate, timing, vad  # noqa: E402

BENCH = Path.home() / ".cache/karaoke-bench/explore-align"
os.environ.setdefault("ECHORA_ALIGN", str(BENCH / "ekvenv/bin/echora-kara-align"))
os.environ.setdefault("ECHORA_MODEL", str(BENCH / "models/echora-kara-700m-muq"))
os.environ.setdefault("ECHORA_MUQ_MODEL", str(BENCH / "models/muq"))
ECHORA = shlex.join([sys.executable, str(REPO / "karaoke/aligners/echora_align.py")])

REVIEWER = "claude-sonnet-5-6"  # pinned: the default model of Claude Code changes
DIFFERENT = 0.3  # seconds between the two versions' starts or ends
JOINED = 2.0  # runs of different words closer than this are one passage
BEFORE, AFTER = 2.0, 1.0  # what is played around a passage


def kept(path: Path, make):
    """What `make` returned the first time, from its file ever after."""
    if not path.exists():
        made = make()
        part = path.with_name(path.name + ".part")
        part.write_text(json.dumps(made, ensure_ascii=False), encoding="utf-8")
        part.rename(path)
    return json.loads(path.read_text(encoding="utf-8"))


def reviewer() -> review.CommandLLM:
    return review.CommandLLM(f"{review.DEFAULT_CMD} --model {REVIEWER}", timeout=1200)


def check(llm: review.CommandLLM, changes: list[dict]) -> None:
    """A review that did not run, or by another model, would not be a fair comparison."""
    if why := review.skipped(changes):
        raise RuntimeError(f"AI review skipped: {why}")
    if why := next((c["rejected"] for c in changes if c["field"] == "timing" and "rejected" in c), None):
        raise RuntimeError(f"the AI review gave no usable answer, run this again: {why}")
    if llm.usage.get("model") != REVIEWER:
        raise RuntimeError(f"AI review by {llm.usage.get('model')}, not {REVIEWER}")


def reviewed(doc: dict, heard: dict | None) -> dict:
    """The end of the app's pipeline: the timing review, then the second aligner's ends."""
    llm, doc = reviewer(), copy.deepcopy(doc)
    review.review_timing(doc, llm, hypersync.starts(doc, heard) if heard else None)
    check(llm, doc["changes"])
    doc = timing.validate(doc)
    if heard:
        hypersync.use_ends(doc, heard)
    return doc


def make(audio: Path, text: Path, root: Path) -> dict:
    """Both versions of one song."""
    work = root / "work" / audio.stem
    given = hashlib.sha256(audio.read_bytes() + b"\0" + text.read_bytes()).hexdigest()
    if work.exists() and (not (work / "given").exists() or (work / "given").read_text() != given):
        shutil.rmtree(work)  # another recording or other lyrics
    work.mkdir(parents=True, exist_ok=True)
    (work / "given").write_text(given)

    def separated():
        song = work / "song.wav"
        duration = media.decode(audio, song, pipeline.MAX_SECONDS)
        _, vocals = separate.separate(song, work / "stems", "kim")
        return {"duration": duration, "vocals": str(vocals.relative_to(work))}

    def split():
        llm = reviewer()
        used, changes = review.review_lyrics(text.read_text(encoding="utf-8"), llm)
        check(llm, changes)
        return {"text": used, "changes": changes}

    def aligned():
        import soundfile as sf

        voice, sr = sf.read(vocals, dtype="float32")
        pauses = vad.pauses(voice, sr)
        return timing.build(lines, align.align(voice, sr, lines, pauses), pauses, sound["duration"])

    def second():
        heard, why = hypersync.listen(first, vocals, [ln.text for ln in lines], ECHORA)
        if why:
            raise RuntimeError(f"no second aligner, so there is nothing to compare: {why}")
        return heard

    sound = kept(work / "sound.json", separated)
    vocals = work / sound["vocals"]
    lines = lyrics.parse(kept(work / "lyrics.json", split)["text"])
    first = kept(work / "first.json", aligned)
    heard = kept(work / "heard.json", second)
    versions = {"today": kept(work / "today.json", lambda: reviewed(first, None)),
                "echora": kept(work / "echora.json", lambda: reviewed(first, heard))}
    for name, track in (("song", work / "song.wav"), ("vocals", vocals)):
        out = root / "audio" / audio.stem / f"{name}.flac"  # not mp3, where a browser's seeking is not exact
        out.parent.mkdir(parents=True, exist_ok=True)
        if not out.exists() or out.stat().st_mtime < track.stat().st_mtime:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(track), str(out)], check=True)
    return {"name": audio.stem, "duration": sound["duration"], "versions": versions}


def passages(one: list[list[float]], two: list[list[float]], duration: float) -> list[dict]:
    """The runs of words the versions place differently: first and last word, what differs, and what to play."""
    runs = []
    for i, (a, b) in enumerate(zip(one, two)):
        start, end = (abs(a[k] - b[k]) > DIFFERENT + 1e-9 for k in (0, 1))
        if not (start or end):
            continue
        t0, t1 = min(a[0], b[0]), max(a[1], b[1])
        if runs and (runs[-1]["last"] == i - 1 or t0 - runs[-1]["t1"] < JOINED):
            r = runs[-1]
            r.update(last=i, t0=min(r["t0"], t0), t1=max(r["t1"], t1), starts=r["starts"] or start, ends=r["ends"] or end)
        else:
            runs.append({"first": i, "last": i, "t0": t0, "t1": t1, "starts": start, "ends": end})
    return [{"first": r["first"], "last": r["last"], "starts": r["starts"], "ends": r["ends"], "at": round(r["t0"], 2),
             "from": round(max(0, r["t0"] - BEFORE), 2), "to": round(min(duration, r["t1"] + AFTER), 2)} for r in runs]


def times(doc: dict) -> list[list[float]]:
    return [[w["start"], w["end"]] for w in timing.flat_words(doc["lines"])]


def publish(songs: list[dict], root: Path) -> list[dict]:
    """Write the page and its data, where the versions are only A and B, and the key apart."""
    key_file = root / "key.js"
    key = json.loads(key_file.read_text().split("=", 1)[1].rstrip(";\n")) if key_file.exists() else {}
    data = []
    for s in songs:
        docs = s["versions"]
        both = {k: times(d) for k, d in docs.items()}
        # another timing of the song is another trial of it: its answers and its draw do not carry over
        mark = hashlib.sha256("".join(sorted(json.dumps(t) for t in both.values())).encode()).hexdigest()[:10]
        ident = f"{s['name']}#{mark}"
        a = key.setdefault(ident, {"A": random.SystemRandom().choice(["today", "echora"])})["A"]
        b = "today" if a == "echora" else "echora"
        key[ident]["B"] = b
        data.append({"id": ident, "name": s["name"], "duration": s["duration"],
                     "lines": [[w["text"] for w in ln["words"]] for ln in docs["today"]["lines"]],
                     "A": [[round(t, 2) for t in w] for w in both[a]], "B": [[round(t, 2) for t in w] for w in both[b]],
                     "passages": passages(both["today"], both["echora"], s["duration"])})
    key_file.write_text(f"window.KEY = {json.dumps(key, ensure_ascii=False)};\n", encoding="utf-8")
    (root / "data.js").write_text(f"window.SONGS = {json.dumps(data, ensure_ascii=False)};\n", encoding="utf-8")
    shutil.copyfile(HERE / "index.html", root / "index.html")
    return data


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "karaoke-compare/trial").expanduser().resolve()
    (root / "songs").mkdir(parents=True, exist_ok=True)
    made, failed = [], {}
    given = sorted(p for p in (root / "songs").iterdir() if p.is_file() and not p.name.startswith("."))
    audio = [p for p in given if p.suffix.lower() != ".txt"]
    for p in given:
        if p.suffix.lower() == ".txt" and p.stem not in {a.stem for a in audio}:
            failed[p.stem] = "no audio beside its lyrics"
    for p in audio:
        print(f"{p.stem} ...", flush=True)
        try:
            text = p.with_name(p.stem + ".txt")
            if not text.exists():
                raise RuntimeError(f"no lyrics: {text.name} is missing")
            made.append(make(p, text, root))
        except Exception as e:  # one song must not stop the others
            traceback.print_exc()
            failed[p.stem] = str(e) or type(e).__name__
    data = publish(made, root)
    print()
    for s in data:
        print(f"ready   {s['name']}: {len(s['passages'])} passages to judge")
    for name, why in failed.items():
        print(f"FAILED  {name}, left out: {why}")
    print(f"\n{root / 'index.html'}" if data else f"No song is ready. Put audio and .txt files in {root / 'songs'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
