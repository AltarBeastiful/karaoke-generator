"""The timeline's bar of buttons, in a real browser."""
from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, edit, long_doc, page, play, serve,
)


def spare(page):
    """How much wider the Play button is than its name, its keycap and the room around them."""
    return page.locator("#play").evaluate("""b => {
        const name = document.createRange();
        name.selectNodeContents(b.querySelector('span'));
        const s = getComputedStyle(b), px = k => parseFloat(s[k]);
        return b.getBoundingClientRect().width - name.getBoundingClientRect().width
            - b.querySelector('kbd').getBoundingClientRect().width - px('columnGap')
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
