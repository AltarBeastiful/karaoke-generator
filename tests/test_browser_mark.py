"""Marking words as wrong on the preview page, in a real browser."""
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    browser, button, edit, page, phone, press, selected, serve, total, warns_before_leaving, word,
)

MARKED = "marked wrong"


def marked(page):
    """The words of the lyrics that are marked, in song order."""
    return page.locator(f'#lines button[aria-description*="{MARKED}"]')


def test_the_button_and_w_mark_and_unmark_the_selected_word(serve, page):
    edit(page, serve())
    expect(button(page, "Mark wrong")).to_be_disabled()
    word(page, "there").click()
    button(page, "Mark wrong").click()
    expect(marked(page)).to_have_text(["there"])
    button(page, "Unmark").click()
    expect(marked(page)).to_have_count(0)
    press(page, "w")
    expect(marked(page)).to_have_text(["there"])
    press(page, "W")
    expect(marked(page)).to_have_count(0)


def shift_click(page, text):
    word(page, text).click(modifiers=["Shift"])


def test_shift_click_marks_the_words_from_the_selected_one_and_unmarks_a_marked_stretch(serve, page):
    edit(page, serve())
    word(page, "there").click()
    shift_click(page, "sing")  # on the next line
    expect(marked(page)).to_have_text(["there", "my", "friend", "sing"])
    expect(selected(page)).to_contain_text("sing")
    shift_click(page, "my")  # all marked already
    expect(marked(page)).to_have_text(["there"])
    shift_click(page, "hello")  # backwards, over one marked and some not
    expect(marked(page)).to_have_text(["hello", "there", "my"])


def test_a_mark_is_not_an_unsaved_change_nor_stored(serve, page):
    app = serve()
    bodies = []
    page.on("request", lambda r: r.method == "PUT" and bodies.append(r.post_data_json))
    edit(page, app)
    word(page, "there").click()
    press(page, "w")
    expect(total(page)).to_have_text("No unsaved changes")
    expect(button(page, "Save")).to_be_disabled()
    expect(button(page, "Undo")).to_be_disabled()
    assert not warns_before_leaving(page)

    word(page, "friend").click()
    press(page, "Control+ArrowRight")
    button(page, "Save").click()
    expect(page.locator("#status")).to_contain_text("New video ready")
    expect(marked(page)).to_have_text(["there"])  # still to be fixed
    first = bodies[0]["lines"][0]["words"][1]
    assert first["text"] == "there" and set(first) <= {"text", "start", "end", "confidence", "flags"}


def test_moving_or_pinning_a_word_clears_its_mark_and_undo_gives_it_back(serve, page):
    edit(page, serve())
    for key in ("Control+ArrowRight", "p"):
        word(page, "there").click()
        press(page, "w")
        press(page, key)
        expect(marked(page)).to_have_count(0)
        press(page, "Control+z")
        expect(marked(page)).to_have_text(["there"])
        press(page, "w")


def test_a_move_of_the_line_clears_its_marks_but_a_change_of_end_does_not(serve, page):
    edit(page, serve())
    word(page, "hello").click()
    shift_click(page, "my")
    press(page, "Control+ArrowUp")
    press(page, "Control+ArrowDown")
    expect(marked(page)).to_have_count(3)
    press(page, "Shift+ArrowRight")
    expect(marked(page)).to_have_count(0)


def test_a_word_only_pushed_out_of_the_way_keeps_its_mark(serve, page):
    edit(page, serve())
    word(page, "there").click()
    press(page, "w")
    word(page, "hello").click()
    button(page, "Play").click()
    page.evaluate("au.pause(); au.currentTime = 4.8")
    button(page, "Move here").click()
    expect(word(page, "there")).to_have_attribute("title", "4.92s")
    expect(marked(page)).to_have_text(["there"])


def test_marking_a_pinned_word_unpins_it(serve, page):
    edit(page, serve())
    word(page, "there").click()
    button(page, "Pin").click()
    press(page, "w")
    expect(marked(page)).to_have_text(["there"])
    expect(button(page, "Pin")).to_be_visible()  # no longer "Unpin"
    button(page, "Undo").click()  # the unpinning
    expect(button(page, "Unpin")).to_be_visible()
    expect(marked(page)).to_have_count(0)  # a pinned word is not a marked one


def test_the_timeline_tells_marked_words_from_flagged_ones(serve, page):
    edit(page, serve())
    word(page, "there").click()
    press(page, "w")
    block = page.locator("#block")
    expect(block).to_contain_class("x")
    word(page, "hello").click()
    expect(page.locator("#others .block.x")).to_have_text(["there"])
    expect(block).not_to_contain_class("x")


def test_a_phone_marks_with_the_button_at_the_bottom(serve, phone):
    edit(phone, serve())
    word(phone, "there").tap()
    button(phone, "Mark wrong").tap()
    expect(marked(phone)).to_have_text(["there"])


def test_the_question_mark_says_how_to_fix_a_song(serve, page):
    edit(page, serve())
    help = page.get_by_role("dialog", name="How to fix a song")
    expect(help).to_be_hidden()
    button(page, "How to fix a song").click()
    expect(help).to_contain_text("Mark every word that is still off")
    press(page, "w")  # the editing keys wait while it is read
    expect(marked(page)).to_have_count(0)
    press(page, "Escape")
    expect(help).to_be_hidden()
