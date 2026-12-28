"""Command line: run the pipeline on one song, serve the API, or fetch the models."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path


def cmd_make(a) -> int:
    from . import pipeline

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    src = Path(a.audio)
    shutil.copyfile(src, out / f"input{src.suffix.lower()}")
    shutil.copyfile(a.lyrics, out / "lyrics.txt")
    if a.background:
        bg = Path(a.background)
        shutil.copyfile(bg, out / f"background_upload{bg.suffix.lower()}")
    opts = pipeline.Options(title=a.title, artist=a.artist, guide_vocal=a.guide, resolution=a.resolution,
                            llm_review=a.llm_review, break_bar=not a.no_break_bar, model=a.model,
                            aligner=a.aligner).check()
    (out / "options.json").write_text(json.dumps(opts.to_dict(), indent=1))
    def step(stage: str, fraction: float | None = None) -> None:
        if fraction is None:  # once per step
            print(f"- {stage}", file=sys.stderr)

    doc = pipeline.run(out, Path(a.cache), progress=step)
    for r in doc["review"]:
        print(f"check: line {r['line'] + 1} word {r['word'] + 1} {r['text']!r} at {r['start']:.2f}s "
              f"({', '.join(r['reasons'])})", file=sys.stderr)
    for c in doc["changes"]:
        print(f"change: {json.dumps(c)}", file=sys.stderr)
    print(out / "karaoke.mp4")
    return 0


def cmd_render(a) -> int:
    from . import jobs, pipeline, timing

    out = Path(a.dir)
    doc = timing.validate(json.loads((out / "timing.json").read_text(encoding="utf-8")))
    pipeline.write_timing(out, doc)
    kept = out / "job.json"  # in a server's job folder, where the saved key is
    read = lambda: json.loads(kept.read_text()) if kept.exists() else {}
    sound = pipeline.render_as_asked(out, doc, sound=lambda: jobs.sound_of(read()))
    if kept.exists():
        pipeline.write_json(kept, {**read(), "video_key": sound.semitones, "video_backing": sound.backing,
                                   "updated": time.time()})
    print(out / "karaoke.mp4")
    return 0


def cmd_serve(a) -> int:
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(a.data), host=a.host, port=a.port)
    return 0


def cmd_fetch_models(_a) -> int:
    from . import models

    models.fetch()
    print("models ready")
    return 0


def main(argv=None) -> int:
    from . import hypersync, separate

    p = argparse.ArgumentParser(prog="karaoke")
    sub = p.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("make", help="audio + lyrics -> karaoke video")
    m.add_argument("audio")
    m.add_argument("lyrics", help="text file, one sung line per line")
    m.add_argument("-o", "--out", default="out")
    m.add_argument("--title", default="")
    m.add_argument("--artist", default="")
    m.add_argument("--guide", type=float, default=0.0, help="guide vocal level, e.g. 0.12")
    m.add_argument("--resolution", default="1080p", choices=["1080p", "720p"])
    m.add_argument("--model", default=separate.DEFAULT, choices=separate.MODELS,
                   help="separation model: htdemucs is fast, kim and resurrection are better and much slower")
    m.add_argument("--aligner", default=hypersync.DEFAULT, choices=hypersync.ALIGNERS,
                   help="second aligner, when one is set up (KARAOKE_ECHORA_CMD, KARAOKE_HYPERSYNC_CMD): "
                        "hypersync is quicker, echora leaves less to fix")
    m.add_argument("--background", help="optional background image")
    m.add_argument("--llm-review", action="store_true", help="let KARAOKE_LLM_CMD review lyrics split and flagged timings")
    m.add_argument("--no-break-bar", action="store_true", help="no break bar during a long intro or break")
    m.add_argument("--cache", default="data/stems")
    m.set_defaults(fn=cmd_make)

    r = sub.add_parser("render", help="re-render a 'make' output folder after editing its timing.json")
    r.add_argument("dir")
    r.set_defaults(fn=cmd_render)

    s = sub.add_parser("serve", help="run the web API")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--data", default=None, help="data folder (default $KARAOKE_DATA or ./data)")
    s.set_defaults(fn=cmd_serve)

    f = sub.add_parser("fetch-models", help="download the model weights (for Docker builds)")
    f.set_defaults(fn=cmd_fetch_models)

    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
