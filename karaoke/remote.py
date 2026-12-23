"""Running Kim and Duality on Modal, when it is set up.

`OnModal` is a separator (see `separate`) that sends the song to the deployed function and, when
that fails for any reason, has the separator of this computer do the work and says why.
The function itself is in `modal_app`.
"""
from __future__ import annotations

import io
import logging
import os
import time
from pathlib import Path

import soundfile as sf

from . import cancel, separate

APP, FUNCTION = "karaoke-separator", "separate"  # what `modal_app` publishes
POLL = 1.0  # seconds between looks for a cancellation while Modal works
GIVE_UP = 3600.0  # seconds: a call that has no result by then, waiting included, has failed


def from_env():
    """The deployed function, or None when the environment holds no Modal token."""
    if not (os.environ.get("MODAL_TOKEN_ID") and os.environ.get("MODAL_TOKEN_SECRET")):
        return None
    return _Deployed()


class _Deployed:
    def spawn(self, audio: bytes, model: str):
        import modal  # here, so that everything else works without it

        return modal.Function.from_name(APP, FUNCTION).spawn(audio, model)


class OnModal:
    def __init__(self, function, local: separate.Separator):
        self.function, self.local = function, local

    def __call__(self, song_wav: Path, model: str, report=None):
        if not separate.MODELS[model].roformer:
            return self.local(song_wav, model, report)
        try:
            return separate.Separated(*self._there(song_wav, model), {"where": "modal"})
        except Exception as e:  # not a cancellation, which is no Exception
            logging.getLogger(__name__).warning("separation on Modal failed", exc_info=True)
            why = " ".join(f"{type(e).__name__}: {e}".split()).rstrip(":")[:200]
        cancel.check()
        here = separate.Separated(*self.local(song_wav, model, report))
        return here._replace(origin={"where": "server", "fallback": why})

    def _there(self, song_wav: Path, model: str):
        audio, sr = sf.read(song_wav, dtype="int16", always_2d=True)
        packed = io.BytesIO()
        sf.write(packed, audio, sr, format="FLAC", subtype="PCM_16")  # lossless, and about half to send
        call = self.function.spawn(packed.getvalue(), model)
        try:
            result = _wait(call)
        except BaseException:  # cancelled, or lost track of: stop it, so that it is not paid for
            try:
                call.cancel(terminate_containers=True)
            except Exception:
                logging.getLogger(__name__).warning("could not cancel the call to Modal", exc_info=True)
            raise
        (vocals, rate), (instrumental, _) = (sf.read(io.BytesIO(result[n]), dtype="float32", always_2d=True)
                                             for n in ("vocals", "instrumental"))
        return vocals, instrumental, rate


def _wait(call):
    deadline = time.monotonic() + GIVE_UP
    while True:
        cancel.check()
        try:
            return call.get(timeout=POLL)
        except TimeoutError:  # the built-in one: no result yet
            if time.monotonic() > deadline:
                raise TimeoutError(f"no result after {GIVE_UP / 60:.0f} minutes") from None
