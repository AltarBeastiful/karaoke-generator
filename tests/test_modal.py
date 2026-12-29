"""Running Kim and Duality on Modal, seen through the app.

As in test_models, with a stand-in for the deployed Modal function beside the stand-in separator
that takes the place of the models on this computer.
"""
import io
import threading
import time

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import hypersync, media, remote, separate
from karaoke.api import create_app

from .test_api import wait
from .test_cleanup import run_out_of_room
from .test_models import RATE, StandIn, made, stub_the_rest, submit


def flac() -> bytes:
    out = io.BytesIO()
    sf.write(out, np.zeros((RATE, 2), dtype="float32"), RATE, format="FLAC", subtype="PCM_24")
    return out.getvalue()


class FakeModal:
    """Stands in for the deployed function: `spawn` gives a call to `get` from or to `cancel`."""

    def __init__(self):
        self.asked = []
        self.error = None  # raised by the call instead of a result
        self.spawn_error = None
        self.hold = False  # the call stays unfinished
        self.spawned = threading.Event()
        self.cancelled = []
        self.done = None  # the fraction the unfinished call has written
        self.closed = 0

    def spawn(self, audio: bytes, model: str):
        if self.spawn_error:
            raise self.spawn_error
        assert sf.info(io.BytesIO(audio)).format == "FLAC"
        self.asked.append(model)
        self.spawned.set()
        return self

    def get(self, timeout=None):
        if self.hold:
            time.sleep(min(timeout, 0.05))
            raise TimeoutError
        if self.error:
            raise self.error
        return {"vocals": flac(), "instrumental": flac()}

    def progress(self):
        return self.done

    def close(self):
        self.closed += 1

    def cancel(self, terminate_containers=False):
        self.cancelled.append(terminate_containers)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    stub_the_rest(monkeypatch)
    separator, remote = StandIn(), FakeModal()
    with TestClient(create_app(tmp_path, separator=separator, modal_function=remote)) as c:
        c.separator, c.remote, c.data = separator, remote, tmp_path
        yield c
        remote.hold = False


def separation(client, job):
    return client.get(f"/jobs/{job['id']}/details").json()["making"]["steps"][0]


@pytest.mark.parametrize("model", ["kim", "resurrection"])
def test_the_better_models_run_on_modal(client, model):
    j = made(client, model=model)
    assert j["status"] == "done", j["error"]
    assert client.remote.asked == [model] + (["kim"] if model == "resurrection" else []) and client.separator.asked == []
    assert separation(client, j)["where"] == "modal"
    assert j["separation_fallback"] is None


def test_how_far_modal_is_shows_while_it_works(client):
    client.remote.hold, client.remote.done = True, 0.4
    job = submit(client, model="kim").json()
    for _ in range(200):
        seen = client.get(f"/jobs/{job['id']}").json()
        if seen["fraction"] == 0.4:
            break
        time.sleep(0.05)
    assert (seen["stage"], seen["fraction"]) == ("separating", 0.4)
    client.remote.hold = False
    assert wait(client, job["id"])["status"] == "done"
    assert client.remote.closed == 1


def test_the_chunks_done_are_counted_from_the_list_of_them():
    class Network:
        def _roformer_chunk_starts(self, length, size, step):
            return list(range(0, length, step))

    network, told = Network(), []
    before = separate.chunk_counter(network, told.append)
    for _ in network._roformer_chunk_starts(400, 200, 100):
        before()
    assert told == [0, 0.25, 0.5, 0.75]


def test_the_current_model_stays_on_the_server(client):
    j = made(client, model="htdemucs")
    assert client.remote.asked == [] and client.separator.asked == ["htdemucs"]
    assert separation(client, j)["where"] == "server"


@pytest.mark.parametrize("failing", ["spawn_error", "error"])
def test_a_failed_call_falls_back_to_the_server_and_says_why(client, failing):
    setattr(client.remote, failing, RuntimeError("spend limit\nreached"))
    j = made(client, model="kim")
    assert j["status"] == "done", j["error"]
    assert client.separator.asked == ["kim"]
    why = "RuntimeError: spend limit reached"
    assert j["separation_fallback"] == why
    step = separation(client, j)
    assert (step["where"], step["fallback"]) == ("server", why)


def test_a_call_that_failed_is_cancelled_so_that_it_is_not_paid_for(client):
    client.remote.error = ConnectionError("lost")
    made(client, model="kim")
    assert client.remote.cancelled == [True]


def test_tracks_from_the_cache_still_say_where_they_were_made(client):
    client.remote.error = RuntimeError("no")
    made(client, model="kim")
    j = made(client, model="kim")
    step = separation(client, j)
    assert step["cached"] is True and step["where"] == "server"
    assert "fallback" not in step and j["separation_fallback"] is None  # this one did not try Modal


def test_cancelling_the_karaoke_cancels_the_remote_call(client):
    client.remote.hold = True
    job_id = submit(client, model="kim").json()["id"]
    assert client.remote.spawned.wait(5)
    assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    assert wait(client, job_id)["status"] == "cancelled"
    assert client.remote.cancelled == [True]
    assert client.separator.asked == []  # a cancel is not a failure to make up for


def test_without_a_token_nothing_is_sent_to_modal(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)  # and conftest takes the Modal token away
    stub_the_rest(monkeypatch)
    separator = StandIn()
    with TestClient(create_app(tmp_path, separator=separator)) as c:
        j = made(c)  # no model named: Fast, as High quality needs Modal
        assert j["status"] == "done", j["error"]
        assert separator.asked == ["htdemucs"] and j["separation_fallback"] is None


def test_tracks_remade_on_the_server_after_modal_failed_say_why(client):
    j = made(client, model="kim")
    run_out_of_room(client)
    client.remote.error = RuntimeError("no")
    assert client.get(f"/jobs/{j['id']}/player").status_code == 200
    assert wait(client, j["id"])["separation_fallback"] == "RuntimeError: no"


def test_separating_again_says_where_the_new_tracks_were_made(client):
    client.remote.error = RuntimeError("no")
    j = made(client, model="kim")
    client.remote.error = None

    def again(model):
        assert client.post(f"/jobs/{j['id']}/separate", data={"model": model}).status_code == 202
        done = wait(client, j["id"])
        assert done["status"] == "done", done["error"]
        return done, separation(client, done)

    done, step = again("resurrection")
    assert done["separation_fallback"] is None  # the earlier message no longer describes the tracks
    assert step["where"] == "modal" and "fallback" not in step

    client.remote.error = RuntimeError("gone")
    done, step = again("htdemucs")
    assert done["separation_fallback"] is None and step["where"] == "server"

    client.app.state.store.clean_up()
    client.app.state.store.max_bytes, room = 0, client.app.state.store.max_bytes
    client.app.state.store.clean_up()  # so that kim is separated again rather than taken from the cache
    client.app.state.store.max_bytes = room
    done, step = again("kim")
    assert done["separation_fallback"] == "RuntimeError: gone"
    assert (step["where"], step["fallback"]) == ("server", "RuntimeError: gone")


def broken(*a, **k):
    raise RuntimeError("no disk")


def test_why_modal_was_not_used_is_said_even_if_a_later_step_fails(client, monkeypatch):
    client.remote.error = RuntimeError("no")
    monkeypatch.setattr(media, "render_video", broken)
    j = made(client, model="kim")
    assert j["status"] == "failed"
    assert j["separation_fallback"] == "RuntimeError: no"


def test_separating_again_keeps_why_across_a_failed_render_and_a_retry(client, monkeypatch):
    j = made(client)
    render = media.render_video

    def again():
        assert client.post(f"/jobs/{j['id']}/separate", data={"model": "kim"}).status_code == 202
        return wait(client, j["id"])

    client.remote.error = RuntimeError("no")
    monkeypatch.setattr(media, "render_video", broken)
    failed = again()
    assert failed["status"] == "failed" and failed["separation_fallback"] == "RuntimeError: no"

    monkeypatch.setattr(media, "render_video", render)
    done = again()  # takes the tracks of the first try from the cache
    step = separation(client, done)
    assert done["separation_fallback"] == step["fallback"] == "RuntimeError: no"
    assert (step["cached"], step["where"]) == (True, "server")


def test_remaking_cleared_tracks_updates_the_details(client):
    client.remote.error = RuntimeError("no")
    j = made(client, model="kim")
    client.remote.error = None
    run_out_of_room(client)
    assert client.get(f"/jobs/{j['id']}/player").status_code == 200
    done = wait(client, j["id"])
    step = separation(client, done)
    assert step["where"] == "modal" and "fallback" not in step
    assert done["separation_fallback"] is None


def test_without_modal_the_better_models_cannot_be_chosen(tmp_path, monkeypatch):
    for name in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET", "KARAOKE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with TestClient(create_app(tmp_path)) as c:
        for model in ("kim", "resurrection"):
            r = c.post("/jobs", files={"audio": ("song.mp3", b"x")},
                       data={"lyrics": "la la", "rights_confirmed": "true", "model": model})
            assert r.status_code == 400 and "Modal" in r.json()["detail"]
        assert c.get("/jobs").json() == []
        form = c.get("/new").text
        for model in ("kim", "resurrection"):
            assert f'value="{model}" disabled' in form
        assert 'value="htdemucs" checked' in form
        assert "const BETTER = false;" in c.get("/list").text


def test_with_modal_a_new_karaoke_is_high_quality_unless_told_otherwise(client):
    assert 'value="resurrection" checked' in client.get("/new").text
    j = made(client)
    assert j["options"]["model"] == "resurrection" and client.remote.asked == ["resurrection", "kim"]


class FakeAligner(FakeModal):
    """A second aligner's function: hears nothing but what `heard` says, and fails as `error` says."""

    heard = None

    def __call__(self, audio: bytes, lines: list[str]):
        assert sf.info(io.BytesIO(audio)).format == "FLAC"
        self.asked.append(lines)
        return self

    def get(self, timeout=None):
        if self.error:
            raise self.error
        return self.heard


def test_the_second_aligner_at_modal_is_sent_the_vocals_and_the_lyrics(tmp_path):
    sf.write(tmp_path / "vocals.wav", np.zeros((RATE, 2), dtype="float32"), RATE)
    there = FakeAligner()
    there.heard = {"lines": [{"words": [{"text": "Mais", "start": 1.0, "end": 1.5, "skipped": False}]}]}
    doc = {"duration": 5.0, "lines": [{"words": [{"text": "Mais", "start": 1.0, "end": 3.0}]}]}
    got = hypersync.listen(doc, tmp_path / "vocals.wav", ["Mais"], remote.Aligner(there))
    assert got == (there.heard, None) and there.asked == [["Mais"]]


def test_a_second_aligner_that_fails_at_modal_is_cancelled_and_says_why(tmp_path):
    sf.write(tmp_path / "vocals.wav", np.zeros((RATE, 2), dtype="float32"), RATE)
    there = FakeAligner()
    there.error = RuntimeError("out of memory")
    got, why = hypersync.listen({"lines": []}, tmp_path / "vocals.wav", ["Mais"], remote.Aligner(there))
    assert got is None and "out of memory" in why and there.cancelled == [True]


@pytest.mark.parametrize("asked, there, ran", [("echora", ["echora", "hypersync"], "echora"),
                                               ("hypersync", ["echora", "hypersync"], "hypersync"),
                                               ("echora", ["hypersync"], "hypersync"),
                                               ("echora", [], None)])
def test_the_aligner_asked_for_runs_or_else_the_other_one(asked, there, ran):
    assert hypersync.choose(asked, {name: "a command" for name in there}) == ran


def form(tmp_path, **aligners):
    with TestClient(create_app(tmp_path, modal_function=FakeModal(), seconds=aligners)) as c:
        return c.get("/new").text


def test_the_form_offers_both_timings_with_echora_chosen(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    page = form(tmp_path, echora=lambda *a: {}, hypersync=lambda *a: {})
    assert 'value="echora" checked' in page and 'value="hypersync" >' in page


def test_the_form_has_no_timing_choice_without_a_second_aligner(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    for name in ("KARAOKE_ECHORA_CMD", "KARAOKE_HYPERSYNC_CMD"):
        monkeypatch.delenv(name, raising=False)
    assert "<fieldset hidden><legend>Word timing" in form(tmp_path)
