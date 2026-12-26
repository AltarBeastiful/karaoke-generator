"""Vocal / instrumental separation (the first of the two AI steps), with Demucs or a RoFormer model.

A separator takes a decoded song and a model's short name and gives the two tracks:

    separator(song_wav, model, report=None) -> Separated, or the first three of its fields

with the tracks as (frames, channels) arrays. While it works it calls `cancel.check()`, or `report`
with the fraction done where it knows one, either of which may raise to stop it. `run_model` is the
one that runs the models here.

Stems are cached by model and a hash of the decoded audio, so re-rendering or re-timing a
song never runs a model again.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Callable, NamedTuple, TypedDict

import numpy as np
import soundfile as sf

from . import cancel
from .models import DEMUCS_MODEL, EVERY_MODEL, MODELS, RETIRED, SPLIT, current, roformer_dir

DEFAULT = "htdemucs"
ORIGIN = "origin.json"  # in a cache entry: where its tracks were made


class Origin(TypedDict, total=False):
    where: str  # "server" or "modal"
    fallback: str  # why not on Modal, when that was tried (see `remote`)


class Separated(NamedTuple):
    vocals: np.ndarray
    instrumental: np.ndarray
    rate: int
    origin: Origin = {"where": "server"}


Separator = Callable[..., "Separated | tuple[np.ndarray, np.ndarray, int]"]

_model = None
_lock = threading.Lock()


def _load():
    global _model
    with _lock:
        if _model is None:
            import torch
            from demucs.pretrained import get_model

            m = get_model(DEMUCS_MODEL).eval()
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            _model = (m.to(dev), dev)
    return _model


def audio_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:32]


def model_name(model: str) -> str:
    """What a karaoke's details call the model."""
    return RETIRED[model][0] if model in RETIRED else EVERY_MODEL[model].name


def cache_key(song_wav: Path, model: str = DEFAULT) -> str:
    """The name of the cache entry for this decoded song, separated by this model."""
    # Demucs entries go by the model it runs, which the environment can change
    return f"{model if MODELS[model].roformer else DEMUCS_MODEL}-{audio_hash(song_wav)}"


def model_of_key(key: str) -> str:
    """The short name of the model that made the cache entry of this name."""
    prefix = current(key.rsplit("-", 1)[0])
    return prefix if prefix in MODELS and MODELS[prefix].roformer else DEFAULT


def is_cached(entry: Path) -> bool:
    return (entry / "instrumental.wav").exists() and (entry / "vocals.wav").exists()


def origin(entry: Path) -> Origin:
    """Where the entry's tracks were made; nothing for an entry from before that was noted."""
    try:
        return json.loads((entry / ORIGIN).read_text())
    except (FileNotFoundError, ValueError):
        return {}


def done_fraction(event: dict, length: int) -> float:
    """How much of the song is separated, from what Demucs tells its callback before a segment."""
    within = min(1.0, event["segment_offset"] / length)
    return (event["model_idx_in_bag"] + within) / event["models"]  # some models are several in turn


def rescaled(vocals: np.ndarray, instrumental: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Both turned down together if either would clip, as demucs' default "rescale" clip mode does."""
    peak = max(np.abs(vocals).max(), np.abs(instrumental).max())
    if peak > 0.99:
        return vocals * (0.99 / peak), instrumental * (0.99 / peak)
    return vocals, instrumental


def separate(song_wav: Path, cache_dir: Path, model: str = DEFAULT, report=None,
             separator: Separator | None = None) -> tuple[Path, Path]:
    """Return (instrumental.wav, vocals.wav), from the cache when possible."""
    key = cache_key(song_wav, model)
    d = cache_dir / key
    inst, voc = d / "instrumental.wav", d / "vocals.wav"
    if is_cached(d):
        os.utime(d)  # in use again: the clean-up goes by this until the karaoke links the files
        return inst, voc

    made = Separated(*(separator or run_model)(song_wav, model, report))
    vocals, instrumental = rescaled(made.vocals, made.instrumental)
    sr = made.rate

    tmp = cache_dir / f".{key}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        sf.write(tmp / "instrumental.wav", instrumental, sr, subtype="PCM_16")
        sf.write(tmp / "vocals.wav", vocals, sr, subtype="PCM_16")
        (tmp / ORIGIN).write_text(json.dumps(made.origin))
        if not d.exists():
            tmp.rename(d)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return inst, voc


def split(vocals_wav: Path, folder: Path, report=None, separator: Separator | None = None) -> Origin:
    """Write lead.wav and backing.wav in `folder`: the lead vocals the karaoke model finds in the vocals, and
    the vocals without them, so that the two together are the vocals again. Returns where they were made."""
    vocals, rate = sf.read(vocals_wav, dtype="float32", always_2d=True)
    made = Separated(*(separator or run_model)(vocals_wav, SPLIT, report))
    lead = np.zeros_like(vocals)
    n = min(len(lead), len(made.vocals))
    lead[:n] = made.vocals[:n]
    for name, track in (("lead.wav", lead), ("backing.wav", vocals - lead)):
        tmp = folder / f".{name}.tmp"
        try:
            sf.write(tmp, np.clip(track, -1.0, 1.0), rate, subtype="PCM_16", format="WAV")
            tmp.replace(folder / name)
        finally:
            tmp.unlink(missing_ok=True)
    return made.origin


# ------------------------------------------------------------------ the models
def run_model(song_wav: Path, model: str, report=None) -> tuple[np.ndarray, np.ndarray, int]:
    """The separator that runs the models on this computer."""
    return (_roformer if EVERY_MODEL[model].roformer else _demucs)(song_wav, model, report)


def _demucs(song_wav: Path, _model_name: str, report=None) -> tuple[np.ndarray, np.ndarray, int]:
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
    return vocals.T, (out.sum(axis=0) - vocals).T, sr


def _audio_separator():
    """An audio-separator instance that keeps its models where the image was built with them."""
    from audio_separator.separator import Separator as AudioSeparator

    models = roformer_dir()
    models.mkdir(parents=True, exist_ok=True)
    return AudioSeparator(model_file_dir=str(models), output_dir=tempfile.gettempdir())


def chunk_counter(network, report=None):
    """What to call before each chunk: it stops a cancelled job, and reports how many chunks are done.

    audio-separator lists the chunks' starts before it runs them, so their number is read from that."""
    chunks, done = [], itertools.count()
    listing = getattr(network, "_roformer_chunk_starts", None)
    if listing:
        def listed(*args, **kwargs):
            chunks[:] = listing(*args, **kwargs)
            return list(chunks)

        network._roformer_chunk_starts = listed

    def before(*_) -> None:
        cancel.check()
        k = next(done)
        if report and chunks:
            report(min(1.0, k / len(chunks)))

    return before


def _roformer(song_wav: Path, model: str, report=None) -> tuple[np.ndarray, np.ndarray, int]:
    """audio-separator with its default settings. `report` is told the fraction of the chunks done.

    The model is loaded for each song and let go after, to give its gigabytes back."""
    audio, sr = sf.read(song_wav, dtype="float32", always_2d=True)
    engine = _audio_separator()
    try:
        engine.load_model(EVERY_MODEL[model].file)
    except SystemExit as e:  # how it gives up on a damaged model file: it would end the queue's thread
        raise RuntimeError(f"could not load the {model_name(model)} model") from e
    cancel.check()
    # the network runs once per chunk of the song: the place to stop between them, and to count them
    hook = engine.model_instance.model_run.register_forward_pre_hook(chunk_counter(engine.model_instance, report))
    try:
        stems = {name.lower(): track for name, track in engine.separate_numpy(audio, sr).items()}
    finally:
        hook.remove()
    vocals = stems.pop("vocals")
    (instrumental,) = stems.values()  # called "other" by Kim and Resurrection
    return vocals, instrumental, engine.sample_rate
