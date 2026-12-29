"""Running Kim, Resurrection and the second aligners on Modal, when it is set up.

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

from . import cancel, hypersync, separate

APP, FUNCTION = "karaoke-separator", "separate"  # what `modal_app` publishes
ALIGNERS = {name: f"align_{name}" for name in hypersync.ALIGNERS}  # their functions there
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

        # where the function writes how far it is, for as long as the call is followed
        kept = modal.Dict.ephemeral()
        board = kept.__enter__()
        try:
            call = modal.Function.from_name(APP, FUNCTION).spawn(audio, model, board.object_id)
        except BaseException:
            kept.__exit__(None, None, None)
            raise
        return _Call(call, board, kept)


class _Call:
    """A call under way: Modal's own, and the fraction done that it writes."""

    def __init__(self, call, board, kept):
        self.call, self.board, self.kept = call, board, kept
        self.get, self.cancel = call.get, call.cancel

    def progress(self) -> float | None:
        try:
            return self.board.get("done")
        except Exception:  # only the percentage shown is lost
            logging.getLogger(__name__).debug("could not read the progress from Modal", exc_info=True)
            return None

    def close(self) -> None:
        try:
            self.kept.__exit__(None, None, None)
        except Exception:
            logging.getLogger(__name__).debug("could not let go of the progress", exc_info=True)


def aligners_from_env() -> dict[str, hypersync.Ask]:
    """The second aligners deployed at Modal, or none when the environment holds no Modal token."""
    if not from_env():
        return {}
    return {name: Aligner(_deployed_function(function)) for name, function in ALIGNERS.items()}


def _deployed_function(name: str):
    def spawn(*args):
        import modal

        return modal.Function.from_name(APP, name).spawn(*args)

    return spawn


class Aligner:
    """A second aligner at Modal, as `hypersync.listen` asks one. `spawn` starts a call there."""

    def __init__(self, spawn):
        self.spawn = spawn

    def __call__(self, audio: Path, lines: list[str]) -> dict:
        samples, sr = sf.read(audio, dtype="int16", always_2d=True)
        packed = io.BytesIO()
        sf.write(packed, samples, sr, format="FLAC", subtype="PCM_16")
        call = self.spawn(packed.getvalue(), lines)
        try:
            return _wait(call, limit=hypersync.TIMEOUT)
        except BaseException:  # as for a separation: stop it, so that it is not paid for
            try:
                call.cancel(terminate_containers=True)
            except Exception:
                logging.getLogger(__name__).warning("could not cancel the call to Modal", exc_info=True)
            raise


class OnModal:
    def __init__(self, function, local: separate.Separator):
        self.function, self.local = function, local

    def __call__(self, song_wav: Path, model: str, report=None):
        if not separate.EVERY_MODEL[model].roformer:
            return self.local(song_wav, model, report)
        try:
            return separate.Separated(*self._there(song_wav, model, report), {"where": "modal"})
        except Exception as e:  # not a cancellation, which is no Exception
            logging.getLogger(__name__).warning("separation on Modal failed", exc_info=True)
            why = " ".join(f"{type(e).__name__}: {e}".split()).rstrip(":")[:200]
        cancel.check()
        here = separate.Separated(*self.local(song_wav, model, report))
        return here._replace(origin={"where": "server", "fallback": why})

    def only_there(self, song_wav: Path, model: str, report=None):
        """On Modal or not at all: for what is not worth this computer's time."""
        return separate.Separated(*self._there(song_wav, model, report), {"where": "modal"})

    def _there(self, song_wav: Path, model: str, report=None):
        audio, sr = sf.read(song_wav, dtype="int16", always_2d=True)
        packed = io.BytesIO()
        sf.write(packed, audio, sr, format="FLAC", subtype="PCM_16")  # lossless, and about half to send
        call = self.function.spawn(packed.getvalue(), model)
        try:
            result = _wait(call, report)
        except BaseException:  # cancelled, or lost track of: stop it, so that it is not paid for
            try:
                call.cancel(terminate_containers=True)
            except Exception:
                logging.getLogger(__name__).warning("could not cancel the call to Modal", exc_info=True)
            raise
        finally:
            call.close()
        (vocals, rate), (instrumental, _) = (sf.read(io.BytesIO(result[n]), dtype="float32", always_2d=True)
                                             for n in ("vocals", "instrumental"))
        return vocals, instrumental, rate


def _wait(call, report=None, limit: float = GIVE_UP):
    deadline = time.monotonic() + limit
    while True:
        cancel.check()
        try:
            return call.get(timeout=POLL)
        except TimeoutError:  # the built-in one: no result yet
            if time.monotonic() > deadline:
                raise TimeoutError(f"no result after {limit / 60:.0f} minutes") from None
        done = call.progress() if report else None
        if done is not None:
            report(done)
