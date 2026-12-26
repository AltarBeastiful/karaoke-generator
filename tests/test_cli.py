import json

import pytest

from karaoke import cli, pipeline


@pytest.mark.parametrize("flags,expected", [([], True), (["--no-break-bar"], False)])
def test_make_break_bar_flag(tmp_path, monkeypatch, flags, expected):
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: {"review": [], "changes": []})
    (tmp_path / "song.mp3").write_bytes(b"ID3fake")
    (tmp_path / "lyrics.txt").write_text("hello there")
    out = tmp_path / "out"
    cli.main(["make", str(tmp_path / "song.mp3"), str(tmp_path / "lyrics.txt"), "-o", str(out), *flags])
    assert json.loads((out / "options.json").read_text())["break_bar"] is expected


@pytest.mark.parametrize("flags,expected", [([], "htdemucs"), (["--model", "resurrection"], "resurrection")])
def test_make_model_flag(tmp_path, monkeypatch, flags, expected):
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: {"review": [], "changes": []})
    (tmp_path / "song.mp3").write_bytes(b"ID3fake")
    (tmp_path / "lyrics.txt").write_text("hello there")
    out = tmp_path / "out"
    cli.main(["make", str(tmp_path / "song.mp3"), str(tmp_path / "lyrics.txt"), "-o", str(out), *flags])
    assert json.loads((out / "options.json").read_text())["model"] == expected


def test_make_refuses_an_unknown_model(tmp_path, capsys):
    with pytest.raises(SystemExit):
        cli.main(["make", "song.mp3", "lyrics.txt", "-o", str(tmp_path), "--model", "kimm"])
    assert "invalid choice: 'kimm'" in capsys.readouterr().err


def test_render_of_a_server_job_folder_is_in_the_saved_key_and_records_it(tmp_path, monkeypatch, doc):
    (tmp_path / "timing.json").write_text(json.dumps(doc))
    (tmp_path / "job.json").write_text(json.dumps({"id": "abc", "key": 3, "video_key": 0}))
    asked = []
    monkeypatch.setattr(pipeline, "render", lambda d, doc, opts=None, progress=None, sound=None: asked.append(sound.semitones))
    cli.main(["render", str(tmp_path)])
    assert asked == [3]
    assert json.loads((tmp_path / "job.json").read_text())["video_key"] == 3
