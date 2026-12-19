import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .conftest import make_doc


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    calls = {"run": 0, "render": 0}
    gate = threading.Event()
    gate.set()

    def run(job_id, d, progress):
        progress("aligning")
        gate.wait(5)
        calls["run"] += 1
        (d / "instrumental.wav").write_bytes(b"RIFF")
        (d / "timing.json").write_text(json.dumps(make_doc()))
        (d / "karaoke.mp4").write_bytes(b"mp4")
        if "fail" in (d / "lyrics.txt").read_text():
            raise RuntimeError("boom")

    def rerender(job_id, d, progress):
        calls["render"] += 1

    app = create_app(tmp_path, run=run, rerender=rerender)
    with TestClient(app) as c:
        c.calls, c.gate = calls, gate
        yield c


def submit(client, lyrics="hello there\nmy friend", **extra):
    data = {"lyrics": lyrics, "rights_confirmed": "true", "title": "T", **extra}
    return client.post("/jobs", data=data, files={"audio": ("song.mp3", b"ID3fake", "audio/mpeg")})


def wait(client, job_id):
    for _ in range(100):
        j = client.get(f"/jobs/{job_id}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_job_lifecycle_and_files(client):
    r = submit(client)
    assert r.status_code == 202, r.text
    j = wait(client, r.json()["id"])
    assert j["status"] == "done"
    assert set(j["files"]) >= {"karaoke.mp4", "timing.json"}
    assert client.get(j["files"]["karaoke.mp4"].replace("http://testserver", "")).content == b"mp4"
    assert client.get(f"/jobs/{j['id']}/player").status_code == 200
    assert [x["id"] for x in client.get("/jobs").json()] == [j["id"]]


def test_rights_must_be_confirmed(client):
    r = client.post("/jobs", data={"lyrics": "a"}, files={"audio": ("s.mp3", b"x", "audio/mpeg")})
    assert r.status_code == 400 and "rights" in r.json()["detail"]


@pytest.mark.parametrize("extra,files,msg", [
    ({"resolution": "4k"}, None, "resolution"),
    ({"guide_vocal": "2"}, None, "guide_vocal"),
    ({"highlight": "yellow"}, None, "colour"),
    ({}, {"audio": ("song.exe", b"x", "application/octet-stream")}, "audio must be"),
])
def test_bad_input_rejected(client, extra, files, msg):
    data = {"lyrics": "hello", "rights_confirmed": "true", **extra}
    r = client.post("/jobs", data=data, files=files or {"audio": ("s.mp3", b"x", "audio/mpeg")})
    assert r.status_code == 400 and msg in r.json()["detail"]


def test_bad_lyrics_rejected(client):
    assert submit(client, lyrics="[Chorus]").status_code == 400


def test_failure_is_reported(client):
    j = wait(client, submit(client, lyrics="this will fail").json()["id"])
    assert j["status"] == "failed" and "boom" in j["error"]


def test_put_timing_rerenders_only(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    doc = client.get(f"/jobs/{job_id}/timing").json()
    doc["lines"][0]["words"][0]["start"] = 3.8
    r = client.put(f"/jobs/{job_id}/timing", json=doc)
    assert r.status_code == 202, r.text
    wait(client, job_id)
    assert client.calls == {"run": 1, "render": 1}
    saved = client.get(f"/jobs/{job_id}/timing").json()
    assert saved["lines"][0]["words"][0]["start"] == 3.8
    assert saved["changes"][-1]["by"] == "user"


def test_put_bad_timing_rejected(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    r = client.put(f"/jobs/{job_id}/timing", json={"lines": []})
    assert r.status_code == 400


def test_put_while_running_conflicts(client):
    client.gate.clear()
    job_id = submit(client).json()["id"]
    r = client.put(f"/jobs/{job_id}/timing", json=make_doc())
    assert r.status_code == 409
    client.gate.set()
    wait(client, job_id)


def test_unknown_job_and_file(client):
    assert client.get("/jobs/nope").status_code == 404
    assert client.get("/jobs/../../etc/files/passwd").status_code == 404
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    assert client.get(f"/jobs/{job_id}/files/options.json").status_code == 404


def test_api_key(client, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    assert client.get("/jobs").status_code == 401
    assert client.get("/jobs", headers={"X-API-Key": "s3cret"}).status_code == 200
    assert client.get("/jobs?key=s3cret").status_code == 200
    assert client.get("/health").status_code == 200


def test_delete(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    assert client.delete(f"/jobs/{job_id}").status_code == 204
    assert client.get(f"/jobs/{job_id}").status_code == 404
