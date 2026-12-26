"""The key a karaoke is sung in, kept with it, seen through the app."""
import pytest

from .test_api import client, submit, wait  # noqa: F401  (the fixture)


def made_one(client):
    job_id = submit(client).json()["id"]
    assert wait(client, job_id)["status"] == "done"
    return job_id


def key_of(client, job_id):
    return client.get(f"/jobs/{job_id}").json()["key"]


def put_key(client, job_id, key):
    return client.put(f"/jobs/{job_id}/key", json={"key": key})


def test_the_key_is_saved_without_processing_anything(client):
    job_id = made_one(client)
    assert key_of(client, job_id) == 0
    for key in (2, -6, 6, 0, -3):
        assert put_key(client, job_id, key).status_code == 204
        assert key_of(client, job_id) == key
    j = client.get(f"/jobs/{job_id}").json()
    assert j["status"] == "done" and client.calls == {"run": 1, "render": 0}


@pytest.mark.parametrize("body", [{"key": 7}, {"key": -7}, {"key": 1.5}, {"key": "2"}, {"key": True}, {}, [2], None])
def test_a_key_outside_minus_6_to_6_semitones_is_refused(client, body):
    job_id = made_one(client)
    assert put_key(client, job_id, 1).status_code == 204
    assert client.put(f"/jobs/{job_id}/key", json=body).status_code == 400
    assert key_of(client, job_id) == 1


def test_the_key_of_no_karaoke_cannot_be_saved(client):
    assert put_key(client, "nothing", 2).status_code == 404


def test_the_key_is_kept_through_a_timing_save(client):
    job_id = made_one(client)
    put_key(client, job_id, 2)
    doc = client.get(f"/jobs/{job_id}/timing").json()
    doc["lines"][0]["words"][0]["start"] += 0.2
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 202
    assert wait(client, job_id)["key"] == 2
