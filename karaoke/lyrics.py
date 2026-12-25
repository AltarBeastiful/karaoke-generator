"""Lyrics parsing and normalisation.

The lyrics are always supplied by the uploader. Nothing here transcribes or
invents words: the text is only split into lines and words, and each word is
reduced to the letters the alignment model knows.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# The MMS forced-alignment model's vocabulary (minus its blank/star symbols).
ALIGN_CHARS = set("abcdefghijklmnopqrstuvwxyz'")

# "[Chorus]", "(Verse 2)", "Chorus:", "[x2]" ... on a line of their own. Sung words may start the same way
# ("hook me up tonight"), so outside square brackets only a number or a repeat count may follow the name.
_NAME = r"(?:intro|verse|chorus|pre-?chorus|bridge|outro|hook|refrain|interlude|instrumental)"
_COUNT = r"(?:x\s*\d+|\d+\s*x|\d+|[ivx]+)"
_COUNTS = rf"(?:\s*\(?\b{_COUNT}\b\)?)*"
_LABEL = re.compile(
    rf"^\s*(?:\[\s*(?:{_NAME}|x\s*\d+|\d+\s*x)[^\]]*\]?{_COUNTS}"
    rf"|\(?\s*(?:(?:{_NAME})(?:\s+(?:break|solo))?{_COUNTS}|x\s*\d+|\d+\s*x)\s*\)?{_COUNTS})"
    r"\s*:?\s*$",
    re.IGNORECASE,
)

# Timestamped (LRC) lyrics: their times are dropped, as the aligner finds its own.
_AT = r"\d{1,3}:\d\d(?:[.:]\d{1,3})?"
_LINE_TIME = re.compile(rf"\[{_AT}\]")
_WORD_TIME = re.compile(rf"<{_AT}>")  # may stand inside a word, between its syllables
_HEADER = re.compile(r"^\s*\[\s*(?:ar|ti|al|au|by|la|re|ve|tool|length|offset)\s*:[^\]]*\]\s*$", re.IGNORECASE)

MAX_LINES = 400
MAX_LINE_CHARS = 200


class LyricsError(ValueError):
    pass


@dataclass
class Word:
    text: str  # as displayed
    tokens: str  # normalised letters used for alignment ("" = cannot be aligned)


@dataclass
class Line:
    text: str
    block: int  # index of the blank-line separated block it came from
    words: list[Word] = field(default_factory=list)


def normalise(word: str) -> str:
    """Lower-case, strip accents and keep only characters the aligner knows."""
    w = unicodedata.normalize("NFKD", word)
    w = "".join(c for c in w if not unicodedata.combining(c))
    w = w.lower().replace("’", "'").replace("‘", "'").replace("`", "'")
    w = "".join(c for c in w if c in ALIGN_CHARS)
    return w.strip("'")


def is_label(line: str) -> bool:
    return bool(_LABEL.match(line))


def parse(text: str) -> list[Line]:
    """Split pasted lyrics into lines, dropping section labels like "[Chorus]" and what timestamped lyrics add."""
    if not text or not text.strip():
        raise LyricsError("lyrics are empty")
    lines: list[Line] = []
    block = 0
    pending_break = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _HEADER.match(raw):
            continue
        s = " ".join(_WORD_TIME.sub("", _LINE_TIME.sub(" ", raw)).split())
        if not s or is_label(s):
            pending_break = bool(lines)
            continue
        if len(s) > MAX_LINE_CHARS:
            raise LyricsError(f"line too long ({len(s)} characters): {s[:40]}...")
        if pending_break:
            block += 1
            pending_break = False
        lines.append(Line(text=s, block=block, words=[Word(w, normalise(w)) for w in s.split(" ")]))
    if not lines:
        raise LyricsError("lyrics contain no lines")
    if len(lines) > MAX_LINES:
        raise LyricsError(f"too many lines ({len(lines)} > {MAX_LINES})")
    if not any(w.tokens for ln in lines for w in ln.words):
        raise LyricsError(
            "no alignable letters found: the aligner needs Latin-script lyrics "
            "(romanise other scripts first)"
        )
    return lines


def parenthesised(lines: list[Line]) -> list[tuple[int, int]]:
    """The stretches of words between parentheses, which may not be sung, each as its first word's place in the
    song and the one after its last. A pair of parentheses is within one block, one without its other half
    marks nothing, and of nested pairs only the outer one counts."""
    out: list[tuple[int, int]] = []
    opened: list[int] = []  # the words holding a parenthesis not yet closed
    i, block = 0, None
    for ln in lines:
        if ln.block != block:
            opened, block = [], ln.block
        for w in ln.words:
            for k, c in enumerate(w.text):
                if c == "(" and not any(x.isalnum() for x in w.text[:k]):  # not the one in "rain(s)"
                    opened.append(i)
                elif c == ")" and opened:
                    first = opened.pop()
                    while out and out[-1][0] >= first:  # inside this one
                        out.pop()
                    if not out or out[-1][1] <= first:
                        out.append((first, i + 1))
                    else:  # shares a word with the one before
                        out[-1] = (out[-1][0], i + 1)
            i += 1
    return out


def words_of(lines: list[Line]) -> list[str]:
    return [w.text for ln in lines for w in ln.words]


def to_text(lines: list[Line]) -> str:
    out, prev = [], None
    for ln in lines:
        if prev is not None and ln.block != prev:
            out.append("")
        out.append(ln.text)
        prev = ln.block
    return "\n".join(out) + "\n"
