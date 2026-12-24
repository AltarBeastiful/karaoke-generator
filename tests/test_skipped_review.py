"""A review that cannot run: the video is still made and the karaoke says why.

The real pipeline runs behind the HTTP API; only the models and ffmpeg are stubbed,
and KARAOKE_LLM_CMD points at a fake review command.
"""
import json
import shlex
import sys

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import align, media, review, separate, vad
from karaoke.api import create_app

from .test_api import submit, wait


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)

    def write_audio(path):
        sf.write(path, np.zeros(8000, dtype="float32"), 8000)
        return path

    def decode(src, dst, limit):
        write_audio(dst)
        return 20.0

    def aligned(vocals, sr, lines, pauses, report=None, backing=None):
        flat = iter(range(100))
        return [[align.TimedWord(w.text, 1.0 + next(flat), 1.4 + i, 0.9, ["split_across_pause"])
                 for i, w in enumerate(ln.words)] for ln in lines]

    monkeypatch.setattr(media, "decode", decode)
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", lambda d, *a, **k: (d / "karaoke.tmp.mp4").write_bytes(b"mp4"))
    monkeypatch.setattr(separate, "separate", lambda song, cache, model, report=None, separator=None: (
        write_audio(cache / "inst.wav"), write_audio(cache / "voc.wav")))
    monkeypatch.setattr(vad, "pauses", lambda vocals, sr: [])
    monkeypatch.setattr(align, "align", aligned)
    with TestClient(create_app(tmp_path / "data")) as c:
        yield c


@pytest.fixture
def review_command(tmp_path, monkeypatch):
    """Make KARAOKE_LLM_CMD a fake: it prints `out`, complains `err` and exits `code`."""

    def use(out="", err="", code=0, sleep=0):
        script = tmp_path / "fake_review.py"
        script.write_text("import sys, time\nsys.stdin.read()\n"
                          f"time.sleep({sleep!r})\nprint({out!r}, end='')\n"
                          f"print({err!r}, end='', file=sys.stderr)\nsys.exit({code!r})\n")
        monkeypatch.setenv("KARAOKE_LLM_CMD", shlex.join([sys.executable, str(script)]))

    return use


def make(client, **extra):
    """A karaoke made with the review on, as the list sees it."""
    job_id = submit(client, llm_review="true", **extra).json()["id"]
    wait(client, job_id)
    return next(j for j in client.get("/jobs").json() if j["id"] == job_id)


def test_missing_command_still_makes_the_video_and_says_why(client, monkeypatch):
    monkeypatch.setenv("KARAOKE_LLM_CMD", "no-such-review-command -p")
    j = make(client)
    assert j["status"] == "done" and "karaoke.mp4" in j["files"]
    assert j["review_skipped"] == "AI review command not found: no-such-review-command"


def claude_json(**fields):
    """What `claude -p --output-format json` prints (CLI 2.1: errors keep subtype "success")."""
    return json.dumps({"type": "result", "subtype": "success", "is_error": True, **fields})


@pytest.mark.parametrize("answer,reason", [
    # a login or usage limit error: the reason is on stdout, stderr is empty
    (dict(out=claude_json(result="Not logged in · Please run /login"), code=1), "Not logged in · Please run /login"),
    # the same printed as the result of a run that exits 0
    (dict(out=claude_json(result="You've hit your limit · resets 3pm")), "You've hit your limit · resets 3pm"),
    # error subtypes have no result, only a list of errors or nothing
    (dict(out=claude_json(subtype="error_during_execution", errors=["connection lost"]), code=1), "connection lost"),
    (dict(out=claude_json(subtype="error_max_turns"), code=1), "error_max_turns"),
    # any other command says it on stderr, stdout or not at all
    (dict(err="token expired\n", code=1), "token expired"),
    (dict(out="quota exceeded\n", code=2), "quota exceeded"),
    (dict(code=3), "exit status 3"),
])
def test_failed_command_still_makes_the_video_and_says_why(client, review_command, answer, reason):
    review_command(**answer)
    j = make(client)
    assert j["status"] == "done" and "karaoke.mp4" in j["files"]
    assert j["review_skipped"].endswith(reason) and reason


def test_command_that_times_out_still_makes_the_video_and_says_why(client, review_command, monkeypatch):
    monkeypatch.setattr(review, "TIMEOUT", 0.2)
    review_command(sleep=5)
    j = make(client)
    assert j["status"] == "done" and "karaoke.mp4" in j["files"]
    assert j["review_skipped"] == "AI review command timed out"


def test_command_that_cannot_be_executed_still_makes_the_video_and_says_why(client, tmp_path, monkeypatch):
    script = tmp_path / "not-executable"
    script.write_text("")
    monkeypatch.setenv("KARAOKE_LLM_CMD", str(script))
    j = make(client)
    assert j["status"] == "done" and "karaoke.mp4" in j["files"]
    assert "Permission denied" in j["review_skipped"]


@pytest.mark.parametrize("answer", [
    "sorry, I can't help with that",
    claude_json(is_error=False, result='{"lines": [{"text": "other words"}], "fixes": [{"id": "L0W0", "start": 9}]}'),
])
def test_rejected_proposal_is_not_a_skipped_review(client, review_command, answer):
    review_command(out=answer)
    j = make(client)
    assert any("rejected" in c for c in j["changes"])
    assert j["review_skipped"] is None


def test_no_review_asked_is_not_a_skipped_review(client, monkeypatch):
    monkeypatch.setenv("KARAOKE_LLM_CMD", "no-such-review-command")
    job_id = submit(client).json()["id"]  # the API default is off
    j = wait(client, job_id)
    assert j["options"]["llm_review"] is False and j["review_skipped"] is None
