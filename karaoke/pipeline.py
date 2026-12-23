"""The automatic pipeline: audio + lyrics in, karaoke video out.

    decode (ffmpeg) -> separate (Demucs or RoFormer, AI) -> [lyrics review (LLM, optional)]
      -> pauses (signal processing) -> align (MMS model, AI, + Viterbi)
      -> timing rules -> [timing review (LLM, optional)] -> subtitles -> render (ffmpeg)

Every step except the two models and the optional review is deterministic.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from contextlib import nullcontext
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Callable, ContextManager

from . import media, record, separate, subtitles, timing
from . import lyrics as lyr
from .jobs import MIX, NEW, STEM_KEY, STEMS

MAX_SECONDS = float(os.environ.get("KARAOKE_MAX_SECONDS", str(12 * 60)))

Progress = Callable[..., None]  # progress(stage, fraction=None)


@dataclass
class Options:
    title: str = ""
    artist: str = ""
    guide_vocal: float = 0.0  # 0 = pure instrumental, 0.15 = quiet guide vocal
    resolution: str = "1080p"
    llm_review: bool = False
    highlight: str = "#FFC840"
    text_color: str = "#FFFFFF"
    font: str = "auto"
    break_bar: bool = True
    model: str = separate.DEFAULT  # the separation model, by its short name

    def check(self) -> "Options":
        if self.resolution not in media.RESOLUTIONS:
            raise ValueError(f"resolution must be one of {sorted(media.RESOLUTIONS)}")
        if self.model not in separate.MODELS:
            raise ValueError(f"model must be one of {list(separate.MODELS)}")
        if not 0 <= self.guide_vocal <= 0.6:
            raise ValueError("guide_vocal must be between 0 and 0.6")
        subtitles.ass_color(self.highlight)
        subtitles.ass_color(self.text_color)
        self.title, self.artist = self.title.strip()[:120], self.artist.strip()[:120]
        return self

    @classmethod
    def from_dict(cls, d: dict) -> "Options":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names}).check()

    @classmethod
    def load(cls, job_dir: Path) -> "Options":
        """The options saved with a job."""
        return cls.from_dict(json.loads((job_dir / "options.json").read_text()))

    def to_dict(self) -> dict:
        return asdict(self)


def _link(src: Path, dst: Path) -> None:
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def find_input(job_dir: Path) -> Path:
    for p in sorted(job_dir.glob("input.*")):
        return p
    raise FileNotFoundError("no input audio in job")


def _silent(stage: str, fraction: float | None = None) -> None:
    pass


def separate_song(job_dir: Path, cache_dir: Path, progress: Progress = _silent,
                  lock: ContextManager | None = None,
                  separator: separate.Separator | None = None,
                  model: str | None = None, out: Path | None = None) -> tuple[float, bool]:
    """Put instrumental.wav and vocals.wav in job_dir, from the uploaded song and with the model in its options.

    Separating again names another `model`, and an `out` folder for the tracks to wait in.

    Returns its duration and whether the stems came from the cache.

    `lock` is the one deletion holds, so that the cache entry is claimed either before it looks or after it is done.
    """
    model = model or Options.load(job_dir).model
    out = out or job_dir
    progress("decoding")
    song = out / "song.wav"
    try:
        duration = media.decode(find_input(job_dir), song, MAX_SECONDS)

        progress("separating")
        with lock or nullcontext():
            key = separate.cache_key(song, model)
            (out / STEM_KEY).write_text(key)
        cached = separate.is_cached(cache_dir / key)
        inst, voc = separate.separate(song, cache_dir, model, report=lambda f: progress("separating", f),
                                      separator=separator)
        _link(inst, out / "instrumental.wav")
        _link(voc, out / "vocals.wav")
    finally:
        song.unlink(missing_ok=True)
    return duration, cached


def _origin(cache_dir: Path, job_dir: Path, cached: bool) -> dict:
    """Where the tracks named in job_dir were made, and why not on Modal if this run tried there."""
    if not (job_dir / STEM_KEY).exists():
        return {}
    origin = separate.origin(cache_dir / (job_dir / STEM_KEY).read_text())
    if cached:
        origin.pop("fallback", None)  # this run did not try
    return origin


def run(job_dir: Path, cache_dir: Path, progress: Progress = _silent, llm=None,
        lock: ContextManager | None = None, separator: separate.Separator | None = None) -> dict:
    """Run the whole pipeline in job_dir (which holds input.*, lyrics.txt, options.json)."""
    import soundfile as sf

    from . import align, vad

    making = record.Record(job_dir)
    opts = Options.load(job_dir)
    raw_lyrics = (job_dir / "lyrics.txt").read_text(encoding="utf-8")
    changes: list[dict] = []

    with making.step("separate", separate.model_name(opts.model)) as step:
        duration, step["cached"] = separate_song(job_dir, cache_dir, progress, lock, separator)
        step.update(_origin(cache_dir, job_dir, step["cached"]))

    if opts.llm_review:
        from . import review

        progress("reviewing lyrics")
        llm = llm or review.CommandLLM()
        with making.step("review_lyrics", ai=True) as step:
            raw_lyrics, ch = review.review_lyrics(raw_lyrics, llm)
            step.update(getattr(llm, "usage", {}))
            step["changes"] = ch  # kept here too: a run that fails later saves no timing document
        changes += ch
    lines = lyr.parse(raw_lyrics)
    (job_dir / "lyrics_used.txt").write_text(lyr.to_text(lines), encoding="utf-8")

    progress("aligning")
    with making.step("align", align.MODEL):
        vocals, sr = sf.read(job_dir / "vocals.wav", dtype="float32")
        pauses = vad.pauses(vocals, sr)
        aligned = align.align(vocals, sr, lines, pauses, report=lambda f: progress("aligning", f))
    doc = timing.build(lines, aligned, pauses, duration, opts.title, opts.artist)
    doc["changes"] += changes

    if opts.llm_review and doc["review"]:
        from . import review

        progress("reviewing timing")
        with making.step("review_timing", ai=True) as step:
            review.review_timing(doc, llm)
            step.update(getattr(llm, "usage", {}))
        doc = timing.validate(doc)
    write_timing(job_dir, doc)
    making.timed()

    with making.step("render"):
        render(job_dir, doc, opts, progress)
    return doc


def separate_again(job_dir: Path, cache_dir: Path, model: str, progress: Progress = _silent,
                   lock: ContextManager | None = None, separator: separate.Separator | None = None,
                   switched: Callable[[Options], None] = lambda opts: None) -> dict:
    """New tracks by another model, and the video again with them. The timing is not touched.

    Both are made in a folder of their own and take the place of the earlier ones together, at the end:
    a failure or a cancel leaves the karaoke as it was. `switched` is told the new options under `lock`.
    Returns where the new tracks were made (see `_origin`).
    """
    opts = replace(Options.load(job_dir), model=model).check()
    doc = json.loads((job_dir / "timing.json").read_text(encoding="utf-8"))
    new = job_dir / NEW
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    try:
        t0 = time.monotonic()
        _, cached = separate_song(job_dir, cache_dir, progress, lock, separator, model=model, out=new)
        seconds = round(time.monotonic() - t0, 3)
        for image in job_dir.glob("background_upload.*"):
            _link(image, new / image.name)
        origin = _origin(cache_dir, new, cached)
        render(new, doc, opts, progress)
        with lock or nullcontext():
            for name in (*STEMS, STEM_KEY, "background.png", "karaoke.ass", "karaoke.mp4"):
                if (new / name).exists():
                    (new / name).replace(job_dir / name)
            (job_dir / MIX).unlink(missing_ok=True)
            (new / "options.json").write_text(json.dumps(opts.to_dict(), indent=1))
            (new / "options.json").replace(job_dir / "options.json")
            record.separated_again(job_dir, separate.model_name(model), seconds, cached, origin)
            switched(opts)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return origin


def write_timing(job_dir: Path, doc: dict) -> None:
    tmp = job_dir / "timing.json.tmp"
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(job_dir / "timing.json")


def render(job_dir: Path, doc: dict, opts: Options | None = None, progress: Progress = _silent) -> None:
    """Subtitles + background + video from a timing document. No AI; safe to repeat after edits."""
    if opts is None:
        opts = Options.load(job_dir)
    progress("rendering")
    size = media.RESOLUTIONS[opts.resolution]
    bg_src = next(iter(sorted(job_dir.glob("background_upload.*"))), None)
    media.make_background(job_dir / "background.png", size, bg_src)
    style = subtitles.Style(font=opts.font, highlight=opts.highlight, text=opts.text_color)
    (job_dir / "karaoke.ass").write_text(subtitles.build_ass(doc, style, break_bar=opts.break_bar), encoding="utf-8")
    tmp = job_dir / "karaoke.tmp.mp4"
    try:
        media.render_video(job_dir, "background.png", "karaoke.ass", "instrumental.wav", "vocals.wav",
                           tmp.name, float(doc["duration"]), guide_vocal=opts.guide_vocal,
                           report=lambda f: progress("rendering", f))
        progress("rendering", 1.0)  # the last chance to cancel before the earlier video is replaced
        tmp.replace(job_dir / "karaoke.mp4")
    finally:  # nothing half-written is left behind by a cancel or a failure
        tmp.unlink(missing_ok=True)
