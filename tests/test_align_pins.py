"""Aligning with pins: the pinned starts cut the song into stretches, each aligned against its own audio.

The model is replaced by made-up emissions: frame by frame, which letter is heard.
"""
import numpy as np
import pytest

from karaoke import align
from karaoke.lyrics import parse

from .test_align import emissions_for

VOCAB = {"a": 1, "b": 2, "c": 3, "d": 4}


@pytest.fixture
def hear(monkeypatch):
    """Make the model hear each letter at the given second (50 frames a second), and silence elsewhere."""
    def hear(seconds, *letters):
        path = np.zeros(int(seconds * 50), dtype=int)
        for letter, at in letters:
            frame = round(at * 50)
            path[frame:frame + 5] = VOCAB[letter]
        monkeypatch.setattr(align, "LATE_S", dict.fromkeys(align.LATE_S, 0.0))  # these tests are about where letters are placed
        monkeypatch.setattr(align, "vocab", lambda: VOCAB)
        monkeypatch.setattr(align, "emissions", lambda audio, sr, report=None: emissions_for(path))
    return hear


def starts(lyrics, pins=None):
    aligned = align.align(np.zeros(16000, dtype="float32"), 16000, parse(lyrics), pins=pins)
    return [[w.start for w in line] for line in aligned]


def test_a_pinned_word_starts_at_its_pin_and_the_others_are_placed_around_it(hear):
    hear(10, ("a", 1), ("b", 2), ("c", 6), ("d", 7))
    assert starts("a b\nc d") == [[1.0, 2.0], [6.0, 7.0]]
    assert starts("a b\nc d", pins={1: 3.21}) == [[1.0, 3.21], [6.0, 7.0]]


def test_words_between_two_pins_are_placed_only_between_them(hear):
    # "b" and "c" are heard loud and clear before the first pin and after the second
    hear(10, ("b", 1), ("a", 2), ("b", 3), ("c", 4), ("d", 5), ("c", 8))
    a, b, c, d = starts("a b c d", pins={0: 3.5, 3: 4.5})[0]
    assert (a, d) == (3.5, 4.5)
    assert 3.5 <= b < c < 4.5


def test_with_no_pins_the_result_is_that_of_a_new_karaoke(hear):
    hear(10, ("a", 1), ("b", 2), ("c", 6))
    assert starts("a 123 b\nc 45", pins={}) == starts("a 123 b\nc 45")


def test_the_words_before_the_first_pin_and_after_the_last_keep_to_their_side(hear):
    hear(10, ("a", 8), ("c", 1))
    first, _, last = starts("a b c", pins={1: 5.0})[0]
    assert first < 5.0 <= last


def test_too_many_letters_for_a_stretch_names_the_words_on_either_side(hear):
    hear(10, ("a", 1), ("d", 7))
    with pytest.raises(align.AlignmentError, match="between “a” .*and “d”"):
        starts("a bcbcbcbcbc d", pins={0: 1.0, 2: 1.1})
    with pytest.raises(align.AlignmentError, match="before “d”"):
        starts("bcbcbcbcbc d", pins={1: 0.1})
    with pytest.raises(align.AlignmentError, match="after “a”"):
        starts("a bcbcbcbcbc", pins={0: 9.95})


def test_pins_closer_than_a_word_is_long_are_no_error_with_nothing_to_place_between_them(hear):
    hear(10, ("a", 1))
    assert starts("abcdabcd a", pins={0: 2.0, 1: 2.04}) == [[2.0, 2.04]]


def test_a_letter_missed_at_full_speed_is_found_slowed_down_and_starts_are_moved_early(monkeypatch):
    silence = np.zeros(500, dtype=int)
    letter = np.zeros(round(500 / align.SLOW), dtype=int)
    frame = round(150 / align.SLOW)  # the same moment in the longer audio
    letter[frame:frame + 7] = VOCAB["a"]
    heard = iter([emissions_for(silence), emissions_for(letter)])  # at its own speed, then slowed
    monkeypatch.setattr(align, "vocab", lambda: VOCAB)
    monkeypatch.setattr(align, "emissions", lambda audio, sr, report=None: next(heard))
    [[word]] = align.align(np.zeros(16000, dtype="float32"), 16000, parse("a"))
    assert word.start == pytest.approx(3.0 - align.LATE_S["vowel"], abs=0.021)
