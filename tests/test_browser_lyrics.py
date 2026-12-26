"""Edit lyrics, on the preview page in a real browser, with a stubbed aligner."""
from karaoke import align

from .test_browser import (  # noqa: F401  (the fixtures)
    browser, button, edit, expect, page, phone, press, save, save_button, seek, selected, serve, status, total,
    unsaved, warns_before_leaving, word, make_doc,
)

LYRICS = ("hello there my friend\nsing along with me\n\nsecond part begins\nand then it ends")


def box(page):
    return page.get_by_role("textbox", name="Lyrics")


def open_box(page):
    button(page, "Edit lyrics").click()


def test_the_box_holds_the_lyrics_and_space_types_there(serve, page):
    edit(page, serve())
    open_box(page)
    expect(box(page)).to_have_value(LYRICS)
    box(page).press("End")
    box(page).press_sequentially(" s l?")
    box(page).press("Enter")
    assert " s l?\n" in box(page).input_value()
    assert page.evaluate("document.getElementById('au').paused")


def retype(page, old, new):
    """Open the box, change `old` to `new` in its text, and apply that."""
    open_box(page)
    text = box(page).input_value()
    assert old in text
    box(page).fill(text.replace(old, new, 1))
    button(page, "Apply").click()


def apply(page, old, new):
    retype(page, old, new)
    expect(status(page)).to_contain_text("Aligned again")


def aligned(serve, page):
    """An editor on a karaoke whose times are as the aligner gives them: only the lyrics change them from here."""
    app = serve({**make_doc(), "pauses": []})  # as the aligner finds them in the silent test vocals
    app.aligner.shift = 0
    edit(page, app)
    button(page, "Align again").click()
    save(page)
    return app


def lines(page):
    return page.locator("#lines .line")


def shows(page, text, start):
    word(page, text).click()
    expect(selected(page)).to_have_text(f"{text}: {start:.2f} s")


def test_closing_or_applying_the_same_text_does_nothing(serve, page):
    app = serve()
    edit(page, app)
    open_box(page)
    box(page).fill("something else")
    button(page, "Close").click()
    expect(box(page)).to_be_hidden()
    open_box(page)
    expect(box(page)).to_have_value(LYRICS)
    box(page).fill("  hello there  my friend \nsing along with me\n\n\nsecond part begins\nand then it ends\n")
    button(page, "Apply").click()
    expect(box(page)).to_be_hidden()
    expect(total(page)).to_have_text("No unsaved changes")
    assert not app.aligner.asked


def test_added_and_removed_words_are_counted_and_listed_and_one_undo_takes_them_back(serve, page):
    app = aligned(serve, page)
    apply(page, "hello there my friend", "hello out there friend")
    assert app.aligner.asked[-1][0][0] == ["hello", "out", "there", "friend"]
    expect(lines(page).first).to_have_text("helloouttherefriend")
    expect(total(page)).to_have_text("4 unsaved changes")  # the two, and the ends of the words before each
    entry = page.locator("#changes li")
    expect(entry).to_have_count(1)
    expect(entry.locator(".name")).to_have_text("Lyrics changed: 1 added, 1 removed, 2 changed")
    expect(unsaved(page)).to_have_text(
        ["hello end 4.50 → 4.20 s", "out added at 4.20 s", "there end 5.00 → 5.50 s", "my removed"])
    expect(entry.get_by_role("button", name="Revert")).to_have_count(0)
    expect(word(page, "out")).to_have_class("w f c")  # flagged, and unsaved
    assert warns_before_leaving(page)

    button(page, "Undo").click()
    expect(total(page)).to_have_text("No unsaved changes")
    expect(word(page, "my")).to_be_visible()
    expect(word(page, "out")).to_have_count(0)
    shows(page, "there", 4.50)
    open_box(page)
    expect(box(page)).to_have_value(LYRICS)


def test_saving_stores_the_new_lyrics_and_a_reload_shows_them(serve, page):
    app = aligned(serve, page)
    apply(page, "and then it ends", "and then it ends\n\noh yeah")
    save(page)
    expect(total(page)).to_have_text("No unsaved changes")
    stored = app.http.get(f"/jobs/{app.job}/timing").json()["lines"]
    assert [w["text"] for w in stored[-1]["words"]] == ["oh", "yeah"]
    assert not any("was" in w or "was_saved" in w for line in stored for w in line["words"])
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    expect(lines(page)).to_have_count(5)
    open_box(page)
    expect(box(page)).to_have_value(LYRICS + "\n\noh yeah")
    button(page, "Close").click()
    apply(page, "\n\noh yeah", "")  # and they can be taken out again
    expect(page.locator("#changes .name")).to_have_text("Lyrics changed: 2 removed, 1 changed")
    save(page)
    assert len(app.words()) == 4


def test_unchanged_words_keep_pin_and_end(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    press(page, "Control+ArrowRight")
    press(page, "Control+Shift+ArrowLeft")  # its end, set by hand
    press(page, "p")  # pinned at 4.55
    apply(page, "hello there", "well hello there")
    assert app.aligner.asked[-1][1] == {2: 4.55}
    shows(page, "there", 4.55)
    expect(page.locator("#end")).to_have_text("4.85")


def test_the_preview_shows_the_lyrics_as_saved_until_saved(serve, page):
    app = serve()
    edit(page, app)
    apply(page, "hello there my friend", "hello you")
    page.get_by_role("button", name="Back to preview").click()
    expect(page.locator("#as-saved")).to_have_text("The preview shows the karaoke as last saved.")
    seek(page, 4.0)
    expect(page.locator(".l").first).to_have_text("hello there my friend")
    seek(page, 6.0)  # sung, as it was saved
    expect(page.locator(".l").first.locator("span").last).to_have_attribute("style", "--fill: 100%;")


def test_new_line_breaks_alone_can_be_saved(serve, page):
    aligned(serve, page)
    apply(page, "me\n\nsecond", "me\nsecond")  # the words and their times stay as they are
    expect(total(page)).to_have_text("1 unsaved change")
    expect(page.locator("#changes li")).to_have_text("Lines and sections changed")
    expect(save_button(page)).to_be_enabled()
    save(page)
    expect(total(page)).to_have_text("No unsaved changes")


def test_refused_lyrics_say_why_and_the_text_is_kept(serve, page):
    app = serve()
    edit(page, app)
    typed = "[Chorus]\n" + "la " * 80
    open_box(page)
    box(page).fill(typed)
    button(page, "Apply").click()
    expect(status(page)).to_contain_text("Not aligned: line too long")
    expect(total(page)).to_have_text("No unsaved changes")
    open_box(page)
    expect(box(page)).to_have_value(typed)


def test_a_failure_or_a_cancel_keeps_the_text_even_over_a_reload(serve, page):
    app = serve()
    app.aligner.error = align.AlignmentError("the words do not fit")
    edit(page, app)
    retype(page, "friend", "fiend")
    expect(status(page)).to_contain_text("the words do not fit")
    open_box(page)
    expect(box(page)).to_have_value(LYRICS.replace("friend", "fiend"))
    button(page, "Close").click()

    app.aligner.error = None
    app.aligner.gate.clear()
    retype(page, "fiend", "fried")
    expect(status(page)).to_contain_text("50 % Aligning…")
    expect(button(page, "Edit lyrics")).to_be_disabled()
    page.on("dialog", lambda d: d.accept())  # leaving warns
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    button(page, "Cancel").click()
    expect(status(page)).to_contain_text("cancelled")
    open_box(page)
    expect(box(page)).to_have_value(LYRICS.replace("friend", "fried"))
    box(page).fill(LYRICS)  # back to the lyrics as they are: nothing to keep
    button(page, "Apply").click()
    open_box(page)
    expect(box(page)).to_have_value(LYRICS)


def test_a_page_reloaded_while_new_lyrics_are_aligned_takes_the_result(serve, page):
    app = aligned(serve, page)
    apply(page, "hello", "oh hello")  # unsaved: the page that comes back does not have it
    app.aligner.gate.clear()
    retype(page, "my friend", "friend")
    expect(status(page)).to_contain_text("50 % Aligning…")
    page.on("dialog", lambda d: d.accept())
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    app.aligner.gate.set()
    expect(status(page)).to_contain_text("Aligned again. Check")
    expect(lines(page).first).to_have_text("ohhellotherefriend")
    expect(page.locator("#changes .name")).to_contain_text("Lyrics changed: 1 added, 1 removed")
    open_box(page)
    expect(box(page)).to_have_value(LYRICS.replace("hello", "oh hello").replace("my ", ""))
    button(page, "Close").click()
    button(page, "Undo").click()
    expect(total(page)).to_have_text("No unsaved changes")
    expect(lines(page).first).to_have_text("hellotheremyfriend")


def test_a_word_put_back_is_the_saved_one_again(serve, page):
    aligned(serve, page)
    apply(page, "my friend", "friend")
    apply(page, "there friend", "there my friend")
    expect(total(page)).to_have_text("No unsaved changes")
    button(page, "Undo").click()
    expect(unsaved(page).filter(has_text="removed")).to_have_text(["my removed"])
    button(page, "Undo").click()
    expect(total(page)).to_have_text("No unsaved changes")


def test_discard_brings_back_the_saved_lyrics(serve, page):
    aligned(serve, page)
    apply(page, "my friend", "your friend")
    word(page, "your").click()
    press(page, "Control+ArrowRight")
    page.on("dialog", lambda d: d.accept())
    button(page, "Discard").click()
    expect(total(page)).to_have_text("No unsaved changes")
    expect(lines(page).first).to_have_text("hellotheremyfriend")
    expect(selected(page)).to_have_text("Select a word to fix its timing.")


def test_after_a_failed_render_the_new_lyrics_are_still_unsaved(serve, page):
    app = aligned(serve, page)
    app.render_error = "no room"
    apply(page, "my friend", "friend")
    save_button(page).click()
    expect(status(page)).to_contain_text("Render failed")
    expect(unsaved(page).filter(has_text="removed")).to_have_text(["my removed"])
    apply(page, "there friend", "there dear friend")
    save_button(page).click()
    expect(status(page)).to_contain_text("Render failed")
    apply(page, "dear friend", "friend")  # lines unlike the server's, which hold a word never saved
    page.get_by_role("button", name="Back to preview").click()
    seek(page, 4.3)
    expect(page.locator(".l").first).to_have_text("hello there dear friend")
    page.get_by_role("button", name="Edit timing").click()
    app.render_error = None
    save(page)
    expect(total(page)).to_have_text("No unsaved changes")
    assert len(app.words()[0]) == 3


def test_new_lyrics_on_a_phone(serve, phone):
    app = serve()
    edit(phone, app)
    button(phone, "Edit lyrics").tap()
    box(phone).fill(LYRICS + " now")
    button(phone, "Apply").tap()
    expect(status(phone)).to_contain_text("Aligned again")
    expect(word(phone, "now")).to_be_visible()


def test_a_revert_that_would_take_a_word_just_added_is_disabled(serve, page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    aligned(serve, page)
    word(page, "friend").click()
    press(page, "Control+Shift+ArrowLeft", 5)
    press(page, "p")
    word(page, "sing").click()
    press(page, "Control+ArrowLeft", 18)
    press(page, "p")
    save(page)
    word(page, "sing").click()
    press(page, "Control+ArrowRight", 10)
    press(page, "Control+Shift+ArrowLeft", 8)
    apply(page, "sing along", "oh sing along")
    assert not errors
    neighbour = page.locator("#changes li").filter(has_text="Too close to the new lyrics")
    expect(neighbour.get_by_role("button", name="Revert")).to_be_disabled()


def failed_apply(serve, page):
    """An editor whose Apply of "fiend" for "friend" has failed, with the aligner working again."""
    app = aligned(serve, page)
    app.aligner.error = align.AlignmentError("the words do not fit")
    retype(page, "friend", "fiend")
    expect(status(page)).to_contain_text("the words do not fit")
    app.aligner.error = None
    return app


def box_is_fresh(page):
    open_box(page)
    expect(box(page)).to_have_value(LYRICS)


def test_save_drops_the_text_of_a_failed_apply(serve, page):
    failed_apply(serve, page)
    word(page, "there").click()
    press(page, "Control+ArrowRight")
    save(page)
    box_is_fresh(page)


def test_discard_drops_the_text_of_a_failed_apply(serve, page):
    failed_apply(serve, page)
    word(page, "there").click()
    press(page, "Control+ArrowRight")
    page.on("dialog", lambda d: d.accept())
    button(page, "Discard").click()
    box_is_fresh(page)


def test_aligning_again_drops_the_text_of_a_failed_apply(serve, page):
    failed_apply(serve, page)
    button(page, "Align again").click()
    expect(status(page)).to_contain_text("Aligned again")
    box_is_fresh(page)
