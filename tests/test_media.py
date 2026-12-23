import shutil
import subprocess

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


def _frame(tmp_path, ass, style, t, background="black"):
    """RGB pixels of what the events of one style draw at time t, at 1920x1080."""
    import numpy as np
    from PIL import Image

    keep = [l for l in ass.splitlines() if not l.startswith("Dialogue:") or f",{style}," in l]
    (tmp_path / "one.ass").write_text("\n".join(keep) + "\n")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={background}:s=1920x1080:r=100",
         "-vf", f"setpts=PTS+{t}/TB,ass=one.ass", "-frames:v", "1", "ink.png"],
        cwd=tmp_path, check=True, timeout=60)
    return np.array(Image.open(tmp_path / "ink.png").convert("RGB")).astype(int)


def _ink(tmp_path, ass, style, t):
    """Boolean mask of the pixels that the events of one style draw at time t."""
    return _frame(tmp_path, ass, style, t).max(axis=2) > 60


@needs_ffmpeg
def test_very_long_line_still_fits_the_screen(tmp_path, doc):
    words = doc["lines"][0]["words"]
    words[-1]["text"] = " ".join(["wonderful"] * 12)
    cols = _ink(tmp_path, subtitles.build_ass(doc), "Lyric", 4.0).any(axis=0).nonzero()[0]
    assert cols.min() > 40 and cols.max() < 1880


@needs_ffmpeg
@pytest.mark.parametrize("line", [0, 1])  # upper and lower slot
def test_countdown_sits_clear_of_the_lyrics_above_the_start_of_its_line(tmp_path, doc, line):
    for ln, text in zip(doc["lines"], ("Ågjpy [quietly] my", "Ågjpy (softly) with")):
        ln["words"][0]["text"] = text  # tall and deep glyphs
    doc["lines"][1:2] = [dict(doc["lines"][1], words=[
        dict(w, start=w["start"] + 4, end=w["end"] + 4) for w in doc["lines"][1]["words"]])]
    first = doc["lines"][line]["words"][0]["start"]  # both lines are on screen and counted in
    ass = subtitles.build_ass(doc)
    t = first - 2.9  # all three dots
    dots = _ink(tmp_path, ass, "Count", t)
    text = _ink(tmp_path, ass, "Lyric", t)
    rows, cols = dots.nonzero()
    # no text within 4 px of any dot
    assert not text[rows.min() - 4:rows.max() + 5, cols.min() - 4:cols.max() + 5].any()
    # above its own line, starting near its left edge
    own = text[rows.max():rows.max() + 100]
    assert own.any() and abs(own.any(axis=0).nonzero()[0].min() - cols.min()) < 60


NO_EDGE = subtitles.Style(outline="#000000")  # the bar's dark edge does not show on black


def _bar(tmp_path, ass, t):
    """(tail, front, brightness along the middle) of the run-up bar at time t; None when nothing shows."""
    light = _frame(tmp_path, ass, "RunUp", t).max(axis=2)
    cols = (light > 6).any(axis=0).nonzero()[0]
    if not cols.size:
        return None
    rows = (light > 6).any(axis=1).nonzero()[0]
    return cols.min(), cols.max() + 1, light[(rows.min() + rows.max()) // 2, cols.min():cols.max() + 1]


@needs_ffmpeg
@pytest.mark.parametrize("text", ["Hello", "And", "wonderful " * 12,
                                  "Whatever turns you on my darling, whatever keeps you up at night"])  # short, and shrunk
def test_run_up_arrives_touching_the_first_letter(tmp_path, doc, text):
    doc["lines"][0]["words"][0]["text"] = text.strip()
    first = doc["lines"][0]["words"][0]["start"]
    ass = subtitles.build_ass(doc, NO_EDGE)
    letters = _ink(tmp_path, ass, "Lyric", first - 0.1)[:270]  # the top line only
    rows = _ink(tmp_path, ass, "RunUp", first).any(axis=1).nonzero()[0]
    _, front, _ = _bar(tmp_path, ass, first)
    gap = letters[rows.min():rows.max() + 1].any(axis=0).nonzero()[0].min() - front
    # measured to the letter's fill: the front edge arrives within its outline
    assert abs(gap) <= subtitles.LYRIC_OUTLINE + 2
    # the whole travel is on screen, from where the tail comes out
    assert _bar(tmp_path, ass, first - 1.2)[0] >= 0 and front - 144 >= 0


@needs_ffmpeg
def test_run_up_slides_to_the_line_then_shrinks_into_it(tmp_path, doc):
    first = doc["lines"][0]["words"][0]["start"]
    ass = subtitles.build_ass(doc, NO_EDGE)
    end = _bar(tmp_path, ass, first)[1]
    origin = end - 144  # where the front sets off from
    # the front travels at one speed; the tail trails 66 px behind, never behind the origin
    for before, front, tail in ((1.2, origin + 29, origin), (0.75, origin + 72, origin + 6),
                                (0.3, end - 29, end - 95)):
        got = _bar(tmp_path, ass, first - before)
        assert got[1] == pytest.approx(front, abs=3), before
        assert got[0] == pytest.approx(tail, abs=8), before  # the very tail is too faint to see
    # it fades in as it enters, and is transparent at its tail and solid at its front
    assert _bar(tmp_path, ass, first - 1.4)[2].max() < 150
    along = _bar(tmp_path, ass, first)[2]
    assert along[:6].mean() < 50 and along[-8:-4].mean() > 230
    assert 80 < along[len(along) // 2] < 180
    # from the word's start the front stays put while the tail catches up, fading out
    lights = [along.max()]
    for after, tail in ((0.2, end - 50), (0.4, end - 33), (0.6, end - 17)):
        got = _bar(tmp_path, ass, first + after)
        assert got[1] == pytest.approx(end, abs=2), after
        assert got[0] == pytest.approx(tail, abs=8), after
        lights.append(got[2].max())
    assert lights == sorted(lights, reverse=True) and lights[-1] < 150
    assert _bar(tmp_path, ass, first + 0.85) is None


@needs_ffmpeg
def test_run_up_is_square_ended_in_the_highlight_colour_with_a_dark_edge(tmp_path, doc):
    first = doc["lines"][0]["words"][0]["start"]
    ass = subtitles.build_ass(doc, subtitles.Style(highlight="#20C0FF"))
    on_black = _frame(tmp_path, ass, "RunUp", first)
    rows, cols = (on_black.max(axis=2) > 60).nonzero()
    top, bottom, right = rows.min(), rows.max(), cols.max()
    assert abs(on_black[(top + bottom) // 2, right - 2] - (0x20, 0xC0, 0xFF)).max() <= 12
    assert on_black[top + 1, right - 2].max() > 180 and on_black[bottom - 1, right - 2].max() > 180  # square corners
    on_white = _frame(tmp_path, ass, "RunUp", first, "white")
    for edge in (on_white[top - 2, right - 4], on_white[bottom + 2, right - 4], on_white[(top + bottom) // 2, right + 2]):
        assert edge.max() < 80  # dark
    assert on_white[top - 8, right - 4].min() > 240  # and thin


@needs_ffmpeg
@pytest.mark.parametrize("rest", ["", " wonderful" * 10])  # full size, and shrunk
def test_run_up_is_as_tall_as_karafuns_next_to_the_capitals(tmp_path, doc, rest):
    doc["lines"][0]["words"][0]["text"] = "HHH" + rest
    first = doc["lines"][0]["words"][0]["start"]
    ass = subtitles.build_ass(doc)
    text = _ink(tmp_path, ass, "Lyric", first - 0.1)[:270]
    left = text.any(axis=0).nonzero()[0].min()
    capital = text[:, left:left + 4].any(axis=1).nonzero()[0]  # the upright of the first H
    bar = _ink(tmp_path, ass, "RunUp", first).any(axis=1).nonzero()[0]
    # KaraFun: an 80 px block beside 76 px capitals
    assert len(bar) / len(capital) == pytest.approx(80 / 76, abs=0.06)
    assert abs((bar.min() + bar.max()) - (capital.min() + capital.max())) <= 8  # level with them
