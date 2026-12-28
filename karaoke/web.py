"""The small HTML pages: the list of karaoke, the form for a new one, and the sing-along player, which can
also edit word timing (their HTML, CSS and script are in pages/ and player/; no build step)."""
from __future__ import annotations

import json
import tempfile
from functools import cache
from pathlib import Path
from urllib.parse import quote

from . import media, subtitles, timing
from .jobs import Sound

PLAYER = Path(__file__).with_name("player")

PAGES = Path(__file__).with_name("pages")
FONTS = {p.name: p for p in (PAGES / "fonts").glob("*.woff2")}  # served by the app: nothing is asked of others


def _page(name: str, script: bool = True) -> str:
    """One of the pages, with the shared style and script and its own script written into it."""
    def read(file: str) -> str:
        return PAGES.joinpath(file).read_text(encoding="utf-8")

    html = read(f"{name}.html").replace("__CSS__", read("pages.css"))
    return html.replace("__JS__", read("common.js") + read(f"{name}.js")) if script else html


_LIST_HTML = _page("list")
_FORM_HTML = _page("new")
# what Google asks an app to show the public: no script, and no key needed
PUBLIC_PAGES = {name: _page(name, script=False) for name in ("about", "privacy")}
NEEDS_MODAL = "High quality and Alternative need Modal, which is not set up on this server."


def list_html(better: bool, youtube: bool) -> str:
    """The list; `better`: whether Kim and Resurrection can be chosen; `youtube`: whether uploading there is set up."""
    return (_LIST_HTML.replace("__BETTER__", "true" if better else "false")
            .replace("__YOUTUBE__", "true" if youtube else "false"))


def form_html(better: bool, timers=()) -> str:
    """The form for a new karaoke; `better` as in `list_html`, `timers` the second aligners that can be chosen."""
    note = "" if better else NEEDS_MODAL
    html = _FORM_HTML.replace("__NOBETTER__", "" if better else "disabled").replace("__MODELNOTE__", note)
    preferred = 'value="resurrection"' if better else 'value="htdemucs"'
    stock = "".join(f'<label><input class="vh" type="radio" name="stock_background" value="{name}">'
                    f'<img src="stock-backgrounds/{name}.jpg" alt="" loading="lazy">{media.STOCK_NAMES[name]}</label>'
                    for name in media.stock_backgrounds())
    html = html.replace("__STOCK__", stock)
    html = html.replace("__NOTIMING__", "" if timers else "hidden")
    for name in ("echora", "hypersync"):
        html = html.replace(f"__NO{name.upper()}__", "" if name in timers else "disabled")
    if timers:
        first = f'name="aligner" value="{next(n for n in ("echora", "hypersync") if n in timers)}"'
        html = html.replace(first, first + " checked")
    return html.replace(preferred, preferred + " checked")


@cache
def default_background() -> bytes:
    """A small copy of the background a video gets when none is uploaded, made by the video's own code."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "background.png"
        media.make_background(out, (640, 360))
        return out.read_bytes()


def _screen_css() -> str:
    """The video's line positions and bar size, as fractions of the page's 16:9 picture."""
    W, H = subtitles.W, subtitles.H
    lines = "".join(f" .l:nth-child({n}){{top:{100 * y / H:.3f}%}}" for n, y in enumerate(subtitles.SLOT_Y, 1))
    width, height = 100 * subtitles.BAR_W / W, 100 * subtitles.BAR_H / H
    return f"{lines} #bar{{width:{width:.3f}%;height:{height:.3f}%}}"


def player_html(job_id: str, screen: dict, key: str = "", model: str = "", sound: Sound = Sound(),
                video: Sound = Sound(), split: bool = False, can_split: bool = False) -> str:
    """The sing-along player's page for a job; `screen` is what the video shows and when (subtitles.screen), `sound`
    how the karaoke is to sound, `video` how its video does, and `split` whether it has its backing vocals apart."""
    q = ("?key=" + quote(key, safe="")) if key else ""
    # the tracks' address names their model: a browser must not play another model's from its cache
    tracks = f"?v={model}" + ("&" + q[1:] if q else "")
    def compressed(*names):
        return [f"../{job_id}/files/{name}.mp3{tracks}" for name in ("instrumental", *names)]

    cfg = json.dumps({"timing": f"../{job_id}/timing{q}", "audio": f"../{job_id}/files/instrumental.wav{tracks}",
                      # what the sing-along player loads: compressed, to start soon on mobile data
                      # before the backing vocals are told apart from the lead, and after
                      "tracks": compressed("vocals"), "splitTracks": compressed("lead", "backing"), "split": split, "canSplit": can_split,
                      "mix": f"../{job_id}/files/mix.wav{tracks}", "job": f"../{job_id}{q}",
                      "video": f"../{job_id}/files/karaoke.mp4{q}", "wave": f"../{job_id}/wave{q}",
                      "align": f"../{job_id}/align{q}", "marks": f"../{job_id}/marks{q}",
                      "cancel": f"../{job_id}/cancel{q}", "gap": timing.MIN_GAP,
                      "key": sound.semitones, "keyUrl": f"../{job_id}/key{q}",
                      "backing": sound.backing, "backingUrl": f"../{job_id}/backing{q}",
                      "videoKey": video.semitones, "videoBacking": video.backing,
                      "renderUrl": f"../{job_id}/render{q}", "splitUrl": f"../{job_id}/split{q}", **screen})
    # "</" would end the script element the settings are in
    cfg = cfg.replace("</", "<\\/")
    html, css, js = (PLAYER.joinpath(f"player.{ext}").read_text(encoding="utf-8") for ext in ("html", "css", "js"))
    for mark, value in (("__HI__", screen["highlight"]), ("__TX__", screen["text"]), ("__SCREEN_CSS__", _screen_css()), ("__CSS__", css), ("__JS__", js),
                        ("__CONFIG__", cfg)):
        html = html.replace(mark, value)
    return html
