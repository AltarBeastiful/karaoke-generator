"""A second aligner, HyperSync, for better word ends and fewer big mistakes (optional, off by default).

The app's aligner places every start. It only guesses where a word stops: at the next pause or the
next word. HyperSync hears the ends, so where it starts a word within AGREE of the app's start, the
word takes HyperSync's end; this moves no start. With the AI review on, the review is also shown where
HyperSync starts a word elsewhere, and may move it.

On 20 hand-timed songs (Kim vocals) the ends alone took the words to fix from 696 to 372, and with the
review, to 296, the starts more than 1 s off from 122 to 71. AGREE matters little from 0.1 to 1 s.

HyperSync needs its own PyTorch, so it runs as another program: KARAOKE_HYPERSYNC_CMD reads
{"audio": path, "lines": [text, ...]} on stdin and prints HyperSync's JSON last, as
scripts/hypersync_align.py does. Its weights are CC BY-NC-SA 4.0: not for commercial use.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import unicodedata
from pathlib import Path

from . import cancel, timing

AGREE = 0.3  # seconds between the two starts, within which the end is believed
TIMEOUT = int(os.environ.get("KARAOKE_HYPERSYNC_TIMEOUT", "900"))


def command() -> str | None:
    return os.environ.get("KARAOKE_HYPERSYNC_CMD") or None


def _letters(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", text).lower() if c.isalnum())


def _match(words: list[dict], heard: dict) -> list[tuple[float, float] | None]:
    """HyperSync's (start, end) for each word of the app's, or None where it gave none.

    The two cut the song into words differently ("l'bonheur" may be two), so words are matched by the
    letters they cover. Raises ValueError if the answer's letters are not the song's."""
    theirs = [w for ln in heard["lines"] for w in ln["words"]]
    if "".join(_letters(w["text"]) for w in theirs) != "".join(_letters(w["text"]) for w in words):
        raise ValueError("HyperSync answered about other words")
    spans, at = [], 0
    for w in theirs:
        n = len(_letters(w["text"]))
        if n and not w.get("skipped"):
            spans.append((at, at + n, float(w["start"]), float(w["end"])))
        at += n
    out, at = [], 0
    for w in words:
        n = len(_letters(w["text"]))
        hit = [s for s in spans if s[0] < at + n and s[1] > at]
        out.append((min(s[2] for s in hit), max(s[3] for s in hit)) if hit else None)
        at += n
    return out


def starts(doc: dict, heard: dict) -> list[float | None]:
    """HyperSync's start of each word, for the AI review to set beside the app's."""
    return [t and t[0] for t in _match(timing.flat_words(doc["lines"]), heard)]


def use_ends(doc: dict, heard: dict) -> int:
    """Give the words of `doc` the ends of `heard` where their starts agree. Returns how many changed."""
    words = timing.flat_words(doc["lines"])
    changed = 0
    for i, (w, t) in enumerate(zip(words, _match(words, heard))):
        if t is None or abs(t[0] - w["start"]) > AGREE:
            continue
        limit = words[i + 1]["start"] if i + 1 < len(words) else doc["duration"]
        end = round(max(w["start"] + timing.MIN_GAP, min(t[1], limit)), 3)
        changed += end != w["end"]
        w["end"] = end
    return changed


def listen(doc: dict, audio: Path, lines: list[str], cmd: str) -> tuple[dict | None, str | None]:
    """Run HyperSync on `audio`. Returns its answer, or None and why there is none."""
    try:
        asked = json.dumps({"audio": str(audio), "lines": lines})
        r = cancel.run_program(shlex.split(cmd), input=asked, timeout=TIMEOUT, group=True)
        if r.returncode != 0:
            raise RuntimeError(f"exit status {r.returncode}: {r.stderr.strip()[-300:]}")
        heard = json.loads(r.stdout.strip().splitlines()[-1])
        _match(timing.flat_words(doc["lines"]), heard)  # an answer that cannot be used is refused here
        return heard, None
    except (OSError, subprocess.TimeoutExpired, RuntimeError, ValueError, KeyError, TypeError, IndexError,
            AttributeError) as e:
        return None, str(e)[-300:] or type(e).__name__
