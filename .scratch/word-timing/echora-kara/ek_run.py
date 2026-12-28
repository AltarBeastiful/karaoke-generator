"""Echora Kara 700M MuQ on the 20 hand-timed songs, Toi et Moi and Je sais.
Usage: ../ekvenv/bin/python ek_run.py mix|kim [song ...]   Local model files only; settings are its card's."""
import json, os, sys, time, traceback, unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPL = HERE.parent
CODE = EXPL / "third/echora-kara"
os.environ.update(ECHORA_KARA_LID_MODEL=str(CODE / "resources/lid.176.ftz"), ECHORA_KARA_TEXT_BONUS="0.4",
                  ECHORA_KARA_IN_LINE_GAP_COST="0.2", HF_HUB_OFFLINE="1")
sys.path[:0] = ["/home/remi/projects/karaoke-generator"]
import torch
from karaoke import lyrics
from echora_kara.inference.cli import main

torch.set_num_threads(int(os.environ.get("THREADS", "8")))
BENCH = EXPL.parent
SONGS = (BENCH / "songs.txt").read_text().split("\n")[:-1]
letters = lambda s: "".join(c for c in unicodedata.normalize("NFC", s).lower() if c.isalnum())


def lines_of(name):
    if name == "Toi_et_Moi":
        text = (BENCH / "toi-et-moi/data/server-18c1651627f5c89f/lyrics_used.txt").read_text()
    elif name == "Je_sais":
        text = "\n".join(ln["text"] for ln in json.loads((BENCH / "french-2/timing.json").read_text())["lines"])
    else:
        text = (BENCH / "lyrics" / f"{name}.txt").read_text()
    return lyrics.parse(text)


def audio_of(name, kind):
    d = BENCH / "hand-report/songs" / name
    if kind == "kim":
        return d / "vocals-kim.flac"
    if name == "Toi_et_Moi":
        return Path.home() / "karaoke-compare/Toi_et_Moi/original.flac"
    return d / "song.wav" if name == "Je_sais" else BENCH / "songs" / name / "song.wav"


def onto(words, tokens):
    """Per word: start, end, acoustic end, lowest ctc score, from the syllables covering its letters."""
    whole = "".join(letters(w) for w in words)
    spans, at = [], 0
    for t in tokens:
        mine = letters(t["text"])
        if not mine:
            continue
        i = whole.find(mine, at)
        if i < 0:
            raise ValueError(f"{t['text']!r} not in {words}")
        at = i + len(mine)
        spans.append((i, at, t))
    out, at = [], 0
    for w in words:
        n = len(letters(w))
        hit = [t for a, b, t in spans if a < at + n and b > at]
        out.append([min(t["start_ms"] for t in hit) / 1000, max(t["end_ms"] for t in hit) / 1000,
                    max(t["acoustic_end_ms"] for t in hit) / 1000, min(t["ctc_score"] for t in hit)] if hit else None)
        at += n
    return out


if __name__ == "__main__":
    kind = sys.argv[1]
    (HERE / kind).mkdir(exist_ok=True)
    for name in sys.argv[2:] or [*SONGS, "Toi_et_Moi", "Je_sais"]:
        target, work = HERE / kind / f"{name}.json", HERE / "work" / kind / name
        if target.exists():
            continue
        try:
            began = time.time()
            lines = lines_of(name)
            work.mkdir(parents=True, exist_ok=True)
            (work / "i.txt").write_text("\n".join(ln.text for ln in lines) + "\n")
            main(["--path_io", str(work), "--input_audio", str(audio_of(name, kind)), "--input_text", "i.txt",
                  "--model", "yohane", "--hf_model_path", str(EXPL / "models/echora-kara-700m-muq"),
                  "--fusion", "on", "--fusion_model", str(EXPL / "models/muq"), "--label_rules", "v3-sung",
                  "--lang", "fr" if name in ("Toi_et_Moi", "Je_sais") else "en",
                  "--head_correct", "0", "--tail_correct", "0", "--timing_offset_ms", "0", "--min_token_ms", "100",
                  "--min_letter_ms", "40", "--duration_pace_ratio", "0.9", "--vocal_activity_weight", "2.0",
                  "--exact_frame_clock", "--blank_free_tokens", "--background_decoding", "--inline_backing"])
            got = json.loads((work / "o.alignment.json").read_text())["alignment"]["lines"]
            assert len(got) == len(lines), (len(got), len(lines))
            times = []
            for ln, g in zip(lines, got):
                times += onto([w.text for w in ln.words], g["tokens"])
            missing = sum(t is None for t in times)
            target.write_text(json.dumps({"times": times, "seconds": time.time() - began}))
            print(f"RESULT {kind} {name} {time.time() - began:.0f}s, {len(times)} words, {missing} without a time", flush=True)
        except Exception:
            traceback.print_exc()
            print("RESULT FAILED", kind, name, flush=True)
    print("RESULT ALL DONE", kind)
