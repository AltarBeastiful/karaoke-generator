"""Full pipeline on a real song (needs the [ml] extra, ffmpeg and model downloads).

    KARAOKE_E2E_AUDIO=song.mp3 KARAOKE_E2E_LYRICS=lyrics.txt pytest -m slow
"""
import json
import os
import shutil
from pathlib import Path

import pytest

from karaoke import pipeline

AUDIO, LYRICS = os.environ.get("KARAOKE_E2E_AUDIO"), os.environ.get("KARAOKE_E2E_LYRICS")


@pytest.mark.slow
@pytest.mark.skipif(not (AUDIO and LYRICS), reason="set KARAOKE_E2E_AUDIO and KARAOKE_E2E_LYRICS")
def test_full_pipeline(tmp_path):
    shutil.copy(AUDIO, tmp_path / f"input{Path(AUDIO).suffix}")
    shutil.copy(LYRICS, tmp_path / "lyrics.txt")
    (tmp_path / "options.json").write_text(json.dumps({"resolution": "720p"}))
    doc = pipeline.run(tmp_path, tmp_path / "cache")
    words = [w for ln in doc["lines"] for w in ln["words"]]
    assert words and all(a["start"] <= b["start"] for a, b in zip(words, words[1:]))
    assert (tmp_path / "karaoke.mp4").stat().st_size > 100_000
