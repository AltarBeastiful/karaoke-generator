"""Clearing old vocals and instrumental, and rebuilding them, seen through the API and the disk."""
import hashlib
import json
import os
import threading
import time

import pytest
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .conftest import make_doc
from .test_api import submit, wait
from .test_cleanup import DAY, clean_up

STEMS = ("instrumental.wav", "vocals.wav")


def separate(job_dir):
    """What separation leaves on disk: a cache entry per distinct song, linked into the karaoke's folder."""
    song = next(job_dir.glob("input.*")).read_bytes()
    entry = job_dir.parents[1] / "stems" / f"model-{hashlib.sha256(song).hexdigest()[:8]}"
    entry.mkdir(exist_ok=True)
    for name in STEMS:
        if not (entry / name).exists():
            (entry / name).write_bytes(b"RIFF")
        (job_dir / name).unlink(missing_ok=True)
        os.link(entry / name, job_dir / name)


class Stubs:
    def __init__(self):
        self.gate = threading.Event()  # clear it to hold processing
        self.gate.set()
        self.rebuilds = 0
        self.rebuild_error = None

    def run(self, job_id, d, progress):
        self.gate.wait(5)
        separate(d)
        (d / "timing.json").write_text(json.dumps(make_doc()))
        (d / "lyrics_used.txt").write_text("hello")
        (d / "karaoke.ass").write_text("ass")
        (d / "background.png").write_bytes(b"png")
        (d / "karaoke.mp4").write_bytes(b"mp4")

    def rerender(self, job_id, d, progress):
        self.gate.wait(5)

    def rebuild(self, job_id, d, progress):
        self.gate.wait(5)
        self.rebuilds += 1
        if self.rebuild_error:
            raise RuntimeError(self.rebuild_error)
        separate(d)

    def app(self, data):
        return create_app(data, run=self.run, rerender=self.rerender, rebuild=self.rebuild)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    stubs = Stubs()
    with TestClient(stubs.app(tmp_path)) as c:
        c.stubs, c.data = stubs, tmp_path
        yield c
        stubs.gate.set()


def made(client, song=b"ID3one"):
    r = client.post("/jobs", data={"lyrics": "hello", "rights_confirmed": "true"},
                    files={"audio": ("song.mp3", song, "audio/mpeg")})
    return wait(client, r.json()["id"])["id"]


def files(client, job_id):
    return set(client.get(f"/jobs/{job_id}").json()["files"])


def cache(client):
    return sorted(p.name for p in (client.data / "stems").iterdir())


def test_vocals_and_instrumental_unused_for_30_days_are_cleared(client):
    job_id = made(client)
    clean_up(client, days_later=29.9)
    assert files(client, job_id) >= set(STEMS) and cache(client)
    clean_up(client, days_later=30.1)
    assert not files(client, job_id) & set(STEMS)
    assert cache(client) == []


def test_everything_else_is_kept(client):
    job_id = made(client)
    d = client.app.state.store.dir(job_id)
    before = {p.name for p in d.iterdir()}
    clean_up(client, days_later=1000)
    assert {p.name for p in d.iterdir()} == before - set(STEMS)


def aged(client, job_id, days):
    """As if the karaoke had last been used `days` ago."""
    d = client.app.state.store.dir(job_id)
    job = json.loads((d / "job.json").read_text())
    job.update(used=job["used"] - days * DAY, updated=job["updated"] - days * DAY)
    (d / "job.json").write_text(json.dumps(job))


def preview(client, job_id):
    return client.get(f"/jobs/{job_id}/player")


def save_timing(client, job_id):
    r = client.put(f"/jobs/{job_id}/timing", json=client.get(f"/jobs/{job_id}/timing").json())
    assert r.status_code == 202, r.text
    wait(client, job_id)


@pytest.mark.parametrize("use", [preview, save_timing])
def test_using_a_karaoke_restarts_its_30_days(client, use):
    job_id = made(client)
    aged(client, job_id, 25)
    use(client, job_id)
    clean_up(client, days_later=29)
    assert files(client, job_id) >= set(STEMS)


def test_listing_and_downloading_do_not_restart_the_30_days(client):
    job_id = made(client)
    aged(client, job_id, 25)
    client.get("/jobs")
    client.get(f"/jobs/{job_id}")
    for name in ("karaoke.mp4", "instrumental.wav"):
        assert client.get(f"/jobs/{job_id}/files/{name}").status_code == 200
    clean_up(client, days_later=6)
    assert not files(client, job_id) & set(STEMS)


def test_a_shared_cache_entry_is_kept_while_any_of_its_karaoke_was_used_recently(client):
    first, second = made(client), made(client)
    aged(client, first, 100)
    clean_up(client, days_later=29)
    assert len(cache(client)) == 1
    assert files(client, first) >= set(STEMS) and files(client, second) >= set(STEMS)
    clean_up(client, days_later=31)
    assert cache(client) == []
    assert not (files(client, first) | files(client, second)) & set(STEMS)


def test_deleting_a_karaoke_frees_its_cache_entry_unless_another_shares_it(client):
    first, second, other = made(client), made(client), made(client, song=b"ID3two")
    assert len(cache(client)) == 2
    assert client.delete(f"/jobs/{first}").status_code == 204
    assert len(cache(client)) == 2
    assert client.delete(f"/jobs/{second}").status_code == 204
    assert len(cache(client)) == 1
    assert client.delete(f"/jobs/{other}").status_code == 204
    assert cache(client) == []


def test_the_cache_age_is_a_server_setting(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    monkeypatch.setenv("KARAOKE_CACHE_DAYS", "2")
    with TestClient(Stubs().app(tmp_path)) as c:
        job_id = made(c)
        clean_up(c, days_later=1.9)
        assert files(c, job_id) >= set(STEMS)
        clean_up(c, days_later=2.1)
        assert not files(c, job_id) & set(STEMS)


# ------------------------------------------------------------------ rebuilding
def cleared(client):
    job_id = made(client)
    clean_up(client, days_later=31)
    assert not files(client, job_id) & set(STEMS)
    return job_id


def kept_files(client, job_id):
    d = client.app.state.store.dir(job_id)
    return {n: (d / n).read_bytes() for n in ("timing.json", "karaoke.mp4")}


def test_opening_the_preview_of_a_cleared_karaoke_rebuilds_it(client):
    job_id = cleared(client)
    before = kept_files(client, job_id)
    client.stubs.gate.clear()
    assert preview(client, job_id).status_code == 200
    j = client.get(f"/jobs/{job_id}").json()
    assert j["action"] == "rebuild" and j["status"] in ("queued", "running")
    assert preview(client, job_id).status_code == 200  # a second look queues nothing more
    client.stubs.gate.set()
    assert wait(client, job_id)["status"] == "done"
    assert files(client, job_id) >= set(STEMS) and len(cache(client)) == 1
    assert kept_files(client, job_id) == before
    assert client.stubs.rebuilds == 1


def test_opening_the_preview_of_a_karaoke_with_its_files_rebuilds_nothing(client):
    job_id = made(client)
    preview(client, job_id)
    assert client.get(f"/jobs/{job_id}").json()["action"] == "run"
    assert client.stubs.rebuilds == 0


def test_a_failed_rebuild_says_why_and_can_be_retried(client):
    job_id = cleared(client)
    before = kept_files(client, job_id)
    client.stubs.rebuild_error = "out of memory"
    preview(client, job_id)
    j = wait(client, job_id)
    assert j["status"] == "failed" and "out of memory" in j["error"]
    clean_up(client, days_later=1000)
    assert kept_files(client, job_id) == before
    client.stubs.rebuild_error = None
    preview(client, job_id)
    assert wait(client, job_id)["status"] == "done"
    assert files(client, job_id) >= set(STEMS)


def test_a_rebuild_does_not_hide_that_the_last_render_failed(client):
    job_id = made(client)
    client.app.state.store.update(job_id, status="failed", action="render", error="RuntimeError: no disk")
    clean_up(client, days_later=31)
    client.stubs.rebuild_error = "boom"
    preview(client, job_id)
    wait(client, job_id)
    client.stubs.rebuild_error = None
    preview(client, job_id)
    for _ in range(100):
        j = client.get(f"/jobs/{job_id}").json()
        if j["action"] == "render":
            break
        time.sleep(0.05)
    assert (j["status"], j["error"]) == ("failed", "RuntimeError: no disk")
    assert files(client, job_id) >= set(STEMS)


def test_a_rebuild_interrupted_by_a_restart_is_queued_again(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    stubs = Stubs()
    with TestClient(stubs.app(tmp_path)) as c:
        job_id = cleared(c)
        stubs.gate.clear()
        preview(c, job_id)
        job_file = c.app.state.store.dir(job_id) / "job.json"
        interrupted = job_file.read_text()
        stubs.gate.set()
        wait(c, job_id)
        clean_up(c, days_later=31)
    job_file.write_text(interrupted)  # as a restart finds it: still pending
    with TestClient(Stubs().app(tmp_path)) as c:
        assert wait(c, job_id)["status"] == "done"
        assert files(c, job_id) >= set(STEMS)


def test_the_rebuild_separates_the_uploaded_song_again_and_nothing_else(tmp_path, monkeypatch):
    from karaoke import media, separate as separation

    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)

    def from_cache(song, cache_dir, model, report=None, separator=None):
        entry = cache_dir / "model-abc"
        entry.mkdir(exist_ok=True)
        for name in STEMS:
            (entry / name).write_bytes(song.read_bytes())
        return entry / STEMS[0], entry / STEMS[1]

    monkeypatch.setattr(media, "decode", lambda src, dst, limit: dst.write_bytes(src.read_bytes()) and 10.0)
    monkeypatch.setattr(separation, "separate", from_cache)
    stubs = Stubs()
    with TestClient(create_app(tmp_path, run=stubs.run, rerender=stubs.rerender)) as c:
        job_id = made(c)
        clean_up(c, days_later=31)
        before = kept_files(c, job_id)
        preview(c, job_id)
        assert wait(c, job_id)["status"] == "done"
        d = c.app.state.store.dir(job_id)
        assert (d / "vocals.wav").read_bytes() == b"ID3one"
        assert not (d / "song.wav").exists()
        assert kept_files(c, job_id) == before


def test_a_clean_up_during_a_timing_save_leaves_the_stems_for_the_render(client, monkeypatch):
    from karaoke import pipeline

    job_id = made(client)
    aged(client, job_id, 25)
    write, cleaning = pipeline.write_timing, []

    def write_while_cleaning_up(d, doc):
        cleaning.append(threading.Thread(target=clean_up, args=(client,), kwargs={"days_later": 6}))
        cleaning[0].start()
        cleaning[0].join(0.5)  # it has to wait for the save to finish
        write(d, doc)

    monkeypatch.setattr(pipeline, "write_timing", write_while_cleaning_up)
    client.stubs.gate.clear()
    r = client.put(f"/jobs/{job_id}/timing", json=client.get(f"/jobs/{job_id}/timing").json())
    assert r.status_code == 202, r.text
    cleaning[0].join(5)
    assert files(client, job_id) >= set(STEMS)


# ------------------------------------------------------------ the real cache
@pytest.fixture
def separating(tmp_path, monkeypatch):
    """An app whose karaoke go through the real separate_song, with decoding and the model replaced.
    Clear `linking` to hold a separation that has found its cache entry but not yet linked it."""
    from karaoke import media, pipeline, separate as separation

    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    linking, found = threading.Event(), threading.Event()
    linking.set()

    def from_cache(song, cache_dir, model, report=None, separator=None):
        entry = cache_dir / separation.cache_key(song)
        entry.mkdir(exist_ok=True)
        for name in STEMS:
            if not (entry / name).exists():
                (entry / name).write_bytes(song.read_bytes())
        found.set()
        linking.wait(5)
        return entry / STEMS[0], entry / STEMS[1]

    monkeypatch.setattr(media, "decode", lambda src, dst, limit: dst.write_bytes(src.read_bytes()) and 10.0)
    monkeypatch.setattr(separation, "separate", from_cache)

    def run(d, cache_dir, progress, lock=None, separator=None):
        pipeline.separate_song(d, cache_dir, progress, lock)
        (d / "karaoke.mp4").write_bytes(b"mp4")
        return {"review": [], "changes": []}

    monkeypatch.setattr(pipeline, "run", run)
    with TestClient(create_app(tmp_path)) as c:
        c.data, c.linking, c.found = tmp_path, linking, found
        yield c
        linking.set()


def test_deleting_a_karaoke_does_not_fail_an_identical_one_being_made(separating):
    client = separating
    first = made(client)
    client.linking.clear()
    client.found.clear()
    r = client.post("/jobs", data={"lyrics": "hello", "rights_confirmed": "true"},
                    files={"audio": ("song.mp3", b"ID3one", "audio/mpeg")})
    second = r.json()["id"]
    assert client.found.wait(5)
    assert client.delete(f"/jobs/{first}").status_code == 204
    client.linking.set()
    assert wait(client, second)["status"] == "done"
    assert files(client, second) >= set(STEMS)


def test_deleting_frees_the_cache_entry_where_hard_links_are_not_possible(separating, monkeypatch):
    def no_links(src, dst):
        raise OSError("not supported")

    monkeypatch.setattr(os, "link", no_links)
    client = separating
    first, second = made(client), made(client)
    assert client.delete(f"/jobs/{first}").status_code == 204
    assert len(cache(client)) == 1
    assert client.delete(f"/jobs/{second}").status_code == 204
    assert cache(client) == []
