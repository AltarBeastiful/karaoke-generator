"""The lyric finder: works out a song's artist and title and looks its lyrics up on LRCLIB.

Only the artist and title are sent to LRCLIB. Only the words are used: LRCLIB's line
timings belong to one particular recording, and the alignment does all the timing.
"""
from __future__ import annotations

import json
import re
import time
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


def guess(tags: dict[str, str], filename: str) -> tuple[str, str, bool]:
    """(artist, title, guessed) from the file's tags, else from its "Artist - Title" name.
    "guessed": both were split from one text and no artist tag says which side is which."""
    artist = _CHANNEL.sub("", tags.get("artist", "")).strip()
    title = _clean(tags.get("title", ""))
    from_name = not title
    if from_name:
        title = _from_name(filename)
    guessed = False
    parts = _DASH.split(title, maxsplit=1)
    if len(parts) == 2:
        left, right = parts
        a = _key(artist)

        def is_artist(side):
            b = _key(side)
            return bool(a and b and (a in b or b in a))

        # a video title often repeats the artist, on either side; a file name usually leads with it
        if is_artist(left):
            artist, title = left, right
        elif is_artist(right):
            artist, title = right, left
        elif not a or from_name:
            artist, title, guessed = left, right, True
    if not artist:
        # a tagged title without an artist: the file name may give it, if it names this song
        parts = _DASH.split(_from_name(filename), maxsplit=1)
        if len(parts) == 2 and _key(parts[1]) == _key(title):
            artist = parts[0]
    return artist, title, guessed


_wait_until = 0.0  # LRCLIB said "429 Too Many Requests": nothing is asked of it before then


def _busy() -> FinderError:
    return FinderError(f"the lyrics service is busy: try again in {max(1, round(_wait_until - time.monotonic()))} s")


def _get(params: dict[str, str]) -> list[dict]:
    global _wait_until
    if time.monotonic() < _wait_until:
        raise _busy()
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "karaoke-generator"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code != 429:
            raise FinderError(f"could not reach the lyrics service: {e}") from e
        after = e.headers.get("Retry-After", "")
        _wait_until = time.monotonic() + (int(after) if after.isdigit() else 60)
        raise _busy() from e
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise FinderError(f"could not reach the lyrics service: {e}") from e


def either_order(artist: str, title: str,
                 fetch: Callable[[dict], list[dict]] | None = None) -> tuple[str, str, Callable[[dict], list[dict]]]:
    """For names split from one text: the order LRCLIB has more lyrics under, the given one on a tie.
    Also a `fetch` for `search` that does not ask for that order again."""
    fetch = fetch or _get
    given = {"track_name": title, "artist_name": artist}
    swapped = {"track_name": artist, "artist_name": title}
    found = fetch(given)
    other = fetch(swapped)
    if len(other) > len(found):
        artist, title, given, found = title, artist, swapped, other
    return artist, title, lambda params: found if params == given else fetch(params)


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
