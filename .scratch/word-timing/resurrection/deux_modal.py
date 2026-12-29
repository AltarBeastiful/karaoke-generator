"""A throwaway Modal app: becruily's deux on a GPU, for the timing report. `modal run` only, never deployed."""
import io
from pathlib import Path

import modal

HERE = Path(__file__).parent
SHA = "10255c02295bf3e3865d4ee50ff752d7b19b124ed5fd93b147babc4333eda3aa"
URL = "https://huggingface.co/becruily/mel-band-roformer-deux/resolve/main/becruily_deux.ckpt"

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "build-essential")
    .pip_install("torch==2.11.0", "torchvision==0.26.0", "audio-separator[gpu]==0.49.1", "audioread",
                 "numpy", "soundfile")
    .env({"AUDIO_SEPARATOR_MODEL_DIR": "/deux"})
    .run_commands("mkdir -p /deux && python -c \"import urllib.request as u; u.urlretrieve('" + URL + "', '/deux/becruily_deux.ckpt')\"",
                  f"echo '{SHA}  /deux/becruily_deux.ckpt' | sha256sum -c")
    .add_local_file(HERE / "config_deux_becruily_roformer.yaml", "/deux/config_deux_becruily_roformer.yaml")
)
app = modal.App("karaoke-deux-trial", image=image)


@app.function(gpu="T4", timeout=1200, retries=0, scaledown_window=10, max_containers=4)
def separate(name: str, audio: bytes):
    import numpy as np
    import soundfile as sf
    from audio_separator.separator import Separator

    class Deux(Separator):
        def download_model_files(self, file):
            self.model_friendly_name, self.model_is_uvr_vip = "deux", False
            return file, "MDXC", "deux", f"/deux/{file}", "/deux/config_deux_becruily_roformer.yaml"

    engine = Deux(model_file_dir="/deux", output_dir="/tmp")
    engine.load_model("becruily_deux.ckpt")
    samples, sr = sf.read(io.BytesIO(audio), dtype="float32", always_2d=True)
    stems = {k.lower(): v for k, v in engine.separate_numpy(samples, sr).items()}
    vocals = stems.pop("vocals")
    (instrumental,) = stems.values()
    peak = max(np.abs(vocals).max(), np.abs(instrumental).max())
    gain = 0.99 / peak if peak > 0.99 else 1.0
    out = {}
    for stem, track in (("vocals", vocals), ("instrumental", instrumental)):
        packed = io.BytesIO()
        sf.write(packed, track * gain, engine.sample_rate, format="FLAC", subtype="PCM_16")
        out[stem] = packed.getvalue()
    return name, out


@app.local_entrypoint()
def main():
    songs = [(f.stem, f.read_bytes()) for f in sorted((HERE / "in").glob("*.flac"))]
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    failed = 0
    for result in separate.starmap(songs, order_outputs=False, return_exceptions=True):
        if isinstance(result, BaseException):
            failed += 1
            print("FAILED", repr(result), flush=True)
            continue
        name, tracks = result
        for stem, data in tracks.items():
            (out / f"{stem}__{name}.flac").write_bytes(data)
        print("DONE", name, flush=True)
    if failed:
        raise SystemExit(f"{failed} songs failed")
