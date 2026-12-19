import shutil

import pytest
import soundfile as sf

from karaoke import media, subtitles

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def test_background_default_and_image(tmp_path):
    from PIL import Image

    media.make_background(tmp_path / "bg.png", (320, 180))
    assert Image.open(tmp_path / "bg.png").size == (320, 180)
    Image.new("RGB", (100, 400), (200, 50, 50)).save(tmp_path / "up.jpg")
    media.make_background(tmp_path / "bg2.png", (320, 180), tmp_path / "up.jpg")
    assert Image.open(tmp_path / "bg2.png").size == (320, 180)


@needs_ffmpeg
def test_decode_and_render_small_video(tmp_path, tone, doc):
    audio, sr = tone
    sf.write(tmp_path / "in.flac", audio, sr)
    d = media.decode(tmp_path / "in.flac", tmp_path / "song.wav", max_seconds=60)
    assert abs(d - 6.0) < 0.1
    shutil.copy(tmp_path / "song.wav", tmp_path / "instrumental.wav")
    shutil.copy(tmp_path / "song.wav", tmp_path / "vocals.wav")
    doc["duration"] = 6.0
    for ln in doc["lines"]:
        for w in ln["words"]:
            w["start"], w["end"] = round(w["start"] / 4, 3), round(w["end"] / 4, 3)
    media.make_background(tmp_path / "bg.png", (640, 360))
    (tmp_path / "k.ass").write_text(subtitles.build_ass(doc))
    media.render_video(tmp_path, "bg.png", "k.ass", "instrumental.wav", "vocals.wav", "out.mp4", 6.0,
                       guide_vocal=0.15, preset="ultrafast")
    assert abs(media.probe_duration(tmp_path / "out.mp4") - 6.0) < 0.2


@needs_ffmpeg
def test_decode_rejects_too_long(tmp_path, tone):
    audio, sr = tone
    sf.write(tmp_path / "in.wav", audio, sr)
    with pytest.raises(media.MediaError, match="longer"):
        media.decode(tmp_path / "in.wav", tmp_path / "song.wav", max_seconds=3)
