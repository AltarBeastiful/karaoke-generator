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
    assert ass.count(",Count,") == 6  # countdown before both sections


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


def test_countdown_conventions(doc):
    ass = subtitles.build_ass(doc)
    dots = _events(ass, "Count")
    lyric = _events(ass, "Lyric")
    for first_word, line_show in ((4.0, lyric[0][0]), (13.0, lyric[2][0])):
        group = [d for d in dots if abs(d[1] - first_word) <= 3.01]
        assert len(group) == 3
        # all three appear together, after the lyrics are already on screen
        assert len({round(d[0], 2) for d in group}) == 1 and group[0][0] >= line_show
        # fixed positions, vanishing one per second, the last exactly on the first word
        assert len({d[2] for d in group}) == 3
        assert sorted(round(d[1], 2) for d in group) == [first_word - 2, first_word - 1, first_word]
        # the dot left standing is the leftmost one, above the start of the line
        last = max(group, key=lambda d: d[1])
        x = lambda d: int(d[2].split("pos(")[1].split(",")[0])
        assert x(last) == min(x(d) for d in group)


def test_lyrics_come_up_before_the_countdown(doc):
    doc["lines"][2:] = []  # one section starting at 4.0 s: lead-in is clamped at 0
    for ln in doc["lines"]:
        for w in ln["words"]:
            w["start"] += 6
            w["end"] += 6
    ass = subtitles.build_ass(doc)
    first_show = _events(ass, "Lyric")[0][0]
    count_start = min(d[0] for d in _events(ass, "Count"))
    assert count_start - first_show >= 1.9  # time to read before counting starts


def test_mid_section_gap_gets_a_countdown(doc):
    for ln in doc["lines"][1:2]:
        for w in ln["words"]:
            w["start"] += 3.0
            w["end"] += 3.0  # starts at 9.5 s, 3.6 s after the previous line ends, same section
    dots = _events(subtitles.build_ass(doc), "Count")
    assert any(abs(d[1] - 9.5) < 0.02 for d in dots)


def test_exactly_the_minimum_silence_gets_a_countdown(doc):
    # 8.2 - 4.7 is a hair under 3.5 in floating point
    doc["lines"][0]["words"][-1]["end"] = 4.7
    for n, w in enumerate(doc["lines"][1]["words"]):
        w["start"], w["end"] = 8.2 + n * 0.5, 8.6 + n * 0.5
    del doc["lines"][2:]
    dots = _events(subtitles.build_ass(doc), "Count")
    assert any(abs(d[1] - 8.2) < 0.02 for d in dots)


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
    assert _bar_times(ass) == [(9.9, 25.0)]
    assert _events(ass, "Lyric")[2][0] == 20.0  # up all the lead-in, with the bar
    assert max(d[1] for d in _events(ass, "Count")) == 25.0  # the last dot goes with it


@pytest.mark.parametrize("delay,bars", [(0.3, []), (0.4, [(9.9, 13.4)])])  # 4.9 and 5 s of silence
def test_a_break_of_five_seconds_gets_a_bar(doc, delay, bars):
    _delay(doc["lines"][2:], delay)
    assert _bar_times(subtitles.build_ass(doc)) == bars


@pytest.mark.parametrize("delay,bars", [(0.9, []), (1.0, [(0.3, 5.0)])])  # first word at 4.9 and 5 s
def test_an_intro_of_five_seconds_gets_a_bar(doc, delay, bars):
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
    assert track[:2] == fill[:2] == (9.9, 25.0)
    for _, _, text in (track, fill):
        assert r"\p1" in text and r"\fad(500,0)" in text  # still there, full, on the first word
    assert r"\1c&H00332211" in fill[2] and r"\clip" not in track[2]
    x0, x1 = map(int, re.search(r"\\clip\((\d+),\d+,(\d+),", fill[2]).groups())
    t0, t1, x2 = map(int, re.search(r"\\t\((\d+),(\d+),\\clip\(\d+,\d+,(\d+),", fill[2]).groups())
    assert x0 == x1 < x2  # empty at first, full at the end
    assert (t0, t1) == (0, 15100)


def _bar_y(ass):
    return {int(re.search(r"pos\(\d+,(\d+)\)", text).group(1)) for _, _, text in _events(ass, "BreakBar")}


def test_intro_bar_sits_below_the_artist_under_a_title_card(doc):
    _delay(doc["lines"], 20)
    doc["duration"] = 45.0
    ass = subtitles.build_ass(doc)
    artist_y = 590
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


def test_next_pair_is_up_a_second_before_its_first_word():
    doc = _song(_steady(10, 8))
    for (show, _, _), ln in list(zip(_placed(doc), doc["lines"]))[2::2]:
        assert show + 0.25 <= ln["words"][0]["start"] - 1.0  # fully faded in by then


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
    assert y2 > 540 > y0  # alone, in the other half, at the top of it
    assert y3 < 540 and s3 >= h2  # and the next section takes the half after that


def _y(text):
    return int(re.search(r"pos\(\d+,(\d+)\)", text).group(1))


def test_countdown_stays_clear_of_the_lines():
    doc = _song(_steady(20, 3), _steady(50, 3), [(70, 71), (76, 77), (82, 83), (88, 89)])
    ass = subtitles.build_ass(doc)
    lyric, dots = _events(ass, "Lyric"), _events(ass, "Count")
    assert dots
    for d0, d1, dot in dots:
        for s, e, line in lyric:
            if s < d1 and e > d0:
                assert abs(_y(dot) - _y(line)) >= subtitles.LYRIC_SIZE / 2 + subtitles.COUNT_SIZE / 4


def test_break_bar_stays_clear_of_everything_on_screen_with_it():
    # a title card, quick first lines (the lower pair is up before the first word) and breaks
    doc = _song([(20, 20.3), (20.4, 20.7), (20.8, 21.1), (21.2, 21.5)], _steady(50, 3), _steady(70, 2))
    doc.update(title="Test Song", artist="Tester")
    ass = subtitles.build_ass(doc)
    bars = [(s, e, int(re.search(r"pos\(\d+,(\d+)\)", t).group(1)) + subtitles.BAR_H / 2)
            for s, e, t in _events(ass, "BreakBar")]  # placed by their top left corner
    assert len({(s, e) for s, e, _ in bars}) == 3
    half = {"Lyric": subtitles.LYRIC_SIZE / 2, "Count": subtitles.COUNT_SIZE / 4, "Title": 112 / 2, "Sub": 54 / 2}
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
    return [(round(s, 2), round(e, 2)) for s, e, _ in _events(ass, "RunUp")]


def test_run_up_before_every_line_after_a_pause_and_no_other():
    # 1.5 s of silence before the first word, then 1.49 s, 1.5 s and none
    doc = _song([(1.5, 3.0), (4.49, 6.0), (7.5, 9.0), (9.0, 11.0)])
    assert _run_ups(subtitles.build_ass(doc)) == [(0.0, 1.5), (6.0, 7.5)]
    assert _run_ups(subtitles.build_ass(_song([(1.4, 3.0)]))) == []


def _growth(text):
    """(x, y, ms taken, drawn length) of a bar that grows rightwards from a fixed left end."""
    x, y = map(int, re.search(r"\\pos\((\d+),(\d+)\)", text).groups())
    ms = int(re.search(r"\\fscx0\\t\(0,(\d+),\\fscx100\)", text).group(1))
    return x, y, ms, int(re.search(r"m 0 0 l (\d+) 0", text).group(1))


def test_run_up_bar_grows_for_a_second_and_a_half_to_the_start_of_the_line():
    short, long = _song([(10, 12)]), _song([(20.333, 22)])
    long["lines"][0]["words"][0]["text"] = "a much much longer line than the other one"
    lengths = []
    for doc in (short, long):
        (t0, t1, text), = _events(subtitles.build_ass(doc), "RunUp")
        x, _, ms, length = _growth(text)
        assert round(t1 - t0, 2) == 1.5 and ms == 1500  # growing from start to finish
        assert "\\move" not in text and x > 0  # the left end stays put, on screen
        lengths.append(length)
    assert lengths[0] == lengths[1] > 0  # the same length, so always the same speed


def test_run_up_ends_with_the_last_countdown_dot(doc):
    ass = subtitles.build_ass(doc)
    assert max(e for _, e, _ in _events(ass, "Count")[-3:]) == _events(ass, "RunUp")[-1][1] == 13.0


def test_line_is_on_screen_for_its_whole_slide():
    # short quick pairs, then a pause of just 1.5 s before the next pair, and before a single line
    doc = _song([(10, 10.3), (10.3, 10.6), (10.6, 10.9), (10.9, 11.2),
                 (12.7, 12.9), (12.9, 13.1), (14.6, 14.8), (14.8, 15.0),
                 (16.5, 16.7)])
    ass = subtitles.build_ass(doc)
    lyric = _events(ass, "Lyric")
    bars = _events(ass, "RunUp")
    assert [e for _, e, _ in bars] == [10.0, 12.7, 14.6, 16.5]
    for start, end, _ in bars:
        show, hide, _ = next(l for l, ln in zip(lyric, doc["lines"]) if ln["words"][0]["start"] == end)
        assert show + subtitles.FADE <= start + 0.011 and hide >= end  # faded in before it sets off
    _assert_no_position_is_shared(doc)
