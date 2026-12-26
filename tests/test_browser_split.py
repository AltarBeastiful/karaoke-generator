"""Splitting the backing vocals in the sing-along player, in a real browser. The stand-in karaoke model finds the
1000 Hz tone of the vocals to be the lead, so the 1700 Hz one is left as the backing."""
import pytest
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    App, box, browser, button, page, phone, preview, serve,
)
from .test_browser_sing import BACKING as INSTRUMENT, VOICE as LEAD, heard, loaded, play, tone, with_tones

CHOIR = 1700


@pytest.fixture(autouse=True)
def splitter(monkeypatch):
    def split(song_wav, model, report=None):
        lead = tone(LEAD)
        return lead[:, None], lead[:, None], 8000

    monkeypatch.setattr(App, "separator", staticmethod(split))


def song(serve):
    return with_tones(serve(), vocals=tone(LEAD) + tone(CHOIR))


def slider(page, name):
    return page.get_by_role("slider", name=name)


def split(page):
    button(page, "Split backing vocals").click()
    expect(slider(page, "Backing")).to_be_visible()
    loaded(page)


def tick(page):
    return page.get_by_role("checkbox", name="Backing vocals in the video")


def status(app):
    return app.http.get(f"/jobs/{app.job}").json()


def test_after_the_split_the_lead_and_the_backing_have_a_slider_each(serve, page):
    app = song(serve)
    preview(page, app)
    loaded(page)
    expect(slider(page, "Backing")).to_be_hidden()
    expect(tick(page)).to_be_hidden()
    wide = box(page.locator("#seek"))["width"]
    split(page)
    assert box(page.locator("#seek"))["width"] >= wide  # the second slider takes no room from the position
    expect(button(page, "Split backing vocals")).to_be_hidden()
    expect(slider(page, "Lead")).to_have_value("0")
    expect(slider(page, "Backing")).to_have_value("100")
    play(page)
    assert heard(page, INSTRUMENT, LEAD, CHOIR) == pytest.approx([0.3, 0.0, 0.3], abs=0.02)
    slider(page, "Lead").fill("100")
    slider(page, "Backing").fill("0")
    assert heard(page, INSTRUMENT, LEAD, CHOIR) == pytest.approx([0.3, 0.3, 0.0], abs=0.02)
    page.reload()
    loaded(page)
    expect(slider(page, "Backing")).to_have_value("0")
    expect(slider(page, "Lead")).to_have_value("100")


def test_ticking_the_box_offers_the_video_with_the_backing_vocals(serve, page):
    app = song(serve)
    preview(page, app)
    loaded(page)
    split(page)
    expect(button(page, "Make video with backing vocals")).to_be_hidden()
    tick(page).check()
    button(page, "Make video with backing vocals").click()
    expect(page.locator("#preview-status")).to_contain_text("New video ready")
    assert status(app)["video_backing"] is True
    expect(button(page, "Make video with backing vocals")).to_be_hidden()


def test_space_after_ticking_the_box_plays_rather_than_unticking_it(serve, page):
    app = song(serve)
    preview(page, app)
    loaded(page)
    split(page)
    tick(page).click()
    page.keyboard.press("Space")
    expect(tick(page)).to_be_checked()
    expect(button(page, "Pause")).to_be_visible()


def test_a_split_that_fails_is_said_and_can_be_asked_for_again(serve, page, monkeypatch):
    def fail(song_wav, model, report=None):
        raise RuntimeError("no model")

    monkeypatch.setattr(App, "separator", staticmethod(fail))
    preview(page, song(serve))
    loaded(page)
    button(page, "Split backing vocals").click()
    expect(page.locator("#told")).to_contain_text("could not be split: RuntimeError: no model")
    expect(button(page, "Split backing vocals")).to_be_enabled()


def test_the_list_offers_the_video_and_a_phone_has_room_for_both_sliders(serve, page, phone):
    app = song(serve)
    preview(phone, app)
    loaded(phone)
    split(phone)
    bar = box(phone.locator("#sing"))
    for control in (phone.locator("#mark-word"), tick(phone)):
        control.scroll_into_view_if_needed()
        phone.mouse.wheel(0, 2000)
        phone.wait_for_timeout(200)
        below = box(control)
        assert below["y"] + below["height"] <= bar["y"], control
    app.http.put(f"/jobs/{app.job}/backing", json={"on": True})
    page.goto(app.url + "/")
    button(page, "Make video with backing vocals").click()
    expect(button(page, "Make video with backing vocals")).to_be_hidden()
    assert status(app)["video_backing"] is True
