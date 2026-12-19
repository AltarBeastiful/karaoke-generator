import numpy as np
import pytest

from karaoke import align


def emissions_for(path, vocab_size=5, hit=-0.05, miss=-6.0):
    """Fake log-probs that strongly prefer the given per-frame symbol (0 = blank)."""
    lp = np.full((len(path), vocab_size), miss, dtype=np.float32)
    lp[np.arange(len(path)), path] = hit
    return lp


def test_viterbi_recovers_token_frames():
    #        frames: 0 1 2 3 4 5 6 7 8 9
    path = np.array([0, 1, 1, 0, 0, 2, 0, 3, 3, 0])
    out = align.viterbi(emissions_for(path), [1, 2, 3])
    assert list(out) == [-1, 0, 0, -1, -1, 1, -1, 2, 2, -1]


def test_viterbi_repeated_letters_need_a_blank():
    path = np.array([0, 1, 0, 1, 0])
    out = align.viterbi(emissions_for(path), [1, 1])
    assert list(out) == [-1, 0, -1, 1, -1]


def test_viterbi_too_many_letters():
    with pytest.raises(align.AlignmentError):
        align.viterbi(emissions_for(np.array([0, 1, 0])), [1, 2, 3, 4])


def test_split_fix_moves_start_after_pause():
    # word "i'll" = 4 tokens; first letter at frame 10, the rest after a pause (frames 20..60 quiet)
    first = np.array([10, 62, 64, 66])
    last = np.array([10, 63, 65, 70])
    start, end, moved = align._split_fix(first, last, 0, 4, [(0.21, 1.22)], list("i'll"))
    assert moved and start == 61 and end == 71  # snapped to the pause end (1.22 s)


def test_split_fix_trims_a_stray_last_letter_without_flag():
    first = np.array([10, 12, 14, 80])
    last = np.array([11, 13, 15, 80])
    start, end, moved = align._split_fix(first, last, 0, 4, [(0.4, 1.5)], list("goin"))
    assert not moved and start == 10 and end == 16


def test_split_fix_ignores_gaps_without_a_pause():
    first = np.array([10, 40])
    last = np.array([10, 41])
    assert align._split_fix(first, last, 0, 2, [], list("ab")) == (10, 42, False)
