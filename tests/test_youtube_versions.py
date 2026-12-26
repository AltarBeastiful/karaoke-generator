"""Which sound goes into each uploaded video, seen through the app.

The real pipeline runs behind the HTTP API, as in test_separate_again. The stand-in separator
gives the instrumental a level of 0.1 and the vocals one of 0.5, and the stand-in render writes
into the video the level of what it was given to mix: 0.10 is the instrumental alone, 0.60 has the
vocals at full volume.
"""
import json
import shutil
import threading

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import media
from karaoke.api import create_app

from .test_api import submit, wait
from .test_models import RATE, StandIn, stub_the_rest
from .test_queue import until
from .test_youtube_upload import connect
from .youtube_stand_in import Google

INSTRUMENTAL, FULL = 0.10, 0.60


class Levels(StandIn):
    fail = None

    def __call__(self, song_wav, model, report=None):
        super().__call__(song_wav, model, report)
        if self.fail:
            raise RuntimeError(self.fail)
        if model == "split":  # the karaoke model: half of the vocals it is given is the lead
            vocals, rate = sf.read(song_wav, dtype="float32", always_2d=True)
            return vocals / 2, vocals / 2, rate
        return tuple(np.full((RATE, 2), level, dtype="float32") for level in (0.5, 0.1)) + (RATE,)


class Render:
    """In place of ffmpeg. Set `fail` to the guide vocal of the render that should fail."""

    fail = None
    during = None  # called while a video is being rendered

    def __call__(self, d, background, ass, instrumental, vocals, out, duration, guide_vocal=0.0, report=None,
                 semitones=0, **k):
        if self.during:
            self.during()
        if self.fail == guide_vocal:
            raise RuntimeError("render boom")
        level = sf.read(d / instrumental)[0][0, 0] + guide_vocal * sf.read(d / vocals)[0][0, 0]
        (d / out).write_text(json.dumps({"level": round(float(level), 2), "size": (d / background).read_text(),
                                         "semitones": semitones, "backing": k.get("backing"), "lyrics": (d / ass).read_text(encoding="utf-8")}))


@pytest.fixture
def google():
    return Google()


@pytest.fixture
def serve(tmp_path, monkeypatch, google):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    stub_the_rest(monkeypatch)
    render = Render()
    monkeypatch.setattr(media, "render_video", render)
    monkeypatch.setattr(media, "make_background", lambda out, size, *a, **k: out.write_text(f"{size}"))
    clients = []

    def serve():
        c = TestClient(create_app(tmp_path, separator=separator, better=True, google=google))
        clients.append(c.__enter__())
        c.separator, c.render, c.data = separator, render, tmp_path
        return c

    separator = Levels()
    yield serve
    google.gate.set()
    separator.gate.set()
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(serve):
    c = serve()
    connect(c)
    return c


def made(client, **extra):
    j = wait(client, submit(client, **{"model": "htdemucs", **extra}).json()["id"])
    assert j["status"] == "done", j["error"]
    return j["id"]


BOTH = ("karaoke", "with_vocals")


def ask(client, job_id, names=BOTH):
    body = {"versions": [{"name": n, "title": n} for n in names], "visibility": "public"}
    return client.post(f"/jobs/{job_id}/youtube", json=body)


def uploaded(client, job_id, names=BOTH):
    r = ask(client, job_id, names)
    assert r.status_code == 202, r.text
    return wait(client, job_id)


def sent(google):
    """The videos YouTube accepted: title -> what the render put into it."""
    return {u["title"]: json.loads(u["video"]) for u in google.uploads}


def stored(client, job_id):
    d = client.app.state.store.dir(job_id)
    return (d / "karaoke.mp4").read_bytes(), (d / "karaoke.ass").read_bytes()


def nothing_left(client, job_id):
    d = client.app.state.store.dir(job_id)
    return not [p for p in d.iterdir() if p.is_dir() and p.name != "history"]


@pytest.mark.parametrize("guide_vocal", ["0", "0.3"])
def test_each_version_is_its_own_video_with_its_own_sound(client, google, guide_vocal):
    job_id = made(client, guide_vocal=guide_vocal, resolution="720p", highlight="#123456")
    before = stored(client, job_id)
    j = uploaded(client, job_id)

    videos = sent(google)
    assert {name: v["level"] for name, v in videos.items()} == {"karaoke": INSTRUMENTAL, "with_vocals": FULL}
    own = json.loads(before[0])
    assert all((v["size"], v["lyrics"]) == (own["size"], own["lyrics"]) for v in videos.values())
    assert [j["youtube"][n]["link"] for n in BOTH] == ["https://youtu.be/video1", "https://youtu.be/video2"]
    video = client.app.state.store.dir(job_id) / "karaoke.mp4"
    assert {j["youtube"][n]["made"] for n in BOTH} == {video.stat().st_mtime}
    assert stored(client, job_id) == before and nothing_left(client, job_id)
    assert (j["status"], j["upload_error"]) == ("done", None)


@pytest.mark.parametrize("name, level", [("karaoke", INSTRUMENTAL), ("with_vocals", FULL)])
def test_either_version_alone(client, google, name, level):
    j = uploaded(client, made(client), [name])
    assert [(t, v["level"]) for t, v in sent(google).items()] == [(name, level)]
    assert list(j["youtube"]) == [name]


def test_cleared_tracks_are_made_again_by_the_same_model(client, google):
    job_id = made(client, model="kim")
    d = client.app.state.store.dir(job_id)
    for f in (*d.glob("*.wav"),):
        f.unlink()
    for entry in client.data.joinpath("stems").iterdir():
        for f in entry.iterdir():
            f.unlink()
        entry.rmdir()
    client.separator.asked.clear()
    j = uploaded(client, job_id)
    assert j["upload_error"] is None
    assert client.separator.asked == ["kim"]
    assert {name: v["level"] for name, v in sent(google).items()} == {"karaoke": INSTRUMENTAL, "with_vocals": FULL}


def test_the_stored_video_needs_no_tracks(client, google):
    job_id = made(client)
    for f in client.app.state.store.dir(job_id).glob("*.wav"):
        f.unlink()
    client.separator.asked.clear()
    uploaded(client, job_id, ["karaoke"])
    assert sent(google)["karaoke"]["level"] == INSTRUMENTAL and not client.separator.asked


def test_a_version_that_fails_to_render_leaves_the_other_and_can_be_sent_alone(client, google, caplog):
    job_id = made(client)
    client.render.fail = 1.0
    j = uploaded(client, job_id)
    assert j["upload_error"] == "could not make the With vocals video: RuntimeError: render boom"
    assert list(j["youtube"]) == ["karaoke"]
    assert "Traceback" in caplog.text and "render boom" in caplog.text
    assert nothing_left(client, job_id)

    client.render.fail = None
    again = uploaded(client, job_id, ["with_vocals"])
    assert again["youtube"]["karaoke"] == j["youtube"]["karaoke"]
    assert again["youtube"]["with_vocals"]["link"] == "https://youtu.be/video2"


def held_second(client, google, job_id):
    """Start an upload of both and hold it in the second video."""
    send = google.upload

    def upload(*args):
        if google.uploads:
            google.gate.clear()
        return send(*args)

    google.upload = upload
    assert ask(client, job_id).status_code == 202
    until(lambda: len(google.attempts) == 2)
    google.upload = send


def test_cancelling_the_second_version_keeps_the_first_and_leaves_no_file(client, google):
    job_id = made(client)
    held_second(client, google, job_id)
    assert not nothing_left(client, job_id)
    assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    j = wait(client, job_id)
    assert list(j["youtube"]) == ["karaoke"] and nothing_left(client, job_id)


def test_the_upload_reports_the_render(client, google):
    job_id = made(client)
    gate = threading.Event()
    render = client.render
    media.render_video = lambda *a, **k: (k["report"](0.25), until(gate.is_set), render(*a, **k))
    assert ask(client, job_id, ["with_vocals"]).status_code == 202
    until(lambda: client.get(f"/jobs/{job_id}").json()["fraction"] == 0.25)
    j = client.get(f"/jobs/{job_id}").json()
    assert (j["action"], j["stage"]) == ("upload", "rendering")
    gate.set()
    wait(client, job_id)


def test_a_restart_part_way_leaves_no_file_and_repeats_nothing(serve, google):
    client = serve()
    connect(client)
    job_id = made(client)
    held_second(client, google, job_id)
    d = client.app.state.store.dir(job_id)
    workers = [t for t in threading.enumerate() if t.name == "karaoke-worker"]
    google.fail = SystemExit()
    client.app.state.store.shutdown()
    google.gate.set()
    for t in workers:
        t.join(5)
    (d / "upload").mkdir(exist_ok=True)  # as a process that was killed would leave it
    (d / "upload" / "karaoke.mp4").write_bytes(b"half")

    google.fail = None
    client = serve()
    j = wait(client, job_id)
    assert [u["title"] for u in google.uploads] == ["karaoke", "with_vocals"]
    assert list(j["youtube"]) == list(BOTH) and nothing_left(client, job_id)


def test_the_clean_up_removes_what_a_stopped_upload_left(client):
    job_id = made(client)
    d = client.app.state.store.dir(job_id)
    (d / "upload").mkdir()
    (d / "upload" / "karaoke.mp4").write_bytes(b"half")
    client.app.state.store.clean_up()
    assert nothing_left(client, job_id)


def test_after_a_re_render_that_failed_both_versions_are_made_from_the_timing_as_saved(client, google):
    job_id = made(client)
    doc = client.get(f"/jobs/{job_id}/timing").json()
    doc["lines"][0]["words"][0]["text"] = "Changed"
    client.render.fail = 0.0
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 202
    assert wait(client, job_id)["status"] == "failed"
    client.render.fail = None
    before = stored(client, job_id)

    assert uploaded(client, job_id)["upload_error"] is None
    videos = sent(google)
    assert all("Changed" in v["lyrics"] for v in videos.values())
    assert videos["karaoke"]["lyrics"] == videos["with_vocals"]["lyrics"]
    assert {name: v["level"] for name, v in videos.items()} == {"karaoke": INSTRUMENTAL, "with_vocals": FULL}
    assert stored(client, job_id) == before and nothing_left(client, job_id)


def test_tracks_that_cannot_be_made_again_are_said_and_logged(client, google, caplog):
    job_id = made(client)
    for f in client.app.state.store.dir(job_id).glob("*.wav"):
        f.unlink()
    shutil.rmtree(client.data / "stems")
    (client.data / "stems").mkdir()
    client.separator.fail = "separation boom"
    j = uploaded(client, job_id, ["with_vocals"])
    assert j["upload_error"].startswith("could not make the With vocals video: ") and "separation boom" in j["upload_error"]
    assert "separation boom" in caplog.text and not google.attempts
