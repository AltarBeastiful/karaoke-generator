"""Karaoke subtitles (ASS) from a timing document. Deterministic, no AI.

Layout follows the usual karaoke conventions: two lines on screen, the line
being sung fills word by word (\\kf) while the next one waits in the other
slot, and a line is replaced as soon as it has been sung. After a break the
lines come up first (LEAD_IN), then countdown dots sit above the start of the
line to be sung and vanish one per second in place, the last one exactly when
the first word starts. A title card covers a long intro and the outro, and an
"instrumental" label covers long breaks. A break bar fills during a long intro
or a long silence between sections and is full when the lyrics return.  Coordinates are for 1920x1080;
libass scales them to the real video size.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

W, H = 1920, 1080
SLOT_Y = (460, 620)  # centres of the two lines, with room for dots between them
LYRIC_SIZE = 101
LYRIC_OUTLINE = 7
MAX_TEXT_W = 1760
LEAD_IN = 5.0  # seconds a section's first lines are shown before singing starts
COUNT_DOTS = 3  # countdown dots, one per second, over the last seconds before singing
COUNT_MIN_GAP = 3.5  # a line sung after at least this much silence gets a countdown
COUNT_SIZE = 56
COUNT_STEP = 62  # px between dots
COUNT_ABOVE = 84  # px from the centre of a line up to its dots
BAR_DELAY = 0.3  # seconds between the last line clearing and the break bar
BAR_INTRO_START = 0.3  # the intro bar comes up with the title card
BAR_MIN = 4.0  # a break too short to show the bar this long gets none
BAR_FADE = 500  # ms
BAR_W, BAR_H = 800, 14
BAR_Y = 610  # centre line, clear of the instrumental label
BAR_TITLE_Y = 680  # under a title card: below the artist name


@dataclass
class Style:
    font: str = "auto"  # family name, or "auto" to pick the best installed one
    highlight: str = "#FFC840"  # sung words
    text: str = "#FFFFFF"  # words still to sing
    outline: str = "#100A18"


def ass_color(hex_rgb: str, alpha: int = 0) -> str:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", hex_rgb.strip())
    if not m:
        raise ValueError(f"not a #RRGGBB colour: {hex_rgb!r}")
    rr, gg, bb = m.group(1)[0:2], m.group(1)[2:4], m.group(1)[4:6]
    return f"&H{alpha:02X}{bb}{gg}{rr}".upper()


@lru_cache(maxsize=8)
def resolve_font(name: str = "auto") -> tuple[str, str | None]:
    """(family, font file) to use. Falls back to whatever fontconfig has."""
    wanted = [name] if name != "auto" else ["Inter Display", "Inter", "DejaVu Sans"]
    for fam in wanted:
        try:
            r = subprocess.run(
                ["fc-match", "-f", "%{family[0]}|%{file}", f"{fam}:bold"],
                capture_output=True, text=True, timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            break
        got, _, path = r.stdout.partition("|")
        if r.returncode == 0 and got.strip().lower() == fam.lower():
            return fam, path or None
    return wanted[0], None


def _text_width(text: str, size: int, font_file: str | None, spacing: float = 1.0) -> float:
    """Width as libass draws it: an ASS font size is the line height (ascent + descent),
    not the em size Pillow uses, so measure at the equivalent em size."""
    if font_file:
        try:
            from PIL import ImageFont

            asc, desc = ImageFont.truetype(font_file, size).getmetrics()
            em = size * size / max(1, asc + desc)
            return ImageFont.truetype(font_file, round(em)).getlength(text) + spacing * len(text)
        except OSError:
            pass
    return len(text) * size * 0.48  # rough average glyph width


def ts(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _cs(d: float) -> int:
    return max(0, int(round(d * 100)))


def _esc(text: str) -> str:
    return text.replace("\\", "\u29f5").replace("{", "(").replace("}", ")")


def line_windows(lines: list[dict]) -> list[tuple[float, float, int]]:
    """(show, hide, slot) for every line, with no two lines in the same slot at once."""
    win = []
    by_sec: dict[int, list[int]] = {}
    for i, ln in enumerate(lines):
        by_sec.setdefault(ln.get("section", 0), []).append(i)
    for sec_lines in by_sec.values():
        s0 = lines[sec_lines[0]]["words"][0]["start"]
        for k, i in enumerate(sec_lines):
            ln = lines[i]
            show = s0 - LEAD_IN if k < 2 else lines[sec_lines[k - 2]]["words"][-1]["end"] + 0.3
            last = k + 2 >= len(sec_lines)
            hide = ln["words"][-1]["end"] + (1.2 if last else 0.3)
            win.append([i, show, hide, k % 2])
    win.sort()
    # resolve overlaps in each slot (e.g. sections close together)
    for slot in (0, 1):
        same = [w for w in win if w[3] == slot]
        for a, b in zip(same, same[1:]):
            if a[2] > b[1] - 0.05:
                a[2] = max(lines[a[0]]["words"][-1]["end"] + 0.05, b[1] - 0.05)
                b[1] = max(b[1], a[2] + 0.05)
    out = []
    for i, show, hide, slot in win:
        first = lines[i]["words"][0]["start"]
        out.append((max(0.0, min(show, first - 0.2)), hide, slot))
    return out


def _pill(w: int, h: int) -> str:
    """ASS drawing of a w x h bar with round ends."""
    r = h // 2
    k = round(r * 0.45)  # control point inset that makes a bezier look circular
    return (f"m {r} 0 l {w - r} 0 b {w - k} 0 {w} {k} {w} {r} b {w} {h - k} {w - k} {h} {w - r} {h} "
            f"l {r} {h} b {k} {h} 0 {h - k} 0 {r} b 0 {k} {k} 0 {r} 0")


class BreakBar(NamedTuple):
    start: float
    end: float  # when the next lyrics appear
    intro: bool
    hide_from: float  # when the lyrics before the break have cleared; 0 for the intro


def break_bars(doc: dict) -> list[BreakBar]:
    """Every break bar, in seconds: the intro and the silences between sections that
    leave a bar visible for at least BAR_MIN. The video and the preview page both take
    their times from here."""
    lines = doc["lines"]
    win = line_windows(lines)
    bars = []
    for i in range(len(lines)):
        if i and lines[i].get("section", 0) == lines[i - 1].get("section", 0):
            continue
        cleared = max((hide for _, hide, _ in win[:i]), default=0.0)
        start = cleared + BAR_DELAY if i else BAR_INTRO_START
        end = min(show for show, _, _ in win[i:])
        if end - start >= BAR_MIN - 0.001:  # tolerance for float word times
            bars.append(BreakBar(start, end, not i, cleared))
    return bars


def build_ass(doc: dict, style: Style | None = None, break_bar: bool = True) -> str:
    st = style or Style()
    family, font_file = resolve_font(st.font)
    hi, tx, ol = ass_color(st.highlight), ass_color(st.text), ass_color(st.outline)
    sub = ass_color("#E8D0D8")
    lines = doc["lines"]
    duration = float(doc["duration"])
    title, artist = _esc(doc.get("title") or ""), _esc(doc.get("artist") or "")

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyric,{family},{LYRIC_SIZE},{hi},{tx},{ol},&H80000000,-1,0,0,0,100,100,1,0,1,{LYRIC_OUTLINE},3,5,60,60,0,1
Style: Title,{family},112,{tx},{tx},{ol},&H80000000,-1,0,0,0,100,100,2,0,1,5,3,5,60,60,0,1
Style: Sub,{family},54,{sub},{sub},{ol},&H80000000,0,0,0,0,100,100,6,0,1,3,2,5,60,60,0,1
Style: Count,{family},{COUNT_SIZE},{hi},{hi},{ol},&H80000000,-1,0,0,0,100,100,0,0,1,4,2,5,60,60,0,1
Style: BreakBar,{family},20,{hi},{hi},{ol},&H80000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev: list[str] = []

    def add(t0, t1, style_name, text, layer=0):
        if t1 - t0 >= 0.05:
            ev.append(f"Dialogue: {layer},{ts(t0)},{ts(t1)},{style_name},,0,0,0,,{text}")

    first = lines[0]["words"][0]["start"]
    last_end = lines[-1]["words"][-1]["end"]
    title_card = bool(title) and first - LEAD_IN - 0.5 > 2.5
    if title_card:
        add(0.3, first - LEAD_IN - 0.1, "Title", r"{\an5\pos(960,470)\fad(800,600)}" + title)
        if artist:
            add(0.3, first - LEAD_IN - 0.1, "Sub", r"{\an5\pos(960,590)\fad(800,600)}" + artist + "  ·  karaoke")
    if title and duration - last_end > 4.0:
        add(last_end + 2.0, duration, "Title", r"{\an5\pos(960,470)\fad(900,1500)}" + title)
        if artist:
            add(last_end + 2.0, duration, "Sub", r"{\an5\pos(960,590)\fad(900,1500)}" + artist)

    # "instrumental" label over long breaks between sections
    sections: dict[int, list[dict]] = {}
    for ln in lines:
        sections.setdefault(ln.get("section", 0), []).append(ln)
    secs = list(sections.values())
    for si in range(len(secs) - 1):
        b0 = secs[si][-1]["words"][-1]["end"] + 2.0
        b1 = secs[si + 1][0]["words"][0]["start"] - LEAD_IN - 1.0
        if b1 - b0 > 3:
            add(b0, b1, "Sub", r"{\an5\pos(960,540)\fad(700,700)\alpha&H40&}♪   instrumental   ♪")

    x0, x1 = (W - BAR_W) // 2, (W + BAR_W) // 2
    pill = _pill(BAR_W, BAR_H)
    for t0, t1, intro, _ in break_bars(doc) if break_bar else []:
        cy = BAR_TITLE_Y if title_card and intro else BAR_Y
        top, bottom = cy - BAR_H // 2, cy + BAR_H // 2
        place = r"\an7\pos(%d,%d)\fad(%d,%d)" % (x0, top, BAR_FADE, BAR_FADE)
        fill_ms = (_cs(t1) - _cs(t0)) * 10  # on the same centisecond grid as the event times
        reveal = r"\clip(%d,%d,%d,%d)\t(0,%d,\clip(%d,%d,%d,%d))" % (
            x0, top, x0, bottom, fill_ms, x0, top, x1, bottom)
        add(t0, t1, "BreakBar", r"{%s\1c&HFFFFFF&\1a&HC0&\p1}%s{\p0}" % (place, pill))
        add(t0, t1, "BreakBar", r"{%s\1c%s&%s\p1}%s{\p0}" % (place, hi, reveal, pill), layer=1)

    prev_end = 0.0
    for ln, (show, hide, slot) in zip(lines, line_windows(lines)):
        words = ln["words"]
        plain = " ".join(w["text"] for w in words)
        width = _text_width(plain, LYRIC_SIZE, font_file)
        size = ""
        if width > MAX_TEXT_W:  # the letter spacing (1 px each) does not shrink with the font
            size = r"\fs%d" % int(LYRIC_SIZE * (MAX_TEXT_W - len(plain)) / (width - len(plain)))
        first = words[0]["start"]
        if first - prev_end >= COUNT_MIN_GAP:
            # dots above the start of the line, vanishing right to left; the last at the first word
            left = W / 2 - min(width, MAX_TEXT_W) / 2 + COUNT_SIZE / 4
            y = SLOT_Y[slot] - COUNT_ABOVE
            for k in range(COUNT_DOTS):
                add(max(show, first - COUNT_DOTS), first - k, "Count",
                    r"{\an5\pos(%d,%d)}●" % (round(left + k * COUNT_STEP), y), layer=2)
        prev_end = words[-1]["end"]
        text = r"{\an5\pos(960,%d)\fad(250,250)%s}" % (SLOT_Y[slot], size)
        text += r"{\k%d}" % _cs(words[0]["start"] - show)
        for j, w in enumerate(words):
            text += r"{\kf%d}%s" % (_cs(w["end"] - w["start"]), _esc(w["text"]))
            if j + 1 < len(words):
                text += r"{\k%d} " % _cs(words[j + 1]["start"] - w["end"])
        add(show, hide, "Lyric", text, layer=1)
    return head + "\n".join(ev) + "\n"
