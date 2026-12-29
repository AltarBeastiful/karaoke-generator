"""A second aligner, for better word ends and fewer big mistakes: Echora, or HyperSync, which is quicker (optional).

The app's aligner places every start. It only guesses where a word stops: at the next pause or the
next word. The second aligner hears the ends, so where it starts a word within AGREE of the app's start,
the word takes its end; this moves no start. With the AI review on, the review is also shown where
it starts a word elsewhere, and may move it. A new karaoke and Align again both use it this way (`apply`).

On 39 hand-timed songs (Kim vocals), with the review, words to fix went from 696 to 223 (English) and from
621 to 273 (French) with Echora, whose words are lengthened where the voice still holds them, and from 696
to 296 and from 621 to 398 with HyperSync. AGREE matters little from 0.1 to 1 s.

Each needs its own PyTorch, so it runs as another program, on this computer or at Modal (see `remote`).
On this computer it is the command in KARAOKE_ECHORA_CMD or KARAOKE_HYPERSYNC_CMD, which reads
{"audio": path, "lines": [text, ...]} on stdin and prints HyperSync's JSON last, as the two files of
`aligners` do. Echora's weights are CC BY-NC 4.0, HyperSync's CC BY-NC-SA 4.0: not for commercial use.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import unicodedata
from pathlib import Path
from typing import Callable

from . import cancel, timing

ALIGNERS = {"echora": "Echora", "hypersync": "HyperSync"}  # by short name, the preferred one first
DEFAULT = next(iter(ALIGNERS))
# what answers for one of them: a command line, or a function of the audio and the lines, such as Modal's
Ask = str | Callable[[Path, list[str]], dict]
DIFFER = "aligners_differ"  # the flag of a word Echora starts elsewhere
AGREE = 0.3  # seconds between the two starts, within which the end is believed
TIMEOUT = int(os.environ.get("KARAOKE_HYPERSYNC_TIMEOUT", "900"))


def command(name: str) -> str | None:
    return os.environ.get(f"KARAOKE_{name.upper()}_CMD") or None


def set_up(remote: dict[str, Ask] | None = None) -> dict[str, Ask]:
    """What answers for each aligner there is: its command on this computer if one is set, else `remote`'s."""
    there = remote or {}
    return {name: ask for name in ALIGNERS if (ask := command(name) or there.get(name))}


def choose(name: str, there: dict[str, Ask]) -> str | None:
    """The aligner to run for a karaoke that asks for `name`: the other one rather than none."""
    return name if name in there else next(iter(there), None)


def _letters(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", text).lower() if c.isalnum())


def _match(words: list[dict], heard: dict) -> list[tuple[float, float] | None]:
    """The second aligner's (start, end) for each word of the app's, or None where it gave none.

    The two cut the song into words differently ("l'bonheur" may be two), so words are matched by the
    letters they cover. Raises ValueError if the answer's letters are not the song's."""
    theirs = [w for ln in heard["lines"] for w in ln["words"]]
    if "".join(_letters(w["text"]) for w in theirs) != "".join(_letters(w["text"]) for w in words):
        raise ValueError("the second aligner answered about other words")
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
    """The second aligner's start of each word, for the AI review to set beside the app's."""
    return [t and t[0] for t in _match(timing.flat_words(doc["lines"]), heard)]


def flag_disagreements(doc: dict, heard: dict) -> int:
    """Flag for review the words Echora starts more than AGREE from where they start. Returns how many.

    On the hand-timed songs, about half of these starts were more than 0.3 s wrong (41% English, 58% French),
    and they were over half of all that were. With HyperSync far fewer were, so it is not used for this."""
    words = timing.flat_words(doc["lines"])
    flagged = 0
    for w, t in zip(words, _match(words, heard)):
        if t is None or abs(t[0] - w["start"]) <= AGREE or w.get("checked"):
            continue
        w["flags"] = [f for f in w.get("flags", []) if f != DIFFER] + [DIFFER]
        flagged += 1
    return flagged


def apply(doc: dict, heard: dict, name: str) -> None:
    """Use on `doc` what the aligner `name` heard, once its starts are settled: the ends, and with Echora the
    flags of the words it starts elsewhere."""
    use_ends(doc, heard)
    if name == "echora":
        flag_disagreements(doc, heard)
        doc["review"] = timing.review_list(doc["lines"])


def use_ends(doc: dict, heard: dict) -> int:
    """Give the words of `doc` the ends of `heard` where their starts agree, but for ends set by hand.
    Returns how many changed."""
    words = timing.flat_words(doc["lines"])
    changed = 0
    for i, (w, t) in enumerate(zip(words, _match(words, heard))):
        if t is None or abs(t[0] - w["start"]) > AGREE or w.get("end_set"):
            continue
        limit = words[i + 1]["start"] if i + 1 < len(words) else doc["duration"]
        end = round(max(w["start"] + timing.MIN_GAP, min(t[1], limit)), 3)
        changed += end != w["end"]
        w["end"] = end
    return changed


def listen(doc: dict, audio: Path, lines: list[str], ask: Ask) -> tuple[dict | None, str | None]:
    """Run the second aligner on `audio`. Returns its answer, or None and why there is none."""
    try:
        if callable(ask):
            heard = ask(audio, lines)
        else:
            asked = json.dumps({"audio": str(audio), "lines": lines})
            r = cancel.run_program(shlex.split(ask), input=asked, timeout=TIMEOUT, group=True)
            if r.returncode != 0:
                raise RuntimeError(f"exit status {r.returncode}: {r.stderr.strip()[-300:]}")
            heard = json.loads(r.stdout.strip().splitlines()[-1])
        _match(timing.flat_words(doc["lines"]), heard)  # an answer that cannot be used is refused here
        return heard, None
    except Exception as e:  # not a cancellation, which is no Exception: a karaoke is made without it
        return None, str(e)[-300:] or type(e).__name__
