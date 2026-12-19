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
