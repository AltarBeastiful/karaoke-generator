"""Where the aligner puts words, with the model replaced by made-up emissions: which letter is heard when."""
import numpy as np
import pytest

from karaoke import align
from karaoke.lyrics import parse

from .test_align import emissions_for

VOCAB = {c: i for i, c in enumerate("abcdefghijklmnopqrstuvwxyz'", 1)}


@pytest.fixture
def hear(monkeypatch):
    """Make the model hear each letter at the given second (50 frames a second), and silence elsewhere."""
    def hear(seconds, *letters, faint=()):
        """`faint` letters are heard too, but less clearly."""
        path = np.zeros(int(seconds * 50), dtype=int)
        for letter, at in (*letters, *faint):
            frame = round(at * 50)
            path[frame:frame + 5] = VOCAB[letter]
        monkeypatch.setattr(align, "EARLY_S", 0.0)  # these tests are about where letters are placed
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
