"""Uploading a karaoke's video, through the HTTP API with a stand-in for Google."""
import json
import threading
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from karaoke import media
from karaoke.api import create_app

from .conftest import make_doc
from .test_api import submit, wait
from .test_models import stub_the_rest
from .test_queue import until
from .test_separate_again import Loud
from .youtube_stand_in import Google


def run(job_id, d, progress):
    progress("aligning")
    (d / "instrumental.wav").write_bytes(b"RIFF")
    (d / "vocals.wav").write_bytes(b"RIFF")
    (d / "timing.json").write_text(json.dumps(make_doc()))
    (d / "karaoke.mp4").write_bytes(b"the video")


def rerender(job_id, d, progress):
    raise RuntimeError("render boom")


@pytest.fixture
def google():
    return Google()


@pytest.fixture
def serve(tmp_path, monkeypatch, google):
    """A new app on the same data folder each time it is called, as after a restart."""
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    clients = []

    def serve(youtube=google, render=rerender):
        c = TestClient(create_app(tmp_path, run=run, rerender=render, google=youtube))
        clients.append(c.__enter__())
        c.data = tmp_path
        return c

    yield serve
    google.gate.set()
    for c in clients:
        c.__exit__(None, None, None)


def connect(client):
    url = client.post("/youtube/connect").json()["url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    client.get("/youtube/callback", params={"state": state, "code": "c"}, follow_redirects=False)
    assert client.get("/youtube").json()["connected"]


@pytest.fixture
def client(serve):
    c = serve()
    connect(c)
    return c


def made(client, **extra):
    j = wait(client, submit(client, **extra).json()["id"])
    assert j["status"] == "done", j["error"]
    return j["id"]


def job(client, job_id):
    return client.get(f"/jobs/{job_id}").json()


def ask(client, job_id, title="Band - Song (Karaoke)", visibility="public", versions=None):
    versions = [{"name": "karaoke", "title": title}] if versions is None else versions
    return client.post(f"/jobs/{job_id}/youtube", json={"versions": versions, "visibility": visibility})


def uploaded(client, job_id, **asked):
    r = ask(client, job_id, **asked)
    assert r.status_code == 202, r.text
    return wait(client, job_id)


def left(client, job_id):
    """What an upload, however it ends, must leave as it was."""
    d = client.app.state.store.dir(job_id)
    j = job(client, job_id)
    return ({p.name: p.read_bytes() for p in d.iterdir() if p.is_file() and p.name != "job.json"},
            {k: j[k] for k in ("status", "action", "error", "finished", "align_error")})


@pytest.mark.parametrize("visibility", ["public", "private"])
def test_the_stored_video_is_uploaded_and_recorded(client, google, visibility):
    job_id = made(client)
    before = left(client, job_id)
    r = ask(client, job_id, title="My Title", visibility=visibility)
    assert r.status_code == 202, r.text
    assert r.json()["action"] == "upload"
    j = wait(client, job_id)

    (sent,) = google.uploads
    assert (sent["video"], sent["title"], sent["visibility"]) == (b"the video", "My Title", visibility)
    assert sent["description"]
    record = j["youtube"]["karaoke"]
    assert (record["link"], record["title"], record["visibility"]) == ("https://youtu.be/video1", "My Title", visibility)
    video = client.app.state.store.dir(job_id) / "karaoke.mp4"
    assert record["made"] == video.stat().st_mtime
    assert abs(record["time"] - video.stat().st_mtime) < 60
    assert j["upload_error"] is None
    assert left(client, job_id) == before


def refused(client, job_id, status, says, **asked):
    r = ask(client, job_id, **asked)
    assert r.status_code == status, r.text
    assert says in r.json()["detail"]


@pytest.mark.parametrize("asked", [
    {"versions": []}, {"versions": ["karaoke"]}, {"versions": [{"name": "karaoke"}]},
    {"versions": [{"name": "with_backing", "title": "T"}]},
    {"versions": [{"name": "karaoke", "title": "a"}, {"name": "karaoke", "title": "b"}]},
    {"visibility": "unlisted"},
    {"title": "x" * 101}, {"title": "a < b"}, {"title": "a > b"}, {"title": "   "}, {"title": "\ud800"},
])
def test_a_request_youtube_would_not_take_is_refused(client, google, asked):
    job_id = made(client)
    if asked.get("title") == "\ud800":  # which only an escape can send
        r = client.post(f"/jobs/{job_id}/youtube", content=json.dumps(
            {"versions": [{"name": "karaoke", "title": "\ud800"}], "visibility": "public"}))
        assert r.status_code == 400
    else:
        assert ask(client, job_id, **asked).status_code == 400
    assert job(client, job_id)["action"] == "run" and not google.attempts


def test_a_title_of_100_characters_is_taken(client, google):
    uploaded(client, made(client), title="é" * 100)
    assert google.uploads[0]["title"] == "é" * 100


def test_what_cannot_be_uploaded_is_refused_with_the_reason(serve, google):
    client = serve()
    job_id = made(client)
    refused(client, job_id, 409, "not connected")
    connect(client)
    refused(client, "0" * 16, 404, "no such karaoke")
    (client.app.state.store.dir(job_id) / "karaoke.mp4").unlink()
    refused(client, job_id, 409, "no video")
    assert not google.attempts


def test_without_youtube_set_up_uploading_is_refused(serve):
    client = serve(None)
    refused(client, made(client), 409, "not set up")


def test_uploading_needs_the_key(client, google, monkeypatch):
    job_id = made(client)
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    client.cookies.clear()
    assert ask(client, job_id).status_code == 401
    assert not google.attempts


@pytest.mark.parametrize("options, filename, offered", [
    ({"artist": "Band", "title": "Song"}, "a.mp3", "Band - Song (Karaoke)"),
    ({"artist": "", "title": "Song"}, "a.mp3", "Song (Karaoke)"),
    ({"artist": "Band", "title": ""}, "my song.mp3", "my song (Karaoke)"),
    ({"artist": "<3", "title": "A > B"}, "a.mp3", "3 - A B (Karaoke)"),
    ({"artist": "", "title": ""}, "<>.mp3", "Untitled (Karaoke)"),
    ({"artist": "", "title": ""}, None, "Untitled (Karaoke)"),
    ({"artist": "", "title": "x" * 200}, "a.mp3", "x" * 90 + " (Karaoke)"),
])
def test_the_title_offered(client, options, filename, offered):
    job_id = made(client)
    store = client.app.state.store
    store.update(job_id, options={**store.get(job_id)["options"], **options}, filename=filename)
    with_vocals = offered.removesuffix(" (Karaoke)")[:86] + " (With vocals)"
    assert job(client, job_id)["youtube_titles"] == {"karaoke": offered, "with_vocals": with_vocals}


# ------------------------------------------------------------------ in the queue


def held(client, google, job_id):
    google.gate.clear()
    assert ask(client, job_id).status_code == 202
    until(lambda: google.attempts)


def test_an_upload_shows_how_far_it_is(client, google):
    job_id = made(client)
    held(client, google, job_id)
    until(lambda: job(client, job_id)["fraction"] == 0.5)
    j = job(client, job_id)
    assert (j["status"], j["action"], j["stage"]) == ("running", "upload", "uploading")
    assert j["uploading_version"] == "karaoke"
    refused(client, job_id, 409, "still running")
    assert client.delete(f"/jobs/{job_id}").status_code == 409
    google.gate.set()
    assert wait(client, job_id)["uploading_version"] is None


def test_an_upload_goes_ahead_of_songs_not_yet_started(client, google):
    first, second = made(client), made(client)
    held(client, google, first)
    song = submit(client).json()["id"]
    assert ask(client, second).status_code == 202
    assert [job(client, j)["position"] for j in (second, song)] == [1, 2]
    google.gate.set()
    wait(client, song)


@pytest.mark.parametrize("waiting", [False, True])
def test_cancelling_leaves_the_karaoke_as_it_was(client, google, waiting):
    other, job_id = made(client), made(client)
    before = left(client, job_id)
    if waiting:
        held(client, google, other)
        assert ask(client, job_id).status_code == 202
    else:
        held(client, google, job_id)
    assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    j = wait(client, job_id)
    google.gate.set()
    wait(client, other)
    assert left(client, job_id) == before
    assert not j["youtube"] and j["upload_error"] is None
    assert len(google.uploads) == (1 if waiting else 0)


def http_error(status, reason):
    from googleapiclient.errors import HttpError
    from httplib2 import Response

    said = {"error": {"message": "secret words", "errors": [{"reason": reason, "message": "secret words"}]}}
    return HttpError(Response({"status": status}), json.dumps(said).encode())


def failures():
    from google.auth.exceptions import RefreshError, TransportError

    return [
        (http_error(403, "quotaExceeded"), "daily limit"),
        (http_error(400, "uploadLimitExceeded"), "daily limit"),
        (http_error(403, "rateLimitExceeded"), "too often"),
        (http_error(401, "youtubeSignupRequired"), "no YouTube channel"),
        (http_error(401, "authError"), "connect YouTube again"),
        (http_error(403, "forbidden"), "refused the upload (403 forbidden)"),
        (ConnectionResetError("secret words"), "could not reach YouTube"),
        (TransportError("secret words"), "could not reach YouTube"),
        (RefreshError("secret words", retryable=True), "could not reach YouTube"),
        (RuntimeError("secret words"), "could not upload to YouTube (RuntimeError)"),
    ]


@pytest.mark.parametrize("error, says", failures())
def test_a_failure_is_said_in_plain_words_and_changes_nothing_else(client, google, caplog, error, says):
    job_id = made(client)
    before = left(client, job_id)
    google.fail = error
    j = uploaded(client, job_id)
    assert says in j["upload_error"]
    assert left(client, job_id) == before and not j["youtube"]
    assert "secret words" not in json.dumps(client.app.state.store.get(job_id)) + caplog.text
    assert client.get("/youtube").json()["connected"]

    google.fail = None
    j = uploaded(client, job_id)
    assert j["upload_error"] is None and j["youtube"]["karaoke"]["link"]


def test_a_connection_google_no_longer_accepts_is_dropped(client, google):
    from google.auth.exceptions import RefreshError

    job_id = made(client)
    google.fail = RefreshError("invalid_grant: secret words")
    j = uploaded(client, job_id)
    assert "connect YouTube again" in j["upload_error"]
    assert client.get("/youtube").json()["connected"] is False


def test_a_failed_re_render_stays_failed_after_an_upload(client, google, monkeypatch):
    # the upload renders the timing as saved, in place of ffmpeg
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", lambda d, bg, ass, inst, voc, out, *a, **k: (d / out).write_bytes(b"new"))
    job_id = made(client)
    client.put(f"/jobs/{job_id}/timing", json=client.get(f"/jobs/{job_id}/timing").json())
    wait(client, job_id)
    before = left(client, job_id)
    assert before[1]["status"] == "failed"
    j = uploaded(client, job_id)
    assert j["youtube"]["karaoke"] and left(client, job_id) == before


@pytest.mark.parametrize("again", [False, True])
def test_disconnecting_stops_the_video_being_sent(client, google, again):
    job_id = made(client)
    before = left(client, job_id)
    held(client, google, job_id)
    assert client.delete("/youtube").status_code == 200
    if again:  # to what may be another channel
        google.token += "-2"
        connect(client)
    j = wait(client, job_id)
    assert j["upload_error"] == "YouTube was disconnected during the upload"
    assert not google.uploads and not j["youtube"] and left(client, job_id) == before
    assert client.get("/youtube").json()["connected"] is again


# ------------------------------------------------------------------ restarts


def stop(client, google):
    """End the app with its upload part-way, as if the process were gone."""
    workers = [t for t in threading.enumerate() if t.name == "karaoke-worker"]
    client.app.state.store.shutdown()
    google.gate.set()
    for t in workers:
        t.join(5)


def test_a_restart_finishes_an_interrupted_upload(serve, google):
    client = serve()
    connect(client)
    job_id = made(client)
    google.fail = SystemExit()  # nothing of the job is written once the worker is gone this way
    held(client, google, job_id)
    stop(client, google)
    assert job(client, job_id)["status"] == "running"

    google.fail = None
    client = serve()
    j = wait(client, job_id)
    assert j["status"] == "done" and j["youtube"]["karaoke"]["link"]
    assert len(google.uploads) == 1


def test_a_restart_never_repeats_a_recorded_upload(serve, google):
    client = serve()
    connect(client)
    job_id = made(client)
    record = uploaded(client, job_id)["youtube"]
    # the server stopped after recording the video, before the job was ended
    store = client.app.state.store
    store.update(job_id, status="running", action="upload",
                 before_cancel={"status": "done", "action": "run", "error": None})

    j = wait(serve(), job_id)
    assert (j["status"], j["action"], j["youtube"]) == ("done", "run", record)
    assert len(google.attempts) == 1


def test_another_upload_keeps_the_earlier_link_when_it_fails(client, google):
    job_id = made(client)
    first = uploaded(client, job_id)["youtube"]
    google.fail = RuntimeError("no")
    assert uploaded(client, job_id)["youtube"] == first


# ------------------------------------------------------------------ out of date


def outdated(j):
    return {name: video["outdated"] for name, video in j["youtube"].items()}


def save_timing(client, job_id):
    assert client.put(f"/jobs/{job_id}/timing", json=client.get(f"/jobs/{job_id}/timing").json()).status_code == 202


def test_saving_a_timing_edit_marks_the_link_out_of_date_until_uploaded_again(serve):
    client = serve(render=lambda job_id, d, progress: (d / "karaoke.mp4").write_bytes(b"the new video"))
    connect(client)
    job_id = made(client)
    assert outdated(uploaded(client, job_id)) == {"karaoke": False}

    save_timing(client, job_id)
    assert outdated(wait(client, job_id)) == {"karaoke": True}

    j = uploaded(client, job_id)
    assert outdated(j) == {"karaoke": False}
    assert j["youtube"]["karaoke"]["link"] == "https://youtu.be/video2"


@pytest.mark.parametrize("cancel", [False, True])
def test_a_render_that_fails_or_is_cancelled_leaves_the_link_current(serve, cancel):
    gate = threading.Event()

    def stop_short(job_id, d, progress):
        while not gate.wait(0.01):
            progress("rendering", 0.5)
        raise RuntimeError("render boom")

    client = serve(render=stop_short)
    connect(client)
    job_id = made(client)
    uploaded(client, job_id)

    save_timing(client, job_id)
    assert outdated(job(client, job_id)) == {"karaoke": False}
    if cancel:
        assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    else:
        gate.set()
    j = wait(client, job_id)
    gate.set()
    assert outdated(j) == {"karaoke": False}


def test_separating_again_marks_the_link_out_of_date_and_a_failed_one_does_not(tmp_path, monkeypatch, google):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    stub_the_rest(monkeypatch)
    monkeypatch.setattr(media, "render_video", lambda d, bg, ass, inst, voc, out, *a, **k:
                        (d / out).write_bytes((d / inst).read_bytes()))
    separator = Loud()
    with TestClient(create_app(tmp_path, separator=separator, better=True, google=google)) as client:
        connect(client)
        job_id = made(client, model="htdemucs")
        uploaded(client, job_id)

        def separate(model):
            assert client.post(f"/jobs/{job_id}/separate", data={"model": model}).status_code == 202
            return wait(client, job_id)

        separator.fail = "separation boom"
        assert outdated(separate("kim")) == {"karaoke": False}
        separator.fail = None
        assert outdated(separate("kim")) == {"karaoke": True}
