"""Echora Kara as a second aligner, for KARAOKE_HYPERSYNC_CMD. See "A second aligner" in the README to install it.

Reads {"audio": path, "lines": [text, ...]} on stdin and prints, last,
{"lines": [{"words": [{"text", "start", "end", "skipped"}]}]}: every word of the lyrics, in seconds. "skipped" is a
word Echora gave no time, such as a lone "?".

Echora is AGPL-3.0 and is only run, as a program of its own. Run this file with the app's Python: it needs numpy and
soundfile.

Echora often ends a word while the voice still holds it, so such a word is lengthened (`lengthen`). With the AI review,
that took the words to fix on the hand-timed songs from 294 to 273 in French and from 237 to 223 in English.
Its models must already be on the computer: nothing is downloaded.

    ECHORA_ALIGN      the program echora-kara-align, unless it is on the PATH
    ECHORA_MODEL      folder of the model echora-kara-700m-muq
    ECHORA_MUQ_MODEL  folder of the model MuQ-large-msd-iter
    ECHORA_LANG       fr or en; unset, Echora recognises which of the two it is
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

LANGUAGES = ("fr", "en")
# The settings of its model card, which are those that were measured.
SETTINGS = ["--model", "yohane", "--fusion", "on", "--label_rules", "v3-sung", "--head_correct", "0",
            "--tail_correct", "0", "--timing_offset_ms", "0", "--min_token_ms", "100", "--min_letter_ms", "40",
            "--duration_pace_ratio", "0.9", "--vocal_activity_weight", "2.0", "--exact_frame_clock",
            "--blank_free_tokens", "--background_decoding", "--inline_backing"]
ENVIRONMENT = {"ECHORA_KARA_TEXT_BONUS": "0.4", "ECHORA_KARA_IN_LINE_GAP_COST": "0.2",
               "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}


FRAME = 0.02  # seconds, in which the loudness of the voice is measured
HELD = 0.5  # of a word's loudest moment: above it, the word is still sung
LONGEST = 1.0  # seconds a word is lengthened by, at most
WORK = "karaoke-echora-"  # how the names of the working folders start


class Failed(Exception):
    """Why there is no answer, in words for the person running the app."""


def program() -> str:
    named = os.environ.get("ECHORA_ALIGN") or "echora-kara-align"
    found = shutil.which(named)
    if not found:
        raise Failed(f"Echora is not installed: no program {named} (ECHORA_ALIGN)")
    return found


def model(variable: str) -> str:
    folder = os.environ.get(variable)
    if not folder:
        raise Failed(f"{variable} is not set: it names the folder of an Echora model")
    if not (Path(folder) / "model.safetensors").is_file():
        raise Failed(f"no model in {folder} ({variable})")
    return folder


def language() -> list[str]:
    forced = os.environ.get("ECHORA_LANG")
    if not forced:
        return ["--lang", "auto", "--detect_language", ",".join(LANGUAGES)]
    if forced not in LANGUAGES:
        raise Failed(f"ECHORA_LANG is {forced}: it can be {' or '.join(LANGUAGES)}")
    return ["--lang", forced]


def sendable(line: str) -> str:
    """The line as Echora can take it, or "" when it has nothing to pronounce: one such line fails the whole song."""
    if not any(unicodedata.category(c)[0] == "L" or c.isdecimal() for c in line):
        return ""
    return " ".join(line.translate(dict.fromkeys(map(ord, "{}[]|"), " ")).split())  # its marks for readings


def clear_old_work() -> None:
    """The app kills a run that is cancelled or takes too long, which then cannot remove its working folder."""
    for folder in Path(tempfile.gettempdir()).glob(WORK + "*"):
        try:
            if folder.stat().st_mtime < time.time() - 86400:
                shutil.rmtree(folder, ignore_errors=True)
        except FileNotFoundError:  # another run removed it
            pass


def run_echora(audio: str, lines: list[str]) -> list[dict]:
    """Echora's answer for each line, in syllables."""
    argv = [program(), *SETTINGS, "--hf_model_path", model("ECHORA_MODEL"),
            "--fusion_model", model("ECHORA_MUQ_MODEL"), *language()]
    clear_old_work()
    with tempfile.TemporaryDirectory(prefix=WORK) as work:
        (Path(work) / "i.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        r = subprocess.run([*argv, "--path_io", work, "--input_audio", os.path.abspath(audio), "--input_text", "i.txt"],
                           env={**os.environ, **ENVIRONMENT}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace")
        print(r.stdout, file=sys.stderr)
        if "need fastText" in r.stdout or "nltk.download('cmudict')" in r.stdout:
            raise Failed("Echora lacks its dictionaries or its language model: run its scripts/fetch_resources.sh")
        answer = Path(work) / "o.alignment.json"
        if r.returncode != 0 or not answer.exists():
            said = r.stdout.strip().splitlines() or [f"exit status {r.returncode}"]
            raise Failed(f"Echora failed: {said[-1][-250:]}")
        made = json.loads(answer.read_text(encoding="utf-8"))
    # with no language it goes on, spelling the words letter by letter, and times them badly
    if made["diagnostics"]["normalization_language"] not in LANGUAGES:
        raise Failed("Echora cannot tell whether the lyrics are French or English: set ECHORA_LANG to fr or en")
    if len(made["alignment"]["lines"]) != len(lines):
        raise Failed("Echora answered about other lines")
    return made["alignment"]["lines"]


def letters(text: str) -> str:
    """What counts of a word when it is matched, as in karaoke/hypersync.py, which checks the answer the same way."""
    return "".join(c for c in unicodedata.normalize("NFC", text).lower() if c.isalnum())


def words_of(line: str, syllables: list[dict]) -> list[dict]:
    """The line's own words, each from the start of its first syllable to the acoustic end of its last."""
    words = line.split()
    whole = "".join(map(letters, words))
    spans, at = [], 0
    for s in syllables:
        mine = letters(s["text"])
        i = whole.find(mine, at)
        if not mine or i < 0:
            continue
        at = i + len(mine)
        spans.append((i, at, s))
    out, at = [], 0
    for w in words:
        end = at + len(letters(w))
        hit = [s for a, b, s in spans if a < end and b > at]
        out.append({"text": w, "start": min(s["start_ms"] for s in hit) / 1000 if hit else 0,
                    "end": max(s["acoustic_end_ms"] for s in hit) / 1000 if hit else 0, "skipped": not hit})
        at = end
    return out


def loudness(audio: str) -> np.ndarray:
    """How loud each FRAME is."""
    sound, rate = sf.read(audio, dtype="float32", always_2d=True)
    size = round(rate * FRAME)
    frames = len(sound) // size
    return np.sqrt((sound.mean(axis=1)[:frames * size].reshape(frames, size) ** 2).mean(axis=1))


def lengthen(word: dict, level: np.ndarray) -> None:
    """Move the word's end on for as long as the voice stays about as loud as it was in the word.

    It may run into the next word: the app ends it where that one starts."""
    first, last = int(word["start"] / FRAME), round(word["end"] / FRAME)
    if first >= min(last, len(level)):
        return
    enough, at = HELD * level[first:last].max(), last
    while at < len(level) and at * FRAME < word["end"] + LONGEST and level[at] >= enough > 0:
        at += 1
    if at > last:
        word["end"] = round(min(at * FRAME, word["end"] + LONGEST), 3)


def main() -> None:
    asked = json.load(sys.stdin)
    sent = [sendable(ln) for ln in asked["lines"]]
    if not any(sent):
        raise Failed("the lyrics have nothing to pronounce")
    heard = iter(run_echora(asked["audio"], [ln for ln in sent if ln]))
    lines = [{"words": words_of(ln, next(heard)["tokens"] if s else [])} for ln, s in zip(asked["lines"], sent)]
    if all(w["skipped"] for ln in lines for w in ln["words"]):
        raise Failed("Echora timed no word")
    level = loudness(asked["audio"])
    for w in (w for ln in lines for w in ln["words"] if not w["skipped"]):
        lengthen(w, level)
    print(json.dumps({"lines": lines}))


if __name__ == "__main__":
    try:
        main()
    except Failed as e:
        sys.exit(str(e))
