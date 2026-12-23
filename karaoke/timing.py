"""The timing document: word timings, display sections and the review list.

This is the hand-off format between alignment, the optional reviewer, the
API (GET/PUT /jobs/{id}/timing) and rendering.  It is plain JSON:

{
  "version": 1, "title": str, "artist": str, "duration": float,
  "pauses": [[start, end], ...],              # quiet stretches in the vocal stem
  "lines": [{"text": str, "section": int,
             "words": [{"text", "start", "end", "confidence", "flags", "checked"}]}],
  "review": [{"line", "word", "text", "start", "reasons": [...]}],
  "changes": [{"by", "line", "word", "field", "old", "new", "why"}]
}

"checked" is optional: true once a person has retimed the word or marked it as right,
which keeps it off the review list. "end_set" is optional: true once a person has set
the word's end, which later saves then keep (see settle_ends).
"""
from __future__ import annotations

from .align import TimedWord
from .lyrics import Line

VERSION = 1
SECTION_GAP = 4.0  # seconds of no singing that start a new on-screen section
MIN_GAP = 0.12  # shortest highlight, and how far apart the preview page's editor keeps word starts
LONG_WORD = 3.0  # words that fill for longer than this get flagged
MAX_LINE_CHARS = 56  # longer lines are split; shorter ones shrink to fit, keeping the phrase whole


class TimingError(ValueError):
    pass


def word_end(start: float, nxt: float | None, pauses: list, duration: float) -> float:
    """Highlight a word for as long as it is held: until the next pause or the next word."""
    pause = min((a for a, b in pauses if a >= start), default=duration)
    end = max(min(pause, duration if nxt is None else nxt), start + MIN_GAP)
    if nxt is not None:
        end = min(end, nxt)  # never overlap the next word
    return round(min(end, duration), 3)


def _flat_words(lines: list[dict]) -> list[dict]:
    return [w for ln in lines for w in ln["words"]]


def _word_ends(words: list[dict], pauses: list, duration: float) -> None:
    for i, w in enumerate(words):
        nxt = words[i + 1]["start"] if i + 1 < len(words) else None
        w["end"] = word_end(w["start"], nxt, pauses, duration)


def moved_words(doc: dict, stored: dict) -> list[int] | None:
    """Which words, counted through the song, start elsewhere than stored.

    None when the two do not have the same number of words, so there is no telling.
    """
    words, old = _flat_words(doc["lines"]), _flat_words(stored["lines"])
    if len(words) != len(old):
        return None
    return [i for i, (w, o) in enumerate(zip(words, old)) if w["start"] != o["start"]]


def settle_ends(doc, stored: dict) -> None:
    """Settle every word's end after an edit, in place: recalculate the ones the edit made stale, keep the ones
    set by hand.

    An end that differs from the stored one was set by hand: its word records that
    ("end_set") and the end is kept by later saves. It never runs past the next word's start
    (the end of the song for the last word), and is pushed along when the word's own start reaches it. Any other
    end is recomputed when its word, or the word after it, got a new start. Nothing
    happens unless `doc` has the same lines and words as `stored`. `doc` is not
    validated yet, and anything malformed is left for validate() to reject.
    """
    try:
        if [[w["text"] for w in ln["words"]] for ln in doc["lines"]] != \
                [[w["text"] for w in ln["words"]] for ln in stored["lines"]]:
            return
        words, old = _flat_words(doc["lines"]), _flat_words(stored["lines"])
        starts = [round(float(w["start"]), 3) for w in words]
        moved = [s != o["start"] for s, o in zip(starts, old)] + [False]
        for i, (w, o) in enumerate(zip(words, old)):
            nxt = starts[i + 1] if i + 1 < len(words) else None
            end = round(float(w["end"]), 3)
            if end != o["end"] or o.get("end_set") or w.get("end_set"):
                w["end_set"] = True
                limit = stored["duration"] if nxt is None else nxt
                if moved[i] and end <= starts[i]:  # its own start has reached it
                    end = max(round(min(starts[i] + MIN_GAP, limit), 3), starts[i])
                elif end > limit:  # two words never fill at once
                    end = max(limit, starts[i])
                w["end"] = end
            elif moved[i] or moved[i + 1]:
                recomputed = word_end(starts[i], nxt, stored.get("pauses", []), stored["duration"])
                w["end"] = max(recomputed, starts[i])
    except (KeyError, TypeError, ValueError):
        return


def split_long_lines(lines: list[dict], blocks: list[int], max_chars: int = MAX_LINE_CHARS):
    """Split lines too long for the screen at their longest gap in the singing
    (or nearest the middle when the singing is continuous). Returns new (lines, blocks)."""
    out, out_blocks = [], []
    todo = list(zip(lines, blocks))
    while todo:
        ln, b = todo.pop(0)
        ws = ln["words"]
        if len(ln["text"]) <= max_chars or len(ws) < 4:
            out.append(ln)
            out_blocks.append(b)
            continue
        n = len(ws)
        total = sum(len(w["text"]) + 1 for w in ws)

        def score(k):  # split before word k: prefer a pause in the singing, then punctuation, then the middle
            left = sum(len(w["text"]) + 1 for w in ws[:k])
            gap = ws[k]["start"] - ws[k - 1]["end"]
            punct = 0.5 if ws[k - 1]["text"][-1:] in ",;:.!?)" else 0.0
            return gap * 4 + punct - abs(left / total - 0.5)

        k = max(range(2, n - 1), key=score)
        a = {"text": " ".join(w["text"] for w in ws[:k]), "words": ws[:k]}
        c = {"text": " ".join(w["text"] for w in ws[k:]), "words": ws[k:]}
        todo[:0] = [(a, b), (c, b)]
    return out, out_blocks


def assign_sections(lines: list[dict], blocks: list[int] | None = None, gap: float = SECTION_GAP) -> None:
    sec = 0
    for i, ln in enumerate(lines):
        if i > 0:
            prev = lines[i - 1]
            new_block = blocks is not None and blocks[i] != blocks[i - 1]
            if new_block or ln["words"][0]["start"] - prev["words"][-1]["end"] > gap:
                sec += 1
        ln["section"] = sec


def review_list(lines: list[dict]) -> list[dict]:
    out = []
    for li, ln in enumerate(lines):
        for wi, w in enumerate(ln["words"]):
            if w.get("checked"):
                continue
            reasons = list(w.get("flags") or [])
            if w["end"] - w["start"] > LONG_WORD:
                reasons.append("long_word")
            if reasons:
                out.append({"line": li, "word": wi, "text": w["text"], "start": w["start"], "reasons": reasons})
    return out


def build(
    lines: list[Line],
    aligned: list[list[TimedWord]],
    pauses: list,
    duration: float,
    title: str = "",
    artist: str = "",
) -> dict:
    out_lines = []
    for ln, tws in zip(lines, aligned):
        words = [
            {"text": t.text, "start": t.start, "end": t.end, "confidence": t.confidence, "flags": list(t.flags)}
            for t in tws
        ]
        out_lines.append({"text": ln.text, "words": words})
    _word_ends(_flat_words(out_lines), pauses, duration)
    out_lines, blocks = split_long_lines(out_lines, [ln.block for ln in lines])
    assign_sections(out_lines, blocks)
    doc = {
        "version": VERSION,
        "title": title,
        "artist": artist,
        "duration": round(duration, 3),
        "pauses": [[round(a, 3), round(b, 3)] for a, b in pauses],
        "lines": out_lines,
        "changes": [],
    }
    doc["review"] = review_list(out_lines)
    return doc


def validate(doc: dict, duration: float | None = None) -> dict:
    """Check a timing document (e.g. one edited by a person or a reviewer) and normalise it."""
    if not isinstance(doc, dict) or not isinstance(doc.get("lines"), list) or not doc["lines"]:
        raise TimingError("timing must be an object with a non-empty 'lines' list")
    dur = float(duration if duration is not None else doc.get("duration") or 0)
    if dur <= 0:
        raise TimingError("unknown duration")
    prev = -1.0
    for li, ln in enumerate(doc["lines"]):
        words = ln.get("words") if isinstance(ln, dict) else None
        if not isinstance(words, list) or not words:
            raise TimingError(f"line {li} has no words")
        for wi, w in enumerate(words):
            try:
                s, e = float(w["start"]), float(w["end"])
                text = str(w["text"])
            except (KeyError, TypeError, ValueError):
                raise TimingError(f"line {li} word {wi}: needs text, start and end") from None
            if not (0 <= s <= e <= dur + 0.5):
                raise TimingError(f"line {li} word {wi} ({text!r}): times out of range")
            if s < prev - 0.05:
                raise TimingError(f"line {li} word {wi} ({text!r}) starts before the previous word")
            prev = s
            w["start"], w["end"], w["text"] = round(s, 3), round(e, 3), text
            w.setdefault("flags", [])
        ln["text"] = str(ln.get("text") or " ".join(w["text"] for w in words))
    if any("section" not in ln for ln in doc["lines"]):
        assign_sections(doc["lines"])
    doc["duration"] = round(dur, 3)
    doc.setdefault("version", VERSION)
    doc.setdefault("pauses", [])
    doc.setdefault("changes", [])
    doc["review"] = review_list(doc["lines"])
    return doc
