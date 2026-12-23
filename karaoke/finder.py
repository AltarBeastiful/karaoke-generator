"""The lyric finder: works out a song's artist and title and looks its lyrics up on LRCLIB.

Only the artist and title leave this machine. Only the words are used: LRCLIB's line
timings belong to one particular recording, and the alignment does all the timing.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

URL = "https://lrclib.net/api/search"
TIMEOUT = 20
MAX_MATCHES = 8
SAME_RECORDING = 5  # seconds two copies of one recording may differ by

# "(Official Video)", "[HD]", "(Remastered 2011)": about the upload, not the song
_NOISE = re.compile(
    r"\s*[\[(][^\])]*\b(official|video|audio|lyrics?|visuali[sz]er|remaster(ed)?|hd|hq|4k|mv)\b[^\])]*[\])]",
    re.IGNORECASE,
)
_VIDEO_ID = re.compile(r"\s*\[[\w-]{11}\]$")  # yt-dlp's default file names end with it
_TRACK_NO = re.compile(r"^\s*(\d{1,2}\s*[.)]|0\d\s*-?)\s+")
_REMASTER = re.compile(r"\s+[-–—]\s+(\d{4}\s+)?remaster(ed)?(\s+\d{4})?$", re.IGNORECASE)
_CHANNEL = re.compile(r"\s*(-\s*topic|vevo|official)\s*$", re.IGNORECASE)
_DASH = re.compile(r"\s+[-–—]\s+")


class FinderError(RuntimeError):
    pass


def _clean(s: str) -> str:
    s = _REMASTER.sub("", _NOISE.sub("", _VIDEO_ID.sub("", s.strip())))
    return " ".join(s.split())


def _key(s: str) -> str:
    return "".join(c for c in s.casefold() if c.isalnum())


def _from_name(filename: str) -> str:
    stem = Path(filename).stem
    if " " not in stem:
        stem = stem.replace("_", " ")
    return _clean(_TRACK_NO.sub("", stem))


def guess(tags: dict[str, str], filename: str) -> tuple[str, str]:
    """(artist, title) from the file's tags, else from its "Artist - Title" name."""
    artist = _CHANNEL.sub("", tags.get("artist", "")).strip()
    title = _clean(tags.get("title", ""))
    from_name = not title
    if from_name:
        title = _from_name(filename)
    parts = _DASH.split(title, maxsplit=1)
    if len(parts) == 2:
        left, right = parts
        a, b = _key(artist), _key(left)
        # a video title often repeats the artist; a file name leads with it
        if not a or from_name or a in b or b in a:
            artist, title = left, right
    if not artist:
        # a tagged title without an artist: the file name may give it, if it names this song
        parts = _DASH.split(_from_name(filename), maxsplit=1)
        if len(parts) == 2 and _key(parts[1]) == _key(title):
            artist = parts[0]
    return artist, title


def _get(params: dict[str, str]) -> list[dict]:
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "karaoke-generator"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise FinderError(f"could not reach the lyrics service: {e}") from e


def search(artist: str, title: str, duration: float | None = None,
           fetch: Callable[[dict], list[dict]] | None = None) -> list[dict]:
    """Lyrics that could be this song's: those under its name first, then by closeness to the
    audio's duration. A match is "exact" when it can be used without being picked by hand."""
    artist, title = artist.strip(), title.strip()
    if not title:
        return []
    fetch = fetch or _get
    params = {"track_name": title}
    if artist:
        params["artist_name"] = artist

    def usable(found):
        return [e for e in found if not e.get("instrumental") and (e.get("plainLyrics") or "").strip()]

    found = usable(fetch(params)) or usable(fetch({"q": f"{artist} {title}".strip()}))
    def named(e):
        ours, theirs = _key(artist), _key(e.get("artistName") or "")
        return bool(ours and theirs and (ours in theirs or theirs in ours)
                    and _key(_clean(e.get("trackName") or "")) == _key(title))

    def off(e):
        return abs((e.get("duration") or 0) - duration) if duration else 0

    found.sort(key=lambda e: (not named(e), off(e)))
    matches, seen = [], set()
    for e in found:
        text = e["plainLyrics"].strip()
        if _key(text) in seen:
            continue
        seen.add(_key(text))
        matches.append({"title": e.get("trackName") or "", "artist": e.get("artistName") or "",
                        "album": e.get("albumName") or "", "duration": e.get("duration"), "lyrics": text,
                        "exact": named(e) and off(e) <= SAME_RECORDING})
    return matches[:MAX_MATCHES]
