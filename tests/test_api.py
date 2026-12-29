import json
import re
import threading
import time
from html.parser import HTMLParser
from urllib.parse import unquote

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from karaoke import finder
from karaoke import timing
from karaoke.api import create_app

from .conftest import make_doc


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    calls = {"run": 0, "render": 0}
    gate = threading.Event()
    gate.set()

    def run(job_id, d, progress):
        progress("aligning")
        gate.wait(5)
        calls["run"] += 1
        (d / "instrumental.wav").write_bytes(b"RIFF")
        (d / "vocals.wav").write_bytes(b"RIFF")
        (d / "timing.json").write_text(json.dumps(make_doc()))
        (d / "karaoke.mp4").write_bytes(b"mp4")
        if "fail" in (d / "lyrics.txt").read_text():
            raise RuntimeError("boom")

    def rerender(job_id, d, progress):
        calls["render"] += 1

    app = create_app(tmp_path, run=run, rerender=rerender)
    with TestClient(app) as c:
        c.calls, c.gate = calls, gate
        yield c


def submit(client, lyrics="hello there\nmy friend", **extra):
    data = {"lyrics": lyrics, "rights_confirmed": "true", "title": "T", **extra}
    return client.post("/jobs", data=data, files={"audio": ("song.mp3", b"ID3fake", "audio/mpeg")})


def wait(client, job_id):
    for _ in range(100):
        j = client.get(f"/jobs/{job_id}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_the_video_is_downloaded_under_its_artist_and_title(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    store = client.app.state.store

    def called():
        r = client.get(f"/jobs/{job_id}/files/karaoke.mp4")
        return unquote(r.headers["content-disposition"].split("''")[-1].removeprefix("attachment; filename=").strip('"'))

    options = store.get(job_id)["options"]
    store.update(job_id, options={**options, "artist": "Édith", "title": "La vie: en rose/live"})
    assert called() == "Édith - La vie en rose live.mp4"
    store.update(job_id, options={**options, "artist": "Édith", "title": ""}, filename="my song.mp3")
    assert called() == "my song.mp4"


def test_job_lifecycle_and_files(client):
    r = submit(client)
    assert r.status_code == 202, r.text
    j = wait(client, r.json()["id"])
    assert j["status"] == "done"
    assert set(j["files"]) >= {"karaoke.mp4", "timing.json"}
    assert client.get(j["files"]["karaoke.mp4"].replace("http://testserver", "")).content == b"mp4"
    assert client.get(f"/jobs/{j['id']}/player").status_code == 200
    assert [x["id"] for x in client.get("/jobs").json()] == [j["id"]]


def test_rights_must_be_confirmed(client):
    r = client.post("/jobs", data={"lyrics": "a"}, files={"audio": ("s.mp3", b"x", "audio/mpeg")})
    assert r.status_code == 400 and "rights" in r.json()["detail"]


@pytest.mark.parametrize("extra,files,msg", [
    ({"resolution": "4k"}, None, "resolution"),
    ({"guide_vocal": "2"}, None, "guide_vocal"),
    ({"highlight": "yellow"}, None, "colour"),
    ({}, {"audio": ("song.exe", b"x", "application/octet-stream")}, "audio must be"),
])
def test_bad_input_rejected(client, extra, files, msg):
    data = {"lyrics": "hello", "rights_confirmed": "true", **extra}
    r = client.post("/jobs", data=data, files=files or {"audio": ("s.mp3", b"x", "audio/mpeg")})
    assert r.status_code == 400 and msg in r.json()["detail"]


def test_bad_lyrics_rejected(client):
    assert submit(client, lyrics="[Chorus]").status_code == 400


def test_failure_is_reported(client):
    j = wait(client, submit(client, lyrics="this will fail").json()["id"])
    assert j["status"] == "failed" and "boom" in j["error"]


def test_put_timing_rerenders_only(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    doc = client.get(f"/jobs/{job_id}/timing").json()
    doc["lines"][0]["words"][0]["start"] = 3.8
    r = client.put(f"/jobs/{job_id}/timing", json=doc)
    assert r.status_code == 202, r.text
    wait(client, job_id)
    assert client.calls == {"run": 1, "render": 1}
    saved = client.get(f"/jobs/{job_id}/timing").json()
    assert saved["lines"][0]["words"][0]["start"] == 3.8
    assert saved["changes"][-1]["by"] == "user"


def test_put_bad_timing_rejected(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    r = client.put(f"/jobs/{job_id}/timing", json={"lines": []})
    assert r.status_code == 400


def test_put_while_running_conflicts(client):
    client.gate.clear()
    job_id = submit(client).json()["id"]
    r = client.put(f"/jobs/{job_id}/timing", json=make_doc())
    assert r.status_code == 409
    client.gate.set()
    wait(client, job_id)


def test_unknown_job_and_file(client):
    assert client.get("/jobs/nope").status_code == 404
    assert client.get("/jobs/../../etc/files/passwd").status_code == 404
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    assert client.get(f"/jobs/{job_id}/files/options.json").status_code == 404


def test_api_key(client, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    assert client.get("/jobs").status_code == 401
    assert client.get("/jobs", headers={"X-API-Key": "s3cret"}).status_code == 200
    assert client.get("/jobs?key=s3cret").status_code == 200
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("how", [{"headers": {"X-API-Key": "s3 cr&t;"}}, {"params": {"key": "s3 cr&t;"}}])
def test_a_key_given_once_is_kept_in_a_cookie(client, monkeypatch, how):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3 cr&t;")
    client.base_url = "https://testserver"
    set_cookie = client.get("/jobs", **how).headers["set-cookie"].lower()
    for flag in ("httponly", "secure", "samesite=lax", "max-age=31536000"):
        assert flag in set_cookie
    assert client.get("/jobs").status_code == 200
    # a link with an old key does not lock out someone who has the right one
    assert client.get("/jobs?key=old").status_code == 200


def test_the_cookie_does_not_let_another_site_change_anything(client, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    client.get("/jobs?key=s3cret")
    for site in ("cross-site", "same-site"):
        assert client.delete("/jobs/nope", headers={"Sec-Fetch-Site": site}).status_code == 401
    assert client.delete("/jobs/nope").status_code == 401  # nothing says where it comes from
    assert client.delete("/jobs/nope", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 404


def test_a_wrong_key_sets_no_cookie(client, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    assert "set-cookie" not in client.get("/jobs?key=no").headers
    assert client.get("/jobs").status_code == 401


def test_delete(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    assert client.delete(f"/jobs/{job_id}").status_code == 204
    assert client.get(f"/jobs/{job_id}").status_code == 404


@pytest.mark.parametrize("extra,expected", [({}, True), ({"break_bar": "false"}, False)])
def test_break_bar_is_a_job_option(client, extra, expected):
    r = submit(client, **extra)
    assert r.json()["options"]["break_bar"] is expected
    assert wait(client, r.json()["id"])["options"]["break_bar"] is expected


def test_job_saved_without_break_bar_reports_it_on(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    store = client.app.state.store
    old = {k: v for k, v in store.get(job_id)["options"].items() if k != "break_bar"}
    store.update(job_id, options=old)
    assert client.get(f"/jobs/{job_id}").json()["options"]["break_bar"] is True


def browser_fields(html, name, checked):
    """What the upload form sends for field `name` when its checkbox is checked or not."""
    sent = []

    class Form(HTMLParser):
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == "input" and a.get("name") == name and (a.get("type") != "checkbox" or checked):
                sent.append(a.get("value", "on"))

    Form().feed(html)
    return sent


@pytest.mark.parametrize("checked", [True, False])
def test_upload_form_break_bar_checkbox(client, checked):
    html = client.get("/new").text
    assert re.search(r'<input type="checkbox" name="break_bar"[^>]* checked', html)  # on by default
    sent = browser_fields(html, "break_bar", checked)
    assert sent, "an unchecked box must still send an off value"
    assert submit(client, break_bar=sent).json()["options"]["break_bar"] is checked


def long_breaks_doc(second_section=30.0):
    """A 12 s intro, then two sections with a long break between them."""
    def line(start, section):
        words = [{"text": "la", "start": start, "end": start + 0.4, "end_set": True},
                 {"text": "lo", "start": start + 0.5, "end": start + 0.9, "end_set": True}]
        return {"text": "la lo", "section": section, "words": words}

    lines = [line(12.0, 0), line(15.5, 0), line(second_section, 1)]
    return {"title": "T", "artist": "", "duration": 60.0, "lines": lines}


def page_config(client, job_id):
    html = client.get(f"/jobs/{job_id}/player").text
    return json.loads(re.search(r'id="config">(.*?)</script>', html).group(1))


def page_bars(client, job_id):
    """The break bar times the preview page carries, as (start, end)."""
    return [(b["start"], b["full"]) for b in page_config(client, job_id)["bars"]]


def put_timing(client, job_id, doc):
    client.app.state.store.dir(job_id).joinpath("timing.json").write_text(json.dumps(make_doc(duration=60.0)))
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 202
    wait(client, job_id)


def test_preview_page_carries_the_video_break_bar_times(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    put_timing(client, job_id, long_breaks_doc())
    # full 2 s before the first word; after the break, from 0.3 s after the last line clears (16.4 + 1.2)
    assert page_bars(client, job_id) == [pytest.approx((0.3, 10.0)), pytest.approx((17.9, 28.0))]


def test_preview_page_carries_when_and_where_each_line_is_shown(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    put_timing(client, job_id, long_breaks_doc())
    lines = page_config(client, job_id)["lines"]
    # each pair comes as the break bar before it is full, and leaves 1.2 s after its last word
    assert [(l["show"], l["hide"]) for l in lines] == [
        pytest.approx(w) for w in [(10.0, 17.6), (10.0, 17.6), (28.0, 32.1)]]
    assert [l["slot"] for l in lines] == [0, 1, 0]  # top pair, then after the bar a line alone, at the top again


def test_preview_page_follows_timing_edits(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    put_timing(client, job_id, long_breaks_doc())
    page_bars(client, job_id)
    put_timing(client, job_id, long_breaks_doc(second_section=40.0))
    assert page_bars(client, job_id)[-1] == pytest.approx([17.9, 38.0])


@pytest.mark.parametrize("extra,count", [({"break_bar": "false"}, 0), ({}, 2)])
def test_preview_page_break_bar_times_follow_the_option(client, extra, count):
    job_id = submit(client, **extra).json()["id"]
    wait(client, job_id)
    put_timing(client, job_id, long_breaks_doc())
    assert len(page_bars(client, job_id)) == count


def test_preview_page_of_a_job_saved_without_break_bar_has_it(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    put_timing(client, job_id, long_breaks_doc())
    saved = client.app.state.store.dir(job_id) / "options.json"
    saved.write_text(json.dumps({k: v for k, v in json.loads(saved.read_text()).items() if k != "break_bar"}))
    assert len(page_bars(client, job_id)) == 2


@pytest.mark.parametrize("given", ["#00FF80", "00FF80"])
def test_preview_page_uses_the_job_highlight_colour(client, given):
    job_id = submit(client, highlight=given).json()["id"]
    wait(client, job_id)
    html = client.get(f"/jobs/{job_id}/player").text
    assert "--hi:#00FF80" in html  # one colour for the sung words and the bar fill
    assert "linear-gradient(90deg,var(--hi)" in html and "background:var(--hi)" in html
    assert "#ffc840" not in html.lower()


@pytest.mark.parametrize("given", ["#80C0FF", "80C0FF"])
def test_preview_page_uses_the_job_text_colour(client, given):
    job_id = submit(client, text_color=given).json()["id"]
    wait(client, job_id)
    assert "--tx:#80C0FF" in client.get(f"/jobs/{job_id}/player").text


def finished_job(client):
    """A finished job and its stored timing document (conftest's make_doc)."""
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    return job_id, client.get(f"/jobs/{job_id}/timing").json()


def save(client, job_id, doc):
    r = client.put(f"/jobs/{job_id}/timing", json=doc)
    assert r.status_code == 202, r.text
    wait(client, job_id)
    return client.get(f"/jobs/{job_id}/timing").json()


def times(doc, line):
    return [(w["start"], w["end"]) for w in doc["lines"][line]["words"]]


def run_ends(client, job_id, doc):
    """Store the job with every word lit until the next word or pause, as without a second aligner."""
    timing._word_ends(timing.flat_words(doc["lines"]), doc["pauses"], doc["duration"])
    client.app.state.store.dir(job_id).joinpath("timing.json").write_text(json.dumps(doc))


def test_moved_start_recalculates_that_word_and_the_previous_one(client):
    job_id, doc = finished_job(client)
    run_ends(client, job_id, doc)
    doc["lines"][0]["words"][1]["start"] = 4.6  # "there", was 4.5-4.9
    saved = save(client, job_id, doc)
    # both words still last until the next word
    assert times(saved, 0)[:2] == [(4.0, 4.6), (4.6, 5.0)]


def test_a_corrected_start_keeps_the_ends_that_were_measured(client):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][1]["start"] = 4.6  # "there", was 4.5-4.9; "Hello" ends at 4.4
    assert times(save(client, job_id, doc), 0) == [(4.0, 4.4), (4.6, 4.9), (5.0, 5.4), (5.5, 5.9)]


def test_a_measured_end_is_cut_where_the_next_word_now_starts(client):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][1]["start"] = 4.3
    assert times(save(client, job_id, doc), 0)[:2] == [(4.0, 4.3), (4.3, 4.9)]


def test_start_moved_past_the_old_end_is_accepted(client):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][1]["start"] = 4.95  # the old end was 4.9
    assert times(save(client, job_id, doc), 0)[:2] == [(4.0, 4.4), (4.95, 5.0)]


@pytest.mark.parametrize("line,word,start,end", [
    (1, 3, 8.2, 8.5),     # before a pause: ends where the pause starts
    (3, 3, 16.6, 17.0),   # last word of the song
])
def test_recalculated_end_stops_at_the_next_pause(client, line, word, start, end):
    job_id, doc = finished_job(client)
    run_ends(client, job_id, doc)
    doc["lines"][line]["words"][word]["start"] = start
    assert times(save(client, job_id, doc), line)[word] == (start, end)


def test_recalculated_end_of_a_held_word_runs_to_the_next_word(client):
    job_id, doc = finished_job(client)
    doc["pauses"] = []
    run_ends(client, job_id, doc)
    doc["lines"][1]["words"][3]["start"] = 8.2  # the next word is at 13.0
    assert times(save(client, job_id, doc), 1)[3] == (8.2, 13.0)


def test_edited_ends_are_kept(client):
    job_id, doc = finished_job(client)
    hello, there = doc["lines"][0]["words"][:2]
    hello["end"] = 4.2
    there.update(start=4.6, end=4.7)
    assert times(save(client, job_id, doc), 0)[:2] == [(4.0, 4.2), (4.6, 4.7)]


def set_end(client, line=0, word=1, end=4.7):
    """A finished job in which "there" (4.5 s, next word at 5.0 s) had its end set by hand."""
    job_id, doc = finished_job(client)
    doc["lines"][line]["words"][word]["end"] = end
    return job_id, save(client, job_id, doc)


def test_end_set_by_hand_is_recorded(client):
    _, saved = set_end(client)
    assert [w.get("end_set", False) for w in saved["lines"][0]["words"]] == [False, True, False, False]


@pytest.mark.parametrize("moved,start,expected", [
    (1, 4.6, (4.6, 4.7)),    # its own start moves
    (2, 5.2, (4.5, 4.7)),    # the next word moves later
    (2, 4.6, (4.5, 4.6)),    # the next word now starts before the end: shortened
    (1, 4.65, (4.65, 4.7)),  # its own start comes close to the end but has not reached it
    (1, 4.8, (4.8, 4.92)),   # its own start passes the end: pushed
])
def test_later_saves_keep_an_end_set_by_hand(client, moved, start, expected):
    job_id, doc = set_end(client)
    doc["lines"][0]["words"][moved]["start"] = start
    saved = save(client, job_id, doc)
    assert times(saved, 0)[1] == expected
    assert saved["lines"][0]["words"][1]["end_set"] is True


def test_the_record_of_a_hand_set_end_survives_a_client_that_drops_it(client):
    job_id, doc = set_end(client)
    del doc["lines"][0]["words"][1]["end_set"]
    doc["lines"][0]["words"][1]["start"] = 4.6
    assert times(save(client, job_id, doc), 0)[1] == (4.6, 4.7)


@pytest.mark.parametrize("line,word,end,stored", [
    (0, 1, 5.6, 5.0),    # "there", past the start of the next word
    (1, 3, 13.5, 13.0),  # "me", past the first word of the next section
    (3, 3, 20.4, 20.0),  # "ends", past the end of the song
])
def test_an_end_set_past_the_next_word_or_the_song_stops_there(client, line, word, end, stored):
    _, saved = set_end(client, line=line, word=word, end=end)
    assert saved["lines"][line]["words"][word]["end"] == stored
    assert saved["lines"][line]["words"][word]["end_set"] is True


def test_an_end_set_by_hand_stops_at_a_next_word_that_moved_later_but_not_that_far(client):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][1]["end"] = 6.0
    doc["lines"][0]["words"][2]["start"] = 5.2
    assert times(save(client, job_id, doc), 0)[1] == (4.5, 5.2)


def test_an_end_set_in_the_same_save_that_moves_the_start_past_it_is_pushed(client):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][1].update(start=4.8, end=4.7)
    assert times(save(client, job_id, doc), 0)[1] == (4.8, 4.92)


def new_word(text, start, end):
    return {"text": text, "start": start, "end": end, "confidence": 0.5, "flags": ["added"]}


def change_words(doc):
    """"there" and the last line go, "oh" comes after "me", and a new line is sung before the second part."""
    del doc["lines"][0]["words"][1]
    del doc["lines"][3]
    doc["lines"][1]["words"].append(new_word("oh", 9.0, 9.1))
    doc["lines"].insert(2, {"section": 1, "words": [new_word("new", 10.0, 10.1), new_word("line", 10.5, 10.6)]})
    return doc


def test_added_and_removed_words_and_lines_are_saved_and_rendered(client):
    job_id, doc = finished_job(client)
    client.gate.clear()
    r = client.put(f"/jobs/{job_id}/timing", json=change_words(doc))
    assert r.status_code == 202 and r.json()["status"] in ("queued", "running")
    client.gate.set()
    assert wait(client, job_id)["status"] == "done"
    saved = client.get(f"/jobs/{job_id}/timing").json()
    assert [ln["text"] for ln in saved["lines"]] == [
        "hello my friend", "sing along with me oh", "new line", "second part begins"]


def test_every_end_is_recalculated_when_the_words_differ(client):
    job_id, doc = finished_job(client)
    saved = save(client, job_id, change_words(doc))
    # each word lasts to the next word or pause, moved or not and whatever end it was sent with
    assert times(saved, 0) == [(4.0, 5.0), (5.0, 5.5), (5.5, 6.5)]
    assert times(saved, 1)[3:] == [(8.0, 8.5), (9.0, 10.0)]
    assert times(saved, 2) == [(10.0, 10.5), (10.5, 13.0)]
    assert not any(w.get("end_set") for ln in saved["lines"] for w in ln["words"])


def test_ends_set_by_hand_are_kept_when_the_words_differ(client):
    job_id, doc = set_end(client)  # "there" ends at 4.7
    doc["lines"][0]["words"][3].update(end=5.6, end_set=True)  # "friend", set since that save
    del doc["lines"][0]["words"][1]["end_set"]  # a client that drops the record of an end it left alone
    del doc["lines"][0]["words"][0]
    saved = save(client, job_id, doc)
    assert times(saved, 0) == [(4.5, 4.7), (5.0, 5.5), (5.5, 5.6)]
    assert [w.get("end_set", False) for w in saved["lines"][0]["words"]] == [True, False, True]


@pytest.mark.parametrize("start,end,expected", [
    (4.8, 4.7, (4.8, 4.92)),  # its start has passed it: pushed
    (4.5, 5.6, (4.5, 5.0)),   # past the next word: stops there
])
def test_a_hand_set_end_stays_within_its_word_when_the_words_differ(client, start, end, expected):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][1].update(start=start, end=end, end_set=True)
    del doc["lines"][3]
    assert times(save(client, job_id, doc), 0)[1] == expected


def test_a_moved_word_does_not_take_back_a_hand_set_end_its_client_dropped(client):
    job_id, doc = set_end(client)
    word = doc["lines"][0]["words"][1]
    del word["end_set"]
    word.update(start=4.6, end=4.9)  # as a fresh alignment places it
    del doc["lines"][3]
    saved = save(client, job_id, doc)
    assert times(saved, 0)[1] == (4.6, 5.0) and not saved["lines"][0]["words"][1].get("end_set")


def recorded_lyrics(client, job_id):
    return client.get(f"/jobs/{job_id}/files/lyrics_used.txt").text


def test_the_recorded_lyrics_and_review_list_follow_the_new_words(client):
    job_id, doc = finished_job(client)
    uploaded = client.app.state.store.dir(job_id) / "lyrics.txt"
    before = uploaded.read_text(encoding="utf-8")
    saved = save(client, job_id, change_words(doc))
    assert recorded_lyrics(client, job_id) == (
        "hello my friend\nsing along with me oh\n\nnew line\nsecond part begins\n")
    assert uploaded.read_text(encoding="utf-8") == before
    listed = [(r["line"], r["word"], r["text"]) for r in saved["review"]]
    assert listed == [(1, 4, "oh"), (2, 0, "new"), (2, 1, "line")]
    assert client.get(f"/jobs/{job_id}").json()["review"] == saved["review"]


def test_a_stale_line_text_gives_way_to_the_words(client):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][0]["text"] = "hallo"  # the line still says "hello there my friend"
    assert save(client, job_id, doc)["lines"][0]["text"] == "hallo there my friend"
    assert recorded_lyrics(client, job_id).startswith("hallo there my friend\n")


def test_a_save_of_changed_words_is_one_user_edit_that_counts_no_word_left_where_it_was(client):
    job_id, doc = finished_job(client)
    doc["lines"][0]["words"][0]["text"] = "hallo"  # as many words as before
    saved = save(client, job_id, doc)
    assert [(c["by"], c["field"]) for c in saved["changes"]] == [("user", "timing")]
    assert client.get(f"/jobs/{job_id}/details").json()["retimed"] == 0


@pytest.mark.parametrize("break_it", [
    lambda d: d["lines"].insert(1, {"words": []}),
    lambda d: d["lines"][0]["words"].append(new_word("", 5.9, 6.0)),
    lambda d: d["lines"][0]["words"].append(new_word("two words", 5.9, 6.0)),
    lambda d: d["lines"][0]["words"].append(new_word("early", 1.0, 1.1)),
    lambda d: d["lines"][0]["words"].append(new_word("late", 25.0, 25.1)),
])
def test_an_invalid_document_with_changed_words_is_refused_and_nothing_changes(client, break_it):
    job_id, doc = finished_job(client)
    stored = json.dumps(doc)
    recorded = client.app.state.store.dir(job_id) / "lyrics_used.txt"
    lyrics = recorded.read_text(encoding="utf-8") if recorded.exists() else None
    break_it(doc)
    assert client.put(f"/jobs/{job_id}/timing", json=doc).status_code == 400
    assert client.get(f"/jobs/{job_id}/timing").json() == json.loads(stored)
    assert (recorded.read_text(encoding="utf-8") if recorded.exists() else None) == lyrics
    assert client.calls["render"] == 0


@pytest.mark.parametrize("body", [
    {"lines": [1]},
    {"lines": [{"words": "no"}]},
    [1],
])
def test_malformed_timing_is_still_rejected(client, body):
    job_id, _ = finished_job(client)
    assert client.put(f"/jobs/{job_id}/timing", json=body).status_code == 400


@pytest.mark.parametrize("end,reasons", [(8.4, ["split_across_pause"]), (12.0, [])])  # flagged; long
def test_checked_word_stays_off_the_review_list(client, end, reasons):
    job_id, doc = finished_job(client)
    me = doc["lines"][1]["words"][3]  # "me", from 8.0, the next word at 13.0
    me.update(end=end, flags=reasons)
    assert [r["text"] for r in save(client, job_id, doc)["review"]] == ["me"]
    me["checked"] = True
    saved = save(client, job_id, doc)
    assert saved["review"] == [] and client.get(f"/jobs/{job_id}").json()["review"] == []
    assert saved["lines"][1]["words"][3]["checked"] is True


def test_a_tap_that_pushed_words_is_accepted_and_they_appear_on_the_review_list(client):
    job_id, doc = finished_job(client)
    words = doc["lines"][0]["words"] + doc["lines"][1]["words"]
    words[1].update(start=6.6, checked=True)  # "there", tapped past the next three words
    for w, start in zip(words[2:6], (6.72, 6.84, 6.96, 7.08)):
        w.update(start=start, flags=["pushed"])
    saved = save(client, job_id, doc)
    assert [(r["text"], r["reasons"]) for r in saved["review"]] == [
        (t, ["pushed"]) for t in ("my", "friend", "sing", "along")]
    assert times(saved, 0) == [(4.0, 6.6), (6.6, 6.72), (6.72, 6.84), (6.84, 6.96)]


def found(params):
    return [{"trackName": "Song", "artistName": "Band", "albumName": "A", "duration": 3.0,
             "plainLyrics": "hello there", "instrumental": False}]


def searcher(tmp_path, fetch):
    return TestClient(create_app(tmp_path, fetch_lyrics=fetch))


def test_lyrics_search_guesses_from_the_file_name_and_keeps_typed_values(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    c = searcher(tmp_path, found)
    audio = {"audio": ("Band - Song.mp3", b"ID3fake", "audio/mpeg")}
    j = c.post("/lyrics/search", files=audio).json()
    assert (j["artist"], j["title"], j["matches"][0]["lyrics"]) == ("Band", "Song", "hello there")
    j = c.post("/lyrics/search", data={"artist": "Other"}, files=audio).json()
    assert (j["artist"], j["title"]) == ("Other", "Song")
    assert c.post("/lyrics/search").json()["matches"] == []
    assert c.post("/lyrics/search", files={"audio": ("a.exe", b"x", "x/y")}).status_code == 400


def test_lyrics_search_needs_the_key_and_reports_an_unreachable_service(tmp_path, monkeypatch):
    def down(params):
        raise finder.FinderError("could not reach the lyrics service")

    monkeypatch.setenv("KARAOKE_API_KEY", "k")
    c = searcher(tmp_path, down)
    assert c.post("/lyrics/search", data={"title": "Song"}).status_code == 401
    r = c.post("/lyrics/search", data={"title": "Song"}, headers={"X-API-Key": "k"})
    assert r.status_code == 502 and "lyrics service" in r.json()["detail"]


def test_list_names_the_uploaded_file(client):
    j = wait(client, submit(client, title="").json()["id"])
    assert [x["filename"] for x in client.get("/jobs").json()] == ["song.mp3"]
    assert j["filename"] == "song.mp3"


def finished_with_vocals(client, signal, rate):
    """A finished karaoke whose vocals are `signal`."""
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    sf.write(client.app.state.store.dir(job_id) / "vocals.wav", signal, rate)
    return job_id


def test_wave_is_the_loudest_of_the_vocals_every_10_ms(client, tone):
    signal, rate = tone  # 6 s: bursts of 0.3 at 1-2 s and 3.5-5 s, silence elsewhere
    peaks = client.get(f"/jobs/{finished_with_vocals(client, signal, rate)}/wave").json()["peaks"]
    assert len(peaks) == 600
    assert max(peaks[:100] + peaks[200:350] + peaks[500:]) == 0
    assert all(0.29 < p <= 0.31 for p in peaks[100:200] + peaks[350:500])


def test_wave_of_a_song_that_ends_between_two_steps_has_its_last_part(client):
    job_id = finished_with_vocals(client, np.full(8000 + 100, 0.5, dtype="float32"), 8000)  # 1.0125 s
    assert client.get(f"/jobs/{job_id}/wave").json()["peaks"] == [0.5] * 102


def test_wave_needs_the_key_like_the_rest_of_a_karaoke(client, tone, monkeypatch):
    job_id = finished_with_vocals(client, *tone)
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    assert client.get(f"/jobs/{job_id}/wave").status_code == 401
    assert client.get(f"/jobs/{job_id}/wave?key=s3cret").status_code == 200


def test_wave_without_the_vocals_says_so(client):
    job_id = submit(client).json()["id"]
    wait(client, job_id)
    (client.app.state.store.dir(job_id) / "vocals.wav").unlink()
    r = client.get(f"/jobs/{job_id}/wave")
    assert r.status_code == 404 and "vocals" in r.json()["detail"]
