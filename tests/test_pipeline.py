import json

import pytest

from karaoke import media, pipeline

from .conftest import make_doc


def long_break_doc():
    doc = make_doc(duration=40.0)
    for ln in doc["lines"][2:]:
        for w in ln["words"]:
            w["start"] += 12
            w["end"] += 12
    return doc


@pytest.fixture
def rerender(tmp_path, monkeypatch):
    """Re-render a saved job without ffmpeg; returns the subtitles it would burn in."""
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", lambda d, *a, **k: (d / "karaoke.tmp.mp4").write_bytes(b"mp4"))

    def go(options):
        (tmp_path / "options.json").write_text(json.dumps(options))
        pipeline.render(tmp_path, long_break_doc())
        return (tmp_path / "karaoke.ass").read_text(encoding="utf-8")

    return go


def test_job_saved_before_the_option_existed_gets_a_break_bar(rerender):
    assert ",BreakBar," in rerender({"title": "T"})


def test_break_bar_off_removes_the_bar_and_nothing_else(rerender):
    on = rerender({"break_bar": True})
    off = rerender({"break_bar": False})
    assert off == "".join(l for l in on.splitlines(True) if ",BreakBar," not in l)
    assert "instrumental" in off
