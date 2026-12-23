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


@pytest.mark.parametrize("flags,expected", [([], "htdemucs"), (["--model", "duality"], "duality")])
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
