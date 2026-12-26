"""Following the playhead again, in a real browser."""
import pytest
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, edit, expect_in_track, expect_in_view, expect_playing_from, long_doc, page, phone, play,
    playback, press, seek, serve, wheel, word,
)


def follow_button(page):
    return button(page, "Follow")


def scrolled_away(page, app):
    """The editor, the song playing at 25 s and the timeline scrolled by hand to the end of the song."""
    edit(page, app)
    seek(page, 25.0)
    play(page)
    expect_in_track(page, "word10")
    wheel(page, 0, 100000)
    expect_in_track(page, "word10", shown=False)


def test_follow_brings_the_view_back_to_the_playhead_without_moving_the_song(serve, page):
    scrolled_away(page, serve(long_doc()))
    before = playback(page)[0]
    follow_button(page).click()
    expect_in_track(page, "word10")
    expect(follow_button(page)).to_be_hidden()
    at, paused = playback(page)
    assert not paused and before <= at < before + 1
    seek(page, 60.0)  # followed from then on
    expect_in_track(page, "word27")


def test_f_does_the_same_and_brings_the_sung_line_back_into_the_lyrics(serve, page):
    edit(page, serve(long_doc()))
    seek(page, 65.0)
    play(page)
    expect_in_view(page, "word30")
    wheel(page, 0, -100000)
    page.evaluate("scrollTo(0, 0)")
    expect_in_track(page, "word30", shown=False)
    expect(word(page, "word30")).not_to_be_in_viewport()
    press(page, "f")
    expect_in_track(page, "word30")
    expect_in_view(page, "word30")
    assert not playback(page)[1]


def test_f_works_while_the_song_is_paused_and_leaves_it_so(serve, page):
    edit(page, serve(long_doc()))
    seek(page, 25.0)
    wheel(page, 0, 100000)
    expect_in_track(page, "word10", shown=False)
    press(page, "f")
    expect_in_track(page, "word10")
    assert playback(page) == [25.0, True]


def test_the_button_is_there_only_while_the_playing_song_is_out_of_view_and_not_followed(serve, page):
    edit(page, serve(long_doc()))
    seek(page, 25.0)
    expect(follow_button(page)).to_be_hidden()
    play(page)
    expect(follow_button(page)).to_be_hidden()  # followed
    wheel(page, 0, 20)  # scrolled by hand, the playhead still in view
    expect(follow_button(page)).to_be_hidden()
    wheel(page, 0, 100000)
    expect(follow_button(page)).to_be_visible()
    button(page, "Pause").click()
    expect(follow_button(page)).to_be_hidden()


def test_an_edit_leaves_the_view_on_the_word_and_follow_goes_back_to_the_song(serve, page):
    edit(page, serve(long_doc()))
    word(page, "word30").click()  # sung from 65 s
    press(page, "Control+ArrowRight")  # replays its line
    expect_playing_from(page, 64.0)
    seek(page, 25.0)
    expect(follow_button(page)).to_be_visible()
    expect_in_track(page, "word30")
    follow_button(page).click()
    expect_in_track(page, "word10")
    press(page, "Control+ArrowRight")  # followed until the next edit
    expect_in_track(page, "word30")
    seek(page, 25.0)
    expect(follow_button(page)).to_be_visible()


def places(page):
    """Where everything on the timeline's bar but the Follow button lies."""
    return page.locator("#timeline button:not(#follow), #timeline output, #track").evaluate_all(
        "all => all.map(e => JSON.stringify(e.getBoundingClientRect()))")


@pytest.mark.parametrize("size", [(1280, 720), (390, 844), (320, 568), (844, 390)],
                         ids=["wide", "upright", "small", "sideways"])
def test_the_button_covers_nothing_and_nothing_moves_when_it_appears(serve, browser, size):
    mobile = size[0] != 1280
    context = browser.new_context(viewport={"width": size[0], "height": size[1]}, is_mobile=mobile, has_touch=mobile)
    page = context.new_page()
    page.set_default_timeout(8000)
    edit(page, serve(long_doc()))
    seek(page, 25.0)
    play(page)
    before = places(page)
    wheel_by = 100000
    page.locator("#track").dispatch_event("wheel", {"deltaY": wheel_by})
    expect(follow_button(page)).to_be_visible()
    assert places(page) == before
    mine = box(follow_button(page))
    assert 0 <= mine["left"] and mine["right"] <= size[0]
    assert page.evaluate("document.documentElement.scrollWidth") <= size[0]
    for other in page.locator("#timeline button:not(#follow), #timeline output, #track").locator("visible=true").all():
        b = box(other)
        assert (b["left"] >= mine["right"] or b["right"] <= mine["left"] or b["top"] >= mine["bottom"]
                or b["bottom"] <= mine["top"]), other.evaluate("e => e.id || e.textContent")
    if mobile:
        follow_button(page).tap()
    else:
        follow_button(page).click()
    expect_in_track(page, "word10")
    context.close()
