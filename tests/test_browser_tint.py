"""The selected word's entry in the list of unsaved changes."""
from playwright.sync_api import expect

from .test_browser import (box, browser, button, edit, long_doc, page, phone, press, serve,  # noqa: F401
                           unsaved, word)


def entries(page):
    return page.locator("#changes li")


def tinted(page):
    return page.locator("#changes li[aria-current]")


def background(locator):
    return locator.evaluate("e => getComputedStyle(e).backgroundColor")


def test_the_selected_words_entry_is_tinted(serve, page):
    edit(page, serve())
    for text in ("there", "sing"):
        word(page, text).click()
        press(page, "Control+ArrowRight")
    expect(entries(page)).to_have_count(2)
    expect(tinted(page)).to_have_count(1)
    expect(tinted(page)).to_contain_text("sing")
    word(page, "there").click()
    expect(tinted(page)).to_have_count(1)
    expect(tinted(page)).to_contain_text("there")
    plain = entries(page).filter(has_text="sing")
    assert background(tinted(page)) != background(plain)
    assert background(tinted(page).locator(".word")) != background(plain.locator(".word"))
    word(page, "hello").click()  # unchanged
    expect(tinted(page)).to_have_count(0)


def test_an_entry_of_several_words_is_tinted_for_any_of_them_and_for_a_stretch(serve, page):
    edit(page, serve())
    word(page, "along").click()
    press(page, "Shift+ArrowRight")  # its whole line: one entry
    word(page, "there").click()
    press(page, "Control+ArrowRight")
    expect(entries(page)).to_have_count(2)
    for text in ("sing", "with"):
        word(page, text).click()
        expect(tinted(page)).to_contain_text("along")
    # a stretch: the entry of the selected word, the one it ends on
    word(page, "there").click()
    word(page, "with").click(modifiers=["Control"])
    expect(tinted(page)).to_have_count(1)
    expect(tinted(page)).to_contain_text("along")


def in_list(page, locator):
    """Whether the top of `locator` is within what the list of changes shows."""
    view, at = box(page.locator("#changes")), box(locator)
    return view["top"] - 1 <= at["top"] < view["bottom"] - 8


def change_words(page, numbers):
    for i in numbers:
        word(page, f"word{i}").click()
        button(page, "Start later").click()


def test_the_list_scrolls_to_the_tinted_entry_and_the_page_does_not(serve, page):
    edit(page, serve(long_doc()))
    change_words(page, range(1, 9))
    assert in_list(page, tinted(page))  # the entry just made, at the end of a long list
    for text in ("word1", "word8"):
        page.evaluate("scrollTo(0, 100)")
        word(page, text).dispatch_event("click")  # a click that does not scroll to its button first
        expect(tinted(page)).to_contain_text(text)
        assert in_list(page, tinted(page))
        assert page.evaluate("scrollY") == 100
    # the list stays where the user scrolled it until another word is selected
    page.locator("#changes").evaluate("e => e.scrollTop = 0")
    button(page, "Start later").click()
    assert page.locator("#changes").evaluate("e => e.scrollTop") == 0


def test_a_phone_has_the_tint_when_the_list_is_opened(serve, phone):
    edit(phone, serve(long_doc()))
    change_words(phone, range(1, 9))
    word(phone, "word7").click()
    phone.locator("#count").click()
    expect(tinted(phone)).to_be_visible()
    expect(tinted(phone)).to_contain_text("word7")
    assert in_list(phone, tinted(phone))
