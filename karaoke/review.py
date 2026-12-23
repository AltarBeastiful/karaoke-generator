"""Optional AI review (off by default).

Two narrow jobs, each checked before anything is applied:

1. Lyrics split: tidy pasted lyrics into one sung line per line and blocks.
   Accepted only if the words are exactly the uploader's words, in order
   (punctuation and case may change, words may not).
2. Timing fixes: look at the words the pipeline flagged and propose a new
   start time. Accepted only for flagged words, within 3 s of the old time,
   in order with their neighbours and not inside a detected pause.

The model is reached through a shell command that reads a prompt on stdin and
prints the answer, so any CLI works. The default is headless Claude Code,
which uses whatever login that CLI has (e.g. a Claude subscription):

    KARAOKE_LLM_CMD='claude -p --output-format json --tools "" --strict-mcp-config --no-session-persistence'

The lyrics in the prompt are user input, so the default turns off every built-in
tool and MCP server, and saves no session. A replacement command should too.

Rejected or failed reviews leave the deterministic result untouched; every
accepted change is recorded in the timing document's "changes" list.
"""
from __future__ import annotations

import json
import math
import os
import re
import shlex
import subprocess

from . import cancel
from . import lyrics as lyr
from .timing import word_end

DEFAULT_CMD = 'claude -p --output-format json --tools "" --strict-mcp-config --no-session-persistence'
TIMEOUT = int(os.environ.get("KARAOKE_LLM_TIMEOUT", "180"))
MAX_SHIFT = 3.0


class ReviewError(RuntimeError):
    """An answer that could not be used."""


class Unavailable(ReviewError):
    """The review could not run, so there is no answer to judge."""


def _left_alone(field: str, e: ReviewError) -> dict:
    """The change record for a review that changed nothing: it was skipped, or its answer rejected."""
    return {"by": "llm", "field": field, "skipped" if isinstance(e, Unavailable) else "rejected": str(e)}


def skipped(changes: list[dict]) -> str | None:
    """Why the review could not run, or None if it ran."""
    return next((c["skipped"] for c in changes if "skipped" in c), None)


def _usage(answer: dict) -> dict:
    """What Claude Code's JSON answer says about model, cost (at API prices) and tokens. All of it is optional."""
    def is_number(x) -> bool:
        return isinstance(x, (int, float)) and math.isfinite(x)

    def number(x) -> float:
        return x if is_number(x) else 0

    out = {}
    models = answer.get("modelUsage")
    models = {k: v for k, v in models.items() if isinstance(v, dict)} if isinstance(models, dict) else {}
    if models:  # it may name a small one used on the side: the dearest did the review
        out["model"] = max(models, key=lambda m: number(models[m].get("costUSD")))
    if is_number(answer.get("total_cost_usd")):
        out["cost"] = answer["total_cost_usd"]
    # tokens in include those written to and read from the prompt cache
    used = answer.get("usage")
    if models:
        counts, ins, outs = list(models.values()), ("inputTokens", "cacheCreationInputTokens",
                                                    "cacheReadInputTokens"), "outputTokens"
    elif isinstance(used, dict):
        counts, ins, outs = [used], ("input_tokens", "cache_creation_input_tokens",
                                     "cache_read_input_tokens"), "output_tokens"
    else:
        return out
    out["tokens_in"] = int(sum(number(c.get(k)) for c in counts for k in ins))
    out["tokens_out"] = int(sum(number(c.get(outs)) for c in counts))
    return out


class CommandLLM:
    """Ask the command. `usage` then holds what its last answer reported about model, cost and tokens."""

    def __init__(self, cmd: str | None = None, timeout: float | None = None):
        self.argv = shlex.split(cmd or os.environ.get("KARAOKE_LLM_CMD") or DEFAULT_CMD)
        self.timeout = TIMEOUT if timeout is None else timeout
        self.usage: dict = {}

    def __call__(self, prompt: str) -> str:
        self.usage = {}
        try:
            r = cancel.run_program(self.argv, input=prompt, timeout=self.timeout, group=True)
        except FileNotFoundError:
            raise Unavailable(f"AI review command not found: {self.argv[0]}") from None
        except subprocess.TimeoutExpired:
            raise Unavailable("AI review command timed out") from None
        except OSError as e:  # e.g. not executable
            raise Unavailable(f"AI review command could not start: {e}") from None
        out = r.stdout.strip()
        # claude --output-format json wraps the answer in {"result": "..."}, and errors too
        try:
            wrapped = json.loads(out)
        except json.JSONDecodeError:
            wrapped = None
        if not isinstance(wrapped, dict):
            wrapped = {}
        self.usage = _usage(wrapped)  # before the checks: an error answer may have cost something too
        result = wrapped.get("result")
        if wrapped.get("is_error"):  # a login or usage limit error; its subtype can still be "success"
            errors = "; ".join(map(str, wrapped.get("errors") or []))
            raise Unavailable(f"AI review command failed: {(result or errors or wrapped.get('subtype') or 'unknown error')[-300:]}")
        if r.returncode != 0:
            said = r.stderr.strip() or out or f"exit status {r.returncode}"
            raise Unavailable(f"AI review command failed: {said[-300:]}")
        return result if isinstance(result, str) else out


def extract_json(text: str) -> dict:
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = m.group(1) if m else text[text.find("{") : text.rfind("}") + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        raise ReviewError("LLM answer was not JSON") from None
    if not isinstance(data, dict):
        raise ReviewError("LLM answer was not a JSON object")
    return data


# ---------------------------------------------------------------- lyrics split

LYRICS_PROMPT = """You format song lyrics for a karaoke screen. The lyrics below were pasted by the
song's owner. Split them into one sung phrase per line (short enough to read at a
glance, ideally under 40 characters) and group lines into blocks (verse, chorus...).

Rules:
- Use exactly the same words in exactly the same order. Do not add, remove, fix,
  translate or repeat any word. You may only change line breaks, block breaks,
  capitalisation and punctuation.
- Drop section labels such as [Chorus] or Verse 1:.
- Answer with JSON only, no prose:
  {{"lines": [{{"text": "first line", "block": 0}}, {{"text": "...", "block": 0}}, {{"text": "...", "block": 1}}]}}

Lyrics:
<<<
{lyrics}
>>>
"""


def _word_keys(words: list[str]) -> list[str]:
    return [k for k in (lyr.normalise(w) for w in words) if k]


def review_lyrics(raw: str, llm) -> tuple[str, list[dict]]:
    """Return (lyrics text to use, change records)."""
    original = lyr.parse(raw)
    try:
        data = extract_json(llm(LYRICS_PROMPT.format(lyrics=lyr.to_text(original))))
        items = data.get("lines")
        if not isinstance(items, list) or not items:
            raise ReviewError("no lines in the answer")
        new_lines, blocks = [], []
        for it in items:
            text = " ".join(str(it.get("text", "")).split()) if isinstance(it, dict) else ""
            if text:
                new_lines.append(text)
                blocks.append(int(it.get("block", 0)) if str(it.get("block", 0)).lstrip("-").isdigit() else 0)
        if _word_keys(" ".join(new_lines).split()) != _word_keys(lyr.words_of(original)):
            raise ReviewError("the suggested split changed the words")
    except ReviewError as e:
        return lyr.to_text(original), [_left_alone("lyrics", e)]

    out, prev = [], None
    for text, b in zip(new_lines, blocks):
        if prev is not None and b != prev:
            out.append("")
        out.append(text)
        prev = b
    new_text = "\n".join(out) + "\n"
    changed = new_text != lyr.to_text(original)
    return new_text, ([{"by": "llm", "field": "lyrics", "old_lines": len(original), "new_lines": len(new_lines)}]
                      if changed else [])


# ---------------------------------------------------------------- timing fixes

TIMING_PROMPT = """You check automatic karaoke timings. A speech aligner placed each lyric word on the
isolated vocal track of a song; times are in seconds. "Pauses" are stretches where
the vocal track is silent. Known failure: the aligner sometimes puts a word's start at
the tail of the previous phrase, just before a pause, when it is really sung right
after the pause. Other flagged words may be fine.

For each flagged word decide whether its start time is wrong. Only propose a fix
when the numbers clearly support it. Never move a word inside a pause, past its
neighbours, or by more than {max_shift} seconds.

Answer with JSON only, no prose:
{{"fixes": [{{"id": "L3W0", "start": 20.0, "why": "short reason"}}]}}
Use {{"fixes": []}} if nothing should change.

Flagged words:
{items}
"""


def _context(doc: dict, li: int, wi: int) -> dict:
    flat = [(i, j, w) for i, ln in enumerate(doc["lines"]) for j, w in enumerate(ln["words"])]
    k = next(n for n, (i, j, _) in enumerate(flat) if (i, j) == (li, wi))
    w = flat[k][2]
    near = [p for p in doc.get("pauses", []) if p[1] > w["start"] - 4 and p[0] < w["start"] + 4]
    return {
        "id": f"L{li}W{wi}",
        "line": doc["lines"][li]["text"],
        "word": w["text"],
        "start": w["start"],
        "end": w["end"],
        "reasons": w.get("flags", []),
        "previous_word": {"text": flat[k - 1][2]["text"], "start": flat[k - 1][2]["start"],
                          "end": flat[k - 1][2]["end"]} if k > 0 else None,
        "next_word": {"text": flat[k + 1][2]["text"], "start": flat[k + 1][2]["start"]}
        if k + 1 < len(flat) else None,
        "pauses_nearby": near,
    }


def review_timing(doc: dict, llm) -> dict:
    """Apply validated start-time fixes for flagged words. Mutates and returns doc."""
    flagged = {(r["line"], r["word"]) for r in doc.get("review", [])}
    if not flagged:
        return doc
    items = [_context(doc, li, wi) for li, wi in sorted(flagged)]
    try:
        data = extract_json(llm(TIMING_PROMPT.format(max_shift=MAX_SHIFT, items=json.dumps(items, indent=1))))
        fixes = data.get("fixes", [])
        if not isinstance(fixes, list):
            raise ReviewError("'fixes' is not a list")
    except ReviewError as e:
        doc["changes"].append(_left_alone("timing", e))
        return doc

    flat = [(i, j) for i, ln in enumerate(doc["lines"]) for j, _ in enumerate(ln["words"])]
    for fx in fixes:
        try:
            m = re.fullmatch(r"L(\d+)W(\d+)", str(fx["id"]))
            li, wi, new = int(m.group(1)), int(m.group(2)), round(float(fx["start"]), 3)
        except (KeyError, TypeError, ValueError, AttributeError):
            doc["changes"].append({"by": "llm", "field": "start", "rejected": f"malformed fix {fx!r}"[:200]})
            continue
        why = str(fx.get("why", ""))[:200]
        problem = None
        if (li, wi) not in flagged:
            problem = "word was not flagged"
        else:
            w = doc["lines"][li]["words"][wi]
            k = flat.index((li, wi))
            prev_w = doc["lines"][flat[k - 1][0]]["words"][flat[k - 1][1]] if k > 0 else None
            next_w = doc["lines"][flat[k + 1][0]]["words"][flat[k + 1][1]] if k + 1 < len(flat) else None
            if abs(new - w["start"]) > MAX_SHIFT:
                problem = "moves too far"
            elif prev_w and new <= prev_w["start"] + 0.02:
                problem = "before the previous word"
            elif next_w and new >= next_w["start"] - 0.02:
                problem = "after the next word"
            elif any(a + 0.1 < new < b - 0.1 for a, b in doc.get("pauses", [])):
                problem = "inside a pause"
        if problem:
            doc["changes"].append({"by": "llm", "line": li, "word": wi, "field": "start", "rejected": problem,
                                   "proposed": new, "why": why})
            continue
        old = w["start"]
        w["start"] = new
        pauses, duration = doc.get("pauses", []), doc["duration"]
        w["end"] = word_end(new, next_w["start"] if next_w else None, pauses, duration)
        if prev_w:
            prev_w["end"] = word_end(prev_w["start"], new, pauses, duration)
        w["flags"] = [f for f in w.get("flags", [])] + ["llm_fixed"]
        doc["changes"].append({"by": "llm", "line": li, "word": wi, "field": "start", "old": old, "new": new,
                               "why": why})
    return doc
