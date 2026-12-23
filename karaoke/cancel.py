"""Cancelling a job is cooperative: its progress reports raise `Cancelled`, and the steps that run
another program wait for it through `run_program`, which stops the program.
"""
from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager

POLL = 0.2  # seconds between looks for a cancellation while another program runs

_thread = threading.local()


class Cancelled(BaseException):
    """Not an Exception, so that no step's error handling swallows it."""


@contextmanager
def watch(event: threading.Event):
    """Have `check` in this thread raise once `event` is set."""
    _thread.event = event
    try:
        yield
    finally:
        _thread.event = None


def check() -> None:
    event = getattr(_thread, "event", None)
    if event is not None and event.is_set():
        raise Cancelled


def run_program(argv: list[str], *, input: str | None = None, cwd=None, timeout: float | None = None,
                tick=None, group: bool = False) -> subprocess.CompletedProcess:
    """`subprocess.run` with its text output captured, which a cancellation cuts short.

    `tick` is called while the program runs. `group` also stops the programs it started.
    """
    check()
    with tempfile.TemporaryFile("w+") as stdin:
        # from a file: before Python 3.13, `communicate` stops feeding a pipe after its first timeout
        if input is not None:
            stdin.write(input)
            stdin.seek(0)
        p = subprocess.Popen(argv, cwd=cwd, stdin=None if input is None else stdin,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=group)
    deadline = None if timeout is None else time.monotonic() + timeout
    try:
        while True:
            try:
                out, err = p.communicate(timeout=POLL)
                return subprocess.CompletedProcess(argv, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                check()
                if tick:
                    tick()
                if deadline is not None and time.monotonic() > deadline:
                    raise subprocess.TimeoutExpired(argv, timeout) from None
    finally:
        if p.poll() is None:
            if group and hasattr(os, "killpg"):
                os.killpg(p.pid, signal.SIGKILL)
            else:
                p.kill()
            p.communicate()
