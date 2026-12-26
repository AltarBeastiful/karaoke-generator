"""Making the video in the saved key, from the player and the list, in a real browser."""
import pytest
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, flagged_doc, page, phone, preview, serve,
)
from .test_browser_key import saves, up
from .test_browser_sing import loaded


def make(page):
    return button(page, "Make video in this key")


def video_key(app):
    return app.http.get(f"/jobs/{app.job}").json()["video_key"]


def test_the_player_offers_the_video_while_the_keys_differ(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    expect(make(page)).to_be_hidden()
    up(page, 2)
    expect(make(page)).to_be_visible()
    app.gate.clear()
    make(page).click()
    expect(make(page)).to_be_disabled()
    expect(page.locator("#preview-status")).to_contain_text("Rendering the new video")
    app.gate.set()
    expect(page.locator("#preview-status")).to_contain_text("New video ready")
    expect(make(page)).to_be_hidden()
    assert video_key(app) == 2
    button(page, "Key down").click()  # they differ again
    expect(make(page)).to_be_enabled()


def test_the_video_waits_for_the_key_to_be_saved(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    held, asked = [], []
    page.route("**/key", held.append)
    page.on("request", lambda r: asked.append(r.method + " " + r.url.rsplit("/", 1)[-1]))
    up(page)
    make(page).click()
    page.wait_for_timeout(300)
    assert "POST render" not in asked
    held[0].continue_()
    expect(page.locator("#preview-status")).to_contain_text("New video ready")
    assert video_key(app) == 1


def test_a_video_that_could_not_be_made_is_offered_again(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    up(page)
    saves(page, app, 1)
    app.render_error = "no room"
    make(page).click()
    expect(page.locator("#preview-status")).to_contain_text("The video could not be made: RuntimeError: no room")
    expect(make(page)).to_be_enabled()


def nothing_to_save(page):
    expect(page.locator("#preview-save")).to_be_hidden()
    expect(page.locator("#preview-discard")).to_be_hidden()
    expect(page.locator("#preview-status")).not_to_contain_text("Your changes are kept")


def test_a_video_that_could_not_be_made_leaves_nothing_to_save(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    up(page)
    saves(page, app, 1)
    app.render_error = "no room"
    make(page).click()
    expect(page.locator("#preview-status")).to_contain_text("The video could not be made: RuntimeError: no room")
    nothing_to_save(page)
    page.reload()
    loaded(page)
    expect(page.locator("#preview-status")).to_contain_text("The video could not be made: RuntimeError: no room")
    expect(make(page)).to_be_enabled()
    nothing_to_save(page)


def test_a_cancelled_video_started_from_the_list_leaves_nothing_to_save(serve, page):
    app = serve()
    app.http.put(f"/jobs/{app.job}/key", json={"key": 2})
    app.gate.clear()
    assert app.http.post(f"/jobs/{app.job}/render").status_code == 202
    preview(page, app)
    expect(page.locator("#preview-status")).to_contain_text("Rendering the new video")
    assert app.http.post(f"/jobs/{app.job}/cancel").status_code == 200
    expect(page.locator("#preview-status")).to_contain_text("Making the video was cancelled.")
    nothing_to_save(page)


def test_the_player_waits_for_tracks_a_video_being_made_brings_back(serve, page):
    app = serve()
    for name in ("instrumental.wav", "vocals.wav"):
        (app.store.dir(app.job) / name).unlink()
    app.gate.clear()
    assert app.http.post(f"/jobs/{app.job}/render").status_code == 202
    page.goto(app.player)
    expect(page.locator("#info")).to_contain_text("Rebuilding the audio of this karaoke.")
    expect(button(page, "Edit timing")).to_be_disabled()
    app.gate.set()
    loaded(page)


@pytest.mark.parametrize("name", ["Key up", "Key down", "Key 2", "Full screen", "Make video in this key"])
@pytest.mark.parametrize("press", ["Space", "Enter"])
def test_space_and_enter_press_a_focused_button_of_the_player(serve, page, name, press):
    app = serve(flagged_doc())  # with words to check, which Enter otherwise goes to
    app.http.put(f"/jobs/{app.job}/key", json={"key": 2})
    preview(page, app)
    loaded(page)
    control = page.locator("#key-reset") if name == "Key 2" else button(page, name)
    page.evaluate("""() => { window.pressed = [];
        addEventListener('click', e => pressed.push(e.target.closest('button').id), true); }""")
    control.focus()
    page.keyboard.press(press)
    assert page.evaluate("pressed") == [{"Key up": "key-up", "Key down": "key-down", "Key 2": "key-reset",
                                          "Full screen": "full-screen", "Make video in this key": "make-video"}[name]]
    assert page.evaluate("singPlayer.paused && !document.body.classList.contains('edit')")


def test_the_editor_does_not_offer_the_video_and_a_reload_of_the_player_does(serve, page):
    app = serve()
    assert app.http.put(f"/jobs/{app.job}/key", json={"key": -2}).status_code == 204
    preview(page, app)
    expect(make(page)).to_be_visible()
    button(page, "Edit timing").click()
    expect(make(page)).to_be_hidden()


def test_the_list_offers_the_video_while_the_keys_differ(serve, page):
    app = serve()
    page.goto(app.url)
    expect(button(page, "Upload to YouTube").or_(page.get_by_role("link", name="Sing"))).to_be_visible()
    expect(make(page)).to_have_count(0)
    app.http.put(f"/jobs/{app.job}/key", json={"key": 3})
    page.reload()
    app.gate.clear()
    make(page).click()
    expect(page.locator("#now")).to_contain_text("Rendering")
    app.gate.set()
    expect(page.locator("#ready")).to_contain_text("song.mp3")
    expect(make(page)).to_have_count(0)
    assert video_key(app) == 3


def test_a_phone_has_the_offer_clear_of_the_player(serve, phone):
    app = serve()
    preview(phone, app)
    loaded(phone)
    up(phone)
    bar = box(phone.locator("#sing"))
    offer = box(make(phone))
    assert offer["height"] >= 44 and offer["left"] >= 0 and offer["right"] <= 390 and offer["bottom"] <= bar["top"]
