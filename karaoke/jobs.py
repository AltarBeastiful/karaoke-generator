"""A small file-backed job store with its queue and one worker thread.

One directory per job under <data>/jobs/<id>/ holding the inputs, outputs and
job.json. One job is processed at a time, first in first out, except that
re-renders go ahead of waiting runs and rebuilds. Good for one machine; swap in
a real queue (Redis/RQ, Celery) to spread work over several workers.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import threading
import time
import traceback
from pathlib import Path
from typing import Callable, NamedTuple

from . import cancel

ACTIVE = ("queued", "running")
DAY = 24 * 3600
DECODED = "song.wav"  # the decoded copy of the upload, only needed while processing
STEMS = ("instrumental.wav", "vocals.wav")  # cached: cleared when unused, rebuilt when needed
MIX = "mix.wav"  # the two stems as one track, for the editor: made on demand, cleared with them
STEM_KEY = "stems.key"  # names the shared cache entry the karaoke's stems came from
NEW = "new"  # where separating again makes what will replace the tracks and the video
RUN = "run"  # the actions: the whole pipeline,
RENDER = "render"  # the video again after a timing edit,
REBUILD = "rebuild"  # bringing the stems back,
SEPARATE = "separate"  # and new stems by another model, with the video again

# fn(job_id, job_dir, progress), where progress(stage, fraction=None) raises if the job is cancelled
Work = Callable[[str, Path, Callable], None]


class _Queued(NamedTuple):
    job_id: str
    action: str
    work: Work


def _outcome(job: dict) -> dict:
    """How the karaoke's last processing ended, to be put back later."""
    return {k: job.get(k) for k in ("status", "action", "error")}


class _Running:
    """The job being processed: what is too frequent for job.json, and the way to cancel it."""

    def __init__(self, job_id: str):
        self.job_id = job_id
        self.stage: str | None = None
        self.fraction: float | None = None
        self.cancel = threading.Event()


class JobStore:
    def __init__(self, root: Path, failed_days: float = 7, cache_days: float = 30):
        self.failed_days = failed_days
        self.cache_days = cache_days
        self.root = Path(root)
        self.jobs_dir = self.root / "jobs"
        self.cache_dir = self.root / "stems"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()  # held while job.json or cached files change
        self._queue: list[_Queued] = []  # next first
        self._running: _Running | None = None
        self._worker: threading.Thread | None = None  # only while there is something to do
        self._stopped = False

    # ------------------------------------------------------------- storage
    def dir(self, job_id: str) -> Path:
        if not job_id.isalnum() or len(job_id) > 40:
            raise KeyError(job_id)
        return self.jobs_dir / job_id

    def new(self) -> tuple[str, Path]:
        job_id = secrets.token_hex(8)
        d = self.dir(job_id)
        d.mkdir()
        return job_id, d

    def get(self, job_id: str) -> dict:
        try:
            return json.loads((self.dir(job_id) / "job.json").read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            raise KeyError(job_id) from None

    def save(self, job: dict) -> None:
        with self.lock:
            d = self.dir(job["id"])
            tmp = d / "job.json.tmp"
            tmp.write_text(json.dumps(job, indent=1))
            tmp.replace(d / "job.json")

    def update(self, job_id: str, **fields) -> dict:
        with self.lock:
            job = self.get(job_id)
            job.update(fields, updated=time.time())
            self.save(job)
        return job

    def list(self) -> list[dict]:
        out = []
        for d in self.jobs_dir.iterdir():
            try:
                out.append(self.get(d.name))
            except KeyError:
                continue
        return sorted(out, key=lambda j: j.get("created", 0), reverse=True)

    def delete(self, job_id: str) -> None:
        with self.lock:
            if self.get(job_id)["status"] in ACTIVE:
                raise RuntimeError("this karaoke is still running")
            entry = self._stem_entry(job_id)
            shutil.rmtree(self.dir(job_id))
            if entry and not any(self._needs(other, entry) for other in self.list()):
                shutil.rmtree(entry, ignore_errors=True)

    def clean_up(self, now: float | None = None) -> None:
        """Remove what is no longer needed, as of `now`. Queued and running jobs are left alone."""
        now = time.time() if now is None else now
        with self.lock:
            for job in self.list():
                if job["status"] in ACTIVE:
                    continue
                d = self.dir(job["id"])
                old = now - job.get("updated", now) > self.failed_days * DAY
                if job["status"] in ("failed", "cancelled") and old and not (d / "karaoke.mp4").exists():
                    self.delete(job["id"])
                else:
                    (d / DECODED).unlink(missing_ok=True)
                    shutil.rmtree(d / NEW, ignore_errors=True)  # left by a server that stopped
            self._clear_cache(now)

    # ------------------------------------------------------------- cache
    def use_stems(self, job_id: str, rebuild: Callable) -> None:
        """Restart the days the karaoke's stems are kept for, and queue `rebuild` if they were cleared."""
        with self.lock:
            job = self.get(job_id)
            job["used"] = time.time()
            self.save(job)  # not update(): the karaoke itself has not changed
            cleared = not all((self.dir(job_id) / n).exists() for n in STEMS)
            if cleared and job["status"] not in ACTIVE:
                self.submit(job_id, REBUILD, rebuild)

    def _stem_entry(self, job_id: str) -> Path | None:
        """The shared cache entry of the karaoke's stems, whether or not they or it are still there."""
        key = self.dir(job_id) / STEM_KEY
        if key.exists():
            return self.cache_dir / key.read_text()
        # karaoke separated before the key was recorded: find the entry they are a link to
        mine = self.dir(job_id) / STEMS[0]
        if not mine.exists():
            return None
        return next((e for e in self.cache_dir.iterdir()
                     if (e / STEMS[0]).exists() and mine.samefile(e / STEMS[0])), None)

    def _needs(self, job: dict, entry: Path) -> bool:
        """Whether the karaoke holds the entry's stems, or is being processed and may be about to."""
        holds = job["status"] in ACTIVE or (self.dir(job["id"]) / STEMS[0]).exists()
        return holds and entry in (self._stem_entry(job["id"]), self._new_entry(job["id"]))

    def _new_entry(self, job_id: str) -> Path | None:
        """The cache entry of the stems that separating again is about to give the karaoke."""
        key = self.dir(job_id) / NEW / STEM_KEY
        return self.cache_dir / key.read_text() if key.exists() else None

    def _clear_cache(self, now: float) -> None:
        limit = self.cache_days * DAY
        entries = {job["id"]: self._stem_entry(job["id"]) for job in self.list()}
        unused = []
        kept = set()
        for job in self.list():
            # karaoke saved before "used" existed count from their last change
            if job["status"] in ACTIVE or now - job.get("used", job.get("updated", now)) <= limit:
                kept |= {entries[job["id"]], self._new_entry(job["id"])}
            else:
                unused.append(job["id"])
        for job_id in unused:
            if entries[job_id] is None or entries[job_id] not in kept:
                for name in (*STEMS, MIX):
                    (self.dir(job_id) / name).unlink(missing_ok=True)
        for entry in self.cache_dir.iterdir():
            # its own age too: a karaoke being processed may have only just taken it
            if entry not in kept and now - entry.stat().st_mtime > limit:
                shutil.rmtree(entry, ignore_errors=True)

    # ------------------------------------------------------------- work
    def submit(self, job_id: str, action: str, fn: Work) -> None:
        with self.lock:
            job = self.get(job_id)
            outcome = job.get("outcome_before_rebuild")
            if action != REBUILD:
                outcome = None
            elif job["status"] == "cancelled" or job["status"] == "failed" and job.get("action") != REBUILD:
                # a rebuild says nothing about the video: keep what went wrong with it
                outcome = _outcome(job)
            # what cancelling puts back; a first run has nothing before it
            before = job.get("before_cancel")
            if action == RUN:
                before = None
            elif job["status"] not in ACTIVE:
                before = _outcome(job)
            now = time.time()
            self.update(job_id, status="queued", stage=None, action=action, error=None, cancelling=False,
                        outcome_before_rebuild=outcome, before_cancel=before, used=now, queued_at=now)
            at = len(self._queue)
            if action == RENDER:  # it takes a minute: ahead of the songs that have not started
                at = next((i for i, other in enumerate(self._queue) if other.action != RENDER), at)
            self._queue.insert(at, _Queued(job_id, action, fn))
            self._start_worker()

    def _start_worker(self) -> None:
        """Called with the lock held."""
        if self._worker is None and not self._stopped:
            self._worker = threading.Thread(target=self._work_through_queue, name="karaoke-worker")
            self._worker.start()

    def _work_through_queue(self) -> None:
        while True:
            with self.lock:
                if self._stopped or not self._queue:
                    self._worker = None
                    return
                job_id, _, fn = self._queue.pop(0)
                self._running = running = _Running(job_id)
            try:
                self._process(running, fn)
            except Exception:  # e.g. the folder is gone: the jobs behind it still have to run
                logging.getLogger(__name__).exception("job %s could not be processed", job_id)

    def _process(self, running: _Running, fn: Work) -> None:
        job_id = running.job_id

        def progress(stage: str, fraction: float | None = None) -> None:
            if running.cancel.is_set():
                raise cancel.Cancelled
            running.fraction = fraction
            if stage != running.stage:  # job.json is only written when the step changes
                running.stage = stage
                self.update(job_id, stage=stage)

        self.update(job_id, status="running", started=time.time())
        error, stopped = None, False
        try:
            try:
                with cancel.watch(running.cancel):
                    fn(job_id, self.dir(job_id), progress)
            finally:  # gone before the karaoke reports that it ended
                (self.dir(job_id) / DECODED).unlink(missing_ok=True)
        except cancel.Cancelled:
            stopped = True
        except Exception as e:  # report any failure on the job itself
            error = e
            stopped = running.cancel.is_set()  # stopping a step may well break it
            trace = traceback.format_exc()[-2000:] if os.environ.get("KARAOKE_DEBUG") else None
        with self.lock:
            self._running = None
            if stopped:
                self._end_cancelled(job_id)
            elif error:
                self.update(job_id, status="failed", stage=None, cancelling=False, before_cancel=None,
                            error=f"{type(error).__name__}: {error}", used=time.time(), trace=trace)
            else:
                restored = self.get(job_id).get("outcome_before_rebuild") or {"status": "done", "finished": time.time()}
                self.update(job_id, stage=None, cancelling=False, before_cancel=None, used=time.time(),
                            outcome_before_rebuild=None, **restored)

    def _end_cancelled(self, job_id: str) -> None:
        """Called with the lock held: a first run ends as cancelled, anything else as it was before."""
        job = self.get(job_id)
        outcome = job.get("before_cancel")
        if not outcome:
            # a re-render or rebuild queued before outcomes were saved still has its video
            made = job.get("action") != RUN and (self.dir(job_id) / "karaoke.mp4").exists()
            outcome = {"status": "done" if made else "cancelled", "error": None}
        now = time.time()  # cancelled_at tells a page that an outcome put back is not a new one
        self.update(job_id, stage=None, cancelling=False, before_cancel=None, outcome_before_rebuild=None,
                    cancelled_at=now, used=now, **outcome)

    def cancel(self, job_id: str) -> None:
        """Take a waiting job out of the queue, or ask the running one to stop."""
        with self.lock:
            if self.get(job_id)["status"] not in ACTIVE:
                raise RuntimeError("this karaoke is not queued or running")
            if self._running and self._running.job_id == job_id:
                self._running.cancel.set()
                self.update(job_id, cancelling=True)
            else:
                self._queue = [entry for entry in self._queue if entry.job_id != job_id]
                self._end_cancelled(job_id)

    def position(self, job_id: str) -> int | None:
        """The place in the queue, 1 for the next to run. None if not waiting."""
        return next((i for i, entry in enumerate(list(self._queue), 1) if entry.job_id == job_id), None)

    def fraction(self, job_id: str) -> float | None:
        """How much of the running job's step is done, if it can be measured."""
        running = self._running
        return running.fraction if running and running.job_id == job_id else None

    def resume(self, actions: dict[str, Work]) -> int:
        """Re-queue jobs a restart interrupted, in the order they were in. Returns how many."""
        with self.lock:
            jobs = [j for j in self.list() if j["status"] in ACTIVE and j.get("action") in actions]
            for job in [j for j in jobs if j.get("cancelling")]:
                self._end_cancelled(job["id"])
                jobs.remove(job)
            # the one that had started, then re-renders, then the rest, each first come first served
            jobs.sort(key=lambda j: (j["status"] != "running", j["action"] != RENDER,
                                     j.get("queued_at", j.get("created", 0))))
            for job in jobs:
                self.update(job["id"], status="queued", stage=None)
                self._queue.append(_Queued(job["id"], job["action"], actions[job["action"]]))
            if jobs:
                self._start_worker()
        return len(jobs)

    def shutdown(self) -> None:
        """Start nothing more. The queue is on disk, for `resume`."""
        with self.lock:
            self._stopped = True
            self._queue.clear()
