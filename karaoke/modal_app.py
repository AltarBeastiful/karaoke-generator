"""The functions that separate and run the second aligners on a GPU at Modal, with the code the server uses.

Publish it with `modal deploy -m karaoke.modal_app` (deploy/deploy.sh does). Only Modal and that
command import this file: the app calls the published function by name (see `remote`).
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import modal

from .models import ROFORMER_FILES
from .remote import ALIGNERS, APP, FUNCTION

MODELS = "/models"
GPU = "T4"  # the cheapest

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "build-essential")  # diffq, which audio-separator needs, has to be compiled
    .pip_install("torch==2.11.0", "torchvision==0.26.0", "audio-separator[gpu]==0.49.1", "audioread",
                 "numpy", "soundfile")
    .env({"AUDIO_SEPARATOR_MODEL_DIR": MODELS})
    # the models are part of the image, so a call downloads nothing; fetched by command line,
    # so that a change to this package does not fetch them again
    .run_commands(f"mkdir -p {MODELS}", *(f"audio-separator --model_filename {file} --model_file_dir {MODELS}"
                                          " --download_model_only" for file in ROFORMER_FILES))
    .add_local_python_source("karaoke")
)
app = modal.App(APP, image=image)

# Each second aligner needs its own PyTorch: an image of its own, at the versions that were measured.
# The weights are part of it, so a call downloads nothing. Both are for non-commercial use only.
_HUB = "HF_HUB_DISABLE_TELEMETRY=1 hf download"
echora_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git", "curl", "espeak-ng", "libsndfile1", "build-essential")
    .run_commands(
        "git clone https://github.com/hcx-labs/echora-kara /opt/echora-kara",
        "cd /opt/echora-kara && git checkout 36924a8",
        "cd /opt/echora-kara && pip install -e '.[fusion]' transformers==5.16.1",
        "cd /opt/echora-kara && sh scripts/fetch_resources.sh",
        f"{_HUB} hcxlabs/echora-kara-700m-muq --revision 7c0cda150c8be886ed5ff2f903460f112cf4c7a2"
        " --local-dir /models/echora",
        f"{_HUB} OpenMuQ/MuQ-large-msd-iter --revision 0562a57814f6f8bbd9fdea0a25921a2fce1a841a --local-dir /models/muq")
    .env({"ECHORA_MODEL": "/models/echora", "ECHORA_MUQ_MODEL": "/models/muq",
          "ECHORA_KARA_LID_MODEL": "/opt/echora-kara/resources/lid.176.ftz"})
    .add_local_python_source("karaoke")
)
hypersync_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("git", "ffmpeg", "libsndfile1")
    .pip_install("torch==2.8.0", "torchaudio==2.8.0", "transformers==4.57.6", "huggingface-hub==0.36.2",
                 "qwen-asr==0.0.6", "librosa==1.0.1", "numba==0.68.1", "safetensors==0.8.0", "soundfile==0.14.0")
    .run_commands(
        "git clone https://github.com/HyperAGILab/HyperSync /opt/HyperSync",
        "cd /opt/HyperSync && git checkout 36edbe2 && pip install . torch==2.8.0 torchaudio==2.8.0 transformers==4.57.6",
        "hf download HyperAGI/HyperSync-420M --revision b2e501d5fd2ca4e0987a65d12f9951dfa946e3d2"
        " --local-dir /models/hypersync")
    .env({"HYPERSYNC_MODEL": "/models/hypersync"})
    .add_local_python_source("karaoke")
)


def _align(script: str, audio: bytes, lines: list[str]) -> dict:
    """Run one of `aligners` as the server runs a command of its own: see `hypersync`."""
    from . import aligners

    with tempfile.TemporaryDirectory() as tmp:
        song = Path(tmp) / "vocals.flac"
        song.write_bytes(audio)
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(aligners.__file__), script)],
                           input=json.dumps({"audio": str(song), "lines": lines}), capture_output=True, text=True)
    print(r.stderr, file=sys.stderr)
    if r.returncode != 0:
        raise RuntimeError(f"exit status {r.returncode}: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


@app.function(name=ALIGNERS["echora"], image=echora_image, gpu=GPU, timeout=900, retries=0, scaledown_window=10)
def align_echora(audio: bytes, lines: list[str]) -> dict:
    """FLAC of the vocals and the lyrics in; the words' times as Echora hears them out."""
    return _align("echora_align.py", audio, lines)


@app.function(name=ALIGNERS["hypersync"], image=hypersync_image, gpu=GPU, timeout=900, retries=0, scaledown_window=10)
def align_hypersync(audio: bytes, lines: list[str]) -> dict:
    """The same, as HyperSync hears them."""
    return _align("hypersync_align.py", audio, lines)


def _writer(board: str):
    """Writes the fraction done on the Dict `board`, for the server to show."""
    written = modal.Dict.from_id(board)

    def report(done: float) -> None:
        try:
            written["done"] = done
        except Exception as e:  # never worth losing the separation for
            print(f"could not report progress: {e}")

    return report


@app.function(name=FUNCTION, gpu=GPU, timeout=1800, retries=0, scaledown_window=10)
def run(audio: bytes, model: str, board: str | None = None) -> dict:
    """FLAC of the song in; FLAC of the vocals and of the instrumental out.

    `board` names a modal.Dict to write the fraction done to, as it goes."""
    import soundfile as sf

    from . import separate

    started = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        song = Path(tmp) / "song.wav"
        samples, sr = sf.read(io.BytesIO(audio), dtype="int16", always_2d=True)
        sf.write(song, samples, sr, subtype="PCM_16")
        vocals, instrumental, rate = separate.run_model(song, model, board and _writer(board))
    if model != separate.SPLIT:  # what is left of the vocals is told by their lead: turned down, it would not be
        vocals, instrumental = separate.rescaled(vocals, instrumental)  # FLAC would clip it
    out = {}
    for name, track in (("vocals", vocals), ("instrumental", instrumental)):
        packed = io.BytesIO()
        sf.write(packed, track, rate, format="FLAC", subtype="PCM_24")
        out[name] = packed.getvalue()
    out["seconds"] = round(time.monotonic() - started, 1)
    return out
