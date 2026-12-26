"""The preview page's edit mode, in a real browser against a running app without the models.

Needs Playwright and its browser (`playwright install chromium`). Skipped on a
machine without them, but never in CI.
"""
import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote

import httpx
import numpy as np
import pytest
import soundfile as sf
import uvicorn
from PIL import Image

from karaoke import media, subtitles
from karaoke.api import create_app
from karaoke.timing import review_list

from .conftest import make_doc
from .test_align_again import Aligner
from .test_cleanup import run_out_of_room
from .test_models import StandIn, stub_the_rest

IN_CI = bool(os.environ.get("CI"))
if not IN_CI:
    pytest.importorskip("playwright")
from playwright.sync_api import Error, expect, sync_playwright  # noqa: E402


# The editor uses the device's own font, so how much fits on a screen depends on it. The tests lay the pages out in
# DejaVu Sans, which is wide and is what CI has: what fits in it fits in a narrower font too.
DEJAVU = Path("/usr/share/fonts/truetype/dejavu")


def browser_environment(tmp: Path) -> dict:
    """What the browser is started with: where DejaVu is installed, it is the only font the browser can find."""
    if not (DEJAVU / "DejaVuSans.ttf").exists():
        return dict(os.environ)
    conf = tmp / "fonts.conf"
    conf.write_text(f"<fontconfig><dir>{DEJAVU}</dir><cachedir>{tmp / 'cache'}</cachedir>"
                    # whatever a page asks for, system-ui included, is the sans one and not the serif
                    '<match target="pattern"><edit name="family" mode="prepend_first" binding="strong">'
                    "<string>DejaVu Sans</string></edit></match></fontconfig>")
    return {**os.environ, "FONTCONFIG_FILE": str(conf)}


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(env=browser_environment(tmp_path_factory.mktemp("fonts")))
        except Error as e:
            if IN_CI:
                raise
            pytest.skip(f"no browser: {e}")
        yield b
        b.close()


class App:
    """A running app holding one finished job."""

    separator = None  # set by the tests that separate for real
    google = None  # set by the tests that upload to YouTube

    def __init__(self, data, doc):
        self.doc = doc
        self.aligner = Aligner(doc)  # in place of the model that aligns again
        self.gate = threading.Event()  # clear it to hold the re-render
        self.gate.set()
        self.render_error = None
        self.rebuild_error = None
        self.making = threading.Event()  # clear it to hold a new song half-made
        self.making.set()
        self.report = ("aligning", None)  # what a held job keeps reporting
        app = create_app(data, better=True, run=self._run, rerender=self._rerender, fetch_lyrics=self._fetch_lyrics,
                         rebuild=self._rebuild, separator=self.separator, aligner=self.aligner, google=self.google)
        self.store = app.state.store
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def _hold(self, event, progress):
        for _ in range(1000):
            if event.wait(0.02):
                return
            progress(*self.report)

    def _run(self, job_id, d, progress):
        progress(*self.report)
        self._hold(self.making, progress)
        silence = np.zeros(int(self.doc["duration"] * 8000), dtype="float32")
        for stem in ("instrumental.wav", "vocals.wav"):
            sf.write(d / stem, silence, 8000)
        (d / "timing.json").write_text(json.dumps(self.doc))
        (d / "karaoke.mp4").write_bytes(b"mp4")
        self.store.update(job_id, review=self.doc["review"])

    def _rebuild(self, job_id, d, progress):
        self._hold(self.gate, progress)
        if self.rebuild_error:
            raise RuntimeError(self.rebuild_error)
        self._run(job_id, d, progress)

    def _fetch_lyrics(self, params):
        return [{"trackName": "Song", "artistName": "Band", "albumName": album, "duration": d,
                 "plainLyrics": text, "instrumental": False}
                for album, d, text in (("One", 200, "first words"), ("Two", 300, "other words"))]

    def _rerender(self, job_id, d, progress):
        self._hold(self.gate, progress)
        if self.render_error:
            raise RuntimeError(self.render_error)
        if not (d / "vocals.wav").exists():  # cleared tracks are made again first
            self._run(job_id, d, progress)
        (d / "karaoke.mp4").write_bytes(b"mp4")
        job = self.store.get(job_id)
        self.store.update(job_id, video_key=job.get("key", 0), video_backing=job.get("backing", False))

    def start(self):
        self.thread.start()
        while not self.server.started:
            assert self.thread.is_alive(), "server did not start"
            self.gate.wait(0.01)
        port = self.server.servers[0].sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        key = os.environ.get("KARAOKE_API_KEY")
        self.http = httpx.Client(base_url=self.url, headers={"X-API-Key": key} if key else {})
        self.job = self.add()
        self.player = f"{self.url}/jobs/{self.job}/player" + (f"?key={quote(key, safe='')}" if key else "")

    def upload(self, name="song.mp3", **data):
        r = self.http.post("/jobs", data={"lyrics": "a", "rights_confirmed": "true", "model": "htdemucs", **data},
                           files={"audio": (name, b"ID3fake", "audio/mpeg")})
        return r.json()["id"]

    def add(self, name="song.mp3", **data):
        """Upload another song and wait until it is made."""
        job = self.upload(name, **data)
        while self.http.get(f"/jobs/{job}").json()["status"] != "done":
            self.gate.wait(0.01)
        return job

    def save_old(self, created):
        """A failed karaoke as stored by an earlier version: no file name, no title."""
        job_id, _ = self.store.new()
        self.store.save({"id": job_id, "status": "failed", "error": "boom", "created": created, "options": {}})

    def stop(self):
        self.gate.set()
        self.making.set()
        self.aligner.gate.set()
        self.server.should_exit = True
        self.thread.join(10)
        self.http.close()

    def words(self):
        """The stored (start, end) of every word, by line."""
        doc = self.http.get(f"/jobs/{self.job}/timing").json()
        return [[(w["start"], w["end"]) for w in ln["words"]] for ln in doc["lines"]]


@pytest.fixture
def serve(tmp_path, monkeypatch):
    monkeypatch.delenv("KARAOKE_API_KEY", raising=False)
    apps = []

    def serve(doc=None):
        apps.append(App(tmp_path, doc or make_doc()))
        apps[-1].start()
        return apps[-1]

    yield serve
    for a in apps:
        a.stop()


def open_page(browser, **options):
    context = browser.new_context(**options)
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    yield page
    context.close()
    assert not errors


@pytest.fixture
def page(browser):
    yield from open_page(browser)


@pytest.fixture
def phone(browser):
    """A phone held upright: narrow, and touched rather than clicked."""
    yield from open_page(browser, viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)


def edit(page, app):
    page.goto(app.player)
    page.get_by_role("button", name="Edit timing").click()


def word(page, text):
    return page.get_by_role("button", name=text, exact=True)


def press(page, key, times=1):
    for _ in range(times):
        page.keyboard.press(key)


def selected(page):
    return page.locator("#selected")


def save(page):
    save_button(page).click()
    expect(page.locator("#status")).to_contain_text("New video ready")


def test_select_nudge_undo_and_save_twice(serve, page):
    app = serve()
    bodies = []
    page.on("request", lambda r: r.method == "PUT" and bodies.append(r.post_data_json))
    edit(page, app)

    word(page, "there").click()
    expect(selected(page)).to_have_text("there: 4.50 s")
    press(page, "Control+ArrowRight", 3)
    expect(selected(page)).to_have_text("there: 4.65 s")
    page.get_by_role("button", name="Undo").click()
    expect(selected(page)).to_have_text("there: 4.60 s")
    save(page)
    assert app.words()[0] == [(4.0, 4.6), (4.6, 5.0), (5.0, 5.4), (5.5, 5.9)]

    press(page, "Control+ArrowLeft")
    save(page)
    assert app.words()[0] == [(4.0, 4.55), (4.55, 5.0), (5.0, 5.4), (5.5, 5.9)]
    # the second save was sent with the ends the server worked out after the first
    assert [(w["start"], w["end"]) for w in bodies[1]["lines"][0]["words"][:2]] == [(4.0, 4.6), (4.55, 5.0)]


def status(page):
    return page.locator("#status")


def save_button(page):
    return page.get_by_role("button", name="Save", exact=True)  # the count of unsaved changes has "save" in it too


def nudge(page, text, key, times=40):
    """Press `key` on a word often enough to hit whatever stops it."""
    word(page, text).click()
    press(page, key, times)
    return selected(page)


def test_nudge_stops_short_of_the_neighbouring_words(serve, page):
    edit(page, serve())
    expect(nudge(page, "there", "Control+ArrowRight")).to_have_text("there: 4.88 s")
    expect(nudge(page, "there", "Control+ArrowLeft")).to_have_text("there: 4.12 s")
    expect(nudge(page, "hello", "Control+ArrowLeft", 90)).to_have_text("hello: 0.00 s")
    expect(nudge(page, "ends", "Control+ArrowRight", 90)).to_have_text("ends: 20.00 s")


def test_nudge_does_not_bring_words_already_too_close_any_closer(serve, page):
    doc = make_doc()
    doc["lines"][0]["words"][1].update(start=4.05, end=4.4)  # 0.05 s after "hello"
    edit(page, serve(doc))
    expect(nudge(page, "there", "Control+ArrowLeft", 3)).to_have_text("there: 4.05 s")
    expect(nudge(page, "there", "Control+ArrowRight", 1)).to_have_text("there: 4.10 s")


def test_shift_arrow_moves_the_line_up_to_the_neighbouring_lines(serve, page):
    app = serve()
    edit(page, app)
    # 6.5 s, after a line whose last word starts at 5.5 s: 0.88 s of room
    expect(nudge(page, "sing", "Shift+ArrowLeft")).to_have_text("sing: 5.62 s")
    save(page)
    assert [s for s, _ in app.words()[1]] == [5.62, 6.12, 6.62, 7.12]
    assert [s for s, _ in app.words()[0]] == [4.0, 4.5, 5.0, 5.5]
    assert [s for s, _ in app.words()[2]] == [13.0, 13.5, 14.0]
    expect(nudge(page, "with", "Shift+ArrowRight", 200)).to_have_text("with: 12.38 s")  # up to "second" at 13 s


def test_the_line_buttons_move_the_whole_line_as_shift_and_the_arrows_do(serve, page):
    app = serve()
    edit(page, app)
    word(page, "along").click()
    button(page, "Line earlier").click()
    button(page, "Line earlier").click()
    button(page, "Line later").click()
    expect(selected(page)).to_have_text("along: 6.95 s")
    button(page, "Undo").click()
    expect(selected(page)).to_have_text("along: 6.90 s")
    save(page)
    assert [s for s, _ in app.words()[1]] == [6.4, 6.9, 7.4, 7.9]
    assert [s for s, _ in app.words()[0]] == [4.0, 4.5, 5.0, 5.5]


def test_undo_steps_back_one_change_at_a_time(serve, page):
    edit(page, serve())
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_disabled()
    expect(save_button(page)).to_be_disabled()
    nudge(page, "there", "Control+ArrowRight", 1)
    nudge(page, "sing", "Shift+ArrowRight", 1)
    undo.click()
    expect(nudge(page, "sing", "Control+ArrowLeft", 0)).to_have_text("sing: 6.50 s")
    expect(save_button(page)).to_be_enabled()
    press(page, "Control+z")
    expect(nudge(page, "there", "Control+ArrowLeft", 0)).to_have_text("there: 4.50 s")
    expect(undo).to_be_disabled()
    expect(save_button(page)).to_be_disabled()


def test_editing_goes_on_while_the_video_renders(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.gate.clear()
    save_button(page).click()
    expect(status(page)).to_contain_text("Rendering")
    nudge(page, "friend", "Control+ArrowRight", 1)
    expect(selected(page)).to_have_text("friend: 5.55 s")
    expect(save_button(page)).to_be_disabled()
    app.gate.set()
    expect(status(page)).to_contain_text("New video ready")
    link = page.get_by_role("link", name="Download video")
    assert app.http.get(link.evaluate("a => a.href")).content == b"mp4"
    save(page)  # the change made during the render is still there to save
    assert [s for s, _ in app.words()[0]] == [4.0, 4.55, 5.0, 5.55]


def test_page_opened_during_a_render_waits_for_it(serve, page):
    app = serve()
    app.gate.clear()
    assert app.http.put(f"/jobs/{app.job}/timing", json=make_doc()).status_code == 202
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    expect(save_button(page)).to_be_disabled()
    app.gate.set()
    expect(save_button(page)).to_be_enabled()


def test_failed_save_says_why_and_keeps_the_changes(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    page.route(re.compile(r"/timing$"), lambda route: route.fulfill(status=400, json={"detail": "disk is full"})
               if route.request.method == "PUT" else route.continue_())
    save_button(page).click()
    expect(status(page)).to_contain_text("Not saved: disk is full")
    expect(selected(page)).to_have_text("there: 4.55 s")
    expect(unsaved(page)).to_have_text(["there start 4.50 → 4.55 s"])
    page.unroute(re.compile(r"/timing$"))
    save(page)
    assert app.words()[0][1][0] == 4.55


def test_a_save_refused_during_another_render_stays_unsaved_until_saved_again(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.gate.clear()  # a render started from somewhere else
    assert app.http.put(f"/jobs/{app.job}/timing", json=make_doc()).status_code == 202
    save_button(page).click()
    expect(status(page)).to_contain_text("Not saved")
    app.gate.set()
    expect(status(page)).to_contain_text("Your changes are still not saved: you can save them now.")
    expect(status(page)).not_to_contain_text("New video ready")
    assert app.words()[0][1][0] == 4.5
    save(page)
    assert app.words()[0][1][0] == 4.55


def test_failed_render_says_why_and_can_be_saved_again(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.render_error = "ffmpeg fell over"
    save_button(page).click()
    expect(status(page)).to_contain_text("ffmpeg fell over")
    expect(selected(page)).to_have_text("there: 4.55 s")
    app.render_error = None
    page.reload()  # the failure is still reported, and the job can still be saved
    page.get_by_role("button", name="Edit timing").click()
    expect(status(page)).to_contain_text("ffmpeg fell over")
    save(page)


def warns_before_leaving(page):
    return page.evaluate("!dispatchEvent(new Event('beforeunload', {cancelable: true}))")


def test_leaving_with_unsaved_changes_warns(serve, page):
    edit(page, serve())
    assert not warns_before_leaving(page)
    nudge(page, "there", "Control+ArrowRight", 1)
    assert warns_before_leaving(page)
    save(page)
    assert not warns_before_leaving(page)


def test_edit_and_save_from_a_link_with_the_access_key(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3 cr&t+#")
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    save(page)
    assert app.words()[0][1][0] == 4.55
    link = page.get_by_role("link", name="Download video")
    assert httpx.get(link.evaluate("a => a.href")).content == b"mp4"


def seek(page, t):
    """Put whatever plays the song at `t`: the audio control of edit mode, or else the sing-along player."""
    if page.evaluate("document.body.classList.contains('edit')"):
        page.wait_for_function("document.getElementById('au').readyState > 0")
        page.evaluate(f"document.getElementById('au').currentTime = {t}")
    else:
        page.evaluate(f"singPlayer.time = {t}")


def sung(locator):
    return locator.evaluate("e => e.classList.contains('s')")


def expect_filled(locator, percent):
    """How much of the word, from the left, is painted in the highlight colour."""
    locator.page.wait_for_function("""([word, percent]) => {
        const fill = word.matches('.fill') ? word : word.querySelector('.fill');
        const image = getComputedStyle(fill).backgroundImage;
        return Math.abs(parseFloat(image.match(/([\\d.]+)%/)?.[1]) - percent) < 1;
    }""", arg=[locator.element_handle(), percent])


def test_words_in_the_edit_list_fill_as_long_as_they_are_sung(serve, page):
    edit(page, serve(flagged_doc()))  # "there" is flagged; it is sung from 4.5 s to 4.9 s
    word(page, "there").click()
    page.get_by_role("button", name="50%").click()
    seek(page, 4.6)
    expect_filled(word(page, "there"), 25)
    expect_filled(word(page, "hello"), 100)
    expect_filled(word(page, "my"), 0)
    expect(word(page, "there")).to_have_css("outline-style", "dashed")
    expect(word(page, "there")).to_have_attribute("aria-pressed", "true")
    seek(page, 4.8)
    expect_filled(word(page, "there"), 75)


def test_the_fill_follows_unsaved_edits_and_stops_at_the_next_word(serve, page):
    doc = make_doc()
    doc["lines"][0]["words"][1]["end"] = 5.4  # "there" runs past the start of "my", at 5.0 s
    edit(page, serve(doc))
    seek(page, 4.75)
    expect_filled(word(page, "there"), 50)  # of 4.5 s to 5.0 s, not to 5.4 s
    word(page, "there").click()
    press(page, "Control+ArrowRight", 2)  # now from 4.6 s, not saved
    page.evaluate("document.getElementById('au').pause()")
    seek(page, 4.7)
    expect_filled(word(page, "there"), 25)


def test_edit_mode_lists_every_line_and_the_preview_comes_back(serve, page):
    doc = make_doc()
    doc["lines"][1]["words"][0]["flags"] = ["split_across_pause"]
    doc["review"] = [{"line": 1, "word": 0, "text": "sing", "start": 6.5, "reasons": ["split_across_pause"]}]
    app = serve(doc)
    page.goto(app.player)
    slots = page.locator(".l")
    expect(slots.first).to_have_text("hello there my friend")
    expect(word(page, "there")).to_be_hidden()

    toggle = page.locator("#toggle")
    toggle.click()
    expect(page.locator("#lines section")).to_have_count(2)
    expect(page.locator("#lines .line")).to_have_text(
        [re.compile(r"\s*".join(ln["text"].split())) for ln in doc["lines"]])
    expect(slots.first).to_be_hidden()
    expect(word(page, "sing")).to_have_css("outline-style", "dashed")
    expect(word(page, "hello")).to_have_css("outline-style", "none")

    seek(page, 4.7)
    expect(word(page, "there")).to_have_class(re.compile(r"\bs\b"))
    assert not sung(word(page, "my"))

    toggle.click()
    expect(word(page, "there")).to_be_hidden()
    expect(slots.first).to_have_text("hello there my friend")
    expect(slots.nth(1)).to_have_text("sing along with me")


def test_arrows_nudge_instead_of_seeking_when_the_audio_has_focus(serve, page):
    edit(page, serve())
    word(page, "there").click()
    seek(page, 4.0)
    page.locator("#au").focus()
    press(page, "Control+ArrowRight")
    expect(selected(page)).to_have_text("there: 4.55 s")
    expect_playing_from(page, 3.0)  # the line's replay, not a seek of a few seconds from 4 s


def test_break_bar_in_the_preview_follows_a_saved_edit(serve, page):
    doc = make_doc(duration=60.0)
    for ln in doc["lines"][2:]:  # a long break before the second section
        for w in ln["words"]:
            w.update(start=w["start"] + 17, end=w["end"] + 17)
    edit(page, serve(doc))
    nudge(page, "and", "Shift+ArrowRight", 100)     # make room, then
    expect(nudge(page, "second", "Shift+ArrowRight", 100)).to_have_text("second: 35.00 s")  # was 30 s
    save(page)
    page.get_by_role("button", name="Back to preview").click()
    seek(page, 26.0)  # the bar used to be full at 23 s, when these lyrics appeared
    expect(page.locator("#bar")).to_have_css("opacity", "1")
    shown(page, "", "", "", "")
    seek(page, 34.0)
    shown(page, "second part begins", "and then it ends", "", "")


def preview(page, app):
    page.goto(app.player)
    expect(page.get_by_role("button", name="Edit timing")).to_be_enabled()


def shown(page, *lines):
    """The text in each of the four line positions, top to bottom."""
    expect(page.locator(".l")).to_have_text(list(lines))


def test_preview_is_a_16_9_picture_with_lines_where_and_when_the_video_has_them(serve, page):
    preview(page, serve())
    stage = box(page.locator("#stage"))
    assert stage["width"] / stage["height"] == pytest.approx(16 / 9, rel=0.01)
    seek(page, 3.0)
    shown(page, "hello there my friend", "sing along with me", "", "")
    seek(page, 9.0)  # the next section is up in the lower half before the first one has left
    shown(page, "hello there my friend", "sing along with me", "second part begins", "and then it ends")
    centres = [box(line) for line in page.locator(".l").all()]
    centres = [(b["y"] + b["height"] / 2 - stage["y"]) / stage["height"] for b in centres]
    assert centres == pytest.approx([324 / 1080, 468 / 1080, 612 / 1080, 756 / 1080], abs=0.005)
    seek(page, 11.0)
    shown(page, "", "", "second part begins", "and then it ends")
    seek(page, 7.875 + 1.2 + 0.4)  # half way through fading out
    expect(page.locator(".l").first).to_have_css("opacity", "0.5")


def test_words_in_the_preview_fill_as_long_as_they_are_sung(serve, page):
    preview(page, serve(flagged_doc()))
    seek(page, 4.6)  # "there" is flagged; it is sung from 4.5 s to 4.9 s
    words = {t: page.locator(".l .w", has_text=t) for t in ("hello", "there", "my")}
    expect_filled(words["there"], 25)
    expect_filled(words["hello"], 100)
    expect_filled(words["my"], 0)
    expect(words["there"]).to_have_css("outline-style", "dashed")
    expect(words["my"]).to_have_css("outline-style", "none")
    seek(page, 4.8)
    expect_filled(words["there"], 75)


def test_preview_shows_the_break_bar_alone_then_the_lyrics(serve, page):
    doc = make_doc(duration=60.0)
    for ln in doc["lines"][2:]:  # a long break: lyrics back at 28 s, singing at 30 s
        for w in ln["words"]:
            w.update(start=w["start"] + 17, end=w["end"] + 17)
    preview(page, serve(doc))
    first, bar = page.locator(".l").first, page.locator("#bar")
    seek(page, 27.0)
    expect(bar).to_have_css("opacity", "1")
    shown(page, "", "", "", "")
    seek(page, 28.125)  # half way through the hand-over
    expect(bar).to_have_css("opacity", "0.5")
    expect(first).to_have_css("opacity", "0.5")
    shown(page, "second part begins", "and then it ends", "", "")
    seek(page, 28.5)
    expect(bar).to_have_css("opacity", "0")
    expect(first).to_have_css("opacity", "1")


def flagged_doc():
    """make_doc with two flagged words: "there", and "sing", which is flagged for being long."""
    doc = make_doc()
    doc["lines"][0]["words"][1]["flags"] = ["split_across_pause"]
    doc["lines"][1]["words"][0]["end"] = 10.0
    doc["review"] = [{"line": 0, "word": 1, "text": "there", "start": 4.5, "reasons": ["split_across_pause"]},
                     {"line": 1, "word": 0, "text": "sing", "start": 6.5, "reasons": ["long_word"]}]
    return doc


def test_enter_goes_from_one_flagged_word_to_the_next_whatever_has_focus(serve, page):
    edit(page, serve(flagged_doc()))
    press(page, "Enter")  # the Edit timing button has focus: it must not leave edit mode
    expect(selected(page)).to_have_text("there: 4.50 s")
    press(page, "Enter")
    expect(selected(page)).to_have_text("sing: 6.50 s")
    word(page, "friend").focus()
    press(page, "Enter")  # nothing flagged after "sing": round to the start again
    expect(selected(page)).to_have_text("there: 4.50 s")
    page.locator("#au").focus()
    press(page, "Enter")
    expect(selected(page)).to_have_text("sing: 6.50 s")


def flags_left(page):
    return page.locator("#flags")


def mark_button(page):
    return button(page, "Pin")


def test_marked_and_retimed_words_stay_off_the_review_list_after_saving(serve, page):
    app = serve(flagged_doc())
    edit(page, app)
    expect(flags_left(page)).to_have_text("2 words left to check")
    expect(mark_button(page)).to_be_disabled()
    word(page, "hello").click()
    expect(mark_button(page)).to_be_enabled()  # any word can be pinned

    press(page, "Enter")
    mark_button(page).click()
    expect(word(page, "there")).to_have_css("outline-style", "none")
    expect(selected(page)).to_have_text("there: 4.50 s")  # not moved
    expect(flags_left(page)).to_have_text("1 word left to check")

    press(page, "Enter")  # the long word
    press(page, "Control+ArrowRight")
    expect(word(page, "sing")).to_have_css("outline-style", "none")
    expect(flags_left(page)).to_have_text("Nothing left to check")
    save(page)

    expect(flags_left(page)).to_have_text("Nothing left to check")
    doc = app.http.get(f"/jobs/{app.job}/timing").json()
    assert doc["review"] == []
    there, sing = doc["lines"][0]["words"][1], doc["lines"][1]["words"][0]
    assert (there["start"], there["flags"], there["checked"]) == (4.5, [], True)
    assert (sing["start"], sing["flags"], sing.get("checked"), sing["seen"]) == (6.55, [], None, True)
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    expect(flags_left(page)).to_have_text("Nothing left to check")
    expect(word(page, "there")).to_have_css("outline-style", "none")


def test_undo_restores_a_cleared_flag(serve, page):
    edit(page, serve(flagged_doc()))
    undo = page.get_by_role("button", name="Undo")
    press(page, "Enter")
    mark_button(page).click()
    expect(save_button(page)).to_be_enabled()  # a mark alone is something to save
    assert warns_before_leaving(page)
    undo.click()
    expect(word(page, "there")).to_have_css("outline-style", "dashed")
    expect(flags_left(page)).to_have_text("2 words left to check")
    expect(save_button(page)).to_be_disabled()
    assert not warns_before_leaving(page)

    press(page, "Shift+ArrowRight")  # moving the line confirms its first word only
    expect(flags_left(page)).to_have_text("2 words left to check")
    press(page, "Control+ArrowRight")
    expect(flags_left(page)).to_have_text("1 word left to check")
    press(page, "Control+z")
    expect(word(page, "there")).to_have_css("outline-style", "dashed")
    expect(flags_left(page)).to_have_text("2 words left to check")


def audio(page):
    """What the player is doing, and which track it has: "mix" has the vocals."""
    return page.locator("#au").evaluate(
        "a => ({playing: !a.paused, time: a.currentTime, rate: a.playbackRate,"
        " keeps_pitch: a.preservesPitch, track: a.currentSrc.split('?')[0].split('/').pop()})")


def play(page):
    page.wait_for_function("document.getElementById('au').readyState > 0")
    page.evaluate("document.getElementById('au').play()")
    page.wait_for_function("!document.getElementById('au').paused")


def expect_track(page, name, at=0.0, playing=True):
    """The player has the track, loaded, and is where it was."""
    page.wait_for_function("""([name, at, playing]) => {
        const au = document.getElementById('au');
        return au.currentSrc.split('?')[0].endsWith('/' + name) && au.readyState > 0 && !au.seeking
            && au.paused === !playing && au.currentTime >= at && au.currentTime < at + 1.5;
    }""", arg=[name, at, playing])


def test_edit_mode_plays_one_track_with_the_vocals_and_can_drop_them(serve, page):
    edit(page, serve())
    # two players cannot be kept sample for sample in step: putting them back is heard as stutter
    assert page.locator("audio").count() == 1
    expect_track(page, "mix.wav", playing=False)
    seek(page, 6.0)
    play(page)
    vocals = page.get_by_role("button", name="Vocals")
    expect(vocals).to_have_attribute("aria-pressed", "true")
    vocals.click()  # instrumental only, from the same place
    expect(vocals).to_have_attribute("aria-pressed", "false")
    expect_track(page, "instrumental.wav", at=6.0)
    vocals.click()
    expect_track(page, "mix.wav", at=6.0)


def test_switching_tracks_while_paused_stays_paused_in_place(serve, page):
    edit(page, serve())
    expect_track(page, "mix.wav", playing=False)
    seek(page, 7.0)
    vocals = page.get_by_role("button", name="Vocals")
    vocals.click()
    vocals.click()  # again before the first switch has loaded
    vocals.click()
    expect_track(page, "instrumental.wav", at=7.0, playing=False)


def test_half_and_three_quarter_speed_keep_the_pitch(serve, page):
    edit(page, serve())
    play(page)
    for name, rate in (("50%", 0.5), ("75%", 0.75), ("100%", 1.0)):
        button = page.get_by_role("button", name=name, exact=True)
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        assert audio(page)["rate"] == rate
        assert audio(page)["keeps_pitch"]
    page.get_by_role("button", name="50%").click()
    toggle = page.locator("#toggle")
    toggle.click()  # the sing-along player takes over, always at full speed
    assert page.evaluate("[singPlayer.paused, singPlayer.rate]") == [False, 1]
    toggle.click()
    expect_track(page, "mix.wav")
    assert audio(page)["rate"] == 0.5


def expect_playing_from(page, t):
    page.wait_for_function(f"""() => {{ const au = document.getElementById('au');
        return !au.paused && au.currentTime >= {t} && au.currentTime < {t} + 1; }}""")


def stop_at(page, t):
    seek(page, t)
    page.evaluate("document.getElementById('au').pause()")


def test_replay_plays_the_selected_words_line_from_a_second_before(serve, page):
    edit(page, serve())
    replay = page.get_by_role("button", name="Replay line")
    expect(replay).to_be_disabled()
    word(page, "me").click()  # its line starts at 6.5 s
    stop_at(page, 16.0)
    replay.click()
    expect_playing_from(page, 5.5)


def test_a_nudge_replays_the_line_from_a_second_before(serve, page):
    edit(page, serve())
    word(page, "me").click()
    stop_at(page, 16.0)
    press(page, "Control+ArrowRight")
    expect_playing_from(page, 5.5)
    stop_at(page, 16.0)
    press(page, "Shift+ArrowLeft")  # the line now starts at 6.45 s
    expect_playing_from(page, 5.45)


def long_doc():
    """40 lines of one word, 2 s apart: far more than fit on the screen."""
    doc = make_doc(duration=100.0)
    doc["lines"] = [{"text": f"word{i}", "section": i // 4, "words": [
        {"text": f"word{i}", "start": 5.0 + 2 * i, "end": 5.4 + 2 * i, "confidence": 0.5, "flags": []}]}
        for i in range(40)]
    doc["pauses"] = []
    return doc


def expect_in_view(page, text):
    """On the screen, above the audio control. On a wide screen the tools are beside the list."""
    page.wait_for_function("""text => {
        const b = [...document.querySelectorAll('#lines button')].find(b => b.textContent === text);
        const r = b.getBoundingClientRect();
        return r.top >= 0 && r.bottom <= document.getElementById('au').getBoundingClientRect().top;
    }""", arg=text)


def test_the_list_scrolls_to_keep_the_line_being_sung_in_view(serve, page):
    edit(page, serve(long_doc()))
    expect(word(page, "word30")).not_to_be_in_viewport()
    seek(page, 65.5)
    expect_in_view(page, "word30")
    seek(page, 7.5)
    expect_in_view(page, "word1")
    play(page)
    seek(page, 84.8)  # playing on into the last line
    expect_in_view(page, "word39")
    # scrolled by hand, it stays put until the song reaches another line
    page.evaluate("document.getElementById('au').pause(); scrollTo(0, 0)")
    page.wait_for_timeout(300)
    assert page.evaluate("scrollY") == 0


def hold_clock(page, t):
    """Make the song look as if it is playing and at `t` seconds, whenever it is asked."""
    page.evaluate("""t => { const au = document.getElementById('au');
        Object.defineProperty(au, 'currentTime', {configurable: true, get: () => t, set: () => {}});
        Object.defineProperty(au, 'paused', {configurable: true, get: () => false}); }""", t)


def tap_at(page, t):
    """Press S with the song playing and at `t` seconds."""
    hold_clock(page, t)
    press(page, "s")


def playing(page, expected=True):
    page.wait_for_function("on => !document.getElementById('au').paused === on", arg=expected)


def test_space_plays_and_pauses(serve, page):
    edit(page, serve())
    press(page, "Space")
    playing(page)
    press(page, "Space")
    playing(page, False)


def test_space_plays_and_pauses_whatever_has_focus_and_presses_nothing(serve, page):
    edit(page, serve())
    word(page, "there").click()
    word(page, "friend").focus()
    press(page, "Space")
    playing(page)
    expect(selected(page)).to_have_text("there: 4.50 s")  # "friend" was not pressed
    for control in (button(page, "← Back to preview"), button(page, "Vocals"), page.locator("#au")):
        control.focus()
        before = audio(page)["playing"]
        press(page, "Space")
        playing(page, not before)
        page.wait_for_timeout(100)  # a second toggle, by the control itself, would have come by now
        assert audio(page)["playing"] is not before
    expect(button(page, "Vocals")).to_have_attribute("aria-pressed", "true")
    expect(button(page, "← Back to preview")).to_be_visible()


def test_a_held_space_toggles_once(serve, page):
    edit(page, serve())
    page.keyboard.down("Space")
    page.keyboard.down("Space")  # auto-repeat
    page.keyboard.up("Space")
    playing(page)


def test_the_play_button_plays_and_pauses_and_follows_the_player(serve, page):
    edit(page, serve())
    timeline = region(page, "Timeline")
    play_button = timeline.get_by_role("button", name="Play", exact=True)
    play_button.click()
    playing(page)
    pause_button = timeline.get_by_role("button", name="Pause", exact=True)
    pause_button.click()
    playing(page, False)
    expect(play_button).to_be_visible()
    play(page)  # not by the button
    expect(pause_button).to_be_visible()
    page.evaluate("document.getElementById('au').pause()")
    expect(play_button).to_be_visible()


def test_the_play_button_is_large_and_among_the_bottom_buttons_of_a_phone(serve, phone):
    edit(phone, serve())
    play_button = phone.locator("#actions").get_by_role("button", name="Play", exact=True)
    assert box(play_button)["width"] > 1.5 * box(button(phone, "Save"))["width"]
    play_button.tap()
    playing(phone)
    phone.locator("#actions").get_by_role("button", name="Pause", exact=True).tap()
    playing(phone, False)


def test_s_taps_the_selected_word_and_moves_on(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    tap_at(page, 4.8)
    expect(selected(page)).to_have_text("my: 5.00 s")
    tap_at(page, 5.3)
    expect(selected(page)).to_have_text("friend: 5.50 s")
    save(page)
    assert [s for s, _ in app.words()[0]] == [4.0, 4.7, 5.2, 5.5]


def starts(app):
    return [s for line in app.words() for s, _ in line]


def stored(app):
    """The stored words, in song order."""
    doc = app.http.get(f"/jobs/{app.job}/timing").json()
    return [w for ln in doc["lines"] for w in ln["words"]]


def test_a_tap_past_later_words_pushes_them_just_far_enough(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    tap_at(page, 6.7)  # 6.6 s: past "my", "friend" and, on the next line, "sing", which then crowds "along"
    expect(selected(page)).to_have_text("my: 6.72 s")
    for text in ("my", "friend", "sing", "along"):
        expect(word(page, text)).to_have_css("outline-style", "dashed")
    expect(word(page, "there")).not_to_have_class(re.compile(r"\bf\b"))  # tapped, so checked
    expect(word(page, "with")).to_have_css("outline-style", "none")
    expect(flags_left(page)).to_have_text("4 words left to check")
    save(page)

    assert starts(app)[:6] == [4.0, 6.6, 6.72, 6.84, 6.96, 7.08]
    assert [(w["flags"], w.get("checked")) for w in stored(app)[1:7]] == [
        ([], True), (["pushed"], None), (["pushed"], None), (["pushed"], None), (["pushed"], None), ([], None)]
    review = app.http.get(f"/jobs/{app.job}/timing").json()["review"]
    assert [(r["text"], r["reasons"]) for r in review] == [
        ("my", ["pushed"]), ("friend", ["pushed"]), ("sing", ["pushed"]), ("along", ["pushed"])]
    expect(flags_left(page)).to_have_text("4 words left to check")


def test_a_tap_past_earlier_words_pushes_them_back(serve, page):
    app = serve()
    edit(page, app)
    word(page, "friend").click()
    tap_at(page, 4.2)  # 4.1 s: before "there" and "my", and only 0.1 s after "hello"
    save(page)
    assert starts(app)[:5] == [3.74, 3.86, 3.98, 4.1, 6.5]
    assert [w["flags"] for w in stored(app)[:5]] == [["pushed"]] * 3 + [[], []]


def test_taps_stay_within_the_song_with_room_for_the_other_words(serve, page):
    app = serve()
    edit(page, app)
    word(page, "friend").click()
    tap_at(page, 0.0)
    expect(selected(page)).to_have_text("sing: 6.50 s")
    word(page, "and").click()
    tap_at(page, 20.0)
    save(page)
    s = starts(app)
    assert s[:4] == [0.0, 0.12, 0.24, 0.36]
    assert s[-4:] == [19.64, 19.76, 19.88, 20.0]


def test_a_tap_clears_the_flags_and_undo_takes_the_pushed_words_back_with_it(serve, page):
    edit(page, serve(flagged_doc()))
    word(page, "there").click()
    tap_at(page, 6.7)
    expect(flags_left(page)).to_have_text("4 words left to check")  # "sing" was flagged already
    press(page, "Control+z")
    expect(flags_left(page)).to_have_text("2 words left to check")
    expect(word(page, "there")).to_have_class(re.compile(r"\bf\b"))
    for text, title in (("there", "4.50s"), ("my", "5.00s"), ("friend", "5.50s"), ("sing", "6.50s")):
        expect(word(page, text)).to_have_attribute("title", title)
    expect(save_button(page)).to_be_disabled()
    expect(page.get_by_role("button", name="Undo")).to_be_disabled()


def test_enter_reaches_a_pushed_word_before_saving(serve, page):
    edit(page, serve())
    word(page, "there").click()
    tap_at(page, 5.2)  # 5.1 s: pushes "my" only
    word(page, "hello").click()
    press(page, "Enter")
    expect(selected(page)).to_have_text("my: 5.22 s")
    tap_at(page, 5.4)  # tapping a pushed word clears its flag
    expect(flags_left(page)).to_have_text("Nothing left to check")


def test_s_is_a_tap_even_with_a_button_focused(serve, page):
    edit(page, serve())
    word(page, "there").click()  # the word's button keeps the focus
    tap_at(page, 4.8)
    expect(selected(page)).to_have_text("my: 5.00 s")
    button(page, "← Back to preview").focus()
    hold_clock(page, 5.3)
    press(page, "S")  # with Caps Lock on
    expect(selected(page)).to_have_text("friend: 5.50 s")  # still in edit mode


def test_a_held_key_or_a_paused_song_is_no_tap(serve, page):
    edit(page, serve())
    word(page, "there").click()
    press(page, "s")  # nothing is being sung
    expect(selected(page)).to_have_text("there: 4.50 s")
    tap_at(page, 4.8)
    page.keyboard.down("s")
    page.keyboard.down("s")  # auto-repeat
    page.keyboard.up("s")
    expect(selected(page)).to_have_text("friend: 5.50 s")


def line_tap_at(page, t):
    """Press L with the song playing and at `t` seconds."""
    hold_clock(page, t)
    press(page, "l")


def test_l_starts_the_selected_words_line_and_moves_to_the_next_line(serve, page):
    app = serve()
    edit(page, app)
    word(page, "friend").click()
    line_tap_at(page, 3.7)  # 3.6 s: the reaction correction applies
    expect(selected(page)).to_have_text("sing: 6.50 s")
    line_tap_at(page, 6.3)
    expect(selected(page)).to_have_text("second: 13.00 s")
    save(page)
    assert starts(app)[:5] == [3.6, 4.5, 5.0, 5.5, 6.2]
    assert [w.get("checked") for w in stored(app)[:5]] == [True, None, None, None, True]  # only line starts are pinned


def test_a_line_tap_pushes_and_flags_the_words_it_overtakes_in_one_undo_step(serve, page):
    edit(page, serve())
    word(page, "my").click()
    line_tap_at(page, 5.2)  # 5.1 s: "hello" lands past "there" and "my"
    expect(selected(page)).to_have_text("sing: 6.50 s")
    expect(flags_left(page)).to_have_text("2 words left to check")
    for text, title in (("hello", "5.10s"), ("there", "5.22s"), ("my", "5.34s"), ("friend", "5.50s")):
        expect(word(page, text)).to_have_attribute("title", title)
    press(page, "Control+z")
    for text, title in (("hello", "4.00s"), ("there", "4.50s"), ("my", "5.00s")):
        expect(word(page, text)).to_have_attribute("title", title)
    expect(flags_left(page)).to_have_text("Nothing left to check")
    expect(page.get_by_role("button", name="Undo")).to_be_disabled()


def test_a_line_tap_on_the_last_line_stays_on_it(serve, page):
    edit(page, serve())
    word(page, "ends").click()
    line_tap_at(page, 15.3)
    expect(selected(page)).to_have_text("and: 15.20 s")


def test_a_held_key_or_a_paused_song_is_no_line_tap(serve, page):
    edit(page, serve())
    word(page, "there").click()
    press(page, "l")  # nothing is being sung
    expect(selected(page)).to_have_text("there: 4.50 s")
    hold_clock(page, 4.2)
    page.keyboard.down("l")
    page.keyboard.down("l")  # auto-repeat
    page.keyboard.up("l")
    expect(selected(page)).to_have_text("sing: 6.50 s")


def test_the_start_line_now_button_counts_from_the_moment_it_is_pressed(serve, page):
    edit(page, serve())
    word(page, "there").click()
    hold_clock(page, 4.2)
    button(page, "Start line now").hover()
    page.mouse.down()
    expect(selected(page)).to_have_text("sing: 6.50 s")
    page.mouse.up()
    expect(selected(page)).to_have_text("sing: 6.50 s")  # one press, one tap
    expect(word(page, "hello")).to_have_attribute("title", "4.10s")


def test_a_finger_taps_a_line_on_a_phone(serve, phone):
    edit(phone, serve())
    word(phone, "there").tap()
    hold_clock(phone, 4.2)
    phone.locator("#actions").get_by_role("button", name="Start line now").tap()
    expect(selected(phone)).to_have_text("sing: 6.50 s")
    expect(word(phone, "hello")).to_have_attribute("title", "4.10s")


def test_letter_keys_do_nothing_in_a_text_field(serve, page):
    edit(page, serve())
    word(page, "there").click()
    hold_clock(page, 4.8)
    button(page, "Settings").click()
    correction(page).focus()
    press(page, "s")
    press(page, "l")
    expect(selected(page)).to_have_text("there: 4.50 s")


def test_tapping_goes_on_while_the_song_keeps_playing(serve, page):
    edit(page, serve())
    word(page, "there").click()
    seek(page, 4.6)
    play(page)
    page.wait_for_function("document.getElementById('au').currentTime > 4.8")
    before = audio(page)["time"]
    press(page, "s")
    after = audio(page)["time"]
    expect(selected(page)).to_have_text("my: 5.00 s")
    start = float(word(page, "there").get_attribute("title")[:-1])
    assert before - 0.11 <= start <= after - 0.09
    assert audio(page)["playing"] and audio(page)["time"] >= after  # no replay


def correction(page):
    return page.get_by_label("Tap correction")


def set_correction(page, value):
    """Type a tap correction in the settings, and close them."""
    button(page, "Settings").click()
    correction(page).fill(value)
    press(page, "ArrowLeft")  # moves the caret, not a word
    button(page, "Close").click()


def check_correction(page, value):
    button(page, "Settings").click()
    expect(correction(page)).to_have_value(value)
    button(page, "Close").click()


def test_the_correction_is_listeners_time_so_it_shrinks_at_half_speed(serve, page):
    app = serve()
    edit(page, app)
    page.get_by_role("button", name="50%").click()
    word(page, "there").click()
    tap_at(page, 4.8)
    save(page)
    assert starts(app)[1] == 4.75


def test_the_correction_can_be_changed_and_is_remembered(serve, page):
    app = serve()
    edit(page, app)
    check_correction(page, "0.1")
    set_correction(page, "0.25")
    word(page, "there").click()
    tap_at(page, 4.85)
    expect(selected(page)).to_have_text("my: 5.00 s")
    save(page)
    assert starts(app)[:3] == [4.0, 4.6, 5.0]

    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    check_correction(page, "0.25")
    set_correction(page, "")  # nothing to go by: the last value stands
    word(page, "my").click()
    tap_at(page, 5.35)
    expect(word(page, "my")).to_have_attribute("title", "5.10s")


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def test_the_buttons_do_on_a_phone_what_the_keys_do(serve, phone):
    app = serve(flagged_doc())
    edit(phone, app)
    button(phone, "Next to check").tap()
    expect(selected(phone)).to_have_text("there: 4.50 s")
    button(phone, "Pin").tap()
    button(phone, "Next to check").tap()
    expect(selected(phone)).to_have_text("sing: 6.50 s")

    word(phone, "there").tap()
    button(phone, "Start later").tap()
    button(phone, "Start later").tap()
    expect(selected(phone)).to_have_text("there: 4.60 s")
    button(phone, "Start earlier").tap()
    expect(selected(phone)).to_have_text("there: 4.55 s")
    button(phone, "Undo").tap()
    expect(selected(phone)).to_have_text("there: 4.60 s")

    stop_at(phone, 16.0)
    button(phone, "Replay line").tap()
    expect_playing_from(phone, 3.0)

    word(phone, "my").tap()
    hold_clock(phone, 5.3)
    button(phone, "Start word now").tap()
    expect(selected(phone)).to_have_text("friend: 5.50 s")
    button(phone, "Save").tap()
    expect(status(phone)).to_contain_text("New video ready")
    assert starts(app)[:5] == [4.0, 4.6, 5.2, 5.5, 6.5]
    assert stored(app)[1]["checked"]


def test_the_start_word_now_button_counts_from_the_moment_it_is_pressed(serve, page):
    edit(page, serve())
    word(page, "there").click()
    hold_clock(page, 4.8)
    button(page, "Start word now").hover()
    page.mouse.down()  # waiting for the release would make every word late
    expect(selected(page)).to_have_text("my: 5.00 s")
    page.mouse.up()
    expect(selected(page)).to_have_text("my: 5.00 s")  # one press, one tap


def region(page, name):
    return page.get_by_role("region", name=name, exact=True)


def test_buttons_off_until_the_render_is_over_say_so(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    button(page, "Start later").click()
    app.gate.clear()
    button(page, "Save").click()
    why = "Rendering the new video: back when it is done"
    for name in ("Align again", "Edit lyrics"):
        expect(button(page, name)).to_be_disabled()
        expect(button(page, name)).to_have_attribute("title", why)
    expect(button(page, "Save")).not_to_have_attribute("title", why)  # nothing to save: not waiting
    button(page, "Start later").click()
    expect(button(page, "Save")).to_have_attribute("title", why)
    app.gate.set()
    expect(button(page, "Save")).to_be_enabled()
    for name in ("Save", "Align again", "Edit lyrics"):
        expect(button(page, name)).not_to_have_attribute("title", why)


def test_a_long_list_of_changes_scrolls_and_covers_nothing_above_it(serve, page):
    edit(page, serve(long_doc()))
    for i in range(1, 9):
        word(page, f"word{i}").click()
        button(page, "Start later").click()
    assert page.locator("#changes").evaluate("e => e.scrollHeight > e.clientHeight")
    assert box(region(page, "Alignment"))["bottom"] <= box(region(page, "Unsaved changes"))["top"] + 1


def test_a_wide_screen_has_the_lyrics_beside_a_panel_that_stays_in_view(serve, page):
    edit(page, serve(long_doc()))
    for name, controls in (("Selected word", ("Start word now", "Start line now", "Line earlier", "Line later")),
                           ("To check", ("Mark", "Next to check", "Pin")),
                           ("Unsaved changes", ("Undo", "Save"))):
        expect(region(page, name).get_by_role("heading", name=name)).to_be_visible()
        for control in controls:
            expect(region(page, name).get_by_role("button", name=control, exact=True)).to_be_visible()
    for name in ("Replay line", "100%"):  # beside Play
        expect(region(page, "Timeline").get_by_role("button", name=name, exact=True)).to_be_visible()
    for name in ("Vocals", "Sound wave", "?"):
        expect(button(page, name)).to_be_visible()
    vocals, wave, keys = (box(button(page, name)) for name in ("Vocals", "Sound wave", "?"))
    assert vocals["right"] <= wave["left"] and wave["right"] <= keys["left"]
    panel = box(page.locator("#tools"))
    # the list of changes takes the height the other parts leave, down to the foot of the panel
    assert panel["bottom"] - box(button(page, "Save"))["bottom"] < 24
    assert box(page.locator("#lines"))["right"] <= panel["left"]
    page.evaluate("scrollTo(0, document.body.scrollHeight)")
    assert box(button(page, "Save"))["bottom"] <= box(page.locator("#au"))["top"]
    assert box(page.locator("#tools"))["top"] >= 0


KEYCAPS = {"Start word now": "S", "Start line now": "L", "Pin": "P", "Line earlier": "Shift ←", "Line later": "Shift →",
           "Undo": "Ctrl Z", "Mark": "W",
           "Next to check": "Enter"}


def test_left_and_right_go_back_and_forward_in_the_song_and_change_no_word(serve, page):
    edit(page, serve())
    word(page, "there").click()
    page.wait_for_function("document.querySelector('#au').readyState > 0")
    now = "document.querySelector('#au').currentTime"
    page.evaluate("const au = document.querySelector('#au'); au.pause(); au.currentTime = 10")
    press(page, "ArrowLeft", 2)
    assert page.evaluate(now) == pytest.approx(6)
    press(page, "ArrowRight")
    assert page.evaluate(now) == pytest.approx(8)
    press(page, "ArrowLeft", 9)
    assert page.evaluate(now) == 0
    expect(selected(page)).to_have_text("there: 4.50 s")
    expect(unsaved(page)).to_have_count(0)


def test_each_button_with_a_key_shows_it_and_a_list_has_all_the_keys(serve, page):
    edit(page, serve())
    for name, key in KEYCAPS.items():
        expect(button(page, name).locator("kbd")).to_have_text(key)
    for name in ("Replay line", "Save", "Play", "Start earlier", "Start later", "End earlier",
                 "End later"):
        expect(button(page, name).locator("kbd")).to_have_count(0)
    word(page, "friend").click()  # with no word selected, they say that instead
    for name, key in (("Start earlier", "Ctrl ←"), ("Start later", "Ctrl →"), ("End earlier", "Ctrl Shift ←"),
                      ("End later", "Ctrl Shift →")):
        expect(button(page, name)).to_have_attribute("title", re.compile(f": {key} "))
    keys = page.get_by_role("dialog", name="Keyboard controls")
    expect(keys).to_be_hidden()
    button(page, "?").click()
    for text in ("Space", "S", "L", "← →", "Ctrl ← →", "Shift ← →", "Ctrl Shift ← →", "Alt", "F", "P", "W", "Enter", "Ctrl Z"):
        expect(keys.locator("dt", has_text=re.compile(f"^{text}$"))).to_be_visible()
    button(page, "Close").click()
    expect(keys).to_be_hidden()


def test_to_check_has_its_help_which_holds_back_the_editing_keys_and_leads_to_the_other(serve, page):
    edit(page, serve(flagged_doc()))
    word(page, "friend").click()
    button(page, "How checking works").click()
    checking = page.get_by_role("dialog", name="How checking works")
    expect(checking).to_be_visible()
    press(page, "Control+ArrowRight")
    expect(selected(page)).to_have_text("friend: 5.50 s")
    checking.get_by_role("button", name="How to fix a song").click()
    expect(checking).to_be_hidden()
    fixing = page.get_by_role("dialog", name="How to fix a song")
    fixing.get_by_role("button", name="How checking works").click()
    expect(fixing).to_be_hidden()
    checking.get_by_role("button", name="Close").click()
    expect(checking).to_be_hidden()


def test_the_key_list_opens_from_the_keyboard_and_holds_back_the_editing_keys(serve, page):
    edit(page, serve(flagged_doc()))
    word(page, "friend").click()
    press(page, "?")
    keys = page.get_by_role("dialog", name="Keyboard controls")
    expect(keys).to_be_visible()
    press(page, "Control+ArrowRight")
    press(page, "Enter")  # on the focused Close button
    expect(keys).to_be_hidden()
    expect(selected(page)).to_have_text("friend: 5.50 s")


def test_a_touch_screen_shows_no_keycaps_and_keeps_the_buttons_at_the_bottom(serve, phone):
    edit(phone, serve())
    expect(phone.locator("kbd:visible")).to_have_count(0)
    expect(button(phone, "?")).to_be_hidden()
    assert box(button(phone, "Start word now"))["top"] > 844 / 2
    phone.set_viewport_size({"width": 844, "height": 390})  # turned sideways, the buttons are still docked
    assert box(button(phone, "Save"))["bottom"] <= box(phone.locator("#au"))["top"]


def test_the_buttons_move_to_the_bottom_and_back_as_the_window_narrows_and_widens(serve, page):
    edit(page, serve())
    wide = box(button(page, "Save"))
    page.set_viewport_size({"width": 600, "height": 800})
    expect(page.locator("#actions").get_by_role("button", name="Save")).to_be_visible()
    page.set_viewport_size({"width": 1280, "height": 720})
    expect(region(page, "Unsaved changes").get_by_role("button", name="Save")).to_be_visible()
    assert box(button(page, "Save")) == wide


def test_the_buttons_wait_for_something_to_work_on(serve, phone):
    edit(phone, serve())
    for name in ACTIONS:
        expect(button(phone, name)).to_be_disabled()


ACTIONS = ("Start word now", "Start line now", "Move word here", "Line earlier", "Line later", "Replay line",
           "Pin", "Mark", "Next to check", "Undo", "Save")


def box(locator):
    return locator.evaluate("e => e.getBoundingClientRect().toJSON()")


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)], ids=["upright", "small", "sideways"])
def test_edit_mode_fits_a_narrow_screen(serve, phone, size):
    doc = long_doc()
    doc["lines"][0] = make_doc()["lines"][0] | {"text": "supercalifragilistic " * 6}
    doc["lines"][0]["words"] = [{"text": "supercalifragilistic", "start": 0.2 * i, "end": 0.2 * i + 0.1,
                                 "confidence": 0.5, "flags": []} for i in range(6)]
    phone.set_viewport_size({"width": size[0], "height": size[1]})
    edit(phone, serve(doc))
    assert phone.evaluate("document.documentElement.scrollWidth") <= size[0]  # nothing off to the side
    toggle = box(button(phone, "← Back to preview"))
    for control in phone.locator("#selected, #tools button, #tools label, #flags").locator("visible=true").all():
        b = box(control)  # the way out of edit mode covers nothing
        assert (b["left"] >= toggle["right"] or b["right"] <= toggle["left"] or b["top"] >= toggle["bottom"]
                or b["bottom"] <= toggle["top"] or not b["width"]), control.inner_text()
    lyric = word(phone, "word1")
    assert float(lyric.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")) >= 18
    assert box(lyric)["height"] >= 36  # big enough for a finger
    lyric.tap()
    phone.evaluate("scrollTo(0, document.body.scrollHeight / 2)")  # the buttons stay at hand
    player = box(phone.locator("#au"))
    for name in ACTIONS:
        b = box(button(phone, name))
        # two rows of seven have room for 44 px only from 360 px
        assert b["height"] >= 44 and b["width"] >= (44 if size[0] >= 360 else 40), name
        assert 0 <= b["left"] and b["right"] <= size[0] and b["bottom"] <= size[1], name
        assert b["bottom"] <= player["top"] or b["left"] >= player["right"], name  # sideways, two are beside it
    # at the end of the list, the last word is clear of the buttons
    phone.evaluate("scrollTo(0, document.body.scrollHeight)")
    assert box(word(phone, "word39"))["bottom"] <= box(button(phone, "Start word now"))["top"]
    # more than half of the screen's height is left for the lyrics, or a third of one held sideways
    free = box(button(phone, "Start word now"))["top"] - box(phone.locator("#tools"))["bottom"]
    assert free >= size[1] * (0.45 if size[1] > 600 else 0.25 if size[1] > 400 else 0.2)


def test_the_line_being_sung_stays_clear_of_the_buttons_on_a_phone(serve, phone):
    edit(phone, serve(long_doc()))
    for t, text in ((65.5, "word30"), (7.5, "word1"), (25.5, "word10"), (29.5, "word12")):
        seek(phone, t)
        phone.wait_for_function("""text => {
            const b = [...document.querySelectorAll('#lines button')].find(b => b.textContent === text);
            const r = b.getBoundingClientRect();
            return r.top >= document.getElementById('tools').getBoundingClientRect().bottom
                && r.bottom <= document.getElementById('actions').getBoundingClientRect().top;
        }""", arg=text)


def test_a_save_that_cannot_bring_the_preview_up_to_date_says_so(serve, page):
    edit(page, serve())
    nudge(page, "there", "Control+ArrowRight", 1)
    # the page read again for its times no longer carries them
    page.route(re.compile(r"/player$"), lambda route: route.fulfill(content_type="text/html", body="<p>moved</p>"))
    save(page)
    expect(status(page)).to_contain_text("Reload the page to update the preview.")


def test_upload_form_finds_lyrics(page, serve):
    app = serve()
    page.goto(app.url + "/new")
    audio, lyrics, title, artist = (page.locator(f"[name={n}]") for n in ("audio", "lyrics", "title", "artist"))
    matches = page.locator("#matches")
    one, two, own = (matches.get_by_label(n) for n in (", One)", ", Two)", "Your lyrics"))

    # the file has no readable duration, so the names alone make the first match exact
    audio.set_input_files({"name": "Band - Song.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3fake"})
    expect(lyrics).to_have_value("first words")
    expect(title).to_have_value("Song")
    expect(artist).to_have_value("Band")
    expect(one).to_be_checked()
    two.check()
    expect(lyrics).to_have_value("other words")

    # what was typed is kept until a match is chosen
    lyrics.fill("my own words")
    title.fill("My title")
    page.get_by_role("button", name="Find lyrics").click()
    expect(own).to_be_checked()
    expect(lyrics).to_have_value("my own words")
    expect(title).to_have_value("My title")
    one.check()
    expect(lyrics).to_have_value("first words")
    own.check()
    expect(lyrics).to_have_value("my own words")


def test_the_lyrics_show_a_spinner_while_they_are_looked_for(page, serve):
    app = serve()
    held = []
    page.route(re.compile(r"/lyrics/search$"), held.append)
    page.goto(app.url + "/new")
    spinner = page.get_by_role("status", name="Looking for lyrics")
    fields = [page.locator(f"[name={n}]") for n in ("title", "artist", "lyrics")]

    page.get_by_role("button", name="Find lyrics").click()
    expect(spinner).to_be_visible()
    for field in fields:
        expect(field).to_have_js_property("inert", True)

    held[0].continue_()
    expect(spinner).to_be_hidden()
    for field in fields:
        expect(field).to_have_js_property("inert", False)


def wav(tags):
    """A silent 3 s WAV with RIFF INFO tags."""
    def chunk(name, data):
        return name + len(data).to_bytes(4, "little") + data + b"\0" * (len(data) % 2)

    fmt = b"".join(n.to_bytes(size, "little") for n, size in ((1, 2), (1, 2), (8000, 4), (16000, 4), (2, 2), (16, 2)))
    info = b"".join(chunk(k, v.encode() + b"\0") for k, v in tags.items())
    return chunk(b"RIFF", b"WAVE" + chunk(b"fmt ", fmt) + chunk(b"data", bytes(48000)) + chunk(b"LIST", b"INFO" + info))


def test_the_search_reads_the_tags_here_and_does_not_upload_the_song(page, serve):
    app = serve()
    sent = []
    page.on("request", lambda r: r.url.endswith("/lyrics/search") and sent.append(r.post_data_buffer))
    page.goto(app.url + "/new")
    page.locator("[name=audio]").set_input_files(
        {"name": "x.wav", "mimeType": "audio/wav", "buffer": wav({b"IART": "Band", b"INAM": "Song"})})
    expect(page.locator("[name=title]")).to_have_value("Song")
    expect(page.locator("[name=artist]")).to_have_value("Band")
    expect(page.locator("#swap")).to_be_hidden()
    assert b'name="duration"\r\n\r\n3\r\n' in sent[0] and b"RIFF" not in sent[0]


def test_title_and_artist_from_a_file_name_can_be_swapped(page, serve):
    app = serve()
    page.goto(app.url + "/new")
    title, artist, swap = page.locator("[name=title]"), page.locator("[name=artist]"), page.locator("#swap")
    page.locator("[name=audio]").set_input_files(
        {"name": "Nobody - Song.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3fake"})
    expect(artist).to_have_value("Nobody")
    for now in (("Nobody", "Song"), ("Song", "Nobody")):
        swap.click()
        expect(title).to_have_value(now[0])
        expect(artist).to_have_value(now[1])
        expect(swap).to_be_enabled()
    title.fill("Mine")
    expect(swap).to_be_hidden()


def test_an_uncertain_match_waits_to_be_picked(page, serve):
    app = serve()
    page.goto(app.url + "/new")
    lyrics, matches = page.locator("[name=lyrics]"), page.locator("#matches")

    page.locator("[name=audio]").set_input_files(
        {"name": "Nobody - Song.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3fake"})
    expect(matches.get_by_role("radio")).to_have_count(2)
    expect(lyrics).to_have_value("")
    matches.get_by_label(", Two)").check()
    expect(lyrics).to_have_value("other words")


def test_picking_a_match_gives_the_song_its_artist(page, serve):
    app = serve()
    page.goto(app.url + "/new")
    title, artist = page.locator("[name=title]"), page.locator("[name=artist]")

    # no tags and no "Artist - Title" name: only the match knows the artist
    page.locator("[name=audio]").set_input_files({"name": "Song.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3fake"})
    expect(title).to_have_value("Song")
    expect(artist).to_have_value("")
    page.locator("#matches").get_by_label(", One)").check()
    expect(artist).to_have_value("Band")


def test_a_cleared_karaoke_is_rebuilt_and_the_preview_carries_on(serve, page):
    app = serve()
    run_out_of_room(app.store)
    app.gate.clear()
    app.rebuild_error = "out of memory"
    page.goto(app.player)
    info, toggle = page.locator("#info"), page.get_by_role("button", name="Edit timing")
    expect(info).to_contain_text("Rebuilding")
    expect(toggle).to_be_disabled()
    app.gate.set()
    expect(info).to_contain_text("out of memory")

    app.gate.clear()
    app.rebuild_error = None
    page.get_by_role("button", name="Try again").click()
    expect(info).to_contain_text("Rebuilding")
    app.gate.set()
    expect(toggle).to_be_enabled()
    expect(info).to_contain_text("flagged")
    toggle.click()
    word(page, "there").click()
    expect(selected(page)).to_have_text("there: 4.50 s")


# --------------------------------------------------------------- the karaoke list


def entries(page):
    return page.locator("#list .entry")


def test_list_shows_each_karaoke_newest_first(serve, page):
    doc = make_doc()
    doc["review"] = [{"line": 0, "word": 0}, {"line": 1, "word": 1}]
    app = serve(doc)
    app.add(title="Second", artist="The Band", name="b.mp3")
    app.add(name="my holiday song.mp3")
    app.save_old(created=0)  # from before file names were stored
    page.goto(app.url + "/list")
    expect(entries(page)).to_have_count(4)
    expect(entries(page).locator("h3")).to_have_text(["my holiday song.mp3", "Second", "song.mp3", "untitled"])
    expect(entries(page).nth(1)).to_contain_text("The Band")
    made = app.http.get("/jobs").json()[1]["created"]
    date = page.evaluate("t => new Date(t * 1000).toLocaleDateString()", made)
    expect(entries(page).nth(1)).to_contain_text(date)
    expect(page.locator("#ready .entry")).to_have_count(4)
    expect(entries(page).nth(1)).to_contain_text("2 to check")
    expect(entries(page).nth(3)).to_contain_text("Failed: boom")


def test_list_updates_while_something_is_being_made(serve, page):
    app = serve()
    app.making.clear()
    app.upload(title="Slow")
    page.goto(app.url + "/list")
    expect(page.locator("#now .entry")).to_contain_text("Slow")
    app.making.set()
    expect(page.locator("#ready .entry").filter(has_text="Slow")).to_be_visible(timeout=10000)
    expect(page.locator("#now")).to_be_hidden()


@pytest.mark.parametrize("event", ["window.dispatchEvent(new Event('focus'))",
                                   "document.dispatchEvent(new Event('visibilitychange'))"])
def test_list_reloads_when_it_is_looked_at_again(serve, page, event):
    app = serve()
    page.clock.install()  # no time passes, so only coming back can reload it
    page.goto(app.url + "/list")
    expect(entries(page)).to_have_count(1)
    app.add(title="From elsewhere")
    page.evaluate(event)
    expect(entries(page)).to_have_count(2)


def test_list_notices_in_time_what_was_started_elsewhere(serve, page):
    app = serve()
    page.clock.install()
    page.goto(app.url + "/list")
    expect(entries(page)).to_have_count(1)
    app.add(title="From elsewhere")
    page.clock.run_for(31000)
    expect(entries(page)).to_have_count(2)


def test_list_links_work_with_an_access_key(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret &?")
    app = serve()
    key = "?key=" + quote("s3cret &?", safe="")
    page.goto(app.url + "/list" + key)
    download = page.get_by_role("link", name="Download")
    expect(download).to_have_attribute("href", re.compile(re.escape(f"/jobs/{app.job}/files/karaoke.mp4{key}") + "$"))
    preview = page.get_by_role("link", name="Sing")
    expect(preview).to_have_attribute("href", re.compile(re.escape(f"/jobs/{app.job}/player{key}") + "$"))
    with page.expect_download() as got:
        download.click()
    assert got.value.path().read_bytes() == b"mp4"
    with page.expect_popup() as popup:
        preview.click()
    expect(popup.value.get_by_role("button", name="Edit timing")).to_be_visible()
    pencil = page.get_by_role("link", name="Edit timing")
    expect(pencil).to_have_attribute("href", re.compile(re.escape(f"/jobs/{app.job}/player{key}#edit") + "$"))
    with page.expect_popup() as popup:
        pencil.click()
    editing(popup.value)


def editing(page):
    """The page is in edit mode, ready for a word to be picked."""
    expect(page.get_by_role("button", name="Back to preview")).to_be_visible()
    expect(word(page, "there")).to_be_visible()


def test_the_pencil_icon_opens_the_editor_and_sing_the_player(serve, page):
    app = serve()
    page.goto(app.url + "/list")
    pencil = page.get_by_role("link", name="Edit timing")
    expect(pencil).to_have_attribute("title", "Edit timing")
    expect(pencil).to_have_text("")  # an icon alone
    with page.expect_popup() as popup:
        pencil.click()
    editing(popup.value)
    with page.expect_popup() as popup:
        page.get_by_role("link", name="Sing").click()
    expect(popup.value.get_by_role("button", name="Edit timing")).to_be_enabled()
    expect(word(popup.value, "there")).to_be_hidden()


def test_to_check_opens_the_editor(serve, page):
    doc = make_doc()
    doc["review"] = [{"line": 0, "word": 0}, {"line": 1, "word": 1}]
    serve_ = serve(doc)
    page.goto(serve_.url + "/list")
    with page.expect_popup() as popup:
        page.get_by_role("link", name="2 to check").click()
    editing(popup.value)


def test_to_check_is_plain_text_without_a_player_page(serve, page):
    app = serve()
    job, _ = app.store.new()  # failed after the review, before there was any timing
    app.store.save({"id": job, "status": "failed", "error": "boom", "created": 0, "options": {},
                    "review": [{"line": 0, "word": 0}]})
    page.goto(app.url + "/list")
    expect(entries(page).filter(has_text="boom")).to_contain_text("1 to check")
    expect(page.get_by_role("link", name="to check")).to_have_count(0)


def test_the_top_right_button_says_where_it_goes(serve, page):
    app = serve()
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    preview(page, app)
    page.get_by_role("button", name="Edit timing", exact=True).click()
    back = page.get_by_role("button", name="← Back to preview", exact=True)
    expect(back).to_be_visible()
    word(page, "there").click()
    press(page, "Control+ArrowRight")
    expect(selected(page)).to_have_text("there: 4.55 s")
    back.click()
    expect(word(page, "there")).to_be_hidden()
    page.get_by_role("button", name="Edit timing", exact=True).click()
    expect(selected(page)).to_have_text("there: 4.55 s")  # the change is still there,
    expect(page.get_by_role("button", name="Save")).to_be_enabled()  # and still to be saved
    assert not asked


def test_list_asks_for_the_access_key(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    app = serve()
    page.goto(app.url + "/list")
    expect(page.get_by_role("status")).to_contain_text("wrong API key")
    expect(entries(page)).to_have_count(0)
    page.get_by_label("API key").fill("s3cret")
    page.get_by_label("API key").press("Enter")
    expect(entries(page)).to_have_count(1)


def test_list_asks_before_deleting(serve, page):
    app = serve()
    page.goto(app.url + "/list")
    more(entries(page)).click()
    asked = []

    def answer(accept):
        def handle(dialog):
            asked.append(dialog.message)
            dialog.accept() if accept else dialog.dismiss()

        page.once("dialog", handle)
        page.get_by_role("button", name="Delete", exact=True).click()

    answer(False)
    expect(entries(page)).to_have_count(1)
    assert app.http.get(f"/jobs/{app.job}").status_code == 200
    answer(True)
    expect(entries(page)).to_have_count(0)
    assert app.http.get(f"/jobs/{app.job}").status_code == 404
    assert len(asked) == 2 and all("song.mp3" in m for m in asked)


def test_form_and_list_link_to_each_other(serve, page):
    app = serve()
    page.goto(app.url)
    page.get_by_role("link", name="New karaoke").click()
    expect(page).to_have_url(app.url + "/new")
    page.get_by_role("link", name="Back to list").click()
    expect(entries(page)).to_have_count(1)


def test_list_fits_a_phone(serve, phone):
    app = serve()
    app.add(title="A" * 120, artist="B" * 120)
    phone.goto(app.url + "/list")
    expect(entries(phone)).to_have_count(2)
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390


def test_list_says_a_review_was_skipped_and_why(serve, page):
    app = serve()
    app.store.update(app.job, review_skipped="Not logged in · Please run /login")
    app.add(title="Reviewed")
    page.goto(app.url + "/list")
    expect(entries(page).filter(has_text="Reviewed")).not_to_contain_text("AI review")
    expect(entries(page).filter(has_text="song.mp3")).to_contain_text(
        "AI review skipped: Not logged in · Please run /login")


def test_list_and_details_say_where_the_tracks_were_made_and_why_not_on_modal(serve, page):
    app = serve(reviewed_doc())
    why = "RuntimeError: spend limit reached"
    app.store.update(app.job, separation_fallback=why)
    record_making(app, {"name": "separate", "ai": True, "model": "Kim Mel-Band RoFormer", "seconds": 1700.0,
                        "cached": False, "where": "server", "fallback": why})
    page.goto(app.url + "/list")
    entry = entries(page)
    expect(entry).to_contain_text("Modal not used: " + why)
    more(entry).click()
    expect(entry).to_contain_text("Kim Mel-Band RoFormer · on the server")
    expect(entry.get_by_text("Modal not used: " + why)).to_have_count(2)


@pytest.mark.parametrize("untick", [False, True])
def test_form_has_the_ai_review_ticked_and_it_can_be_unticked(serve, page, untick):
    app = serve()
    page.goto(app.url + "/new")
    box = page.get_by_role("checkbox", name="AI review")
    expect(box).to_be_checked()
    if untick:
        box.uncheck()
    page.locator("input[name=audio]").set_input_files(
        {"name": "new.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3fake"})
    page.locator("textarea[name=lyrics]").fill("some words")
    page.get_by_role("button", name="Make karaoke").click()
    expect(page).to_have_url(app.url + "/")
    assert app.http.get("/jobs").json()[0]["options"]["llm_review"] is not untick


# --------------------------------------------------------------- a karaoke's details


def more(entry):
    return entry.get_by_role("button", name="More")


def record_making(app, *steps, job=None):
    """Save a making record, as a full run of the pipeline does."""
    path = app.store.dir(job or app.job) / "making.json"
    path.write_text(json.dumps({"version": "abc1234", "steps": list(steps)}))


def saved_options(app, **options):
    """What was asked for when the karaoke was made: the job and the options.json beside it."""
    app.store.update(app.job, options=options)
    (app.store.dir(app.job) / "options.json").write_text(json.dumps(options))


def reviewed_doc():
    doc = make_doc()
    doc["review"] = [{"line": 0, "word": 0, "reasons": ["long_word", "split_across_pause"]}]
    doc["changes"] = [
        {"by": "llm", "field": "lyrics", "old_lines": 3, "new_lines": 4},
        {"by": "llm", "line": 0, "word": 1, "field": "start", "old": 64.2, "new": 64.85, "why": "<b>after</b> the pause"},
        {"by": "llm", "line": 1, "word": 0, "field": "start", "rejected": "inside a pause", "proposed": 9.0,
         "why": "guess"},
    ]
    return doc


MADE = [
    {"name": "separate", "ai": True, "model": "htdemucs", "seconds": 47.2, "cached": True},
    {"name": "review_lyrics", "ai": True, "model": "claude-sonnet-5-6", "seconds": 9.0, "cost": 0.021,
     "tokens_in": 8000, "tokens_out": 900},
    {"name": "align", "ai": True, "model": "MMS_FA", "seconds": 21.0},
    {"name": "review_timing", "ai": True, "model": "claude-sonnet-5-6", "seconds": 14.0, "cost": 0.034,
     "tokens_in": 412, "tokens_out": 3},
    {"name": "render", "ai": False, "seconds": 39.0},
]


def test_details_are_closed_until_opened_and_say_how_it_was_made(serve, page):
    app = serve(reviewed_doc())
    saved_options(app, llm_review=True, resolution="720p", guide_vocal=0.12, break_bar=True)
    record_making(app, *MADE)
    asked = []
    page.on("request", lambda r: "/details" in r.url and asked.append(r.url))
    page.goto(app.url + "/list")
    entry = entries(page)
    expect(entry.get_by_text("Version abc1234")).to_be_hidden()
    assert not asked
    more(entry).click()
    for text in ("0:20 song · 15 words · 4 lines · 2 sections", "Made in 2 min 10 s", "Separate vocals", "47 s",
                 "htdemucs · stems from cache", "claude-sonnet-5-6 · $0.021", "720p · guide vocal 0.12 · break bar",
                 "$0.055 (API price) · 8,412 tokens in, 903 out", "Lyrics re-split: 3 → 4 lines",
                 "1 timing fix, 1 rejected", "“there”", "1:04.20 → 1:04.85", "<b>after</b> the pause",
                 "rejected: inside a pause", "1 flagged: 1 long word, 1 split across pause",
                 "Lowest aligner confidence: “hello” at 0:04 (0.50)", "Retimed by you: 0 words", "Version abc1234"):
        expect(entry).to_contain_text(text)
    expect(entry.get_by_text("AI", exact=True)).to_have_count(4)
    assert len(asked) == 1


def test_details_of_an_older_karaoke_say_what_was_not_recorded(serve, page):
    app = serve()
    page.goto(app.url + "/list")
    more(entries(page)).click()
    for text in ("0:20 song", "Made in not recorded", "1080p · guide vocal off · break bar",
                 "Made without the AI review", "Version not recorded"):
        expect(entries(page)).to_contain_text(text)


def test_details_stay_open_and_keep_up_while_the_list_changes(serve, page):
    app = serve()
    app.making.clear()
    slow = app.upload(title="Slow")
    record_making(app, job=slow)
    page.goto(app.url + "/list")
    entry = entries(page).filter(has_text="Slow")
    more(entry).click()
    expect(entry).to_contain_text("No step has finished yet")
    record_making(app, MADE[0], job=slow)
    app.store.update(slow, stage="reviewing lyrics")  # as the pipeline does after a step
    expect(entry).to_contain_text("Steps finished 47 s")
    expect(entry.locator("details")).to_be_visible()
    expect(more(entry)).to_be_focused()  # opened from there, and the entry was rebuilt around it
    app.add(title="From elsewhere")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(entries(page)).to_have_count(3)
    expect(entry.locator("details")).to_be_visible()
    expect(entries(page).filter(has_text="From elsewhere").locator("details")).to_be_hidden()


def test_details_fit_a_phone(serve, phone):
    doc = reviewed_doc()
    doc["changes"][1]["why"] += "x" * 150
    app = serve(doc)
    app.store.update(app.job, options={"llm_review": True})
    record_making(app, *MADE, {"name": "review_timing", "ai": True, "model": "m" * 90, "seconds": 3600})
    phone.set_viewport_size({"width": 320, "height": 640})
    phone.goto(app.url + "/list")
    more(entries(phone)).tap()
    expect(entries(phone)).to_contain_text("<b>after</b> the pause")  # as text, not markup
    assert phone.evaluate("document.documentElement.scrollWidth") <= 320


def test_details_of_a_failed_karaoke_name_the_video_options_and_a_partial_cost(serve, page):
    app = serve()
    saved_options(app, llm_review=True, resolution="720p", guide_vocal=0.0)  # from before the break bar
    record_making(app, *MADE[:2], {"name": "review_timing", "ai": True, "seconds": 180.0})
    page.goto(app.url + "/list")
    more(entries(page)).click()
    for text in ("720p · guide vocal off · break bar not recorded", "$0.021 (API price, not every step reported)"):
        expect(entries(page)).to_contain_text(text)


def ends(app):
    """The stored end of every word of the first line."""
    return [e for _, e in app.words()[0]]


def test_up_and_down_move_the_end_of_the_selected_word_and_replay_the_line(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()  # 4.5 to 4.9 s
    stop_at(page, 16.0)
    press(page, "Control+Shift+ArrowRight")
    expect_playing_from(page, 3.0)
    expect(selected(page)).to_have_text("there: 4.50 s")  # the start stays
    save(page)
    assert app.words()[0][1] == (4.5, 4.95)
    press(page, "Control+Shift+ArrowLeft", 3)
    save(page)
    assert app.words()[0][1] == (4.5, 4.8)
    press(page, "Control+ArrowRight")  # a later save that moves the word keeps the end
    save(page)
    assert app.words()[0][:2] == [(4.0, 4.55), (4.55, 4.8)]


def test_an_end_stops_at_the_shortest_highlight_and_at_the_next_word(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "hello", "Control+Shift+ArrowLeft", 12)
    nudge(page, "there", "Control+Shift+ArrowRight", 12)
    nudge(page, "ends", "Control+Shift+ArrowRight", 100)  # the last word of the song
    nudge(page, "friend", "Control+Shift+ArrowRight", 30)  # up to "sing" at 6.5 s
    press(page, "Control+Shift+ArrowLeft")
    save(page)
    assert ends(app) == [4.12, 5.0, 5.4, 6.45]
    assert app.words()[3][-1][1] == 20.0


def test_a_change_of_end_checks_the_word_and_can_be_undone(serve, page):
    app = serve(flagged_doc())
    edit(page, app)
    press(page, "Enter")  # the first flagged word, "there"
    press(page, "Control+Shift+ArrowRight")
    expect(word(page, "there")).to_have_css("outline-style", "none")
    expect(flags_left(page)).to_have_text("1 word left to check")
    assert warns_before_leaving(page)
    press(page, "Control+z")
    expect(word(page, "there")).to_have_css("outline-style", "dashed")
    expect(save_button(page)).to_be_disabled()
    assert not warns_before_leaving(page)


def test_undoing_an_end_does_not_bring_back_one_the_server_has_since_replaced(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 2)  # "hello" now runs to 4.6 s
    app.gate.clear()
    save_button(page).click()
    expect(status(page)).to_contain_text("Rendering")
    nudge(page, "hello", "Control+Shift+ArrowLeft", 1)
    press(page, "Control+z")
    app.gate.set()
    expect(status(page)).to_contain_text("New video ready")
    expect(save_button(page)).to_be_disabled()


def test_the_end_buttons_move_the_end_on_a_phone(serve, phone):
    app = serve()
    edit(phone, app)
    expect(button(phone, "End later")).to_be_disabled()
    expect(button(phone, "End earlier")).to_be_disabled()
    word(phone, "there").tap()
    button(phone, "End later").tap()
    button(phone, "End later").tap()
    button(phone, "End earlier").tap()
    button(phone, "Save").tap()
    expect(status(phone)).to_contain_text("New video ready")
    assert app.words()[0][1] == (4.5, 4.95)


def test_a_change_of_end_shows_in_the_fill_at_once(serve, page):
    edit(page, serve())
    word(page, "there").click()  # 4.5 to 4.9 s
    press(page, "Control+Shift+ArrowRight", 2)  # now to 5.0 s
    page.evaluate("document.getElementById('au').pause()")
    seek(page, 4.75)
    expect_filled(word(page, "there"), 50)


def run_up(page, slot=0):
    """The run-up bar of a line position: where it is, in the video's px, and how opaque its front is."""
    return page.locator(".r").nth(slot).evaluate("""(bar, [n, edge]) => {
        const stage = document.getElementById('stage').getBoundingClientRect(), r = bar.getBoundingClientRect();
        const word = document.querySelectorAll('.l')[n].firstChild;
        const px = v => v * 1920 / stage.width, letter = word ? word.getBoundingClientRect().left : NaN;
        // the mask's first stop is at the front
        const front = getComputedStyle(bar).maskImage.match(/rgba?\\(([^)]*)\\)/)?.[1].split(',');
        return {opacity: +getComputedStyle(bar).opacity * (front?.length === 4 ? +front[3] : 1),
                front: px(r.right - letter) - edge, tail: px(r.left - letter),  // from the first letter
                top: px(r.top - stage.top) + edge, height: px(r.height) - 2 * edge};
    }""", [slot, subtitles.RUNUP_EDGE])


def expect_run_up(page, t, tail, front, opacity, slot=0):
    seek(page, t)
    deadline = time.time() + 5
    while True:  # drawn on the next frame
        bar = run_up(page, slot)
        if (bar["tail"], bar["front"], bar["opacity"]) == (
                pytest.approx(tail, abs=1.5), pytest.approx(front, abs=1.5), pytest.approx(opacity, abs=0.02)):
            return bar
        assert time.time() < deadline, bar
        time.sleep(0.02)


def expect_no_run_up(page, t):
    seek(page, t)
    for bar in page.locator(".r").all():
        expect(bar).to_have_css("opacity", "0")


def test_the_run_up_bar_slides_to_the_first_letter_and_shrinks_into_it(serve, page):
    app = serve()  # "hello" at 4 s follows a silence, "sing" at 6.5 s does not, "second" at 13 s does
    preview(page, app)
    expect_no_run_up(page, 2.4)
    # the video fades a stack of boxes, not the bar as one, so half way through a fade its front is 0.88 opaque
    expect_run_up(page, 2.75, tail=-144, front=-120, opacity=0.88)  # coming out of its starting point
    expect_run_up(page, 3.25, tail=-138, front=-72, opacity=1)
    bar = expect_run_up(page, 4.0, tail=-66, front=0, opacity=1)  # touching as the word starts
    # as tall, and as high on the screen, as in the video
    drawn = re.search(r",RunUp,.*?\\move\(-?\d+,(\d+),.*?\\p1\}m 0 0 m 0 0 l \d+ 0 \d+ (\d+) ",
                      subtitles.build_ass(app.doc))
    assert (bar["top"], bar["height"]) == pytest.approx((int(drawn[1]), int(drawn[2])), abs=1.5)
    expect_run_up(page, 4.4, tail=-33, front=0, opacity=0.88)
    expect_no_run_up(page, 4.9)
    expect_no_run_up(page, 6.0)
    expect_run_up(page, 13.0, tail=-66, front=0, opacity=1, slot=2)


def test_words_in_the_preview_have_the_job_text_colour(serve, page):
    app = serve()
    job = app.add(text_color="#80C0FF")
    page.goto(app.player.replace(app.job, job))
    expect(page.get_by_role("button", name="Edit timing")).to_be_enabled()
    seek(page, 3.0)
    image = page.locator(".l .w", has_text="my").evaluate("e => getComputedStyle(e).backgroundImage")
    assert "rgb(128, 192, 255)" in image


def test_the_run_up_bar_in_the_preview_follows_a_saved_edit(serve, page):
    edit(page, serve())
    nudge(page, "hello", "Control+ArrowLeft", 10)  # from 4.0 s to 3.5 s
    save(page)
    page.get_by_role("button", name="Back to preview").click()
    page.evaluate("document.getElementById('au').pause()")  # the nudge's replay is still playing
    expect_run_up(page, 3.5, tail=-66, front=0, opacity=1)


# --------------------------------------------------------------- the queue on the list


def now(page):
    return page.locator("#now .entry")


def steps_shown(page):
    return now(page).locator(".track li")


def held(app, title, stage="separating", fraction=0.62, **data):
    """A new song held half-made at `stage`."""
    app.report = (stage, fraction)
    app.making.clear()
    return app.upload(title=title, **data)


def test_the_running_karaoke_shows_its_steps_how_far_and_for_how_long(serve, page):
    app = serve()
    held(app, "Harbour", artist="The Ferries")
    page.goto(app.url)
    expect(now(page).locator("h3")).to_have_text("Harbour")
    expect(steps_shown(page)).to_have_text(["Decoded", "Separating vocals 62 %", "Aligning words", "Rendering"])
    expect(steps_shown(page).nth(0)).to_have_css("color", "rgb(195, 232, 192)")
    expect(steps_shown(page).nth(1)).to_have_css("color", "rgb(255, 200, 64)")
    expect(now(page).get_by_role("progressbar")).to_have_attribute("aria-valuenow", "62")
    assert now(page).evaluate("e => e.style.getPropertyValue('--p')") == "62%"
    expect(now(page)).to_contain_text(re.compile(r"\d+ s elapsed"))
    app.report = ("separating", 0.8)
    expect(steps_shown(page).nth(1)).to_have_text("Separating vocals 80 %")


def test_a_step_that_cannot_be_measured_shows_no_percentage(serve, page):
    app = serve()
    held(app, "Harbour", stage="reviewing lyrics", fraction=None, llm_review="true")
    page.goto(app.url)
    expect(steps_shown(page)).to_have_text(["Decoded", "Vocals separated", "Reviewing lyrics", "Aligning words",
                                            "Reviewing timing", "Rendering"])
    expect(now(page).get_by_role("progressbar")).to_be_hidden()
    expect(now(page)).not_to_contain_text("%")


def test_waiting_karaoke_are_numbered_in_the_order_they_will_run(serve, page):
    app = serve()
    held(app, "Running")
    app.upload(title="Next")
    app.upload(title="Later")
    assert app.http.put(f"/jobs/{app.job}/timing", json=make_doc()).status_code == 202
    page.goto(app.url)
    waiting = page.locator("#waiting .entry")
    expect(waiting.locator("h3")).to_have_text(["song.mp3", "Next", "Later"])
    expect(waiting.first).to_contain_text("new video")
    expect(waiting.first.get_by_role("link", name="Download")).to_be_visible()  # the earlier video


def answer_next_dialog(page, accept):
    asked = []

    def handle(dialog):
        asked.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

    page.once("dialog", handle)
    return asked


def test_cancelling_asks_only_for_the_running_job(serve, page):
    app = serve()
    running = held(app, "Running")
    waiting = app.upload(title="Waiting")
    page.goto(app.url)
    page.locator("#waiting").get_by_role("button", name="Cancel").click()  # no dialog: playwright would dismiss it
    cancelled = page.locator("#ready .entry").filter(has_text="Waiting")
    expect(cancelled).to_contain_text("Cancelled")
    expect(cancelled.get_by_role("button", name="Delete", exact=True)).to_be_visible()
    assert app.http.get(f"/jobs/{waiting}").json()["status"] == "cancelled"

    asked = answer_next_dialog(page, False)
    now(page).get_by_role("button", name="Cancel").click()
    page.wait_for_timeout(300)
    assert "Running" in asked[0] and app.http.get(f"/jobs/{running}").json()["status"] == "running"
    answer_next_dialog(page, True)
    now(page).get_by_role("button", name="Cancel").click()
    expect(page.locator("#ready .entry").filter(has_text="Running")).to_contain_text("Cancelled")


def test_a_job_slow_to_stop_says_it_is_cancelling(serve, page):
    app = serve()
    held(app, "Running")
    page.route(re.compile(r"/jobs$"), lambda route: route.fulfill(
        json=[{**j, "cancelling": True} for j in route.fetch().json()]))
    page.goto(app.url)
    expect(now(page).get_by_role("button", name="Cancelling")).to_be_disabled()


def test_an_empty_list_invites_a_first_karaoke(serve, page):
    app = serve()
    assert app.http.delete(f"/jobs/{app.job}").status_code == 204
    page.goto(app.url)
    page.get_by_role("link", name="Make your first karaoke").click()
    expect(page).to_have_url(app.url + "/new")


# --------------------------------------------------------------- the access key


def test_the_access_key_is_typed_once(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    app = serve()
    page.goto(app.url + "/new")
    page.get_by_label("API key").fill("wrong")
    page.get_by_label("API key").press("Enter")
    expect(page.get_by_label("API key")).to_be_visible()
    page.get_by_label("API key").fill("s3cret")
    page.get_by_label("API key").press("Enter")
    expect(page.get_by_label("API key")).to_be_hidden()
    page.get_by_role("link", name="Back to list").click()
    expect(entries(page)).to_have_count(1)
    expect(page.get_by_label("API key")).to_be_hidden()
    href = page.get_by_role("link", name="Download").get_attribute("href")
    assert href.endswith("?key=s3cret")


def test_a_key_from_a_link_is_remembered(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    app = serve()
    page.goto(app.url + "/?key=s3cret")
    expect(entries(page)).to_have_count(1)
    page.goto(app.url)
    expect(entries(page)).to_have_count(1)


def test_an_entered_key_also_opens_plain_links(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    app = serve()
    page.goto(app.url + "/new")
    page.get_by_label("API key").fill("s3cret")
    page.get_by_label("API key").press("Enter")
    expect(page.get_by_label("API key")).to_be_hidden()
    assert page.goto(app.player).status == 200  # a bookmark, without ?key=
    # even once the browser has dropped what the pages stored
    page.goto(app.url + "/new")
    page.evaluate("localStorage.clear()")
    page.goto(app.url)
    expect(entries(page)).to_have_count(1)
    expect(page.get_by_label("API key")).to_be_hidden()


# --------------------------------------------------------------- the form


SONG = {"name": "new.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3fake"}


def png(tmp_path):
    from PIL import Image

    path = tmp_path / "beach.png"
    Image.new("RGB", (64, 36), (10, 90, 200)).save(path)
    return path


def test_video_options_are_folded_and_show_the_background_to_be_used(serve, page, tmp_path):
    app = serve()
    page.goto(app.url + "/new")
    image, resolution = page.locator("#bgimg"), page.get_by_text("720p")
    expect(resolution).to_be_hidden()
    page.get_by_text("Video options").click()
    expect(resolution).to_be_visible()
    thumbnail = page.locator("#backdrops img").first
    assert thumbnail.evaluate("i => i.decode().then(() => i.naturalWidth)") == 640
    expect(image).to_be_hidden()
    expect(page.get_by_role("radio", name="Night lights")).to_be_checked()
    reset = page.get_by_role("button", name="Use default")
    expect(reset).to_be_hidden()
    page.locator("input[name=background]").set_input_files(png(tmp_path))
    expect(page.locator("#bgname")).to_have_text("beach.png")
    assert image.evaluate("i => i.decode().then(() => i.naturalWidth)") == 64
    expect(page.get_by_role("radio", name="Night lights")).not_to_be_checked()
    reset.click()
    expect(image).to_be_hidden()
    expect(page.get_by_role("radio", name="Night lights")).to_be_checked()
    assert page.locator("input[name=background]").evaluate("i => i.files.length") == 0


def test_the_stock_background_can_be_chosen_and_is_used_as_it_is(serve, page, tmp_path, monkeypatch):
    for name, colour in (("brick-wall", (0, 0, 120)), ("stage-lights", (120, 0, 90))):
        Image.new("RGB", (32, 18), colour).save(tmp_path / f"{name}.jpg")
    monkeypatch.setattr(media, "STOCK_DIR", tmp_path)  # the real ones are not in the repository
    stock = tmp_path / "stage-lights.jpg"
    app = serve()
    held(app, "Running")
    page.goto(app.url + "/new")
    page.locator("input[name=audio]").set_input_files(SONG)
    page.locator("textarea[name=lyrics]").fill("some words")
    page.get_by_text("Video options").click()
    expect(page.locator("#backdrops img")).to_have_count(3)  # a picture of each
    for thumbnail in page.locator("#backdrops img").all():
        thumbnail.scroll_into_view_if_needed()
        assert thumbnail.evaluate("i => i.decode().then(() => i.naturalWidth)") > 0
    page.get_by_text("Stage lights", exact=True).click()
    expect(page.get_by_role("radio", name="Stage lights")).to_be_checked()
    page.get_by_role("button", name="Make karaoke").click()
    expect(page).to_have_url(app.url + "/")
    d = app.store.dir(app.http.get("/jobs").json()[0]["id"])
    assert (d / "background_stock.jpg").read_bytes() == stock.read_bytes()


def test_submitting_lands_on_the_list_with_the_song_in_the_queue(serve, page, tmp_path):
    app = serve()
    held(app, "Running")
    page.goto(app.url + "/new")
    page.locator("input[name=audio]").set_input_files(SONG)
    page.locator("textarea[name=lyrics]").fill("some words")
    page.locator("input[name=title]").fill("Mine")
    page.get_by_text("Louder").click()
    page.get_by_text("Video options").click()
    page.get_by_text("720p").click()
    page.locator("input[name=background]").set_input_files(png(tmp_path))
    page.get_by_role("button", name="Make karaoke").click()
    expect(page).to_have_url(app.url + "/")
    expect(page.locator("#waiting .entry h3")).to_have_text(["Mine"])
    made = app.http.get("/jobs").json()[0]
    assert (made["options"]["guide_vocal"], made["options"]["resolution"]) == (0.3, "720p")
    assert list(app.store.dir(made["id"]).glob("background_upload.png"))


@pytest.mark.parametrize("choice,model", [(None, "resurrection"), ("Alternative", "kim"), ("Fast", "htdemucs")])
def test_the_form_offers_three_models_with_high_quality_selected(serve, page, choice, model):
    app = serve()
    page.goto(app.url + "/new")
    group = page.get_by_role("group", name="Separation")
    expect(group.get_by_role("radio")).to_have_count(3)
    expect(group.get_by_role("radio", name="High quality")).to_be_checked()
    if choice:
        group.get_by_text(choice, exact=True).click()
    page.locator("input[name=audio]").set_input_files(SONG)
    page.locator("textarea[name=lyrics]").fill("some words")
    page.get_by_role("button", name="Make karaoke").click()
    expect(page).to_have_url(app.url + "/")
    assert app.http.get("/jobs").json()[0]["options"]["model"] == model


def test_a_refused_submit_says_why_and_keeps_what_was_typed(serve, page):
    app = serve()
    page.goto(app.url + "/new")
    page.locator("input[name=audio]").set_input_files(SONG)
    page.locator("textarea[name=lyrics]").fill("[Chorus]")
    page.locator("input[name=title]").fill("Mine")
    page.get_by_role("button", name="Make karaoke").click()
    expect(page.locator("#status")).to_contain_text("Error:")
    expect(page.locator("textarea[name=lyrics]")).to_have_value("[Chorus]")
    expect(page.locator("input[name=title]")).to_have_value("Mine")
    expect(page.get_by_role("button", name="Make karaoke")).to_be_enabled()


def test_a_song_can_be_dropped_on_the_form(serve, page):
    app = serve()
    page.goto(app.url + "/new")
    data = page.evaluate_handle("""() => { const d = new DataTransfer();
        d.items.add(new File(['ID3'], 'Band - Song.mp3', {type: 'audio/mpeg'})); return d; }""")
    page.locator("textarea[name=lyrics]").dispatch_event("drop", {"dataTransfer": data})
    expect(page.locator("#songname")).to_have_text("Band - Song.mp3")
    expect(page.locator("input[name=title]")).to_have_value("Song")  # the lyric finder ran


def test_the_form_is_reached_by_keyboard(serve, page):
    app = serve()
    page.goto(app.url + "/new")
    reached = set()
    for _ in range(20):
        page.keyboard.press("Tab")
        reached.add(page.evaluate("document.activeElement.name || document.activeElement.textContent.trim()"))
    assert {"Back to list", "Find lyrics", "lyrics", "audio", "title", "artist", "guide_vocal", "model", "llm_review",
            "Video options", "Make karaoke"} <= reached


def test_the_form_fits_a_desktop_screen(serve, browser):
    app = serve()
    context = browser.new_context(viewport={"width": 1280, "height": 720})
    page = context.new_page()
    page.goto(app.url + "/new")
    assert page.evaluate("document.documentElement.scrollHeight") <= 720
    lyrics, song = box(page.locator("textarea[name=lyrics]")), box(page.locator("#drop"))
    assert song["right"] <= lyrics["left"]
    context.close()


@pytest.mark.parametrize("path", ["/", "/new"])
def test_the_pages_fit_a_phone_in_one_column(serve, phone, path):
    app = serve()
    held(app, "A" * 120, artist="B" * 120)
    app.upload(title="C" * 120)
    phone.goto(app.url + path)
    if path == "/new":
        phone.get_by_text("Video options").tap()
        assert box(phone.locator("#drop"))["bottom"] <= box(phone.locator("textarea[name=lyrics]"))["top"]
    else:
        expect(now(phone)).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390


@pytest.mark.parametrize("path", ["/", "/new"])
def test_the_pages_ask_nothing_of_a_third_party(serve, page, path):
    app = serve()
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    page.goto(app.url + path)
    page.evaluate("document.fonts.ready.then(() => 0)")
    assert page.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
    assert all(url.startswith((app.url, "data:")) for url in asked), asked


# --------------------------------------------------------------- cancelling seen from the preview page


def test_the_preview_says_a_render_was_cancelled_and_offers_save_again(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.gate.clear()
    save_button(page).click()
    expect(status(page)).to_contain_text("Rendering")
    assert app.http.post(f"/jobs/{app.job}/cancel").status_code == 200
    expect(status(page)).to_contain_text("cancelled")
    expect(status(page)).not_to_contain_text("New video ready")
    expect(save_button(page)).to_be_enabled()


def test_a_cancel_that_lands_before_the_page_first_asks_about_the_render_is_still_told(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.gate.clear()

    def cancelled_at_once(route):
        if route.request.method != "PUT":
            return route.fallback()
        answer = route.fetch()
        assert app.http.post(f"/jobs/{app.job}/cancel").status_code == 200
        while app.http.get(f"/jobs/{app.job}").json()["status"] != "done":
            app.making.wait(0.01)
        route.fulfill(response=answer)

    page.route("**/timing*", cancelled_at_once)
    save_button(page).click()
    expect(status(page)).to_contain_text("cancelled")
    expect(save_button(page)).to_be_enabled()


def test_the_preview_says_a_render_that_ended_before_it_first_asked_was_cancelled(serve, page):
    app = serve()
    app.gate.clear()
    assert app.http.put(f"/jobs/{app.job}/timing", json=app.doc).status_code == 202
    looks = []

    def cancelled_after_the_look_that_starts_following(route):
        answer = route.fetch()
        looks.append(answer.json()["status"])
        if len(looks) == 2:  # the first only says whether the audio has to be rebuilt
            assert app.http.post(f"/jobs/{app.job}/cancel").status_code == 200
            while app.http.get(f"/jobs/{app.job}").json()["status"] != "done":
                app.making.wait(0.01)
        route.fulfill(response=answer)

    page.route(re.compile(rf"/jobs/{app.job}(\?[^/]*)?$"), cancelled_after_the_look_that_starts_following)
    page.goto(app.player)
    expect(page.locator("#preview-status")).to_contain_text("cancelled")


def test_the_preview_says_a_rebuild_was_cancelled(serve, page):
    app = serve()
    run_out_of_room(app.store)
    app.gate.clear()
    page.goto(app.player)
    info = page.locator("#info")
    expect(info).to_contain_text("Rebuilding")
    assert app.http.post(f"/jobs/{app.job}/cancel").status_code == 200
    expect(info).to_contain_text("cancelled")
    expect(page.get_by_role("button", name="Try again")).to_be_visible()


def test_the_preview_says_a_second_rebuild_was_cancelled(serve, page):
    app = serve()
    info = page.locator("#info")
    for cancelled in (False, True):
        run_out_of_room(app.store)
        app.gate.clear()
        page.goto(app.player)
        expect(info).to_contain_text("Rebuilding")
        if cancelled:
            assert app.http.post(f"/jobs/{app.job}/cancel").status_code == 200
            expect(info).to_contain_text("cancelled")
        else:
            app.gate.set()
            expect(page.get_by_role("button", name="Edit timing")).to_be_enabled()


def test_the_preview_says_cancelled_after_an_earlier_render_that_failed(serve, page):
    app = serve()
    app.render_error = "out of disk"
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    save_button(page).click()
    expect(status(page)).to_contain_text("out of disk")
    app.render_error = None
    app.gate.clear()
    save_button(page).click()
    expect(status(page)).to_contain_text("Rendering")
    assert app.http.post(f"/jobs/{app.job}/cancel").status_code == 200
    expect(status(page)).to_contain_text("cancelled")


def unsaved(page):
    """The changed words in the Unsaved changes list, with their times."""
    return page.get_by_role("list", name="Changed words").locator(".word")


def total(page):
    return page.locator("#total")


def test_the_unsaved_changes_are_counted_by_word_and_listed_with_old_and_new_times(serve, page):
    edit(page, serve())
    expect(total(page)).to_have_text("No unsaved changes")
    expect(unsaved(page)).to_have_count(0)
    nudge(page, "there", "Control+ArrowRight", 3)
    expect(total(page)).to_have_text("1 unsaved change")  # one word, however many nudges
    nudge(page, "friend", "Control+Shift+ArrowRight", 1)
    expect(total(page)).to_have_text("2 unsaved changes")
    expect(unsaved(page)).to_have_text(["there start 4.50 → 4.65 s", "friend end 5.90 → 5.95 s"])


def test_a_word_put_back_as_it_was_saved_leaves_the_list(serve, page):
    doc = make_doc()
    for w in doc["lines"][0]["words"]:
        w["checked"] = True  # pinned already: nudging it changes nothing but its times
    app = serve(doc)
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 2)
    press(page, "Control+ArrowLeft", 2)  # by hand, not by undo
    expect(total(page)).to_have_text("No unsaved changes")
    expect(unsaved(page)).to_have_count(0)
    expect(save_button(page)).to_be_disabled()
    assert not warns_before_leaving(page)
    nudge(page, "friend", "Control+Shift+ArrowRight", 1)
    press(page, "Control+Shift+ArrowLeft")
    expect(total(page)).to_have_text("No unsaved changes")
    nudge(page, "sing", "Control+ArrowRight", 1)
    press(page, "Control+ArrowLeft")
    expect(total(page)).to_have_text("No unsaved changes")
    press(page, "p")  # pinned, its times as saved
    expect(unsaved(page)).to_have_text(["sing 6.50 s, confirmed as right"])


def test_pushed_words_and_words_confirmed_as_right_are_counted(serve, page):
    edit(page, serve(flagged_doc()))
    word(page, "sing").click()
    mark_button(page).click()
    expect(unsaved(page)).to_have_text(["sing 6.50 s, confirmed as right"])
    word(page, "there").click()
    tap_at(page, 5.2)  # 5.1 s: pushes "my" to 5.22 s
    expect(total(page)).to_have_text("3 unsaved changes")
    expect(unsaved(page)).to_have_text(["there start 4.50 → 5.10 s", "my start 5.00 → 5.22 s",
                                        "sing 6.50 s, confirmed as right"])


def test_clicking_an_entry_selects_the_word_and_brings_it_into_view(serve, page):
    edit(page, serve(long_doc()))
    nudge(page, "word2", "Control+ArrowRight", 1)
    word(page, "word30").click()
    page.evaluate("document.getElementById('au').pause(); scrollTo(0, document.body.scrollHeight)")
    expect(word(page, "word2")).not_to_be_in_viewport()
    unsaved(page).click()
    expect(selected(page)).to_have_text("word2: 9.05 s")
    expect_in_view(page, "word2")


def test_changed_words_are_marked_in_the_lyrics_apart_from_flagged_ones(serve, page):
    edit(page, serve(flagged_doc()))
    nudge(page, "friend", "Control+ArrowRight", 1)
    expect(word(page, "friend")).not_to_have_css("box-shadow", "none")
    expect(word(page, "friend")).not_to_have_css("outline-style", "dashed")
    expect(word(page, "friend")).to_have_attribute("aria-description", "unsaved change")
    expect(word(page, "there")).to_have_css("box-shadow", "none")  # flagged, not changed
    press(page, "Control+z")
    expect(word(page, "friend")).to_have_css("box-shadow", "none")
    expect(word(page, "friend")).not_to_have_attribute("aria-description", re.compile("unsaved change"))


def test_a_save_empties_the_list_but_for_changes_made_while_it_was_on_its_way(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.gate.clear()
    save_button(page).click()
    expect(status(page)).to_contain_text("Rendering")
    expect(unsaved(page)).to_have_count(0)
    nudge(page, "friend", "Control+ArrowRight", 1)
    expect(unsaved(page)).to_have_text(["friend start 5.50 → 5.55 s"])
    app.gate.set()
    expect(status(page)).to_contain_text("New video ready")
    expect(unsaved(page)).to_have_text(["friend start 5.50 → 5.55 s"])


def test_a_failed_render_keeps_the_changes_listed_to_save_again(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    nudge(page, "friend", "Control+Shift+ArrowRight", 1)
    app.render_error = "ffmpeg fell over"
    save_button(page).click()
    expect(status(page)).to_contain_text("ffmpeg fell over")
    listed = ["there start 4.50 → 4.55 s", "friend end 5.90 → 5.95 s"]
    expect(unsaved(page)).to_have_text(listed)
    assert warns_before_leaving(page)
    save_button(page).click()  # and again
    expect(status(page)).to_contain_text("ffmpeg fell over")
    expect(unsaved(page)).to_have_text(listed)
    app.render_error = None
    save(page)
    expect(unsaved(page)).to_have_count(0)
    assert app.words()[0][1][0] == 4.55 and app.words()[0][3][1] == 5.95
    press(page, "Control+z")  # what was saved is off the undo history
    expect(unsaved(page)).to_have_count(0)


def discard_button(page):
    return page.get_by_role("button", name="Discard", exact=True)


def answer(page, accept):
    """Answer the page's next question."""
    page.once("dialog", lambda d: d.accept() if accept else d.dismiss())


def test_discard_asks_first_then_reverts_everything_and_empties_the_history(serve, page):
    edit(page, serve(flagged_doc()))
    expect(discard_button(page)).to_be_disabled()
    nudge(page, "friend", "Control+Shift+ArrowRight", 1)
    word(page, "there").click()
    tap_at(page, 5.2)
    answer(page, False)
    discard_button(page).click()
    expect(total(page)).to_have_text("3 unsaved changes")
    answer(page, True)
    discard_button(page).click()
    expect(total(page)).to_have_text("No unsaved changes")
    expect(word(page, "there")).to_have_attribute("title", "4.50s")
    expect(word(page, "my")).to_have_attribute("title", "5.00s")
    expect(word(page, "there")).to_have_css("outline-style", "dashed")
    expect(flags_left(page)).to_have_text("2 words left to check")
    expect(page.get_by_role("button", name="Undo")).to_be_disabled()
    expect(save_button(page)).to_be_disabled()
    expect(discard_button(page)).to_be_disabled()
    assert not warns_before_leaving(page)


def test_the_preview_shows_the_count_with_save_and_discard(serve, page):
    app = serve()
    edit(page, app)
    toggle = page.locator("#toggle")
    note = page.get_by_text("Lines appear and disappear as last saved.")
    toggle.click()
    expect(note).to_be_hidden()
    expect(save_button(page)).to_be_hidden()
    toggle.click()
    nudge(page, "there", "Control+ArrowRight", 1)
    toggle.click()  # no question asked, nothing lost
    expect(page.locator("#pending")).to_contain_text("1 unsaved change")
    expect(note).to_be_visible()
    answer(page, True)
    discard_button(page).click()
    expect(note).to_be_hidden()
    toggle.click()
    expect(selected(page)).to_have_text("there: 4.50 s")
    press(page, "Control+ArrowRight")
    toggle.click()
    app.gate.clear()
    save_button(page).click()
    expect(page.locator("#preview-status")).to_contain_text("Rendering")
    expect(note).to_be_hidden()
    app.gate.set()
    expect(page.locator("#preview-status")).to_contain_text("New video ready")
    assert app.words()[0][1][0] == 4.55


def test_on_a_phone_the_count_opens_the_list(serve, phone):
    edit(phone, serve(long_doc()))
    count = phone.get_by_role("button", name=re.compile("unsaved change"))
    word(phone, "word2").tap()
    button(phone, "Start later").tap()
    expect(count).to_have_text("1 unsaved change")
    expect(unsaved(phone)).to_have_count(0)  # closed
    expect(discard_button(phone)).to_be_hidden()
    count.tap()
    expect(count).to_have_attribute("aria-expanded", "true")
    expect(unsaved(phone)).to_have_text(["word2 start 9.00 → 9.05 s"])
    expect(discard_button(phone)).to_be_visible()
    phone.evaluate("document.getElementById('au').pause(); scrollTo(0, document.body.scrollHeight)")
    unsaved(phone).tap()
    expect(count).to_have_attribute("aria-expanded", "false")
    expect(word(phone, "word2")).to_be_in_viewport()
    expect(word(phone, "word2")).to_have_attribute("aria-pressed", "true")


def test_discard_after_a_failed_render_goes_back_to_the_times_from_before_the_save(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.render_error = "ffmpeg fell over"
    save_button(page).click()
    expect(status(page)).to_contain_text("ffmpeg fell over")
    answer(page, True)
    discard_button(page).click()
    expect(unsaved(page)).to_have_count(0)
    expect(selected(page)).to_have_text("there: 4.50 s")
    expect(status(page)).to_contain_text("Save to make the video from these times.")
    app.render_error = None
    save(page)  # the failed save had stored the discarded time: this puts the earlier one back
    assert app.words()[0][1][0] == 4.5


def drag(page, edge, seconds):
    """Drag the "start" or "end" edge of the selected word on the timeline by about that much of the song."""
    block = box(page.locator("#block"))
    length = float(page.locator("#end").inner_text()) - float(page.locator("#start").inner_text())
    handle = box(page.locator(f"#edge-{edge}"))
    x, y = handle["x"] + handle["width"] / 2, handle["y"] + handle["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + seconds * block["width"] / length, y, steps=4)
    page.mouse.up()


def times(page):
    """The selected word's start and end as the timeline writes them."""
    return page.locator("#start").inner_text(), page.locator("#end").inner_text()


def test_dragging_the_left_edge_sets_the_start_and_the_right_edge_the_end(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()  # 4.5 to 4.9 s
    assert times(page) == ("4.50", "4.90")
    drag(page, "start", -0.2)
    drag(page, "end", 0.05)
    assert times(page) == ("4.30", "4.95")
    save(page)
    assert app.words()[0][1] == (4.3, 4.95)


def test_a_dragged_edge_stops_at_the_neighbouring_words_without_pushing_them(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()  # between "hello" at 4.0 s and "my" at 5.0 s
    drag(page, "start", -1.5)
    expect(page.locator("#start")).to_have_text("4.12")
    drag(page, "start", 1.5)
    expect(page.locator("#start")).to_have_text("4.88")
    drag(page, "end", 1.5)
    expect(page.locator("#end")).to_have_text("5.00")
    drag(page, "end", -1.5)
    expect(page.locator("#end")).to_have_text("5.00")
    save(page)
    assert starts(app)[:3] == [4.0, 4.88, 5.0]


def test_a_whole_drag_is_one_undo_step_checks_the_word_and_replays_the_line(serve, page):
    edit(page, serve(flagged_doc()))
    press(page, "Enter")  # the first flagged word, "there"
    stop_at(page, 16.0)
    drag(page, "start", -0.2)
    expect_playing_from(page, 3.0)
    expect(word(page, "there")).to_have_css("outline-style", "none")
    page.get_by_role("button", name="Undo").click()
    assert times(page) == ("4.50", "4.90")
    expect(word(page, "there")).to_have_css("outline-style", "dashed")
    expect(page.get_by_role("button", name="Undo")).to_be_disabled()


def test_a_click_on_an_edge_changes_nothing(serve, page):
    edit(page, serve(flagged_doc()))
    press(page, "Enter")
    drag(page, "end", 0)
    expect(word(page, "there")).to_have_css("outline-style", "dashed")
    expect(page.get_by_role("button", name="Undo")).to_be_disabled()


def test_the_step_buttons_and_the_arrows_move_by_50_ms_and_by_10_with_alt(serve, page):
    edit(page, serve())
    word(page, "there").click()  # 4.5 to 4.9 s
    for name, modifiers, expected in (("Start later", [], ("4.55", "4.90")),
                                      ("Start later", ["Alt"], ("4.56", "4.90")),
                                      ("Start earlier", [], ("4.51", "4.90")),
                                      ("End later", [], ("4.51", "4.95")),
                                      ("End earlier", ["Alt"], ("4.51", "4.94"))):
        button(page, name).click(modifiers=modifiers)
        assert times(page) == expected, name
    for key, expected in (("Alt+ArrowLeft", ("4.50", "4.94")), ("Control+Shift+Alt+ArrowRight", ("4.50", "4.95")),
                          ("Control+Shift+Alt+ArrowLeft", ("4.50", "4.94")), ("Alt+Shift+ArrowRight", ("4.51", "4.94"))):
        press(page, key)
        assert times(page) == expected, key


def test_alt_with_left_or_right_is_kept_from_the_browser_only_while_editing(serve, page):
    page.goto(serve().player)
    expect(page.get_by_role("button", name="Edit timing")).to_be_enabled()
    page.evaluate("addEventListener('keydown', e => window.stopped = e.defaultPrevented, true)")
    press(page, "Alt+ArrowLeft")
    assert not page.evaluate("stopped")
    page.get_by_role("button", name="Edit timing").click()
    for key in ("Alt+ArrowLeft", "Alt+ArrowRight"):
        press(page, key)  # with no word selected, too
        assert page.evaluate("stopped"), key
    for focus in (correction(page), page.locator("#au")):
        focus.focus()
        press(page, "Alt+ArrowLeft")
        assert page.evaluate("stopped")
    button(page, "?").click()
    press(page, "Alt+ArrowLeft")
    assert page.evaluate("stopped")


def test_the_timeline_shows_the_neighbours_and_zooms_from_30_seconds_to_1(serve, page):
    edit(page, serve())
    word(page, "there").click()
    blocks = page.locator("#track .block")
    zoom = page.locator("#zoom")
    expect(zoom).to_have_text("4 s")
    expect(blocks.filter(has_text="hello")).to_be_visible()
    button(page, "Zoom out").click()
    expect(zoom).to_have_text("8 s")
    expect(blocks.filter(has_text="sing")).to_be_visible()
    wide = box(page.locator("#block"))["width"]
    button(page, "Zoom out").click(click_count=2)
    expect(zoom).to_have_text("30 s")
    expect(button(page, "Zoom out")).to_be_disabled()
    expect(blocks.filter(has_text="ends")).to_have_count(1)
    button(page, "Zoom in").click(click_count=5)
    expect(zoom).to_have_text("1 s")
    expect(button(page, "Zoom in")).to_be_disabled()
    assert box(page.locator("#block"))["width"] == pytest.approx(8 * wide, rel=0.02)
    expect(blocks.filter(has_text="sing")).to_have_count(0)
    blocks.filter(has_text="my").click()  # a neighbour is selected by clicking it
    expect(selected(page)).to_have_text("my: 5.00 s")


def test_a_playhead_moves_across_the_timeline(serve, page):
    edit(page, serve())
    word(page, "there").click()
    seek(page, 4.0)
    playhead = page.locator("#playhead")
    expect(playhead).to_be_visible()
    before = box(playhead)["left"]
    seek(page, 5.0)
    page.wait_for_function("x => document.getElementById('playhead').getBoundingClientRect().left > x",
                           arg=before + 50)
    seek(page, 12.0)
    expect(playhead).to_be_hidden()


def test_the_timeline_lies_above_the_lyrics_and_stays_there(serve, page):
    edit(page, serve(long_doc()))
    timeline, lyrics = box(page.locator("#timeline")), box(page.locator("#lines"))
    assert timeline["bottom"] <= lyrics["top"] + 1 and timeline["width"] == pytest.approx(lyrics["width"])
    assert box(page.locator("#track"))["width"] >= 700  # wide enough to drag precisely
    page.evaluate("scrollTo(0, document.body.scrollHeight)")
    assert box(page.locator("#timeline"))["top"] >= 0
    seek(page, 25.5)  # the line being sung is brought out from under it
    page.wait_for_function("""() => {
        const b = [...document.querySelectorAll('#lines button')].find(b => b.textContent === 'word10');
        const r = b.getBoundingClientRect();
        return r.top >= document.getElementById('timeline').getBoundingClientRect().bottom
            && r.bottom <= document.getElementById('au').getBoundingClientRect().top;
    }""")


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)], ids=["upright", "small", "sideways"])
def test_a_finger_drags_an_edge_on_a_phone_without_scrolling_the_page(serve, phone, size):
    app = serve(long_doc())
    phone.set_viewport_size({"width": size[0], "height": size[1]})
    edit(phone, app)
    word(phone, "word2").tap()  # 9 to 9.4 s
    assert box(page_timeline := phone.locator("#timeline"))["bottom"] <= box(word(phone, "word2"))["top"]
    for name in ("Start earlier", "Start later", "End earlier", "End later", "Zoom out", "Zoom in"):
        b = box(button(phone, name))
        assert b["height"] >= 44 and b["width"] >= 44 and b["right"] <= size[0], name
    assert phone.evaluate("document.documentElement.scrollWidth") <= size[0]
    per_second = box(phone.locator("#block"))["width"] / 0.4
    handle = box(phone.locator("#edge-end"))
    x, y = handle["x"] + handle["width"] / 2, handle["y"] + handle["height"] / 2
    scrolled = phone.evaluate("scrollY")
    touch = phone.context.new_cdp_session(phone)  # a real finger: it would scroll the page if the page let it

    def finger(kind, *points):
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y} for x, y in points]})

    finger("touchStart", (x, y))
    for i in range(1, 6):  # not quite level, as a finger goes
        finger("touchMove", (x + i * per_second / 10, y - i * 12))
    finger("touchEnd")
    expect(phone.locator("#end")).to_have_text("9.90")
    assert phone.evaluate("scrollY") == scrolled
    assert box(page_timeline)["top"] >= 0


def test_an_edge_dragged_on_the_timeline_is_an_unsaved_change(serve, page):
    edit(page, serve())
    word(page, "friend").click()
    drag(page, "end", 0.3)  # from 5.90 s
    expect(unsaved(page)).to_have_text([re.compile(r"^friend end 5\.90 → 6\.\d\d s$")])
    page.keyboard.press("Control+z")
    expect(total(page)).to_have_text("No unsaved changes")


def wave_app(serve):
    """A karaoke whose vocals are heard from 4 to 4.5 s only: just before "there", which starts at 4.5."""
    app = serve()
    t = np.arange(int(app.doc["duration"] * 8000)) / 8000
    loud = np.where((t >= 4) & (t < 4.5), 0.5, 0).astype("float32")
    sf.write(app.store.dir(app.job) / "vocals.wav", loud, 8000)
    return app


def painted(page):
    """Where on the page the sound wave has something drawn, from its leftmost to its rightmost."""
    return page.locator("#wave").evaluate("""c => {
        const {data, width, height} = c.getContext('2d').getImageData(0, 0, c.width, c.height);
        const columns = [...Array(width).keys()].filter(x =>
            [...Array(height).keys()].some(y => data[4 * (y * width + x) + 3]));
        const r = c.getBoundingClientRect(), px = r.width / width;
        return columns.length ? [r.left + columns[0] * px, r.left + (columns.at(-1) + 1) * px] : null;
    }""")


def expect_wave_before_there(page):
    """The loud half second ends where "there" starts, and is 1.25 times as long as the word."""
    page.wait_for_function("""() => {
        const c = document.getElementById('wave');
        return c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(v => v);
    }""")
    left, right = painted(page)
    block = box(page.locator("#block"))
    assert right == pytest.approx(block["left"], abs=3)
    assert right - left == pytest.approx(1.25 * block["width"], abs=4)


def requested(page):
    """The names of what the page asks the server for from now on."""
    names = []
    page.on("request", lambda r: names.append(r.url.split("?")[0].split("/")[-1]))
    return names


def test_the_timeline_draws_the_sound_wave_of_the_vocals(serve, page):
    app = wave_app(serve)
    names = requested(page)
    page.goto(app.player + "#edit")  # straight to the editor: the sing-along player would fetch the vocals
    word(page, "there").click()
    expect_wave_before_there(page)
    button(page, "Zoom in").click()
    expect_wave_before_there(page)
    assert names.count("wave") == 1
    assert "vocals.wav" not in names


def test_the_sound_wave_can_be_hidden_and_the_browser_remembers(serve, page):
    app = wave_app(serve)
    edit(page, app)
    word(page, "there").click()
    switch = button(page, "Sound wave")
    expect(switch).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#wave")).to_be_visible()
    switch.click()
    expect(switch).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#wave")).to_be_hidden()

    names = requested(page)
    edit(page, app)
    word(page, "there").click()
    expect(switch).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#wave")).to_be_hidden()
    assert "wave" not in names  # not fetched while hidden
    switch.click()
    expect(page.locator("#wave")).to_be_visible()
    expect_wave_before_there(page)


def test_the_timeline_works_without_the_sound_wave(serve, page):
    app = wave_app(serve)
    page.route("**/wave*", lambda route: route.fulfill(status=404, json={"detail": "the vocals are not there"}))
    edit(page, app)
    word(page, "there").click()
    switch = button(page, "Sound wave")
    expect(switch).to_be_disabled()
    expect(switch).to_have_attribute("title", "No sound wave: the vocals are not there")
    drag(page, "start", -0.2)
    assert times(page) == ("4.30", "4.90")
    save(page)
    assert app.words()[0][1][0] == 4.3


def revert(page, entry):
    """The button that reverts the entry of the unsaved changes called `entry`."""
    return page.get_by_role("button", name=f"Revert {entry}", exact=True)


def test_one_change_can_be_reverted_keeping_the_others_and_the_revert_undone(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 3)
    nudge(page, "friend", "Control+Shift+ArrowRight", 1)
    revert(page, "there").click()
    expect(unsaved(page)).to_have_text(["friend end 5.90 → 5.95 s"])
    expect(word(page, "there")).to_have_attribute("title", "4.50s")
    press(page, "Control+z")
    expect(unsaved(page)).to_have_text(["there start 4.50 → 4.65 s", "friend end 5.90 → 5.95 s"])
    press(page, "Control+z")  # still one action at a time: the end, not the nudges before it
    expect(unsaved(page)).to_have_text(["there start 4.50 → 4.65 s"])
    nudge(page, "friend", "Control+Shift+ArrowRight", 1)
    revert(page, "there").click()
    save(page)
    assert app.words()[0][1:] == [(4.5, 4.9), (5.0, 5.4), (5.5, 5.95)]


def entries_listed(page):
    return page.get_by_role("list", name="Changed words").get_by_role("listitem")


def test_a_tap_and_the_words_it_pushed_are_one_entry_that_reverts_together(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "hello", "Control+ArrowRight", 1)
    word(page, "there").click()
    tap_at(page, 6.7)  # pushes "my", "friend", "sing" and "along"
    expect(entries_listed(page)).to_have_count(2)
    expect(entries_listed(page).nth(1)).to_contain_text("there, +4 pushed")
    expect(entries_listed(page).nth(1).locator(".word")).to_have_count(5)
    revert(page, "there, +4 pushed").click()
    expect(unsaved(page)).to_have_text(["hello start 4.00 → 4.05 s"])
    expect(flags_left(page)).to_have_text("Nothing left to check")
    press(page, "Control+z")  # the whole revert at once
    expect(total(page)).to_have_text("6 unsaved changes")
    revert(page, "there, +4 pushed").click()
    save(page)
    assert starts(app)[:8] == [4.05, 4.5, 5.0, 5.5, 6.5, 7.0, 7.5, 8.0]
    assert [w["flags"] for w in stored(app)] == [[]] * 15


def test_an_entry_names_the_words_that_must_revert_with_it_before_the_click(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "friend", "Control+ArrowRight", 10)  # 5.5 to 6.0 s
    nudge(page, "my", "Control+ArrowRight", 14)      # 5.0 to 5.7 s, past where "friend" was
    nudge(page, "there", "Control+ArrowRight", 18)   # 4.5 to 5.4 s, past where "my" was
    expect(entries_listed(page)).to_have_text([re.compile("^there"), re.compile("^my"), re.compile("^friend")])
    there, my, friend = entries_listed(page).all()
    expect(there).not_to_contain_text("Also reverts")  # nothing is in the way of its going back
    expect(my).to_contain_text("Also reverts there")
    expect(friend).to_contain_text("Also reverts there, my")
    expect(revert(page, "friend")).to_have_accessible_description("Also reverts there, my")
    revert(page, "my").click()
    expect(unsaved(page)).to_have_text(["friend start 5.50 → 6.00 s"])
    press(page, "Control+z")
    revert(page, "friend").click()
    expect(total(page)).to_have_text("No unsaved changes")
    press(page, "Control+z")
    expect(total(page)).to_have_text("3 unsaved changes")
    revert(page, "my").click()
    save(page)
    assert starts(app)[1:4] == [4.5, 5.0, 6.0]


def test_words_put_back_are_no_longer_one_entry_with_those_changed_along_with_them(serve, page):
    edit(page, serve())
    word(page, "there").click()
    press(page, "Shift+ArrowRight")
    press(page, "Shift+ArrowLeft")
    nudge(page, "there", "Control+ArrowRight", 1)
    nudge(page, "friend", "Control+ArrowRight", 1)
    expect(entries_listed(page)).to_have_count(2)  # the line moves, there and back, left nothing
    expect(revert(page, "there")).to_be_visible()


def test_an_entry_stays_whole_when_the_render_of_its_save_fails(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    tap_at(page, 5.2)  # pushes "my"
    app.gate.clear()
    app.render_error = "ffmpeg fell over"
    save_button(page).click()
    expect(status(page)).to_contain_text("Rendering")
    nudge(page, "my", "Control+ArrowRight", 1)
    app.gate.set()
    expect(status(page)).to_contain_text("ffmpeg fell over")
    expect(entries_listed(page)).to_have_count(1)
    revert(page, "there, +1 more").click()
    expect(total(page)).to_have_text("No unsaved changes")
    expect(word(page, "there")).to_have_attribute("title", "4.50s")
    expect(word(page, "my")).to_have_attribute("title", "5.00s")


def test_on_a_phone_an_entry_can_be_reverted(serve, phone):
    edit(phone, serve())
    word(phone, "there").tap()
    button(phone, "Start later").tap()
    word(phone, "friend").tap()
    button(phone, "Start later").tap()
    phone.get_by_role("button", name=re.compile("unsaved change")).tap()
    target = box(revert(phone, "there"))
    assert target["height"] >= 44 and target["width"] >= 44
    revert(phone, "there").tap()
    expect(unsaved(phone)).to_have_text(["friend start 5.50 → 5.55 s"])


def test_a_failed_render_keeps_the_confirmation_of_a_long_word_listed(serve, page):
    app = serve(flagged_doc())
    edit(page, app)
    word(page, "sing").click()  # flagged for its length alone: nothing on the word says so
    mark_button(page).click()
    app.render_error = "ffmpeg fell over"
    listed = ["sing 6.50 s, confirmed as right"]
    for _ in range(2):  # the second save finds the word already off the server's review list
        save_button(page).click()
        expect(status(page)).to_contain_text("ffmpeg fell over")
        expect(unsaved(page)).to_have_text(listed)
    app.render_error = None
    save(page)
    assert stored(app)[4]["checked"] is True


def test_an_entry_names_the_word_whose_end_was_set_up_to_its_new_start(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "my", "Control+ArrowRight", 4)     # 5.0 to 5.2 s
    nudge(page, "there", "Control+Shift+ArrowRight", 10)    # ends at "my", past where "my" was
    there, my = entries_listed(page).all()
    expect(there).not_to_contain_text("Also reverts")
    expect(my).to_contain_text("Also reverts there")
    revert(page, "my").click()
    expect(total(page)).to_have_text("No unsaved changes")


def test_an_entry_names_the_word_that_a_restored_end_would_run_into(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+Shift+ArrowRight", 1)     # ends at 4.95 s, set by hand
    save(page)
    nudge(page, "there", "Control+Shift+ArrowLeft", 6)   # 4.65 s
    nudge(page, "my", "Control+ArrowLeft", 4)      # 4.8 s, before where "there" ended
    there, my = entries_listed(page).all()
    expect(there).to_contain_text("Also reverts my")
    expect(my).not_to_contain_text("Also reverts")
    revert(page, "there").click()
    expect(total(page)).to_have_text("No unsaved changes")


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)], ids=["upright", "small", "sideways"])
def test_on_a_phone_how_the_save_goes_is_said_next_to_the_save_button(serve, phone, size):
    phone.set_viewport_size({"width": size[0], "height": size[1]})
    app = serve(long_doc())
    edit(phone, app)
    word(phone, "word2").tap()
    button(phone, "Start later").tap()
    app.render_error = "ffmpeg fell over"
    button(phone, "Save").tap()
    expect(status(phone)).to_contain_text("ffmpeg fell over")
    said, saving = box(status(phone)), box(button(phone, "Save"))
    assert 0 <= said["top"] - saving["bottom"] <= 12
    assert 0 <= said["left"] and said["right"] <= size[0] and said["bottom"] <= box(phone.locator("#au"))["top"]
    phone.evaluate("document.getElementById('au').pause(); scrollTo(0, document.body.scrollHeight)")
    assert box(word(phone, "word39"))["bottom"] <= box(button(phone, "Start word now"))["top"]


def test_the_list_shows_how_much_of_the_storage_limit_is_used(serve, page):
    app = serve()
    app.store.max_bytes = 2.5e9
    with open(app.store.dir(app.job) / "karaoke.mp4", "wb") as f:
        f.truncate(1_200_000_000)  # sparse: the size without the disk space
    page.goto(app.url + "/list")
    expect(page.get_by_text("1.2 GB of 2.5 GB used")).to_be_visible()


# ------------------------------------------------- separating again
@pytest.fixture
def separator(monkeypatch):
    """A stand-in for the models and ffmpeg, for the action that goes through the real pipeline."""
    stub_the_rest(monkeypatch)
    stand_in = StandIn()
    monkeypatch.setattr(App, "separator", stand_in)
    yield stand_in
    stand_in.gate.set()


def test_the_list_separates_a_karaoke_again_with_the_model_chosen(separator, serve, page):
    app = serve()
    separator.gate.clear()
    page.goto(app.url + "/list")
    more(entries(page)).click()
    expect(entries(page).get_by_role("button", name="Fast (current)")).to_be_visible()
    entries(page).get_by_role("button", name="Alternative").click()
    now = page.locator("#now .entry")
    expect(now).to_contain_text("separating again")
    expect(now.locator(".track li")).to_have_text(["Decoded", "Separating vocals", "Rendering"])
    expect(now.get_by_role("button", name="Alternative")).to_have_count(0)  # not while it is running
    separator.gate.set()
    ready = page.locator("#ready .entry")
    expect(ready).to_be_visible(timeout=10000)
    expect(ready.get_by_role("button", name="Alternative (current)")).to_be_visible()
    expect(ready).to_contain_text("Separated with Kim Mel-Band RoFormer")  # it has no making record


@pytest.mark.parametrize("cleared", [False, True])
def test_a_preview_open_while_separating_again_plays_the_new_tracks_after(separator, serve, page, cleared):
    app = serve()
    if cleared:
        for name in ("instrumental.wav", "vocals.wav"):
            (app.store.dir(app.job) / name).unlink()
    separator.gate.clear()
    assert app.http.post(f"/jobs/{app.job}/separate", data={"model": "kim"}).status_code == 202
    asked = []
    page.on("request", lambda r: asked.append(r.url.split("/")[-1]))
    page.goto(app.player)
    if cleared:
        expect(page.locator("#info")).to_contain_text("Separating the song again")
    else:
        page.wait_for_function("singPlayer.duration > 0")
        assert "instrumental.mp3?v=htdemucs" in asked
    with page.expect_request(re.compile(r"vocals\.mp3\?v=kim"), timeout=10000):
        separator.gate.set()
    page.wait_for_function("singPlayer.duration > 0")
    assert "instrumental.mp3?v=kim" in asked
    audio = page.locator("#au")
    page.get_by_role("button", name="Edit timing").click()
    expect(audio).to_have_attribute("src", re.compile(r"mix\.wav\?v=kim"))


def test_the_sound_wave_is_read_again_after_separating_again(separator, serve, page):
    app = serve()
    separator.gate.clear()
    assert app.http.post(f"/jobs/{app.job}/separate", data={"model": "kim"}).status_code == 202
    names = requested(page)
    page.goto(app.player)
    with page.expect_response("**/wave*"):
        page.get_by_role("button", name="Edit timing").click()
    with page.expect_response("**/wave*", timeout=10000):
        separator.gate.set()
    assert names.count("wave") == 2


# pinned words: those a person has set or confirmed as right


def pins(app):
    return [w["text"] for w in stored(app) if w.get("checked")]


def test_moving_a_word_to_look_at_it_does_not_pin_it(serve, page):
    app = serve(flagged_doc())
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)  # flagged, and retimed now
    expect(word(page, "there")).not_to_have_class(re.compile(r"\bf\b"))
    assert not marked_pinned(word(page, "there"))
    nudge(page, "my", "Control+Shift+ArrowRight", 1)
    word(page, "along").click()
    press(page, "Shift+ArrowRight")
    save(page)
    assert pins(app) == []
    assert [e["text"] for e in stored(app)[:1]] == ["hello"]
    expect(word(page, "there")).not_to_have_class(re.compile(r"\bf\b"))  # off the saved list too


def test_p_pins_the_selected_word_and_unpins_it(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "my", "Control+ArrowRight", 1)
    press(page, "p")
    assert marked_pinned(word(page, "my"))
    press(page, "p")
    assert not marked_pinned(word(page, "my"))
    press(page, "P")
    nudge(page, "my", "Control+ArrowRight", 1)  # a pinned word stays pinned as it is fine-tuned
    save(page)
    assert pins(app) == ["my"]


def test_a_line_move_keeps_every_pin_as_it_was(serve, page):
    doc = make_doc()
    for w in doc["lines"][1]["words"][1:3]:  # "along", "with"
        w["flags"] = ["low_confidence"]
    doc["review"] = review_list(doc["lines"])
    app = serve(doc)
    edit(page, app)
    word(page, "with").click()
    button(page, "Line later").click()
    save(page)
    assert pins(app) == []
    assert [w["flags"] for w in stored(app)[4:8]] == [[], ["low_confidence"], ["low_confidence"], []]

    word(page, "hello").click()
    press(page, "p")
    press(page, "Shift+ArrowRight")
    save(page)
    assert pins(app) == ["hello"]


def marked_pinned(element):
    """Whether the pin's dot is drawn on a word, in the lyrics or on the timeline."""
    return element.evaluate("e => getComputedStyle(e, '::before').backgroundColor") == "rgb(125, 255, 176)"


def test_pinned_words_are_marked_in_the_lyrics_and_on_the_timeline(serve, page):
    doc = flagged_doc()
    doc["lines"][0]["words"][0]["checked"] = True  # "hello", checked before pins were shown
    edit(page, serve(doc))
    expect(word(page, "hello")).to_have_attribute("aria-description", "pinned")
    assert marked_pinned(word(page, "hello"))
    assert not marked_pinned(word(page, "there"))  # flagged
    assert not marked_pinned(word(page, "my"))

    nudge(page, "my", "Control+ArrowRight")
    press(page, "p")
    expect(word(page, "my")).to_have_attribute("aria-description", "pinned, unsaved change")
    assert marked_pinned(word(page, "my")) and marked_pinned(page.locator("#block"))
    others = page.locator("#others .block")
    assert marked_pinned(others.filter(has_text="hello"))
    assert not marked_pinned(others.filter(has_text="there"))
    word(page, "there").click()
    assert not marked_pinned(page.locator("#block"))


def test_the_view_stays_on_the_word_when_it_is_nudged_twice_before_the_replay_starts(serve, page):
    edit(page, serve())
    word(page, "my").click()
    # both in one task: the second finds the replay of the first asked for, and not yet started
    page.evaluate("""() => {
        for (let i = 0; i < 2; i++) document.body.dispatchEvent(
            new KeyboardEvent('keydown', {key: 'ArrowRight', ctrlKey: true, bubbles: true}));
    }""")
    before = box(page.locator("#others .block").filter(has_text="hello"))
    page.wait_for_function("document.querySelector('audio').currentTime > 3.2")
    assert box(page.locator("#others .block").filter(has_text="hello")) == before


def checked_doc():
    """make_doc with "there" checked and saved, as any retimed word is."""
    doc = make_doc()
    doc["lines"][0]["words"][1]["checked"] = True
    return doc


def test_unpinning_a_word_is_an_unsaved_change_that_can_be_reverted_and_saved(serve, page):
    app = serve(checked_doc())
    edit(page, app)
    word(page, "there").click()
    button(page, "Unpin").click()
    assert not marked_pinned(word(page, "there"))
    expect(word(page, "there")).not_to_have_class(re.compile(r"\bf\b"))  # it was never flagged
    expect(total(page)).to_have_text("1 unsaved change")
    expect(unsaved(page)).to_have_text(["there 4.50 s, unpinned"])
    assert warns_before_leaving(page)
    expect(button(page, "Pin")).to_be_enabled()

    revert(page, "there").click()
    assert marked_pinned(word(page, "there"))
    expect(total(page)).to_have_text("No unsaved changes")

    button(page, "Unpin").click()
    save(page)
    assert pins(app) == []
    expect(total(page)).to_have_text("No unsaved changes")
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    assert not marked_pinned(word(page, "there"))


def test_a_pinned_word_that_is_pushed_loses_its_pin(serve, page):
    app = serve(checked_doc())
    edit(page, app)
    word(page, "hello").click()
    tap_at(page, 5.2)  # 5.1 s: past "there"
    assert not marked_pinned(word(page, "there"))
    save(page)
    assert pins(app) == ["hello"]


def short_long_doc():
    """long_doc, ending just after its last word."""
    return long_doc() | {"duration": 84.0}


def x_of(page, t):
    """Where across the page the moment `t` of make_doc's song is on the timeline, told from the block of "hello"."""
    hello = box(page.locator("#track .block, #block").filter(has_text="hello"))  # 4.0 to 4.4 s
    return hello["left"] + (t - 4) * hello["width"] / 0.4


def track_y(page):
    track = box(page.locator("#track"))
    return track["top"] + track["height"] / 2


def in_track(page, text):
    """Whether the block of the word `text` is within what the timeline shows."""
    return page.evaluate("""text => {
        const track = document.getElementById('track').getBoundingClientRect();
        return [...document.querySelectorAll('#track .block, #block:not([hidden])')].some(b => {
            const r = b.getBoundingClientRect();
            return b.textContent === text && r.right > track.left && r.left < track.right;
        });
    }""", text)


def expect_in_track(page, text, shown=True):
    for _ in range(100):
        if in_track(page, text) == shown:
            return
        page.wait_for_timeout(50)
    assert in_track(page, text) == shown


def playback(page):
    return page.evaluate("[document.getElementById('au').currentTime, document.getElementById('au').paused]")


def wheel(page, dx, dy, ctrl=False):
    """Turn the mouse wheel over the middle of the timeline."""
    track = box(page.locator("#track"))
    page.mouse.move(track["left"] + track["width"] / 2, track_y(page))
    if ctrl:
        page.keyboard.down("Control")
    page.mouse.wheel(dx, dy)
    if ctrl:
        page.keyboard.up("Control")


def test_the_wave_and_the_word_blocks_show_before_any_word_is_selected(serve, page):
    edit(page, wave_app(serve))
    button(page, "Zoom out").click()
    expect(page.locator("#track .block").filter(has_text="hello")).to_be_visible()
    expect(page.locator("#playhead")).to_be_visible()
    page.wait_for_function("""() => { const c = document.getElementById('wave');
        return c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(v => v); }""")
    expect(button(page, "Start later")).to_be_disabled()  # the start and end controls still need a word


@pytest.mark.parametrize("axis", ["down", "across"])
def test_the_wheel_scrolls_through_the_whole_song_without_moving_playback(serve, page, axis):
    edit(page, serve(short_long_doc()))
    turn = (lambda by: wheel(page, 0, by)) if axis == "down" else (lambda by: wheel(page, by, 0))
    expect_in_track(page, "word39", shown=False)
    turn(100000)
    expect_in_track(page, "word39")
    turn(-100000)
    expect_in_track(page, "word39", shown=False)
    turn(box(page.locator("#track"))["width"])  # as far as the track is wide: one screenful
    expect_in_track(page, "word0")
    assert playback(page) == [0, True]
    assert page.evaluate("scrollY") == 0


def test_dragging_the_background_scrolls_and_does_not_play(serve, page):
    edit(page, serve())
    button(page, "Zoom out").click()  # 8 s: "hello" is in view
    before = x_of(page, 4.0)
    page.mouse.move(before - 30, track_y(page))
    page.mouse.down()
    page.mouse.move(before - 130, track_y(page), steps=5)
    page.mouse.up()
    assert x_of(page, 4.0) == pytest.approx(before - 100, abs=2)
    assert playback(page) == [0, True]
    expect(selected(page)).to_have_text("Select a word to fix its timing.")


def test_a_press_that_does_not_move_plays_from_that_moment_and_selects_a_block(serve, page):
    edit(page, serve())
    button(page, "Zoom out").click(click_count=2)  # 16 s: the first two lines are in view
    expect(page.locator("#track .block").filter(has_text="hello")).to_be_visible()
    before = x_of(page, 4.0)
    play(page)
    page.mouse.click(x_of(page, 6.0), track_y(page))  # between "friend" and "sing"
    expect_playing_from(page, 6.0)
    expect(selected(page)).to_have_text("Select a word to fix its timing.")
    page.mouse.click(x_of(page, 7.2), track_y(page))  # on "along", 7.0 to 7.4 s
    expect(selected(page)).to_have_text("along: 7.00 s")
    expect_playing_from(page, 7.2)
    assert x_of(page, 4.0) == pytest.approx(before, abs=2)  # the view does not jump to the word
    page.mouse.click(x_of(page, 7.3), track_y(page))  # on the selected block too
    expect_playing_from(page, 7.3)
    expect(button(page, "Undo")).to_be_disabled()


def test_a_press_leaves_a_paused_song_paused_at_that_moment(serve, page):
    edit(page, serve())
    button(page, "Zoom out").click(click_count=2)
    page.wait_for_function("document.querySelector('#au').readyState > 0")
    page.mouse.click(x_of(page, 7.2), track_y(page))  # on "along"
    expect(selected(page)).to_have_text("along: 7.00 s")
    page.wait_for_timeout(300)
    at, paused = playback(page)
    assert at == pytest.approx(7.2, abs=0.1) and paused


def test_ctrl_and_the_wheel_zoom_keeping_the_moment_under_the_pointer(serve, page):
    edit(page, serve())
    button(page, "Zoom out").click()
    x, y = x_of(page, 4.0), track_y(page)
    page.mouse.move(x, y)
    page.keyboard.down("Control")
    for zoom in ("4 s", "2 s"):
        page.mouse.wheel(0, -100)
        expect(page.locator("#zoom")).to_have_text(zoom)
        assert x_of(page, 4.0) == pytest.approx(x, abs=2)
    page.mouse.wheel(0, 100)
    expect(page.locator("#zoom")).to_have_text("4 s")
    for _ in range(10):  # a touchpad's pinch comes as many small turns
        page.mouse.wheel(0, -5)
    expect(page.locator("#zoom")).to_have_text("2 s")
    assert x_of(page, 4.0) == pytest.approx(x, abs=2)
    page.keyboard.up("Control")


def test_the_view_follows_the_playhead_until_scrolled_by_hand_and_again_after_the_next_play(serve, page):
    edit(page, serve(short_long_doc()))  # word N starts at 5 + 2N s
    play(page)
    seek(page, 31.2)
    expect_in_track(page, "word13")
    wheel(page, 0, 100000)
    expect_in_track(page, "word39")
    seek(page, 41.2)
    page.wait_for_timeout(300)
    assert in_track(page, "word39") and not in_track(page, "word18")
    page.evaluate("document.getElementById('au').pause()")
    play(page)
    expect_in_track(page, "word18")
    wheel(page, 0, 100000)
    expect_in_track(page, "word39")
    track = box(page.locator("#track"))
    page.mouse.click(track["left"] + 5, track_y(page))  # a click follows again
    seek(page, 51.2)
    expect_in_track(page, "word23")


def test_the_view_stays_on_a_word_being_retimed_as_its_line_is_replayed(serve, page):
    doc = make_doc()
    doc["lines"][0]["words"][0]["start"] = 1.0  # the line starts well before "friend"
    edit(page, serve(doc))
    word(page, "friend").click()
    button(page, "Zoom in").click(click_count=2)  # 1 s
    nudge_button = button(page, "Start later")
    nudge_button.click()
    expect_playing_from(page, 0.0)
    page.wait_for_timeout(300)
    assert in_track(page, "friend")


def test_selecting_a_word_in_the_lyrics_brings_it_into_view(serve, page):
    edit(page, serve(long_doc()))
    word(page, "word30").click()
    expect_in_track(page, "word30")
    wheel(page, 0, -100000)
    expect_in_track(page, "word30", shown=False)
    word(page, "word30").click()  # again
    expect_in_track(page, "word30")


def test_with_the_wave_hidden_the_timeline_still_scrolls_and_plays(serve, page):
    edit(page, serve())
    button(page, "Sound wave").click()
    button(page, "Zoom out").click(click_count=2)
    play(page)
    page.mouse.click(x_of(page, 6.0), track_y(page))
    expect_playing_from(page, 6.0)
    before = x_of(page, 4.0)
    wheel(page, 0, 100)
    assert x_of(page, 4.0) == pytest.approx(before - 100, abs=2)
    expect(page.locator("#wave")).to_be_hidden()


def fingers(page):
    """A way to put real fingers on the screen: a call takes the kind of event and where each finger is."""
    touch = page.context.new_cdp_session(page)

    def send(kind, *points):
        touch.send("Input.dispatchTouchEvent",
                   {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(points)]})

    return send


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)], ids=["upright", "small", "sideways"])
def test_on_a_phone_a_swipe_scrolls_a_pinch_zooms_and_a_tap_moves_the_playhead(serve, phone, size):
    phone.set_viewport_size({"width": size[0], "height": size[1]})
    edit(phone, serve())
    finger = fingers(phone)
    button(phone, "Zoom out").tap()  # to 4 s from a phone's 2
    button(phone, "Zoom out").tap()  # 8 s
    hello = phone.locator("#track .block").filter(has_text="hello")
    expect(hello).to_be_visible()
    before, y = x_of(phone, 4.0), track_y(phone)
    scrolled = phone.evaluate("scrollY")
    finger("touchStart", (before - 10, y))
    for i in range(1, 6):  # not quite level, as a finger goes
        finger("touchMove", (before - 10 - 8 * i, y - 6 * i))
    finger("touchEnd")
    after = x_of(phone, 4.0)
    assert after == pytest.approx(before - 40, abs=3)
    assert phone.evaluate("scrollY") == scrolled and playback(phone) == [0, True]

    # two fingers spreading about "hello" zoom in, and it stays between them
    finger("touchStart", (after - 20, y), (after + 20, y))
    for apart in (25, 30, 35):
        finger("touchMove", (after - apart, y), (after + apart, y))
    finger("touchEnd")
    expect(phone.locator("#zoom")).to_have_text("4 s")
    assert x_of(phone, 4.0) == pytest.approx(after, abs=3)
    assert phone.evaluate("visualViewport.scale") == 1 and playback(phone) == [0, True]
    finger("touchStart", (after - 40, y), (after + 40, y))
    finger("touchMove", (after - 20, y), (after + 20, y))
    finger("touchEnd")
    expect(phone.locator("#zoom")).to_have_text("8 s")

    phone.touchscreen.tap(x_of(phone, 5.2), y)  # on "my"
    expect(selected(phone)).to_have_text("my: 5.00 s")
    at, paused = playback(phone)
    assert at == pytest.approx(5.2, abs=0.1) and paused


def block_of(page, text):
    return page.locator("#track .block, #block:not([hidden])").filter(has_text=text)


def per_second(page):
    """How many px of the timeline a second of the song takes."""
    return box(page.locator("#track"))["width"] / float(page.locator("#zoom").inner_text().split()[0])


def hold_block(page, text, seconds):
    """Press on the block of the word `text` and drag it by that much of the song, without letting go.
    Returns where the pointer is."""
    block = box(block_of(page, text))
    x, y = block["left"] + block["width"] / 2, block["top"] + block["height"] / 2
    scale = per_second(page)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + seconds * scale, y, steps=8)
    return x + seconds * scale, y


def drag_block(page, text, seconds):
    hold_block(page, text, seconds)
    page.mouse.up()


def test_dragging_a_whole_block_sets_the_words_start_and_selects_it_without_pinning(serve, page):
    app = serve()
    edit(page, app)
    button(page, "Zoom out").click(click_count=2)  # 16 s: the first line is well within the view
    expect(block_of(page, "hello")).to_be_visible()
    before = x_of(page, 4.0)
    drag_block(page, "friend", 0.5)  # from 5.5 s, with room after it
    expect(selected(page)).to_have_text("friend: 6.00 s")
    expect(word(page, "friend")).to_have_attribute("aria-description", "unsaved change")
    assert x_of(page, 4.0) == pytest.approx(before, abs=2)  # the view stays where it is
    expect_playing_from(page, 3.0)  # the line, 1 s before it
    save(page)
    assert starts(app)[:4] == [4.0, 4.5, 5.0, 6.0]
    assert pins(app) == []


def test_a_dragged_block_pushes_the_words_in_its_way_as_one_undo_step(serve, page):
    app = serve()
    edit(page, app)
    button(page, "Zoom out").click(click_count=2)
    x, y = hold_block(page, "there", 1.5)  # from 4.5 s, past "my" at 5.0 s and "friend" at 5.5 s
    expect(selected(page)).to_have_text("there: 6.00 s")
    expect(word(page, "friend")).to_have_class(re.compile(r"\bf\b"))
    page.mouse.move(x - 1.4 * per_second(page), y, steps=4)  # back: "friend" is no longer in the way
    expect(selected(page)).to_have_text("there: 4.60 s")
    expect(word(page, "friend")).not_to_have_class(re.compile(r"\bf\b"))
    page.mouse.move(x - 2.5 * per_second(page), y, steps=4)  # and past "hello" at 4.0 s
    expect(selected(page)).to_have_text("there: 3.50 s")
    page.mouse.up()
    expect(total(page)).to_have_text("2 unsaved changes")
    button(page, "Undo").click()
    expect(total(page)).to_have_text("No unsaved changes")
    expect(button(page, "Undo")).to_be_disabled()

    drag_block(page, "there", 1.5)
    save(page)
    assert starts(app)[:5] == [4.0, 6.0, 6.4, 6.52, 6.64]  # pushed to where the dragged word ends
    assert pins(app) == []
    assert [w["flags"] for w in stored(app)[1:4]] == [[], ["pushed"], ["pushed"]]


def test_a_dragged_block_keeps_its_length(serve, page):
    app = serve()
    edit(page, app)
    button(page, "Zoom out").click(click_count=2)
    drag_block(page, "friend", 0.5)  # 5.5 to 5.9 s, with room after it
    assert times(page) == ("6.00", "6.40")
    save(page)
    assert app.words()[0][3] == (6.0, 6.4)


def test_a_dragged_block_holds_where_it_meets_a_neighbour_unless_alt_is_held(serve, page):
    edit(page, serve())
    word(page, "there").click()  # 4.5 to 4.9 s, and "my" from 5.0 s
    x, y = hold_block(page, "there", 0.13)  # 30 ms into "my"
    assert times(page) == ("4.60", "5.00")
    expect(total(page)).to_have_text("1 unsaved change")
    page.keyboard.down("Alt")
    page.mouse.move(x + 1, y)
    assert times(page)[0] != "4.60"
    page.keyboard.up("Alt")
    page.mouse.up()


def test_a_stretch_of_words_is_dragged_and_stretched_together(serve, page):
    app = serve()
    edit(page, app)
    button(page, "Zoom out").click(click_count=2)
    word(page, "my").click()  # 5.0 s
    word(page, "friend").click(modifiers=["Control"])  # 5.5 to 5.9 s
    expect(selected(page)).to_have_text("2 words: 5.00 to 5.90 s")
    frame = box(page.locator("#block"))
    x, y = frame["left"] + frame["width"] / 2, frame["top"] + frame["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + per_second(page), y, steps=8)
    page.mouse.up()
    expect(selected(page)).to_have_text("2 words: 6.00 to 6.90 s")
    handle = box(page.locator("#edge-end"))
    x, y = handle["x"] + handle["width"] / 2, handle["y"] + handle["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 0.45 * per_second(page), y, steps=4)  # half as long, from the same start
    page.mouse.up()
    expect(selected(page)).to_have_text("2 words: 6.00 to 6.45 s")
    save(page)
    assert app.words()[0][2:4] == [(6.0, 6.2), (6.25, 6.45)]


def test_double_click_plays_from_a_word(serve, page):
    edit(page, serve())
    page.evaluate("document.getElementById('au').pause()")
    word(page, "friend").dblclick()  # 5.5 s
    expect_playing_from(page, 5.5)


def test_the_view_scrolls_while_a_block_is_held_at_its_edge(serve, page):
    app = serve(short_long_doc())  # word N starts at 5 + 2N s
    edit(page, app)
    word(page, "word10").click()  # 25 s: 4 s are shown
    track = box(page.locator("#track"))
    x, y = hold_block(page, "word10", 0.1)
    page.mouse.move(track["right"] - 2, y, steps=4)
    # carried on well past what was shown, with the pointer held still
    page.wait_for_function("+document.getElementById('start').textContent > 33")
    page.mouse.move(track["left"] + 2, y, steps=4)
    page.wait_for_function("+document.getElementById('start').textContent < 20")
    page.mouse.up()
    start = float(page.locator("#start").inner_text())
    expect_in_track(page, "word10")
    save(page)
    assert starts(app)[10] == start


def test_move_here_puts_the_selected_word_at_the_playhead_playing_or_paused(serve, page):
    app = serve()
    edit(page, app)
    expect(button(page, "Move word here")).to_be_disabled()
    word(page, "there").click()  # at 4.5 s
    seek(page, 15.6)  # far past its neighbours, paused
    button(page, "Move word here").click()
    expect(selected(page)).to_have_text("there: 15.60 s")  # no reaction correction
    expect(word(page, "friend")).to_have_class(re.compile(r"\bf\b"))
    button(page, "Undo").click()
    expect(selected(page)).to_have_text("there: 4.50 s")
    expect(total(page)).to_have_text("No unsaved changes")
    expect(button(page, "Undo")).to_be_disabled()

    page.evaluate("document.getElementById('au').pause()")
    seek(page, 2.0)
    play(page)
    pressed_at = page.evaluate("document.getElementById('au').currentTime")
    button(page, "Move word here").click()
    moved = float(page.locator("#start").inner_text())
    assert pressed_at - 0.01 <= moved < pressed_at + 0.4
    save(page)
    assert starts(app)[1] == pytest.approx(moved, abs=0.005)  # as the page writes it, to 10 ms
    assert starts(app)[0] == pytest.approx(starts(app)[1] - 0.12)  # "hello", pushed back
    assert pins(app) == ["there"]
    assert stored(app)[0]["flags"] == ["pushed"]


def test_on_a_phone_a_finger_drags_a_block_and_move_here_is_under_the_thumb(serve, phone):
    app = serve()
    edit(phone, app)
    finger = fingers(phone)
    word(phone, "friend").tap()  # the timeline shows 2 s about it
    block = box(block_of(phone, "friend"))
    x, y, scale = block["left"] + block["width"] / 2, block["top"] + block["height"] / 2, per_second(phone)
    scrolled = phone.evaluate("scrollY")
    finger("touchStart", (x, y))
    for i in range(1, 6):
        finger("touchMove", (x + 0.1 * i * scale, y - 4 * i))
    finger("touchEnd")
    expect(selected(phone)).to_contain_text("6.00")
    assert phone.evaluate("scrollY") == scrolled
    expect_playing_from(phone, 3.0)  # the line's replay
    assert box(button(phone, "Move word here"))["top"] >= box(phone.locator("#actions"))["top"]
    phone.evaluate("document.getElementById('au').pause()")
    seek(phone, 6.2)
    phone.wait_for_timeout(500)  # Chromium makes no click of a tap that comes right after a drag
    button(phone, "Move word here").tap()
    expect(selected(phone)).to_contain_text("6.20")
