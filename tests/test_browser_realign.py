"""Aligning a hand-fixed song again, in a real browser: the warning, Pin my edits and stepping through changes."""
import re

from .test_browser import (  # noqa: F401  (the fixtures)
    browser, button, drag, drag_block, edit, expect, nudge, page, press, save, selected, serve, word,
)
from .conftest import make_doc
from .test_browser_align import align_button, status
from .test_browser_compare import by_the_rule
from .test_browser_lyrics import box, retype
from .test_browser_pin_changed import pin_changed, pinned


def warning(page):
    return page.get_by_role("dialog", name="Align again")


def answer(page, name):
    warning(page).get_by_role("button", name=name).click()


def test_with_hand_edits_not_pinned_it_first_says_how_many_and_cancel_runs_nothing(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    align_button(page).click()
    expect(warning(page)).to_contain_text("1 word you edited by hand is not pinned.")
    answer(page, "Cancel")
    expect(warning(page)).to_be_hidden()
    expect(align_button(page)).to_be_enabled()
    nudge(page, "friend", "Control+ArrowRight", 1)
    align_button(page).click()
    expect(warning(page)).to_contain_text("2 words you edited by hand are not pinned.")
    press(page, "Escape")
    expect(warning(page)).to_be_hidden()
    assert app.aligner.asked == []
    expect(pinned(page)).to_have_count(0)


def test_pin_them_and_align_is_the_default(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    align_button(page).click()
    expect(warning(page).get_by_role("button", name="Pin them and align")).to_be_focused()
    press(page, "Enter")
    expect(status(page)).to_contain_text("Aligned again")
    assert app.aligner.asked[-1][1] == {1: 4.55}
    expect(pinned(page)).to_have_text(["there"])


def test_align_anyway_aligns_without_pins(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 3)
    align_button(page).click()
    answer(page, "Align anyway")
    expect(status(page)).to_contain_text("Aligned again")
    assert app.aligner.asked[-1][1] == {}


def test_with_no_hand_edit_it_runs_at_once(serve, page):
    app = serve()
    edit(page, app)
    align_button(page).click()
    expect(status(page)).to_contain_text("Aligned again")
    expect(warning(page)).to_be_hidden()


def test_it_says_when_the_second_aligner_did_not_run(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_ECHORA_CMD", "no-such-echora")
    app = serve()
    edit(page, app)
    align_button(page).click()
    expect(status(page)).to_contain_text("Aligned again")
    expect(status(page)).to_contain_text("Echora did not run: ")
    expect(status(page)).to_contain_text("Word ends are estimates.")


def test_saved_hand_edits_count_and_pin_my_edits_pins_them(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)  # its start
    word(page, "friend").click()
    drag(page, "end", 0.2)  # its end only
    save(page)
    for reload in (False, True):  # as the save left the page, and as a page opened later has it
        if reload:
            edit(page, app)
        align_button(page).click()
        expect(warning(page)).to_contain_text("2 words you edited by hand are not pinned.")
        answer(page, "Cancel")
    pin_changed(page).click()
    expect(pinned(page)).to_have_text(["there", "friend"])
    expect(pin_changed(page)).to_be_disabled()
    align_button(page).click()
    expect(status(page)).to_contain_text("Aligned again")


def test_pushed_words_are_not_counted_also_once_a_re_time_has_taken_their_mark_off(serve, page):
    app = serve()
    edit(page, app)
    button(page, "Zoom out").click(click_count=2)
    word(page, "and").click()
    drag_block(page, "and", 0.7)  # pushes "then" along
    save(page)
    edit(page, app)
    align_button(page).click()
    expect(warning(page)).to_contain_text("1 word you edited by hand is not pinned.")
    answer(page, "Align anyway")
    expect(status(page)).to_contain_text("Aligned again")
    save(page)
    edit(page, app)
    # "then" was only pushed, and aligning has since replaced the time "and" was given
    expect(pin_changed(page)).to_be_disabled()


def test_words_moved_only_by_a_re_time_or_a_switch_of_version_are_not_counted(serve, page):
    app = serve()
    app.aligner.shift = 0.3
    edit(page, app)
    align_button(page).click()
    expect(status(page)).to_contain_text("Aligned again")
    expect(pin_changed(page)).to_be_disabled()
    page.locator("#lines .lyric").first.locator(".version").click()  # back to Mine
    expect(pin_changed(page)).to_be_disabled()
    save(page)
    edit(page, app)
    expect(pin_changed(page)).to_be_disabled()


def test_new_lyrics_ask_first_too_and_cancel_keeps_what_was_typed(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    retype(page, "my friend", "your friend")
    expect(warning(page)).to_contain_text("1 word you edited by hand is not pinned.")
    answer(page, "Cancel")
    assert app.aligner.asked == []
    button(page, "Edit lyrics").click()
    expect(box(page)).to_have_value(re.compile("your friend"))


def change(page):
    return page.locator("#moved")


def test_previous_and_next_change_go_through_starts_and_ends_biggest_first(serve, page):
    doc = by_the_rule()
    doc["lines"][1]["words"][3]["end"] = 12.5  # "me": only its end will change, to 13.0
    app = serve(doc)
    app.aligner.shift = 0
    app.aligner.old[1] = 4.8  # "there" starts 0.30 s later, and "hello" ends at it
    app.aligner.old[5] = 6.8  # "along" 0.20 s earlier, and "sing" ends at it
    app.aligner.old[6] = 7.6  # "with" 0.10 s later, and "along" ends at it
    edit(page, app)
    align_button(page).click()
    expect(page.locator("#summary")).to_have_text("6 words moved on 2 lines, 0 by more than 0.5 s.")
    expect(change(page)).to_have_count(0)
    stops = [("me", "end +0.50 s"), ("hello", "end +0.30 s"), ("there", "start +0.30 s"), ("sing", "end −0.20 s"),
             ("along", "start −0.20 s, end +0.10 s"), ("with", "start +0.10 s")]
    for name, said in stops + stops[:1]:  # round again
        button(page, "Next change").click()
        expect(selected(page)).to_contain_text(f"{name}: ")
        expect(change(page)).to_have_text(said)
        expect(word(page, name)).to_be_in_viewport()
        expect(page.locator("#block")).to_contain_text(name)
    button(page, "Previous change").click()
    expect(change(page)).to_have_text("start +0.10 s")
    word(page, "my").click()  # not among the changes
    expect(change(page)).to_have_count(0)
    button(page, "Previous change").click()
    expect(selected(page)).to_contain_text("with: ")


def test_words_moved_as_a_group_are_hand_edits_also_those_pushed_before(serve, page):
    for move in ("nudge", "drag"):
        app = serve()
        edit(page, app)
        button(page, "Zoom out").click(click_count=2)
        word(page, "and").click()
        drag_block(page, "and", 0.7)  # pushes "then" along
        if move == "nudge":
            nudge(page, "then", "Shift+ArrowRight", 1)  # its whole line
        else:
            word(page, "and").click()
            word(page, "then").click(modifiers=["Control"])
            drag_block(page, "then", 0.3)
        save(page)
        edit(page, app)
        pin_changed(page).click()
        expect(pinned(page).filter(has_text="then")).to_have_count(1)


def test_a_refused_alignment_takes_the_pins_back(serve, page):
    app = serve()
    app.aligner.error = RuntimeError("no model")
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    align_button(page).click()
    answer(page, "Pin them and align")
    expect(status(page)).to_contain_text("Nothing was changed")
    expect(pinned(page)).to_have_count(0)
    expect(pin_changed(page)).to_be_enabled()


def test_a_saved_hand_time_that_aligning_replaced_is_no_longer_a_hand_edit(serve, page):
    app = serve()
    app.aligner.shift = 0.3
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    save(page)
    align_button(page).click()
    answer(page, "Align anyway")
    expect(status(page)).to_contain_text("Aligned again")
    expect(pin_changed(page)).to_be_disabled()  # before the save
    save(page)
    edit(page, app)
    expect(pin_changed(page)).to_be_disabled()


def test_hand_edits_saved_elsewhere_under_other_lyrics_are_not_laid_on_this_pages_words(serve, page):
    app = serve()
    app.aligner.error = RuntimeError("no model")
    edit(page, app)
    doc = app.http.get(f"/jobs/{app.job}/timing").json()
    words = doc["lines"][0]["words"]
    words[1]["start"] = 4.55
    words.insert(0, {"text": "oh", "start": 3.5, "end": 3.9, "flags": []})
    assert app.http.put(f"/jobs/{app.job}/timing", json=doc).status_code == 202
    expect(pin_changed(page)).to_be_disabled()
    align_button(page).click()
    expect(status(page)).to_contain_text("Nothing was changed")  # the page has read the stored timing
    expect(pin_changed(page)).to_be_disabled()
