"""Cache clean-up, seen through the API and what is left on disk."""
import threading
import time

import pytest
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .test_api import submit, wait

DAY = 24 * 3600


def stub_app(data, gate, **kwargs):
    """The lyrics say how processing goes: "broken" fails before the video, "late" after it."""

    def run(job_id, d, progress):
        (d / "song.wav").write_bytes(b"decoded")
        gate.wait(5)
        lyrics = (d / "lyrics.txt").read_text()
        if "broken" in lyrics:
            raise RuntimeError("boom")
        (d / "karaoke.mp4").write_bytes(b"mp4")
        if "late" in lyrics:
            raise RuntimeError("boom")

    return create_app(data, run=run, rerender=run, **kwargs)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    gate = threading.Event()
    gate.set()
    with TestClient(stub_app(tmp_path, gate)) as c:
        c.gate = gate
        yield c
        gate.set()


def folder(client, job_id):
    return client.app.state.store.dir(job_id)


def made(client, lyrics="hello"):
    return wait(client, submit(client, lyrics=lyrics).json()["id"])["id"]


@pytest.mark.parametrize("lyrics", ["hello", "broken"])
def test_the_decoded_copy_goes_when_processing_ends(client, lyrics):
    assert not (folder(client, made(client, lyrics)) / "song.wav").exists()


def clean_up(client, days_later=0):
    client.app.state.store.clean_up(now=time.time() + days_later * DAY)


def run_out_of_room(client_or_store):
    """A clean-up with no room for any tracks."""
    store = getattr(client_or_store, "app", None)
    store = store.state.store if store else client_or_store
    room, store.max_bytes = store.max_bytes, 0
    store.clean_up()
    store.max_bytes = room


def test_clean_up_removes_a_decoded_copy_left_behind_earlier(client):
    job_id = made(client)
    (folder(client, job_id) / "song.wav").write_bytes(b"left over")
    clean_up(client)
    assert not (folder(client, job_id) / "song.wav").exists()
    assert client.get(f"/jobs/{job_id}").status_code == 200


def test_a_failed_karaoke_with_no_video_is_removed_after_7_days(client):
    job_id = made(client, "broken")
    d = folder(client, job_id)
    clean_up(client, days_later=6.9)
    assert client.get(f"/jobs/{job_id}").json()["status"] == "failed"
    clean_up(client, days_later=7.1)
    assert client.get(f"/jobs/{job_id}").status_code == 404
    assert not d.exists()


@pytest.mark.parametrize("lyrics,status", [("hello", "done"), ("late", "failed")])
def test_a_karaoke_with_a_video_is_never_removed(client, lyrics, status):
    job_id = made(client, lyrics)
    clean_up(client, days_later=1000)
    j = client.get(f"/jobs/{job_id}").json()
    assert j["status"] == status and "karaoke.mp4" in j["files"]


def test_queued_and_running_karaoke_are_never_touched(client):
    client.gate.clear()
    running, queued = (submit(client, lyrics="broken").json()["id"] for _ in range(2))
    d = folder(client, running)
    for _ in range(100):
        if (d / "song.wav").exists():
            break
        time.sleep(0.05)
    (folder(client, queued) / "song.wav").write_bytes(b"left over")
    clean_up(client, days_later=1000)
    for job_id, status in ((running, "running"), (queued, "queued")):
        assert client.get(f"/jobs/{job_id}").json()["status"] == status
        assert (folder(client, job_id) / "song.wav").exists()


def test_the_failed_age_is_a_server_setting(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    monkeypatch.setenv("KARAOKE_FAILED_DAYS", "2")
    gate = threading.Event()
    gate.set()
    with TestClient(stub_app(tmp_path, gate)) as c:
        job_id = made(c, "broken")
        clean_up(c, days_later=1.9)
        assert c.get(f"/jobs/{job_id}").status_code == 200
        clean_up(c, days_later=2.1)
        assert c.get(f"/jobs/{job_id}").status_code == 404


def gone(path):
    for _ in range(100):
        if not path.exists():
            return True
        time.sleep(0.05)
    return False


def test_clean_up_runs_at_startup_and_then_periodically(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    gate = threading.Event()
    gate.set()
    with TestClient(stub_app(tmp_path, gate)) as c:
        job_id = made(c)
    at_startup = folder(c, job_id) / "song.wav"
    at_startup.write_bytes(b"left over")
    with TestClient(stub_app(tmp_path, gate, clean_every=0.05)) as c:
        assert gone(at_startup)
        at_startup.write_bytes(b"left over again")
        assert gone(at_startup)
