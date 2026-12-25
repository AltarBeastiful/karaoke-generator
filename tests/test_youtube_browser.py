"""The list's YouTube controls in a browser, with a stand-in for Google and its consent page."""
import re
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from playwright.sync_api import expect

from .test_browser import App, browser, entries, page, phone, serve  # noqa: F401 (fixtures)
from .youtube_stand_in import Google


@pytest.fixture
def google(monkeypatch):
    monkeypatch.setattr(App, "youtube", Google())
    return App.youtube


def stand_in_consent_page(page, app):
    """Google's page, with a way to allow and one to refuse, each sending the browser back."""
    def answer(route):
        state = parse_qs(urlsplit(route.request.url).query)["state"][0]
        links = "".join(f'<p><a href="{app.url}/youtube/callback?{urlencode({"state": state, **said})}">{name}</a></p>'
                        for name, said in (("Allow", {"code": "c"}), ("Cancel", {"error": "access_denied"})))
        route.fulfill(content_type="text/html", body=links)

    page.route("https://accounts.google.test/**", answer)


def button(page, name):
    return page.get_by_role("button", name=name)


def test_without_credentials_the_list_has_nothing_of_youtube(serve, page):
    app = serve()
    asked = []
    page.on("request", lambda r: asked.append(urlsplit(r.url).path))
    page.goto(app.url + "/list")
    expect(entries(page)).to_have_count(1)
    expect(page.get_by_text("YouTube").filter(visible=True)).to_have_count(0)
    assert "/youtube" not in asked


@pytest.mark.parametrize("key", [None, "s3cret"])
def test_connecting_from_the_list_and_disconnecting(serve, google, page, monkeypatch, key):
    if key:
        monkeypatch.setenv("KARAOKE_API_KEY", key)
    app = serve()
    stand_in_consent_page(page, app)
    page.goto(app.url + "/list" + (f"?key={key}" if key else ""))
    expect(page.get_by_text("YouTube channel connected")).to_be_hidden()
    button(page, "Connect YouTube").click()
    page.get_by_role("link", name="Allow").click()

    expect(page.get_by_text("YouTube channel connected")).to_be_visible()
    expect(button(page, "Connect YouTube")).to_be_hidden()
    expect(page).not_to_have_url(re.compile("youtube="))  # a reload would say it again
    page.reload()
    expect(page.get_by_text("YouTube channel connected")).to_be_visible()

    button(page, "Disconnect").click()
    expect(button(page, "Connect YouTube")).to_be_visible()
    expect(page.get_by_text("YouTube channel connected")).to_be_hidden()
    assert app.http.get("/youtube").json()["connected"] is False


def test_refusing_leaves_a_plain_message_and_nothing_connected(serve, google, page):
    app = serve()
    stand_in_consent_page(page, app)
    page.goto(app.url + "/list")
    button(page, "Connect YouTube").click()
    page.get_by_role("link", name="Cancel").click()
    message = page.get_by_text("YouTube was not connected: access was refused on Google’s page.")
    expect(message).to_be_visible()
    expect(button(page, "Connect YouTube")).to_be_visible()
    # the list goes on refreshing, and the message stays
    with page.expect_response("**/jobs"):
        page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(200)
    expect(message).to_be_visible()


@pytest.mark.parametrize("outcome, says", [("expired", "had expired"), ("failed", "could not be completed")])
def test_the_list_says_why_connecting_did_not_work(serve, google, page, outcome, says):
    app = serve()
    page.goto(f"{app.url}/list?youtube={outcome}")
    expect(page.get_by_role("status").filter(has_text=says)).to_be_visible()


def test_the_controls_fit_a_phone(serve, google, phone):
    app = serve()
    phone.goto(app.url + "/list?youtube=failed")
    expect(button(phone, "Connect YouTube")).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390
