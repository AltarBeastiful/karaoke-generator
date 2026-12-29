"""Align again, on the preview page in a real browser, with a stubbed aligner."""
import re

from karaoke import align

from .test_browser import (  # noqa: F401  (the fixtures)
    browser, button, drag_block, edit, expect, expect_filled, flags_left, flagged_doc, nudge, page, phone, press,
    save, save_button, seek, selected, serve, status, tap_at, total, unsaved, warns_before_leaving, word, make_doc,
)


def align_button(page):
    return page.get_by_role("button", name="Align again")


def cancel_button(page):
    return page.get_by_role("button", name="Cancel")


def past_the_warning(page):
    """Where aligning first warns of hand edits not pinned: go on without pinning them."""
    warning = page.get_by_role("dialog", name="Align again")
    if warning.is_visible():
        warning.get_by_role("button", name="Align anyway").click()


def align_again(page):
    align_button(page).click()
    past_the_warning(page)
    expect(status(page)).to_contain_text("Aligned again")


def shows(page, text, start):
    word(page, text).click()
    # after a re-time, how far it moved the word follows
    expect(selected(page)).to_have_text(re.compile(rf"^{text}: {start:.2f} s"))


def test_the_result_is_unsaved_and_one_undo_takes_it_back(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    press(page, "p")  # pinned at 4.55, not saved
    align_again(page)
    assert app.aligner.asked[-1][1] == {1: 4.55}
    shows(page, "there", 4.55)
    shows(page, "my", 5.10)
    expect(total(page)).to_have_text("15 unsaved changes")
    # what aligning did is not listed: the earlier edit still is, as before
    expect(unsaved(page)).to_have_text(["there start 4.50 → 4.55 s, end 4.90 → 5.10 s"])
    assert app.words()[0][2][0] == 5.0  # nothing stored

    button(page, "Undo").click()
    shows(page, "my", 5.00)
    shows(page, "there", 4.55)  # the earlier edit is kept
    expect(total(page)).to_have_text("1 unsaved change")
    expect(unsaved(page)).to_have_text(["there start 4.50 → 4.55 s"])
    button(page, "Undo").click()  # the pin
    button(page, "Undo").click()
    expect(total(page)).to_have_text("No unsaved changes")


def test_saving_the_result_stores_it_with_hand_set_ends_of_pinned_words(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    press(page, "Control+Shift+ArrowLeft", 2)  # its end, set by hand and not saved
    press(page, "p")
    align_again(page)
    save(page)
    assert app.words()[0][:3] == [(4.1, 4.5), (4.5, 4.8), (5.1, 5.6)]
    stored = app.http.get(f"/jobs/{app.job}/timing").json()["lines"][0]["words"]
    assert [bool(w.get("end_set")) for w in stored[:3]] == [False, True, False]
    expect(total(page)).to_have_text("No unsaved changes")
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    shows(page, "my", 5.10)


def test_edits_on_top_of_the_result_undo_back_to_it(serve, page):
    edit(page, serve())
    align_again(page)
    nudge(page, "my", "Control+ArrowRight", 1)
    button(page, "Undo").click()
    shows(page, "my", 5.10)
    word(page, "hello").click()
    expect(page.locator("#end")).to_have_text("4.60")  # the result's end, not the stored 4.40
    page.on("dialog", lambda d: d.accept())
    button(page, "Discard").click()
    expect(total(page)).to_have_text("No unsaved changes")
    shows(page, "my", 5.00)
    expect(page.locator("#end")).to_have_text("5.40")


def test_the_word_buttons_wait_from_the_start_with_no_word_selected(serve, page):
    app = serve()
    edit(page, app)
    app.aligner.gate.clear()
    align_button(page).click()
    for name in ("Start word now", "Start line now", "Move word here", "Line earlier", "Line later",
                 "Start earlier", "Start later", "End earlier", "End later", "Mark", "Pin"):
        expect(button(page, name)).to_be_disabled()
        expect(button(page, name)).to_have_attribute("title", "Aligning again: back when it is done")
    app.aligner.gate.set()
    expect(button(page, "Pin")).to_have_attribute("title", "Select a word first")


def test_editing_is_locked_while_it_runs_and_playback_is_not(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    app.aligner.gate.clear()
    align_button(page).click()
    expect(status(page)).to_contain_text("50 % Aligning…")
    for name in ("Start word now", "Start line now", "Line later", "Start later", "Pin", "Undo", "Align again"):
        expect(button(page, name)).to_be_disabled()
    expect(save_button(page)).to_be_disabled()
    # off only until the result is in, which is told apart from a button with nothing to do
    why = "Aligning again: back when it is done"
    for name in ("Start word now", "Pin", "Align again", "Edit lyrics"):
        expect(button(page, name)).to_have_attribute("title", why)
    expect(button(page, "Fix marked")).not_to_have_attribute("title", why)  # no word is marked
    expect(page).to_have_title("50 % Aligning… · Karaoke preview")
    tap_at(page, 9.0)
    press(page, "l")
    press(page, "Control+ArrowRight")
    press(page, "Shift+ArrowRight")
    press(page, "Control+Shift+ArrowRight")
    expect(selected(page)).to_have_text("there: 4.50 s")
    expect(page.locator("#end")).to_have_text("4.90")
    expect(button(page, "Replay line")).to_be_enabled()
    assert warns_before_leaving(page)
    app.aligner.gate.set()
    expect(status(page)).to_contain_text("Aligned again")
    expect(cancel_button(page)).to_be_hidden()
    expect(button(page, "Line later")).to_be_enabled()
    expect(button(page, "Align again")).not_to_have_attribute("title", why)
    expect(page).to_have_title("Karaoke preview")
    # one with nothing to do says what it lacks
    expect(button(page, "Fix marked")).to_have_attribute("title", "Mark a word first")


def test_a_run_that_ends_while_the_tab_is_hidden_is_told_in_its_title(serve, page):
    app = serve()
    edit(page, app)
    app.aligner.gate.clear()
    align_button(page).click()
    expect(status(page)).to_contain_text("50 % Aligning…")
    page.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => true})")
    app.aligner.gate.set()
    expect(page).to_have_title("✓ Aligned · Karaoke preview")
    expect(page).to_have_title("Karaoke preview")  # it blinks
    expect(page).to_have_title("✓ Aligned · Karaoke preview")
    page.evaluate("delete document.hidden; dispatchEvent(new Event('visibilitychange'))")
    expect(page).to_have_title("Karaoke preview")


def test_no_word_is_moved_far_while_it_runs(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    app.aligner.gate.clear()
    align_button(page).click()
    expect(status(page)).to_contain_text("50 % Aligning…")
    expect(button(page, "Move word here")).to_be_disabled()
    seek(page, 6.0)
    drag_block(page, "there", 1.0)  # it scrolls the timeline, as a drag on the background does
    expect(selected(page)).to_have_text("there: 4.50 s")
    expect(total(page)).to_have_text("No unsaved changes")
    app.aligner.gate.set()
    expect(status(page)).to_contain_text("Aligned again")
    expect(button(page, "Move word here")).to_be_enabled()


def test_cancel_gives_the_editor_back_as_it_was(serve, page):
    app = serve()
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 1)
    app.aligner.gate.clear()
    align_button(page).click()
    past_the_warning(page)
    cancel_button(page).click()
    expect(status(page)).to_have_text("Aligning again was cancelled. Nothing was changed.")
    expect(total(page)).to_have_text("1 unsaved change")
    expect(save_button(page)).to_be_enabled()
    expect(align_button(page)).to_be_enabled()


def test_a_failure_says_why_and_changes_nothing(serve, page):
    app = serve()
    app.aligner.error = align.AlignmentError("the words do not fit after “there”")
    edit(page, app)
    align_button(page).click()
    expect(status(page)).to_have_text("Not aligned: the words do not fit after “there”. Nothing was changed.")
    expect(total(page)).to_have_text("No unsaved changes")
    expect(align_button(page)).to_be_enabled()


def test_unsure_words_are_flagged_and_old_flags_go(serve, page):
    app = serve(flagged_doc())  # "there" and "sing" are flagged
    app.aligner.flags = {2: ["split_across_pause"]}
    edit(page, app)
    align_again(page)
    expect(flags_left(page)).to_have_text("3 words left to check")  # "my", and two words now held into silence
    press(page, "Enter")
    expect(selected(page)).to_contain_text("my: 5.10 s")
    button(page, "Undo").click()
    expect(flags_left(page)).to_have_text("2 words left to check")


def test_a_page_reloaded_while_it_runs_waits_and_shows_the_result(serve, page):
    app = serve()
    edit(page, app)
    app.aligner.gate.clear()
    align_button(page).click()
    expect(status(page)).to_contain_text("50 % Aligning…")  # the server has it
    page.on("dialog", lambda d: d.accept())  # leaving warns
    page.reload()
    page.get_by_role("button", name="Edit timing").click()
    expect(status(page)).to_contain_text("Aligning")
    expect(align_button(page)).to_be_disabled()
    app.aligner.gate.set()
    expect(status(page)).to_contain_text("Aligned again")
    expect(total(page)).to_have_text("15 unsaved changes")


def test_while_the_lines_differ_the_preview_shows_them_as_saved(serve, page):
    app = serve()
    words = " ".join(w["text"] for line in make_doc()["lines"] for w in line["words"])
    (app.store.dir(app.job) / "lyrics_used.txt").write_text(words + "\n")  # one line: split again, elsewhere
    edit(page, app)
    lines = page.locator("#lines .line")
    expect(lines).to_have_count(4)
    align_again(page)
    expect(lines).not_to_have_count(4)
    page.get_by_role("button", name="Back to preview").click()
    expect(page.locator("#as-saved")).to_have_text("The preview shows the karaoke as last saved.")
    seek(page, 4.0)
    expect(page.locator(".l").first).to_have_text("hello there my friend")
    page.get_by_role("button", name="Edit timing").click()
    button(page, "Undo").click()
    expect(lines).to_have_count(4)


def test_align_again_works_on_a_phone(serve, phone):
    app = serve()
    edit(phone, app)
    align_button(phone).tap()
    expect(status(phone)).to_contain_text("Aligned again")
    button(phone, "Undo").tap()
    expect(status(phone)).to_be_visible()


def test_reverting_a_listed_word_takes_along_neighbours_that_aligning_moved(serve, page):
    app = serve()
    app.aligner.shift = 0.5
    edit(page, app)
    nudge(page, "there", "Control+ArrowRight", 2)  # 4.60
    align_again(page)  # "hello" 4.50, "there" 5.00
    entry = page.locator("#changes li")
    expect(entry).to_have_count(1)
    expect(entry.locator(".also")).to_contain_text("Also reverts hello")
    entry.get_by_role("button", name="Revert there").click()
    shows(page, "there", 4.50)
    shows(page, "hello", 4.00)
