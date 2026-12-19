import numpy as np

from karaoke import vad


def test_pauses_found_between_bursts(tone):
    audio, sr = tone
    p = vad.pauses(audio, sr)
    assert len(p) == 3
    (a0, b0), (a1, b1), (a2, b2) = p
    assert a0 == 0 and abs(b0 - 1.0) < 0.06
    assert abs(a1 - 2.0) < 0.06 and abs(b1 - 3.5) < 0.06
    assert abs(a2 - 5.0) < 0.06 and abs(b2 - 6.0) < 0.06


def test_short_gaps_ignored(tone):
    audio, sr = tone
    audio = audio.copy()
    audio[int(1.5 * sr): int(1.6 * sr)] = 0  # 0.1 s dip, below min_dur
    assert len(vad.pauses(audio, sr)) == 3


def test_quiet_mask_leaves_margins():
    m = vad.quiet_mask(100, [(0.2, 0.6)])
    assert not m[10] and m[15] and not m[29]
    assert m.dtype == np.bool_
