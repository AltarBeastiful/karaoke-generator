import numpy as np
import pytest


def make_doc(duration=20.0):
    """A small hand-made timing document: two sections of two lines."""
    def line(text, t0, step=0.5):
        ws = [{"text": w, "start": round(t0 + i * step, 3), "end": round(t0 + i * step + 0.4, 3),
               "confidence": 0.5, "flags": []} for i, w in enumerate(text.split())]
        return {"text": text, "words": ws}

    lines = [line("hello there my friend", 4.0), line("sing along with me", 6.5),
             line("second part begins", 13.0), line("and then it ends", 15.0)]
    for ln, s in zip(lines, (0, 0, 1, 1)):
        ln["section"] = s
    return {"version": 1, "title": "Test Song", "artist": "Tester", "duration": duration,
            "pauses": [[0.0, 3.9], [8.5, 12.9], [17.0, 20.0]], "lines": lines, "changes": [], "review": []}


@pytest.fixture
def doc():
    return make_doc()


@pytest.fixture
def tone():
    """6 s stereo test signal: tone bursts at 1-2 s and 3.5-5 s, silence elsewhere."""
    sr = 44100
    t = np.arange(int(6 * sr)) / sr
    sig = 0.3 * np.sin(2 * np.pi * 440 * t)
    env = ((t >= 1) & (t < 2)) | ((t >= 3.5) & (t < 5))
    mono = (sig * env).astype(np.float32)
    return np.stack([mono, mono], axis=1), sr


@pytest.fixture(autouse=True)
def no_modal(monkeypatch):
    """No test may reach the real Modal or Google with credentials the developer happens to have."""
    for name in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET", "KARAOKE_YOUTUBE_CLIENT_ID", "KARAOKE_YOUTUBE_CLIENT_SECRET"):
        monkeypatch.delenv(name, raising=False)
