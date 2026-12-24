"""Fix marked over the HTTP API, with a stand-in for the AI command."""
import json
import sys

import numpy as np
import pytest

from karaoke import fix, vad

from .conftest import make_doc
from .test_align_again import aligned, client, flat, made, start_align  # noqa: F401  (the fixture)
from .test_api import wait


@pytest.fixture
def ai(tmp_path, monkeypatch):
    """A command that answers with `ai.fixes`, keeping the prompt in `ai.asked()`."""
    monkeypatch.setattr(vad, "pauses", lambda *a: [])  # the made-up vocals are silent all through
    script, prompt, answer = tmp_path / "ai.py", tmp_path / "prompt.txt", tmp_path / "answer.json"
    held = tmp_path / "held"  # the command answers once this is gone
    script.write_text(
        "import json, pathlib, sys, time\n"
        f"pathlib.Path({str(prompt)!r}).write_text(sys.stdin.read())\n"
        f"while pathlib.Path({str(held)!r}).exists(): time.sleep(0.05)\n"
        f"print(json.dumps({{'result': pathlib.Path({str(answer)!r}).read_text()}}))\n")
    monkeypatch.setenv("KARAOKE_LLM_CMD", f"{sys.executable} {script}")

    class AI:
        def fixes(self, *fixes):
            answer.write_text(json.dumps({"fixes": fixes}))

        def asked(self):
            return prompt.read_text()

        def hold(self):
            held.touch()

        def release(self):
            held.unlink(missing_ok=True)

    stand_in = AI()
    yield stand_in
    stand_in.release()


def fixed(client, job_id, doc, marked):
    return aligned(client, job_id, doc, marked=marked)


def starts(doc):
    return [w["start"] for w in flat(doc)]


def test_only_marked_words_move_and_nothing_is_stored_or_aligned(client, ai):
    job_id, doc = made(client)  # without the AI review option
    ai.fixes([1, 4.7], [2, 5.3])  # word 2 is not marked
    result = fixed(client, job_id, doc, [1])

    assert starts(result) == [4.0, 4.7, *starts(make_doc())[2:]]
    moved = flat(result)[1]
    assert moved["checked"] is True and moved["flags"] == []
    assert flat(result)[0]["end"] == 4.7  # up to the next word, as ever
    assert [w["was"] for w in flat(result)] == list(range(15))
    assert [w["was_saved"] for w in flat(result)] == list(range(15))
    assert result["fixed"] == 1 and result["unfixed"] == []
    assert client.aligner.asked == []
    assert client.get(f"/jobs/{job_id}/timing").json() == make_doc()


@pytest.mark.parametrize("marked, fixes, moved", [
    ([1], [[1, 5.2]], {}),                                  # past the next word
    ([1], [[1, 4.0]], {}),                                  # onto the one before
    ([1, 2], [[1, 5.2], [2, 5.4]], {1: 5.2, 2: 5.4}),       # together they keep the order
    ([1, 6], [[1, 4.7], [6, 8.2]], {1: 4.7}),               # one bad move leaves the good one
    ([1], [[1, 4.5]], {}),                                  # where it was
    ([1, 2], [[1, "soon"], [99, 1.0]], {}),                 # says nothing
])
def test_moves_that_break_word_order_are_dropped(client, ai, marked, fixes, moved):
    job_id, doc = made(client)
    ai.fixes(*fixes)
    result = fixed(client, job_id, doc, marked)

    assert starts(result) == [moved.get(i, s) for i, s in enumerate(starts(make_doc()))]
    assert result["unfixed"] == [i for i in marked if i not in moved]
    assert [i for i, w in enumerate(flat(result)) if w.get("checked")] == sorted(moved)


def test_a_move_into_a_pause_is_dropped(client, ai, monkeypatch):
    monkeypatch.setattr(vad, "pauses", lambda *a: [(4.55, 4.95)])
    job_id, doc = made(client)
    ai.fixes([1, 4.75], [2, 5.1])
    result = fixed(client, job_id, doc, [1, 2])

    assert starts(result)[1:3] == [4.5, 5.1]
    assert result["unfixed"] == [1]


def test_the_ai_is_shown_the_lines_with_marked_words_and_the_vocals(client, ai):
    job_id, doc = made(client)
    ai.fixes([1, 4.7])
    fixed(client, job_id, doc, [1])

    rows = [json.loads(line) for line in ai.asked().splitlines() if line.startswith('{"words"')]
    assert len(rows) == 1
    assert rows[0]["words"][:2] == [[0, "hello", 4.0], [1, "there", 4.5, "WRONG"]]
    assert rows[0]["from"] == 2.48  # 1.5 s before the line, on the 40 ms grid
    assert len(rows[0]["loud"]) == len(rows[0]["change"]) == 125  # to 2 s after its last start


@pytest.mark.parametrize("command, why", [
    ("no-such-review-command", "AI review command not found: no-such-review-command"),
    (f"{sys.executable} -c \"print('I cannot')\"", "LLM answer was not JSON"),
    (f"{sys.executable} -c \"print(1234)\"", "LLM answer was not JSON"),
    (f"{sys.executable} -c \"print('{{}}')\"", "the AI's answer has no list of fixes"),
])
def test_an_ai_that_cannot_be_asked_says_why_and_gives_no_result(client, monkeypatch, command, why):
    monkeypatch.setenv("KARAOKE_LLM_CMD", command)
    job_id, doc = made(client)
    assert start_align(client, job_id, doc, marked=[1]).status_code == 202
    job = wait(client, job_id)

    assert job["align_error"] == why and job["status"] == "done"
    assert client.get(f"/jobs/{job_id}/align").status_code == 404
    assert client.get(f"/jobs/{job_id}/timing").json() == make_doc()


@pytest.mark.parametrize("marked", [[], [15], [-1], ["1"], [True], 1])
def test_marked_words_that_are_not_in_the_song_are_refused(client, marked):
    job_id, doc = made(client)
    assert start_align(client, job_id, doc, marked=marked).status_code == 400


def test_the_job_says_it_is_fixing_and_aligning_again_says_it_is_not(client, ai):
    job_id, doc = made(client)
    ai.fixes([1, 4.7])
    fixed(client, job_id, doc, [1])
    assert client.get(f"/jobs/{job_id}").json()["fixing"] is True
    aligned(client, job_id, doc)
    assert client.get(f"/jobs/{job_id}").json()["fixing"] is False


def test_vocals_a_whole_number_of_steps_long_have_their_curves():
    sr = 44100
    loud, change = fix.curves(np.zeros(25 * 1764, dtype="float32"), sr)  # 1 s: 25 steps of 40 ms
    assert len(loud) == len(change) == 26


def saved_as_retimed(client, job_id, doc):
    """Save `doc`, and return the words the change record says a person retimed."""
    r = client.put(f"/jobs/{job_id}/timing", json=doc)
    assert r.status_code == 202, r.text
    wait(client, job_id)
    return client.get(f"/jobs/{job_id}").json()["changes"][-1]["words"]


def moved_by_hand(doc, i, start):
    """Nudge a word, which does not pin it."""
    flat(doc)[i].update(start=start, seen=True)


def test_saving_after_fix_marked_keeps_earlier_hand_moves_as_retimed(client, ai):
    job_id, doc = made(client)
    moved_by_hand(doc, 5, 6.9)
    ai.fixes([1, 4.7])
    result = fixed(client, job_id, doc, [1])
    assert saved_as_retimed(client, job_id, result) == [1, 5]


@pytest.mark.parametrize("runs", [1, 2], ids=["once", "twice"])
def test_saving_after_fix_marked_does_not_take_the_aligners_moves_for_hand_moves(client, ai, runs):
    job_id, doc = made(client)
    client.aligner.shift = 0.3
    result = aligned(client, job_id, doc)  # every word 0.3 s later, unsaved
    moved_by_hand(result, 5, 7.1)
    ai.fixes([1, 4.7])
    result = fixed(client, job_id, result, [1])
    if runs == 2:
        ai.fixes([2, 5.2])
        result = fixed(client, job_id, result, [2])
    assert saved_as_retimed(client, job_id, result) == ([1, 5] if runs == 1 else [1, 2, 5])
