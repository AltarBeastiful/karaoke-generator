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

# What square brackets hold is information about the song ("[Guitar solo]", "[spoken]", the times of timestamped
# lyrics), not words to sing or show. Timestamped lyrics can also time words, between angle brackets.
_BRACKETS = re.compile(r"\[[^\[\]]*\]")
_WORD_TIME = re.compile(r"<\d{1,3}:\d\d(?:[.:]\d{1,3})?>")  # may stand inside a word, between its syllables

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
    """Split pasted lyrics into lines, dropping what square brackets hold, section labels and word times."""
    if not text or not text.strip():
        raise LyricsError("lyrics are empty")
    lines: list[Line] = []
    block = 0
    pending_break = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        s = " ".join(_WORD_TIME.sub("", _BRACKETS.sub(" ", raw)).split())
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
