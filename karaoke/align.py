"""Word-level forced alignment of the supplied lyrics against the vocal stem.

AI part: Meta's MMS forced-alignment acoustic model (via torchaudio) turns the
vocal audio into per-frame letter probabilities.  Everything after that is
deterministic: the model hears the vocal track twice, the second time slowed
down (which catches letters the first listen misses), a CTC Viterbi pass finds the single best placement of the known
letters over the whole song, with pauses in the vocal track used as a soft
hint that nobody is singing there.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

import numpy as np

from . import vad
from .lyrics import Line, parenthesised

MODEL = "MMS_FA"  # the torchaudio bundle of that name
FRAME = vad.HOP  # 20 ms per emission frame
SR = 16000
CHUNK_S = 30.0  # emissions are computed in windows to bound memory on long songs
CONTEXT_S = 1.0
QUIET_PENALTY = 6.0  # log-prob penalty for emitting a letter inside a detected pause
SPLIT_GAP_S = 0.4  # a word's letters separated by a pause at least this long count as "split"
# Measured with scripts/benchmark.py, but for the price of leaving out: no song there has parentheses.
SLOW = 0.75  # the speed of the second listen, which also lowers it: better than 0.85
SLOW_WEIGHT = 0.4  # its share of the probabilities where it is listened to; 0.35 does about as well
# How long after a person marks a word's start the model hears its first letter, by the kind of that letter.
LATE_S = {"vowel": 0.055, "s": 0.055, "plosive": 0.01, "other": 0.01}
SKIP_PRICE = 5.0  # log-prob penalty for each letter of a parenthesised word left out as not sung
WAIT_COST = 0.02  # log-prob penalty for each frame of waiting inside a line, where singers seldom stop

# "I" is sung "ah-ee", and a short "i" is looked for in the wrong place: these are listened for with an "a" first.
I_WORDS = {"i", "i'm", "i'll", "i've", "i'd"}
# Words common in English lyrics and in few other languages: enough of them, and the lyrics are English.
ENGLISH_WORDS = {"the", "and", "you", "your", "my", "with", "that", "this", "what", "when", "don't", "it's",
                 "just", "never", "know", "they"}
ENGLISH_SHARE = 0.08  # of all words; English lyrics have about three times that

_model = None
_lock = threading.Lock()


class AlignmentError(RuntimeError):
    pass


def _load():
    global _model
    with _lock:
        if _model is None:
            import torchaudio

            bundle = getattr(torchaudio.pipelines, MODEL)
            model = bundle.get_model(with_star=False).eval()
            _model = (bundle, model, bundle.get_dict())
    return _model


def vocab() -> dict[str, int]:
    return _load()[2]


def emissions(audio: np.ndarray, sr: int, report=None) -> np.ndarray:
    """Log-probabilities (frames x vocab) at 50 frames/s for the whole track."""
    import torch
    import torchaudio

    _, model, _ = _load()
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    wav = torchaudio.functional.resample(torch.from_numpy(audio.astype(np.float32)), sr, SR)
    n_total = int(np.ceil(wav.shape[0] / SR / FRAME))
    out = None
    hop = int(CHUNK_S * SR)
    ctx = int(CONTEXT_S * SR)
    for s in range(0, wav.shape[0], hop):
        a, b = max(0, s - ctx), min(wav.shape[0], s + hop + ctx)
        with torch.inference_mode():
            em, _ = model(wav[a:b].unsqueeze(0))
        lp = torch.log_softmax(em[0], dim=-1).numpy()
        if out is None:
            out = np.full((n_total, lp.shape[1]), -1e4, dtype=np.float32)
            out[:, 0] = 0.0  # default to blank where nothing was computed
        step = (b - a) / SR / lp.shape[0]
        times = a / SR + (np.arange(lp.shape[0]) + 0.5) * step
        keep = (times >= s / SR) & (times < (s + hop) / SR)
        idx = np.clip((times[keep] / FRAME).astype(int), 0, n_total - 1)
        out[idx] = lp[keep]
        if report:
            report(min(1.0, (s + hop) / wav.shape[0]))
    return out


def _heard(vocals: np.ndarray, sr: int, report) -> np.ndarray:
    """What the model hears in the vocals, at their own speed and slowed, on the same frames."""
    share = 1 / (1 + 1 / SLOW)  # of the work: the slowed audio is longer
    voice = emissions(vocals, sr, report and (lambda f: report(f * share)))
    # read at a lower rate: longer and lower
    slow = emissions(vocals, round(sr * SLOW), report and (lambda f: report(share + f * (1 - share))))
    slow = slow[np.minimum(np.round(np.arange(len(voice)) / SLOW).astype(int), len(slow) - 1)]
    both = np.logaddexp(voice + np.log(1 - SLOW_WEIGHT), slow + np.log(SLOW_WEIGHT)).astype(np.float32)
    # The slowed listen only fills in: where a letter is heard at full speed, it has no say. It would give the
    # end of a long held vowel to the word after it.
    return np.where(voice.argmax(1, keepdims=True) == 0, both, voice)


def viterbi(logp: np.ndarray, tokens: list[int], blank: int = 0, wait: np.ndarray | None = None,
            skips: list[tuple[int, int, float]] = ()) -> np.ndarray:
    """CTC Viterbi alignment. Returns the token index (or -1 for blank) of every frame.

    `wait` is, for each token, the penalty for every frame spent on nothing just before it.
    `skips` are runs of tokens that may be left out, as (first, the one after the last, penalty), in order."""
    T = logp.shape[0]
    if not tokens:
        raise AlignmentError("nothing to align")
    states = np.full(2 * len(tokens) + 1, blank, dtype=np.int64)
    states[1::2] = tokens
    S = len(states)
    repeats = sum(1 for i in range(1, len(tokens)) if tokens[i] == tokens[i - 1])
    if T == 0 or T < len(tokens) + repeats - sum(b - a for a, b, _ in skips):
        raise AlignmentError(
            f"lyrics too long for the audio ({len(tokens)} letters in {T * FRAME:.1f}s of singing)"
        )
    cost = np.zeros(S, dtype=np.float32)
    if wait is not None:
        cost[:-1:2] = wait
    NEG = np.float32(-1e30)
    can_skip = np.zeros(S, dtype=bool)
    can_skip[2:] = (states[2:] != blank) & (states[2:] != states[:-2])
    dp = np.full(S, NEG, dtype=np.float32)
    dp[0] = logp[0, states[0]]
    dp[1] = logp[0, states[1]]
    bp = np.zeros((T, S), dtype=np.int8)
    jumped = np.zeros((T, len(skips)), dtype=np.int32)  # where each leaving out set off from
    into = {2 * b: j for j, (_, b, _) in enumerate(skips)}
    step = np.empty(S, dtype=np.float32)
    skip = np.empty(S, dtype=np.float32)
    for t in range(1, T):
        step[0] = NEG
        step[1:] = dp[:-1]
        skip[:2] = NEG
        skip[2:] = dp[:-2]
        skip[~can_skip] = NEG
        best = dp.copy()
        arg = np.zeros(S, dtype=np.int8)
        m = step > best
        best[m] = step[m]
        arg[m] = 1
        m = skip > best
        best[m] = skip[m]
        arg[m] = 2
        end = -1  # the last run's end: one that starts there may be left out along with it
        for j, (a, b, price) in enumerate(skips):
            score, source = dp[2 * a], 2 * a
            if a == end and carried > score:
                score, source = carried, origin
            carried, origin, end = score - price, source, b
            if carried > best[2 * b]:
                best[2 * b], arg[2 * b], jumped[t, j] = carried, 3, source
        dp = best + logp[t, states] - cost
        bp[t] = arg
    s = int(S - 1 if dp[S - 1] >= dp[S - 2] else S - 2)
    if dp[s] <= NEG / 2:
        raise AlignmentError("no valid alignment found")
    path = np.empty(T, dtype=np.int64)
    for t in range(T - 1, -1, -1):
        path[t] = s
        s = int(jumped[t, into[s]]) if bp[t, s] == 3 else s - int(bp[t, s])
    return np.where(path % 2 == 1, path // 2, -1)


@dataclass
class TimedWord:
    text: str
    start: float
    end: float
    confidence: float | None  # mean letter posterior along the path, 0..1 (None if not alignable)
    flags: list[str] = field(default_factory=list)  # reasons a person (or the reviewer) should check it


def _split_fix(first, last, t0, t1, pause_list, letters):
    """A sung word does not straddle a clear pause. When the aligner put some of a
    word's letters before a pause and the rest after it, keep the larger group
    (apostrophes do not count; a tie goes to the group after the pause, since
    phrases start after breaths). Returns (start_frame, end_frame_exclusive,
    start_moved): only a moved start is worth a review, a trimmed end just
    shortens the highlight."""
    start, end = int(first[t0]), int(last[t1 - 1]) + 1
    best = None
    for k in range(t0, t1 - 1):
        g0, g1 = (last[k] + 1) * FRAME, first[k + 1] * FRAME
        if g1 - g0 < SPLIT_GAP_S:
            continue
        hit = [b for a, b in pause_list or () if min(b, g1) - max(a, g0) >= SPLIT_GAP_S * 0.75]
        if not hit:
            continue
        if best is None or (g1 - g0) > best[1]:
            best = (k, g1 - g0, max(hit))
    if best is None:
        return start, end, False
    k, _, pause_end = best
    before = sum(1 for c in letters[: k + 1 - t0] if c != "'")
    after = sum(1 for c in letters[k + 1 - t0 :] if c != "'")
    if after >= before:
        # the stray letters were sung just after the breath: start where the pause ends
        f = int(first[k + 1])
        if f * FRAME - pause_end < 0.6:
            f = min(f, int(np.ceil(pause_end / FRAME)))
        return f, end, True
    return start, int(last[k]) + 1, False


def _listened_for(lines: list[Line]) -> list[str]:
    """The letters to look for, word by word through the song. The words shown stay as typed."""
    words = [w.tokens for ln in lines for w in ln.words]
    if sum(w in ENGLISH_WORDS for w in words) < ENGLISH_SHARE * len(words):
        return words
    return ["a" + w if w in I_WORDS else w for w in words]


def _lateness(letters: list[str]) -> float:
    first = next(c for c in letters if c != "'")
    return LATE_S["vowel" if first in "aeiou" else "s" if first in "sz" else
                  "plosive" if first in "pbtdkgcqj" else "other"]


def align(vocals: np.ndarray, sr: int, lines: list[Line], pause_list=None,
          report=None, pins: dict[int, float] | None = None) -> list[list[TimedWord]]:
    """Time every word of every line over the whole song.

    `pins` are starts to keep, by the word's place in the song. They cut the song into stretches: each
    stretch's words are aligned against its audio only, and the pinned word that opens it starts at its pin.
    With none, the whole song is one pass.

    `report` is called with the fraction done after each chunk the model hears."""
    voc = vocab()
    logp = _heard(vocals, sr, report)
    raw = logp
    if pause_list:
        mask = vad.quiet_mask(logp.shape[0], pause_list)
        logp = logp.copy()
        logp[mask, 1:] -= QUIET_PENALTY

    tokens: list[int] = []
    wait: list[float] = []  # per token: what waiting just before it costs
    spans = []  # per word: (line, word, token_start, token_end)
    letters_of = _listened_for(lines)
    for li, ln in enumerate(lines):
        line_start = len(tokens)
        for wi, w in enumerate(ln.words):
            t0 = len(tokens)
            tokens += [voc[c] for c in letters_of[len(spans)] if c in voc]
            wait += [WAIT_COST] * (len(tokens) - t0)
            spans.append((li, wi, t0, len(tokens)))
        if len(tokens) > line_start:
            wait[line_start] = 0.0  # before a line, the singer may wait as long as they like
    if not tokens:
        raise AlignmentError("nothing to align")
    pins = pins or {}
    skips = []  # runs of tokens that may be left out, with what that costs
    for a, b in parenthesised(lines):  # what a person has pinned is sung: the words on each side of it go apart
        inside = sorted(i for i in pins if a <= i < b)
        for x, y in zip([a, *(i + 1 for i in inside)], [*inside, b]):
            if x < y and (t1 := spans[y - 1][3]) > (t0 := spans[x][2]):
                skips.append((t0, t1, SKIP_PRICE * (t1 - t0)))
    opening = sorted({0, *pins})  # the first word of each stretch
    stretches = list(zip(opening, opening[1:] + [len(spans)]))

    # first/last frame of each token and its posterior along the path
    n = len(tokens)
    first = np.full(n, -1)
    last = np.full(n, -1)
    post_sum = np.zeros(n)
    post_cnt = np.zeros(n)
    placed = []  # per stretch: whether its tokens were placed
    for a, b in stretches:
        t0, t1 = spans[a][2], spans[b - 1][3]
        # nothing to place around a pinned word that stands alone, however close the next pin is
        placed.append(t1 > t0 and not (a in pins and b == a + 1))
        if not placed[-1]:
            continue
        lo = _frame(pins[a], np.ceil) if a in pins else 0
        hi = min(_frame(pins[b], np.floor) if b in pins else len(logp), len(logp))
        try:
            frame_tok = viterbi(logp[lo:max(lo, hi)], tokens[t0:t1], wait=wait[t0:t1],
                                skips=[(x - t0, y - t0, price) for x, y, price in skips if t0 <= x < t1])
        except AlignmentError:
            if not pins:
                raise
            raise AlignmentError(_no_room(lines, spans, pins, a, b)) from None
        for t, k in enumerate(frame_tok, lo):
            if k < 0:
                continue
            k += t0
            if first[k] < 0:
                first[k] = t
            last[k] = t
            post_sum[k] += float(np.exp(raw[t, tokens[k]]))
            post_cnt[k] += 1

    out: list[list[TimedWord]] = [[] for _ in lines]
    prev_start = prev_end = 0.0
    for (a, b), is_placed in zip(stretches, placed):
        pending = []  # words that take no time, waiting for the next aligned word: (line, text, why)
        if a in pins:
            prev_start = prev_end = pins[a]
        for i in range(a, b):
            li, wi, t0, t1 = spans[i]
            text = lines[li].words[wi].text
            pin = pins.get(i)
            unheard = is_placed and t1 > t0 and first[t0] < 0  # the alignment left it out
            if t1 == t0 or not is_placed or unheard:
                if pin is None:
                    pending.append((li, text, "not_heard" if unheard else "not_alignable"))
                else:
                    out[li].append(TimedWord(text, round(pin, 3), round(pin, 3), None))
                continue
            letters = [c for c in letters_of[i] if c in voc]
            f0, f1, split = _split_fix(first, last, t0, t1, pause_list, letters)
            late = _lateness(letters)
            if pin is None:
                # moved by its own amount, a start must still not pass the word before, or the next pin
                start = min(max(prev_start, f0 * FRAME - late), pins.get(b, f1 * FRAME))
                end = max(start, f1 * FRAME - late)
            else:
                start, end, split = pin, max(f1 * FRAME - late, pin), False
            prev_start = start
            conf = float(post_sum[t0:t1].sum() / max(1.0, post_cnt[t0:t1].sum()))
            for pli, ptext, why in pending:
                at = round(min(prev_end, start), 3)
                out[pli].append(TimedWord(ptext, at, at, None, [why]))
            pending = []
            out[li].append(TimedWord(text, round(start, 3), round(end, 3), round(conf, 3),
                                     ["split_across_pause"] if split else []))
            prev_end = end
        for pli, ptext, why in pending:
            out[pli].append(TimedWord(ptext, round(prev_end, 3), round(prev_end, 3), None, [why]))
    return out


def _no_room(lines, spans, pins, a, b) -> str:
    """Why a stretch, from word `a` up to word `b`, could not be aligned, by the pinned words around it."""
    def name(i):
        li, wi = spans[i][:2]
        return f"“{lines[li].words[wi].text}” ({pins[i]:.2f} s)"

    if a not in pins:
        where = f"before {name(b)}"
    elif b not in pins:
        where = f"after {name(a)}"
    else:
        where = f"between {name(a)} and {name(b)}"
    return f"the words do not fit {where}: move or unpin a pinned word there"


def _frame(seconds: float, rounding) -> int:
    """The frame at a time, rounded `rounding` way unless it is on one."""
    return int(rounding(round(seconds / FRAME, 6)))
