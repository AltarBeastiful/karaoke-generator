"""Separating an existing karaoke again, seen through the app.

The real pipeline and stem cache run behind the HTTP API, as in test_models: the stand-in
separator gives each model its own loudness, and the stand-in render puts the instrumental
into the video, so it can be told which model's tracks are where.
"""
import threading

import numpy as np
import pytest
from fastapi.testclient import TestClient

from karaoke import media
from karaoke.api import create_app

from .test_api import submit, wait
from .test_models import RATE, StandIn, stub_the_rest

LEVEL = {"htdemucs": 0.1, "kim": 0.2, "resurrection": 0.3}


class Loud(StandIn):
    fail = None

    def __call__(self, song_wav, model, report=None):
        super().__call__(song_wav, model, report)
        if self.fail:
            raise RuntimeError(self.fail)
        track = np.full((RATE, 2), LEVEL[model], dtype="float32")
        return track, track, RATE


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    stub_the_rest(monkeypatch)
    monkeypatch.setattr(media, "render_video", lambda d, bg, ass, inst, voc, out, *a, **k:
                        (d / out).write_bytes((d / inst).read_bytes()))
    separator = Loud()
    with TestClient(create_app(tmp_path, separator=separator, better=True)) as c:
        c.separator, c.data = separator, tmp_path
        yield c
        separator.gate.set()


def made(client, **extra):
    j = wait(client, submit(client, **{"model": "htdemucs", **extra}).json()["id"])
    assert j["status"] == "done", j["error"]
    return j["id"]


def fetch(client, job_id, name):
    r = client.get(f"/jobs/{job_id}/files/{name}")
    assert r.status_code == 200, r.text
    return r.content


def again(client, job_id, model):
    return client.post(f"/jobs/{job_id}/separate", data={"model": model})


def redone(client, job_id, model):
    r = again(client, job_id, model)
    assert r.status_code == 202, r.text
    return wait(client, job_id)


def results(client, job_id):
    """What a failure or a cancel must leave as it was."""
    d = client.app.state.store.dir(job_id)
    names = ("instrumental.wav", "vocals.wav", "karaoke.mp4", "timing.json", "options.json", "stems.key")
    return {n: (d / n).read_bytes() for n in names}


def test_separating_again_gives_new_tracks_and_video_and_keeps_the_timing(client):
    job_id = made(client)
    edited = client.get(f"/jobs/{job_id}/timing").json()
    edited["lines"][0]["words"][0]["start"] += 0.2
    assert client.put(f"/jobs/{job_id}/timing", json=edited).status_code == 202
    wait(client, job_id)
    before, lyrics = results(client, job_id), fetch(client, job_id, "lyrics_used.txt")
    old_mix = fetch(client, job_id, "mix.wav")
    old_copy = client.data / "jobs" / job_id / "vocals.mp3"
    old_copy.write_bytes(b"of the earlier vocals")

    j = redone(client, job_id, "kim")
    assert not old_copy.exists()  # made again when next asked for

    assert (j["status"], j["action"], j["options"]["model"]) == ("done", "separate", "kim"), j["error"]
    after = results(client, job_id)
    assert after["instrumental.wav"] != before["instrumental.wav"]
    assert after["karaoke.mp4"] == after["instrumental.wav"]
    assert after["timing.json"] == before["timing.json"]
    assert fetch(client, job_id, "lyrics_used.txt") == lyrics
    assert fetch(client, job_id, "mix.wav") != old_mix

    j = redone(client, job_id, "htdemucs")
    assert j["options"]["model"] == "htdemucs"
    assert results(client, job_id)["instrumental.wav"] == before["instrumental.wav"]
    assert client.separator.asked == ["htdemucs", "kim"]  # going back uses the cache


def test_the_details_show_the_new_model(client):
    job_id = made(client)
    before = client.get(f"/jobs/{job_id}/details").json()["making"]["steps"]
    redone(client, job_id, "kim")
    steps = client.get(f"/jobs/{job_id}/details").json()["making"]["steps"]
    assert [s["name"] for s in steps] == ["separate", "align", "render"]
    assert (steps[0]["model"], steps[0]["cached"]) == ("Kim Mel-Band RoFormer", False)
    assert steps[1:] == before[1:]


@pytest.mark.parametrize("end", ["failed", "cancelled"])
def test_the_earlier_video_and_tracks_stay_after_a_failure_or_a_cancel(client, end):
    job_id = made(client)
    before = results(client, job_id)
    client.separator.gate.clear()
    client.separator.started.clear()
    assert again(client, job_id, "kim").status_code == 202
    assert client.separator.started.wait(5)
    assert results(client, job_id) == before  # also while the new ones are being made
    if end == "failed":
        client.separator.fail = "out of memory"
        client.separator.gate.set()
    else:
        assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    j = wait(client, job_id)
    assert j["status"] == ("failed" if end == "failed" else "done")
    assert j["options"]["model"] == "htdemucs"
    assert results(client, job_id) == before
    assert client.get(f"/jobs/{job_id}/details").json()["making"]["steps"][0]["model"] == "htdemucs"
    assert not (client.app.state.store.dir(job_id) / "new").exists()


def test_a_render_that_fails_leaves_the_earlier_tracks(client, monkeypatch):
    job_id = made(client)
    before = results(client, job_id)

    def broken(*a, **k):
        raise RuntimeError("no disk")

    monkeypatch.setattr(media, "render_video", broken)
    assert redone(client, job_id, "kim")["status"] == "failed"
    assert results(client, job_id) == before


def test_refused_while_queued_or_running_and_for_an_unknown_model_or_karaoke(client):
    job_id = made(client)
    r = again(client, job_id, "kimm")
    assert r.status_code == 400 and "model must be one of" in r.json()["detail"]
    assert again(client, "nothere", "kim").status_code == 404
    client.separator.gate.clear()
    assert again(client, job_id, "kim").status_code == 202
    assert again(client, job_id, "resurrection").status_code == 409
    other = submit(client).json()["id"]
    assert again(client, other, "kim").status_code == 409  # queued, behind the first


def test_a_karaoke_with_no_timing_cannot_be_separated_again(client):
    client.separator.fail = "boom"
    j = wait(client, submit(client).json()["id"])
    assert again(client, j["id"], "kim").status_code == 409


def test_deleting_another_karaoke_during_it_keeps_the_new_cache_entry(client, monkeypatch):
    other = made(client, model="kim")
    job_id = made(client)
    render, rendering, gate = media.render_video, threading.Event(), threading.Event()

    def held(*a, **k):
        rendering.set()
        assert gate.wait(5)
        render(*a, **k)

    monkeypatch.setattr(media, "render_video", held)
    assert again(client, job_id, "kim").status_code == 202
    assert rendering.wait(5)
    assert client.delete(f"/jobs/{other}").status_code == 204
    gate.set()
    assert wait(client, job_id)["status"] == "done"
    assert any(p.name.startswith("kim-") for p in (client.data / "stems").iterdir())


def test_the_preview_points_at_audio_the_browser_has_not_cached(client):
    job_id = made(client)
    before = client.get(f"/jobs/{job_id}/player").text
    redone(client, job_id, "kim")
    after = client.get(f"/jobs/{job_id}/player").text
    for name in ("instrumental.wav", "mix.wav", "instrumental.mp3", "vocals.mp3"):
        assert f"{name}?v=htdemucs" in before and f"{name}?v=kim" in after


def entries(client):
    return sorted(p.name.split("-")[0] for p in (client.data / "stems").iterdir())


def test_deleting_frees_the_tracks_of_the_models_it_had_before(client):
    job_id = made(client)
    redone(client, job_id, "kim")
    redone(client, job_id, "resurrection")
    assert client.delete(f"/jobs/{job_id}").status_code == 204
    assert entries(client) == []


def test_deleting_keeps_the_earlier_tracks_another_karaoke_uses(client):
    job_id, other = made(client), made(client)  # the same song: one cache entry
    redone(client, job_id, "kim")
    assert client.delete(f"/jobs/{job_id}").status_code == 204
    assert entries(client) == ["htdemucs"]
    redone(client, other, "resurrection")
    third = made(client)  # takes the entry `other` has moved away from
    assert client.delete(f"/jobs/{third}").status_code == 204
    assert entries(client) == ["htdemucs", "resurrection"]  # `other` can still go back to it


def test_the_key_is_kept_through_separating_again_even_one_saved_while_it_runs(client):
    job_id = made(client)
    assert client.put(f"/jobs/{job_id}/key", json={"key": 2}).status_code == 204
    assert redone(client, job_id, "kim")["key"] == 2
    client.separator.gate.clear()
    assert again(client, job_id, "resurrection").status_code == 202
    assert client.put(f"/jobs/{job_id}/key", json={"key": -4}).status_code == 204
    client.separator.gate.set()
    j = wait(client, job_id)
    assert (j["status"], j["key"]) == ("done", -4)
