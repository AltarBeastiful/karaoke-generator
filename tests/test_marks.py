"""Marks kept with the karaoke, over the HTTP API."""
import threading

import pytest

from .conftest import make_doc
from .test_align_again import aligned, client, flat, made  # noqa: F401  (the fixture)
from .test_api import wait
from .test_fix_marked import ai  # noqa: F401  (the fixture)


def mark(client, job_id, mark=(), unmark=()):
    words = flat(stored(client, job_id))
    named = lambda places: [[i, words[i]["text"]] for i in places]
    return client.put(f"/jobs/{job_id}/marks", json={"mark": named(mark), "unmark": named(unmark)})


def stored(client, job_id):
    return client.get(f"/jobs/{job_id}/timing").json()


def marked(doc):
    return [i for i, w in enumerate(flat(doc)) if w.get("marked")]


def test_marks_are_stored_and_removed_and_nothing_else_changes(client):
    job_id, doc = made(client)
    order = list(client.order)
    assert mark(client, job_id, [1, 6]).status_code == 204
    assert marked(stored(client, job_id)) == [1, 6]
    assert mark(client, job_id, mark=[2], unmark=[1]).status_code == 204
    after = stored(client, job_id)
    assert marked(after) == [2, 6]
    assert mark(client, job_id, unmark=[2, 6]).status_code == 204
    assert stored(client, job_id) == doc
    assert client.order == order  # nothing was queued
    assert client.get(f"/jobs/{job_id}").json()["status"] == "done"


def test_a_mark_is_stored_while_a_render_runs(client, monkeypatch):
    job_id, doc = made(client)
    store = client.app.state.store
    held = threading.Event()
    store.submit(job_id, "render", lambda *a: held.wait(5))
    try:
        assert client.get(f"/jobs/{job_id}").json()["status"] in ("queued", "running")
        assert mark(client, job_id, [1]).status_code == 204
        assert marked(stored(client, job_id)) == [1]
    finally:
        held.set()
    wait(client, job_id)
    assert marked(stored(client, job_id)) == [1]


@pytest.mark.parametrize("body", [
    {"mark": [[15, "ends"]]}, {"mark": [[-1, "ends"]]}, {"unmark": [["1", "there"]]}, {"mark": [[True, "there"]]},
    {"mark": 1}, {"mark": [1]}, {"mark": [[1]]}, [1], {"mark": [[0, "hello"], [15, "ends"]]},
])
def test_marks_of_words_that_are_not_in_the_song_are_refused(client, body):
    job_id, doc = made(client)
    assert client.put(f"/jobs/{job_id}/marks", json=body).status_code == 400
    assert stored(client, job_id) == doc


def test_a_mark_is_refused_if_its_word_is_no_longer_at_that_place(client):
    job_id, doc = made(client)
    r = client.put(f"/jobs/{job_id}/marks", json={"mark": [[0, "hello"], [1, "my"]], "unmark": [[2, "there"]]})
    assert r.status_code == 409
    assert r.json()["refused"] == [1, 2]
    assert "my" in r.json()["detail"]
    assert stored(client, job_id) == doc  # nothing of a request that is refused is stored


def test_a_karaoke_that_is_not_there_has_no_marks_to_store(client):
    assert client.put("/jobs/nothing/marks", json={"mark": [[1, "there"]]}).status_code == 404


def test_marks_follow_their_words_through_a_save(client):
    job_id, doc = made(client)
    mark(client, job_id, [1])
    doc = stored(client, job_id)
    flat(doc)[5]["start"] = 6.9
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 202
    wait(client, job_id)
    assert marked(stored(client, job_id)) == [1]


def test_a_save_changes_only_the_marks_its_document_says_something_about(client):
    job_id, page = made(client)  # the document as a page opened it, before any mark
    mark(client, job_id, [1, 2])  # from another device
    flat(page)[5]["start"] = 6.9
    flat(page)[2]["marked"] = False  # a mark this page took off
    flat(page)[3]["marked"] = True  # and one it set
    assert client.put(f"/jobs/{job_id}/timing", json=page).status_code == 202
    wait(client, job_id)
    after = stored(client, job_id)
    assert marked(after) == [1, 3]
    assert "marked" not in flat(after)[2]


def test_a_save_of_new_lyrics_keeps_the_stored_marks(client):
    job_id, page = made(client)
    mark(client, job_id, [1])
    page["lines"][0]["words"].insert(0, {"text": "oh", "start": 3.5, "end": 3.9})
    assert client.put(f"/jobs/{job_id}/timing", json=page).status_code == 202
    wait(client, job_id)
    assert marked(stored(client, job_id)) == [2]


def test_aligning_again_and_new_lyrics_keep_marks(client):
    job_id, doc = made(client)
    mark(client, job_id, [1, 3])
    doc = stored(client, job_id)
    assert marked(aligned(client, job_id, doc)) == [1, 3]
    lyrics = "oh " + " ".join(w["text"] for w in doc["lines"][0]["words"]) + "\n" + "\n".join(
        " ".join(w["text"] for w in line["words"]) for line in doc["lines"][1:])
    result = aligned(client, job_id, doc, lyrics=lyrics)
    assert [flat(result)[i]["text"] for i in marked(result)] == [flat(doc)[i]["text"] for i in (1, 3)]


def test_fix_marked_takes_the_mark_off_the_words_it_moves_only_in_its_proposal(client, ai):
    job_id, doc = made(client)
    mark(client, job_id, [1, 3])
    ai.fixes([1, 4.7])
    result = aligned(client, job_id, stored(client, job_id), marked=[1, 3])
    assert marked(result) == [3]
    assert flat(result)[1]["marked"] is False  # so that a save of it takes the mark off
    assert marked(stored(client, job_id)) == [1, 3]


def test_a_proposal_says_of_a_mark_only_what_the_request_said(client):
    job_id, page = made(client)
    mark(client, job_id, [1])
    flat(page)[3]["marked"] = False
    result = aligned(client, job_id, page)
    assert [(i, w["marked"]) for i, w in enumerate(flat(result)) if "marked" in w] == [(3, False)]
