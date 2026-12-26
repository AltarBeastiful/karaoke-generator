"""The storage limit, seen through the API and what is left on disk."""
import json
import os
import threading

import pytest
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .conftest import make_doc
from .test_api import wait
from .test_cache import STEMS, aged, files
from .test_cleanup import clean_up

MB = 1_000_000
TRACKS = set(STEMS)


def stub_run(job_id, d, progress):
    """A karaoke whose tracks take 2 MB, in the cache of its model and linked into its folder."""
    model = json.loads((d / "options.json").read_text())["model"]
    entry = d.parents[1] / "stems" / f"{model}-{next(d.glob('input.*')).read_bytes()[3:].decode()}"
    entry.mkdir(exist_ok=True)
    for name in STEMS:
        if not (entry / name).exists():
            (entry / name).write_bytes(b"\0" * MB)
        os.link(entry / name, d / name)
    (d / "timing.json").write_text(json.dumps(make_doc()))
    (d / "karaoke.mp4").write_bytes(b"mp4")


def open_app(data, monkeypatch, gb=None, run=stub_run):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    if gb is None:
        monkeypatch.delenv("KARAOKE_STORAGE_GB", raising=False)
    else:
        monkeypatch.setenv("KARAOKE_STORAGE_GB", str(gb))
    return TestClient(create_app(data, better=True, run=run, rerender=lambda *_: None, rebuild=lambda *_: None))


def upload(client, song="one", **data):
    return client.post("/jobs", data={"lyrics": "hello", "rights_confirmed": "true", **data},
                       files={"audio": ("song.mp3", b"ID3" + song.encode(), "audio/mpeg")})


def made(client, song="one", **data):
    return wait(client, upload(client, song, **data).json()["id"])["id"]


def limit(client, gb):
    client.app.state.store.max_bytes = gb * 1e9


def kept(client, *jobs):
    return [files(client, j) >= TRACKS for j in jobs]


def test_tracks_are_kept_for_as_long_as_there_is_room(tmp_path, monkeypatch):
    with open_app(tmp_path, monkeypatch, gb=0.003) as c:
        job = made(c)
        aged(c, job, 1000)
        clean_up(c, days_later=1000)
        assert kept(c, job) == [True]
        limit(c, 0.001)
        clean_up(c)
        assert not files(c, job) & TRACKS
        assert list((tmp_path / "stems").iterdir()) == []


def test_the_current_models_tracks_go_first_then_the_least_recently_used(tmp_path, monkeypatch):
    with open_app(tmp_path, monkeypatch) as c:
        kim_old = made(c, "a", model="kim")
        resurrection = made(c, "b", model="resurrection")
        plain_new = made(c, "c", model="htdemucs")
        plain_old = made(c, "d", model="htdemucs")
        for job, days in ((kim_old, 40), (resurrection, 30), (plain_new, 1), (plain_old, 2)):
            aged(c, job, days)
        jobs = plain_old, plain_new, kim_old, resurrection
        for room, expected in ((0.007, [False, True, True, True]), (0.005, [False, False, True, True]),
                               (0.003, [False, False, False, True]), (0.001, [False] * 4)):
            limit(c, room)
            clean_up(c)
            assert kept(c, *jobs) == expected, room


def test_a_shared_entry_goes_by_its_latest_use_and_counts_once(tmp_path, monkeypatch):
    with open_app(tmp_path, monkeypatch) as c:
        first, second, other = made(c, "a"), made(c, "a"), made(c, "b")
        for job, days in ((first, 50), (second, 1), (other, 10)):
            aged(c, job, days)
        limit(c, 0.0045)  # two entries of 2 MB fit: linked files are not counted twice
        clean_up(c)
        assert kept(c, first, second, other) == [True] * 3
        limit(c, 0.003)
        clean_up(c)
        assert kept(c, first, second, other) == [True, True, False]


class Held:
    """A run that, for the songs named "held...", stops with its tracks in the cache until released."""

    def __init__(self):
        self.started, self.release = threading.Event(), threading.Event()

    def run(self, job_id, d, progress):
        stub_run(job_id, d, progress)
        if next(d.glob("input.*")).read_bytes().startswith(b"ID3held"):
            self.started.set()
            assert self.release.wait(5)


def test_queued_and_running_karaoke_are_left_alone(tmp_path, monkeypatch):
    held = Held()
    with open_app(tmp_path, monkeypatch, run=held.run) as c:
        running = upload(c, "held").json()["id"]
        queued = upload(c, "next").json()["id"]
        assert held.started.wait(5)
        d = c.app.state.store.dir(running)
        # taken from the cache, not yet linked: nothing says whose it is
        taken = tmp_path / "stems" / "htdemucs-taken"
        taken.mkdir()
        (taken / STEMS[0]).write_bytes(b"\0" * MB)
        limit(c, 0)
        clean_up(c, days_later=1000)
        assert all((d / n).exists() for n in STEMS) and taken.exists()
        assert c.get(f"/jobs/{queued}").json()["status"] == "queued"
        held.release.set()
        wait(c, queued)


def test_room_is_made_as_soon_as_a_karaoke_is_done(tmp_path, monkeypatch):
    with open_app(tmp_path, monkeypatch, gb=0.003) as c:
        first = made(c, "a")
        second = made(c, "b")
        assert kept(c, first, second) == [False, True]


def test_uploads_are_refused_once_what_cannot_be_cleared_reaches_the_limit(tmp_path, monkeypatch):
    with open_app(tmp_path, monkeypatch) as c:
        job = made(c, "a")
        (c.app.state.store.dir(job) / "karaoke.mp4").write_bytes(b"\0" * MB)
        limit(c, 0.002)  # the 2 MB of tracks can be cleared, the video cannot
        assert upload(c, "b").status_code == 202
        limit(c, 0.001)
        r = upload(c, "c")
        assert r.status_code == 507, r.text
        assert "delete" in r.json()["detail"].lower()
        assert len(c.get("/jobs").json()) == 2
        clean_up(c, days_later=1000)
        assert "karaoke.mp4" in files(c, job) and c.get(f"/jobs/{job}/timing").status_code == 200
        assert list(c.app.state.store.dir(job).glob("input.*"))


def test_how_much_of_the_limit_is_used(tmp_path, monkeypatch):
    with open_app(tmp_path, monkeypatch) as c:
        empty = c.get("/storage").json()
        assert empty == {"used": 0, "limit": 40_000_000_000}
        made(c)
        assert 2 * MB < c.get("/storage").json()["used"] < 3 * MB


def test_an_upload_makes_room_at_once(tmp_path, monkeypatch):
    held = Held()
    with open_app(tmp_path, monkeypatch, run=held.run) as c:
        done = made(c, "a")
        running = upload(c, "held").json()["id"]
        assert held.started.wait(5)
        limit(c, 0.003)
        upload(c, "next")  # nothing has ended since the limit was passed
        assert kept(c, done) == [False]
        held.release.set()
        wait(c, running)
