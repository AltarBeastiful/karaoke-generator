import pytest

from karaoke import timing
from karaoke.align import TimedWord
from karaoke.lyrics import parse


def test_build_sections_ends_and_review():
    lines = parse("one two\nthree four\n\nfive six")
    aligned = [
        [TimedWord("one", 1.0, 1.2, 0.5), TimedWord("two", 1.5, 1.6, 0.5)],
        [TimedWord("three", 2.0, 2.3, 0.5, ["split_across_pause"]), TimedWord("four", 2.5, 2.6, 0.5)],
        [TimedWord("five", 3.0, 3.2, 0.5), TimedWord("six", 9.0, 9.3, 0.5)],
    ]
    doc = timing.build(lines, aligned, [[1.65, 1.95], [3.3, 8.9]], 12.0, "T", "A")
    words = [w for ln in doc["lines"] for w in ln["words"]]
    assert words[0]["end"] == 1.5  # runs to the next word
    assert words[1]["end"] == 1.65  # stops at the pause
    assert words[4]["end"] == 3.3
    assert [ln["section"] for ln in doc["lines"]] == [0, 0, 1]  # blank line starts a section
    assert doc["review"] == [{"line": 1, "word": 0, "text": "three", "start": 2.0, "reasons": ["split_across_pause"]}]


def test_gap_starts_a_section(doc):
    for ln in doc["lines"]:
        ln.pop("section")
    timing.assign_sections(doc["lines"])
    assert [ln["section"] for ln in doc["lines"]] == [0, 0, 1, 1]


def test_long_lines_split_at_the_biggest_gap():
    ws = [{"text": t, "start": s, "end": s + 0.3} for t, s in
          [("Running", 1.0), ("fast", 1.4), ("right", 1.8), ("through", 2.2), ("the", 3.4), ("night", 3.8),
           ("come", 4.2), ("on", 4.6)]]
    ln = {"text": "Running fast right through the night come on and on", "words": ws}
    out, blocks = timing.split_long_lines([ln], [0], max_chars=30)
    assert [o["text"] for o in out] == ["Running fast right through", "the night come on"]
    assert blocks == [0] * len(out)


def test_long_line_prefers_punctuation_when_singing_is_continuous():
    text = "Running fast right through the night, come on and on and on we go"
    ws = [{"text": t, "start": i * 0.4, "end": i * 0.4 + 0.4} for i, t in enumerate(text.split())]
    out, _ = timing.split_long_lines([{"text": text, "words": ws}], [0], max_chars=40)
    assert out[0]["text"] == "Running fast right through the night,"


def test_validate_accepts_and_normalises(doc):
    out = timing.validate(doc)
    assert out["review"] == []


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d["lines"][0]["words"][1].update(start=1.0, end=1.1), "before the previous"),
    (lambda d: d["lines"][0]["words"][0].update(start=5.0, end=4.0), "out of range"),
    (lambda d: d["lines"][0]["words"][0].pop("start"), "needs text"),
    (lambda d: d.update(lines=[]), "non-empty"),
])
def test_validate_rejects(doc, mutate, msg):
    mutate(doc)
    with pytest.raises(timing.TimingError, match=msg):
        timing.validate(doc)


def build_words(text, starts, pauses, duration=30.0):
    """The words of a one-line document built from aligned starts (the aligner's ends are not used)."""
    aligned = [[TimedWord(t, s, s + 0.2, 0.5) for t, s in zip(text.split(), starts)]]
    return timing.build(parse(text), aligned, pauses, duration)["lines"][0]["words"]


def test_held_word_fills_until_the_pause_or_the_next_word():
    words = build_words("oh my love", [1.0, 6.0, 9.0], [[11.5, 20.0]])
    assert [w["end"] for w in words] == [6.0, 9.0, 11.5]


def test_last_word_with_no_pause_after_it_fills_to_the_end_of_the_song():
    assert build_words("oh", [1.0], [], duration=8.0)[0]["end"] == 8.0


@pytest.mark.parametrize("pause_start", [5.0, 5.03])
def test_word_starting_as_a_pause_begins_does_not_fill_across_it(pause_start):
    words = build_words("oh my", [5.0, 12.0], [[pause_start, 11.9]])
    assert words[0]["end"] == 5.0 + timing.MIN_GAP


def test_word_held_over_three_seconds_is_flagged():
    doc = timing.build(parse("oh no"), [[TimedWord("oh", 1.0, 1.2, 0.5), TimedWord("no", 4.5, 4.7, 0.5)]],
                       [[7.0, 9.0]], 9.0)
    assert [(r["word"], r["reasons"]) for r in doc["review"]] == [(0, ["long_word"])]
