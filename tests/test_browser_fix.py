"""Fix marked on the preview page, in a real browser, with a stand-in for the AI command."""
from .test_browser import (  # noqa: F401  (the fixtures)
    browser, button, edit, expect, page, phone, press, save, serve, total, warns_before_leaving, word,
)
from .test_browser_align import cancel_button, shows
from .test_browser_compare import names
from .test_browser_mark import mark_elsewhere, marked, shows_stored, stored
from .test_fix_marked import ai  # noqa: F401  (the fixture)


def fix_button(page):
    return button(page, "Fix marked")


def mark(page, *texts):
    for text in texts:
        word(page, text).click()
        press(page, "w")


def status(page):
    return page.locator("#status")


def test_marked_words_move_are_pinned_and_compared_and_the_rest_stay_marked(serve, page, ai):
    app = serve()
    edit(page, app)
    expect(fix_button(page)).to_be_disabled()
    mark(page, "there", "my")
    ai.fixes([1, 4.7], [3, 5.8])  # "friend" is not marked, and "my" gets no answer
    fix_button(page).click()

    expect(status(page)).to_contain_text("Fixed 1 of 2 marked words")
    expect(status(page)).to_contain_text("use Move word here on it, then Align again")
    shows(page, "there", 4.70)
    shows(page, "friend", 5.50)
    expect(button(page, "Unpin")).to_have_count(0)
    shows(page, "there", 4.70)
    expect(button(page, "Unpin")).to_be_visible()
    expect(marked(page)).to_have_text(["my"])
    expect(names(page)).to_have_text(["Re-timed", "Mine"])
    expect(page.locator("#summary")).to_have_text("2 words moved on 1 line, 0 by more than 0.5 s.")  # "hello" ends later
    expect(page.locator("#changes li")).to_have_count(0)  # the summary stands in for an entry
    assert app.words()[0][1][0] == 4.5  # nothing stored
    assert app.aligner.asked == []

    button(page, "Undo").click()
    shows(page, "there", 4.50)
    expect(marked(page)).to_have_text(["there", "my"])
    expect(total(page)).to_have_text("No unsaved changes")


def test_switching_the_line_back_and_saving(serve, page, ai):
    app = serve()
    edit(page, app)
    mark(page, "there")
    ai.fixes([1, 4.7])
    fix_button(page).click()
    expect(status(page)).to_contain_text("Fixed 1 marked word. Check")
    expect(fix_button(page)).to_be_disabled()
    line = page.locator("#lines .version")
    line.click()
    shows(page, "there", 4.50)
    line.click()
    shows(page, "there", 4.70)
    save(page)
    expect(status(page)).to_contain_text("New video ready")
    assert app.words()[0][1][0] == 4.7


def test_a_line_switched_back_has_its_mark_again_and_a_save_keeps_it(serve, page, ai):
    app = serve()
    edit(page, app)
    mark(page, "there")
    ai.fixes([1, 4.7])
    fix_button(page).click()
    expect(status(page)).to_contain_text("Fixed 1 marked word. Check")
    expect(marked(page)).to_have_count(0)
    assert stored(app) == ["there"]  # until the result is saved
    line = page.locator("#lines .version")
    line.click()
    shows(page, "there", 4.50)
    expect(marked(page)).to_have_text(["there"])
    line.click()
    expect(marked(page)).to_have_count(0)
    line.click()
    button(page, "Undo").click()  # that switch
    expect(marked(page)).to_have_count(0)
    line.click()
    word(page, "hello").click()
    press(page, "Control+ArrowRight")  # something to save
    save(page)
    expect(status(page)).to_contain_text("New video ready")
    assert stored(app) == ["there"]


def test_saving_the_result_stores_the_moved_words_as_unmarked(serve, page, ai):
    app = serve()
    edit(page, app)
    mark(page, "there", "my")
    ai.fixes([1, 4.7])
    fix_button(page).click()
    expect(status(page)).to_contain_text("Fixed 1 of 2 marked words")
    save(page)
    expect(status(page)).to_contain_text("New video ready")
    assert stored(app) == ["my"]


def test_when_no_marked_word_moves_nothing_changes(serve, page, ai):
    edit(page, serve())
    mark(page, "there")
    ai.fixes()
    fix_button(page).click()

    expect(status(page)).to_contain_text("No marked word moved")
    expect(status(page)).to_contain_text("Move word here")
    expect(marked(page)).to_have_text(["there"])
    expect(total(page)).to_have_text("No unsaved changes")
    expect(button(page, "Undo")).to_be_disabled()


def test_a_marked_pinned_word_is_unpinned_only_if_it_moves(serve, page, ai):
    edit(page, serve())
    for text in ("there", "my"):
        word(page, text).click()
        button(page, "Pin").click()
        press(page, "w")
    ai.fixes([1, 4.7])
    fix_button(page).click()

    expect(status(page)).to_contain_text("Fixed 1 of 2 marked words")
    shows(page, "there", 4.70)
    expect(button(page, "Unpin")).to_be_visible()  # pinned where the AI put it
    expect(marked(page)).to_have_text(["my"])
    shows(page, "my", 5.00)
    expect(button(page, "Unpin")).to_be_visible()


def test_it_is_shown_while_it_runs_and_can_be_cancelled(serve, page, ai):
    edit(page, serve())
    mark(page, "there")
    ai.fixes([1, 4.7])
    ai.hold()
    fix_button(page).click()

    expect(status(page)).to_contain_text("Fixing marked words")
    expect(fix_button(page)).to_be_disabled()
    expect(button(page, "Align again")).to_be_disabled()
    assert warns_before_leaving(page)
    cancel_button(page).click()
    expect(status(page)).to_contain_text("cancelled. Nothing was changed")
    expect(marked(page)).to_have_text(["there"])
    shows(page, "there", 4.50)
    expect(fix_button(page)).to_be_enabled()


def test_an_ai_that_cannot_be_reached_is_named_and_nothing_changes(serve, page, monkeypatch):
    monkeypatch.setenv("KARAOKE_LLM_CMD", "no-such-review-command")
    edit(page, serve())
    mark(page, "there")
    fix_button(page).click()

    expect(status(page)).to_have_text(
        "Not fixed: AI review command not found: no-such-review-command. Nothing was changed.")
    expect(marked(page)).to_have_text(["there"])
    expect(total(page)).to_have_text("No unsaved changes")


def test_a_page_reloaded_while_it_runs_takes_the_result_and_marks_what_did_not_move(serve, page, ai):
    app = serve()
    edit(page, app)
    mark(page, "there", "my")
    shows_stored(page, app, "there", "my")
    ai.fixes([1, 4.7])
    ai.hold()
    with page.expect_response(lambda r: r.request.method == "POST" and "/align" in r.url):  # it has the request
        fix_button(page).click()
    page.on("dialog", lambda d: d.accept())  # it warns before leaving
    page.reload()
    button(page, "Edit timing").click()
    expect(status(page)).to_contain_text("Fixing marked words")
    ai.release()

    expect(status(page)).to_contain_text("Fixed 1 of 2 marked words")
    expect(marked(page)).to_have_text(["my"])
    shows(page, "there", 4.70)
    button(page, "Undo").click()
    expect(marked(page)).to_have_text(["there", "my"])


def reload_while_it_runs(page, start):
    with page.expect_response(lambda r: r.request.method == "POST" and "/align" in r.url):  # it has the request
        start.click()
    page.on("dialog", lambda d: d.accept())  # it warns before leaving


def test_a_page_reloaded_while_it_runs_keeps_the_marks_changed_elsewhere_since(serve, page, ai):
    app = serve()
    edit(page, app)
    mark(page, "there", "my")
    shows_stored(page, app, "there", "my")
    ai.fixes([1, 4.7])
    ai.hold()
    reload_while_it_runs(page, fix_button(page))
    mark_elsewhere(app, mark=["me"], unmark=["my"])  # "me" was not asked for
    page.reload()
    button(page, "Edit timing").click()
    ai.release()
    expect(status(page)).to_contain_text("Fixed 1 of 2 marked words")
    expect(marked(page)).to_have_text(["me"])
    button(page, "Save").click()
    expect(status(page)).to_contain_text("New video ready")
    assert stored(app) == ["me"]


def test_a_page_reloaded_while_it_aligns_again_keeps_the_marks_changed_elsewhere_since(serve, page):
    app = serve()
    edit(page, app)
    mark(page, "there", "my")
    shows_stored(page, app, "there", "my")
    word(page, "hello").click()
    press(page, "p")
    app.aligner.gate.clear()
    app.aligner.shift = 0.3
    reload_while_it_runs(page, button(page, "Align again"))
    mark_elsewhere(app, mark=["me"], unmark=["there"])
    page.reload()
    button(page, "Edit timing").click()
    app.aligner.gate.set()
    expect(status(page)).to_contain_text("Aligned again")
    expect(marked(page)).to_have_text(["my", "me"])
    button(page, "Save").click()
    expect(status(page)).to_contain_text("New video ready")
    assert stored(app) == ["my", "me"]


def test_a_mark_cleared_before_aligning_again_stays_cleared_on_a_reloaded_page(serve, page):
    app = serve()
    edit(page, app)
    mark(page, "there")
    shows_stored(page, app, "there")
    press(page, "p")  # pinned, which clears the mark until undone
    app.aligner.gate.clear()
    app.aligner.shift = 0.3
    reload_while_it_runs(page, button(page, "Align again"))
    page.reload()
    button(page, "Edit timing").click()
    app.aligner.gate.set()
    expect(status(page)).to_contain_text("Aligned again")
    expect(marked(page)).to_have_count(0)
    button(page, "Undo").click()
    expect(marked(page)).to_have_text(["there"])


def test_a_phone_has_the_button_above_the_lyrics(serve, phone, ai):
    edit(phone, serve())
    word(phone, "there").tap()
    button(phone, "Mark").tap()
    ai.fixes([1, 4.7])
    fix_button(phone).tap()
    expect(status(phone)).to_contain_text("Fixed 1 marked word")
