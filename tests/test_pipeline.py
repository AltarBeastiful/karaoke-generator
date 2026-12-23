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


def test_break_bar_off_removes_the_bar_and_keeps_the_lyrics_around_it(rerender):
    on = rerender({"break_bar": True})
    off = rerender({"break_bar": False})
    assert ",BreakBar," in on and ",BreakBar," not in off
    # without a bar the second section's lyrics come up 5 s before its first word (25 s), not 2 s
    assert "0:00:23.00,0:00:30.10,Lyric" in on and "0:00:20.00,0:00:30.10,Lyric" in off
    assert "instrumental" in off
