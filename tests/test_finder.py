import shutil
import subprocess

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
    assert finder.guess(tags, filename) == expected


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
