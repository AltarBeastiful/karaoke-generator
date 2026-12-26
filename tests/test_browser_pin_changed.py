"""Pin my edits: pinning at once the words moved by hand, in a real browser."""
import re

from .test_browser import (  # noqa: F401  (the fixtures)
    browser, button, drag, drag_block, edit, expect, nudge, page, phone, pins, press, save, serve, total, unsaved, word,
)
from .test_browser_align import align_again, align_button, past_the_warning, status
from .test_browser_fix import fix_button, mark, reload_while_it_runs
from .test_fix_marked import ai  # noqa: F401  (the fixture)

PINNED = re.compile(r"\bpinned\b")


def pin_changed(page):
    return page.get_by_role("button", name="Pin my edits")


def pinned(page):
    """The words of the lyrics that are pinned, in song order."""
    return page.locator('#lines button[aria-description*="pinned"]')


def test_it_pins_the_words_moved_by_hand_in_any_way_and_not_those_pushed_and_undo_takes_it_back(serve, page):
    app = serve()
    edit(page, app)
    button(page, "Zoom out").click(click_count=2)  # the whole of a line is within the view
    nudge(page, "there", "Control+ArrowRight", 1)  # its start
    word(page, "friend").click()
    drag(page, "end", 0.2)  # its end only
    nudge(page, "sing", "Shift+ArrowRight", 1)  # the whole line
    word(page, "and").click()
    drag_block(page, "and", 0.7)  # pushes "then" along
    expect(word(page, "then")).to_have_attribute("aria-description", "unsaved change")

    pin_changed(page).click()
    moved = ["there", "friend", "sing", "along", "with", "me", "and"]
    expect(pinned(page)).to_have_text(moved)
    expect(pin_changed(page)).to_be_disabled()
    expect(pin_changed(page)).to_have_attribute("title", "No word moved by hand to pin")

    button(page, "Undo").click()  # one step
    expect(pinned(page)).to_have_count(0)
    expect(pin_changed(page)).to_be_enabled()
    pin_changed(page).click()
    save(page)
    assert pins(app) == moved


def test_it_pins_the_words_of_a_stretched_stretch(serve, page):
    edit(page, serve())
    word(page, "second").click()
    word(page, "begins").click(modifiers=["Control"])
    drag(page, "end", 0.3)
    pin_changed(page).click()
    expect(pinned(page)).to_have_text(["second", "part", "begins"])


def test_it_leaves_what_align_again_moved_but_not_what_was_then_moved_by_hand(serve, page):
    edit(page, serve())
    nudge(page, "there", "Control+ArrowLeft", 1)  # by hand, but aligning again moves it on
    align_again(page)
    expect(pin_changed(page)).to_be_disabled()
    nudge(page, "my", "Control+ArrowRight", 1)
    pin_changed(page).click()
    expect(pinned(page)).to_have_text(["my"])


def test_it_is_off_while_words_are_re_timed(serve, page):
    app = serve()
    edit(page, app)
    expect(pin_changed(page)).to_be_disabled()
    nudge(page, "there", "Control+ArrowRight", 1)
    app.aligner.gate.clear()
    align_button(page).click()
    past_the_warning(page)
    expect(status(page)).to_contain_text("Aligning…")
    expect(pin_changed(page)).to_be_disabled()
    expect(pin_changed(page)).to_have_attribute("title", "Aligning again: back when it is done")
    app.aligner.gate.set()


def test_a_word_it_pins_loses_its_mark(serve, page):
    edit(page, serve())
    word(page, "there").click()
    press(page, "Control+Shift+ArrowLeft")  # an end set by hand leaves no mark behind by itself
    page.evaluate("au.pause()")
    press(page, "w")
    expect(word(page, "there")).to_have_attribute("aria-description", "marked, unsaved change")
    pin_changed(page).click()
    expect(word(page, "there")).to_have_attribute("aria-description", "pinned, unsaved change")


def test_the_changes_it_pins_are_still_listed_and_reverted_one_by_one(serve, page):
    edit(page, serve())
    nudge(page, "there", "Control+ArrowRight", 1)
    nudge(page, "ends", "Control+ArrowRight", 1)
    pin_changed(page).click()
    expect(total(page)).to_have_text("2 unsaved changes")
    expect(unsaved(page)).to_have_count(2)


def test_it_is_beside_pin_in_the_panel(serve, page):
    edit(page, serve())
    pin, changed = button(page, "Pin").bounding_box(), pin_changed(page).bounding_box()
    assert abs(pin["y"] - changed["y"]) < 1 and 0 <= changed["x"] - (pin["x"] + pin["width"]) < 12


def test_on_a_phone_it_is_with_align_again_and_not_at_the_bottom(serve, phone):
    edit(phone, serve())
    for width in (390, 320):
        phone.set_viewport_size({"width": width, "height": 844})
        pin, align = pin_changed(phone).bounding_box(), align_button(phone).bounding_box()
        assert abs(pin["y"] - align["y"]) < 1 and pin["height"] >= 44
        assert pin["x"] + pin["width"] <= width
        spilling = phone.evaluate("""[...document.querySelectorAll('#aligner .buttons button')]
            .filter(b => b.scrollWidth > b.clientWidth).map(b => b.textContent)""")
        assert spilling == []  # over its neighbour, which then cannot be pressed
        help_button = phone.get_by_role("button", name="How to fix a song").bounding_box()
        assert help_button["x"] + help_button["width"] <= width
    expect(phone.locator("#actions").get_by_role("button", name="Pin my edits")).to_have_count(0)


def test_a_page_reloaded_during_a_re_time_still_knows_what_was_moved_by_hand(serve, page, ai):
    edit(page, serve())
    nudge(page, "friend", "Control+ArrowRight", 1)  # by hand, not saved, and left alone by the fix
    page.evaluate("au.pause()")
    mark(page, "there")
    ai.fixes([1, 4.7])
    ai.hold()
    reload_while_it_runs(page, fix_button(page))
    page.reload()
    button(page, "Edit timing").click()
    ai.release()
    expect(status(page)).to_contain_text("Fixed 1 marked word")
    pin_changed(page).click()
    expect(pinned(page)).to_have_text(["there", "friend"])  # "there" is pinned by the fix
