"""Optional AI review (off by default).

Two narrow jobs, each checked before anything is applied:

1. Lyrics split: tidy pasted lyrics into one sung line per line and blocks.
   Accepted only if the words are exactly the uploader's words, in order
   (punctuation and case may change, words may not).
2. Timing fixes: look at the whole song, its confidences and pauses, and
   propose new start times line by line. A line is accepted only if its words
   stay in order and none lands inside a detected pause. Pinned words stay.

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

from . import cancel, timing
from . import lyrics as lyr

DEFAULT_CMD = 'claude -p --output-format json --tools "" --strict-mcp-config --no-session-persistence'
TIMEOUT = int(os.environ.get("KARAOKE_LLM_TIMEOUT", "600"))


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
isolated vocal track of a song; times are in seconds. "pauses" are stretches where the vocal
track is silent.

Each word is [text, start, confidence]. Confidence is 0 to 1: very low means the aligner could
not hear the word and was guessing, as happens in loud or harmonised passages. null means it is
not known. A fourth item "pinned" means a person placed that start: it is right.

Find the words whose start is wrong, using the whole song. For instance, a line that is sung more
than once usually has about the same word spacing each time, so a copy the aligner heard well
shows how to time one it guessed. Singers do vary: change a start only when the numbers clearly
support it. Keep the words in order, and never start a word inside a pause or move a pinned one.

{note}Answer with JSON only, no prose. For each line you change give the start of every word of it:
{{"lines": [{{"line": 3, "starts": [20.0, 20.4, 21.1], "why": "short reason"}}]}}
Use {{"lines": []}} if nothing should change.

pauses: {pauses}
song:
{song}
"""


# Added when a second aligner has listened to the song too. The wording is the one that was measured.
SECOND_NOTE = """Other aligners, which work differently, listened to the same track. Where one starts a word more than 0.3 s
away from the first, a fourth item gives its start, for instance {"second": 12.3} or {"second": 12.3, "third": 12.4}.
The first one is what you are checking; any of them can be wrong. A run of words where they disagree usually means
one of them lost its place in the song: decide which from the repeats of the line, the pauses, the spacing around
the run and, where there are several, which of them agree. Give the starts you believe.

"""
SECOND_FAR = 0.3


def _song(doc: dict, second: list[float | None] | None = None) -> str:
    """The lines as the prompt lists them, one to a line. `second` is another aligner's start of each word."""
    others = iter(second or ())

    def word(w):
        other = next(others, None)
        if w.get("checked"):
            return [w["text"], w["start"], w.get("confidence"), "pinned"]
        far = other is not None and abs(other - w["start"]) > SECOND_FAR
        return [w["text"], w["start"], w.get("confidence")] + ([{"second": round(other, 3)}] if far else [])

    return "\n".join(json.dumps({"line": i, "words": [word(w) for w in ln["words"]]}, ensure_ascii=False)
                     for i, ln in enumerate(doc["lines"]))


def _proposed(item, doc: dict) -> tuple[int, list[float]]:
    """The line one item of the answer is about, and the starts it gives that line's words."""
    li, starts = item["line"], item["starts"]
    if type(li) is not int or not 0 <= li < len(doc["lines"]) or not isinstance(starts, list):
        raise ValueError(item)
    if len(starts) != len(doc["lines"][li]["words"]):
        raise ValueError(item)
    starts = [round(float(s), 3) for s in starts]
    if not all(0 <= s < doc["duration"] for s in starts):  # also refuses nan
        raise ValueError(item)
    return li, starts


def problem(new: list[float], old: list[float], places: list[int], pauses: list) -> str | None:
    """Why the words at `places` cannot start where `new` puts them."""
    for k in places:
        if new[k] == old[k]:
            continue
        if any(a + 0.1 < new[k] < b - 0.1 for a, b in pauses):
            return "inside a pause"
    for k in places:
        for a, b in ((k - 1, k), (k, k + 1)):
            if a < 0 or b >= len(new) or (new[a] == old[a] and new[b] == old[b]):
                continue
            if new[b] <= new[a] + 0.02:
                return "out of order"
    return None


def review_timing(doc: dict, llm, second: list[float | None] | None = None) -> dict:
    """Show the model the whole song and apply the line timings it proposes that hold up.

    `second` is another aligner's start of each word of the song, which the model is shown where the two differ.

    A pinned word never moves. A line whose new starts break the order of the words, or put one inside a
    pause, is left as it was. Mutates and returns doc."""
    pauses, duration = doc.get("pauses", []), doc["duration"]
    try:
        note = SECOND_NOTE if second else ""
        data = extract_json(llm(TIMING_PROMPT.format(note=note, pauses=json.dumps(pauses), song=_song(doc, second))))
        items = data.get("lines")
        if not isinstance(items, list):
            raise ReviewError("'lines' is not a list")
    except ReviewError as e:
        doc["changes"].append(_left_alone("timing", e))
        return doc

    words = timing.flat_words(doc["lines"])
    firsts = [0]
    for ln in doc["lines"]:
        firsts.append(firsts[-1] + len(ln["words"]))
    old = [w["start"] for w in words]
    proposals = {}  # line: (starts, why)
    for item in items:
        try:
            li, starts = _proposed(item, doc)
        except (KeyError, TypeError, ValueError):
            doc["changes"].append({"by": "llm", "field": "start", "rejected": f"malformed fix {item!r}"[:200]})
            continue
        starts = [w["start"] if w.get("checked") else s for w, s in zip(doc["lines"][li]["words"], starts)]
        proposals[li] = (starts, str(item.get("why", ""))[:200])

    while True:  # turning a line down can leave its neighbour out of order: look again
        new = list(old)
        for li, (starts, _) in proposals.items():
            new[firsts[li]:firsts[li + 1]] = starts
        bad = {li: p for li in proposals
               if (p := problem(new, old, list(range(firsts[li], firsts[li + 1])), pauses))}
        if not bad:
            break
        for li, reason in bad.items():
            starts, why = proposals.pop(li)
            wi = next(i for i, (w, s) in enumerate(zip(doc["lines"][li]["words"], starts)) if w["start"] != s)
            doc["changes"].append({"by": "llm", "line": li, "word": wi, "field": "start", "rejected": reason,
                                   "proposed": starts[wi], "why": why})

    for li, (_, why) in sorted(proposals.items()):
        for wi, w in enumerate(doc["lines"][li]["words"]):
            k = firsts[li] + wi
            if new[k] == old[k]:
                continue
            w["start"] = new[k]
            w["flags"] = [f for f in w.get("flags", []) if f != "llm_fixed"] + ["llm_fixed"]
            doc["changes"].append({"by": "llm", "line": li, "word": wi, "field": "start", "old": old[k],
                                   "new": new[k], "why": why})
    timing.refill_ends(words, [a != b for a, b in zip(new, old)], pauses, duration)
    doc["review"] = timing.review_list(doc["lines"])
    return doc
