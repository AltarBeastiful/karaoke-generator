"""A small file-backed job store with its queue and one worker thread.

One directory per job under <data>/jobs/<id>/ holding the inputs, outputs and
job.json. One job is processed at a time, first in first out, except that
re-renders, aligning again and uploading go ahead of waiting runs and rebuilds. Good for one machine; swap in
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

from . import cancel, separate
from .align import AlignmentError
from .review import ReviewError
from .youtube import UploadError

ACTIVE = ("queued", "running")
DAY = 24 * 3600
DECODED = "song.wav"  # the decoded copy of the upload, only needed while processing
STEMS = ("instrumental.wav", "vocals.wav")  # cached: cleared when space runs out, rebuilt when needed
SPLIT_STEMS = ("lead.wav", "backing.wav")  # the vocals told apart, when asked for: cached like the stems
CACHED = (*STEMS, *SPLIT_STEMS)
MIX = "mix.wav"  # the two stems as one track, for the editor: made on demand, cleared with them
# smaller copies, for the sing-along player
COMPRESSED = {"instrumental.mp3": STEMS[0], "vocals.mp3": STEMS[1],
              "lead.mp3": SPLIT_STEMS[0], "backing.mp3": SPLIT_STEMS[1]}
TIMING_VOCALS = "vocals-timing.flac"  # another model's vocals, for the words to be timed on: see pipeline.TIMED_ON
MADE = (MIX, *COMPRESSED, TIMING_VOCALS)  # all that is made from the stems: not kept when they are cleared or replaced
STEM_KEY = "stems.key"  # names the shared cache entry the karaoke's stems came from
STEM_KEYS = "stems.used"  # every entry it has had tracks from, one to a line: see note_stem_key
NEW = "new"  # where separating again makes what will replace the tracks and the video
FOR_UPLOAD = "upload"  # the folder of a video rendered to be uploaded, not to be kept
RUN = "run"  # the actions: the whole pipeline,
RENDER = "render"  # the video again after a timing edit,
REBUILD = "rebuild"  # bringing the stems back,
SEPARATE = "separate"  # and new stems by another model, with the video again,
ALIGN = "align"  # and the words timed again, as a proposal that leaves the karaoke as it was
UPLOAD = "upload"  # and the video sent to YouTube
SPLIT = "split"  # and the backing vocals told apart from the lead
# these leave the karaoke as it was however they end, and keep why they failed under their own name
KEEPS = {ALIGN: "align_error", UPLOAD: "upload_error", SPLIT: "split_error"}
AHEAD = (RENDER, ALIGN, UPLOAD)  # these take a minute, and a person is waiting: ahead of what has not started

# fn(job_id, job_dir, progress), where progress(stage, fraction=None) raises if the job is cancelled
Work = Callable[[str, Path, Callable], None]


class _Queued(NamedTuple):
    job_id: str
    action: str
    work: Work


def _outcome(job: dict) -> dict:
    """How the karaoke's last processing ended, to be put back later."""
    return {k: job.get(k) for k in ("status", "action", "error")}


class Sound(NamedTuple):
    """How a karaoke's video sounds, apart from how loud the guide vocal is."""

    semitones: int = 0  # the key, from the original song
    backing: bool = False  # whether the backing vocals are sung in it


def sound_of(job: dict) -> Sound:
    """How the karaoke's video is to sound, as job.json keeps it."""
    return Sound(job.get("key", 0), job.get("backing", False))


def video_sound_of(job: dict) -> Sound:
    """How the karaoke's video sounds. Videos made before either could be chosen have neither."""
    return Sound(job.get("video_key", 0), job.get("video_backing", False))


def missing_tracks(job: dict, d: Path) -> bool:
    """Whether any track the karaoke had is not there: cleared to make room."""
    return not all((d / name).exists() for name in (CACHED if job.get("split") else STEMS))


def stem_keys(job_dir: Path) -> set[str]:
    """The cache entries the karaoke has had tracks from, or is being given them from."""
    keys = set()
    for name in (STEM_KEYS, STEM_KEY):
        if (job_dir / name).exists():
            keys.update((job_dir / name).read_text().split())
    return keys


def note_stem_key(job_dir: Path, key: str) -> None:
    """Remember an entry before the karaoke is given its tracks, so that deleting it can free every one."""
    (job_dir / STEM_KEYS).write_text("\n".join(sorted(stem_keys(job_dir) | {key})))


class _Running:
    """The job being processed: what is too frequent for job.json, and the way to cancel it."""

    def __init__(self, job_id: str):
        self.job_id = job_id
        self.stage: str | None = None
        self.fraction: float | None = None
        self.cancel = threading.Event()
        self.since = float("inf")  # when it started, by the clock that stamps the files


class JobStore:
    def __init__(self, root: Path, failed_days: float = 7, max_bytes: float = 40e9):
        self.failed_days = failed_days
        self.max_bytes = max_bytes  # for everything under root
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
            entries = self._entries(job_id)
            shutil.rmtree(self.dir(job_id))
            for other in self.list():
                entries -= self._entries(other["id"])
            for entry in entries:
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
                    for temporary in (NEW, FOR_UPLOAD):  # left by a server that stopped
                        shutil.rmtree(d / temporary, ignore_errors=True)
            self._make_room()

    # ------------------------------------------------------------- cache
    def use_stems(self, job_id: str, rebuild: Callable) -> None:
        """Count the karaoke's stems as just used, and queue `rebuild` if they were cleared."""
        with self.lock:
            job = self.get(job_id)
            job["used"] = time.time()
            self.save(job)  # not update(): the karaoke itself has not changed
            cleared = missing_tracks(job, self.dir(job_id))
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

    def _entries(self, job_id: str) -> set[Path]:
        """Every cache entry the karaoke may use: its tracks now, and those it could go back to."""
        entries = {self.cache_dir / key for key in stem_keys(self.dir(job_id))}
        if current := self._stem_entry(job_id):
            entries.add(current)
        return entries

    def make_room(self) -> None:
        """Make room for what has just been stored. Failing that, the hourly clean-up tries again."""
        with self.lock:
            try:
                self._make_room()
            except Exception:
                logging.getLogger(__name__).exception("could not make room")

    def _make_room(self) -> None:
        """Called with the lock held. While everything stored is over the limit, clear vocals and
        instrumental: htdemucs' (the default) before the better models', the least recently used first."""
        if self.used() <= self.max_bytes:
            return
        jobs = self.list()
        # the tracks that go together: a cache entry and the karaoke linked to it, or a karaoke's own
        tracks: dict[Path, list[dict]] = {e: [] for e in self.cache_dir.iterdir()}
        for job in jobs:
            tracks.setdefault(self._stem_entry(job["id"]) or self.dir(job["id"]), []).append(job)

        def order(item):
            path, holders = item
            model = holders[0].get("options", {}).get("model", separate.DEFAULT) if path.parent == self.jobs_dir \
                else separate.model_of_key(path.name)
            # karaoke saved before "used" existed count from their last change
            last = max((j.get("used", j.get("updated", 0)) for j in holders), default=None)
            return separate.MODELS[separate.current(model)].roformer, path.stat().st_mtime if last is None else last

        for path, holders in sorted(((p, h) for p, h in tracks.items() if p.exists()), key=order):
            if any(j["status"] in ACTIVE for j in holders):
                continue
            # touched since the running karaoke started: it may have only just taken it
            if self._running and path.parent == self.cache_dir and path.stat().st_mtime >= self._running.since:
                continue
            for job in holders:
                for name in (*CACHED, *MADE):
                    (self.dir(job["id"]) / name).unlink(missing_ok=True)
            if path.parent == self.cache_dir:
                shutil.rmtree(path, ignore_errors=True)
            if self.used() <= self.max_bytes:
                return

    # ------------------------------------------------------------- size
    def used(self) -> int:
        """The bytes everything under the data folder takes."""
        return sum(size for _, size in self._stored())

    def full(self) -> bool:
        """Whether what can never be cleared has reached the limit on its own."""
        return sum(size for name, size in self._stored() if name not in (*CACHED, *MADE, DECODED)) >= self.max_bytes

    def _stored(self):
        """(name, size) of every file under the data folder, those linked twice counted once."""
        seen = set()
        for folder, _, names in os.walk(self.root):
            for name in names:
                try:
                    stat = os.lstat(os.path.join(folder, name))
                except FileNotFoundError:  # gone while walking
                    continue
                if (stat.st_dev, stat.st_ino) not in seen:
                    seen.add((stat.st_dev, stat.st_ino))
                    yield name, stat.st_size

    # ------------------------------------------------------------- work
    def submit(self, job_id: str, action: str, fn: Work) -> None:
        with self.lock:
            job = self.get(job_id)
            outcome = job.get("outcome_before_rebuild")
            if action != REBUILD and action not in KEEPS:
                outcome = None
            elif action == REBUILD:
                failed = job["status"] == "failed" and job.get("action") != REBUILD
                if job["status"] == "cancelled" or failed:
                    # a rebuild says nothing about the video: keep what went wrong with it
                    outcome = _outcome(job)
            # what cancelling puts back; a first run has nothing before it
            before = job.get("before_cancel")
            if action == RUN:
                before = None
            elif job["status"] not in ACTIVE:
                before = _outcome(job)
            now = time.time()
            # why aligning or uploading failed is cleared by new work, but uploading says nothing about timing
            cleared = {"upload_error": None} if action == UPLOAD else dict.fromkeys(KEEPS.values())
            self.update(job_id, status="queued", stage=None, action=action, error=None, cancelling=False,
                        outcome_before_rebuild=outcome, before_cancel=before, used=now, queued_at=now, **cleared)
            at = len(self._queue)
            if action in AHEAD:
                at = next((i for i, other in enumerate(self._queue) if other.action not in AHEAD), at)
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
        running.since = (self.dir(job_id) / "job.json").stat().st_mtime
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
            self.make_room()  # before the karaoke reports that it ended; it still counts as running, so its own stay
            if stopped:
                self._end_cancelled(job_id)
            elif (action := self.get(job_id).get("action")) in KEEPS:
                self._end_keeping(job_id, KEEPS[action], error)
            elif error:
                self.update(job_id, status="failed", stage=None, cancelling=False, before_cancel=None,
                            error=f"{type(error).__name__}: {error}", used=time.time(), trace=trace)
            else:
                restored = self.get(job_id).get("outcome_before_rebuild") or {"status": "done", "finished": time.time()}
                self.update(job_id, stage=None, cancelling=False, before_cancel=None, used=time.time(),
                            outcome_before_rebuild=None, **restored)

    def _end_keeping(self, job_id: str, field: str, error: Exception | None) -> None:
        """Called with the lock held. Aligning again only proposes timings, and uploading only copies the video:
        however they end, the karaoke is as it was before, and why they failed is kept apart, under `field`."""
        plain = isinstance(error, (AlignmentError, ReviewError, UploadError))  # their message says it all
        # an upload's other failures may hold a secret in their message
        why = error and (str(error) if plain else type(error).__name__ if field == "upload_error"
                         else f"{type(error).__name__}: {error}")
        self.update(job_id, stage=None, cancelling=False, before_cancel=None, used=time.time(), **{field: why},
                    **self.get(job_id)["before_cancel"])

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
            # the one that had started, then those that go ahead, then the rest, each first come first served
            jobs.sort(key=lambda j: (j["status"] != "running", j["action"] not in AHEAD,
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
