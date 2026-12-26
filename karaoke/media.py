"""ffmpeg and image helpers: decoding the upload, the background and the final render. No AI."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np

from . import cancel

# Ready-made backgrounds the form offers beside the default: file name (without .jpg) and name shown. Stock
# pictures are not in the repository, so a copy of the code may be without them.
STOCK_DIR = Path(__file__).with_name("backgrounds")
STOCK_NAMES = {"brick-wall": "Brick wall", "stage-lights": "Stage lights"}


def stock_backgrounds() -> dict[str, Path]:
    """Those of the ready-made backgrounds that are there."""
    return {name: path for name in STOCK_NAMES if (path := STOCK_DIR / f"{name}.jpg").is_file()}


RESOLUTIONS = {"1080p": (1920, 1080), "720p": (1280, 720)}


class MediaError(RuntimeError):
    pass


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 1800, tick=None) -> subprocess.CompletedProcess:
    if shutil.which(cmd[0]) is None:
        raise MediaError(f"{cmd[0]} is not installed")
    r = cancel.run_program(cmd, cwd=cwd, timeout=timeout, tick=tick)
    if r.returncode != 0:
        tail = "\n".join(r.stderr.strip().splitlines()[-6:])
        raise MediaError(f"{cmd[0]} failed: {tail}")
    return r


def probe_duration(path: Path) -> float:
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except (KeyError, ValueError) as e:
        raise MediaError("could not read the audio duration") from e


def probe_tags(path: Path) -> dict[str, str]:
    """The file's metadata tags, keys lower-cased. Ogg and Opus keep them on the stream."""
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format_tags:stream_tags", "-of", "json", str(path)],
             timeout=60)
    info = json.loads(r.stdout)
    tags: dict[str, str] = {}
    for part in [*info.get("streams", []), info.get("format", {})]:
        tags.update({k.lower(): v for k, v in part.get("tags", {}).items()})
    return tags


def decode(src: Path, dst: Path, max_seconds: float) -> float:
    """Decode any audio ffmpeg reads to 44.1 kHz stereo WAV. Returns the duration."""
    _run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", str(src), "-vn", "-ac", "2", "-ar", "44100",
          "-t", str(max_seconds + 1), "-c:a", "pcm_s16le", str(dst)])
    d = probe_duration(dst)
    if d > max_seconds:
        raise MediaError(f"song is longer than the {max_seconds / 60:.0f} minute limit")
    if d < 5:
        raise MediaError("audio is shorter than 5 seconds")
    return d


def mix(a: Path, b: Path, out: Path) -> None:
    """Add two 16-bit WAV files of the same rate and channels into one, clipping what goes over."""
    import soundfile as sf

    tmp = out.with_name(out.name + ".tmp")
    with sf.SoundFile(a) as one, sf.SoundFile(b) as two, sf.SoundFile(
            tmp, "w", one.samplerate, one.channels, "PCM_16", format="WAV") as dst:
        while True:
            x, y = (f.read(65536, dtype="int16", always_2d=True) for f in (one, two))
            n = min(len(x), len(y))
            if not n:
                break
            dst.write(np.clip(x[:n].astype(np.int32) + y[:n], -32768, 32767).astype(np.int16))
    tmp.replace(out)


def compress(src: Path, out: Path) -> None:
    """An MP3 copy of a track. Every browser decodes it, and its header says how much silence the encoder put
    before the sound and after it, so that decoding gives the track's own length and timing."""
    _run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", str(src), "-c:a", "libmp3lame", "-b:a", "128k",
          "-f", "mp3", str(out)])


def outline(path: Path) -> list[float]:
    """The loudest sample of every 10 ms of a WAV file, from 0 to 1: its sound wave's outline."""
    import soundfile as sf

    peaks: list[float] = []
    with sf.SoundFile(path) as f:
        rate = f.samplerate
        starts = np.arange(100) * rate // 100  # of the 10 ms stretches in a second
        for second in f.blocks(blocksize=rate, dtype="float32", always_2d=True):
            loudest = np.maximum.reduceat(np.abs(second).max(axis=1), starts[starts < len(second)])
            peaks += np.round(np.minimum(loudest, 1).astype(float), 3).tolist()
    return peaks


def make_background(out: Path, size: tuple[int, int], image: Path | None = None, seed: int = 7,
                    soften: bool = True) -> None:
    """Default: dark night-drive gradient with blurred red/amber lights away from the
    lyric area. With an image: cover-crop it, then darken and blur it slightly so text stays readable, unless
    it is one made for that already (`soften` false)."""
    from PIL import Image, ImageEnhance, ImageFilter

    w, h = size
    if image is not None:
        im = Image.open(image).convert("RGB")
        scale = max(w / im.width, h / im.height)
        im = im.resize((max(w, round(im.width * scale)), max(h, round(im.height * scale))), Image.LANCZOS)
        left, top = (im.width - w) // 2, (im.height - h) // 2
        im = im.crop((left, top, left + w, top + h))
        if soften:
            im = ImageEnhance.Brightness(im.filter(ImageFilter.GaussianBlur(3))).enhance(0.45)
        im.save(out)
        return

    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    y = (yy / h)[..., None]
    img = np.array([12, 10, 30], np.float32) * (1 - y) + np.array([44, 10, 26], np.float32) * y
    k = w / 1920
    for _ in range(26):
        cx = rng.uniform(0, w)
        cy = rng.choice([rng.uniform(0, 0.28 * h), rng.uniform(0.76 * h, h)])
        r = rng.uniform(25, 90) * k
        col = np.array([(255, 60, 50), (255, 170, 60), (255, 90, 120)][rng.integers(0, 3)], np.float32)
        a = rng.uniform(0.10, 0.30)
        img += np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r)))[..., None] * col * a
    img *= (1 - 0.9 * ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2))[..., None]
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2 * k)).save(out)


def render_video(
    workdir: Path,
    background: str,
    ass: str,
    instrumental: str,
    vocals: str,
    out: str,
    duration: float,
    guide_vocal: float = 0.0,
    preset: str = "veryfast",
    crf: int = 20,
    fps: int = 30,
    report=None,
    semitones: int = 0,
    backing: str | None = None,
) -> None:
    """Burn the subtitles onto the background over the instrumental (plus the `backing` vocals, and an optional
    quiet guide vocal), all shifted by `semitones` to sing in another key, at the same tempo.
    File names are relative to workdir so the subtitle path needs no escaping.

    `report` is called while ffmpeg runs, with the fraction of the video it has written."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loop", "1", "-framerate", str(fps), "-i", background,
           "-i", instrumental]
    sound, filters = "1:a", []
    over = [(backing, 1.0)] if backing else []  # what is sung over the instrumental, and how loud
    if guide_vocal > 0:
        over.append((vocals, guide_vocal))
    if over:
        turned = []
        for n, (name, volume) in enumerate(over, 2):
            cmd += ["-i", name]
            turned.append(f"[{n}:a]volume={volume:.3f}[g{n}];")
        inputs = "[1:a]" + "".join(f"[g{n}]" for n in range(2, 2 + len(over)))
        filters += ["".join(turned) + f"{inputs}amix=inputs={1 + len(over)}:normalize=0:duration=first"]
        sound = "[a]"
    if semitones:  # on all together, so that they stay in step
        shift = f"rubberband=pitch={2 ** (semitones / 12):.6f}:pitchq=quality:channels=together"
        filters = [f"{filters[0]},{shift}" if filters else f"[1:a]{shift}"]
        sound = "[a]"
    if filters:
        cmd += ["-filter_complex", filters[0] + "[a]"]
    cmd += ["-map", "0:v", "-map", sound]
    cmd += ["-vf", f"ass={ass},format=yuv420p", "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            "-tune", "animation", "-c:a", "aac", "-b:a", "256k", "-t", f"{duration:.3f}",
            "-movflags", "+faststart", out]
    if report is None:
        _run(cmd, cwd=workdir)
        return
    log = workdir / (out + ".progress")  # ffmpeg appends a block of key=value lines as it goes
    done = 0.0

    def tick() -> None:
        nonlocal done
        times = re.findall(r"out_time_us=(\d+)", log.read_text()) if log.exists() else []
        if times:
            done = max(done, min(1.0, int(times[-1]) / 1e6 / duration))
        report(done)

    try:
        _run([*cmd[:-1], "-progress", log.name, cmd[-1]], cwd=workdir, tick=tick)
    finally:
        log.unlink(missing_ok=True)
