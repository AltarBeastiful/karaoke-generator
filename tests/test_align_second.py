"""Aligning again with a second aligner, over the HTTP API, with both aligners stubbed."""
import json
import shlex
import sys

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import align, media, separate, vad
from karaoke.api import create_app

from .conftest import make_doc
from .test_align_again import Aligner, aligned, flat, made, pin, save
from .test_api import submit, wait


class Echora:
    """Stands in for a second aligner: every word starts where `doc` has it and is held 0.3 s."""

    def __init__(self):
        self.error = None
        self.moved = {}  # by word's place in the song: seconds later it hears that word start
        self.asked = []  # the lines of each call
        self.old = {}
        for w in flat(make_doc()):
            self.old.setdefault(w["text"], w["start"])

    def __call__(self, audio, lines):
        self.asked.append(lines)
        if self.error:
            raise self.error
        out, i, start = [], 0, 0.0
        for line in lines:
            words = []
            for text in line.split():
                start = self.old.get(text, start + 0.2)
                at = round(start + self.moved.get(i, 0.0), 3)
                words.append({"text": text, "start": at, "end": round(at + 0.3, 3), "skipped": False})
                i += 1
            out.append({"words": words})
        return {"lines": out}


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in ("KARAOKE_API_KEY", "KARAOKE_ECHORA_CMD", "KARAOKE_HYPERSYNC_CMD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(vad, "pauses", lambda *a: [])
    aligner, echora = Aligner(make_doc()), Echora()
    aligner.shift = 0

    def run(job_id, d, progress):
        for stem in ("instrumental.wav", "vocals.wav"):
            sf.write(d / stem, np.zeros(20 * 8000, dtype="float32"), 8000)
        (d / "timing.json").write_text(json.dumps(make_doc()))
        (d / "karaoke.mp4").write_bytes(b"mp4")

    app = create_app(tmp_path, run=run, rerender=lambda *a: None, aligner=aligner, seconds={"echora": echora})
    with TestClient(app) as c:
        c.aligner, c.echora, c.data = aligner, echora, tmp_path
        yield c


def ends(doc, n=3):
    return [w["end"] for w in flat(doc)][:n]


def test_words_take_the_ends_the_second_aligner_hears_and_a_save_keeps_them(client):
    job_id, doc = made(client)
    proposal = aligned(client, job_id, doc)
    assert ends(proposal) == [4.3, 4.8, 5.3]
    assert not any(w.get("end_set") for w in flat(proposal))
    assert ends(save(client, job_id, proposal)) == [4.3, 4.8, 5.3]


def test_those_ends_stay_through_a_small_correction_and_a_second_run(client):
    job_id, doc = made(client)
    proposal = aligned(client, job_id, doc)
    flat(proposal)[1]["start"] = 4.6  # nudged, not saved
    assert ends(save(client, job_id, proposal)) == [4.3, 4.8, 5.3]


def test_a_word_it_starts_elsewhere_keeps_the_guessed_end_and_is_flagged(client):
    job_id, doc = made(client)
    client.echora.moved = {1: 0.4}
    proposal = aligned(client, job_id, doc)
    assert ends(proposal) == [4.3, 5.0, 5.3]
    assert flat(proposal)[1]["flags"] == ["aligners_differ"]
    assert [(r["line"], r["word"]) for r in proposal["review"]] == [(0, 1)]


def test_an_end_set_by_hand_on_a_pinned_word_is_not_replaced(client):
    job_id, doc = made(client)
    pin(flat(doc)[0])
    flat(doc)[0]["end"] = 4.45
    proposal = aligned(client, job_id, doc)
    assert (flat(proposal)[0]["end"], flat(proposal)[0]["end_set"]) == (4.45, True)


def test_its_answer_is_reused_until_the_words_or_the_vocals_change(client):
    job_id, doc = made(client)
    proposal = aligned(client, job_id, doc)
    assert ends(aligned(client, job_id, proposal)) == [4.3, 4.8, 5.3]
    assert len(client.echora.asked) == 1
    text = "well hello there my friend\nsing along with me\n\nsecond part begins\nand then it ends"
    aligned(client, job_id, doc, lyrics=text)
    assert len(client.echora.asked) == 2 and client.echora.asked[-1][0] == "well hello there my friend"
    (client.data / "jobs" / job_id / "stems.key").write_text("other vocals")
    aligned(client, job_id, doc, lyrics=text)
    assert len(client.echora.asked) == 3


def test_when_it_fails_the_alignment_is_still_given_and_says_why(client):
    job_id, doc = made(client)
    client.echora.error = RuntimeError("no GPU")
    proposal = aligned(client, job_id, doc)
    assert proposal["second_skipped"] == "Echora did not run: no GPU"
    assert ends(proposal) == [4.5, 5.0, 5.5]
    client.echora.error = None  # a failure is not kept
    assert "second_skipped" not in aligned(client, job_id, doc)


def test_the_ai_review_is_shown_where_it_starts_a_word_elsewhere(client, tmp_path, monkeypatch):
    prompt = tmp_path / "prompt.txt"
    script = tmp_path / "llm.py"
    script.write_text(f"import pathlib, sys\npathlib.Path({str(prompt)!r}).write_text(sys.stdin.read())\n"
                      "print('{\"result\": \"{\\\\\\\"lines\\\\\\\": []}\"}')")
    monkeypatch.setenv("KARAOKE_LLM_CMD", shlex.join([sys.executable, str(script)]))
    client.echora.moved = {1: 0.4}
    proposal = aligned(client, *made(client, llm_review="true"))
    assert "review_skipped" not in proposal
    assert '{"second": 4.9}' in prompt.read_text()


def test_what_it_heard_when_the_karaoke_was_made_is_used_again(tmp_path, monkeypatch):
    for name in ("KARAOKE_API_KEY", "KARAOKE_ECHORA_CMD", "KARAOKE_HYPERSYNC_CMD"):
        monkeypatch.delenv(name, raising=False)

    def write_audio(path):
        sf.write(path, np.zeros(20 * 8000, dtype="float32"), 8000)
        return path

    def aligner(vocals, sr, lines, pauses=None, report=None, pins=None):
        at = iter(range(1, 100))
        return [[align.TimedWord(w.text, start, start + 0.3, 0.9, []) for w in ln.words
                 for start in [float(next(at))]] for ln in lines]

    heard = []

    def echora(audio, lines):
        heard.append(lines)
        at = iter(range(1, 100))
        return {"lines": [{"words": [{"text": t, "start": start, "end": start + 0.6} for t in ln.split()
                                     for start in [float(next(at))]]} for ln in lines]}

    monkeypatch.setattr(media, "decode", lambda src, dst, limit: write_audio(dst) and 20.0)
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", lambda d, *a, **k: (d / "karaoke.tmp.mp4").write_bytes(b"mp4"))
    monkeypatch.setattr(separate, "separate", lambda song, cache, model, report=None, separator=None: (
        write_audio(cache / "inst.wav"), write_audio(cache / "voc.wav")))
    monkeypatch.setattr(vad, "pauses", lambda *a: [])
    monkeypatch.setattr(align, "align", aligner)
    with TestClient(create_app(tmp_path / "data", seconds={"echora": echora})) as c:
        job_id = submit(c).json()["id"]
        wait(c, job_id)
        doc = c.get(f"/jobs/{job_id}/timing").json()
        proposal = aligned(c, job_id, doc)
    assert len(heard) == 1
    assert [w["end"] for w in flat(proposal)] == [w["end"] for w in flat(doc)]
    assert flat(proposal)[0]["end"] == 1.6
