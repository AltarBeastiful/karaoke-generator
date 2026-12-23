"""The queue and cancelling, seen through the API with stand-in runners."""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .conftest import make_doc
from .test_api import submit, wait


class Runners:
    """Stand-ins that hold every job until `release`d, and record the order jobs start in."""

    def __init__(self):
        self.started = []  # (action, title)
        self.gates = {}
        self.open = False
        self.report = ("aligning", None)  # what a held job keeps reporting

    def _hold(self, action, job_id, d, progress):
        title = json.loads((d / "options.json").read_text())["title"]
        gate = self.gates.setdefault(title, threading.Event())
        self.started.append((action, title))
        if self.open:
            return
        for _ in range(500):
            if gate.wait(0.01):
                gate.clear()
                return
            progress(*self.report)
        raise AssertionError(f"{title} was never released")

    def run(self, job_id, d, progress):
        (d / "instrumental.wav").write_bytes(b"RIFF")
        (d / "vocals.wav").write_bytes(b"RIFF")
        self._hold("run", job_id, d, progress)
        (d / "timing.json").write_text(json.dumps(make_doc()))
        (d / "karaoke.mp4").write_bytes(b"mp4")

    def render(self, job_id, d, progress):
        self._hold("render", job_id, d, progress)

    def rebuild(self, job_id, d, progress):
        self._hold("rebuild", job_id, d, progress)
        (d / "instrumental.wav").write_bytes(b"RIFF")
        (d / "vocals.wav").write_bytes(b"RIFF")

    def release(self, title):
        self.gates.setdefault(title, threading.Event()).set()


def until(check):
    for _ in range(300):
        if check():
            return
        time.sleep(0.01)
    raise AssertionError("never happened")


@pytest.fixture
def runners():
    return Runners()


def stop_server(store, runners, title):
    """Shut the store down and let the job it was processing end, as if the process were gone."""
    workers = [t for t in threading.enumerate() if t.name == "karaoke-worker"]
    store.shutdown()
    runners.release(title)
    for t in workers:
        t.join(5)


def app_for(data, runners):
    return create_app(data, run=runners.run, rerender=runners.render, rebuild=runners.rebuild)


@pytest.fixture
def client(tmp_path, monkeypatch, runners):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    with TestClient(app_for(tmp_path, runners)) as c:
        yield c
        runners.open = True
        for gate in runners.gates.values():
            gate.set()


def job(client, job_id):
    return client.get(f"/jobs/{job_id}").json()


def add(client, title, **extra):
    return submit(client, title=title, **extra).json()["id"]


def finished(client, runners, title):
    job_id = add(client, title)
    runners.release(title)
    wait(client, job_id)
    return job_id


def rerender(client, job_id):
    r = client.put(f"/jobs/{job_id}/timing", json=client.get(f"/jobs/{job_id}/timing").json())
    assert r.status_code == 202, r.text


# ------------------------------------------------------------------ the queue


def test_one_job_runs_at_a_time_and_the_others_are_numbered(client, runners):
    first, second, third = (add(client, t) for t in ("A", "B", "C"))
    until(lambda: job(client, first)["status"] == "running")
    assert [job(client, j)["position"] for j in (first, second, third)] == [None, 1, 2]
    assert [job(client, j)["status"] for j in (second, third)] == ["queued", "queued"]
    for title, job_id in (("A", first), ("B", second), ("C", third)):
        runners.release(title)
        wait(client, job_id)
    assert runners.started == [("run", "A"), ("run", "B"), ("run", "C")]


def test_a_re_render_goes_ahead_of_waiting_songs_but_never_interrupts(client, runners):
    old, older = finished(client, runners, "old"), finished(client, runners, "older")
    running, waiting = add(client, "A"), add(client, "B")
    until(lambda: job(client, running)["status"] == "running")
    rerender(client, old)
    rerender(client, older)
    assert [job(client, j)["position"] for j in (old, older, waiting)] == [1, 2, 3]
    assert job(client, running)["status"] == "running"


def test_a_restart_keeps_the_order(tmp_path, monkeypatch, runners):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    with TestClient(app_for(tmp_path, runners)) as c:
        old = finished(c, runners, "old")
        running, b, third = add(c, "A"), add(c, "B"), add(c, "C")
        until(lambda: job(c, running)["status"] == "running")
        rerender(c, old)
        # what a server that stops here leaves on disk
        saved = {p: p.read_text() for p in tmp_path.glob("jobs/*/job.json")}
        stop_server(c.app.state.store, runners, "A")
    for path, text in saved.items():
        path.write_text(text)
    again = Runners()
    with TestClient(app_for(tmp_path, again)) as c:
        until(lambda: again.started)
        assert [job(c, j)["position"] for j in (running, old, b, third)] == [None, 1, 2, 3]
        again.open = True
        again.release("A")
        wait(c, third)
    assert again.started == [("run", "A"), ("render", "old"), ("run", "B"), ("run", "C")]


# ------------------------------------------------------------------ what a job reports


def test_a_running_job_reports_its_step_how_far_it_is_and_since_when(client, runners):
    runners.report = ("separating", 0.25)
    before = time.time()
    job_id = add(client, "A")
    until(lambda: job(client, job_id)["fraction"] == 0.25)
    j = job(client, job_id)
    assert j["stage"] == "separating"
    assert before <= j["started"] <= time.time() and 0 <= j["elapsed"] <= time.time() - before
    runners.report = ("decoding", None)
    until(lambda: job(client, job_id)["stage"] == "decoding")
    assert job(client, job_id)["fraction"] is None
    runners.release("A")
    j = wait(client, job_id)
    assert (j["fraction"], j["started"], j["elapsed"]) == (None, None, None)


def test_reports_within_a_step_leave_the_saved_karaoke_alone(client, runners, tmp_path):
    runners.report = ("separating", 0.1)
    job_id = add(client, "A")
    until(lambda: job(client, job_id)["fraction"] == 0.1)
    path = tmp_path / "jobs" / job_id / "job.json"
    written, updated = path.stat().st_mtime_ns, job(client, job_id)["updated"]
    for fraction in (0.2, 0.3, 0.4):
        runners.report = ("separating", fraction)
        until(lambda: job(client, job_id)["fraction"] == fraction)
    assert (path.stat().st_mtime_ns, job(client, job_id)["updated"]) == (written, updated)


# ------------------------------------------------------------------ cancelling


def cancel(client, job_id):
    return client.post(f"/jobs/{job_id}/cancel")


def test_cancelling_a_waiting_job_takes_it_out_of_the_queue(client, runners):
    first, second, third = (add(client, t) for t in ("A", "B", "C"))
    until(lambda: runners.started)
    r = cancel(client, second)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert job(client, third)["position"] == 1
    runners.release("A")
    runners.release("C")
    wait(client, third)
    assert runners.started == [("run", "A"), ("run", "C")]
    assert client.delete(f"/jobs/{second}").status_code == 204


def test_cancelling_the_running_job_stops_it_and_the_next_one_starts(client, runners):
    first, second = add(client, "A"), add(client, "B")
    until(lambda: job(client, first)["status"] == "running")
    assert cancel(client, first).status_code == 200
    j = wait(client, first)
    assert (j["status"], j["error"], j["stage"], j["cancelling"]) == ("cancelled", None, None, False)
    assert "karaoke.mp4" not in j["files"]
    until(lambda: job(client, second)["status"] == "running")


def test_a_step_that_reports_rarely_shows_as_cancelling_until_it_stops(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    gate = threading.Event()

    def run(job_id, d, progress):
        progress("decoding")
        gate.wait(5)
        progress("separating")

    with TestClient(create_app(tmp_path, run=run)) as c:
        job_id = add(c, "A")
        until(lambda: job(c, job_id)["stage"] == "decoding")
        assert cancel(c, job_id).json()["cancelling"] is True
        assert job(c, job_id)["status"] == "running"
        gate.set()
        assert wait(c, job_id)["status"] == "cancelled"


@pytest.mark.parametrize("state", ["done", "cancelled"])
def test_only_a_queued_or_running_job_can_be_cancelled(client, runners, state):
    job_id = add(client, "A")
    if state == "done":
        runners.release("A")
    else:
        cancel(client, job_id)
    wait(client, job_id)
    assert cancel(client, job_id).status_code == 409
    assert job(client, job_id)["status"] == state
    assert cancel(client, "nope").status_code == 404


@pytest.mark.parametrize("waiting", [False, True], ids=["running", "waiting"])
def test_a_cancelled_re_render_keeps_the_video_and_the_saved_timing(client, runners, waiting):
    job_id = finished(client, runners, "old")
    finished_at = job(client, job_id)["finished"]
    if waiting:
        add(client, "A")
        until(lambda: ("run", "A") in runners.started)
    doc = client.get(f"/jobs/{job_id}/timing").json()
    doc["lines"][0]["words"][0]["start"] = 3.8
    client.put(f"/jobs/{job_id}/timing", json=doc)
    if not waiting:
        until(lambda: ("render", "old") in runners.started)
    cancel(client, job_id)
    j = wait(client, job_id)
    assert (j["status"], j["error"], j["action"], j["finished"]) == ("done", None, "run", finished_at)
    assert "karaoke.mp4" in j["files"]
    assert client.get(f"/jobs/{job_id}/timing").json()["lines"][0]["words"][0]["start"] == 3.8


def test_a_cancelled_rebuild_puts_back_the_earlier_outcome(client, runners, tmp_path):
    job_id = finished(client, runners, "old")
    (tmp_path / "jobs" / job_id / "vocals.wav").unlink()
    client.get(f"/jobs/{job_id}/player")
    until(lambda: ("rebuild", "old") in runners.started)
    cancel(client, job_id)
    j = wait(client, job_id)
    assert (j["status"], j["action"]) == ("done", "run")


def test_a_job_being_cancelled_when_the_server_stopped_is_not_run_again(tmp_path, monkeypatch, runners):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    with TestClient(app_for(tmp_path, runners)) as c:
        job_id = add(c, "A")
        until(lambda: runners.started)
        store = c.app.state.store
        saved = {**store.get(job_id), "cancelling": True}
        stop_server(store, runners, "A")
    (tmp_path / "jobs" / job_id / "job.json").write_text(json.dumps(saved))
    again = Runners()
    with TestClient(app_for(tmp_path, again)) as c:
        assert job(c, job_id)["status"] == "cancelled" and not again.started


@pytest.mark.parametrize("days,left", [(6.9, True), (7.1, False)])
def test_a_cancelled_new_karaoke_is_removed_like_a_failed_one(client, days, left):
    job_id = add(client, "A")
    cancel(client, job_id)
    wait(client, job_id)
    client.app.state.store.clean_up(now=time.time() + days * 24 * 3600)
    assert (client.get(f"/jobs/{job_id}").status_code == 200) is left
