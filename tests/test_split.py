"""Backing vocals apart from the lead, seen through the app.

The app and the pipeline are real; the separator, the aligner and the render are stand-ins. The stand-in karaoke
model hears half of the vocals as the lead.
"""
import json

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .test_api import submit, wait
from .test_youtube_versions import client, google, made, sent, serve, uploaded  # noqa: F401  (the fixtures)


def split(client, job_id):
    r = client.post(f"/jobs/{job_id}/split")
    assert r.status_code == 202, r.text
    j = wait(client, job_id)
    assert j["status"] == "done" and not j["split_error"], j
    return j


def folder(client, job_id):
    return client.app.state.store.dir(job_id)


def tracks(client, job_id, *names):
    return [sf.read(folder(client, job_id) / f"{name}.wav")[0] for name in names]


def test_lead_and_backing_add_up_to_the_vocals(client):
    job_id = made(client)
    assert client.get(f"/jobs/{job_id}").json()["split"] is False
    assert split(client, job_id)["split"] is True
    vocals, lead, backing = tracks(client, job_id, "vocals", "lead", "backing")
    np.testing.assert_allclose(lead + backing, vocals, atol=2 / 32768)
    np.testing.assert_allclose(lead, vocals / 2, atol=2 / 32768)
    for name in ("lead.mp3", "backing.mp3"):
        assert client.get(f"/jobs/{job_id}/files/{name}").status_code == 200


def test_cleared_tracks_are_split_again_when_rebuilt(client):
    job_id = made(client)
    split(client, job_id)
    d = folder(client, job_id)
    for name in ("lead.wav", "backing.wav", "instrumental.wav", "vocals.wav"):
        (d / name).unlink()
    assert client.get(f"/jobs/{job_id}/player").status_code == 200
    wait(client, job_id)
    assert (d / "lead.wav").exists() and (d / "backing.wav").exists()


def test_separating_again_splits_the_new_vocals(client):
    job_id = made(client)
    split(client, job_id)
    assert client.post(f"/jobs/{job_id}/separate", data={"model": "kim"}).status_code == 202
    assert wait(client, job_id)["status"] == "done"
    vocals, lead, backing = tracks(client, job_id, "vocals", "lead", "backing")
    np.testing.assert_allclose(lead + backing, vocals, atol=2 / 32768)


def test_the_video_setting_needs_a_split_and_is_remembered(client):
    job_id = made(client)
    assert client.put(f"/jobs/{job_id}/backing", json={"on": True}).status_code == 409
    split(client, job_id)
    assert client.put(f"/jobs/{job_id}/backing", json={"on": "yes"}).status_code == 400
    assert client.put(f"/jobs/{job_id}/backing", json={"on": True}).status_code == 204
    j = client.get(f"/jobs/{job_id}").json()
    assert (j["backing"], j["video_backing"]) == (True, False)
    assert client.post(f"/jobs/{job_id}/render").status_code == 202
    assert wait(client, job_id)["video_backing"] is True


def test_an_upload_reuses_the_video_only_with_the_same_backing_vocals(client, google):
    job_id = made(client)
    split(client, job_id)
    client.put(f"/jobs/{job_id}/backing", json={"on": True})
    before = (folder(client, job_id) / "karaoke.mp4").read_bytes()
    assert uploaded(client, job_id)["upload_error"] is None
    assert {v["backing"] for v in sent(google).values()} == {"backing.wav"}
    assert (folder(client, job_id) / "karaoke.mp4").read_bytes() == before


def test_no_split_is_offered_without_modal(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    with TestClient(create_app(tmp_path, better=False)) as c:
        r = c.post("/jobs/anything/split")
    assert r.status_code == 400 and "needs Modal" in r.json()["detail"]
