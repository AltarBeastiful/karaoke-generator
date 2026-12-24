"""The details of how a karaoke was made.

The real pipeline runs behind the HTTP API; only the models and ffmpeg are stubbed,
and KARAOKE_LLM_CMD points at a fake review command.
"""
import json

import pytest
import soundfile as sf

from karaoke import align, cli, media, pipeline, record, separate

from .test_api import submit, wait
from .test_skipped_review import claude_json, client, review_command  # noqa: F401  (fixtures)


def made(client, **extra):
    """A new karaoke, once it has ended, and its details."""
    job_id = submit(client, **extra).json()["id"]
    wait(client, job_id)
    return job_id, details(client, job_id)


def details(client, job_id):
    r = client.get(f"/jobs/{job_id}/details")
    assert r.status_code == 200, r.text
    return r.json()


def steps(d):
    return {s["name"]: s for s in d["making"]["steps"]}


def test_song_numbers_and_the_steps_it_was_made_with(client):
    _, d = made(client)
    assert d["song"] == {"seconds": 20.0, "words": 4, "lines": 2, "sections": 1}
    assert [s["name"] for s in d["making"]["steps"]] == ["separate", "align", "render"]
    assert all(s["seconds"] >= 0 for s in d["making"]["steps"])
    s = steps(d)
    assert (s["separate"]["ai"], s["separate"]["model"], s["separate"]["cached"]) == (True, "htdemucs", False)
    assert (s["align"]["ai"], s["align"]["model"]) == (True, "MMS_FA")
    assert s["render"] == {"name": "render", "ai": False, "seconds": s["render"]["seconds"]}
    assert d["making"]["version"]


def test_says_when_the_stems_came_from_the_cache(client, monkeypatch):
    def cached_separation(song, cache, model, report=None, separator=None):
        entry = cache / separate.cache_key(song)
        entry.mkdir(exist_ok=True)
        for name in ("instrumental.wav", "vocals.wav"):
            sf.write(entry / name, [0.0] * 800, 8000)
        return entry / "instrumental.wav", entry / "vocals.wav"

    monkeypatch.setattr(separate, "separate", cached_separation)
    assert steps(made(client)[1])["separate"]["cached"] is False
    assert steps(made(client)[1])["separate"]["cached"] is True


def test_failed_karaoke_keeps_the_steps_that_finished(client, monkeypatch):
    def broken(*a, **k):
        raise media.MediaError("ffmpeg failed")

    monkeypatch.setattr(media, "render_video", broken)
    job_id, d = made(client)
    assert client.get(f"/jobs/{job_id}").json()["status"] == "failed"
    assert [s["name"] for s in d["making"]["steps"]] == ["separate", "align"]
    assert d["song"]["words"] == 4


def test_karaoke_that_failed_before_aligning_returns_what_there_is(client, monkeypatch):
    def broken(*a, **k):
        raise align.AlignmentError("no")

    monkeypatch.setattr(align, "align", broken)
    _, d = made(client)
    assert d["song"] is None
    assert [s["name"] for s in d["making"]["steps"]] == ["separate"]


def answer(result, cost=0.02, tokens=(5, 3000, 600, 40), model="claude-sonnet-5-6", **fields):
    """A `claude -p --output-format json` answer, with the usage fields of a real one (CLI 2.1)."""
    fresh, written, read, out = tokens
    return claude_json(is_error=False, result=result, total_cost_usd=cost,
                       usage={"input_tokens": fresh, "cache_creation_input_tokens": written,
                              "cache_read_input_tokens": read, "output_tokens": out},
                       modelUsage={model: {"inputTokens": fresh, "outputTokens": out,
                                           "cacheCreationInputTokens": written,
                                           "cacheReadInputTokens": read, "costUSD": cost}}, **fields)


# one answer that serves both reviews: it re-splits the lyrics, moves one word and proposes a bad move
BOTH = json.dumps({
    "lines": [{"text": "hello", "line": 0, "starts": [1.0]},
              {"text": "there", "line": 1, "starts": [2.5], "why": "starts after the pause"},
              {"text": "my friend", "line": 2, "starts": [4.5, 4.0], "why": "guess"}],
})


def test_ai_review_models_cost_tokens_and_changes(client, review_command):
    review_command(out=answer(BOTH))
    _, d = made(client, llm_review="true")
    assert [s["name"] for s in d["making"]["steps"]] == [
        "separate", "review_lyrics", "align", "review_timing", "render"]
    for name in ("review_lyrics", "review_timing"):
        s = steps(d)[name]
        assert (s["ai"], s["model"], s["cost"]) == (True, "claude-sonnet-5-6", 0.02)
        assert (s["tokens_in"], s["tokens_out"]) == (3605, 40)
    lyrics, rejected, fix = d["review"]["changes"]
    assert (lyrics["old_lines"], lyrics["new_lines"]) == (2, 3)
    assert (fix["text"], fix["old"], fix["new"], fix["why"]) == ("there", 2.0, 2.5, "starts after the pause")
    assert (rejected["text"], rejected["rejected"]) == ("my", "out of order")
    assert d["review"]["skipped"] is None


@pytest.mark.parametrize("out", [BOTH, "no json here"])
def test_command_that_reports_no_model_cost_or_tokens(client, review_command, out):
    review_command(out=out)
    job_id, d = made(client, llm_review="true")
    assert client.get(f"/jobs/{job_id}").json()["status"] == "done"
    s = steps(d)["review_timing"]
    assert s["ai"] is True and not {"model", "cost", "tokens_in", "tokens_out"} & set(s)


def test_skipped_review_says_why_and_an_error_that_cost_something_is_counted(client, review_command):
    review_command(out=answer("You've hit your limit", cost=0.01).replace('"is_error": false', '"is_error": true'),
                   code=1)
    _, d = made(client, llm_review="true")
    assert d["review"]["skipped"].endswith("You've hit your limit")
    assert steps(d)["review_lyrics"]["cost"] == 0.01


def test_made_without_the_ai_review(client):
    _, d = made(client)
    assert d["review"] == {"changes": [], "skipped": None}


def test_flagged_words_by_reason_and_the_least_sure_word(client, monkeypatch):
    def aligned(vocals, sr, lines, pauses, report=None, backing=None):
        t = iter([(1.0, 0.8, []), (2.0, None, ["not_alignable"]), (3.0, 0.12, []), (4.0, 0.5, ["split_across_pause"])])
        out = []
        for ln in lines:
            out.append([])
            for w in ln.words:
                start, confidence, flags = next(t)
                out[-1].append(align.TimedWord(w.text, start, start + 0.4, confidence, flags))
        return out

    monkeypatch.setattr(align, "align", aligned)
    _, d = made(client)  # the last word is held to the end of the song: long, on top of split
    assert d["flagged"] == {"words": 2, "reasons": {"not_alignable": 1, "split_across_pause": 1, "long_word": 1}}
    assert d["lowest"] == {"text": "my", "start": 3.0, "confidence": 0.12}


def save(client, job_id, change):
    """Edit the timing as the preview page does; `change` gets the words in order."""
    doc = client.get(f"/jobs/{job_id}/timing").json()
    change([w for ln in doc["lines"] for w in ln["words"]])
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 202
    wait(client, job_id)


def test_counts_the_words_retimed_across_saves(client):
    job_id, d = made(client)
    assert d["retimed"] == 0

    def first(words):
        words[1]["start"] = 2.2
        words[2]["checked"] = True  # marked as right, not moved

    def second(words):
        words[1]["start"] = 2.3
        words[3]["start"] = 4.5

    save(client, job_id, first)
    assert details(client, job_id)["retimed"] == 1
    save(client, job_id, second)
    assert details(client, job_id)["retimed"] == 2


def test_saves_made_before_the_words_were_listed_are_not_counted(client):
    job_id, _ = made(client)
    path = client.app.state.store.dir(job_id) / "timing.json"
    doc = json.loads(path.read_text())
    doc["changes"].append({"by": "user", "field": "timing", "at": 1.0})
    path.write_text(json.dumps(doc))
    assert details(client, job_id)["retimed"] is None
    save(client, job_id, lambda words: words[1].update(start=2.2))
    assert details(client, job_id)["retimed"] is None


def test_a_re_render_leaves_the_record_and_a_rebuild_replaces_only_the_separation(client):
    job_id, before = made(client)
    save(client, job_id, lambda words: words[1].update(start=2.2))
    assert details(client, job_id)["making"] == before["making"]
    store = client.app.state.store
    (store.dir(job_id) / "instrumental.wav").unlink()
    assert client.get(f"/jobs/{job_id}/player").status_code == 200  # rebuilds the stems
    wait(client, job_id)
    assert (store.dir(job_id) / "instrumental.wav").exists()
    making = details(client, job_id)["making"]
    assert making["steps"][1:] == before["making"]["steps"][1:]
    assert making["steps"][0]["model"] == "htdemucs"


def test_karaoke_with_no_making_record(client):
    job_id, _ = made(client)
    (client.app.state.store.dir(job_id) / "making.json").unlink()
    d = details(client, job_id)
    assert d["making"] is None and d["song"]["words"] == 4


def test_version_given_when_the_image_was_built(monkeypatch):
    monkeypatch.setenv("KARAOKE_VERSION", "abc1234")
    assert record.app_version() == "abc1234"


def test_details_need_the_access_key(client, monkeypatch):
    job_id, _ = made(client)
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    assert client.get(f"/jobs/{job_id}/details").status_code == 401
    assert client.get(f"/jobs/{job_id}/details?key=s3cret").status_code == 200
    assert client.get("/jobs/nope/details?key=s3cret").status_code == 404


def test_command_line_saves_the_record_in_the_output_folder(client, tmp_path):
    (tmp_path / "song.mp3").write_bytes(b"ID3fake")
    (tmp_path / "words.txt").write_text("hello there")
    assert cli.main(["make", str(tmp_path / "song.mp3"), str(tmp_path / "words.txt"),
                     "-o", str(tmp_path / "out"), "--cache", str(tmp_path / "data" / "stems")]) == 0
    saved = json.loads((tmp_path / "out" / "making.json").read_text())
    assert [s["name"] for s in saved["steps"]] == ["separate", "align", "render"]


def test_karaoke_that_failed_after_the_lyrics_review_says_why_it_was_skipped(client, monkeypatch):
    def broken(*a, **k):
        raise align.AlignmentError("no")

    monkeypatch.setattr(align, "align", broken)
    monkeypatch.setenv("KARAOKE_LLM_CMD", "no-such-review-command")
    _, d = made(client, llm_review="true")
    assert d["review"] == {"changes": [], "skipped": "AI review command not found: no-such-review-command"}


def test_a_run_started_again_does_not_show_what_the_earlier_one_saved(client, monkeypatch):
    job_id, _ = made(client)

    def broken(*a, **k):
        raise align.AlignmentError("no")

    monkeypatch.setattr(align, "align", broken)
    app = client.app.state.store
    pipeline_dir = app.dir(job_id)
    with pytest.raises(align.AlignmentError):
        pipeline.run(pipeline_dir, app.cache_dir)  # as when a restart resumes an interrupted run
    d = details(client, job_id)
    assert d["song"] is None and d["review"] is None and d["flagged"] is None


def test_video_options_are_only_the_ones_that_were_saved(client):
    job_id, d = made(client, resolution="720p")
    assert d["options"] == {"resolution": "720p", "guide_vocal": 0.0, "break_bar": True}
    path = client.app.state.store.dir(job_id) / "options.json"
    path.write_text(json.dumps({"resolution": "1080p", "guide_vocal": 0.0}))  # from before there was a break bar
    assert details(client, job_id)["options"] == {"resolution": "1080p", "guide_vocal": 0.0}


def test_usage_that_is_not_a_number_does_not_fail_the_karaoke(client, review_command):
    out = answer(BOTH).replace('"total_cost_usd": 0.02', '"total_cost_usd": NaN')
    review_command(out=out.replace('"outputTokens": 40', '"outputTokens": Infinity'))
    job_id, d = made(client, llm_review="true")
    assert client.get(f"/jobs/{job_id}").json()["status"] == "done"
    s = steps(d)["review_timing"]
    assert "cost" not in s and s["tokens_out"] == 0
