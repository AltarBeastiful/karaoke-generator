"""The server image, the Modal image and the `ml` extra pin the same versions of what they share."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("package", ["torch", "torchaudio", "torchvision", "audio-separator"])
def test_the_pins_agree(package):
    pin = re.compile(rf"(?<![\w-]){package}(?:\[\w+\])?==([\d.]+)")
    text = {f: (ROOT / f).read_text() for f in ("pyproject.toml", "Dockerfile", "karaoke/modal_app.py")}
    # the second aligners' images, further down, share nothing with the server: each has the versions it was measured with
    text["karaoke/modal_app.py"] = text["karaoke/modal_app.py"].split("\nechora_image = ")[0]
    found = {f: set(pin.findall(t)) for f, t in text.items()}
    versions = set().union(*found.values())
    assert len(versions) == 1 and found["pyproject.toml"], found
