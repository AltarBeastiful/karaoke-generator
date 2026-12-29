"""Choosing the separation model, seen through the app.

The real pipeline and stem cache run behind the HTTP API; decoding, aligning and ffmpeg
are stubbed, and a stand-in separator takes the place of the models.
"""
import json
import threading

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import align, cancel, media, vad
from karaoke.api import create_app

from .test_api import submit, wait
from .test_cleanup import run_out_of_room

RATE = 8000


class StandIn:
    """A separator that notes the model it was asked for. Clear `gate` to hold it."""

    def __init__(self):
        self.asked = []
        self.gate = threading.Event()
        self.gate.set()
        self.started = threading.Event()

    def __call__(self, song_wav, model, report=None):
        self.asked.append(model)
        self.started.set()
        while not self.gate.wait(0.02):
            cancel.check()  # as a separator does that has no progress to report
        silence = np.zeros((RATE, 2), dtype="float32")
        return silence, silence, RATE


def stub_the_rest(monkeypatch):
    def decode(src, dst, limit):
        sf.write(dst, np.zeros(RATE, dtype="float32"), RATE)
        return 20.0

    def aligned(vocals, sr, lines, pauses, report=None):
        return [[align.TimedWord(w.text, 1.0 + 2 * i + j, 1.4 + 2 * i + j, 0.9) for j, w in enumerate(ln.words)]
                for i, ln in enumerate(lines)]

    monkeypatch.setattr(media, "decode", decode)
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", lambda d, *a, **k: (d / "karaoke.tmp.mp4").write_bytes(b"mp4"))
    monkeypatch.setattr(vad, "pauses", lambda vocals, sr: [])
    monkeypatch.setattr(align, "align", aligned)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    stub_the_rest(monkeypatch)
    separator = StandIn()
    with TestClient(create_app(tmp_path, separator=separator, better=True)) as c:
        c.separator, c.data = separator, tmp_path
        yield c
        separator.gate.set()


def made(client, **extra):
    r = submit(client, **extra)
    assert r.status_code == 202, r.text
    return wait(client, r.json()["id"])


def test_a_new_karaoke_is_high_quality_unless_another_model_is_named(client):
    j = made(client)
    assert j["status"] == "done", j["error"]
    assert j["options"]["model"] == "resurrection"
    assert client.separator.asked == ["resurrection", "kim"]


def test_the_retired_model_can_no_longer_be_chosen(client):
    r = submit(client, model="duality")
    assert r.status_code == 400 and "model must be one of" in r.json()["detail"]


def test_a_karaoke_made_by_the_retired_model_still_opens_and_is_remade_by_its_successor(client):
    j = made(client)
    store = client.app.state.store
    d = store.dir(j["id"])
    # as a karaoke from before: its options, and the name of its cache entry, say duality
    options = {**j["options"], "model": "duality"}
    (d / "options.json").write_text(json.dumps(options))
    store.update(j["id"], options=options)
    key = (d / "stems.key").read_text()
    old = key.replace("resurrection-", "duality-")
    (client.data / "stems" / key).rename(client.data / "stems" / old)
    (d / "stems.key").write_text(old)

    assert client.get(f"/jobs/{j['id']}/details").json()["separation"] == "InstVoc Duality v2"
    run_out_of_room(client)
    assert not (d / "vocals.wav").exists() and not (client.data / "stems" / old).exists()
    assert client.get(f"/jobs/{j['id']}/player").status_code == 200
    j = wait(client, j["id"])
    assert j["status"] == "done", j["error"]
    assert (d / "vocals.wav").exists()
    assert client.separator.asked == ["resurrection", "kim", "resurrection"]


@pytest.mark.parametrize("model", ["kim", "resurrection"])
def test_the_api_takes_the_model(client, model):
    j = made(client, model=model)
    assert j["status"] == "done", j["error"]
    assert j["options"]["model"] == model
    assert client.separator.asked == [model] + (["kim"] if model == "resurrection" else [])


def test_an_unknown_model_is_refused(client):
    r = submit(client, model="kimm")
    assert r.status_code == 400
    assert "model must be one of" in r.json()["detail"] and "kim" in r.json()["detail"]
    assert client.get("/jobs").json() == []


def test_another_model_separates_the_same_song_afresh_and_the_same_one_uses_the_cache(client):
    for model in ("htdemucs", "kim", "kim", "htdemucs", "resurrection"):
        assert made(client, model=model)["status"] == "done"
    assert client.separator.asked == ["htdemucs", "kim", "resurrection", "kim"]


@pytest.mark.parametrize("model,name", [("htdemucs", "htdemucs"), ("kim", "Kim Mel-Band RoFormer"),
                                        ("resurrection", "BS-RoFormer Instrumental Resurrection")])
def test_the_details_name_the_model_that_made_the_tracks(client, model, name):
    j = made(client, model=model)
    steps = client.get(f"/jobs/{j['id']}/details").json()["making"]["steps"]
    assert steps[0]["name"] == "separate" and steps[0]["model"] == name


def test_cancelling_a_separation_stops_it_and_leaves_nothing_half_written(client):
    client.separator.gate.clear()
    job_id = submit(client, model="kim").json()["id"]
    assert client.separator.started.wait(5)
    j = client.get(f"/jobs/{job_id}").json()
    assert (j["stage"], j["fraction"]) == ("separating", None)
    assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    assert wait(client, job_id)["status"] == "cancelled"
    assert list((client.data / "stems").iterdir()) == []
    assert not list(client.app.state.store.dir(job_id).glob("*.wav"))


def test_rebuilding_cleared_tracks_uses_the_model_that_made_them(client):
    j = made(client, model="resurrection")
    d = client.app.state.store.dir(j["id"])
    run_out_of_room(client)
    assert not (d / "vocals.wav").exists()
    assert client.get(f"/jobs/{j['id']}/player").status_code == 200
    assert wait(client, j["id"])["status"] == "done"
    assert (d / "vocals.wav").exists()
    assert client.separator.asked == ["resurrection", "kim", "resurrection"]


def test_the_details_name_the_model_of_a_karaoke_older_than_the_choice(client):
    j = made(client, model="htdemucs")
    d = client.data / "jobs" / j["id"]
    options = json.loads((d / "options.json").read_text())
    del options["model"]
    (d / "options.json").write_text(json.dumps(options))
    (d / "making.json").unlink()
    assert client.get(f"/jobs/{j['id']}/details").json()["separation"] == "htdemucs"
