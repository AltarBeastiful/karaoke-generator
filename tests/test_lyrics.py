import pytest

from karaoke import lyrics


def test_parse_lines_blocks_and_labels():
    text = "[Verse 1]\nHello  there\nMy friend\n\nChorus:\nSing it\n"
    lines = lyrics.parse(text)
    assert [ln.text for ln in lines] == ["Hello there", "My friend", "Sing it"]
    assert [ln.block for ln in lines] == [0, 0, 1]


def test_normalise_keeps_only_aligner_letters():
    assert lyrics.normalise("Café,") == "cafe"
    assert lyrics.normalise("I’m") == "i'm"
    assert lyrics.normalise("'til") == "til"
    assert lyrics.normalise("2") == ""


def test_rejects_empty_and_non_latin():
    with pytest.raises(lyrics.LyricsError):
        lyrics.parse("   \n  ")
    with pytest.raises(lyrics.LyricsError):
        lyrics.parse("[Chorus]\n")
    with pytest.raises(lyrics.LyricsError, match="Latin"):
        lyrics.parse("こんにちは")


def test_to_text_round_trip():
    lines = lyrics.parse("a b\nc\n\nd")
    assert lyrics.to_text(lines) == "a b\nc\n\nd\n"


@pytest.mark.parametrize("line", [
    "hook me up tonight", "chorus of angels", "(chorus of angels)", "Verse after verse I wrote",
    "bridge over troubled water", "outro the door we go",
])
def test_a_sung_line_that_starts_like_a_label_is_kept(line):
    assert [ln.text for ln in lyrics.parse(f"la\n{line}")] == ["la", line]


@pytest.mark.parametrize("label", [
    "[Chorus]", "[Verse 1: Some Singer]", "(Verse 2)", "Chorus:", "chorus", "[x2]", "(x2)", "x 2", "2x",
    "Chorus x2", "Chorus (x2)", "[Chorus] x2", "Pre-Chorus", "Verse II:", "Instrumental break",
])
def test_section_labels_are_dropped(label):
    assert [ln.text for ln in lyrics.parse(f"la\n{label}\nla la")] == ["la", "la la"]


def test_timestamped_lyrics_are_read_without_their_times():
    text = ("[ar: Some Singer]\n[ti:A Song]\n[length: 03:12]\n[00:15.38]J'suis content\n[00:19.02] [01:02.5]Encore <00:20.10>une fois\n"
            "[00:25.59]\n[00:31]Voilà\n[01:00:12]Fin\n")
    lines = lyrics.parse(text)
    assert [ln.text for ln in lines] == ["J'suis content", "Encore une fois", "Voilà", "Fin"]
    assert [ln.block for ln in lines] == [0, 0, 1, 1]  # a time alone on its line sets apart, as a blank line does


def test_what_square_brackets_hold_is_no_part_of_the_lyrics():
    text = "[ooh] baby\nat 10:15 [spoken] sharp\n[Guitar solo, very loud]\nhold on (hold on) [x2]"
    lines = lyrics.parse(text)
    assert [ln.text for ln in lines] == ["baby", "at 10:15 sharp", "hold on (hold on)"]
    assert [ln.block for ln in lines] == [0, 0, 1]  # a line that held nothing else sets apart, as a label does


def test_a_time_inside_a_word_does_not_break_it_in_two():
    assert lyrics.parse("hel<00:01.00>lo there")[0].text == "hello there"
