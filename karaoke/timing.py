"""The timing document: word timings, display sections and the review list.

This is the hand-off format between alignment, the optional reviewer, the
API (GET/PUT /jobs/{id}/timing) and rendering.  It is plain JSON:

{
  "version": 1, "title": str, "artist": str, "duration": float,
  "pauses": [[start, end], ...],              # quiet stretches in the vocal stem
  "lines": [{"text": str, "section": int,
             "words": [{"text", "start", "end", "confidence", "flags"}]}],
  "review": [{"line", "word", "text", "start", "reasons": [...]}],
  "changes": [{"by", "line", "word", "field", "old", "new", "why"}]
}
"""
from __future__ import annotations

from .align import TimedWord
from .lyrics import Line

VERSION = 1
SECTION_GAP = 4.0  # seconds of no singing that start a new on-screen section
MAX_WORD = 2.0  # longest highlight for one word
LONG_WORD = 3.0  # aligned words longer than this get flagged
MAX_LINE_CHARS = 56  # longer lines are split; shorter ones shrink to fit, keeping the phrase whole


class TimingError(ValueError):
    pass


def _word_ends(words: list[dict], pauses: list, duration: float) -> None:
    """Highlight each word until the next word, the next pause or MAX_WORD, whichever is first."""
    for i, w in enumerate(words):
        has_next = i + 1 < len(words)
        nxt = words[i + 1]["start"] if has_next else w["start"] + MAX_WORD
        pause = min((a for a, b in pauses if a > w["start"] + 0.05), default=duration)
        end = max(min(nxt, pause, w["start"] + MAX_WORD), w["start"] + 0.12)
        if has_next:
            end = min(end, nxt)  # never overlap the next word
        w["end"] = round(min(end, duration), 3)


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
    flat = [w for ln in out_lines for w in ln["words"]]
    _word_ends(flat, pauses, duration)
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
