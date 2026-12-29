"""The separation model files, and fetching every model ahead of time.

The Dockerfile runs this file by itself, before it copies the rest of the package, so that a
change to the code does not download the models again: keep it free of imports from `karaoke`.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

DEMUCS_MODEL = os.environ.get("KARAOKE_DEMUCS_MODEL", "htdemucs")  # which Demucs the default choice runs


class Model(NamedTuple):
    """One choice of separation model."""

    name: str  # in a karaoke's details
    file: str | None = None  # what audio-separator knows a RoFormer model by; None is Demucs

    @property
    def roformer(self) -> bool:
        """One of the better, much slower models, rather than Demucs."""
        return self.file is not None


MODELS = {  # by short name
    "htdemucs": Model(DEMUCS_MODEL),
    "kim": Model("Kim Mel-Band RoFormer", "vocals_mel_band_roformer.ckpt"),
    "resurrection": Model("BS-RoFormer Instrumental Resurrection",
                          "bs_roformer_instrumental_resurrection_unwa.ckpt"),
}
# By the model that makes the tracks, the one on whose vocals the words are timed, where that is another. With
# the AI review, on the hand-timed songs, Resurrection's vocals left 108 starts more than 1 s off in English
# and 37 in French, Kim's 48 and 23.
TIMED_ON = {"resurrection": "kim"}

# no longer offered, but still what made the tracks of older karaoke: what each was called, and what
# separates those now
RETIRED = {"duality": ("InstVoc Duality v2", "resurrection")}


def current(model: str) -> str:
    """The model to separate with for `model`: itself, or what took its place."""
    return RETIRED[model][1] if model in RETIRED else model


# the karaoke model, which tells the lead vocals from the backing: run on the vocals, never chosen for a karaoke
SPLIT = "split"
EVERY_MODEL = {**MODELS, SPLIT: Model("BS-RoFormer Karaoke (frazer & becruily)", "bs_roformer_karaoke_frazer_becruily.ckpt")}
ROFORMER_FILES = tuple(m.file for m in EVERY_MODEL.values() if m.roformer)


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
    for file in ROFORMER_FILES:
        engine.download_model_and_data(file)


if __name__ == "__main__":
    fetch()
