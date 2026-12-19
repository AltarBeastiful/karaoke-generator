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
