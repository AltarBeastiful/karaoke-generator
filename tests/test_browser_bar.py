"""The timeline's bar of buttons, in a real browser."""
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, edit, long_doc, page, play, region, serve,
)


def spare(page):
    """How much wider the Play button is than its name and the room around it."""
    return page.locator("#play").evaluate("""b => {
        const name = document.createRange();
        name.selectNodeContents(b.querySelector('span'));
        const s = getComputedStyle(b), px = k => parseFloat(s[k]);
        return b.getBoundingClientRect().width - name.getBoundingClientRect().width
            - px('paddingLeft') - px('paddingRight') - px('borderLeftWidth') - px('borderRightWidth');
    }""")


def bar(page):
    return page.locator("#timeline button, #timeline output").evaluate_all(
        "all => all.map(e => JSON.stringify(e.getBoundingClientRect()))")


def test_play_is_only_as_wide_as_it_needs_and_nothing_moves_when_it_reads_pause(serve, page):
    edit(page, serve(long_doc()))
    before = bar(page)
    play(page)
    assert spare(page) <= 1  # "Pause" is the longer of its two names
    assert bar(page) == before
    button(page, "Pause").click()
    assert bar(page) == before


def test_the_bar_is_one_row_on_a_laptop(serve, page):
    page.set_viewport_size({"width": 1280, "height": 720})
    edit(page, serve(long_doc()))
    # Follow has its place in the bar though it is not offered yet
    controls = [box(c) for c in page.locator("#timeline button, #timeline output").all()]
    assert max(c["top"] for c in controls) < min(c["bottom"] for c in controls)
    for name in ("Mark", "Next to check"):
        expect(region(page, "To check").get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(page.locator("#timeline kbd")).to_have_count(0)
