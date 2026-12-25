"""The list's YouTube controls in a browser, with a stand-in for Google and its consent page."""
import os
import re
import threading
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from playwright.sync_api import expect

from karaoke import media

from .test_browser import App, browser, entries, page, phone, serve  # noqa: F401 (fixtures)
from .youtube_stand_in import Google


@pytest.fixture
def google(monkeypatch):
    monkeypatch.setattr(App, "google", Google())
    # in place of ffmpeg, for the videos rendered to be uploaded
    monkeypatch.setattr(media, "make_background", lambda *a, **k: None)
    monkeypatch.setattr(media, "render_video", lambda d, bg, ass, inst, voc, out, *a, **k:
                        (d / out).write_bytes(b"rendered"))
    return App.google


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


def test_connect_youtube_is_beside_new_karaoke(serve, google, page):
    app = serve()
    page.goto(app.url + "/list")
    connect, new = button(page, "Connect YouTube"), page.get_by_role("link", name="New karaoke")
    expect(connect).to_be_visible()
    a, b = connect.bounding_box(), new.bounding_box()
    assert abs(a["y"] + a["height"] / 2 - b["y"] - b["height"] / 2) < 1 and a["x"] + a["width"] < b["x"]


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


# ------------------------------------------------------------------ uploading


@pytest.fixture
def connected(serve, google):
    app = serve()
    url = app.http.post("/youtube/connect").json()["url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    app.http.get("/youtube/callback", params={"state": state, "code": "c"})
    assert app.http.get("/youtube").json()["connected"]
    return app


def dialog(page):
    return page.get_by_role("dialog")


def title_box(page):
    return dialog(page).get_by_label("Karaoke title")


def open_dialog(page, app):
    page.goto(app.url + "/list")
    button(page, "Upload to YouTube").click()
    expect(dialog(page)).to_be_visible()


def tick(page, name):
    return dialog(page).get_by_role("checkbox", name=name, exact=True)


def send(page):
    dialog(page).get_by_role("button", name="Upload", exact=True).click()


def test_uploading_from_the_list(connected, google, page):
    open_dialog(page, connected)
    for name in ("Karaoke", "With vocals"):
        expect(tick(page, name)).to_be_checked()
        expect(dialog(page).get_by_label(name + " title")).to_have_value(f"song ({name})")
    expect(dialog(page).get_by_label("Public")).to_be_checked()
    send(page)
    expect(dialog(page)).to_be_hidden()
    for name, url in (("Karaoke", "https://youtu.be/video1"), ("With vocals", "https://youtu.be/video2")):
        link = entries(page).get_by_role("link", name=name + " on YouTube")
        expect(link).to_have_attribute("href", url)
        expect(link).to_have_attribute("target", "_blank")
    assert [(u["title"], u["visibility"]) for u in google.uploads] == [("song (Karaoke)", "public"),
                                                                      ("song (With vocals)", "public")]


@pytest.mark.parametrize("name, other", [("Karaoke", "With vocals"), ("With vocals", "Karaoke")])
def test_one_version_alone(connected, google, page, name, other):
    open_dialog(page, connected)
    dialog(page).get_by_label(other + " title").fill("<refused>")  # does not count once unticked
    tick(page, other).uncheck()
    expect(dialog(page).get_by_label(other + " title")).to_be_disabled()
    send(page)
    expect(dialog(page)).to_be_hidden()
    expect(entries(page).get_by_role("link", name=name + " on YouTube")).to_be_visible()
    expect(entries(page).get_by_role("link", name=other + " on YouTube")).to_have_count(0)
    assert [u["title"] for u in google.uploads] == [f"song ({name})"]

    button(page, "Upload to YouTube").click()
    expect(tick(page, other)).to_be_checked()  # both again each time


def test_nothing_ticked_is_said_in_the_dialog(connected, google, page):
    open_dialog(page, connected)
    tick(page, "Karaoke").uncheck()
    tick(page, "With vocals").uncheck()
    send(page)
    expect(dialog(page).get_by_role("alert")).to_contain_text("Tick at least one")
    assert not google.attempts


def test_the_title_and_private_can_be_chosen_and_public_is_offered_again(connected, google, page):
    open_dialog(page, connected)
    title_box(page).fill("Mine")
    dialog(page).get_by_text("Private").click()
    dialog(page).get_by_role("button", name="Cancel").click()
    expect(dialog(page)).to_be_hidden()
    assert not google.attempts

    button(page, "Upload to YouTube").click()
    expect(title_box(page)).to_have_value("song (Karaoke)")
    expect(dialog(page).get_by_label("Public")).to_be_checked()
    title_box(page).fill("Mine")
    dialog(page).get_by_text("Private").click()
    send(page)
    expect(entries(page).get_by_text("private")).to_have_count(2)
    assert [(u["title"], u["visibility"]) for u in google.uploads] == [("Mine", "private"), ("song (With vocals)", "private")]


@pytest.mark.parametrize("title, says", [("x" * 101, "at most 100"), ("a <b>", "< or >"), ("  ", "a title")])
def test_a_title_youtube_would_refuse_is_caught_in_the_dialog(connected, google, page, title, says):
    open_dialog(page, connected)
    asked = []
    page.on("request", lambda r: r.method == "POST" and asked.append(r.url))
    title_box(page).fill(title)
    send(page)
    expect(dialog(page).get_by_role("alert")).to_contain_text(says)
    assert not asked
    title_box(page).fill("é" * 100)
    send(page)
    expect(dialog(page)).to_be_hidden()


def test_a_refusal_by_the_server_is_shown_in_the_dialog(connected, page):
    open_dialog(page, connected)
    connected.http.delete("/youtube")
    send(page)
    expect(dialog(page).get_by_role("alert")).to_contain_text("not connected")


def test_the_list_shows_the_upload_and_it_can_be_cancelled(connected, google, page):
    google.gate.clear()
    open_dialog(page, connected)
    send(page)
    now = page.locator("#now")
    expect(now.get_by_text("Uploading 50 %")).to_be_visible()
    expect(now.get_by_text("uploading Karaoke to YouTube")).to_be_visible()
    said = []
    page.on("dialog", lambda d: (said.append(d.message), d.accept()))
    now.get_by_role("button", name="Cancel").click()
    expect(button(page, "Upload to YouTube")).to_be_visible()
    assert "stays as it was" in said[0]
    expect(page.get_by_role("link", name="Karaoke on YouTube")).to_have_count(0)


def test_the_list_shows_the_render_of_a_video_being_uploaded(connected, google, page, monkeypatch):
    gate = threading.Event()

    def render(d, bg, ass, inst, voc, out, *a, report, **k):
        while not gate.wait(0.02):
            report(0.25)
        (d / out).write_bytes(b"rendered")

    monkeypatch.setattr(media, "render_video", render)
    open_dialog(page, connected)
    tick(page, "Karaoke").uncheck()
    send(page)
    steps = page.locator("#now .track li")
    expect(steps).to_have_text(["Rendering 25 %", "Uploading"])
    expect(page.locator("#now").get_by_text("uploading With vocals to YouTube")).to_be_visible()
    gate.set()
    expect(entries(page).get_by_role("link", name="With vocals on YouTube")).to_be_visible()


def test_a_failure_is_shown_and_a_dropped_connection_takes_the_button_away(connected, google, page):
    from google.auth.exceptions import RefreshError

    google.fail = RefreshError("invalid_grant")
    open_dialog(page, connected)
    send(page)
    expect(entries(page).get_by_text("Upload to YouTube failed: Google no longer accepts")).to_be_visible()
    expect(button(page, "Connect YouTube")).to_be_visible()
    expect(button(page, "Upload to YouTube")).to_have_count(0)


def test_the_button_comes_and_goes_with_the_connection(serve, google, page, connected):
    page.goto(connected.url + "/list")
    expect(button(page, "Upload to YouTube")).to_be_visible()
    button(page, "Disconnect").click()
    expect(button(page, "Upload to YouTube")).to_have_count(0)


def test_a_video_with_a_guide_vocal_can_be_uploaded_too(connected, google, page):
    connected.add(guide_vocal="0.2", title="Guided")
    page.goto(connected.url + "/list")
    expect(button(page, "Upload to YouTube")).to_have_count(2)
    entries(page).filter(has_text="Guided").get_by_role("button", name="Upload to YouTube").click()
    send(page)
    expect(entries(page).get_by_role("link", name="With vocals on YouTube")).to_be_visible()
    assert [u["video"] for u in google.uploads] == [b"rendered", b"rendered"]


def test_the_preview_does_not_take_an_upload_for_a_render(connected, google, page):
    google.gate.clear()
    connected.http.post(f"/jobs/{connected.job}/youtube",
                        json={"versions": [{"name": "karaoke", "title": "T"}], "visibility": "public"})
    page.goto(connected.player)
    expect(page.get_by_text("Uploading to YouTube…").first).to_be_attached()
    expect(page.get_by_text("Rendering the new video")).to_have_count(0)
    google.gate.set()
    expect(page.get_by_text("Uploading to YouTube…")).to_have_count(0)
    expect(page.get_by_text("New video ready")).to_have_count(0)


def test_the_preview_waits_for_an_upload_to_bring_back_cleared_tracks(connected, google, page):
    google.gate.clear()
    connected.http.post(f"/jobs/{connected.job}/youtube",
                        json={"versions": [{"name": "karaoke", "title": "T"}], "visibility": "public"})
    d = connected.store.dir(connected.job)
    (d / "instrumental.wav").unlink()
    (d / "vocals.wav").unlink()
    page.goto(connected.player)
    expect(page.get_by_text("The preview starts when it is done")).to_be_visible()
    google.gate.set()
    expect(page.locator("#toggle")).to_be_enabled()
    assert (d / "instrumental.wav").exists()


def test_the_dialog_and_links_fit_a_phone(connected, google, phone):
    open_dialog(phone, connected)
    box = dialog(phone).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
    send(phone)
    expect(phone.get_by_role("link", name="Karaoke on YouTube")).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390


# ------------------------------------------------------------------ what is already on YouTube


def send_upload(app):
    r = app.http.post(f"/jobs/{app.job}/youtube",
                      json={"versions": [{"name": "karaoke", "title": "T"}], "visibility": "public"})
    assert r.status_code == 202, r.text
    while app.http.get(f"/jobs/{app.job}").json()["status"] != "done":
        app.gate.wait(0.01)


def make_the_video_again(app):
    video = app.store.dir(app.job) / "karaoke.mp4"
    later = video.stat().st_mtime + 60
    os.utime(video, (later, later))


def test_a_link_to_an_older_video_is_marked_out_of_date(connected, google, page):
    send_upload(connected)
    page.goto(connected.url + "/list")
    expect(entries(page).get_by_role("link", name="Karaoke on YouTube")).to_be_visible()
    expect(entries(page).get_by_text("out of date")).to_have_count(0)
    make_the_video_again(connected)
    page.reload()
    expect(entries(page).get_by_text("out of date")).to_be_visible()


def test_the_dialog_warns_of_a_version_already_on_youtube(connected, google, page):
    warning = "Karaoke is already on YouTube"
    open_dialog(page, connected)
    expect(dialog(page).get_by_text(warning)).to_have_count(0)
    send(page)
    link = entries(page).get_by_role("link", name="Karaoke on YouTube")
    expect(link).to_have_attribute("href", "https://youtu.be/video1")

    button(page, "Upload to YouTube").click()
    expect(dialog(page).get_by_text(warning)).to_be_visible()
    send(page)
    expect(link).to_have_attribute("href", "https://youtu.be/video3")  # both versions were sent each time
    expect(link).to_have_count(1)


@pytest.mark.parametrize("on_youtube", [False, True])
def test_deleting_says_that_the_videos_on_youtube_stay(connected, google, page, on_youtube):
    if on_youtube:
        send_upload(connected)
    page.goto(connected.url + "/list")
    said = []
    page.on("dialog", lambda d: (said.append(d.message), d.dismiss()))
    button(page, "More: details and delete").click()
    page.get_by_role("button", name="Delete", exact=True).click()
    assert "removed for good" in said[0]
    assert ("YouTube videos stay" in said[0]) == on_youtube


def test_the_marks_and_the_warning_fit_a_phone(connected, google, phone):
    send_upload(connected)
    make_the_video_again(connected)
    phone.goto(connected.url + "/list")
    expect(phone.get_by_text("out of date")).to_be_visible()
    expect(phone.get_by_role("link", name="Karaoke on YouTube")).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390
    button(phone, "Upload to YouTube").click()
    expect(dialog(phone).get_by_text("already on YouTube")).to_be_visible()
    box = dialog(phone).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
