"""Aligning again over the HTTP API, with a stubbed aligner in place of the model."""
import json
import sys
import threading
import time
from difflib import SequenceMatcher

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import align, vad
from karaoke.api import create_app

from .conftest import make_doc
from .test_api import submit, wait


class Aligner:
    """Stands in for `align.align`: every unpinned word comes out `shift` seconds later than in `doc`. A word
    that is not in `doc` comes out shortly after the one before it."""

    def __init__(self, doc):
        self.old = [w["start"] for line in doc["lines"] for w in line["words"]]
        self.texts = [w["text"] for line in doc["lines"] for w in line["words"]]
        self.shift = 0.1
        self.error = None
        self.flags = {}  # by word's place in the song
        self.gate = threading.Event()  # clear it to hold the alignment
        self.gate.set()
        self.asked = []  # (lines of word texts, pins)

    def __call__(self, vocals, sr, lines, pauses=None, report=None, pins=None):
        self.asked.append(([[w.text for w in line.words] for line in lines], dict(pins)))
        for _ in range(500):
            if self.gate.wait(0.02):
                break
            report(0.5)
        if self.error:
            raise self.error
        texts = [w.text for line in lines for w in line.words]
        starts = [None] * len(texts)
        for a, b, n in SequenceMatcher(None, self.texts, texts, autojunk=False).get_matching_blocks():
            starts[b:b + n] = self.old[a:a + n]
        for k, start in enumerate(starts):
            if start is None:
                starts[k] = round((starts[k - 1] if k else 0) + 0.2, 3)
        out, i = [], 0
        for line in lines:
            out.append([])
            for w in line.words:
                start = pins[i] if i in pins else round(starts[i] + self.shift, 3)
                out[-1].append(align.TimedWord(w.text, start, start + 0.3, 0.9, list(self.flags.get(i, []))))
                i += 1
        return out


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    aligner = Aligner(make_doc())
    render_gate = threading.Event()
    render_gate.set()
    order = []

    def run(job_id, d, progress):
        order.append(("run", job_id))
        render_gate.wait(5)
        for stem in ("instrumental.wav", "vocals.wav"):
            sf.write(d / stem, np.zeros(20 * 8000, dtype="float32"), 8000)
        (d / "timing.json").write_text(json.dumps(make_doc()))
        (d / "karaoke.mp4").write_bytes(b"mp4")

    def rerender(job_id, d, progress):
        order.append(("render", job_id))

    def aligning(*args, **kwargs):
        order.append(("align", None))
        return aligner(*args, **kwargs)

    app = create_app(tmp_path, run=run, rerender=rerender, aligner=aligning)
    with TestClient(app) as c:
        c.aligner, c.run_gate, c.order, c.data = aligner, render_gate, order, tmp_path
        yield c
        aligner.gate.set()
        render_gate.set()


def made(client, **extra):
    job_id = submit(client, **extra).json()["id"]
    wait(client, job_id)
    return job_id, client.get(f"/jobs/{job_id}/timing").json()


def start_align(client, job_id, doc, **body):
    return client.post(f"/jobs/{job_id}/align", json={"timing": doc, **body})


def aligned(client, job_id, doc, **body):
    r = start_align(client, job_id, doc, **body)
    assert r.status_code == 202, r.text
    job = wait(client, job_id)
    assert job["align_error"] is None, job["align_error"]
    return client.get(f"/jobs/{job_id}/align").json()


def flat(doc):
    return [w for line in doc["lines"] for w in line["words"]]


def pin(word, start=None):
    word.update(start=word["start"] if start is None else start, checked=True, flags=[])


def test_the_result_is_returned_apart_and_nothing_stored_changes(client):
    job_id, doc = made(client)
    before = client.get(f"/jobs/{job_id}").json()
    pin(flat(doc)[1], 4.7)
    proposal = aligned(client, job_id, doc)

    assert client.aligner.asked[-1][1] == {1: 4.7}
    assert [w["start"] for w in flat(proposal)][:3] == [4.1, 4.7, 5.1]
    assert flat(proposal)[1]["checked"] is True
    # ends follow the same rule as a new karaoke's: up to the next word
    assert flat(proposal)[0]["end"] == 4.7
    assert [w["was"] for w in flat(proposal)] == list(range(15))

    assert client.get(f"/jobs/{job_id}/timing").json() == make_doc()
    after = client.get(f"/jobs/{job_id}").json()
    for key in ("status", "action", "error", "finished", "review", "changes"):
        assert after[key] == before[key], key
    assert ("render", job_id) not in client.order


def test_a_pinned_word_keeps_an_end_set_by_hand_also_one_not_saved_yet(client):
    job_id, doc = made(client)
    first, second, third = flat(doc)[:3]
    pin(first)
    first["end"] = 4.25  # set on the page, not saved: differs from the stored 4.4
    pin(second)
    pin(third)
    third.update(end=5.2, end_set=True)
    out = flat(aligned(client, job_id, doc))
    assert (out[0]["end"], out[0]["end_set"]) == (4.25, True)
    assert out[1]["end"] == third["start"] and not out[1].get("end_set")
    assert (out[2]["end"], out[2]["end_set"]) == (5.2, True)


def test_unsure_words_are_flagged_and_realigned_words_lose_their_old_flags(client):
    job_id, doc = made(client)
    flat(doc)[0]["flags"] = ["pushed"]
    client.aligner.flags = {2: ["split_across_pause"]}
    proposal = aligned(client, job_id, doc)
    assert flat(proposal)[0]["flags"] == []
    assert [(r["line"], r["word"], r["reasons"]) for r in proposal["review"]][0] == (0, 2, ["split_across_pause"])


def test_new_lyrics_keep_the_pins_of_unchanged_words_and_flag_the_new_ones(client):
    job_id, doc = made(client)
    pin(flat(doc)[1], 4.7)  # "there"
    client.aligner.old = [4.0, 4.2] + client.aligner.old[1:]
    text = "hello brave there my friend\nsing along with me\n\nsecond part begins\nand then it ends"
    proposal = aligned(client, job_id, doc, lyrics=text)
    words = flat(proposal)
    assert client.aligner.asked[-1][1] == {2: 4.7}
    assert words[1]["text"] == "brave" and words[1]["flags"] == ["added"] and "was" not in words[1]
    assert words[2]["was"] == 1 and words[2]["checked"] and words[2]["flags"] == []
    assert words[2]["was_saved"] == 1 and "was_saved" not in words[1]


def test_without_new_lyrics_the_recorded_ones_are_aligned_with_their_blocks(client):
    job_id, doc = made(client)
    d = client.data / "jobs" / job_id
    (d / "lyrics_used.txt").write_text("hello there my friend sing along with me\n\n"
                                       "second part begins and then it ends\n")
    aligned(client, job_id, doc)
    assert [len(line) for line in client.aligner.asked[-1][0]] == [8, 7]


@pytest.mark.parametrize("break_it,status,msg", [
    (lambda d: (d / "vocals.wav").unlink(), 409, "cleared"),
    (lambda d: (d / "instrumental.wav").unlink(), 409, "cleared"),
    (lambda d: (d / "timing.json").unlink(), 409, "no timing"),
])
def test_refused_when_there_is_nothing_to_align(client, break_it, status, msg):
    job_id, doc = made(client)
    break_it(client.data / "jobs" / job_id)
    r = start_align(client, job_id, doc)
    assert r.status_code == status and msg in r.json()["detail"], r.text


def test_refused_while_running_and_for_bad_documents_and_lyrics(client):
    job_id, doc = made(client)
    assert client.get(f"/jobs/{job_id}/align").status_code == 404
    r = start_align(client, job_id, {"lines": []})
    assert r.status_code == 400 and "invalid timing" in r.json()["detail"]
    r = start_align(client, job_id, doc, lyrics=" \n ")
    assert r.status_code == 400 and "empty" in r.json()["detail"]
    client.aligner.gate.clear()
    assert start_align(client, job_id, doc).status_code == 202
    r = start_align(client, job_id, doc)
    assert r.status_code == 409 and "still running" in r.json()["detail"]
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 409


def outcome(job):
    return {k: job[k] for k in ("status", "action", "error", "finished")}


def test_a_failure_says_why_and_leaves_the_karaoke_as_it_was(client):
    job_id, doc = made(client)
    before = client.get(f"/jobs/{job_id}").json()
    aligned(client, job_id, doc)
    client.aligner.error = align.AlignmentError("the words do not fit after “a”")
    start_align(client, job_id, doc)
    job = wait(client, job_id)
    assert outcome(job) == outcome(before)
    assert job["align_error"] == "the words do not fit after “a”"
    assert client.get(f"/jobs/{job_id}/align").status_code == 404  # the earlier result is not this run's


def test_cancelling_leaves_the_karaoke_as_it_was(client):
    job_id, doc = made(client)
    client.store = client.app.state.store
    client.store.update(job_id, status="failed", action="render", error="boom")  # a render that had failed
    before = client.get(f"/jobs/{job_id}").json()
    client.aligner.gate.clear()
    start_align(client, job_id, doc)
    assert client.post(f"/jobs/{job_id}/cancel").status_code == 200
    job = wait(client, job_id)
    assert outcome(job) == outcome(before)
    assert job["align_error"] is None and job["cancelled_at"]
    assert client.get(f"/jobs/{job_id}/align").status_code == 404


def test_it_goes_ahead_of_songs_not_yet_started(client):
    job_id, doc = made(client)
    client.run_gate.clear()
    first = submit(client).json()["id"]
    second = submit(client).json()["id"]
    for _ in range(100):
        if client.get(f"/jobs/{first}").json()["status"] == "running":
            break
        time.sleep(0.02)
    r = start_align(client, job_id, doc)
    assert r.json()["position"] == 1
    client.run_gate.set()
    wait(client, second)
    assert [what for what, _ in client.order[1:]] == ["run", "align", "run"]


def test_saving_a_result_does_not_take_the_aligners_ends_for_set_by_hand(client):
    job_id, doc = made(client)
    client.aligner.shift = 0  # same starts, but ends by the rule of a new karaoke
    proposal = aligned(client, job_id, doc)
    assert flat(proposal)[0]["end"] == 4.5  # stored: 4.4
    for w in flat(proposal):
        del w["was"], w["was_saved"]
    r = client.put(f"/jobs/{job_id}/timing", json=proposal)
    assert r.status_code == 202, r.text
    wait(client, job_id)
    saved = client.get(f"/jobs/{job_id}/timing").json()
    assert flat(saved)[0]["end"] == 4.5
    assert not any(w.get("end_set") for w in flat(saved))
    assert "realigned" not in saved


def test_without_new_lyrics_the_line_breaks_of_the_page_are_kept(client):
    job_id, doc = made(client)
    d = client.data / "jobs" / job_id
    (d / "lyrics_used.txt").write_text("\n".join(" ".join(w["text"] for w in ln["words"]) for ln in doc["lines"]))
    words = doc["lines"][0]["words"]  # broken in two on the page, and not saved
    doc["lines"][:1] = [{**doc["lines"][0], "words": words[:2]}, {**doc["lines"][0], "words": words[2:]}]
    for ln in doc["lines"]:
        del ln["text"]
    aligned(client, job_id, doc)
    assert [len(line) for line in client.aligner.asked[-1][0]] == [2, 2, 4, 3, 4]


def retimed(client, job_id):
    return client.get(f"/jobs/{job_id}/details").json()["retimed"]


def save(client, job_id, doc):
    r = client.put(f"/jobs/{job_id}/timing", json=doc)
    assert r.status_code == 202, r.text
    wait(client, job_id)
    return client.get(f"/jobs/{job_id}/timing").json()


def test_saving_a_result_counts_only_the_words_the_person_retimed(client):
    job_id, doc = made(client)
    pin(flat(doc)[1], 4.7)  # retimed, then aligned around
    proposal = aligned(client, job_id, doc)  # every other word moves
    pin(flat(proposal)[4], flat(proposal)[4]["start"] + 0.05)  # retimed after
    flat(proposal)[6]["start"] += 0.05  # and moved along with its line
    pin(flat(proposal)[8])  # marked as right where the aligner put it
    save(client, job_id, proposal)
    assert retimed(client, job_id) == 3


def test_the_count_of_retimed_words_follows_them_through_new_lyrics(client):
    job_id, doc = made(client)
    client.aligner.shift = 0
    flat(doc)[2]["start"] = 5.1  # "my"
    doc = save(client, job_id, doc)
    text = "well hello there my friend\nsing along with me\n\nsecond part begins\nand then it ends"
    proposal = aligned(client, job_id, doc, lyrics=text)
    save(client, job_id, proposal)
    assert retimed(client, job_id) == 1
    proposal = save(client, job_id, proposal)
    pin(flat(proposal)[3], 5.15)  # "my" again, now one place later
    save(client, job_id, proposal)
    assert retimed(client, job_id) == 1


@pytest.mark.parametrize("asked", [True, False])
def test_the_ai_review_looks_over_the_result_when_the_karaoke_has_it(client, tmp_path, monkeypatch, asked):
    starts = [w["start"] for w in make_doc()["lines"][0]["words"]]
    answer = {"lines": [{"line": 0, "starts": [starts[0] + 0.25, *[s + 0.1 for s in starts[1:]]], "why": "x"}]}
    script = tmp_path / "llm.py"
    script.write_text(f"import json, sys; sys.stdin.read(); print(json.dumps({{'result': {json.dumps(answer)!r}}}))")
    monkeypatch.setenv("KARAOKE_LLM_CMD", f"{sys.executable} {script}")
    monkeypatch.setattr(vad, "pauses", lambda *a: [])  # the made-up vocals are silent all through
    result = aligned(client, *made(client, llm_review="true" if asked else "false"))
    first = result["lines"][0]["words"][0]
    assert first["start"] == round(starts[0] + (0.25 if asked else 0.1), 3)
    assert ("llm_fixed" in first["flags"]) is asked


def test_a_review_that_cannot_run_still_gives_the_alignment_and_says_why(client, monkeypatch):
    monkeypatch.setenv("KARAOKE_LLM_CMD", "no-such-review-command")
    result = aligned(client, *made(client, llm_review="true"))
    assert result["review_skipped"] == "AI review command not found: no-such-review-command"


def test_a_start_moved_by_0_05_s_or_less_keeps_its_previous_time(client):
    job_id, doc = made(client)
    client.aligner.shift = 0.05
    flat(doc)[1]["start"] = 4.4  # "there", not saved: the aligner puts it at 4.55, further off
    out = flat(aligned(client, job_id, doc))
    assert [w["start"] for w in out][:4] == [4.0, 4.55, 5.0, 5.5]


def test_an_end_moved_by_0_05_s_or_less_keeps_its_previous_time_and_a_save_keeps_it(client):
    job_id, doc = made(client)
    client.aligner.shift = 0
    flat(doc)[0]["end"] = 4.47  # "hello", set by hand, not saved: aligning ends it at 4.5, where "there" starts
    flat(doc)[1]["end"] = 4.98  # "there": likewise, at 5.0
    proposal = aligned(client, job_id, doc)
    assert [(w["end"], w.get("end_set")) for w in flat(proposal)[:2]] == [(4.47, True), (4.98, True)]
    saved = flat(save(client, job_id, proposal))
    assert [w["end"] for w in saved[:2]] == [4.47, 4.98]


def test_an_end_the_server_worked_out_stays_through_a_save_when_it_moved_little(client):
    job_id, doc = made(client)
    client.aligner.shift = 0
    stored = client.data / "jobs" / job_id / "timing.json"
    flat(doc)[0]["end"] = 4.47  # as stored: by the rule of a new karaoke it would be 4.5
    stored.write_text(json.dumps(doc))
    proposal = aligned(client, job_id, doc)
    assert flat(proposal)[0]["end"] == 4.47
    saved = flat(save(client, job_id, proposal))[0]
    assert saved["end"] == 4.47 and not saved.get("end_set")


def test_a_previous_time_is_not_kept_where_it_would_put_the_words_out_of_order(client):
    job_id, doc = made(client)
    client.aligner.shift = 0
    client.aligner.old[1:3] = [4.46, 4.58]  # "there" 0.04 s early, "my" far earlier: 4.5 would be 0.08 s from it
    proposal = aligned(client, job_id, doc)
    assert [w["start"] for w in flat(proposal)][:3] == [4.0, 4.46, 4.58]
    assert flat(proposal)[0]["end"] == 4.46


def test_a_hand_move_kept_by_the_0_05_s_rule_is_still_saved_as_one(client):
    job_id, doc = made(client)
    client.aligner.shift = 0
    flat(doc)[1]["start"] = 4.53  # "there", moved by hand, not saved: the aligner puts it back at 4.5
    proposal = aligned(client, job_id, doc)
    assert flat(proposal)[1]["start"] == 4.53
    assert save(client, job_id, proposal)["changes"][-1]["words"] == [1]


def test_a_time_of_an_earlier_run_kept_by_the_0_05_s_rule_is_not_a_hand_move(client):
    job_id, doc = made(client)
    client.aligner.shift = 0.3
    first = aligned(client, job_id, doc)
    client.aligner.shift = 0.32
    again = aligned(client, job_id, first)
    assert save(client, job_id, again)["changes"][-1]["words"] == []


def test_a_save_records_which_starts_aligning_replaced(client):
    job_id, doc = made(client)
    client.aligner.shift = 0
    flat(doc)[1]["start"] = 4.7
    doc = save(client, job_id, doc)
    saved = save(client, job_id, aligned(client, job_id, doc))
    assert saved["changes"][-1]["replaced"] == [1]


def test_the_key_is_kept_through_aligning_again(client):
    job_id, doc = made(client)
    assert client.put(f"/jobs/{job_id}/key", json={"key": 3}).status_code == 204
    aligned(client, job_id, doc)
    assert client.get(f"/jobs/{job_id}").json()["key"] == 3
