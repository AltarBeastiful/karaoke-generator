"""Fix marked: have the AI give a better start to the words a person marked as wrong, and to no others.

The model sees the lines holding marked words, their starts, and two curves of the isolated vocals sampled
every 40 ms: how loud they are and how much the sound changes. Nothing is aligned again. A script can call
`fix_marked` on a timing document and the samples of its vocals.
"""
from __future__ import annotations

import copy
import json

import numpy as np

from . import review, timing, vad

STEP = 0.04  # seconds between two values of a curve
BEFORE, AFTER, LONGEST = 1.5, 2.0, 14.0  # seconds of curve around a line's starts
ROWS = 20  # lines to a question
RANGE = 45.0  # dB below the song's loudest that "loud" covers
MELS = 128

# The wording the experiment measured: see .scratch/alignment-fixing/notes.md before changing it.
PROMPT = """A person checking karaoke timings says that the start of each word marked "WRONG" below is wrong
(early or late by more than 0.15 s). The other words of the line are probably right. Give each marked word a
better start.

Each line has its words with start times in seconds, and two curves of the isolated vocal track sampled every
0.04 s from the time "from": "loud" (0 silent to 99 loudest) and "change" (0 to 99, how much the sound changes:
high where a new syllable, note or consonant begins). Value k is at from + 0.04 * k seconds.

Keep the words in order. Answer with JSON only: {{"fixes": [[word_id, new_start], ...]}}, one for every marked word.

{lines}
"""


def _mel_filters(sr: int, n_fft: int) -> np.ndarray:
    """Triangles evenly spaced on the mel scale (Slaney's), up to 8 kHz, each of unit area."""
    knee, step = 1000.0, 200.0 / 3  # linear below the knee, logarithmic above
    ratio = np.log(6.4) / 27

    def mel(f):
        return f / step if f < knee else knee / step + np.log(f / knee) / ratio

    def hz(m):
        return np.where(m < knee / step, m * step, knee * np.exp(ratio * (m - knee / step)))

    edges = hz(np.linspace(0.0, mel(min(8000.0, sr / 2)), MELS + 2))
    ramps = edges[:, None] - np.fft.rfftfreq(n_fft, 1 / sr)[None, :]
    widths = np.diff(edges)
    up = -ramps[:-2] / widths[:-1, None]
    down = ramps[2:] / widths[1:, None]
    return np.maximum(0, np.minimum(up, down)) * (2 / (edges[2:] - edges[:-2]))[:, None]


def curves(vocals: np.ndarray, sr: int) -> tuple[list[int], list[int]]:
    """How loud the vocals are and how much their sound changes, 0 to 99 every STEP seconds.

    The change is librosa's onset strength (the mean rise of a log mel spectrum from one frame to the next),
    done here in numpy: the experiment used it, with the same lag of one frame.
    """
    audio = vocals.mean(axis=1) if vocals.ndim == 2 else vocals
    hop, window, n_fft = (int(round(s * sr)) for s in (STEP, 0.05, 0.128))
    frames = 1 + len(audio) // hop

    # loudness is that of the sound below 8 kHz: the experiment resampled to 16 kHz before measuring it
    heard = np.pad(audio.astype(np.float64), (window // 2, window))
    low = np.fft.rfftfreq(window, 1 / sr) <= 8000
    padded = np.pad(audio.astype(np.float32), n_fft // 2)
    filters, hann = _mel_filters(sr, n_fft), np.hanning(n_fft + 1)[:-1]
    rms, spectrum = np.empty(frames), np.empty((frames, MELS))
    for i in range(frames):  # one at a time: a whole song's frames at once would take gigabytes
        power = np.abs(np.fft.rfft(heard[i * hop:i * hop + window])[low]) ** 2
        rms[i] = np.sqrt(max(0.0, 2 * power.sum() - power[0])) / window
        spectrum[i] = filters @ np.abs(np.fft.rfft(padded[i * hop:i * hop + n_fft] * hann)) ** 2

    loud = 20 * np.log10(rms + 1e-6)
    loud = np.clip((loud - (loud.max() - RANGE)) / RANGE * 99, 0, 99)
    db = 10 * np.log10(np.maximum(spectrum, 1e-10))
    db = np.maximum(db, db.max() - 80)
    rise = np.maximum(0, np.diff(db, axis=0)).mean(axis=1)
    change = np.concatenate(([0.0, 0.0], rise))[:frames]
    top = np.percentile(change, 99) or change.max() or 1.0
    change = np.clip(change / top * 99, 0, 99)
    return loud.astype(int).tolist(), change.astype(int).tolist()


def _rows(doc: dict, marked: set[int], loud: list[int], change: list[int]) -> list[str]:
    """The lines holding marked words, as the prompt lists them: one to a row."""
    rows, first = [], 0
    for line in doc["lines"]:
        words = list(enumerate(line["words"], first))
        first += len(words)
        if not marked & {i for i, _ in words}:
            continue
        start = words[0][1]["start"]
        # the margin is for quotients like 0.12 / 0.04, which fall just short of 3
        a = int(max(0, start - BEFORE) / STEP + 1e-6)
        b = int(min(words[-1][1]["start"] + AFTER, start + LONGEST) / STEP + 1e-6)
        row = {"words": [[i, w["text"], round(w["start"], 2)] + (["WRONG"] if i in marked else []) for i, w in words],
               "from": round(a * STEP, 2), "loud": loud[a:b], "change": change[a:b]}
        rows.append(json.dumps(row, separators=(",", ":"), ensure_ascii=False))
    return rows


def _answers(llm, rows: list[str], progress) -> dict[int, float]:
    """The start the model gives each word it answers about."""
    out = {}
    for k in range(0, len(rows), ROWS):
        data = review.extract_json(llm(PROMPT.format(lines="\n".join(rows[k:k + ROWS]))))
        progress()
        fixes = data.get("fixes")
        if not isinstance(fixes, list):
            raise review.ReviewError("the AI's answer has no list of fixes")
        for fix in fixes:
            try:
                i, start = fix
                if type(i) is int:
                    out[i] = round(float(start), 3)
            except (TypeError, ValueError):
                pass  # one that says nothing: its word stays marked
    return out


def _breaks(new: list[float], old: list[float], i: int, pauses: list, duration: float) -> bool:
    """Whether the word at `i` cannot start where `new` puts it: the rules of the AI timing review."""
    if not 0 <= new[i] < duration:  # also refuses nan
        return True
    if any(a + 0.1 < new[i] < b - 0.1 for a, b in pauses):
        return True
    return (i > 0 and new[i] <= new[i - 1] + 0.02) or (i + 1 < len(new) and new[i + 1] <= new[i] + 0.02)


def fix_marked(doc: dict, marked: list[int], vocals: np.ndarray, sr: int, llm,
               progress=lambda: None) -> tuple[dict, list[int]]:
    """A copy of `doc` with the words `marked` (counted through the song) started where the AI says, and those
    of them that stayed where they were.

    Only marked words move. A move that breaks the order of the words or lands in a pause is dropped. A moved
    word is pinned. `llm` takes a prompt and returns the answer, as `review.CommandLLM` does; `progress` is
    called after each answer. Raises `review.ReviewError` if there is no usable answer.
    """
    doc = copy.deepcopy(doc)
    words = timing.flat_words(doc["lines"])
    duration = doc["duration"]
    pauses = vad.pauses(vocals, sr)
    wanted = set(marked)
    answers = _answers(llm, _rows(doc, wanted, *curves(vocals, sr)), progress)
    old = [w["start"] for w in words]
    moves = {i: s for i, s in answers.items() if i in wanted and s != old[i]}
    while True:  # dropping a move can leave a neighbour's out of order: look again
        new = [moves.get(i, s) for i, s in enumerate(old)]
        bad = [i for i in moves if _breaks(new, old, i, pauses, duration)]
        if not bad:
            break
        for i in bad:
            del moves[i]
    for i, start in moves.items():
        words[i].update(start=start, checked=True, flags=[])
    timing.refill_ends(words, [i in moves for i in range(len(words))], pauses, duration)
    doc["review"] = timing.review_list(doc["lines"])
    return doc, sorted(wanted - set(moves))
