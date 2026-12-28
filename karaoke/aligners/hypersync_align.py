"""HyperSync as a command, for KARAOKE_HYPERSYNC_CMD. Run it with a Python that has HyperSync installed:

    git clone https://github.com/HyperAGILab/HyperSync && pip install ./HyperSync
    export KARAOKE_HYPERSYNC_CMD="/path/to/that/python /path/to/karaoke/aligners/hypersync_align.py"

Reads {"audio": path, "lines": [text, ...]} on stdin and prints HyperSync's JSON.
HYPERSYNC_MODEL names a local model directory; unset, the weights are downloaded from Hugging Face.
"""
import json
import os
import sys

import torch
from hypersync import HyperSync

asked = json.load(sys.stdin)
device = "cuda:0" if torch.cuda.is_available() else "cpu"
aligner = HyperSync.from_pretrained(os.environ.get("HYPERSYNC_MODEL", "HyperAGI/HyperSync-420M"),
                                    device=device, dtype=torch.float32 if device == "cpu" else None)
result = aligner.align(asked["audio"], asked["lines"], use_lrc=False).to_dict()
print(json.dumps(result))
