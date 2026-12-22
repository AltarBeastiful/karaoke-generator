"""A small file-backed job store with a thread-pool worker.

One directory per job under <data>/jobs/<id>/ holding the inputs, outputs and
job.json. Good for one machine; swap in a real queue (Redis/RQ, Celery) to
spread work over several workers.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

ACTIVE = ("queued", "running")
DAY = 24 * 3600
DECODED = "song.wav"  # the decoded copy of the upload, only needed while processing
STEMS = ("instrumental.wav", "vocals.wav")  # cached: cleared when unused, rebuilt when needed
MIX = "mix.wav"  # the two stems as one track, for the editor: made on demand, cleared with them
STEM_KEY = "stems.key"  # names the shared cache entry the karaoke's stems came from
REBUILD = "rebuild"  # the action that brings the stems back


class JobStore:
    def __init__(self, root: Path, workers: int = 1, failed_days: float = 7, cache_days: float = 30):
        self.failed_days = failed_days
        self.cache_days = cache_days
        self.root = Path(root)
        self.jobs_dir = self.root / "jobs"
        self.cache_dir = self.root / "stems"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()  # held while job.json or cached files change
        self._pool = ThreadPoolExecutor(max_workers=max(1, workers), thread_name_prefix="karaoke")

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
                if job["status"] == "failed" and old and not (d / "karaoke.mp4").exists():
                    self.delete(job["id"])
                else:
                    (d / DECODED).unlink(missing_ok=True)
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
        return holds and self._stem_entry(job["id"]) == entry

    def _clear_cache(self, now: float) -> None:
        limit = self.cache_days * DAY
        entries = {job["id"]: self._stem_entry(job["id"]) for job in self.list()}
        unused = []
        kept = set()
        for job in self.list():
            # karaoke saved before "used" existed count from their last change
            if job["status"] in ACTIVE or now - job.get("used", job.get("updated", now)) <= limit:
                kept.add(entries[job["id"]])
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
    def submit(self, job_id: str, action: str, fn: Callable[[str, Path, Callable[[str], None]], None]) -> None:
        with self.lock:
            job = self.get(job_id)
            outcome = job.get("outcome_before_rebuild")
            if action != REBUILD:
                outcome = None
            elif job["status"] == "failed" and job.get("action") != REBUILD:
                # a rebuild says nothing about the video: keep what went wrong with it
                outcome = {k: job.get(k) for k in ("status", "action", "error")}
            self.update(job_id, status="queued", stage=None, action=action, error=None,
                        outcome_before_rebuild=outcome, used=time.time())

        def work():
            self.update(job_id, status="running", started=time.time())
            try:
                try:
                    fn(job_id, self.dir(job_id), lambda stage: self.update(job_id, stage=stage))
                finally:  # gone before the karaoke reports that it ended
                    (self.dir(job_id) / DECODED).unlink(missing_ok=True)
            except Exception as e:  # report any failure on the job itself
                self.update(job_id, status="failed", stage=None, error=f"{type(e).__name__}: {e}", used=time.time(),
                            trace=traceback.format_exc()[-2000:] if os.environ.get("KARAOKE_DEBUG") else None)
            else:
                restored = self.get(job_id).get("outcome_before_rebuild") or {"status": "done", "finished": time.time()}
                self.update(job_id, stage=None, used=time.time(), outcome_before_rebuild=None, **restored)

        self._pool.submit(work)

    def resume(self, actions: dict[str, Callable]) -> int:
        """Re-queue jobs a restart interrupted. Returns how many."""
        n = 0
        for job in self.list():
            if job["status"] in ACTIVE and job.get("action") in actions:
                self.submit(job["id"], job["action"], actions[job["action"]])
                n += 1
        return n

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
