"""The making record: how one karaoke was made, in making.json beside its timing document.

A full run of the pipeline writes it, and rewrites it after each step, so a failed
karaoke keeps the steps that finished. Separating again replaces its separation step.
Re-rendering and rebuilding the stems leave it alone.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

FILE = "making.json"


def app_version() -> str:
    """The git commit: passed in when a Docker image is built, else read from the checkout."""
    given = os.environ.get("KARAOKE_VERSION")
    if given:
        return given
    root = Path(__file__).resolve().parents[1]
    if (root / ".git").exists():  # not some other repository around an installed package
        try:
            r = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                               capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return "unknown"
        if r.returncode == 0:
            return r.stdout.strip()
    return "unknown"


VERSION = app_version()  # of the code that is running, whatever is checked out later


class Record:
    def __init__(self, job_dir: Path):
        """Start afresh: what an earlier run of this karaoke recorded no longer describes it."""
        self.path = job_dir / FILE
        self.steps: list[dict] = []
        self.has_timing = False
        self._write()

    @contextmanager
    def step(self, name: str, model: str | None = None, ai: bool = False):
        """Time one step, and record it if it finishes. The block may add to the entry it is given."""
        entry = {"name": name, "ai": ai or model is not None}
        if model is not None:
            entry["model"] = model
        t0 = time.monotonic()
        yield entry
        entry["seconds"] = round(time.monotonic() - t0, 3)
        self.steps.append(entry)
        self._write()

    def timed(self) -> None:
        """This run has saved its timing document: the one beside the record is no longer an earlier run's."""
        self.has_timing = True
        self._write()

    def _write(self) -> None:
        _save(self.path, {"version": VERSION, "timed": self.has_timing, "steps": self.steps})


def separated_again(job_dir: Path, model: str, seconds: float, cached: bool, origin: dict) -> None:
    """Put the new separation in the place of the recorded one. Does nothing without a record."""
    making = load(job_dir)
    if not making:
        return
    step = {"name": "separate", "ai": True, "model": model, "cached": cached, "seconds": seconds, **origin}
    making["steps"] = [step if s["name"] == "separate" else s for s in making["steps"]]
    _save(job_dir / FILE, making)


def _save(path: Path, making: dict) -> None:
    tmp = path.with_name(FILE + ".tmp")
    tmp.write_text(json.dumps(making, indent=1), encoding="utf-8")
    tmp.replace(path)


def load(job_dir: Path) -> dict | None:
    """The record, or None for a karaoke made before there was one."""
    try:
        return json.loads((job_dir / FILE).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
