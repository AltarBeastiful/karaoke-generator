"""Fractions and cancelling inside the real steps: ffmpeg and the review command, without the models."""
import json
import os
import shlex
import shutil
import sys
import threading
import time

import numpy as np
import pytest
import soundfile as sf

from karaoke import align, cancel, media, pipeline, review, separate, vad

from .conftest import make_doc

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def noise(path, seconds):
    rng = np.random.default_rng(1)
    sf.write(path, rng.uniform(-0.3, 0.3, (int(seconds * 44100), 2)).astype(np.float32), 44100)


def saved_job(d, seconds):
    """A job folder ready to render: stems, options and a timing document."""
    noise(d / "instrumental.wav", seconds)
    noise(d / "vocals.wav", seconds)
    (d / "options.json").write_text(json.dumps({"resolution": "720p"}))
    return make_doc(duration=seconds)


def cancel_after(seconds):
    event = threading.Event()
    threading.Timer(seconds, event.set).start()
    return event


@needs_ffmpeg
def test_rendering_reports_how_far_it_is(tmp_path):
    seen = []
    pipeline.render(tmp_path, saved_job(tmp_path, 120.0), progress=lambda stage, fraction=None: seen.append((stage, fraction)))
    fractions = [fraction for stage, fraction in seen if stage == "rendering" and fraction is not None]
    assert fractions == sorted(fractions) and all(0 <= f <= 1 for f in fractions)
    assert any(0 < f < 1 for f in fractions)


@needs_ffmpeg
def test_cancelling_a_render_stops_ffmpeg_and_keeps_the_earlier_video(tmp_path):
    doc = saved_job(tmp_path, 600.0)  # long enough to be caught in the middle
    (tmp_path / "karaoke.mp4").write_bytes(b"earlier")
    started = time.monotonic()
    with cancel.watch(cancel_after(1.0)), pytest.raises(cancel.Cancelled):
        pipeline.render(tmp_path, doc)
    assert time.monotonic() - started < 10
    assert (tmp_path / "karaoke.mp4").read_bytes() == b"earlier"
    assert sorted(p.name for p in tmp_path.iterdir() if "tmp" in p.name or "progress" in p.name) == []


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="needs process groups")
def test_cancelling_stops_the_review_command_and_what_it_started(tmp_path):
    alive = tmp_path / "alive"
    child = tmp_path / "child.py"
    child.write_text(f"import time\ntime.sleep(3)\nopen({str(alive)!r}, 'w').close()\n")
    parent = tmp_path / "parent.py"
    parent.write_text(f"import subprocess, sys\nsubprocess.run([sys.executable, {str(child)!r}])\n")
    llm = review.CommandLLM(shlex.join([sys.executable, str(parent)]))
    started = time.monotonic()
    with cancel.watch(cancel_after(1.0)), pytest.raises(cancel.Cancelled):
        llm("hello")
    assert time.monotonic() - started < 2.5
    time.sleep(3)
    assert not alive.exists()


@pytest.mark.parametrize("model,models,offset,fraction", [
    (0, 1, 0, 0.0), (0, 1, 500, 0.5), (0, 1, 1200, 1.0), (1, 4, 500, 0.375)])
def test_separation_counts_the_segments_behind_it(model, models, offset, fraction):
    event = {"model_idx_in_bag": model, "models": models, "segment_offset": offset, "state": "start"}
    assert separate.done_fraction(event, 1000) == pytest.approx(fraction)


def test_a_full_run_reports_each_step_and_the_fractions_the_models_give(tmp_path, monkeypatch):
    def write_audio(path):
        sf.write(path, np.zeros(8000, dtype="float32"), 8000)
        return path

    def separated(song, cache, model, report=None, separator=None):
        report(0.5)
        return write_audio(cache / "inst.wav"), write_audio(cache / "voc.wav")

    def aligned(vocals, sr, lines, pauses, report=None, backing=None):
        report(0.25)
        return [[align.TimedWord(w.text, 1.0 + 2 * i + j, 1.4 + 2 * i + j, 0.9) for j, w in enumerate(ln.words)]
                for i, ln in enumerate(lines)]

    monkeypatch.setattr(media, "decode", lambda src, dst, limit: (write_audio(dst), 20.0)[1])
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    def encode(d, *a, report, **k):
        report(0.75)
        (d / "karaoke.tmp.mp4").write_bytes(b"mp4")

    monkeypatch.setattr(media, "render_video", encode)
    monkeypatch.setattr(separate, "separate", separated)
    monkeypatch.setattr(vad, "pauses", lambda vocals, sr: [])
    monkeypatch.setattr(align, "align", aligned)
    job, cache = tmp_path / "job", tmp_path / "cache"
    job.mkdir()
    cache.mkdir()
    (job / "input.mp3").write_bytes(b"ID3")
    (job / "lyrics.txt").write_text("hello there")
    (job / "options.json").write_text("{}")
    seen = []
    pipeline.run(job, cache, progress=lambda stage, fraction=None: seen.append((stage, fraction)))
    assert seen == [("decoding", None), ("separating", None), ("separating", 0.5), ("aligning", None),
                    ("aligning", 0.25), ("rendering", None), ("rendering", 0.75), ("rendering", 1.0)]


def test_a_long_prompt_reaches_a_command_that_is_slow_to_read_it(tmp_path):
    script = tmp_path / "slow.py"
    script.write_text("import sys, time\ntime.sleep(1)\nprint(len(sys.stdin.read()))\n")
    llm = review.CommandLLM(shlex.join([sys.executable, str(script)]), timeout=15)
    assert llm("x" * 500_000) == "500000"


def test_a_cancel_that_comes_as_ffmpeg_finishes_still_keeps_the_earlier_video(tmp_path, monkeypatch):
    event = threading.Event()

    def encode(d, *a, **k):
        (d / "karaoke.tmp.mp4").write_bytes(b"new")
        event.set()

    def progress(stage, fraction=None):
        if event.is_set():
            raise cancel.Cancelled

    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", encode)
    (tmp_path / "options.json").write_text("{}")
    (tmp_path / "karaoke.mp4").write_bytes(b"earlier")
    with pytest.raises(cancel.Cancelled):
        pipeline.render(tmp_path, make_doc(), progress=progress)
    assert (tmp_path / "karaoke.mp4").read_bytes() == b"earlier"
