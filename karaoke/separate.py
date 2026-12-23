"""Vocal / instrumental separation with Demucs (the first of the two AI models).

Stems are cached by a hash of the decoded audio, so re-rendering or re-timing a
song never runs the model again.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import threading
from pathlib import Path

import numpy as np
import soundfile as sf

MODEL = os.environ.get("KARAOKE_DEMUCS_MODEL", "htdemucs")
_model = None
_lock = threading.Lock()


def _load():
    global _model
    with _lock:
        if _model is None:
            import torch
            from demucs.pretrained import get_model

            m = get_model(MODEL).eval()
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            _model = (m.to(dev), dev)
    return _model


def audio_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:32]


def cache_key(song_wav: Path) -> str:
    """The name of the cache entry for this decoded song."""
    return f"{MODEL}-{audio_hash(song_wav)}"


def is_cached(entry: Path) -> bool:
    return (entry / "instrumental.wav").exists() and (entry / "vocals.wav").exists()


def done_fraction(event: dict, length: int) -> float:
    """How much of the song is separated, from what Demucs tells its callback before a segment."""
    within = min(1.0, event["segment_offset"] / length)
    return (event["model_idx_in_bag"] + within) / event["models"]  # some models are several in turn


def separate(song_wav: Path, cache_dir: Path, report=None) -> tuple[Path, Path]:
    """Return (instrumental.wav, vocals.wav), from the cache when possible.

    `report` is called with the fraction done before each segment, and may raise to stop."""
    key = cache_key(song_wav)
    d = cache_dir / key
    inst, voc = d / "instrumental.wav", d / "vocals.wav"
    if is_cached(d):
        os.utime(d)  # in use again: the clean-up goes by this until the karaoke links the files
        return inst, voc

    import torch
    from demucs.apply import apply_model

    model, dev = _load()
    audio, sr = sf.read(song_wav, dtype="float32", always_2d=True)
    if sr != model.samplerate:
        raise RuntimeError(f"expected {model.samplerate} Hz audio, got {sr}")
    wav = torch.from_numpy(audio.T.copy())
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8

    def segment(event: dict) -> None:
        if report and event["state"] == "start":
            report(done_fraction(event, wav.shape[-1]))

    with torch.inference_mode():
        out = apply_model(model, ((wav - mean) / std)[None].to(dev), split=True, overlap=0.25, progress=False,
                          callback=segment)[0]
    out = (out * std + mean).cpu().numpy()
    vi = model.sources.index("vocals")
    vocals = out[vi]
    instrumental = out.sum(axis=0) - vocals
    peak = max(np.abs(vocals).max(), np.abs(instrumental).max())
    if peak > 0.99:  # same as demucs' default "rescale" clip mode
        vocals, instrumental = vocals * (0.99 / peak), instrumental * (0.99 / peak)

    tmp = cache_dir / f".{key}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    sf.write(tmp / "instrumental.wav", instrumental.T, sr, subtype="PCM_16")
    sf.write(tmp / "vocals.wav", vocals.T, sr, subtype="PCM_16")
    if d.exists():
        shutil.rmtree(tmp)
    else:
        tmp.rename(d)
    return inst, voc


def preload() -> None:
    _load()
