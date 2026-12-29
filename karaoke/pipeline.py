"""The automatic pipeline: audio + lyrics in, karaoke video out.

    decode (ffmpeg) -> separate (Demucs or RoFormer, AI) -> [lyrics review (LLM, optional)]
      -> pauses (signal processing) -> align (MMS model, AI, + Viterbi)
      -> timing rules -> [second aligner (Echora or HyperSync, AI, optional)] -> [timing review (LLM, optional)] -> subtitles -> render (ffmpeg)

Every step except the models and the optional review is deterministic.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
from contextlib import nullcontext
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Callable, ContextManager

from . import hypersync, media, record, separate, subtitles, timing
from . import lyrics as lyr
from .jobs import CACHED, MADE, NEW, SPLIT_STEMS, STEM_KEY, STEMS, TIMING_VOCALS, Sound, note_stem_key
from .models import TIMED_ON

MAX_SECONDS = float(os.environ.get("KARAOKE_MAX_SECONDS", str(12 * 60)))

Progress = Callable[..., None]  # progress(stage, fraction=None)
HEARD = "heard.json"  # what the second aligner last answered, and about what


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
    aligner: str = hypersync.DEFAULT  # the second aligner, by its short name, where one is set up

    def check(self) -> "Options":
        if self.resolution not in media.RESOLUTIONS:
            raise ValueError(f"resolution must be one of {sorted(media.RESOLUTIONS)}")
        if self.model not in separate.MODELS:
            raise ValueError(f"model must be one of {list(separate.MODELS)}")
        if self.aligner not in hypersync.ALIGNERS:
            raise ValueError(f"aligner must be one of {list(hypersync.ALIGNERS)}")
        if not 0 <= self.guide_vocal <= 0.6:
            raise ValueError("guide_vocal must be between 0 and 0.6")
        subtitles.ass_color(self.highlight)
        subtitles.ass_color(self.text_color)
        self.title, self.artist = self.title.strip()[:120], self.artist.strip()[:120]
        return self

    @classmethod
    def from_dict(cls, d: dict) -> "Options":
        names = {f.name for f in fields(cls)}
        kept = {k: v for k, v in d.items() if k in names}
        if "model" in kept:  # saved by an older version, with a model since retired
            kept["model"] = separate.current(kept["model"])
        return cls(**kept).check()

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
                  model: str | None = None, out: Path | None = None, tried: str | None = None,
                  fell_back: Callable[[str, str], None] | None = None) -> tuple[float, dict]:
    """Put instrumental.wav and vocals.wav in job_dir, from the uploaded song and with the model in its options.

    Separating again names another `model`, and an `out` folder for the tracks to wait in.

    Returns its duration, and how the tracks were made: whether they came from the cache, where they were
    made, and why not on Modal if it was tried for them. `fell_back(entry name, why)` is told that at once,
    so that it is known even if a later step fails; `tried` is the entry name this karaoke was last told of,
    so that trying again, from the cache, still says why.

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
            note_stem_key(job_dir, key)
            (out / STEM_KEY).write_text(key)
        cached = separate.is_cached(cache_dir / key)
        inst, voc = separate.separate(song, cache_dir, model, report=lambda f: progress("separating", f),
                                      separator=separator)
        _link(inst, out / "instrumental.wav")
        _link(voc, out / "vocals.wav")
    finally:
        song.unlink(missing_ok=True)
    made = {"cached": cached, **separate.origin(cache_dir / key)}
    if cached and key != tried:
        made.pop("fallback", None)  # this karaoke did not try
    if "fallback" in made and fell_back:
        fell_back(key, made["fallback"])
    return duration, made


def timing_vocals(job_dir: Path, progress: Progress = _silent,
                  separator: separate.Separator | None = None) -> tuple[Path, str | None]:
    """The vocals to time the words on, and why they are the karaoke's own where another model's were wanted.

    Those are made here when they are not there (see `models.TIMED_ON`), on Modal when it is set up: without
    them the karaoke's own do, sooner than waiting for this computer to make them."""
    import soundfile as sf

    own = job_dir / "vocals.wav"
    other = TIMED_ON.get(Options.load(job_dir).model) if (job_dir / "options.json").exists() else None
    if not other:
        return own, None
    kept = job_dir / TIMING_VOCALS
    if kept.exists():
        return kept, None
    progress("separating")
    song, part = job_dir / "song.wav", job_dir / f"{TIMING_VOCALS}.part"
    try:
        media.decode(find_input(job_dir), song, MAX_SECONDS)
        make = getattr(separator, "only_there", separator or separate.run_model)
        made = separate.Separated(*make(song, other, lambda f: progress("separating", f)))
        vocals, _ = separate.rescaled(made.vocals, made.instrumental)
        sf.write(part, vocals, made.rate, format="FLAC", subtype="PCM_16")
        part.replace(kept)
    except Exception as e:  # not a cancellation, which is no Exception
        return own, " ".join(f"{type(e).__name__}: {e}".split())[:200]
    finally:
        song.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    return kept, None


def split_vocals(folder: Path, cache_dir: Path, progress: Progress = _silent,
                 separator: separate.Separator | None = None) -> dict:
    """Put lead.wav and backing.wav beside the vocals in `folder`, from the cache when possible.

    Returns where they were made, and why not on Modal if it was tried; nothing when they were there."""
    named = folder / STEM_KEY
    entry = cache_dir / named.read_text() if named.exists() else None
    home = entry if entry and entry.is_dir() else folder
    made = {}
    progress("splitting")
    if not all((home / name).exists() for name in SPLIT_STEMS):
        made = separate.split(folder / "vocals.wav", home, lambda f: progress("splitting", f), separator)
    if home != folder:
        os.utime(home)
        for name in SPLIT_STEMS:
            _link(home / name, folder / name)
    return dict(made)


def run(job_dir: Path, cache_dir: Path, progress: Progress = _silent, llm=None,
        lock: ContextManager | None = None, separator: separate.Separator | None = None,
        sound: Callable[[], Sound] = Sound, made_in: Callable[[Sound], None] = lambda sound: None,
        seconds: dict[str, hypersync.Ask] | None = None, **modal) -> dict:
    """Run the whole pipeline in job_dir (which holds input.*, lyrics.txt, options.json).

    `sound` is asked, when the video is about to be rendered, how it is to sound; `made_in` is told that once
    the video is there. `seconds` answers for the second aligners that are not commands on this computer.
    """
    import soundfile as sf

    from . import align, vad

    making = record.Record(job_dir)
    opts = Options.load(job_dir)
    raw_lyrics = (job_dir / "lyrics.txt").read_text(encoding="utf-8")
    changes: list[dict] = []

    with making.step("separate", separate.model_name(opts.model)) as step:
        duration, made = separate_song(job_dir, cache_dir, progress, lock, separator, **modal)
        step.update(made)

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

    timed_on = job_dir / "vocals.wav"
    if other := TIMED_ON.get(opts.model):
        (job_dir / TIMING_VOCALS).unlink(missing_ok=True)  # of an earlier run
        with making.step("separate_timing", separate.model_name(other)) as step:
            timed_on, why = timing_vocals(job_dir, progress, separator)
            if why:
                step["skipped"] = why

    progress("aligning")
    with making.step("align", align.MODEL):
        vocals, sr = sf.read(timed_on, dtype="float32")
        pauses = vad.pauses(vocals, sr)
        aligned = align.align(vocals, sr, lines, pauses, report=lambda f: progress("aligning", f))
    doc = timing.build(lines, aligned, pauses, duration, opts.title, opts.artist)
    doc["changes"] += changes

    heard = None
    there = hypersync.set_up(seconds)
    if name := hypersync.choose(opts.aligner, there):
        progress("aligning")
        with making.step("second_alignment", hypersync.ALIGNERS[name]) as step:
            heard, why = second_opinion(job_dir, timed_on, doc, [ln.text for ln in lines], name, there[name])
            if why:
                step["skipped"] = why

    if opts.llm_review:
        from . import review

        progress("reviewing timing")
        with making.step("review_timing", ai=True) as step:
            review.review_timing(doc, llm, hypersync.starts(doc, heard) if heard else None)
            step.update(getattr(llm, "usage", {}))
        doc = timing.validate(doc)
    if heard:
        hypersync.apply(doc, heard, name)
    write_timing(job_dir, doc)
    making.timed()

    with making.step("render"):
        as_made = render_as_asked(job_dir, doc, opts, progress, sound)
    made_in(as_made)
    return doc


def second_opinion(job_dir: Path, vocals: Path, doc: dict, lines: list[str], name: str,
                   ask: hypersync.Ask) -> tuple[dict | None, str | None]:
    """`hypersync.listen`, keeping the answer with the karaoke: the aligner `name` is asked again only about
    other lines or other vocals. It takes no pins, so nothing else changes what it answers."""
    named = job_dir / STEM_KEY
    about = {"aligner": name, "lines": lines, "vocals": named.read_text() if named.exists() else None}
    if vocals.name == TIMING_VOCALS:
        about["timed_on"] = TIMING_VOCALS
    kept = job_dir / HEARD
    try:
        earlier = json.loads(kept.read_text(encoding="utf-8"))
        if earlier["about"] == about:
            return earlier["answer"], None
    except (OSError, ValueError, KeyError, TypeError):
        pass  # none kept, or none that can be read: ask
    heard, why = hypersync.listen(doc, vocals, lines, ask)
    if heard:
        write_json(kept, {"about": about, "answer": heard})
    return heard, why


def separate_again(job_dir: Path, cache_dir: Path, model: str, progress: Progress = _silent,
                   lock: ContextManager | None = None, separator: separate.Separator | None = None,
                   switched: Callable[[Options, Sound], None] = lambda opts, sound: None,
                   sound: Callable[[], Sound] = Sound, split: bool = False, **modal) -> dict:
    """New tracks by another model, and the video again with them. The timing is not touched.

    Both are made in a folder of their own and take the place of the earlier ones together, at the end:
    a failure or a cancel leaves the karaoke as it was. `switched` is told, under `lock`, the new options and how
    the new video sounds, which `sound` is asked for as for `run`. A karaoke that was `split` is split again.
    Returns the new separation step. `modal` is `tried` and `fell_back`, as for `separate_song`.
    """
    opts = replace(Options.load(job_dir), model=model).check()
    doc = json.loads((job_dir / "timing.json").read_text(encoding="utf-8"))
    new = job_dir / NEW
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    try:
        with record.step("separate", separate.model_name(model)) as step:
            _, made = separate_song(job_dir, cache_dir, progress, lock, separator, model=model, out=new, **modal)
        step.update(made)
        if split:
            split_vocals(new, cache_dir, progress, separator)
        for image in job_dir.glob("background_*"):  # uploaded or stock
            _link(image, new / image.name)
        as_made = render_as_asked(new, doc, opts, progress, sound)
        with lock or nullcontext():
            for name in (*CACHED, STEM_KEY, "background.png", "karaoke.ass", "karaoke.mp4"):
                if (new / name).exists():
                    (new / name).replace(job_dir / name)
            for name in MADE:
                (job_dir / name).unlink(missing_ok=True)
            (new / "options.json").write_text(json.dumps(opts.to_dict(), indent=1))
            (new / "options.json").replace(job_dir / "options.json")
            record.replace(job_dir, step)
            switched(opts, as_made)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return step


def render_copy(job_dir: Path, out: Path, guide_vocal: float, progress: Progress = _silent,
                sound: Sound = Sound()) -> Path:
    """The karaoke's video again, in the folder `out`, with the vocals at `guide_vocal` and sounding as `sound`
    says. Needs the tracks.

    Returns the video. None of the karaoke's own files are touched; the caller removes `out`.
    """
    doc = json.loads((job_dir / "timing.json").read_text(encoding="utf-8"))
    out.mkdir()
    for f in (*(job_dir / name for name in (CACHED if sound.backing else STEMS)), *job_dir.glob("background_*")):
        _link(f, out / f.name)
    render(out, doc, replace(Options.load(job_dir), guide_vocal=guide_vocal), progress, sound)
    return out / "karaoke.mp4"


def rebuild(job_dir: Path, cache_dir: Path, progress: Progress = _silent, lock: ContextManager | None = None,
            separator: separate.Separator | None = None, **modal) -> dict:
    """Make cleared tracks again, with the model in the options, and record how. Returns that step."""
    with record.step("separate", separate.model_name(Options.load(job_dir).model)) as step:
        _, made = separate_song(job_dir, cache_dir, progress, lock, separator, **modal)
    step.update(made)
    record.replace(job_dir, step)
    return step


def realign(job_dir: Path, page: dict, stored: dict, lyrics: str | None, aligner: Callable,
            progress: Progress = _silent, llm=None, seconds: dict[str, hypersync.Ask] | None = None,
            separator: separate.Separator | None = None) -> dict:
    """Time the words again around the pinned ones, and return that as a new timing document. Nothing is stored.

    `page` is the document as the editor has it, `stored` the saved one, and `lyrics` the new text if it was
    edited. Each word of the result that was in `page` says where, in "was": counted through the song. One that
    is in `stored` says where there in "was_saved", which is what a page that has since been reloaded goes by.

    The karaoke's second aligner is then used as for a new one, `seconds` answering for it as in `run`. If it
    could not run, "second_skipped" says why.

    With `llm`, the AI timing review looks over the result. If it could not run, "review_skipped" says why.
    """
    import soundfile as sf

    from . import vad

    timed_on, _ = timing_vocals(job_dir, progress, separator)
    progress("aligning")
    lines = lyr.parse(lyrics if lyrics is not None else _lyrics_of(job_dir, page, stored))
    texts = [{"text": text} for text in lyr.words_of(lines)]
    pins, keep = {}, {}
    was = {id(w): i for i, w in enumerate(timing.flat_words(page["lines"]))}
    was_saved = {id(w): i for i, w in enumerate(timing.flat_words(stored["lines"]))}
    for i, (old, saved) in enumerate(zip(timing.earlier_selves(texts, page), timing.earlier_selves(texts, stored))):
        keep[i] = {} if old is None else {"was": was[id(old)]}
        if saved is not None:
            keep[i]["was_saved"] = was_saved[id(saved)]
        if old is not None and old.get("checked"):
            pins[i] = old["start"]
            keep[i] |= {"checked": True, "flags": [], "confidence": old.get("confidence")}
            if old.get("end_set"):
                keep[i] |= {"end": old["end"], "end_set": True}
        elif saved is None:
            keep[i]["added"] = True
        if old is not None and "marked" in old:  # a mark the request changed, or the whole of them
            keep[i]["marked"] = old["marked"]
    vocals, sr = sf.read(timed_on, dtype="float32")
    pauses = vad.pauses(vocals, sr)
    aligned = aligner(vocals, sr, lines, pauses, report=lambda f: progress("aligning", f), pins=pins)
    flat = [w for words in aligned for w in words]
    for i, kept in keep.items():
        if kept.pop("added", False):
            flat[i].flags.append("added")
    doc = timing.build(lines, aligned, pauses, stored["duration"], page.get("title", ""), page.get("artist", ""),
                       keep=keep)
    heard = None
    there = hypersync.set_up(seconds)
    if there and (name := hypersync.choose(Options.load(job_dir).aligner, there)):
        progress("aligning")
        heard, why = second_opinion(job_dir, timed_on, doc, [ln.text for ln in lines], name, there[name])
        if why:
            doc["second_skipped"] = f"{hypersync.ALIGNERS[name]} did not run: {why}"
    if llm:
        from . import review

        progress("reviewing timing")
        second = hypersync.starts(doc, heard) if heard else None
        review.review_timing(doc, llm, second)  # what it records is only for this answer: a save keeps the stored log
        if reason := review.skipped(doc["changes"]):
            doc["review_skipped"] = reason
        progress("reviewing timing")  # a cancel during the review
    timing.keep_small_moves(doc, page, heard and (lambda d: hypersync.apply(d, heard, name)))
    _as_proposal(doc, stored)
    if not llm:
        progress("aligning", 1.0)  # the last chance to cancel
    return doc


def _as_proposal(doc: dict, stored: dict) -> None:
    """What a document that re-times `stored`'s words has, for the page to save it."""
    doc["changes"] = stored.get("changes", [])  # a save adds to the stored log
    doc["realigned"] = True  # for the save: see timing.settle_ends


def fix_marked(job_dir: Path, page: dict, stored: dict, marked: list[int], llm,
               progress: Progress = _silent) -> dict:
    """Have the AI retime the marked words of `page`, the document as the editor has it. Nothing is stored.

    The result is a new timing document like `realign`'s, with the same "was" and "was_saved" on its words.
    "fixed" says how many marked words moved, and "unfixed" lists those that did not, counted through the song.
    """
    import soundfile as sf

    from . import fix

    progress("fixing words")
    timed_on = job_dir / TIMING_VOCALS  # as aligning heard the song, where they are still there
    vocals, sr = sf.read(timed_on if timed_on.exists() else job_dir / "vocals.wav", dtype="float32")
    doc, unfixed = fix.fix_marked(page, marked, vocals, sr, llm, lambda: progress("fixing words"))
    words = timing.flat_words(doc["lines"])
    places = {id(old): k for k, old in enumerate(timing.flat_words(stored["lines"]))}
    for i, (w, saved) in enumerate(zip(words, timing.earlier_selves(words, stored))):
        w["was"] = i
        if saved is not None:
            w["was_saved"] = places[id(saved)]
    _as_proposal(doc, stored)
    doc["fixed"], doc["unfixed"] = len(set(marked)) - len(unfixed), unfixed
    return doc


def realign_starts(result: dict, page: dict, stored: dict, earlier: dict | None) -> dict:
    """`result`, of `realign`, as `timing.retimed_words` is to take what aligning put where. A word that still starts
    where `page` had it, kept by `timing.keep_small_moves` or found there again, may be one a person moved there: it
    is given the start of `earlier`, the last run not yet saved, or else of `stored`, so that a save counts it."""
    doc = copy.deepcopy(result)
    words = timing.flat_words(doc["lines"])
    sent = timing.flat_words(page["lines"])
    for w, old in zip(words, timing.earlier_selves(words, earlier or stored)):
        if old is not None and "was" in w and w["start"] == sent[w["was"]]["start"] != old["start"]:
            w.update(start=old["start"], checked=old.get("checked"))
    return doc


def aligner_starts(result: dict, marked: list[int], stored: dict, earlier: dict | None) -> dict:
    """`result`, of `fix_marked`, with the words it left alone where aligning had put them, for `timing.retimed_words`
    to tell from them which a person moved: where `earlier`, the last run not yet saved, had them, else as `stored`."""
    doc = copy.deepcopy(result)
    words = timing.flat_words(doc["lines"])
    moved = set(marked) - set(result["unfixed"])
    for i, (w, old) in enumerate(zip(words, timing.earlier_selves(words, earlier or stored))):
        if i not in moved and old is not None:
            w.update(start=old["start"], checked=old.get("checked"))
    return doc


def _lyrics_of(job_dir: Path, page: dict, stored: dict) -> str:
    """The lyrics of the editor's document: as recorded, with their blocks, if those are still its words and it
    divides them into lines and sections as the stored one does. Else as it has them, to keep what is not saved."""
    recorded = job_dir / "lyrics_used.txt"
    if recorded.exists() and _division(page) == _division(stored):
        text = recorded.read_text(encoding="utf-8")
        if text.split() == [w["text"] for w in timing.flat_words(page["lines"])]:
            return text
    return timing.recorded_lyrics(page)


def _division(doc: dict) -> list:
    """How a document's words make lines and sections."""
    return [(ln["section"], len(ln["words"])) for ln in doc["lines"]]


def write_timing(job_dir: Path, doc: dict) -> None:
    write_json(job_dir / "timing.json", doc)


def save_timing(job_dir: Path, doc: dict, at: float) -> None:
    """Write a timing a person saved, and add it to the karaoke's timing history: history/00001.json and on,
    each {"at": time, "timing": document}. The first save also keeps, first, what was stored until then.

    Fails, with nothing stored or added, if the timing cannot be written, or what it replaces cannot be kept
    first. Once it is written the save stands, even without its history entry."""
    folder = job_dir / "history"
    folder.mkdir(exist_ok=True)
    kept = len(list(folder.glob("*.json")))
    first = None
    if not kept:
        stored = job_dir / "timing.json"
        first = folder / "00001.json"
        write_json(first, {"at": stored.stat().st_mtime, "timing": json.loads(stored.read_text(encoding="utf-8"))})
        kept = 1
    try:
        write_timing(job_dir, doc)
    except BaseException:
        if first:
            first.unlink()
        raise
    try:
        write_json(folder / f"{kept + 1:05}.json", {"at": at, "timing": doc})
    except OSError:
        logging.getLogger(__name__).exception("%s: the saved timing was not added to its history", job_dir.name)


def write_json(path: Path, content: dict) -> None:
    """Write a file of JSON whole, or not at all."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(content, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def render_as_asked(job_dir: Path, doc: dict, opts: Options | None = None, progress: Progress = _silent,
                    sound: Callable[[], Sound] = Sound) -> Sound:
    """`render` sounding as `sound` says when asked, now. Returns that: how the video sounds, whatever is
    saved by the time it is done."""
    asked = sound()
    render(job_dir, doc, opts, progress, asked)
    return asked


def render(job_dir: Path, doc: dict, opts: Options | None = None, progress: Progress = _silent,
           sound: Sound = Sound()) -> None:
    """Subtitles + background + video from a timing document. No AI; safe to repeat after edits."""
    if opts is None:
        opts = Options.load(job_dir)
    progress("rendering")
    size = media.RESOLUTIONS[opts.resolution]
    bg_src = next(iter(sorted(job_dir.glob("background_upload.*"))), None)
    stock = job_dir / "background_stock.jpg"
    if bg_src is None and stock.exists():
        media.make_background(job_dir / "background.png", size, stock, soften=False)
    else:
        media.make_background(job_dir / "background.png", size, bg_src)
    style = subtitles.Style(font=opts.font, highlight=opts.highlight, text=opts.text_color)
    (job_dir / "karaoke.ass").write_text(subtitles.build_ass(doc, style, break_bar=opts.break_bar), encoding="utf-8")
    tmp = job_dir / "karaoke.tmp.mp4"
    # with the backing vocals sung in the video, the guide vocal is the lead alone
    guide, backing = ("lead.wav", "backing.wav") if sound.backing else ("vocals.wav", None)
    try:
        media.render_video(job_dir, "background.png", "karaoke.ass", "instrumental.wav", guide,
                           tmp.name, float(doc["duration"]), guide_vocal=opts.guide_vocal,
                           report=lambda f: progress("rendering", f), semitones=sound.semitones,
                           backing=backing)
        progress("rendering", 1.0)  # the last chance to cancel before the earlier video is replaced
        tmp.replace(job_dir / "karaoke.mp4")
    finally:  # nothing half-written is left behind by a cancel or a failure
        tmp.unlink(missing_ok=True)
