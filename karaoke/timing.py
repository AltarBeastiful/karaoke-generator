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

"seen" is optional: true once a person has moved the word without pinning it. It is off the review list too.
"checked" is optional: true once a person has retimed the word or marked it as right,
which keeps it off the review list. "end_set" is optional: true once a person has set
the word's end, which later saves then keep (see settle_ends). "marked" is optional: true while a person wants
to look at the word again, or have the AI retime it. A document to be saved or re-timed need not carry it: see
settle_marks.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import Callable

from .align import TimedWord
from .lyrics import Line, to_text

VERSION = 1
SECTION_GAP = 4.0  # seconds of no singing that start a new on-screen section
MIN_GAP = 0.12  # shortest highlight, and how far apart the preview page's editor keeps word starts
SAME_TIME = 0.05  # aligning again keeps a time it would move by no more than this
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


def flat_words(lines: list[dict]) -> list[dict]:
    return [w for ln in lines for w in ln["words"]]


def _word_ends(words: list[dict], pauses: list, duration: float) -> None:
    for i, w in enumerate(words):
        nxt = words[i + 1]["start"] if i + 1 < len(words) else None
        w["end"] = word_end(w["start"], nxt, pauses, duration)


NUDGE = 1.0  # seconds: a start moved by no more is a correction, after which the word's end still holds


def _kept_end(start: float, nxt: float | None, end: float, limit: float, old: dict,
              old_next: float | None) -> float | None:
    """The stored end of a word after a start near it was corrected, or None if it must be recalculated.

    Ends are measured by the second aligner, so one that still fits is better than the rule of `word_end`.
    One that ran into the next word goes where that word's start goes."""
    if abs(start - old["start"]) > NUDGE:
        return None
    if nxt is not None and old_next is not None and abs(nxt - old_next) > NUDGE:
        return None
    if old_next is not None and old["end"] >= old_next - 0.001:
        return None
    end = min(end, limit)
    return end if end > start else None


def _hand_end(start: float, end: float, limit: float) -> float:
    """An end set by hand, kept inside its word's place: after its start, and not past `limit`."""
    if end <= start:  # its own start has reached it
        return max(round(min(start + MIN_GAP, limit), 3), start)
    return max(min(end, limit), start)  # two words never fill at once


def same_time(a: float, b: float) -> bool:
    return round(abs(a - b), 3) <= SAME_TIME


def keep_small_moves(doc: dict, previous: dict, hear_ends: Callable[[dict], None] | None = None) -> None:
    """Of a document just aligned again, give each start and end that moved little its time in `previous`, the
    document as it was, in place. A start that would then be out of order, or closer to a neighbour than aligning
    put it, stays as aligned. `hear_ends` gives the words the ends a second aligner heard, between the two."""
    words = flat_words(doc["lines"])
    old = earlier_selves(words, previous)
    aligned = [w["start"] for w in words]
    kept = [o is not None and o["start"] != s and same_time(o["start"], s) for s, o in zip(aligned, old)]
    while True:  # taking one back can leave its neighbour out of order: look again
        starts = [o["start"] if k else s for s, o, k in zip(aligned, old, kept)]
        bad = [j for i in range(1, len(words))
               if starts[i] - starts[i - 1] < min(MIN_GAP, aligned[i] - aligned[i - 1]) - 1e-9
               for j in (i - 1, i) if kept[j]]
        if not bad:
            break
        for j in bad:
            kept[j] = False
    for w, start in zip(words, starts):
        w["start"] = start
    refill_ends(words, kept, doc["pauses"], doc["duration"])
    if hear_ends:
        hear_ends(doc)
    for i, (w, o) in enumerate(zip(words, old)):
        limit = words[i + 1]["start"] if i + 1 < len(words) else doc["duration"]
        if o is not None and w["start"] < o["end"] <= limit and same_time(o["end"], w["end"]):
            w["end"] = o["end"]
            if o.get("end_set"):
                w["end_set"] = True
    doc["review"] = review_list(doc["lines"])


def refill_ends(words: list[dict], moved: list[bool], pauses: list, duration: float) -> None:
    """Settle the ends again after some starts moved: of each moved word and of the word before it.
    An end set by hand is kept inside its word's place."""
    for i, w in enumerate(words):
        if not (moved[i] or (i + 1 < len(words) and moved[i + 1])):
            continue
        nxt = words[i + 1]["start"] if i + 1 < len(words) else None
        if w.get("end_set"):
            limit = duration if nxt is None else nxt
            if moved[i] or w["end"] > limit:
                w["end"] = _hand_end(w["start"], w["end"], limit)
        else:
            w["end"] = max(word_end(w["start"], nxt, pauses, duration), w["start"])


def words_differ(doc: dict, stored: dict) -> bool:
    """Whether the two do not have the same lines of the same words."""
    return [[w["text"] for w in ln["words"]] for ln in doc["lines"]] != \
        [[w["text"] for w in ln["words"]] for ln in stored["lines"]]


def recorded_lyrics(doc: dict) -> str:
    """The lyrics as text, from the words: what a karaoke records as used once a person has changed them.

    A blank line separates the sections. Each line's "text" is brought back in step with its words on the way.
    """
    for ln in doc["lines"]:
        ln["text"] = " ".join(w["text"] for w in ln["words"])
    return to_text([Line(ln["text"], ln["section"]) for ln in doc["lines"]])


def retimed_words(doc: dict, stored: dict, proposal: dict | None = None) -> list[int]:
    """Which words of `doc`, counted through the song, a person has given another start than stored.

    `proposal` is the last alignment's, when `doc` has been aligned again. A word that starts where that put it,
    and was not pinned there beforehand, was moved by the aligner. Of a word the proposal does not have, only a
    pin says that a person placed it.
    """
    words = flat_words(doc["lines"])
    before = earlier_selves(words, stored)
    proposed = earlier_selves(words, proposal) if proposal else [None] * len(words)
    out = []
    for i, (w, old, new) in enumerate(zip(words, before, proposed)):
        if old is not None and w["start"] == old["start"]:
            continue
        if new is not None:
            retimed = w["start"] != new["start"] or new.get("checked")
        else:
            retimed = w.get("checked") or (proposal is None and old is not None)
        if retimed:
            out.append(i)
    return out


def follow_words(changes: list[dict], doc: dict, stored: dict) -> list[dict]:
    """The change records of `stored`, with the words they count through the song where `doc` has them."""
    words = flat_words(doc["lines"])
    now = {id(old): i for i, old in enumerate(earlier_selves(words, stored)) if old is not None}
    old_words = flat_words(stored["lines"])
    return [c if c.get("words") is None else
            {**c, **{key: [now[id(old_words[i])] for i in c[key] if id(old_words[i]) in now]
                     for key in ("words", "pushed", "replaced") if key in c}}
            for c in changes]


def settle_marks(doc: dict, stored: dict) -> None:
    """Settle which words of a document to be saved are marked, in place. It says so only of the marks whoever
    sends it changed: "marked" true or false. Of any other word the stored mark stays, which may be newer than
    the document: set from another device, or since its page was opened.
    """
    words = flat_words(doc["lines"])
    for w, old in zip(words, earlier_selves(words, stored)):
        if w.pop("marked", old is not None and old.get("marked")):
            w["marked"] = True


def settle_ends(doc, stored: dict, realigned: bool = False, proposal: dict | None = None) -> None:
    """Settle every word's end after an edit, in place: recalculate the ones the edit made stale, keep the ones
    set by hand.

    With the same lines and words as `stored`, an end that differs from the stored one was set
    by hand: its word records that ("end_set") and the end is kept by later saves. Any other
    end is recomputed when its word, or the word after it, got a new start, unless that start was
    only corrected and the end still holds (see `_kept_end`).

    When the lines or words differ, the document has been aligned again and its ends are new,
    so only a word marked "end_set" has an end set by hand: every other end is recomputed.
    `realigned` says it has been aligned again even if the words are the same, and that it carries the
    mark of every end set by hand. An end of it that aligning again left as it was stays so, and so does one
    that `proposal`, the last alignment's result, gave: a second aligner may have heard it. A start corrected
    since keeps it as `_kept_end` says.

    An end set by hand never runs past the next word's start (the end of the song for the
    last word), and is pushed along when the word's own start reaches it. `doc` is not
    validated yet, and anything malformed is left for validate() to reject.
    """
    try:
        differ = realigned or words_differ(doc, stored)
        words = flat_words(doc["lines"])
        old = earlier_selves(words, stored)
        theirs = flat_words(proposal["lines"]) if proposal else []
        given = earlier_selves(words, proposal) if proposal else [None] * len(words)
        after = {id(w): theirs[k + 1]["start"] if k + 1 < len(theirs) else None for k, w in enumerate(theirs)}
        starts = [round(float(w["start"]), 3) for w in words]
        moved = [o is None or s != o["start"] for s, o in zip(starts, old)] + [False]
        for i, (w, o) in enumerate(zip(words, old)):
            nxt = starts[i + 1] if i + 1 < len(words) else None
            end = round(float(w["end"]), 3)
            if realigned:
                by_hand = w.get("end_set")
            elif differ:
                # the client may have dropped the record: it still holds for a word left where it was
                by_hand = w.get("end_set") or bool(o and o.get("end_set") and (not moved[i] or end == o["end"]))
            else:
                by_hand = end != o["end"] or o.get("end_set") or w.get("end_set")
            if by_hand:
                w["end_set"] = True
                limit = stored["duration"] if nxt is None else nxt
                if moved[i] or end > limit:
                    end = _hand_end(starts[i], end, limit)
                w["end"] = end
            elif differ or moved[i] or moved[i + 1]:
                recomputed = word_end(starts[i], nxt, stored.get("pauses", []), stored["duration"])
                recomputed = max(recomputed, starts[i])
                limit = stored["duration"] if nxt is None else nxt
                as_stored = o is not None and end == o["end"] and not (moved[i] or moved[i + 1])
                kept = realigned and starts[i] < end <= limit and (as_stored or same_time(end, recomputed))
                if not differ and o is not None:  # starts corrected: the end measured before still counts
                    old_next = old[i + 1]["start"] if i + 1 < len(old) else None
                    if (held := _kept_end(starts[i], nxt, end, limit, o, old_next)) is not None:
                        end, kept = held, True
                if (p := given[i]) is not None and end == p["end"]:
                    if (starts[i], nxt) == (p["start"], after[id(p)]) and starts[i] < end <= limit:
                        kept = True
                    elif (held := _kept_end(starts[i], nxt, end, limit, p, after[id(p)])) is not None:
                        end, kept = held, True
                w["end"] = end if kept else recomputed
    except (KeyError, TypeError, ValueError):
        return


def earlier_selves(words: list[dict], doc: dict) -> list[dict | None]:
    """For each word, the word of `doc` it was, found by comparing the two sequences of words; None for a new one."""
    old = flat_words(doc["lines"])
    out: list[dict | None] = [None] * len(words)
    matcher = SequenceMatcher(None, [w["text"] for w in old], [w["text"] for w in words], autojunk=False)
    for i, j, n in matcher.get_matching_blocks():
        out[j:j + n] = old[i:i + n]
    return out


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
            if w.get("checked") or w.get("seen"):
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
    keep: dict[int, dict] | None = None,
) -> dict:
    """The document of a new alignment. `keep` holds fields that words, by their place in the song, are to have
    all the same: a word aligned again may be one a person has worked on. An "end" among them was set by hand."""
    out_lines = []
    for ln, tws in zip(lines, aligned):
        words = [
            {"text": t.text, "start": t.start, "end": t.end, "confidence": t.confidence, "flags": list(t.flags)}
            for t in tws
        ]
        out_lines.append({"text": ln.text, "words": words})
    words = flat_words(out_lines)
    _word_ends(words, pauses, duration)
    for i, kept in (keep or {}).items():
        words[i].update(kept)
        if "end" in kept:
            limit = words[i + 1]["start"] if i + 1 < len(words) else duration
            words[i]["end"] = _hand_end(words[i]["start"], kept["end"], limit)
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
            if text.split() != [text]:
                raise TimingError(f"line {li} word {wi} ({text!r}): a word cannot be empty or hold a space")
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
