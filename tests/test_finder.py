import shutil
import subprocess

import urllib.error

import pytest

from karaoke import finder, media


@pytest.mark.parametrize("tags,filename,expected", [
    ({"artist": "Queen", "title": "Bohemian Rhapsody"}, "x.mp3", ("Queen", "Bohemian Rhapsody")),
    ({}, "Queen - Bohemian Rhapsody.mp3", ("Queen", "Bohemian Rhapsody")),
    # the default file name of yt-dlp and its wrappers
    ({}, "Queen - Bohemian Rhapsody (Official Video Remastered) [fJ9rUzIMcZQ].m4a", ("Queen", "Bohemian Rhapsody")),
    ({}, "01. Bohemian Rhapsody.flac", ("", "Bohemian Rhapsody")),
    ({}, "Queen_-_Bohemian_Rhapsody.mp3", ("Queen", "Bohemian Rhapsody")),
    # video metadata: the channel as artist, "Artist - Title" as title
    ({"artist": "Queen Official", "title": "Queen – Bohemian Rhapsody (Official Video)"}, "a.mp3",
     ("Queen", "Bohemian Rhapsody")),
    ({"artist": "Queen - Topic", "title": "Bohemian Rhapsody - Remastered 2011"}, "a.mp3",
     ("Queen", "Bohemian Rhapsody")),
    # a title tag alone: the artist comes from the file name, if it names the same song
    ({"title": "Bohemian Rhapsody"}, "Queen - Bohemian Rhapsody.mp3", ("Queen", "Bohemian Rhapsody")),
    ({"title": "Bohemian Rhapsody"}, "My Mix - Track 4.mp3", ("", "Bohemian Rhapsody")),
    # brackets that are part of the title stay
    ({"artist": "Simple Minds", "title": "Don't You (Forget About Me)"}, "a.mp3",
     ("Simple Minds", "Don't You (Forget About Me)")),
])
def test_guess(tags, filename, expected):
    assert finder.guess(tags, filename)[:2] == expected


def entry(lyrics="la la", duration=200.0, **extra):
    return {"trackName": "Song", "artistName": "Band", "albumName": "Album", "duration": duration,
            "instrumental": False, "plainLyrics": lyrics, **extra}


def test_closest_duration_first_without_duplicates_or_empty_entries():
    found = [entry("one", 250), entry("two", 201), entry("two\n", 230), entry(None),
             entry("x", instrumental=True)]
    matches = finder.search("Band", "Song", 200.0, fetch=lambda params: found)
    assert [(m["lyrics"], m["duration"]) for m in matches] == [("two", 201), ("one", 250)]
    assert matches[0] == {"title": "Song", "artist": "Band", "album": "Album", "duration": 201, "lyrics": "two", "exact": True}


def test_same_name_first_and_exact_only_when_the_recording_fits():
    found = [entry("other band", 200, artistName="Someone"), entry("live", 200, trackName="Song (Live)"),
             entry("right", 204), entry("long edit", 260)]
    matches = finder.search("Band", "Song", 200.0, fetch=lambda p: found)
    assert [(m["lyrics"], m["exact"]) for m in matches] == [
        ("right", True), ("long edit", False), ("other band", False), ("live", False)]
    assert not finder.search("", "Song", 200.0, fetch=lambda p: found)[0]["exact"]


def test_falls_back_to_a_free_text_search():
    asked = []

    def fetch(params):
        asked.append(params)
        return [entry()] if "q" in params else []

    assert finder.search("Wrong Channel", "Song", fetch=fetch)
    assert asked == [{"track_name": "Song", "artist_name": "Wrong Channel"}, {"q": "Wrong Channel Song"}]


def test_no_title_asks_nothing():
    assert finder.search("Band", "  ", fetch=lambda p: pytest.fail("asked")) == []


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("ext", ["mp3", "ogg"])
def test_probe_tags(tmp_path, ext):
    p = tmp_path / f"a.{ext}"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-metadata", "title=Song",
                    "-metadata", "artist=Band", str(p)], check=True)
    tags = media.probe_tags(p)
    assert (tags["title"], tags["artist"]) == ("Song", "Band")


@pytest.mark.parametrize("tags, filename, expected", [
    ({}, "Band - Song.mp3", ("Band", "Song", True)),
    ({"title": "Band - Song (Official Video)"}, "x.mp3", ("Band", "Song", True)),
    ({"artist": "Band", "title": "Band - Song"}, "x.mp3", ("Band", "Song", False)),
    ({"artist": "Band", "title": "Song - Band"}, "x.mp3", ("Band", "Song", False)),
    ({"artist": "Band"}, "Song - Band.mp3", ("Band", "Song", False)),
    ({"artist": "Band", "title": "Song"}, "x.mp3", ("Band", "Song", False)),
    ({}, "Song.mp3", ("", "Song", False)),
])
def test_guess_says_when_the_order_is_only_the_text_s(tags, filename, expected):
    assert finder.guess(tags, filename) == expected


@pytest.mark.parametrize("given, swapped, expected", [(1, 3, ("Song", "Band")), (3, 1, ("Band", "Song")),
                                                      (2, 2, ("Band", "Song"))])
def test_either_order_takes_the_one_with_more_results_and_asks_each_once(given, swapped, expected):
    asked = []

    def fetch(params):
        asked.append(params)
        n = given if params["artist_name"] == "Band" else swapped
        return [{"trackName": params["track_name"], "artistName": params["artist_name"], "plainLyrics": "la"}] * n

    artist, title, again = finder.either_order("Band", "Song", fetch)
    assert (artist, title) == expected
    assert finder.search(artist, title, fetch=again)[0]["artist"] == expected[0]
    assert len(asked) == 2


def test_a_429_is_waited_out(monkeypatch):
    calls = []

    def refuse(req, timeout):
        calls.append(req)
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "30"}, None)

    monkeypatch.setattr(finder, "_wait_until", 0.0)
    monkeypatch.setattr(finder.urllib.request, "urlopen", refuse)
    for _ in range(2):
        with pytest.raises(finder.FinderError, match="try again in 30 s"):
            finder._get({"q": "x"})
    assert len(calls) == 1
