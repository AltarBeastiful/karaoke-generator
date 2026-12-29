"""HTTP API.

POST   /lyrics/search           artist, title, the file's tags and name, or the audio -> lyrics found on LRCLIB
POST   /jobs                    upload audio + lyrics -> 202 {id, ...}
POST   /jobs/{id}/cancel        stop a queued or running job
GET    /jobs                    list jobs
GET    /jobs/{id}               status, stage, error, review list, file links
GET    /jobs/{id}/timing        the timing document (JSON)
GET    /jobs/{id}/details       how it was made, what the AI review did, what is left to check
PUT    /jobs/{id}/timing        corrected timing -> re-render only (no AI)
PUT    /jobs/{id}/key           the key the song is sung in, -6 to 6 semitones; changes nothing else
POST   /jobs/{id}/render        queued to have its video made again, in the saved key
PUT    /jobs/{id}/marks         which words a person marked or unmarked; changes nothing else
POST   /jobs/{id}/align         the editor's document (+ new lyrics) -> queued to be aligned again around its pins
GET    /jobs/{id}/align         the timing document that proposes; nothing stored has changed
POST   /jobs/{id}/separate      new tracks by another model, then a re-render; the timing is kept
GET    /jobs/{id}/files/{name}  karaoke.mp4, karaoke.ass, timing.json, instrumental.wav, vocals.wav, mix.wav, lyrics_used.txt,
                                instrumental.mp3, vocals.mp3
GET    /jobs/{id}/wave          the vocals' sound wave: one peak loudness value per 10 ms
GET    /jobs/{id}/player        sing-along player: lyrics over the tracks, and Edit timing;
                                rebuilds vocals and instrumental first if they were cleared
DELETE /jobs/{id}
GET    /youtube                 whether uploading to YouTube is set up, and whether a channel is connected
POST   /jobs/{id}/youtube       the named versions, their titles and the visibility -> queued to be uploaded
POST   /youtube/connect         -> the address of Google's consent page, to connect the channel
GET    /youtube/callback        where Google sends the browser back: no API key, only a state connect gave
DELETE /youtube                 disconnect the channel
GET    /storage                 bytes used by everything stored, and the limit
GET    /health
GET    /  and  /list            every karaoke: the running and waiting ones, then the finished
GET    /new                     the form for a new one
GET    /fonts/{name}            the pages' fonts
GET    /default-background.png  what a video looks like behind the lyrics when no image is uploaded
GET    /stock-backgrounds/{name}.jpg  a ready-made background offered beside it

Set KARAOKE_API_KEY to require an "X-API-Key" header (or ?key= for links opened in a browser).
A browser that gave it either way keeps it in a cookie for a year, and is not asked again.
The YouTube routes other than GET /youtube refuse (409) without KARAOKE_YOUTUBE_CLIENT_ID and _SECRET.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from urllib.parse import quote, unquote
from typing import Callable, NamedTuple

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from . import align, details, finder, hypersync, media, pipeline, record, remote, review, separate, subtitles, timing, web, youtube as yt
from .jobs import (ACTIVE, ALIGN, COMPRESSED, FOR_UPLOAD, MIX, REBUILD, RENDER, RUN, SEPARATE, SPLIT, STEMS, UPLOAD,
                   JobStore, Sound, missing_tracks, sound_of, video_sound_of)
from .lyrics import LyricsError, parse

AUDIO_EXT = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".aiff", ".aif"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
FILES = {
    "karaoke.mp4": "video/mp4",
    "karaoke.ass": "text/plain; charset=utf-8",
    "timing.json": "application/json",
    "instrumental.wav": "audio/wav",
    "vocals.wav": "audio/wav",
    MIX: "audio/wav",
    **dict.fromkeys(COMPRESSED, "audio/mpeg"),
    "lyrics_used.txt": "text/plain; charset=utf-8",
}
MAX_UPLOAD = int(float(os.environ.get("KARAOKE_MAX_UPLOAD_MB", "80")) * 1024 * 1024)
MAX_IMAGE = 15 * 1024 * 1024
MAX_LYRICS = 20000
ALIGN_REQUEST = "align_request.json"  # what was asked to be aligned again, on disk to outlast a restart
ALIGNMENT = "alignment.json"  # and the timing that proposes, until the next one
ALIGNED = "aligned.json"  # the last result of either that there was, for a save to keep its ends
ALIGNER_STARTS = "aligner_starts.json"  # where aligning and fixing put the words, for a save to tell hand moves by


class Version(NamedTuple):
    """A video a karaoke can be uploaded as."""
    label: str  # what its title ends with
    guide_vocal: float  # how loud the vocals are in it


VERSIONS = {"karaoke": Version("Karaoke", 0.0), "with_vocals": Version("With vocals", 1.0)}
VISIBILITIES = ("public", "private")
MAX_TITLE = 100  # YouTube's limit; it also refuses < and >
DESCRIPTION = "Karaoke video: sing along with the lyrics on screen."

Runner = Callable[[str, Path, Callable[[str], None]], None]


COOKIE = "karaoke_key"


def create_app(data_dir: str | Path | None = None, run: Runner | None = None, rerender: Runner | None = None,
               fetch_lyrics: Callable | None = None,
               clean_every: float = 3600, rebuild: Runner | None = None,
               separator: separate.Separator | None = None, modal_function=None,
               better: bool | None = None, aligner: Callable | None = None, google=None,
               seconds: dict | None = None) -> FastAPI:
    data = Path(data_dir or os.environ.get("KARAOKE_DATA", "data"))
    store = JobStore(data, failed_days=float(os.environ.get("KARAOKE_FAILED_DAYS", "7")),
                     max_bytes=float(os.environ.get("KARAOKE_STORAGE_GB", "40")) * 1e9)
    google = google or yt.from_env()
    channel = yt.Channel(data, google) if google else None

    if function := modal_function or remote.from_env():
        separator = remote.OnModal(function, separator or separate.run_model)
    # Kim and Resurrection are offered only with Modal: on a processor they take far too long.
    better = bool(function) if better is None else better
    preferred = "resurrection" if better else separate.DEFAULT  # of a new karaoke
    if seconds is None:  # the second aligners that are not commands on this computer
        seconds = {} if modal_function else remote.aligners_from_env()
    timers = hypersync.set_up(seconds)  # those a new karaoke can ask for

    def offered(model: str) -> None:
        if not better and separate.MODELS[model].roformer:
            raise HTTPException(400, "High quality and Alternative need Modal, which is not set up on this server")

    def about_modal(job_id) -> dict:
        """What a separation of this karaoke is given about Modal: see `pipeline.separate_song`."""
        return {"tried": store.get(job_id).get("fallback_key"),
                "fell_back": lambda key, why: store.update(job_id, separation_fallback=why, fallback_key=key)}

    def note_fallback(job_id, step):
        """The tracks are now those of this separation step: say why they are not from Modal, if so."""
        store.update(job_id, separation_fallback=step.get("fallback"))

    def sound_to_render(job_id) -> Sound:
        """How a video made now sounds."""
        return sound_of(store.get(job_id))

    def made_in(job_id, sound: Sound) -> None:
        """Keep how the karaoke's video sounds: what is saved may have changed since it was rendered."""
        store.update(job_id, video_key=sound.semitones, video_backing=sound.backing)

    def default_run(job_id, d, progress):
        doc = pipeline.run(d, store.cache_dir, progress, lock=store.lock, separator=separator,
                           sound=partial(sound_to_render, job_id), made_in=partial(made_in, job_id), seconds=seconds,
                           **about_modal(job_id))
        store.update(job_id, review=doc["review"], changes=doc["changes"],
                     review_skipped=review.skipped(doc["changes"]))
        steps = (record.load(d) or {}).get("steps", [])
        note_fallback(job_id, next((s for s in steps if s["name"] == "separate"), {}))

    def default_rerender(job_id, d, progress):
        if missing_tracks(store.get(job_id), d):  # asked for after they were cleared
            default_rebuild(job_id, d, progress)
        doc = json.loads((d / "timing.json").read_text(encoding="utf-8"))
        made_in(job_id, pipeline.render_as_asked(d, doc, progress=progress, sound=partial(sound_to_render, job_id)))

    def default_rebuild(job_id, d, progress):
        step = pipeline.rebuild(d, store.cache_dir, progress, lock=store.lock, separator=separator,
                                **about_modal(job_id))
        note_fallback(job_id, step)
        if store.get(job_id).get("split"):
            pipeline.split_vocals(d, store.cache_dir, progress, separator)

    def split(job_id, d, progress):
        if not all((d / stem).exists() for stem in STEMS):
            default_rebuild(job_id, d, progress)
        pipeline.split_vocals(d, store.cache_dir, progress, separator)
        store.update(job_id, split=True)

    def separate_again(job_id, d, progress):
        made = pipeline.separate_again(d, store.cache_dir, store.get(job_id)["separate_model"], progress,
                                       lock=store.lock, separator=separator,
                                       switched=lambda opts, sound: store.update(
                                           job_id, options=opts.to_dict(), video_key=sound.semitones,
                                           video_backing=sound.backing),
                                       sound=partial(sound_to_render, job_id),
                                       split=bool(store.get(job_id).get("split")),
                                       **about_modal(job_id))
        note_fallback(job_id, made)

    def align_again(job_id, d, progress):
        asked = json.loads((d / ALIGN_REQUEST).read_text(encoding="utf-8"))
        stored = json.loads((d / "timing.json").read_text(encoding="utf-8"))
        p = d / ALIGNER_STARTS  # of an earlier run whose result the page had not saved
        earlier = json.loads(p.read_text(encoding="utf-8")) if asked.get("realigned") and p.exists() else None
        if marked := asked.get("marked"):  # asked for by name: the karaoke's AI review option has no say
            doc = pipeline.fix_marked(d, asked["timing"], stored, marked, review.CommandLLM(), progress)
            starts = pipeline.aligner_starts(doc, marked, stored, earlier)
        else:
            llm = review.CommandLLM() if (store.get(job_id).get("options") or {}).get("llm_review") else None
            doc = pipeline.realign(d, asked["timing"], stored, asked["lyrics"], aligner or align.align, progress,
                                   llm=llm, seconds=seconds,
                                   separator=separator)
            starts = pipeline.realign_starts(doc, asked["timing"], stored, earlier)
        pipeline.write_json(d / ALIGNER_STARTS, starts)
        pipeline.write_json(d / ALIGNED, doc)
        pipeline.write_json(d / ALIGNMENT, doc)

    def video_of(job_id, d, name, sound, progress) -> Path:
        """The video to upload as this version: the karaoke's own if it sounds like it, and as `sound` says,
        and shows the timing as saved, or else one rendered for the upload, after making cleared tracks again."""
        guide_vocal = VERSIONS[name].guide_vocal
        same_sound = video_sound_of(store.get(job_id)) == sound
        if not video_behind(d) and same_sound and pipeline.Options.load(d).guide_vocal == guide_vocal:
            return d / "karaoke.mp4"
        if missing_tracks(store.get(job_id), d):
            actions[REBUILD](job_id, d, progress)
        return pipeline.render_copy(d, d / FOR_UPLOAD, guide_vocal, progress, sound)

    def upload(job_id, d, progress):
        if not channel:
            raise yt.UploadError(yt.NOT_SET_UP)
        made = (d / "karaoke.mp4").stat().st_mtime  # which making of the video this is
        asked = store.get(job_id)["upload_request"]
        sound = sound_to_render(job_id)  # the same for every version, whatever is pressed meanwhile
        while asked["versions"]:
            version, *rest = asked["versions"]
            shutil.rmtree(d / FOR_UPLOAD, ignore_errors=True)  # left by a server that stopped
            try:
                try:
                    video = video_of(job_id, d, version["name"], sound, progress)
                except Exception as e:  # ours, not Google's: it holds no secret, so it is told and logged
                    label = VERSIONS[version["name"]].label
                    logging.getLogger(__name__).exception("job %s: could not make the %s video", job_id, label)
                    raise yt.UploadError(f"could not make the {label} video: {type(e).__name__}: {e}") from None
                progress("uploading", 0.0)
                link = channel.upload(video, version["title"], DESCRIPTION, asked["visibility"],
                                      lambda done: progress("uploading", done))
                # one write, with nothing that can be cancelled before it: what YouTube has is never sent twice
                sent = {"link": link, "title": version["title"], "visibility": asked["visibility"],
                        "time": time.time(), "made": made}
                asked = {**asked, "versions": rest}
                with store.lock:
                    records = store.get(job_id).get("youtube") or {}
                    store.update(job_id, youtube={**records, version["name"]: sent}, upload_request=asked)
            finally:
                shutil.rmtree(d / FOR_UPLOAD, ignore_errors=True)

    actions = {RUN: run or default_run, RENDER: rerender or default_rerender,
               REBUILD: rebuild or default_rebuild, SEPARATE: separate_again, ALIGN: align_again, UPLOAD: upload,
               SPLIT: split}

    def clean_up_until(stop: threading.Event) -> None:
        while True:
            try:
                store.clean_up()
            except Exception:  # a clean-up that fails is tried again next time
                logging.getLogger(__name__).exception("clean-up failed")
            if stop.wait(clean_every):
                return

    @asynccontextmanager
    async def lifespan(_app):
        store.resume(actions)  # re-queue jobs a restart interrupted
        stop = threading.Event()
        cleaner = threading.Thread(target=clean_up_until, args=(stop,), name="karaoke-clean-up", daemon=True)
        cleaner.start()
        yield
        stop.set()
        cleaner.join()
        store.shutdown()

    app = FastAPI(title="karaoke-generator", version="0.1.0", lifespan=lifespan)
    app.state.store = store

    def auth(request: Request):
        key = os.environ.get("KARAOKE_API_KEY")
        if not key:
            return

        def right(given: str | None) -> bool:
            return secrets.compare_digest((given or "").encode(), key.encode())

        if right(request.headers.get("x-api-key")) or right(request.query_params.get("key")):
            request.state.key = key
            return
        # The browser sends the cookie by itself, also on another site's behalf: to change
        # something with it, the browser must say the request comes from these pages.
        ours = request.method in ("GET", "HEAD") or request.headers.get("sec-fetch-site") == "same-origin"
        if not (ours and right(unquote(request.cookies.get(COOKIE, "")))):
            raise HTTPException(401, "missing or wrong API key")

    @app.middleware("http")
    async def keep_key(request: Request, call_next):
        response = await call_next(request)
        if key := getattr(request.state, "key", None):
            response.set_cookie(COOKIE, quote(key, safe=""), max_age=365 * 24 * 3600, httponly=True,
                                samesite="lax", secure=request.url.scheme == "https")
        return response

    def job_or_404(job_id: str) -> dict:
        try:
            return store.get(job_id)
        except KeyError:
            raise HTTPException(404, "no such karaoke") from None

    def video_behind(d: Path) -> bool:
        """Whether there are timings the video does not show: saved after it was made, as when the re-render
        of a save failed or was cancelled, or never made into one."""
        doc, video = d / "timing.json", d / "karaoke.mp4"
        return doc.exists() and (not video.exists() or doc.stat().st_mtime > video.stat().st_mtime)

    def public(job: dict, request: Request) -> dict:
        d = store.dir(job["id"])
        base = str(request.base_url).rstrip("/") + f"/jobs/{job['id']}"
        keep = ("id", "status", "stage", "error", "action", "created", "updated", "finished", "options", "review",
                "changes", "review_skipped",
                "separation_fallback", "filename", "cancelled_at", "align_error", "fixing",
                "youtube", "upload_error", "split_error")
        out = {k: job.get(k) for k in keep}
        video = d / "karaoke.mp4"
        if out["youtube"] and video.exists():  # out of date: the video has been made again since it was uploaded
            made = video.stat().st_mtime
            out["youtube"] = {name: {**sent, "outdated": sent["made"] != made} for name, sent in out["youtube"].items()}
        out["youtube_titles"] = {name: default_title(job, v.label) for name, v in VERSIONS.items()}
        uploading = job.get("action") == UPLOAD and job["status"] in ACTIVE
        left = job["upload_request"]["versions"] if uploading else []
        out["uploading_version"] = left[0]["name"] if left else None
        out["position"] = store.position(job["id"])
        running = job["status"] == "running"
        out["started"] = job.get("started") if running else None
        # counted here, so that a browser with its clock wrong still shows the right time
        out["elapsed"] = max(0.0, time.time() - job["started"]) if running and job.get("started") else None
        out["fraction"] = store.fraction(job["id"])
        out["cancelling"] = bool(job.get("cancelling"))
        # jobs saved before an option existed report its default
        out["options"] = {**pipeline.Options().to_dict(), **(job.get("options") or {})}
        out["key"], out["backing"] = sound_of(job)
        out["video_key"], out["video_backing"] = video_sound_of(job)
        out["split"] = bool(job.get("split"))
        out["video_behind"] = video_behind(d)
        out["files"] = {n: f"{base}/files/{n}" for n in FILES if (d / n).exists()}
        out["player"] = f"{base}/player" if (d / "timing.json").exists() else None
        return out

    async def save_upload(up: UploadFile, dst: Path, limit: int) -> None:
        size = 0
        with open(dst, "wb") as f:
            while chunk := await up.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"{up.filename or 'file'} is larger than {limit // (1024 * 1024)} MB")
                f.write(chunk)
        if size == 0:
            raise HTTPException(400, f"{up.filename or 'file'} is empty")

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/", response_class=HTMLResponse)
    @app.get("/list", response_class=HTMLResponse)
    def karaoke_list():
        return web.list_html(better, channel is not None)

    @app.get("/about", response_class=HTMLResponse)
    @app.get("/privacy", response_class=HTMLResponse)
    def public_page(request: Request):
        if channel is None:  # they are there for Google, so only where uploading to YouTube is set up
            raise HTTPException(404, "Not Found")
        return web.PUBLIC_PAGES[request.url.path.rsplit("/", 1)[-1]]

    @app.get("/new", response_class=HTMLResponse)
    def form():
        return web.form_html(better, timers)

    @app.get("/music-metadata.js")
    def tag_reader():
        return FileResponse(web.PAGES / "vendor" / "music-metadata.js", media_type="text/javascript")

    @app.get("/signalsmith-stretch.mjs")
    def pitch_shifter():
        return FileResponse(web.PAGES / "vendor" / "signalsmith-stretch.mjs", media_type="text/javascript")

    @app.get("/fonts/{name}")
    def font(name: str):
        if name not in web.FONTS:
            raise HTTPException(404, "no such font")
        return FileResponse(web.FONTS[name], media_type="font/woff2")

    @app.get("/favicon.svg")
    def favicon():
        return FileResponse(web.PAGES / "favicon.svg", media_type="image/svg+xml")

    @app.get("/default-background.png")
    def default_background():
        return Response(web.default_background(), media_type="image/png")

    @app.get("/stock-backgrounds/{name}.jpg")
    def stock_background_image(name: str):
        path = media.stock_backgrounds().get(name)  # only the listed names: the address is never a path
        if path is None:
            raise HTTPException(404, "no such background")
        return FileResponse(path, media_type="image/jpeg")

    @app.post("/lyrics/search", dependencies=[Depends(auth)])
    async def search_lyrics(
        artist: str = Form(""),
        title: str = Form(""),
        audio: UploadFile | None = File(None),
        # what the upload form reads in the browser, instead of sending the audio
        tag_artist: str = Form(""),
        tag_title: str = Form(""),
        filename: str = Form(""),
        duration: float | None = Form(None),
    ):
        tags, name = {"artist": tag_artist[:300], "title": tag_title[:300]}, filename[:300]
        if duration is not None and not 0 < duration < float("inf"):
            duration = None
        if audio is not None and audio.filename:
            name = audio.filename
            ext = Path(name).suffix.lower()
            if ext not in AUDIO_EXT:
                raise HTTPException(400, f"audio must be one of {sorted(AUDIO_EXT)}")
            with tempfile.TemporaryDirectory() as tmp:
                song = Path(tmp) / f"song{ext}"
                await save_upload(audio, song, MAX_UPLOAD)
                try:
                    tags = await run_in_threadpool(media.probe_tags, song)
                    duration = await run_in_threadpool(media.probe_duration, song)
                except (media.MediaError, ValueError):
                    pass  # an unreadable file still has a name to search by
        found_artist, found_title, guessed = finder.guess(tags, name)
        guessed = guessed and not artist.strip() and not title.strip() and bool(found_artist and found_title)
        artist, title = artist.strip()[:120] or found_artist, title.strip()[:120] or found_title
        try:
            fetch = fetch_lyrics
            if guessed:
                artist, title, fetch = await run_in_threadpool(finder.either_order, artist, title, fetch)
            matches = await run_in_threadpool(finder.search, artist, title, duration, fetch)
        except finder.FinderError as e:
            raise HTTPException(502, str(e)) from None
        return {"artist": artist, "title": title, "guessed": guessed, "matches": matches}

    @app.post("/jobs", status_code=202, dependencies=[Depends(auth)])
    async def create_job(
        request: Request,
        audio: UploadFile = File(...),
        lyrics: str = Form(...),
        rights_confirmed: bool = Form(False),
        title: str = Form(""),
        artist: str = Form(""),
        guide_vocal: float = Form(0.0),
        resolution: str = Form("1080p"),
        llm_review: bool = Form(False),
        highlight: str = Form("#FFC840"),
        text_color: str = Form("#FFFFFF"),
        break_bar: bool = Form(True),
        model: str = Form(""),
        second_aligner: str = Form("", alias="aligner"),
        background: UploadFile | None = File(None),
        stock_background: str = Form(""),
    ):
        if not rights_confirmed:
            raise HTTPException(400, "set rights_confirmed=true: only upload music and lyrics you have the rights to")
        if len(lyrics) > MAX_LYRICS:
            raise HTTPException(400, "lyrics are too long")
        model = model or preferred
        timer = second_aligner or hypersync.choose(hypersync.DEFAULT, timers) or hypersync.DEFAULT
        try:
            parse(lyrics)
            opts = pipeline.Options(title=title, artist=artist, guide_vocal=guide_vocal, resolution=resolution,
                                    llm_review=llm_review, highlight=highlight, text_color=text_color,
                                    break_bar=break_bar, model=model, aligner=timer).check()
        except (LyricsError, ValueError) as e:
            raise HTTPException(400, str(e)) from None
        offered(model)
        if second_aligner and second_aligner not in timers:
            raise HTTPException(400, f"{hypersync.ALIGNERS[second_aligner]} is not set up on this server")
        ext = Path(audio.filename or "").suffix.lower()
        if ext not in AUDIO_EXT:
            raise HTTPException(400, f"audio must be one of {sorted(AUDIO_EXT)}")
        bg_ext = None
        if background is not None and background.filename:
            bg_ext = Path(background.filename).suffix.lower()
            if bg_ext not in IMAGE_EXT:
                raise HTTPException(400, f"background must be one of {sorted(IMAGE_EXT)}")

        stock = media.stock_backgrounds().get(stock_background)
        if stock_background and stock is None:
            raise HTTPException(400, f"stock_background must be one of {sorted(media.stock_backgrounds())}")

        if await run_in_threadpool(store.full):
            raise HTTPException(507, f"storage is full: videos, uploaded songs and timing have reached the limit of "
                                     f"{store.max_bytes / 1e9:g} GB. Delete a karaoke to make room")

        job_id, d = store.new()
        try:
            await save_upload(audio, d / f"input{ext}", MAX_UPLOAD)
            if bg_ext:
                await save_upload(background, d / f"background_upload{bg_ext}", MAX_IMAGE)
            elif stock:  # a copy, so that rendering again finds it whatever the app ships then
                shutil.copyfile(stock, d / "background_stock.jpg")
        except HTTPException:
            shutil.rmtree(d, ignore_errors=True)
            raise
        (d / "lyrics.txt").write_text(lyrics, encoding="utf-8")
        (d / "options.json").write_text(json.dumps(opts.to_dict(), indent=1))
        now = time.time()
        store.save({"id": job_id, "status": "queued", "created": now, "updated": now, "options": opts.to_dict(),
                    "filename": Path(audio.filename).name})
        store.submit(job_id, RUN, actions[RUN])
        await run_in_threadpool(store.make_room)
        return public(store.get(job_id), request)

    @app.get("/jobs", dependencies=[Depends(auth)])
    def list_jobs(request: Request):
        return [public(j, request) for j in store.list()]

    @app.get("/storage", dependencies=[Depends(auth)])
    def storage():
        return {"used": store.used(), "limit": int(store.max_bytes)}

    def set_up() -> yt.Channel:
        if not channel:
            raise HTTPException(409, yt.NOT_SET_UP)
        return channel

    @app.get("/youtube", dependencies=[Depends(auth)])
    def youtube_status():
        return {"available": channel is not None, "connected": channel is not None and channel.connected()}

    @app.post("/youtube/connect", dependencies=[Depends(auth)])
    def connect_youtube(request: Request):
        # Google wants exactly the address the OAuth client lists
        return {"url": set_up().start(str(request.base_url).rstrip("/") + "/youtube/callback")}

    # no key: Google sends the browser here, and only a state that a request with the key was given counts
    @app.get("/youtube/callback")
    def youtube_callback(state: str = "", code: str = "", error: str = ""):
        outcome = set_up().finish(state, code, error)
        return RedirectResponse(f"../list?youtube={outcome}", status_code=303)

    @app.delete("/youtube", dependencies=[Depends(auth)])
    def disconnect_youtube():
        set_up().disconnect()
        return youtube_status()

    @app.get("/jobs/{job_id}", dependencies=[Depends(auth)])
    def get_job(job_id: str, request: Request):
        return public(job_or_404(job_id), request)

    @app.get("/jobs/{job_id}/timing", dependencies=[Depends(auth)])
    def get_timing(job_id: str):
        job_or_404(job_id)
        p = store.dir(job_id) / "timing.json"
        if not p.exists():
            raise HTTPException(409, "timing is not ready yet")
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/jobs/{job_id}/details", dependencies=[Depends(auth)])
    def get_details(job_id: str):
        job_or_404(job_id)
        return details.details(store.dir(job_id))

    def editable_timing(job_id: str, doc) -> tuple[Path, dict, dict]:
        """With the lock held: refuse unless the karaoke's timing can be edited now. Returns its folder, its
        stored timing, and `doc`, an edit of that, with its ends settled and checked."""
        if job_or_404(job_id)["status"] in ACTIVE:
            raise HTTPException(409, "this karaoke is still running")
        d = store.dir(job_id)
        if not (d / "timing.json").exists() or not (d / "instrumental.wav").exists():
            raise HTTPException(409, "this karaoke has no timing to edit (did it fail before aligning, "
                                     "or was its audio cleared? Opening the sing-along player rebuilds it)")
        old = json.loads((d / "timing.json").read_text(encoding="utf-8"))
        try:
            realigned = isinstance(doc, dict) and bool(doc.pop("realigned", False))
            p = d / ALIGNED
            proposal = json.loads(p.read_text(encoding="utf-8")) if realigned and p.exists() else None
            timing.settle_ends(doc, old, realigned, proposal)  # before validating: a start may have passed its old end
            doc = timing.validate(doc, duration=old["duration"])
        except (ValueError, timing.TimingError) as e:
            raise HTTPException(400, f"invalid timing: {e}") from None
        return d, old, doc

    def save_timing(job_id: str, doc) -> None:
        # one step under the lock: neither a clean-up, a deletion nor a rebuild can come in between
        with store.lock:
            realigned = isinstance(doc, dict) and bool(doc.get("realigned"))  # taken off by the check
            d, old, doc = editable_timing(job_id, doc)
            differ = timing.words_differ(doc, old)
            timing.settle_marks(doc, old)
            doc["pauses"] = old.get("pauses", [])
            proposal = None
            if realigned:  # a run that failed or was cancelled leaves the earlier one's
                p = d / ALIGNER_STARTS
                proposal = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"lines": []}
            saved = {"by": "user", "field": "timing", "at": time.time(),
                     "words": timing.retimed_words(doc, old, proposal)}
            flat = timing.flat_words(doc["lines"])
            saved["pushed"] = [i for i in saved["words"] if "pushed" in flat[i].get("flags", [])]
            if realigned:  # hand times that aligning or fixing replaced: see noteSavedByHand in the player
                saved["replaced"] = [i for i, (w, o) in enumerate(zip(flat, timing.earlier_selves(flat, old)))
                                     if o is not None and w["start"] != o["start"] and i not in saved["words"]]
            doc["changes"] = timing.follow_words(old.get("changes", []), doc, old) + [saved]
            if differ:  # the uploaded lyrics.txt stays as it was
                (d / "lyrics_used.txt").write_text(timing.recorded_lyrics(doc), encoding="utf-8")
            pipeline.save_timing(d, doc, saved["at"])
            store.update(job_id, review=doc["review"], changes=doc["changes"])
            store.submit(job_id, RENDER, actions[RENDER])

    def save_marks(job_id: str, body) -> list[list]:
        """Set and remove the marks asked for, all of them or, if a word is no longer where the request has it,
        none. Returns those that are not where they were said to be."""
        wrong = HTTPException(400, "send {\"mark\": [[place, text], …], \"unmark\": [[place, text], …]}: words by "
                                   "their place in the song, counted from 0, and their text")
        if not isinstance(body, dict):
            raise wrong
        mark, unmark = body.get("mark", []), body.get("unmark", [])
        with store.lock:  # no render is waited for: it does not look at marks
            job_or_404(job_id)
            d = store.dir(job_id)
            if not (d / "timing.json").exists():
                raise HTTPException(409, "timing is not ready yet")
            doc = json.loads((d / "timing.json").read_text(encoding="utf-8"))
            words = timing.flat_words(doc["lines"])
            if not all(isinstance(named, list) and all(
                    isinstance(w, list) and len(w) == 2 and type(w[0]) is int and 0 <= w[0] < len(words)
                    and isinstance(w[1], str) for w in named) for named in (mark, unmark)):
                raise wrong
            gone = [w for w in mark + unmark if words[w[0]]["text"] != w[1]]
            if gone:
                return gone
            for i, _ in mark:
                words[i]["marked"] = True
            for i, _ in unmark:
                words[i].pop("marked", None)
            # marks leave its time: the video is no further behind, and the timing history goes by it
            made = (d / "timing.json").stat()
            pipeline.write_timing(d, doc)
            os.utime(d / "timing.json", ns=(made.st_atime_ns, made.st_mtime_ns))
        return []

    @app.put("/jobs/{job_id}/marks", status_code=204, dependencies=[Depends(auth)])
    async def put_marks(job_id: str, request: Request):
        job_or_404(job_id)
        try:
            body = await request.json()
        except ValueError as e:
            raise HTTPException(400, f"invalid marks: {e}") from None
        if gone := await run_in_threadpool(save_marks, job_id, body):
            said = ", ".join(f"\u201c{text}\u201d" for _, text in gone)
            return JSONResponse({"detail": f"the lyrics were changed: {said} is not where it was",
                                 "refused": [i for i, _ in gone]}, status_code=409)
        return Response(status_code=204)

    def save_key(job_id: str, key: int) -> None:
        with store.lock:
            job_or_404(job_id)
            # in job.json, not the options: separating again writes back the options it started with
            store.update(job_id, key=key)

    @app.put("/jobs/{job_id}/key", status_code=204, dependencies=[Depends(auth)])
    async def put_key(job_id: str, request: Request):
        job_or_404(job_id)
        try:
            key = (await request.json())["key"]
        except (ValueError, KeyError, TypeError):
            key = None
        if type(key) is not int or not -6 <= key <= 6:
            raise HTTPException(400, "send {\"key\": semitones from the original, a whole number from -6 to 6}")
        await run_in_threadpool(save_key, job_id, key)
        return Response(status_code=204)

    def save_backing(job_id: str, on: bool) -> None:
        with store.lock:
            if on and not job_or_404(job_id).get("split"):
                raise HTTPException(409, "the backing vocals have not been split from the lead")
            store.update(job_id, backing=on)

    @app.put("/jobs/{job_id}/backing", status_code=204, dependencies=[Depends(auth)])
    async def put_backing(job_id: str, request: Request):
        job_or_404(job_id)
        try:
            on = (await request.json())["on"]
        except (ValueError, KeyError, TypeError):
            on = None
        if type(on) is not bool:
            raise HTTPException(400, "send {\"on\": true or false}: whether the video has the backing vocals")
        await run_in_threadpool(save_backing, job_id, on)
        return Response(status_code=204)

    @app.post("/jobs/{job_id}/split", status_code=202, dependencies=[Depends(auth)])
    def post_split(job_id: str, request: Request):
        if not better:  # as for Kim and Resurrection: on a processor it takes far too long
            raise HTTPException(400, "Splitting the backing vocals needs Modal, which is not set up on this server")
        with store.lock:  # nothing else may be queued in between
            if job_or_404(job_id)["status"] in ACTIVE:
                raise HTTPException(409, "this karaoke is still running")
            if not (store.dir(job_id) / "timing.json").exists():
                raise HTTPException(409, "this karaoke was not finished: it has no vocals to split")
            store.submit(job_id, SPLIT, actions[SPLIT])
        return public(store.get(job_id), request)

    @app.post("/jobs/{job_id}/render", status_code=202, dependencies=[Depends(auth)])
    def post_render(job_id: str, request: Request):
        with store.lock:  # as for a timing save: nothing else may be queued in between
            if job_or_404(job_id)["status"] in ACTIVE:
                raise HTTPException(409, "this karaoke is still running")
            if not (store.dir(job_id) / "timing.json").exists():
                raise HTTPException(409, "this karaoke was not finished: there are no lyrics timings to show")
            store.submit(job_id, RENDER, actions[RENDER])
        return public(store.get(job_id), request)

    @app.put("/jobs/{job_id}/timing", status_code=202, dependencies=[Depends(auth)])
    async def put_timing(job_id: str, request: Request):
        job_or_404(job_id)
        try:
            doc = await request.json()
        except ValueError as e:
            raise HTTPException(400, f"invalid timing: {e}") from None
        await run_in_threadpool(save_timing, job_id, doc)
        return public(store.get(job_id), request)

    def ask_to_align(job_id: str, body) -> None:
        if not isinstance(body, dict):
            raise HTTPException(400, "send {\"timing\": the timing document, \"lyrics\": the new text if edited}")
        lyrics, marked = body.get("lyrics"), body.get("marked")
        if lyrics is not None:
            if not isinstance(lyrics, str) or len(lyrics) > MAX_LYRICS:
                raise HTTPException(400, "lyrics are too long")
            try:
                parse(lyrics)
            except LyricsError as e:
                raise HTTPException(400, str(e)) from None
        timed = body.get("timing")
        realigned = isinstance(timed, dict) and bool(timed.get("realigned"))  # taken off by the check
        with store.lock:  # refused as a save would be
            d, _, doc = editable_timing(job_id, body.get("timing"))
            if not (d / "vocals.wav").exists():
                raise HTTPException(409, "the vocals were cleared: opening the sing-along player rebuilds them")
            if marked is not None:
                count = len(timing.flat_words(doc["lines"]))
                if not (isinstance(marked, list) and marked
                        and all(type(i) is int and 0 <= i < count for i in marked)):
                    raise HTTPException(400, "\"marked\" lists words by their place in the song, counted from 0")
            pipeline.write_json(d / ALIGN_REQUEST, {"timing": doc, "lyrics": lyrics, "marked": marked,
                                                     "realigned": realigned})
            (d / ALIGNMENT).unlink(missing_ok=True)
            store.update(job_id, fixing=marked is not None)
            store.submit(job_id, ALIGN, actions[ALIGN])

    @app.post("/jobs/{job_id}/align", status_code=202, dependencies=[Depends(auth)])
    async def post_align(job_id: str, request: Request):
        job_or_404(job_id)
        try:
            body = await request.json()
        except ValueError as e:
            raise HTTPException(400, f"invalid request: {e}") from None
        await run_in_threadpool(ask_to_align, job_id, body)
        return public(store.get(job_id), request)

    @app.get("/jobs/{job_id}/align", dependencies=[Depends(auth)])
    def get_alignment(job_id: str):
        job_or_404(job_id)
        p = store.dir(job_id) / ALIGNMENT
        if not p.exists():
            raise HTTPException(404, "there is no alignment to show")
        return json.loads(p.read_text(encoding="utf-8"))

    @app.post("/jobs/{job_id}/separate", status_code=202, dependencies=[Depends(auth)])
    def post_separate(job_id: str, request: Request, model: str = Form(...)):
        with store.lock:  # as for a timing save: nothing else may be queued in between
            if job_or_404(job_id)["status"] in ACTIVE:
                raise HTTPException(409, "this karaoke is still running")
            d = store.dir(job_id)
            if not (d / "timing.json").exists():
                raise HTTPException(409, "this karaoke was not finished: there are no lyrics timings to keep")
            try:
                dataclasses.replace(pipeline.Options.load(d), model=model).check()
            except ValueError as e:
                raise HTTPException(400, str(e)) from None
            offered(model)
            store.update(job_id, separate_model=model)
            store.submit(job_id, SEPARATE, actions[SEPARATE])
        return public(store.get(job_id), request)

    def song_name(job: dict) -> str:
        """The karaoke's artist and title, or else the uploaded file's name."""
        options = job.get("options") or {}
        called = " - ".join(x for x in (options.get("artist"), options.get("title")) if x) if options.get("title") else ""
        return called or Path(job.get("filename") or "").stem

    def default_title(job: dict, suffix: str) -> str:
        """The title offered for an upload, shortened to what YouTube takes."""
        suffix = f" ({suffix})"
        called = " ".join(re.sub(r"[\x00-\x1f<>]+", " ", song_name(job)).split()) or "Untitled"
        return called[:MAX_TITLE - len(suffix)].rstrip() + suffix

    def upload_request(body) -> dict:
        """What was asked to be uploaded, checked."""
        shape = 'send {"versions": [{"name": "karaoke", "title": ...}], "visibility": "public" or "private"}'
        if not isinstance(body, dict):
            raise HTTPException(400, shape)
        versions, visibility = body.get("versions"), body.get("visibility")
        if visibility not in VISIBILITIES or not isinstance(versions, list) or not versions:
            raise HTTPException(400, shape)
        asked = []
        for version in versions:
            name, title = (version.get("name"), version.get("title")) if isinstance(version, dict) else (None, None)
            if not isinstance(name, str) or not isinstance(title, str):
                raise HTTPException(400, shape)
            if name not in VERSIONS or name in (v["name"] for v in asked):
                raise HTTPException(400, f"versions are named, each at most once, from: {', '.join(VERSIONS)}")
            title = title.strip()
            try:
                title.encode()
            except UnicodeEncodeError:
                raise HTTPException(400, "a title holds characters that are not text") from None
            if not title:
                raise HTTPException(400, "give every version a title")
            if len(title) > MAX_TITLE or "<" in title or ">" in title:
                raise HTTPException(400, f"a title can have at most {MAX_TITLE} characters, and no < or >")
            asked.append({"name": name, "title": title})
        return {"versions": asked, "visibility": visibility}

    def ask_to_upload(job_id: str, body) -> None:
        connection = set_up()
        asked = upload_request(body)
        with store.lock:  # as for a timing save: nothing else may be queued in between
            job = job_or_404(job_id)
            if job["status"] in ACTIVE:
                raise HTTPException(409, "this karaoke is still running")
            if not (store.dir(job_id) / "karaoke.mp4").exists():
                raise HTTPException(409, "this karaoke has no video to upload")
            if not connection.connected():
                raise HTTPException(409, yt.NOT_CONNECTED)
            store.update(job_id, upload_request=asked)
            store.submit(job_id, UPLOAD, actions[UPLOAD])

    @app.post("/jobs/{job_id}/youtube", status_code=202, dependencies=[Depends(auth)])
    async def post_upload(job_id: str, request: Request):
        set_up()
        job_or_404(job_id)
        try:
            body = await request.json()
        except ValueError as e:
            raise HTTPException(400, f"invalid request: {e}") from None
        await run_in_threadpool(ask_to_upload, job_id, body)
        return public(store.get(job_id), request)

    def download_name(job: dict) -> str:
        """What the video is saved as."""
        called = song_name(job)
        # what a file name cannot hold, on one system or another
        called = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", called)
        return (" ".join(called.split()).strip(". ")[:150] or "karaoke") + ".mp4"

    encoding = {name: threading.Lock() for name in COMPRESSED}  # one maker of each at a time

    def compress_track(job_id: str, name: str) -> None:
        """Make the compressed copy of a track, if it is not there and the track is."""
        out, src = store.dir(job_id) / name, store.dir(job_id) / COMPRESSED[name]

        def track():
            try:
                stat = src.stat()
            except FileNotFoundError:
                return None
            return stat.st_ino, stat.st_mtime_ns

        with encoding[name]:
            was = track()
            if out.exists() or was is None:
                return
            tmp = out.with_name(name + ".tmp")
            try:
                # encoding takes seconds: not under the store's lock, so the track may be cleared or
                # replaced meanwhile, and the copy of what is gone must not be kept
                media.compress(src, tmp)
                with store.lock:
                    if track() == was:
                        tmp.replace(out)
            except media.MediaError:
                if track() == was:
                    raise
            finally:
                tmp.unlink(missing_ok=True)

    @app.get("/jobs/{job_id}/files/{name}", dependencies=[Depends(auth)])
    def get_file(job_id: str, name: str):
        job_or_404(job_id)
        if name not in FILES:
            raise HTTPException(404, "no such file")
        p = store.dir(job_id) / name
        if name == MIX:
            with store.lock:  # one maker at a time, and no clean-up in between
                stems = [store.dir(job_id) / n for n in STEMS]
                if not p.exists() and all(s.exists() for s in stems):
                    media.mix(*stems, p)
        elif name in COMPRESSED:
            compress_track(job_id, name)
        if not p.exists():
            raise HTTPException(404, "file not ready")
        called = download_name(store.get(job_id)) if name == "karaoke.mp4" else name
        return FileResponse(p, media_type=FILES[name], filename=called)

    @app.get("/jobs/{job_id}/wave", dependencies=[Depends(auth)])
    def get_wave(job_id: str):
        job_or_404(job_id)
        p = store.dir(job_id) / "vocals.wav"
        if not p.exists():
            raise HTTPException(404, "the vocals are not there: not separated yet, or cleared "
                                     "(opening the sing-along player rebuilds them)")
        return {"peaks": media.outline(p)}

    @app.get("/jobs/{job_id}/player", response_class=HTMLResponse, dependencies=[Depends(auth)])
    def player(job_id: str, request: Request):
        job = job_or_404(job_id)
        d = store.dir(job_id)
        if not (d / "timing.json").exists():
            raise HTTPException(409, "timing is not ready yet")
        store.use_stems(job_id, actions[REBUILD])
        doc = json.loads((d / "timing.json").read_text(encoding="utf-8"))
        opts = pipeline.Options.load(d)
        key = request.query_params.get("key", "")
        style = subtitles.Style(font=opts.font, highlight=opts.highlight, text=opts.text_color)
        return web.player_html(job_id, subtitles.screen(doc, style, opts.break_bar), key, opts.model, sound_of(job),
                               video_sound_of(job), bool(job.get("split")), better)

    @app.post("/jobs/{job_id}/cancel", dependencies=[Depends(auth)])
    def cancel_job(job_id: str, request: Request):
        job_or_404(job_id)
        try:
            store.cancel(job_id)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from None
        return public(store.get(job_id), request)

    @app.delete("/jobs/{job_id}", status_code=204, dependencies=[Depends(auth)])
    def delete_job(job_id: str):
        job_or_404(job_id)
        try:
            store.delete(job_id)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from None

    return app
