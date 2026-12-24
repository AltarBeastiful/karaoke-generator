"""Comparing a re-time with what there was before it, in a real browser with a stubbed aligner."""
import re

import pytest

from karaoke import vad

from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, edit, expect, long_doc, nudge, page, phone, press, save, selected, serve, total, unsaved, word, make_doc,
)
from .test_browser_align import align_again, align_button, shows
from .test_browser_lyrics import retype


def names(page):
    """The names of the timeline's rows, top to bottom."""
    return page.locator("#track .row-name:visible")


def seconds(page, row, text):
    """Where the block of the word `text` is in the row `row` of old positions: its start and end in the song."""
    zoom = float(page.locator("#zoom").text_content().split()[0])
    track = box(page.locator("#track"))
    now = box(page.locator("#block"))  # the selected word, at the times the fields show
    start = float(page.locator("#start").inner_text())
    block = box(page.locator(f"#track [data-row={row}] .old").filter(has_text=text))
    at = start + (block["left"] - now["left"]) / track["width"] * zoom
    return pytest.approx([at, at + block["width"] / track["width"] * zoom], abs=0.02)


def shifted(serve, by=0.3):
    app = serve()
    app.aligner.shift = by  # every unpinned word comes out this much later
    return app


def summary(page):
    return page.locator("#summary")


def test_a_hint_by_align_again_says_what_it_re_times(serve, page):
    edit(page, serve())
    expect(align_button(page)).to_have_accessible_description("Re-times every word that is not pinned.")
    expect(page.get_by_text("Re-times every word that is not pinned.")).to_be_visible()


def test_a_summary_says_what_the_re_time_moved(serve, page):
    edit(page, shifted(serve))
    expect(summary(page)).to_be_hidden()
    for text in ("and", "then", "it", "ends"):  # a whole line pinned: it stays
        word(page, text).click()
        press(page, "p")
    nudge(page, "there", "Control+ArrowLeft", 5)  # 4.25, and 4.80 after the run: more than 0.5 s
    align_again(page)
    expect(summary(page)).to_have_text("11 words moved on 3 lines, 1 by more than 0.5 s.")
    nudge(page, "my", "Control+ArrowRight", 1)  # an edit on top is not the run's
    expect(summary(page)).to_have_text("11 words moved on 3 lines, 1 by more than 0.5 s.")
    button(page, "Undo").click()
    button(page, "Undo").click()  # the re-time
    expect(summary(page)).to_be_hidden()


def test_previous_and_next_change_go_through_the_moved_words(serve, page):
    edit(page, shifted(serve))
    expect(button(page, "Next change")).to_be_hidden()
    for text in ("hello", "my", "ends"):
        word(page, text).click()
        press(page, "p")
    word(page, "ends").click()
    align_again(page)
    for name, now in (("Next change", "there"), ("Next change", "friend"), ("Previous change", "there"),
                      ("Previous change", "it"), ("Next change", "there")):  # round the ends of the song
        button(page, name).click()
        expect(selected(page)).to_contain_text(f"{now}: ")
        expect(word(page, now)).to_be_in_viewport()
        expect(page.locator("#block")).to_contain_text(now)


def test_a_re_time_that_moves_nothing_says_so(serve, page):
    edit(page, shifted(serve))
    align_again(page)
    button(page, "Align again").click()  # the same times again
    expect(summary(page)).to_have_text("No word moved.")
    expect(button(page, "Next change")).to_be_disabled()
    expect(button(page, "Previous change")).to_be_disabled()


def test_after_a_re_time_the_old_positions_are_a_named_row(serve, page):
    edit(page, shifted(serve))
    expect(names(page)).to_have_count(0)
    align_again(page)
    expect(names(page)).to_have_text(["Re-timed", "Mine"])  # Saved is the same as Mine: not shown twice
    word(page, "there").click()
    assert [4.5, 4.9] == seconds(page, "mine", "there")
    assert [5.0, 5.4] == seconds(page, "mine", "my")


def test_saved_has_its_own_row_when_there_were_unsaved_edits(serve, page):
    edit(page, shifted(serve))
    nudge(page, "there", "Control+ArrowRight", 2)  # 4.6, not saved
    align_again(page)
    expect(names(page)).to_have_text(["Re-timed", "Mine", "Saved"])
    word(page, "there").click()
    assert [4.6, 4.9] == seconds(page, "mine", "there")
    assert [4.5, 4.9] == seconds(page, "saved", "there")


def test_a_re_time_that_moves_nothing_shows_no_row_for_what_was_just_before(serve, page):
    edit(page, shifted(serve))
    align_again(page)
    button(page, "Align again").click()  # the same times again
    expect(page.locator("#status")).to_contain_text("no word moved")
    expect(names(page)).to_have_text(["Re-timed", "Saved"])


def test_the_rows_stay_until_undo_save_or_discard(serve, page):
    edit(page, shifted(serve))
    page.on("dialog", lambda d: d.accept())
    align_again(page)
    nudge(page, "my", "Control+ArrowRight", 1)  # an edit on top keeps them
    expect(names(page)).to_have_text(["Re-timed", "Mine"])
    button(page, "Undo").click()
    button(page, "Undo").click()  # the re-time
    expect(names(page)).to_have_count(0)
    expect(page.locator("#track .old")).to_have_count(0)
    align_again(page)
    button(page, "Discard").click()
    expect(names(page)).to_have_count(0)
    align_again(page)
    save(page)
    expect(names(page)).to_have_count(0)


def test_the_next_re_time_compares_against_what_there_was_just_before_it(serve, page):
    app = shifted(serve)
    edit(page, app)
    align_again(page)
    app.aligner.shift = 0.6
    align_again(page)
    word(page, "there").click()  # 4.5 as saved, 4.8 after the first run, 5.1 now
    expect(names(page)).to_have_text(["Re-timed", "Mine", "Saved"])
    assert [4.8, 5.3] == seconds(page, "mine", "there")
    assert [4.5, 4.9] == seconds(page, "saved", "there")


def test_words_are_found_by_their_earlier_selves_when_the_lines_are_divided_otherwise(serve, page):
    app = shifted(serve)
    edit(page, app)
    retype(page, "hello there", "oh hello\nthere")  # a word added, and a line split
    expect(page.locator("#status")).to_contain_text("Aligned again")
    expect(names(page)).to_have_text(["Re-timed", "Mine"])
    word(page, "there").click()
    assert [4.5, 4.9] == seconds(page, "mine", "there")
    assert [4.0, 4.4] == seconds(page, "mine", "hello")
    expect(page.locator("#track [data-row=mine] .old").filter(has_text="oh")).to_have_count(0)  # it has no earlier self


def test_a_page_reloaded_during_the_run_compares_with_what_is_saved(serve, page):
    app = shifted(serve)
    edit(page, app)
    app.aligner.gate.clear()
    button(page, "Align again").click()
    expect(page.locator("#status")).to_contain_text("Aligning… 50 %")
    page.on("dialog", lambda d: d.accept())
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    app.aligner.gate.set()
    expect(page.locator("#status")).to_contain_text("Aligned again")
    expect(names(page)).to_have_text(["Re-timed", "Saved"])


def test_the_settings_hide_a_row_and_the_browser_remembers_it(serve, page):
    app = shifted(serve)
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 2)
    align_again(page)
    settings = page.get_by_role("dialog", name="Settings")
    button(page, "Settings").click()
    mine = settings.get_by_role("checkbox", name="Mine")
    expect(mine).to_be_checked()
    mine.uncheck()
    expect(names(page)).to_have_text(["Re-timed", "Saved"])
    settings.get_by_role("checkbox", name="Saved").uncheck()
    expect(names(page)).to_have_count(0)
    press(page, "p")  # keys are for the dialog while it is open
    button(page, "Close").click()
    expect(settings).to_be_hidden()
    settings_of = lambda: [settings.get_by_role("checkbox", name=n).is_checked() for n in ("Mine", "Saved")]
    button(page, "Undo").click()
    button(page, "Undo").click()
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    button(page, "Settings").click()
    assert settings_of() == [False, False]
    settings.get_by_role("checkbox", name="Saved").check()
    button(page, "Close").click()
    align_again(page)
    expect(names(page)).to_have_text(["Re-timed", "Saved"])


def test_a_hidden_mine_row_lets_an_identical_saved_row_show(serve, page):
    edit(page, shifted(serve))
    align_again(page)
    button(page, "Settings").click()
    page.get_by_role("checkbox", name="Mine").uncheck()
    expect(names(page)).to_have_text(["Re-timed", "Saved"])


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)], ids=["upright", "small", "sideways"])
def test_the_rows_cost_a_phone_little_height(serve, phone, size):
    phone.set_viewport_size({"width": size[0], "height": size[1]})
    edit(phone, shifted(serve))
    word(phone, "there").tap()
    button(phone, "Line later").tap()  # unsaved, so that Saved and Mine differ
    tools = box(phone.locator("#tools"))["height"]
    height = lambda: box(phone.locator("#track"))["height"]
    before = height()
    align_button(phone).tap()
    expect(phone.locator("#status")).to_contain_text("Aligned again")
    expect(names(phone)).to_have_text(["Re-timed", "Mine", "Saved"])
    assert height() - before <= 2 * 12
    # besides the rows of old positions, at most one row more: the count's, with Previous and Next change
    assert box(phone.locator("#tools"))["height"] - tools <= 2 * 12 + 52
    assert phone.evaluate("document.documentElement.scrollWidth") <= size[0]
    phone.evaluate("scrollTo(0, 0)")  # the list may have followed the song down
    button(phone, "Settings").tap()
    assert box(phone.get_by_role("checkbox", name="Saved"))["width"] > 0
    button(phone, "Close").tap()
    phone.screenshot(path=f"/tmp/claude-1000/s/323944260916/scratchpad/rows-{size[0]}.png")


def test_stepping_stays_at_hand_on_a_phone(serve, phone):
    app = serve(long_doc())
    app.aligner.shift = 0.3
    edit(phone, app)
    align_button(phone).tap()
    expect(summary(phone)).to_have_text("40 words moved on 40 lines, 0 by more than 0.5 s.")
    for _ in range(25):  # far down the lyrics
        button(phone, "Next change").tap()
    expect(word(phone, "word24")).to_be_in_viewport()
    for name in ("Previous change", "Next change"):
        b = box(button(phone, name))
        assert b["height"] >= 44 and b["width"] >= 44, name
        assert b["top"] >= 0 and b["bottom"] <= box(phone.locator("#tools"))["bottom"]  # with the tools, which stay
    phone.screenshot(path="/tmp/claude-1000/s/323944260916/scratchpad/stepping.png")


def test_the_panel_keeps_room_for_the_summary_and_the_list(serve, page):
    app = serve(long_doc())
    app.aligner.shift = 0.3
    edit(page, app)
    for i in range(1, 9):
        word(page, f"word{i}").click()
        button(page, "Start later").click()
    align_again(page)
    aligner = page.get_by_role("region", name="Aligner")
    assert box(aligner)["bottom"] <= box(page.get_by_role("region", name="Unsaved changes"))["top"] + 1


def version(page, line):
    """The button of a line of the lyrics that names the version the line is on."""
    return page.locator("#lines .lyric").nth(line).locator(".version")


def test_a_changed_line_has_a_button_that_switches_its_version(serve, page):
    edit(page, shifted(serve))
    expect(page.locator("#lines .version")).to_have_count(0)
    align_again(page)
    expect(page.locator("#lines .version")).to_have_text(["Re-timed"] * 4)
    version(page, 0).click()
    expect(version(page, 0)).to_have_text("Mine")
    shows(page, "there", 4.50)
    shows(page, "sing", 6.80)  # the other lines are kept
    version(page, 0).click()  # Saved is the same as Mine: not offered twice
    expect(version(page, 0)).to_have_text("Re-timed")
    shows(page, "there", 4.80)


PINNED = re.compile(r"\bp\b")


def test_switching_goes_through_the_three_versions_and_pins_the_words_moved_from_re_timed(serve, page):
    edit(page, shifted(serve))
    nudge(page, "there", "Control+ArrowRight", 2)  # 4.6 as Mine, 4.5 as Saved
    align_again(page)
    button_ = version(page, 0)
    for name, start in [("Mine", 4.60), ("Saved", 4.50), ("Re-timed", 4.80)]:
        button_.click()
        expect(button_).to_have_text(name)
        shows(page, "there", start)
        for text in ("hello", "there", "my", "friend"):
            expect(word(page, text)).to_have_class(PINNED) if name != "Re-timed" else \
                expect(word(page, text)).not_to_have_class(PINNED)
    expect(word(page, "sing")).not_to_have_class(PINNED)


def test_save_stores_the_version_each_line_is_on(serve, page):
    app = shifted(serve)
    edit(page, app)
    align_again(page)
    version(page, 0).click()
    save(page)
    assert [start for start, end in app.words()[0]] == [4.0, 4.5, 5.0, 5.5]
    assert [start for start, end in app.words()[1]] == [6.8, 7.3, 7.8, 8.3]
    assert [w.get("checked") for w in app.http.get(f"/jobs/{app.job}/timing").json()["lines"][0]["words"]] == [True] * 4
    expect(page.locator("#lines .version")).to_have_count(0)  # the comparison is over


def test_undo_takes_back_a_switch_then_the_re_time(serve, page):
    edit(page, shifted(serve))
    nudge(page, "there", "Control+ArrowRight", 2)
    align_again(page)
    version(page, 0).click()
    version(page, 0).click()  # Saved
    nudge(page, "my", "Control+ArrowRight", 1)
    word(page, "there").click()
    button(page, "Undo").click()  # the nudge: the end is the version's again
    expect(page.locator("#end")).to_have_text("4.90")
    button(page, "Undo").click()
    expect(version(page, 0)).to_have_text("Mine")
    shows(page, "there", 4.60)
    button(page, "Undo").click()
    expect(version(page, 0)).to_have_text("Re-timed")
    shows(page, "there", 4.80)
    expect(word(page, "there")).not_to_have_class(PINNED)
    button(page, "Undo").click()  # the re-time
    expect(page.locator("#lines .version")).to_have_count(0)
    shows(page, "there", 4.60)


def test_a_switch_that_would_collide_takes_the_neighbouring_line_too_and_says_so(serve, page):
    edit(page, shifted(serve, by=-1.0))  # "friend", 5.5 as Mine, is where "sing" now starts
    align_again(page)
    expect(page.locator("#lines .also").nth(0)).to_have_text("Also switches sing, along, with, me")
    version(page, 0).click()
    expect(version(page, 0)).to_have_text("Mine")
    expect(version(page, 1)).to_have_text("Mine")
    shows(page, "sing", 6.50)
    expect(word(page, "sing")).to_have_class(PINNED)
    button(page, "Undo").click()
    shows(page, "sing", 5.50)
    expect(version(page, 1)).to_have_text("Re-timed")


def test_words_new_to_the_lyrics_keep_their_re_timed_timing(serve, page):
    edit(page, shifted(serve))
    retype(page, "hello there", "oh hello there")
    expect(page.locator("#status")).to_contain_text("Aligned again")
    version(page, 0).click()
    shows(page, "oh", 0.50)
    shows(page, "hello", 4.00)
    expect(word(page, "oh")).not_to_have_class(PINNED)


def test_a_version_that_does_not_fit_around_the_new_words_is_not_offered(serve, page):
    edit(page, shifted(serve))
    retype(page, "hello there", "hello oh there")  # "oh" comes out where "there" was
    expect(page.locator("#status")).to_contain_text("Aligned again")
    expect(version(page, 0)).to_be_disabled()
    expect(page.locator("#lines .also").nth(0)).to_have_text("Cannot switch: too close to the new words")


def test_once_a_line_is_switched_its_re_timed_positions_are_a_row(serve, page):
    edit(page, shifted(serve))
    align_again(page)
    version(page, 0).click()
    expect(names(page)).to_have_text(["Now", "Re-timed", "Mine"])
    word(page, "there").click()
    assert [4.8, 5.3] == seconds(page, "retimed", "there")
    version(page, 0).click()
    expect(names(page)).to_have_text(["Re-timed", "Mine"])


def test_only_the_lines_a_re_time_changed_have_a_button(serve, page, monkeypatch):
    monkeypatch.setattr(vad, "pauses", lambda *a: make_doc()["pauses"])  # the ends come out as the save's do
    app = serve()
    app.aligner.shift = 0
    edit(page, app)
    align_again(page)
    save(page)  # what is stored now is what aligning again gives
    nudge(page, "there", "Control+ArrowRight", 2)
    align_again(page)
    expect(page.locator("#lines .version")).to_have_count(1)
    expect(version(page, 0)).to_be_visible()


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (1280, 800)], ids=["upright", "small", "desk"])
def test_the_line_buttons_stand_at_the_left_of_their_words(serve, phone, size):
    phone.set_viewport_size({"width": size[0], "height": size[1]})
    edit(phone, shifted(serve, by=-1.0))
    align_button(phone).tap()
    expect(phone.locator("#status")).to_contain_text("Aligned again")
    expect(version(phone, 0)).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth") <= size[0]
    for i in range(4):
        left = box(version(phone, i))["right"]
        for w in phone.locator("#lines .line").nth(i).locator("button").all():
            assert box(w)["left"] >= left - 0.5
    phone.screenshot(path=f"/tmp/claude-1000/s/323944260916/scratchpad/versions-{size[0]}.png")


def test_switching_a_line_clears_the_marks_of_the_words_it_moves_and_undo_gives_them_back(serve, page):
    edit(page, shifted(serve))
    align_again(page)
    word(page, "there").click()
    press(page, "w")
    version(page, 0).click()
    expect(word(page, "there")).not_to_have_attribute("aria-description", re.compile("marked wrong"))
    button(page, "Undo").click()
    expect(word(page, "there")).to_have_attribute("aria-description", re.compile("marked wrong"))


# Shifted a second earlier, line 1 is taken along when line 0 goes to Mine, and stays there until switched itself.
ROUND_TRIPS = {"one line": (0.3, (0, 0)), "with a neighbour": (-1.0, (0, 0, 1))}


def try_and_go_back(serve, page, trip, before=lambda: None):
    by, lines = ROUND_TRIPS[trip]
    edit(page, shifted(serve, by=by))
    align_again(page)
    before()
    for line in lines:
        version(page, line).click()
    expect(page.locator("#lines .version")).to_have_text(["Re-timed"] * 4)


@pytest.mark.parametrize("trip", ROUND_TRIPS)
def test_trying_a_version_and_going_back_lists_nothing(serve, page, trip):
    try_and_go_back(serve, page, trip)
    expect(page.locator("#changes li")).to_have_count(0)


@pytest.mark.parametrize("trip, text", [("one line", "there"), ("with a neighbour", "sing")])
def test_trying_a_version_and_going_back_keeps_the_marks(serve, page, trip, text):
    def mark():
        word(page, text).click()
        press(page, "w")

    try_and_go_back(serve, page, trip, mark)
    expect(word(page, text)).to_have_attribute("aria-description", re.compile("marked wrong"))


def test_a_switch_that_replaces_an_edit_made_since_the_re_time_says_so(serve, page):
    edit(page, shifted(serve))
    align_again(page)
    status = page.locator("#status")
    version(page, 1).click()  # nothing of theirs on this line
    expect(status).not_to_contain_text("Replaced")
    nudge(page, "there", "Control+ArrowRight", 1)  # 4.85
    version(page, 0).click()
    expect(status).to_have_text("Replaced your edit of there. Undo brings it back.")
    button(page, "Undo").click()
    shows(page, "there", 4.85)
    expect(status).not_to_contain_text("Replaced")
