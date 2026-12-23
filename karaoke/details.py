"""What the list page tells the owner about a karaoke: how it was made and what is left to check.

Everything is read from the saved files; nothing is made up for what they do not say.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from . import record, review, separate


def _song(doc: dict) -> dict:
    return {"seconds": doc.get("duration"), "words": sum(len(ln["words"]) for ln in doc["lines"]),
            "lines": len(doc["lines"]), "sections": len({ln.get("section") for ln in doc["lines"]})}


def _word(doc: dict, change: dict) -> str | None:
    """The word a change record is about, if it names one that is there."""
    try:
        return doc["lines"][change["line"]]["words"][change["word"]]["text"]
    except (KeyError, IndexError, TypeError):
        return None


def _review(doc: dict) -> dict:
    """What the AI review changed and proposed in vain, and why it could not run."""
    changes = doc.get("changes", [])
    return {"changes": [{**c, "text": _word(doc, c)} for c in changes if c.get("by") == "llm" and "skipped" not in c],
            "skipped": review.skipped(changes)}


def _flagged(doc: dict) -> dict:
    """The words on the review list, and how often each reason is on it (a word may have several)."""
    listed = doc.get("review", [])
    return {"words": len(listed), "reasons": Counter(r for item in listed for r in item["reasons"])}


def _lowest(doc: dict) -> dict | None:
    """The word the aligner was least sure of, among those it could align."""
    words = [w for ln in doc["lines"] for w in ln["words"] if isinstance(w.get("confidence"), (int, float))]
    if not words:
        return None
    w = min(words, key=lambda w: w["confidence"])
    return {k: w[k] for k in ("text", "start", "confidence")}


def _retimed(doc: dict) -> int | None:
    """How many words a person moved. None if a save did not record which."""
    saves = [c.get("words") for c in doc.get("changes", []) if c.get("by") == "user"]
    return None if None in saves else len({i for words in saves for i in words})


def _options(job_dir: Path) -> dict:
    """The video's options as saved: an older karaoke has no entry for one added since."""
    try:
        saved = json.loads((job_dir / "options.json").read_text())
    except (FileNotFoundError, ValueError):
        return {}
    return {k: saved[k] for k in ("resolution", "guide_vocal", "break_bar") if k in saved}


def _separation(job_dir: Path) -> str | None:
    """The model of the tracks, as saved: all there is to say for a karaoke with no making record."""
    try:
        saved = json.loads((job_dir / "options.json").read_text())
    except (FileNotFoundError, ValueError):
        return None
    return separate.model_name(saved["model"]) if "model" in saved else None


def details(job_dir: Path) -> dict:
    making = record.load(job_dir)
    try:
        doc = json.loads((job_dir / "timing.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        doc = None
    if making and making.get("timed") is False:
        doc = None  # an earlier run's, if it is there at all
    parts = {"song": _song, "review": _review, "flagged": _flagged, "lowest": _lowest, "retimed": _retimed}
    out = {name: part(doc) if doc else None for name, part in parts.items()}
    reviewed = [s for s in (making or {}).get("steps", []) if "changes" in s]
    if not doc and reviewed:
        out["review"] = _review({"changes": [c for s in reviewed for c in s["changes"]]})
    return {"making": making, "options": _options(job_dir), "separation": _separation(job_dir), **out}
