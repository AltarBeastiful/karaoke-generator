"""The timing history, seen through the API and the karaoke's folder."""
import json
import os
import shutil

import pytest

from karaoke import pipeline

from . import test_align_again as again
from . import test_separate_again as separately
from .test_api import client, finished_job, save, wait  # noqa: F401 - client is the fixture
from .test_cleanup import clean_up, run_out_of_room

align_client = again.client  # the fixtures with a stubbed aligner and a stubbed separator
separate_client = separately.client


def history(client, job_id):
    """The kept timings, in order."""
    d = client.app.state.store.dir(job_id) / "history"
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))]


def moved(doc, by=0.2):
    doc = json.loads(json.dumps(doc))
    doc["lines"][0]["words"][0]["start"] += by
    return doc


def test_the_first_save_keeps_the_timing_as_it_was_and_as_saved(client):
    job_id, original = finished_job(client)
    assert history(client, job_id) == []

    saved = save(client, job_id, moved(original))

    before, after = history(client, job_id)
    assert before["timing"] == original
    assert after["timing"] == saved
    assert before["at"] < after["at"]


def test_every_later_save_adds_one(client):
    job_id, original = finished_job(client)
    first = save(client, job_id, moved(original))
    second = save(client, job_id, moved(first))

    kept = history(client, job_id)

    assert [entry["timing"] for entry in kept] == [original, first, second]
    assert [entry["at"] for entry in kept] == sorted(entry["at"] for entry in kept)


def test_a_refused_save_adds_nothing(client):
    job_id, original = finished_job(client)
    broken = moved(original)
    broken["lines"][0]["words"][0]["start"] = "soon"
    assert client.put(f"/jobs/{job_id}/timing", json=broken).status_code == 400
    assert history(client, job_id) == []

    save(client, job_id, moved(original))
    assert client.put(f"/jobs/{job_id}/timing", json=broken).status_code == 400
    assert len(history(client, job_id)) == 2


def test_setting_marks_separating_again_and_rebuilding_add_nothing(separate_client):
    client = separate_client
    job_id = separately.made(client)
    text = client.get(f"/jobs/{job_id}/timing").json()["lines"][0]["words"][0]["text"]

    assert client.put(f"/jobs/{job_id}/marks", json={"mark": [[0, text]]}).status_code == 204
    assert separately.redone(client, job_id, "kim")["status"] == "done"
    run_out_of_room(client)
    assert client.get(f"/jobs/{job_id}/player").status_code == 200  # rebuilds the tracks
    assert wait(client, job_id)["action"] == "rebuild"

    assert history(client, job_id) == []


def test_aligning_again_without_saving_adds_nothing(align_client):
    job_id, doc = again.made(align_client)

    again.aligned(align_client, job_id, moved(doc))

    assert history(align_client, job_id) == []


def test_a_karaoke_saved_before_there_was_a_history_starts_one_at_its_next_save(client):
    job_id, original = finished_job(client)
    earlier = save(client, job_id, moved(original))
    shutil.rmtree(client.app.state.store.dir(job_id) / "history")  # as an older server left it

    saved = save(client, job_id, moved(earlier))

    assert [entry["timing"] for entry in history(client, job_id)] == [earlier, saved]


def test_cleaning_up_leaves_the_history_and_deleting_the_karaoke_removes_it(client):
    job_id, original = finished_job(client)
    save(client, job_id, moved(original))
    folder = client.app.state.store.dir(job_id)

    run_out_of_room(client)
    clean_up(client, days_later=1000)
    assert not (folder / "vocals.wav").exists()
    assert len(history(client, job_id)) == 2

    assert client.delete(f"/jobs/{job_id}").status_code == 204
    assert not folder.exists()


def test_the_history_counts_towards_storage(client):
    job_id, original = finished_job(client)
    save(client, job_id, moved(original))
    used = client.get("/storage").json()["used"]
    kept = client.app.state.store.dir(job_id) / "history"
    size = sum(p.stat().st_size for p in kept.iterdir())

    shutil.rmtree(kept)

    assert size > 0
    assert used - client.get("/storage").json()["used"] == size


def test_marks_leave_the_time_of_the_timing_to_be_kept(client):
    job_id, original = finished_job(client)
    stored = client.app.state.store.dir(job_id) / "timing.json"
    os.utime(stored, (1000, 1000))
    text = original["lines"][0]["words"][0]["text"]
    assert client.put(f"/jobs/{job_id}/marks", json={"mark": [[0, text]]}).status_code == 204

    save(client, job_id, moved(original))

    assert history(client, job_id)[0]["at"] == 1000


def fail_writing(monkeypatch, *names):
    """Make writing the files of these names fail, as on a full disk."""
    write = pipeline.write_json

    def failing(path, content):
        if path.name in names:
            raise OSError("No space left on device")
        write(path, content)

    monkeypatch.setattr(pipeline, "write_json", failing)


def test_a_save_stands_when_its_history_entry_cannot_be_written(client, monkeypatch):
    job_id, original = finished_job(client)
    fail_writing(monkeypatch, "00002.json")

    saved = save(client, job_id, moved(original))  # accepted, and rendered

    assert client.get(f"/jobs/{job_id}/timing").json() == saved
    assert [entry["timing"] for entry in history(client, job_id)] == [original]


def test_a_save_that_fails_leaves_nothing_in_the_history(client, monkeypatch):
    job_id, original = finished_job(client)
    fail_writing(monkeypatch, "timing.json")

    with pytest.raises(OSError):
        client.put(f"/jobs/{job_id}/timing", json=moved(original))

    assert history(client, job_id) == []
