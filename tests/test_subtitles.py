import re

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


def test_no_progress_bar(doc):
    ass = subtitles.build_ass(doc)
    assert "Bar" not in ass and r"\clip" not in ass and r"\p1" not in ass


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


def test_never_more_than_two_lyric_lines(doc):
    ev = _events(subtitles.build_ass(doc), "Lyric")
    for t in [x / 10 for x in range(0, 200)]:
        assert sum(1 for s, e, _ in ev if s <= t < e) <= 2


def test_mid_section_gap_gets_a_countdown(doc):
    for ln in doc["lines"][1:2]:
        for w in ln["words"]:
            w["start"] += 3.0
            w["end"] += 3.0  # starts at 9.5 s, 3.6 s after the previous line ends, same section
    dots = _events(subtitles.build_ass(doc), "Count")
    assert any(abs(d[1] - 9.5) < 0.02 for d in dots)
