"""Changing the key in the sing-along player, in a real browser."""
import pytest
from playwright.sync_api import expect

from .conftest import make_doc
from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, page, phone, preview, serve,
)
from .test_browser_sing import BACKING, VOICE, heard, loaded, play, volume, with_tones

UP_2 = 2 ** (2 / 12)  # how much higher a tone sounds two semitones up


def up(page, times=1):
    for _ in range(times):
        button(page, "Key up").click()


def down(page, times=1):
    for _ in range(times):
        button(page, "Key down").click()


def offset(page):
    return page.locator("#key-reset")


def saved(app):
    return app.http.get(f"/jobs/{app.job}").json()["key"]


def saves(page, app, key):
    """Wait until the server has the key."""
    for _ in range(100):
        if saved(app) == key:
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"the key saved is {saved(app)}, not {key}")


def test_the_key_buttons_change_the_pitch_of_what_is_heard(serve, page):
    app = with_tones(serve())
    preview(page, app)
    loaded(page)
    volume(page).fill("100")
    play(page)
    assert heard(page, BACKING, VOICE) == pytest.approx([0.3, 0.3], abs=0.03)
    up(page, 2)
    shifted = heard(page, BACKING * UP_2, VOICE * UP_2, BACKING, VOICE)
    assert min(shifted[:2]) > 0.2 and max(shifted[2:]) < 0.03, shifted
    down(page, 8)
    expect(offset(page)).to_have_text("Key −6")
    low = heard(page, BACKING / 2 ** 0.5, BACKING)
    assert low[0] > 0.2 and low[1] < 0.03, low
    offset(page).click()  # back to the original in one press
    expect(offset(page)).to_have_text("Key 0")
    assert heard(page, BACKING, VOICE) == pytest.approx([0.3, 0.3], abs=0.03)


def test_the_key_goes_from_minus_6_to_6_and_is_saved_as_pressed(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    expect(offset(page)).to_have_text("Key 0")
    expect(offset(page)).to_be_disabled()
    up(page, 6)
    expect(offset(page)).to_have_text("Key +6")
    expect(button(page, "Key up")).to_be_disabled()
    saves(page, app, 6)
    offset(page).click()
    saves(page, app, 0)
    down(page, 6)
    expect(button(page, "Key down")).to_be_disabled()
    saves(page, app, -6)


def test_the_saved_key_is_there_and_heard_on_another_device(serve, page, phone):
    app = with_tones(serve())
    preview(page, app)
    loaded(page)
    up(page, 2)
    saves(page, app, 2)
    preview(phone, app)
    loaded(phone)
    expect(offset(phone)).to_have_text("Key +2")
    play(phone)
    shifted = heard(phone, BACKING * UP_2, BACKING)
    assert shifted[0] > 0.2 and shifted[1] < 0.03, shifted


def test_a_key_that_could_not_be_saved_is_said_and_sent_with_the_next_press(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    page.route("**/key*", lambda route: route.fulfill(status=500))
    up(page)
    expect(page.locator("#told")).to_have_text("The key could not be saved. Press − or + to try again.")
    assert saved(app) == 0
    page.unroute("**/key*")
    up(page)
    saves(page, app, 2)
    expect(page.locator("#told")).to_have_text("")


def test_the_lyrics_wait_for_the_sound_the_pitch_shifter_delays(serve, page):
    doc = make_doc()
    doc["lines"][-1]["words"][-1]["end"] = 19.9  # "ends", held from 16.5 s, long enough to read its fill
    preview(page, serve(doc))
    loaded(page)
    play(page)
    page.evaluate("singPlayer.time = 16.5")
    page.wait_for_timeout(1000)
    # hold the clock the song plays by, and read what is drawn
    time, fill = page.evaluate("""async () => {
        await singPlayer.output.context.suspend();
        await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
        const word = [...document.querySelectorAll('.l span.fill')].find(w => w.textContent === 'ends');
        return [singPlayer.time, parseFloat(word.style.getPropertyValue('--fill'))];
    }""")
    heard_at = time - 0.12  # the shifter's delay, measured in ticket 01
    assert fill == pytest.approx(100 * (heard_at - 16.5) / 3.4, abs=1.5)  # 0.12 s is 3.5 of these


def test_edit_timing_plays_the_original_key(serve, page):
    app = with_tones(serve())
    preview(page, app)
    loaded(page)
    up(page, 2)
    button(page, "Edit timing").click()
    expect(page.locator("#sing")).to_be_hidden()
    # the editor's audio element plays the file itself, which no shifter is between
    assert page.evaluate("document.getElementById('au').getAttribute('src')").split("?")[0].endswith("/mix.wav")
    assert saved(app) == 2


def test_the_key_buttons_are_large_enough_on_a_phone_and_clear_of_the_mark_button(serve, phone):
    preview(phone, serve())
    loaded(phone)
    for size in ((390, 844), (844, 390)):
        phone.set_viewport_size({"width": size[0], "height": size[1]})
        bar = box(phone.locator("#sing"))
        for control in (button(phone, "Key down"), button(phone, "Key up"), offset(phone)):
            b = box(control)
            assert b["left"] >= 0 and b["right"] <= size[0] and b["bottom"] <= size[1]
            assert b["height"] >= 44 and b["width"] >= 44
        assert box(button(phone, "Mark"))["bottom"] <= bar["top"]


def test_without_audio_worklets_the_song_still_plays_in_its_own_key(serve, page):
    app = with_tones(serve())
    assert app.http.put(f"/jobs/{app.job}/key", json={"key": 2}).status_code == 204
    # as on a page that is neither HTTPS nor localhost
    page.add_init_script("Object.defineProperty(BaseAudioContext.prototype, 'audioWorklet', {get: () => undefined})")
    preview(page, app)
    loaded(page)
    for control in (button(page, "Key down"), button(page, "Key up"), offset(page)):
        expect(control).to_be_disabled()
    play(page)
    assert heard(page, BACKING) == pytest.approx([0.3], abs=0.02)


def test_enter_presses_the_focused_key_button(serve, page):
    preview(page, serve())  # the song has words to check, which Enter otherwise goes to
    loaded(page)
    button(page, "Key up").focus()
    page.keyboard.press("Enter")
    expect(offset(page)).to_have_text("Key +1")
    expect(page.locator("#sing")).to_be_visible()  # still in the player


def test_space_after_a_click_on_a_key_button_pauses_rather_than_changing_the_key_again(serve, page):
    preview(page, serve())
    loaded(page)
    play(page)
    button(page, "Key up").click()
    page.keyboard.press("Space")
    assert page.evaluate("singPlayer.paused")
    expect(offset(page)).to_have_text("Key +1")
