"""Vocal / instrumental separation (the first of the two AI steps), with Demucs or a RoFormer model.

A separator takes a decoded song and a model's short name and gives the two tracks:

    separator(song_wav, model, report=None) -> (vocals, instrumental, sample rate)

with the tracks as (frames, channels) arrays. While it works it calls `cancel.check()`, or `report`
with the fraction done where it knows one, either of which may raise to stop it. `run_model` is the
one that runs the models here.

Stems are cached by model and a hash of the decoded audio, so re-rendering or re-timing a
song never runs a model again.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Callable

import numpy as np
import soundfile as sf

from . import cancel

DEFAULT = "htdemucs"
DEMUCS_MODEL = os.environ.get("KARAOKE_DEMUCS_MODEL", DEFAULT)  # which Demucs the default choice runs
# short name: (file that audio-separator knows it by, name in a karaoke's details)
ROFORMERS = {
    "kim": ("vocals_mel_band_roformer.ckpt", "Kim Mel-Band RoFormer"),
    "duality": ("melband_roformer_instvox_duality_v2.ckpt", "InstVoc Duality v2"),
}
MODELS = (DEFAULT, *ROFORMERS)

Separator = Callable[..., "tuple[np.ndarray, np.ndarray, int]"]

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
    return ROFORMERS[model][1] if model in ROFORMERS else DEMUCS_MODEL


def cache_key(song_wav: Path, model: str = DEFAULT) -> str:
    """The name of the cache entry for this decoded song, separated by this model."""
    return f"{model if model in ROFORMERS else DEMUCS_MODEL}-{audio_hash(song_wav)}"


def is_cached(entry: Path) -> bool:
    return (entry / "instrumental.wav").exists() and (entry / "vocals.wav").exists()


def done_fraction(event: dict, length: int) -> float:
    """How much of the song is separated, from what Demucs tells its callback before a segment."""
    within = min(1.0, event["segment_offset"] / length)
    return (event["model_idx_in_bag"] + within) / event["models"]  # some models are several in turn


def separate(song_wav: Path, cache_dir: Path, model: str = DEFAULT, report=None,
             separator: Separator | None = None) -> tuple[Path, Path]:
    """Return (instrumental.wav, vocals.wav), from the cache when possible."""
    key = cache_key(song_wav, model)
    d = cache_dir / key
    inst, voc = d / "instrumental.wav", d / "vocals.wav"
    if is_cached(d):
        os.utime(d)  # in use again: the clean-up goes by this until the karaoke links the files
        return inst, voc

    vocals, instrumental, sr = (separator or run_model)(song_wav, model, report)
    peak = max(np.abs(vocals).max(), np.abs(instrumental).max())
    if peak > 0.99:  # same as demucs' default "rescale" clip mode
        vocals, instrumental = vocals * (0.99 / peak), instrumental * (0.99 / peak)

    tmp = cache_dir / f".{key}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        sf.write(tmp / "instrumental.wav", instrumental, sr, subtype="PCM_16")
        sf.write(tmp / "vocals.wav", vocals, sr, subtype="PCM_16")
        if not d.exists():
            tmp.rename(d)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return inst, voc


# ------------------------------------------------------------------ the models
def run_model(song_wav: Path, model: str, report=None) -> tuple[np.ndarray, np.ndarray, int]:
    """The separator that runs the models on this computer."""
    return (_roformer if model in ROFORMERS else _demucs)(song_wav, model, report)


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

    models = Path(os.environ.get("AUDIO_SEPARATOR_MODEL_DIR") or Path.home() / ".cache" / "audio-separator")
    models.mkdir(parents=True, exist_ok=True)
    return AudioSeparator(model_file_dir=str(models), output_dir=tempfile.gettempdir())


def _roformer(song_wav: Path, model: str, report=None) -> tuple[np.ndarray, np.ndarray, int]:
    """audio-separator with its default settings. It gives no progress, so none is reported.

    The model is loaded for each song and let go after, to give its gigabytes back."""
    audio, sr = sf.read(song_wav, dtype="float32", always_2d=True)
    engine = _audio_separator()
    try:
        engine.load_model(ROFORMERS[model][0])
    except SystemExit as e:  # how it gives up on a damaged model file: it would end the queue's thread
        raise RuntimeError(f"could not load the {model_name(model)} model") from e
    cancel.check()
    # the network runs once per chunk of the song: the place to stop between them
    hook = engine.model_instance.model_run.register_forward_pre_hook(lambda *_: cancel.check())
    try:
        stems = {name.lower(): track for name, track in engine.separate_numpy(audio, sr).items()}
    finally:
        hook.remove()
    vocals = stems.pop("vocals")
    (instrumental,) = stems.values()  # called "other" by Kim, "Instrumental" by Duality
    return vocals, instrumental, engine.sample_rate


def preload() -> None:
    """Fetch every model, so that no karaoke has to."""
    _load()
    engine = _audio_separator()
    for file, _ in ROFORMERS.values():
        engine.download_model_and_data(file)
    # running a model imports it, downloading one does not: one that does not match torch must fail
    # now, not in the first karaoke
    import torchvision  # noqa: F401
