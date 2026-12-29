"""High quality times the words on another model's vocals, over the HTTP API, with the models stubbed."""
import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import align, media, remote, vad
from karaoke.api import create_app

from .test_align_again import aligned, made

LEVEL = {"htdemucs": 0.1, "resurrection": 0.2, "kim": 0.4}  # how loud each model's vocals are here, to tell them


@pytest.fixture
def studio(tmp_path, monkeypatch):
    for name in ("KARAOKE_API_KEY", "KARAOKE_ECHORA_CMD", "KARAOKE_HYPERSYNC_CMD"):
        monkeypatch.delenv(name, raising=False)

    class Studio:
        separated, aligned_on, heard_on = [], [], []
        fails = None  # a model the separator cannot run

        def __call__(self, song, model, report=None):
            self.separated.append(model)
            if model == self.fails:
                raise RuntimeError("no GPU")
            track = np.full((8000, 2), LEVEL[model], dtype="float32")
            return track, track, 8000

    studio = Studio()

    def decode(src, dst, limit):
        sf.write(dst, np.zeros(8000, dtype="float32"), 8000)
        return 20.0

    def level(path):
        return round(float(np.abs(sf.read(path)[0]).max()), 1)

    def aligner(vocals, sr, lines, pauses=None, report=None, pins=None):
        studio.aligned_on.append(round(float(np.abs(vocals).max()), 1))
        at = iter(range(1, 100))
        return [[align.TimedWord(w.text, start, start + 0.3, 0.9, []) for w in ln.words
                 for start in [float(next(at))]] for ln in lines]

    def echora(audio, lines):
        studio.heard_on.append(level(audio))
        at = iter(range(1, 100))
        return {"lines": [{"words": [{"text": t, "start": start, "end": start + 0.6} for t in ln.split()
                                     for start in [float(next(at))]]} for ln in lines]}

    monkeypatch.setattr(media, "decode", decode)
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", lambda d, *a, **k: (d / "karaoke.tmp.mp4").write_bytes(b"mp4"))
    monkeypatch.setattr(vad, "pauses", lambda *a: [])
    monkeypatch.setattr(align, "align", aligner)
    with TestClient(create_app(tmp_path, separator=studio, seconds={"echora": echora}, better=True)) as c:
        c.studio, c.data = studio, tmp_path
        yield c


def vocals_of(client, job_id):
    return round(float(np.abs(sf.read(client.data / "jobs" / job_id / "vocals.wav")[0]).max()), 1)


def test_high_quality_times_the_words_on_kims_vocals_and_keeps_its_own_for_the_sound(studio):
    job_id, _ = made(studio, model="resurrection")
    assert studio.studio.separated == ["resurrection", "kim"]
    assert studio.studio.aligned_on == [0.4] and studio.studio.heard_on == [0.4]
    assert vocals_of(studio, job_id) == 0.2
    steps = studio.get(f"/jobs/{job_id}/details").json()
    assert "Kim" in str(steps)


@pytest.mark.parametrize("model", ["kim", "htdemucs"])
def test_the_other_choices_time_the_words_on_their_own_vocals(studio, model):
    made(studio, model=model)
    assert studio.studio.separated == [model]
    assert studio.studio.aligned_on == [LEVEL[model]] and studio.studio.heard_on == [LEVEL[model]]


def test_align_again_uses_kims_vocals_and_makes_them_again_once_cleared(studio):
    job_id, doc = made(studio, model="resurrection")
    proposal = aligned(studio, job_id, doc)
    assert studio.studio.separated == ["resurrection", "kim"] and studio.studio.aligned_on == [0.4, 0.4]
    assert studio.studio.heard_on == [0.4]  # its answer is still good
    (studio.data / "jobs" / job_id / "vocals-timing.flac").unlink()
    aligned(studio, job_id, proposal)
    assert studio.studio.separated == ["resurrection", "kim", "kim"] and studio.studio.aligned_on[-1] == 0.4


def test_without_kims_vocals_the_words_are_timed_on_the_karaokes_own(studio):
    studio.studio.fails = "kim"
    job_id, doc = made(studio, model="resurrection")
    assert studio.studio.aligned_on == [0.2] and studio.studio.heard_on == [0.2]
    assert studio.get(f"/jobs/{job_id}/timing").json()["lines"]
    studio.studio.fails = None
    aligned(studio, job_id, doc)
    assert studio.studio.aligned_on == [0.2, 0.4] and studio.studio.heard_on == [0.2, 0.4]


def test_modal_failing_does_not_bring_the_separation_to_this_computer(tmp_path):
    def spawn(audio, model):
        raise RuntimeError("no GPU left")

    here = []
    there = remote.OnModal(type("Function", (), {"spawn": staticmethod(spawn)}), lambda *a: here.append(a))
    sf.write(tmp_path / "song.wav", np.zeros(8000, dtype="float32"), 8000)
    with pytest.raises(RuntimeError, match="no GPU left"):
        there.only_there(tmp_path / "song.wav", "kim")
    assert not here
