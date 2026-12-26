"""Which key each video is made in, seen through the app.

The app, the real pipeline and the stand-ins are those of test_youtube_versions: the stand-in render
writes into the video the number of semitones it was given.
"""
import json

from .test_api import submit, wait
from .test_key import put_key
from .test_youtube_versions import BOTH, client, google, made, sent, serve, uploaded  # noqa: F401  (the fixtures)


def keys(client, job_id):
    """The saved key, and the one the video is in."""
    j = client.get(f"/jobs/{job_id}").json()
    return j["key"], j["video_key"]


def video(client, job_id):
    return json.loads((client.app.state.store.dir(job_id) / "karaoke.mp4").read_bytes())


def make_video(client, job_id):
    r = client.post(f"/jobs/{job_id}/render")
    assert r.status_code == 202, r.text
    assert r.json()["action"] == "render"
    j = wait(client, job_id)
    assert j["status"] == "done", j["error"]


def test_the_video_is_made_again_in_the_saved_key(client):
    job_id = made(client)
    assert keys(client, job_id) == (0, 0) and video(client, job_id)["semitones"] == 0
    put_key(client, job_id, 2)
    assert keys(client, job_id) == (2, 0)
    make_video(client, job_id)
    assert keys(client, job_id) == (2, 2) and video(client, job_id)["semitones"] == 2
    put_key(client, job_id, 0)
    make_video(client, job_id)
    assert keys(client, job_id) == (0, 0) and video(client, job_id)["semitones"] == 0


def test_a_timing_save_renders_in_the_saved_key(client):
    job_id = made(client)
    put_key(client, job_id, -3)
    doc = client.get(f"/jobs/{job_id}/timing").json()
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 202
    wait(client, job_id)
    assert keys(client, job_id) == (-3, -3) and video(client, job_id)["semitones"] == -3


def test_separating_again_renders_in_the_key_saved_meanwhile(client):
    job_id = made(client)
    client.separator.gate.clear()
    assert client.post(f"/jobs/{job_id}/separate", data={"model": "kim"}).status_code == 202
    put_key(client, job_id, 4)
    client.separator.gate.set()
    assert wait(client, job_id)["status"] == "done"
    assert keys(client, job_id) == (4, 4) and video(client, job_id)["semitones"] == 4


def test_a_new_karaoke_is_rendered_in_a_key_saved_before_its_video_was_made(client):
    client.separator.gate.clear()
    job_id = submit(client, model="htdemucs").json()["id"]
    put_key(client, job_id, 5)
    client.separator.gate.set()
    assert wait(client, job_id)["status"] == "done"
    assert keys(client, job_id) == (5, 5) and video(client, job_id)["semitones"] == 5


def test_a_key_saved_while_the_video_renders_is_not_the_videos(client):
    job_id = made(client)
    put_key(client, job_id, 1)
    client.render.during = lambda: put_key(client, job_id, 3)
    make_video(client, job_id)
    assert keys(client, job_id) == (3, 1) and video(client, job_id)["semitones"] == 1


def test_cleared_tracks_are_made_again_for_the_video(client):
    job_id = made(client)
    put_key(client, job_id, 2)
    d = client.app.state.store.dir(job_id)
    for track in ("instrumental.wav", "vocals.wav"):
        (d / track).unlink()
    make_video(client, job_id)
    assert keys(client, job_id) == (2, 2) and (d / "vocals.wav").exists()


def test_no_video_is_made_of_a_karaoke_that_is_running_unfinished_or_unknown(client):
    client.separator.gate.clear()
    job_id = submit(client, model="htdemucs").json()["id"]
    assert client.post(f"/jobs/{job_id}/render").status_code == 409
    assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    client.separator.gate.set()
    wait(client, job_id)
    assert client.post(f"/jobs/{job_id}/render").status_code == 409  # no timing
    assert client.post("/jobs/nothing/render").status_code == 404


def test_uploads_are_in_the_saved_key_and_the_video_in_another_is_not_sent(client, google):
    job_id = made(client)
    put_key(client, job_id, -2)
    d = client.app.state.store.dir(job_id)
    before = (d / "karaoke.mp4").read_bytes()
    assert uploaded(client, job_id)["upload_error"] is None
    assert {title: v["semitones"] for title, v in sent(google).items()} == dict.fromkeys(BOTH, -2)
    assert (d / "karaoke.mp4").read_bytes() == before and keys(client, job_id) == (-2, 0)


def test_the_video_in_the_saved_key_is_the_one_uploaded(client, google):
    job_id = made(client)
    put_key(client, job_id, -2)
    make_video(client, job_id)
    client.render.fail = 0.0  # no other may be rendered for this version
    assert uploaded(client, job_id, ["karaoke"])["upload_error"] is None
    assert sent(google)["karaoke"]["semitones"] == -2
