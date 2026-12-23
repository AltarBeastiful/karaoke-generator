import re

import pytest

from karaoke import subtitles


def test_ass_color():
    assert subtitles.ass_color("#FFC840") == "&H0040C8FF"


def test_build_ass_karaoke_tags(doc):
    doc["duration"] = 25.0  # long enough outro for the closing title card
    ass = subtitles.build_ass(doc)
    lyric = [l for l in ass.splitlines() if ",Lyric," in l]
    assert len(lyric) == 4
    assert all(r"\kf" in l for l in lyric)
    assert "Test Song" in ass and "instrumental" not in ass  # 4.6 s break is too short for a label


def test_long_break_gets_a_label(doc):
    doc["duration"] = 40.0
    for ln in doc["lines"][2:]:
        for w in ln["words"]:
            w["start"] += 12
            w["end"] += 12
    assert "instrumental" in subtitles.build_ass(doc)


def test_karaoke_durations_match_word_times(doc):
    ass = subtitles.build_ass(doc)
    first = next(l for l in ass.splitlines() if ",Lyric," in l)
    show = first.split(",")[1]
    h, m, s = show.split(":")
    t0 = int(h) * 3600 + int(m) * 60 + float(s)
    ks = [int(x) for x in re.findall(r"\\kf?(\d+)", first)]
    # the lead-in plus all durations before the last word reach its start time
    assert abs(t0 + sum(ks[:-1]) / 100 - doc["lines"][0]["words"][-1]["start"]) < 0.03


def test_no_two_lines_share_a_slot_at_once(doc):
    # squeeze the second section right after the first
    for ln in doc["lines"][2:]:
        for w in ln["words"]:
            w["start"] -= 4.5
            w["end"] -= 4.5
    win = subtitles.line_windows(doc["lines"])
    for slot in (0, 1):
        same = sorted((s, h) for s, h, sl in win if sl == slot)
        for (s0, h0), (s1, h1) in zip(same, same[1:]):
            assert h0 <= s1


def test_braces_in_lyrics_are_escaped(doc):
    doc["lines"][0]["words"][0]["text"] = "{\\b1}hi"
    ass = subtitles.build_ass(doc)
    assert "{\\b1}hi" not in ass


def _events(ass, style):
    out = []
    for l in ass.splitlines():
        if l.startswith("Dialogue:") and f",{style}," in l:
            f = l.split(",", 9)
            t = [sum(float(x) * m for x, m in zip(v.split(":"), (3600, 60, 1))) for v in f[1:3]]
            out.append((t[0], t[1], f[9]))
    return out


def test_no_full_song_progress_bar(doc):
    _delay(doc["lines"], 20)  # a long intro, so there is a break bar
    _delay(doc["lines"][2:], 20)  # and one between the sections
    doc["duration"] = 70.0
    drawn = [l for l in subtitles.build_ass(doc).splitlines() if (r"\p1" in l or r"\clip" in l) and ",RunUp," not in l]
    assert drawn and all(",BreakBar," in l for l in drawn)
    assert all(e - s < 30 for s, e, _ in _events("\n".join(drawn), "BreakBar"))


def _delay(lines, seconds):
    for ln in lines:
        for w in ln["words"]:
            w["start"] += seconds
            w["end"] += seconds


def _bar_times(ass):
    return sorted({(round(s, 2), round(e, 2)) for s, e, _ in _events(ass, "BreakBar")})


def test_break_bar_is_full_on_the_first_word_after_the_break(doc):
    _delay(doc["lines"][2:], 12)  # silence from 8.4 to 25.0 s
    doc["duration"] = 40.0
    ass = subtitles.build_ass(doc)
    assert _bar_times(ass) == [(9.9, 23.25)]  # full at 23 s, then fading out
    assert _events(ass, "Lyric")[2][0] == 23.0  # fading in as the bar fades out, 2 s before singing


def test_no_lyrics_are_on_screen_while_the_break_bar_fills(doc):
    _delay(doc["lines"], 20)  # a long intro
    _delay(doc["lines"][2:], 12)  # and a long break
    doc["duration"] = 60.0
    ass = subtitles.build_ass(doc)
    bars = _bar_times(ass)
    assert len(bars) == 2
    for t0, t1 in bars:
        full = t1 - 0.25
        assert not [(s, e) for s, e, _ in _events(ass, "Lyric") if s < full - 0.001 and e > t0]


@pytest.mark.parametrize("delay,break_bar", [(12, False), (2.3, True)])  # bar off, or 6.9 s of silence
def test_without_a_break_bar_the_lyrics_lead_in_for_five_seconds(doc, delay, break_bar):
    _delay(doc["lines"][2:], delay)
    ass = subtitles.build_ass(doc, break_bar=break_bar)
    assert _bar_times(ass) == []
    assert _events(ass, "Lyric")[2][0] == round(13.0 + delay - 5.0, 2)


@pytest.mark.parametrize("delay,bars", [(2.3, []), (2.4, [(9.9, 13.65)])])  # 6.9 and 7 s of silence
def test_a_break_of_seven_seconds_gets_a_bar(doc, delay, bars):
    _delay(doc["lines"][2:], delay)
    assert _bar_times(subtitles.build_ass(doc)) == bars


@pytest.mark.parametrize("delay,bars", [(2.9, []), (3.0, [(0.3, 5.25)])])  # first word at 6.9 and 7 s
def test_an_intro_of_seven_seconds_gets_a_bar(doc, delay, bars):
    _delay(doc["lines"], delay)
    doc["lines"][2:] = []
    assert _bar_times(subtitles.build_ass(doc)) == bars


def test_no_break_bar_inside_a_section_or_over_the_outro(doc):
    _delay(doc["lines"][1:2], 20)  # long silence inside the first section
    _delay(doc["lines"][2:], 20)
    doc["duration"] = 90.0
    assert _bar_times(subtitles.build_ass(doc)) == []


def test_break_bar_fills_left_to_right_over_its_whole_duration(doc):
    _delay(doc["lines"][2:], 12)
    doc["duration"] = 40.0
    track, fill = _events(subtitles.build_ass(doc, subtitles.Style(highlight="#112233")), "BreakBar")
    assert track[:2] == fill[:2] == (9.9, 23.25)
    for _, _, text in (track, fill):
        assert r"\p1" in text and r"\fad(500,250)" in text  # fades out as the lyrics fade in
    assert r"\1c&H00332211" in fill[2] and r"\clip" not in track[2]
    x0, x1 = map(int, re.search(r"\\clip\((\d+),\d+,(\d+),", fill[2]).groups())
    t0, t1, x2 = map(int, re.search(r"\\t\((\d+),(\d+),\\clip\(\d+,\d+,(\d+),", fill[2]).groups())
    assert x0 == x1 < x2  # empty at first, full at the end
    assert (t0, t1) == (0, 13100)  # full when the fade out starts


def _bar_y(ass):
    return {int(re.search(r"pos\(\d+,(\d+)\)", text).group(1)) for _, _, text in _events(ass, "BreakBar")}


def test_intro_bar_sits_below_the_artist_under_a_title_card(doc):
    _delay(doc["lines"], 20)
    doc["duration"] = 45.0
    artist_y = 590
    ass = subtitles.build_ass(doc)
    assert min(_bar_y(ass)) > artist_y + 54 / 2
    doc["title"] = ""  # no title card: the central spot
    intro_only = _bar_y(subtitles.build_ass(doc))
    doc["title"] = "Test Song"
    _delay(doc["lines"], -20)
    _delay(doc["lines"][2:], 12)  # no intro bar now, one between the sections
    assert intro_only == _bar_y(subtitles.build_ass(doc))  # the central spot


def test_instrumental_label_keeps_its_own_times_and_stays_out_of_the_intro(doc):
    _delay(doc["lines"], 20)
    _delay(doc["lines"][2:], 12)  # silence between sections from 28.4 to 45.0 s
    doc["duration"] = 60.0
    ass = subtitles.build_ass(doc)
    labels = [(s, e) for s, e, text in _events(ass, "Sub") if "instrumental" in text]
    assert labels == [(30.4, 39.0)]


def _style(ass, name):
    fields = ass.split("Format: ", 1)[1].splitlines()[0].split(", ")
    line = next(l for l in ass.splitlines() if l.startswith(f"Style: {name},"))
    return dict(zip(fields, line.removeprefix("Style: ").split(",")))


def test_lyrics_are_big_with_a_thick_outline(doc):
    lyric = _style(subtitles.build_ass(doc), "Lyric")
    assert int(lyric["Fontsize"]) == 101  # 15 % over the first version's 88
    assert float(lyric["Outline"]) >= 7  # it was 5


def _song(*sections):
    """A document from line times: one list of (first word, last word end) per section."""
    lines = [{"section": n, "words": [{"text": "la", "start": a, "end": (a + b) / 2},
                                      {"text": "la", "start": (a + b) / 2, "end": b}]}
             for n, sec in enumerate(sections) for a, b in sec]
    return {"title": "", "artist": "", "duration": lines[-1]["words"][-1]["end"] + 3, "lines": lines}


def _placed(doc):
    """(show, hide, y) of every lyric line, in song order."""
    return [(s, e, int(re.search(r"pos\(960,(\d+)\)", text).group(1)))
            for s, e, text in _events(subtitles.build_ass(doc), "Lyric")]


def _steady(start, n, every=3.0):
    return [(start + k * every, start + k * every + every - 0.5) for k in range(n)]


def test_pairs_read_top_then_bottom_and_alternate_between_halves():
    ys = [y for _, _, y in _placed(_song(_steady(10, 4), _steady(40, 4)))]
    for top, bottom in zip(ys[::2], ys[1::2]):
        assert top < bottom and (bottom < 540 or top > 540)  # both in one half
    assert [y < 540 for y in ys[::2]] == [True, False, True, False]


def test_four_evenly_spaced_positions_in_a_block_around_the_middle():
    ys = sorted({y for _, _, y in _placed(_song(_steady(10, 8)))})
    gaps = {b - a for a, b in zip(ys, ys[1:])}
    assert len(ys) == 4 and len(gaps) == 1 and 140 <= gaps.pop() <= 150
    assert ys[0] + ys[-1] == 1080


def test_next_pair_is_fully_in_a_second_and_a_half_before_its_first_word():
    # long lines, so that a position is free well before the pair that takes it is due
    doc = _song(_steady(10, 8, every=6.0))
    for (show, _, _), ln in list(zip(_placed(doc), doc["lines"]))[2::2]:
        assert round(ln["words"][0]["start"] - (show + subtitles.FADE), 2) == 1.5


def test_sung_pair_stays_until_the_next_one_is_being_sung():
    doc = _song(_steady(10, 8))
    placed = _placed(doc)
    for n in (0, 2, 4):
        next_first = doc["lines"][n + 2]["words"][0]["start"]
        for _, hide, _ in placed[n:n + 2]:
            assert next_first + 0.25 <= hide <= next_first + 0.6  # fades once it has started


def test_sung_pair_clears_shortly_after_its_last_word_before_a_break():
    doc = _song(_steady(10, 4), _steady(60, 2))
    end = doc["lines"][3]["words"][-1]["end"]
    assert [round(h - end, 2) for _, h, _ in _placed(doc)[2:4]] == [1.2, 1.2]


def _assert_no_position_is_shared(doc):
    placed = _placed(doc)
    for y in {y for _, _, y in placed}:
        same = sorted((s, h) for s, h, at in placed if at == y)
        assert all(h0 <= s1 for (_, h0), (s1, _) in zip(same, same[1:])), (y, same)
    for (show, hide, _), ln in zip(placed, doc["lines"]):
        assert show <= ln["words"][0]["start"] + 0.011 and hide >= ln["words"][-1]["end"]


def test_two_lines_never_share_a_position_even_in_fast_passages():
    _assert_no_position_is_shared(_song(_steady(2, 12, every=0.6)))
    _assert_no_position_is_shared(_song(_steady(2, 5, every=0.6), _steady(5.1, 5, every=0.4)))
    _assert_no_position_is_shared(_song(_steady(10, 3), _steady(19.1, 3), _steady(28.2, 4)))


def test_fast_singing_keeps_a_pair_until_the_next_one_starts():
    doc = _song(_steady(10, 8, every=0.6))
    placed = _placed(doc)
    for n in (0, 2, 4):
        assert placed[n][1] >= doc["lines"][n + 2]["words"][0]["start"]


def test_odd_section_shows_its_last_line_alone():
    doc = _song(_steady(10, 3), _steady(40, 2))
    (_, _, y0), _, (s2, h2, y2), (s3, _, y3), _ = _placed(doc)
    assert y0 < 540 and y2 == 612  # alone, in the other half, at the top of it
    assert y3 < 540 and s3 >= h2  # and after the break bar the next section starts at the top


def test_the_pair_after_a_break_bar_takes_the_top_two_positions():
    # one pair before the break, so by alternating alone the next would take the lower half
    doc = _song(_steady(10, 2), _steady(30, 4))
    assert [y for _, _, y in _placed(doc)] == [324, 468, 324, 468, 612, 756]
    _assert_no_position_is_shared(doc)


@pytest.mark.parametrize("second,break_bar", [(30, False), (20, True)])  # bar off, or 4.5 s of silence
def test_without_a_break_bar_the_pairs_alternate_across_the_break(second, break_bar):
    ass = subtitles.build_ass(_song(_steady(10, 2), _steady(second, 2)), break_bar=break_bar)
    assert [_y(text) for _, _, text in _events(ass, "Lyric")] == [324, 468, 612, 756]


def _y(text):
    return int(re.search(r"pos\(\d+,(\d+)\)", text).group(1))


def test_break_bar_stays_clear_of_everything_on_screen_with_it():
    # a title card, quick first lines and breaks
    doc = _song([(20, 20.3), (20.4, 20.7), (20.8, 21.1), (21.2, 21.5)], _steady(50, 3), _steady(70, 2))
    doc.update(title="Test Song", artist="Tester")
    ass = subtitles.build_ass(doc)
    bars = [(s, e, int(re.search(r"pos\(\d+,(\d+)\)", t).group(1)) + subtitles.BAR_H / 2)
            for s, e, t in _events(ass, "BreakBar")]  # placed by their top left corner
    assert len({(s, e) for s, e, _ in bars}) == 3
    half = {"Title": 112 / 2, "Sub": 54 / 2}  # no lyrics are up with it
    met = set()
    for name, size in half.items():
        for s, e, text in _events(ass, name):
            for b0, b1, y in bars:
                if s < b1 and e > b0:
                    met.add(name)
                    assert abs(y - _y(text)) > size + subtitles.BAR_H / 2, (name, text)
    assert met == set(half)
    assert any("instrumental" in t for _, _, t in _events(ass, "Sub"))


def _run_ups(ass):
    """(from, to) of each stretch with a run-up bar on screen."""
    spans = []
    for s, e, _ in sorted(_events(ass, "RunUp")):
        if spans and s <= spans[-1][1] + 0.001:
            spans[-1][1] = max(spans[-1][1], e)
        else:
            spans.append([s, e])
    return [(round(s, 2), round(e, 2)) for s, e in spans]


def test_run_up_before_every_line_after_a_pause_and_no_other():
    # 1.5 s of silence before the first word, then 1.49 s, 1.5 s and none
    doc = _song([(1.5, 3.0), (4.49, 6.0), (7.5, 9.0), (9.0, 11.0)])
    # on screen for the 1.5 s before the word and the 0.8 s it takes to shrink into it
    assert _run_ups(subtitles.build_ass(doc)) == [(0.0, 2.3), (6.0, 8.3)]
    assert _run_ups(subtitles.build_ass(_song([(1.4, 3.0)]))) == []


def test_line_is_on_screen_for_its_whole_slide():
    # short quick pairs, then a pause of just 1.5 s before the next pair, and before a single line
    doc = _song([(10, 10.3), (10.3, 10.6), (10.6, 10.9), (10.9, 11.2),
                 (12.7, 12.9), (12.9, 13.1), (14.6, 14.8), (14.8, 15.0),
                 (16.5, 16.7)])
    ass = subtitles.build_ass(doc)
    lyric = _events(ass, "Lyric")
    # the slides only: one bar may still be shrinking as the next sets off
    bars = sorted({(s, e) for s, e, _ in _events(ass, "RunUp") if round(e - s, 2) == subtitles.RUNUP_TIME})
    assert [round(e, 2) for _, e in bars] == [10.0, 12.7, 14.6, 16.5]
    for start, end in bars:
        end = round(end, 2)
        show, hide, _ = next(l for l, ln in zip(lyric, doc["lines"]) if ln["words"][0]["start"] == end)
        assert show + subtitles.FADE <= start + 0.011 and hide >= end  # faded in before it sets off
    _assert_no_position_is_shared(doc)


def test_the_run_up_bar_is_the_only_cue_after_any_silence():
    # a long intro, a long pause inside a section, then a long break
    doc = _song([(20, 22), (30, 32)], [(60, 62)])
    ass = subtitles.build_ass(doc)
    assert "●" not in ass  # no countdown dots
    assert _run_ups(ass) == [(18.5, 20.8), (28.5, 30.8), (58.5, 60.8)]
