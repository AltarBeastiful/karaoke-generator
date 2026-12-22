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


class JobStore:
    def __init__(self, root: Path, workers: int = 1, failed_days: float = 7):
        self.failed_days = failed_days
        self.root = Path(root)
        self.jobs_dir = self.root / "jobs"
        self.cache_dir = self.root / "stems"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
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
        with self._lock:
            d = self.dir(job["id"])
            tmp = d / "job.json.tmp"
            tmp.write_text(json.dumps(job, indent=1))
            tmp.replace(d / "job.json")

    def update(self, job_id: str, **fields) -> dict:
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
        job = self.get(job_id)
        if job["status"] in ACTIVE:
            raise RuntimeError("job is still running")
        shutil.rmtree(self.dir(job_id))

    def clean_up(self, now: float | None = None) -> None:
        """Remove what processing left behind, as of `now`. Queued and running jobs are left alone."""
        now = time.time() if now is None else now
        for job in self.list():
            if job["status"] in ACTIVE:
                continue
            d = self.dir(job["id"])
            old = now - job.get("updated", now) > self.failed_days * DAY
            if job["status"] == "failed" and old and not (d / "karaoke.mp4").exists():
                shutil.rmtree(d, ignore_errors=True)
            else:
                (d / DECODED).unlink(missing_ok=True)

    # ------------------------------------------------------------- work
    def submit(self, job_id: str, action: str, fn: Callable[[str, Path, Callable[[str], None]], None]) -> None:
        self.update(job_id, status="queued", stage=None, action=action, error=None)

        def work():
            self.update(job_id, status="running", started=time.time())
            try:
                try:
                    fn(job_id, self.dir(job_id), lambda stage: self.update(job_id, stage=stage))
                finally:  # gone before the job reports that it ended
                    (self.dir(job_id) / DECODED).unlink(missing_ok=True)
            except Exception as e:  # report any failure on the job itself
                self.update(job_id, status="failed", stage=None, error=f"{type(e).__name__}: {e}",
                            trace=traceback.format_exc()[-2000:] if os.environ.get("KARAOKE_DEBUG") else None)
            else:
                self.update(job_id, status="done", stage=None, finished=time.time())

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
