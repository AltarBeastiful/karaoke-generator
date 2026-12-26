"""Marking words on the preview page, in a real browser."""
import pytest
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    browser, button, edit, expect_playing_from, flagged_doc, flags_left, page, phone, press, seek, selected, serve,
    total, warns_before_leaving, word,
)

MARKED = "marked"


def marked(page):
    """The words of the lyrics that are marked, in song order."""
    return page.locator(f'#lines button[aria-description*="{MARKED}"]')


def playing_at(page, t):
    """The song as if it were playing and had got to `t`, held there so that a press is timed exactly."""
    if page.evaluate("!document.body.classList.contains('edit')"):  # the sing-along player
        expect(page.locator("#toggle")).to_be_enabled()
        page.evaluate("""t => {
            singPlayer.play();
            Object.defineProperty(singPlayer, 'paused', {configurable: true, get: () => false});
            Object.defineProperty(singPlayer, 'time', {configurable: true, get: () => t, set() {}});
            Object.defineProperty(singPlayer, 'heard', {configurable: true, get: () => t});  // what is marked by
        }""", t)
        return
    page.wait_for_function("document.querySelector('#au').readyState > 0")
    page.evaluate("""t => {
        const au = document.querySelector('#au');
        Object.defineProperty(au, 'paused', {configurable: true, get: () => false});
        Object.defineProperty(au, 'currentTime', {configurable: true, get: () => t, set() {}});
        au.dispatchEvent(new Event('play'));
    }""", t)


def told(page):
    """What the page says of the last press."""
    return page.locator("#told")


@pytest.mark.parametrize("rate, text", [("100%", "there"), ("50%", "my")])
def test_w_marks_the_word_sung_half_a_second_of_listening_ago_while_playing(serve, page, rate, text):
    edit(page, serve())
    button(page, rate).click()
    playing_at(page, 5.3)  # "there" is sung from 4.5 s, "my" from 5 s
    press(page, "w")
    expect(marked(page)).to_have_text([text])
    expect(told(page)).to_have_text(f"Marked “{text}”")


def test_a_press_in_a_silence_marks_the_last_word_sung_and_one_before_the_first_word_nothing(serve, page):
    edit(page, serve())
    playing_at(page, 4.3)  # 3.8 s was before "hello"
    button(page, "Mark").click()
    expect(marked(page)).to_have_count(0)
    expect(told(page)).to_be_empty()
    playing_at(page, 11)  # between the sections
    button(page, "Mark").click()
    expect(marked(page)).to_have_text(["me"])


def test_a_second_press_while_playing_leaves_the_word_marked(serve, page):
    edit(page, serve())
    playing_at(page, 5.2)
    press(page, "w", 2)
    button(page, "Mark").click()
    expect(marked(page)).to_have_text(["there"])


def test_marking_while_the_song_really_plays(serve, page):
    edit(page, serve())
    seek(page, 10)
    button(page, "Play").click()
    button(page, "Mark").click()
    expect(marked(page)).to_have_text(["me"])
    expect(button(page, "Pause")).to_be_visible()  # not stopped


def test_the_preview_marks_and_says_which_word(serve, page):
    page.goto(serve().player)
    expect(button(page, "Mark")).to_be_disabled()  # paused, with no word selected
    playing_at(page, 5.2)
    under = button(page, "Mark").bounding_box()
    assert under["y"] >= page.locator("#stage").bounding_box()["y"] + page.locator("#stage").bounding_box()["height"]
    assert under["y"] + under["height"] <= page.locator("#sing").bounding_box()["y"]
    press(page, "w")
    expect(told(page)).to_have_text("Marked “there”")
    for height in (720, 390):  # also a short window, held sideways
        page.set_viewport_size({"width": 1280, "height": height})
        said = told(page).bounding_box()
        assert said["y"] + said["height"] <= page.locator("#sing").bounding_box()["y"]
    button(page, "Edit timing").click()
    expect(marked(page)).to_have_text(["there"])


def test_the_mark_button_is_beside_play_in_the_editor(serve, page):
    edit(page, serve())
    mark, play = button(page, "Mark").bounding_box(), button(page, "Play").bounding_box()
    assert abs(mark["y"] - play["y"]) < 1 and 0 <= mark["x"] - (play["x"] + play["width"]) < 12
    expect(button(page, "Mark").locator("kbd")).to_have_text("W")


@pytest.mark.parametrize("mode", ["preview", "editor"])
def test_a_phone_has_a_large_mark_button_with_no_key(serve, phone, mode):
    app = serve()
    if mode == "editor":
        edit(phone, app)
    else:
        phone.goto(app.player)
    expect(phone.locator("kbd:visible")).to_have_count(0)
    playing_at(phone, 5.2)
    size = button(phone, "Mark").bounding_box()
    assert size["height"] >= 52 and size["width"] >= 70
    button(phone, "Mark").tap()
    expect(told(phone)).to_have_text("Marked “there”")
    seen = told(phone).bounding_box()
    covered = button(phone, "Mark").bounding_box()
    assert (seen["y"] + seen["height"] <= covered["y"] or seen["y"] >= covered["y"] + covered["height"])


def test_the_button_and_w_mark_and_unmark_the_selected_word(serve, page):
    edit(page, serve())
    expect(button(page, "Mark")).to_be_disabled()
    word(page, "there").click()
    button(page, "Mark").click()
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


def stored(app):
    """The words of the stored karaoke that are marked."""
    doc = app.http.get(f"/jobs/{app.job}/timing").json()
    return [w["text"] for line in doc["lines"] for w in line["words"] if w.get("marked")]


def shows_stored(page, app, *texts):
    """Wait until these are the words stored as marked."""
    for _ in range(200):
        if stored(app) == list(texts):
            return
        page.wait_for_timeout(20)
    assert stored(app) == list(texts)


def test_a_mark_is_stored_at_once_and_is_no_unsaved_change(serve, page):
    app = serve()
    writes = []
    page.on("request", lambda r: r.method == "PUT" and writes.append(r.url))
    edit(page, app)
    word(page, "there").click()
    press(page, "w")
    shows_stored(page, app, "there")
    expect(total(page)).to_have_text("No unsaved changes")
    expect(button(page, "Save")).to_be_disabled()
    expect(button(page, "Undo")).to_be_disabled()
    assert not warns_before_leaving(page)
    assert all("/marks" in url for url in writes)  # no save, so no render

    page.reload()
    button(page, "Edit timing").click()
    expect(marked(page)).to_have_text(["there"])
    word(page, "there").click()
    button(page, "Unmark").click()
    shows_stored(page, app)
    page.reload()
    button(page, "Edit timing").click()
    expect(word(page, "there")).to_be_visible()
    expect(marked(page)).to_have_count(0)


def test_a_mark_made_while_a_render_runs_is_stored(serve, page):
    app = serve()
    edit(page, app)
    app.gate.clear()
    word(page, "friend").click()
    press(page, "Control+ArrowRight")
    button(page, "Save").click()
    expect(page.locator("#status")).to_contain_text("Rendering the new video")
    word(page, "there").click()
    page.evaluate("au.pause()")  # the nudge replays the line, and a playing song is marked where it is
    press(page, "w")
    shows_stored(page, app, "there")
    app.gate.set()
    expect(page.locator("#status")).to_contain_text("New video ready")
    assert stored(app) == ["there"]


def mark_elsewhere(app, mark=(), unmark=()):
    """Set and take off marks as another device would."""
    doc = app.http.get(f"/jobs/{app.job}/timing").json()
    words = [w["text"] for line in doc["lines"] for w in line["words"]]
    named = lambda texts: [[words.index(t), t] for t in texts]
    r = app.http.put(f"/jobs/{app.job}/marks", json={"mark": named(mark), "unmark": named(unmark)})
    assert r.status_code == 204, r.text


def hold_saves(page):
    held = []
    page.route("**/timing*", lambda route: held.append(route) if route.request.method == "PUT" else route.continue_())
    return held


def arrives(page, held):
    for _ in range(200):
        if held:
            return
        page.wait_for_timeout(20)
    assert held


def test_a_mark_made_while_a_save_is_on_its_way_is_stored_at_once_and_stays(serve, page):
    app = serve()
    held = hold_saves(page)
    edit(page, app)
    word(page, "there").click()
    press(page, "w")
    shows_stored(page, app, "there")
    press(page, "Control+ArrowRight")  # which clears the mark, for the save to store
    button(page, "Save").click()
    arrives(page, held)
    page.evaluate("au.pause()")
    press(page, "w")  # marked again, before the save has arrived
    word(page, "me").click()
    press(page, "w")
    shows_stored(page, app, "there", "me")  # without waiting for it
    held[0].continue_()
    expect(page.locator("#status")).to_contain_text("New video ready")
    shows_stored(page, app, "there", "me")


def test_a_mark_made_while_new_lyrics_are_being_saved_is_stored_after_them(serve, page):
    app = serve()
    held = hold_saves(page)
    edit(page, app)
    button(page, "Edit lyrics").click()
    box = page.locator("#lyrics textarea")
    box.fill("oh " + box.input_value())
    page.locator("#lyrics-apply").click()
    expect(page.locator("#status")).to_contain_text("Aligned again")
    button(page, "Save").click()
    arrives(page, held)
    word(page, "there").click()
    press(page, "w")
    page.wait_for_timeout(300)
    assert stored(app) == []  # the words' places change with this save
    held[0].continue_()
    shows_stored(page, app, "there")


def test_a_save_leaves_alone_the_marks_set_and_taken_off_elsewhere(serve, page):
    app = serve()
    mark_elsewhere(app, ["hello"])
    edit(page, app)
    expect(marked(page)).to_have_text(["hello"])
    word(page, "me").click()
    press(page, "w")
    shows_stored(page, app, "hello", "me")
    mark_elsewhere(app, mark=["there"], unmark=["hello", "me"])
    word(page, "friend").click()
    press(page, "Control+ArrowRight")
    button(page, "Save").click()
    expect(page.locator("#status")).to_contain_text("New video ready")
    assert stored(app) == ["there"]


def test_a_page_stale_after_new_lyrics_does_not_mark_another_word_and_says_so(serve, page):
    app = serve()
    edit(page, app)
    doc = app.http.get(f"/jobs/{app.job}/timing").json()
    doc["lines"][1]["words"].insert(0, {"text": "oh", "start": 6.2, "end": 6.4})
    assert app.http.put(f"/jobs/{app.job}/timing", json=doc).status_code == 202
    word(page, "sing").click()
    press(page, "w")
    expect(page.locator("#status")).to_contain_text("Mark not saved: “sing”")
    expect(page.locator("#status")).to_contain_text("Reload")
    assert stored(app) == []
    word(page, "there").click()  # still where it was: stored, though the other still is not
    press(page, "w")
    shows_stored(page, app, "there")
    expect(page.locator("#status")).to_contain_text("Mark not saved: “sing”")


def test_reverting_a_move_from_the_list_gives_the_mark_back(serve, page):
    app = serve()
    edit(page, app)
    word(page, "there").click()
    press(page, "w")
    press(page, "Control+ArrowRight")
    page.evaluate("au.pause()")
    expect(marked(page)).to_have_count(0)
    button(page, "Revert there").click()
    expect(marked(page)).to_have_text(["there"])
    expect(total(page)).to_have_text("No unsaved changes")
    button(page, "Undo").click()  # the move is back, and the word dealt with
    expect(marked(page)).to_have_count(0)


def test_reverting_keeps_a_mark_set_after_the_move(serve, page):
    edit(page, serve())
    word(page, "there").click()
    press(page, "Control+ArrowRight")
    page.evaluate("au.pause()")
    press(page, "w")
    button(page, "Revert there").click()
    expect(marked(page)).to_have_text(["there"])


def test_the_person_is_told_when_a_mark_could_not_be_stored_and_the_next_one_tries_again(serve, page):
    app = serve()
    page.route("**/marks*", lambda route: route.fulfill(status=500, json={"detail": "disk full"}))
    page.goto(app.player)
    playing_at(page, 5.2)
    button(page, "Mark").click()
    expect(page.locator("#preview-status")).to_have_text("Mark not saved: disk full. It will be tried again.")
    expect(page.locator("#preview-status")).to_be_visible()
    page.unroute("**/marks*")
    playing_at(page, 6.2)
    button(page, "Mark").click()
    shows_stored(page, app, "there", "friend")
    expect(page.locator("#preview-status")).to_be_empty()


@pytest.mark.parametrize("back", ["Undo", "Discard"])
def test_a_cleared_mark_is_stored_as_cleared_only_on_save(serve, page, back):
    app = serve()
    edit(page, app)
    page.on("dialog", lambda d: d.accept())
    word(page, "there").click()
    press(page, "w")
    shows_stored(page, app, "there")
    press(page, "Control+ArrowRight")
    page.evaluate("au.pause()")
    expect(marked(page)).to_have_count(0)
    assert stored(app) == ["there"]
    button(page, back).first.click()
    expect(marked(page)).to_have_text(["there"])

    word(page, "there").click()
    press(page, "p")
    button(page, "Save").click()
    expect(page.locator("#status")).to_contain_text("New video ready")
    assert stored(app) == []


def test_a_mark_on_a_word_not_yet_saved_is_stored_with_the_next_save(serve, page):
    app = serve()
    edit(page, app)
    button(page, "Edit lyrics").click()
    box = page.locator("#lyrics textarea")
    box.fill("oh " + box.input_value())
    page.locator("#lyrics-apply").click()
    expect(page.locator("#status")).to_contain_text("Aligned again")
    word(page, "oh").click()
    press(page, "w")
    word(page, "there").click()
    press(page, "w")
    shows_stored(page, app, "there")  # the saved word at once
    expect(marked(page)).to_have_text(["oh", "there"])
    button(page, "Save").click()
    expect(page.locator("#status")).to_contain_text("New video ready")
    assert stored(app) == ["oh", "there"]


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


def test_marking_a_pinned_word_leaves_it_pinned(serve, page):
    edit(page, serve())
    word(page, "there").click()
    button(page, "Pin").click()
    press(page, "w")
    expect(marked(page)).to_have_text(["there"])
    expect(button(page, "Unpin")).to_be_visible()
    press(page, "w")
    expect(marked(page)).to_have_count(0)
    expect(button(page, "Unpin")).to_be_visible()
    press(page, "w")
    button(page, "Undo").click()  # the pinning, which was the one edit
    expect(total(page)).to_have_text("No unsaved changes")
    expect(marked(page)).to_have_text(["there"])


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
    button(phone, "Mark").tap()
    expect(marked(phone)).to_have_text(["there"])


def test_the_question_mark_says_how_to_fix_a_song(serve, page):
    edit(page, serve())
    help = page.get_by_role("dialog", name="How to fix a song")
    expect(help).to_be_hidden()
    button(page, "How to fix a song").click()
    expect(help).to_contain_text("Mark every word that is still off")
    expect(help).to_contain_text("without stopping")
    press(page, "w")  # the editing keys wait while it is read
    expect(marked(page)).to_have_count(0)
    press(page, "Escape")
    expect(help).to_be_hidden()


def test_enter_goes_through_marked_and_flagged_words_from_the_selected_one_and_round(serve, page):
    edit(page, serve(flagged_doc()))  # "there" and "sing" are flagged
    for text in ("hello", "me", "there"):  # "there" is both: it is visited once
        word(page, text).click()
        press(page, "w")
    expect(flags_left(page)).to_have_text("4 words left to check")
    word(page, "hello").click()
    for said in ("there: 4.50 s", "sing: 6.50 s", "me: ", "hello: 4.00 s", "there: 4.50 s"):
        press(page, "Enter")
        expect(selected(page)).to_contain_text(said)


def test_going_to_a_word_plays_its_line_as_replay_line_does(serve, page):
    edit(page, serve(flagged_doc()))
    press(page, "Enter")  # "there", whose line starts at 4 s
    expect_playing_from(page, 3.0)
    press(page, "Enter")  # "sing", whose line starts at 6.5 s
    expect_playing_from(page, 5.5)


@pytest.mark.parametrize("by", ["button", "Enter"])
def test_from_the_preview_next_to_check_opens_the_editor_on_the_word(serve, page, by):
    page.goto(serve(flagged_doc()).player)
    expect(button(page, "Next to check")).to_be_enabled()
    button(page, "Next to check").click() if by == "button" else press(page, "Enter")
    expect(button(page, "← Back to preview")).to_be_visible()
    expect(selected(page)).to_have_text("there: 4.50 s")
    expect(word(page, "there")).to_be_in_viewport()
    expect_playing_from(page, 3.0)


def test_with_nothing_to_check_enter_in_the_preview_is_left_alone(serve, page):
    page.goto(serve().player)
    expect(button(page, "Edit timing")).to_be_enabled()
    expect(button(page, "Next to check")).to_be_disabled()
    button(page, "Edit timing").focus()
    press(page, "Enter")  # presses the focused button, as it always did
    expect(button(page, "← Back to preview")).to_be_visible()
    expect(selected(page)).to_have_text("Select a word to fix its timing.")


def preview_with_changes(serve, page):
    """The preview with something to check and something to save."""
    edit(page, serve(flagged_doc()))
    word(page, "friend").click()
    press(page, "Control+ArrowRight")
    page.evaluate("au.pause()")
    button(page, "← Back to preview").click()


def test_enter_on_save_in_the_preview_saves(serve, page):
    preview_with_changes(serve, page)
    page.locator("#preview-save").focus()
    press(page, "Enter")
    expect(page.locator("#preview-status")).to_contain_text("New video ready")
    expect(button(page, "Edit timing")).to_be_visible()  # still the preview


def test_enter_on_discard_in_the_preview_discards(serve, page):
    preview_with_changes(serve, page)
    page.on("dialog", lambda d: d.accept())
    page.locator("#preview-discard").focus()
    press(page, "Enter")
    expect(page.locator("#preview-discard")).to_be_hidden()
    expect(button(page, "Edit timing")).to_be_visible()


@pytest.mark.parametrize("focused, shown", [("Edit timing", None), ("Mark", "sing"), ("Next to check", "sing")])
def test_enter_in_the_preview_with_a_button_focused(serve, page, focused, shown):
    preview_with_changes(serve, page)
    if focused == "Mark":
        playing_at(page, 5.2)  # it can be focused only while the song plays, with no word selected
        page.evaluate("document.getElementById('preview-save').blur()")
    button(page, focused).focus()
    expect(button(page, focused)).to_be_focused()
    press(page, "Enter")
    expect(button(page, "← Back to preview")).to_be_visible()
    if shown:  # next to check, not what the button does
        expect(selected(page)).to_contain_text(shown)
        expect(marked(page)).to_have_count(0)
    else:  # the button was pressed: the editor, on the word selected before
        expect(selected(page)).to_contain_text("friend")


@pytest.mark.parametrize("size", [(320, 568), (360, 640), (390, 844), (568, 320), (667, 375)],
                         ids=["320", "360", "390", "568-sideways", "667-sideways"])
def test_a_phones_mark_and_next_buttons_are_larger_than_its_other_bottom_buttons(serve, phone, size):
    phone.set_viewport_size({"width": size[0], "height": size[1]})
    edit(phone, serve(flagged_doc()))
    sizes = phone.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#actions button')].map(b => {
        const r = b.getBoundingClientRect();
        const seen = [r.top + 2, r.bottom - 2].every(y => b.contains(document.elementFromPoint(r.left + r.width / 2, y)));
        return [b.id, {width: r.width, height: r.height, left: r.left, right: r.right, bottom: r.bottom, seen,
                       fits: b.scrollWidth <= b.clientWidth + 1}];
    }))""")
    large = [sizes.pop("mark-word"), sizes.pop("next")]
    play = sizes.pop("play")  # large too
    assert len(sizes) == 9
    for one in large:
        assert one["width"] >= 44 and one["height"] >= 44
        for id, other in sizes.items():
            assert one["width"] * one["height"] > 1.3 * other["width"] * other["height"], id
    for id, b in (sizes | {"mark-word": large[0], "next": large[1], "play": play}).items():
        assert b["left"] >= 0 and b["right"] <= size[0] and b["bottom"] <= size[1] and b["fits"] and b["seen"], id
        if size[0] >= 360:
            assert b["width"] >= 44 and b["height"] >= 44, id


def test_next_to_check_is_beside_mark_in_both_views(serve, page):
    page.goto(serve(flagged_doc()).player)
    for view in ("preview", "editor"):
        expect(button(page, "Next to check")).to_have_count(1)
        next_, mark = button(page, "Next to check").bounding_box(), button(page, "Mark").bounding_box()
        assert abs(next_["y"] - mark["y"]) < 1 and 0 <= next_["x"] - (mark["x"] + mark["width"]) < 12, view
        expect(button(page, "Next to check").locator("kbd")).to_have_text("Enter")
        if view == "preview":
            button(page, "Edit timing").click()


@pytest.mark.parametrize("mode", ["preview", "editor"])
def test_a_phone_has_a_large_next_to_check_button_with_no_key(serve, phone, mode):
    app = serve(flagged_doc())
    if mode == "editor":
        edit(phone, app)
    else:
        phone.goto(app.player)
    expect(button(phone, "Next to check")).to_be_enabled()
    expect(phone.locator("kbd:visible")).to_have_count(0)
    size = button(phone, "Next to check").bounding_box()
    assert size["height"] >= 52 and size["width"] >= 70
    mark = button(phone, "Mark").bounding_box()
    assert abs(size["y"] - mark["y"]) < 1 and 0 <= size["x"] - (mark["x"] + mark["width"]) < 12
    button(phone, "Next to check").tap()
    expect(selected(phone)).to_have_text("there: 4.50 s")
