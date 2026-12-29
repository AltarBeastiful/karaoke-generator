"""The list as the one page of the app: a song or the form opens over it, with a way back."""
import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect

from tests.test_browser import browser, page, phone, serve  # noqa: F401  (fixtures)


def view(page):
    return page.frame_locator("#view iframe")


def back(page):
    return page.get_by_role("button", name="Back")


def closed(page):
    expect(page.locator("#view iframe")).to_have_count(0)
    expect(page.get_by_role("heading", name="Ready to sing")).to_be_visible()


def test_a_song_opens_in_the_same_page_and_back_closes_it(serve, page):
    app = serve()
    page.goto(app.url)
    page.get_by_role("link", name="Sing").click()
    expect(view(page).get_by_role("button", name="Edit timing")).to_be_enabled()
    expect(page).to_have_url(f"{app.url}/#sing/{app.job}")
    expect(page).to_have_title("Karaoke preview")
    assert len(page.context.pages) == 1
    back(page).click()
    closed(page)
    expect(page).to_have_url(app.url + "/")
    expect(page).to_have_title("Your karaoke")
    page.go_forward()
    expect(view(page).get_by_role("button", name="Edit timing")).to_be_visible()
    page.go_back()
    closed(page)


def test_a_song_reloaded_has_a_way_back_to_the_list(serve, page):
    app = serve()
    page.goto(f"{app.url}/#edit/{app.job}")
    expect(view(page).get_by_role("button", name="Save", exact=True)).to_be_visible()
    back(page).click()
    closed(page)


def test_leaving_unsaved_changes_is_asked_about(serve, page):
    app = serve()
    page.goto(app.url)
    page.get_by_role("link", name="Edit timing").click()
    song = view(page)
    song.get_by_role("button", name="there", exact=True).click()
    page.keyboard.press("Control+ArrowRight")
    expect(song.get_by_role("button", name="Save", exact=True)).to_be_enabled()
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.go_back()
    expect(page).to_have_url(f"{app.url}/#edit/{app.job}")
    expect(song.get_by_role("button", name="Save", exact=True)).to_be_enabled()  # the change is still there
    assert asked == ["Leave without saving your changes?"]
    page.once("dialog", lambda d: d.accept())
    back(page).click()
    closed(page)


def test_the_form_opens_in_the_same_page_and_returns_to_the_list(serve, phone):
    app = serve()
    phone.goto(app.url)
    phone.get_by_role("link", name="New karaoke").click()
    form = view(phone)
    expect(form.get_by_role("heading", name="New karaoke")).to_be_visible()
    expect(form.get_by_role("link", name="Back to list")).to_be_hidden()
    form.locator("[name=audio]").set_input_files({"name": "x.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3fake"})
    form.locator("[name=lyrics]").fill("words")
    form.get_by_role("button", name="Make karaoke").click()
    closed(phone)  # without being asked about what was typed
    expect(phone.locator("#list .entry")).to_have_count(2)
