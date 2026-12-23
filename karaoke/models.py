"""The separation model files, and fetching every model ahead of time.

The Dockerfile runs this file by itself, before it copies the rest of the package, so that a
change to the code does not download the models again: keep it free of imports from `karaoke`.
"""
from __future__ import annotations

import os
from pathlib import Path

DEMUCS_MODEL = os.environ.get("KARAOKE_DEMUCS_MODEL", "htdemucs")  # which Demucs the default choice runs
# short name: (file that audio-separator knows it by, name in a karaoke's details)
ROFORMERS = {
    "kim": ("vocals_mel_band_roformer.ckpt", "Kim Mel-Band RoFormer"),
    "duality": ("melband_roformer_instvox_duality_v2.ckpt", "InstVoc Duality v2"),
}


def roformer_dir() -> Path:
    return Path(os.environ.get("AUDIO_SEPARATOR_MODEL_DIR") or Path.home() / ".cache" / "audio-separator")


def fetch() -> None:
    """Fetch every model, so that no karaoke has to."""
    from audio_separator.separator import Separator
    from demucs.pretrained import get_model
    from torchaudio.pipelines import MMS_FA

    # running a model imports it, downloading one does not: one that does not match torch must fail
    # now, not in the first karaoke
    import torchvision  # noqa: F401

    get_model(DEMUCS_MODEL)
    MMS_FA.get_model()  # the alignment model
    roformer_dir().mkdir(parents=True, exist_ok=True)
    engine = Separator(model_file_dir=str(roformer_dir()))
    for file, _ in ROFORMERS.values():
        engine.download_model_and_data(file)


if __name__ == "__main__":
    fetch()
