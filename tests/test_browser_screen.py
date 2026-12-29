"""The sing-along player full screen, and the screen kept awake while the song plays."""
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, page, phone, preview, serve,
)
from .test_browser_sing import loaded, play, volume


def full_screen(page):
    return page.evaluate("!!document.fullscreenElement")


def test_the_player_goes_full_screen_and_back(serve, page):
    preview(page, serve())
    loaded(page)
    button(page, "Full screen").click()
    page.wait_for_function("document.fullscreenElement")
    # the lyrics and the controls came along
    assert page.evaluate("['stage', 'sing'].every(id => document.fullscreenElement.contains(document.getElementById(id)))")
    expect(volume(page)).to_be_visible()
    play(page)
    button(page, "Exit full screen").click()
    page.wait_for_function("!document.fullscreenElement")
    expect(button(page, "Full screen")).to_be_visible()
    expect(button(page, "Pause")).to_be_visible()


def test_edit_mode_is_not_entered_full_screen(serve, page):
    preview(page, serve())
    loaded(page)
    button(page, "Full screen").click()
    page.wait_for_function("document.fullscreenElement")
    button(page, "Edit timing").click()
    page.wait_for_function("!document.fullscreenElement")


def test_enter_presses_the_focused_full_screen_button(serve, page):
    preview(page, serve())
    loaded(page)
    button(page, "Full screen").focus()
    page.keyboard.press("Enter")
    page.wait_for_function("document.fullscreenElement")


def inside(inner, outer):
    return (inner["x"] >= outer["x"] and inner["y"] >= outer["y"]
            and inner["x"] + inner["width"] <= outer["x"] + outer["width"]
            and inner["y"] + inner["height"] <= outer["y"] + outer["height"])


def test_the_full_screen_button_fits_the_bar_on_a_phone(serve, phone):
    preview(phone, serve())
    loaded(phone)
    screen = {"x": 0, "y": 0, **phone.viewport_size}
    full, vocals = box(button(phone, "Full screen")), box(volume(phone))
    assert inside(full, screen) and full["width"] >= 44 and full["height"] >= 44
    # beside the vocals, not on a row of its own that would lie over the picture
    assert abs((full["y"] + full["height"] / 2) - (vocals["y"] + vocals["height"] / 2)) < 2
    under = box(phone.locator("#under"))
    assert under["y"] + under["height"] <= box(phone.locator("#sing"))["y"]


def faded(page, is_faded):
    for part in ("#sing", "#toggle", "#under"):
        expect(page.locator(part)).to_have_css("opacity", "0" if is_faded else "1")


def test_full_screen_the_controls_go_away_while_the_song_plays(serve, page):
    preview(page, serve())
    loaded(page)
    button(page, "Full screen").click()
    page.wait_for_function("document.fullscreenElement")
    page.wait_for_timeout(3500)
    faded(page, False)  # paused: they stay
    play(page)
    faded(page, True)
    page.keyboard.press("w")  # marking does not bring them back
    faded(page, True)
    page.mouse.move(200, 200)
    faded(page, False)


def test_the_review_buttons_can_be_put_away(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    button(page, "Settings").click()
    page.get_by_role("checkbox", name="Show Mark and Next to check while singing").uncheck()
    button(page, "Close").click()
    for name in ("Mark", "Next to check"):
        expect(button(page, name)).to_be_hidden()
    page.reload()
    loaded(page)
    expect(button(page, "Mark")).to_be_hidden()
    button(page, "Edit timing").click()  # the editor keeps its own
    expect(button(page, "Mark")).to_be_visible()


# Headless Chromium grants no wake lock, so the browser's is stood in for: it counts the locks held.
WAKE_LOCK = """
window.screenLocks = [];
Object.defineProperty(navigator, 'wakeLock', {value: {request: async type => {
    const lock = new EventTarget();
    lock.type = type;
    lock.released = false;
    lock.release = async () => {
        if (lock.released) return;
        lock.released = true;
        lock.dispatchEvent(new Event('release'));
    };
    screenLocks.push(lock);
    return lock;
}}});
"""


def kept_awake(page, locks):
    page.wait_for_function("n => screenLocks.filter(l => l.type === 'screen' && !l.released).length === n", arg=locks)


def hide(page, hidden):
    """Switch to another tab or back: a browser takes the lock away from a hidden page."""
    page.evaluate("""hidden => {
        Object.defineProperty(document, 'hidden', {configurable: true, get: () => hidden});
        if (hidden) screenLocks.forEach(l => l.release());
        document.dispatchEvent(new Event('visibilitychange'));
    }""", hidden)


def test_the_screen_is_kept_awake_while_the_song_plays(serve, page):
    page.add_init_script(WAKE_LOCK)
    preview(page, serve())
    loaded(page)
    kept_awake(page, 0)
    play(page)
    kept_awake(page, 1)
    button(page, "Pause").click()
    kept_awake(page, 0)
    play(page)
    kept_awake(page, 1)
    hide(page, True)
    kept_awake(page, 0)
    hide(page, False)
    kept_awake(page, 1)
    page.evaluate("singPlayer.time = singPlayer.duration - 0.2")  # and on to the end of the song
    expect(button(page, "Play")).to_be_visible()
    kept_awake(page, 0)


def test_a_pause_before_the_lock_is_granted_still_lets_the_screen_sleep(serve, page):
    page.add_init_script(WAKE_LOCK + """
        const granted = navigator.wakeLock.request;
        navigator.wakeLock.request = type => new Promise(done => { window.grant = () => done(granted(type)); });
    """)
    preview(page, serve())
    loaded(page)
    play(page)
    button(page, "Pause").click()
    page.evaluate("grant()")
    page.wait_for_function("screenLocks.length === 1 && screenLocks[0].released")


def test_a_browser_that_can_do_neither_plays_as_before(serve, page):
    page.add_init_script("""
        Object.defineProperty(document, 'fullscreenEnabled', {value: false});
        delete Element.prototype.requestFullscreen;
        Object.defineProperty(navigator, 'wakeLock', {value: undefined});
    """)
    preview(page, serve())
    loaded(page)
    expect(button(page, "Full screen")).to_be_hidden()
    play(page)
    button(page, "Pause").click()
    expect(button(page, "Play")).to_be_visible()


def test_a_refused_wake_lock_does_not_stop_the_song(serve, page):
    page.add_init_script("""
        Object.defineProperty(navigator, 'wakeLock', {value: {request: async () => {
            throw new DOMException('low battery', 'NotAllowedError');
        }}});
    """)
    preview(page, serve())
    loaded(page)
    play(page)
    page.wait_for_function("singPlayer.time > 0.3")
    button(page, "Pause").click()
    expect(button(page, "Play")).to_be_visible()
