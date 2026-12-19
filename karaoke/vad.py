"""Energy-based detection of pauses in the isolated vocal track.

Plain signal processing (no model): the Demucs vocal stem is close to silent
wherever nobody sings, so a level threshold finds the gaps between phrases.
"""
from __future__ import annotations

import numpy as np

HOP = 0.02  # seconds, same frame rate as the alignment model


def levels_db(audio: np.ndarray, sr: int, hop: float = HOP, window: float = 0.04) -> np.ndarray:
    """Peak-ish level per hop in dBFS (max of short RMS windows)."""
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    h = int(round(hop * sr))
    w = max(h, int(round(window * sr)))
    n = max(1, int(np.ceil(len(audio) / h)))
    pad = np.pad(audio.astype(np.float64), (0, n * h + w - len(audio)))
    sq = np.concatenate(([0.0], np.cumsum(pad * pad)))
    starts = np.arange(n) * h
    rms = np.sqrt((sq[starts + w] - sq[starts]) / w)
    return 20 * np.log10(np.maximum(rms, 1e-9))


def threshold_db(levels: np.ndarray) -> float:
    """Adaptive threshold: well below the loud parts of the vocal, within sane bounds."""
    loud = float(np.percentile(levels, 95))
    return float(np.clip(loud - 30.0, -50.0, -32.0))


def pauses(audio: np.ndarray, sr: int, min_dur: float = 0.25, thr: float | None = None) -> list[tuple[float, float]]:
    """Return (start, end) of every stretch quieter than the threshold for at least min_dur seconds."""
    lv = levels_db(audio, sr)
    t = threshold_db(lv) if thr is None else thr
    quiet = lv < t
    out: list[tuple[float, float]] = []
    i, n = 0, len(quiet)
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * HOP >= min_dur:
                out.append((round(i * HOP, 3), round(min(j * HOP, len(audio) / sr), 3)))
            i = j
        else:
            i += 1
    return out


def quiet_mask(n_frames: int, pause_list: list[tuple[float, float]], margin: float = 0.06) -> np.ndarray:
    """Boolean per alignment frame: True well inside a pause (a margin is left at both edges)."""
    m = np.zeros(n_frames, dtype=bool)
    for a, b in pause_list:
        i0 = int(np.ceil((a + margin) / HOP))
        i1 = int(np.floor((b - margin) / HOP))
        if i1 > i0:
            m[max(0, i0) : min(n_frames, i1)] = True
    return m
