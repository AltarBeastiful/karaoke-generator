"""Where the aligner puts words, with the model replaced by made-up emissions: which letter is heard when."""
import numpy as np
import pytest

from karaoke import align
from karaoke.lyrics import parse

from .test_align import emissions_for

VOCAB = {c: i for i, c in enumerate("abcdefghijklmnopqrstuvwxyz'", 1)}


LATE_S = dict(align.LATE_S)  # before the fixture sets it aside


@pytest.fixture
def hear(monkeypatch):
    """Make the model hear each letter at the given second (50 frames a second), and silence elsewhere."""
    def hear(seconds, *letters, faint=()):
        """`faint` letters are heard too, but less clearly."""
        path = np.zeros(int(seconds * 50), dtype=int)
        for letter, at in (*letters, *faint):
            frame = round(at * 50)
            path[frame:frame + 5] = VOCAB[letter]
        monkeypatch.setattr(align, "LATE_S", dict.fromkeys(align.LATE_S, 0.0))  # about where letters are placed
        monkeypatch.setattr(align, "vocab", lambda: VOCAB)
        heard = emissions_for(path, vocab_size=len(VOCAB) + 1, miss=-9.0)
        heard[path != 0, 0] = -4.0  # short of hearing it, silence is likelier than another letter
        for letter, at in faint:
            heard[round(at * 50):round(at * 50) + 5, VOCAB[letter]] = -1.0
        # the second listen is of the track slowed down: the same letters, later
        slowed = heard[np.minimum(np.round(np.arange(round(len(heard) / align.SLOW)) * align.SLOW).astype(int),
                                  len(heard) - 1)]
        monkeypatch.setattr(align, "emissions", lambda audio, sr, report=None: heard if sr == 16000 else slowed)
    return hear


def aligned(lyrics, **kwargs):
    lines = align.align(np.zeros(16000, dtype="float32"), 16000, parse(lyrics), **kwargs)
    return [w for line in lines for w in line]


def starts(lyrics, **kwargs):
    return [w.start for w in aligned(lyrics, **kwargs)]


@pytest.mark.parametrize("word, rest", [("I", ""), ("I'm", "m"), ("I'll", "ll"), ("I’ve", "ve"), ("I'd", "d")])
def test_an_english_i_starts_where_its_ah_is_heard(hear, word, rest):
    # sung "ah-ee": the "i" comes late in it
    hear(10, ("a", 1), ("i", 1.3), *((c, 1.5 + k / 5) for k, c in enumerate("'" + rest if rest else "")),
         ("t", 3), ("h", 3.2), ("e", 3.4))
    first = aligned(f"{word} the")[0]
    assert (first.text, first.start) == (word, 1.0)


def test_in_another_language_i_is_looked_for_as_typed(hear):
    hear(10, ("a", 1), ("i", 1.3), ("g", 3), ("a", 3.2), ("t", 3.4), ("t", 3.6), ("i", 3.8))
    assert starts("i gatti")[0] == 1.3


def test_a_word_stays_with_its_line_unless_it_is_far_clearer_elsewhere(hear):
    hear(12, ("a", 1), ("b", 8), faint=[("b", 2)])
    assert starts("a b") == [1.0, 2.0]
    assert starts("a\nb") == [1.0, 8.0]  # the singer may wait between lines as long as they like


@pytest.mark.parametrize("word, start", [("a", 0.945), ("so", 0.945), ("be", 0.99), ("me", 0.99)])
def test_a_start_is_moved_by_as_much_as_its_first_letter_is_heard_late(hear, monkeypatch, word, start):
    hear(10, *((c, 1 + k / 5) for k, c in enumerate(word)))
    monkeypatch.setattr(align, "LATE_S", LATE_S)
    assert starts(word) == [start]


def test_a_pinned_word_is_not_moved_nor_passed_by_the_word_after_it(hear, monkeypatch):
    hear(10, ("a", 1), ("e", 1.1))
    monkeypatch.setattr(align, "LATE_S", LATE_S)
    assert starts("a e", pins={0: 1.08}) == [1.08, 1.08]  # "e", heard at 1.1, is put at 1.045


def test_a_long_held_vowel_is_not_given_to_the_next_word_by_the_slowed_listen(monkeypatch):
    def heard(*letters):
        path = np.zeros(500, dtype=int)
        for letter, first, after in letters:
            path[round(first * 50):round(after * 50)] = VOCAB[letter]
        lp = emissions_for(path, vocab_size=len(VOCAB) + 1, miss=-9.0)
        lp[path != 0, 0] = -4.0
        return lp

    voice = heard(("s", 1.0, 1.1), ("o", 1.1, 2.0))  # "so", held for a second; the "a" after it is missed
    slowed = heard(("a", 1.9 / align.SLOW, 2.0 / align.SLOW))  # it takes the end of the vowel for an "a"
    slowed[round(3.0 / align.SLOW * 50):round(3.1 / align.SLOW * 50), VOCAB["a"]] = -1.0  # and hears it here too
    monkeypatch.setattr(align, "vocab", lambda: VOCAB)
    monkeypatch.setattr(align, "emissions", lambda audio, sr, report=None: voice if sr == 16000 else slowed)
    assert starts("so a")[1] == pytest.approx(3.0 - align.LATE_S["vowel"], abs=0.021)


# A parenthesised word may not be sung: here "bo" is in the lyrics, and only sometimes heard.
A_AND_C = [("a", 1), ("c", 6)]


def test_a_parenthesised_word_that_is_sung_is_timed_like_any_other(hear):
    hear(10, *A_AND_C, ("b", 3), ("o", 3.2))
    words = aligned("a (bo) c")
    assert [w.start for w in words] == [1.0, 3.0, 6.0]
    assert not words[1].flags


def test_a_parenthesised_word_that_is_not_heard_takes_no_time_and_is_flagged(hear):
    hear(10, *A_AND_C)
    a, bo, c = aligned("a (bo) c")
    assert (bo.text, bo.start, bo.end, bo.confidence, bo.flags) == ("(bo)", a.end, a.end, None, ["not_heard"])
    assert (a.start, c.start) == (1.0, 6.0)


@pytest.mark.parametrize("lyrics, left_out", [
    ("(bo) a c", ["(bo)"]),
    ("a c\n(bo bo)", ["(bo", "bo)"]),
    ("a (bo\nbo) c", ["(bo", "bo)"]),  # over two lines of a block
    ("a (bo) (bo) c", ["(bo)", "(bo)"]),
    ("a c (123)", []),  # nothing to listen for: not_alignable, as ever
])
def test_every_word_between_parentheses_may_be_left_out(hear, lyrics, left_out):
    hear(10, *A_AND_C)
    words = aligned(lyrics)
    assert [w.text for w in words if "not_heard" in w.flags] == left_out
    assert [w.start for w in words if w.text in ("a", "c")] == [1.0, 6.0]
    assert [w.start for w in words] == sorted(w.start for w in words)


@pytest.mark.parametrize("lyrics", ["a bo c", "a (bo c", "a bo) c", "(a\n\nbo) c"])
def test_a_word_not_between_parentheses_is_never_left_out(hear, lyrics):
    hear(10, *A_AND_C)
    assert not [f for w in aligned(lyrics) for f in w.flags]


def test_a_pinned_parenthesised_word_stays_where_it_was_put(hear):
    hear(10, *A_AND_C)
    bo = aligned("a (bo) c", pins={1: 4.0})[1]
    assert (bo.start, bo.flags) == (4.0, [])


def test_words_that_may_be_left_out_do_not_make_the_lyrics_too_long(hear):
    hear(0.4, ("a", 0.1))
    assert starts("a (bobobobobo bobobobobo)")[0] == 0.1


def test_a_parenthesis_is_left_out_whole_or_not_at_all(hear):
    hear(10, *A_AND_C, ("b", 3), ("o", 3.2))  # "bo" is heard, "de" is not
    assert not [f for w in aligned("a (bo de) c") for f in w.flags]


def test_a_parenthesis_inside_a_word_marks_nothing(hear):
    hear(10, *A_AND_C)
    assert not [f for w in aligned("a bo(s) c") for f in w.flags]


def test_a_pin_leaving_no_room_before_it_for_a_parenthesis_is_reported(hear):
    hear(10, *A_AND_C)
    with pytest.raises(align.AlignmentError, match="before “a”"):
        starts("(bo) a", pins={1: 0.01})
