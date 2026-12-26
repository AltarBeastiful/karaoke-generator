"""The function that separates on a GPU at Modal, with the code the server uses.

Publish it with `modal deploy -m karaoke.modal_app` (deploy/deploy.sh does). Only Modal and that
command import this file: the app calls the published function by name (see `remote`).
"""
from __future__ import annotations

import io
import tempfile
import time
from pathlib import Path

import modal

from .models import ROFORMER_FILES
from .remote import APP, FUNCTION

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
