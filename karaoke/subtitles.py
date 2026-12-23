"""Karaoke subtitles (ASS) from a timing document. Deterministic, no AI.

Layout follows the usual karaoke conventions: lines go up two at a time, read top
then bottom, in one block around the middle of the screen, the pairs alternating
between its upper and lower half (after a break
bar the returning pair takes the upper half, clear of where the bar was), and the line being sung fills word by word (\\kf).
The next pair comes up shortly before it is needed (NEXT_EARLY), so the singer
usually reads two lines; a sung pair leaves once the next has started, or shortly
after its last word before a break. A line sung after a silence
(RUNUP_MIN_SILENCE) gets a run-up bar: a short bar that slides towards the line, touches its first letter
as that word starts, then shrinks into it. A break bar fills during a break of BAR_MIN_BREAK or more, alone
on screen: it is full BAR_LEAD before the first word, when the lines start to fade in, and fades out as they
do. After a shorter break, or with the bar turned off, the lines come up LEAD_IN before the first word. A
title card covers a long intro and the outro, and an "instrumental" label covers long breaks. Coordinates
are for 1920x1080; libass scales them to the real video size.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

W, H = 1920, 1080
# centres of the lines, one block around the middle: a pair in its upper half or in its lower
SLOT_Y = (324, 468, 612, 756)
LYRIC_SIZE = 101
LYRIC_OUTLINE = 7
MAX_TEXT_W = 1760
LEAD_IN = 5.0  # seconds a section's first lines are shown before singing starts
FADE = 0.25  # seconds a lyric line takes to fade in or out
NEXT_EARLY = 1.5  # seconds a pair is fully visible before its first word, where its position is free
LINGER = 1.2  # seconds a pair stays after its last word when there is no next pair to wait for
AFTER_LAST_WORD = 0.05  # seconds a pair stays after its last word, at the very least
BEFORE_FIRST_WORD = 0.2  # seconds the pair two back is gone before a pair without a run-up bar is sung
TOLERANCE = 0.001  # seconds, for float word times at a silence threshold
RUNUP_TIME = 1.5  # seconds the run-up bar takes to reach its line
RUNUP_MIN_SILENCE = RUNUP_TIME  # a line gets one after this much silence, so it never starts over singing
# the run-up bar's figures, read off frames of a KaraFun video
RUNUP_TRAVEL = 144  # px its front covers, the same for every line, so it slides at one speed
RUNUP_TAIL = 66  # px its tail trails behind the front
RUNUP_SHRINK = 0.8  # seconds the tail takes to catch up once the front has arrived
RUNUP_FADE_IN = 0.5
RUNUP_EDGE = 3  # px of dark edge around it
RUNUP_STEPS = 22  # steps of its fade from tail to front
RUNUP_PER_CAP = 80 / 76  # its height next to the capitals, measured on a KaraFun video
# a line with a run-up bar is kept narrow enough for the whole travel to be on screen
RUNUP_TEXT_W = min(MAX_TEXT_W, W - 2 * (RUNUP_TRAVEL + 8))
BAR_DELAY = 0.3  # seconds between the last line clearing and the break bar
BAR_INTRO_START = 0.3  # the intro bar comes up with the title card
BAR_MIN_BREAK = 7.0  # seconds of silence before a section that earn a bar
BAR_LEAD = 2.0  # seconds before the first word that the bar is full and the lyrics start to fade in
BAR_FADE = 500  # ms the bar takes to fade in; it fades out as a lyric line fades in (FADE)
BAR_W, BAR_H = 800, 14
BAR_Y = 610  # centre line, clear of the instrumental label
BAR_TITLE_Y = 650  # under a title card: clear of the artist name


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


def _inline_colour(colour: str) -> str:
    """An &HAABBGGRR colour as an override tag such as \\1c takes it: &HBBGGRR, without the alpha."""
    return colour[:2] + colour[4:]


def _css_colour(hex_rgb: str) -> str:
    """A colour as CSS takes it: the "#" an ASS colour may omit is needed there."""
    return "#" + hex_rgb.strip().lstrip("#")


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


def _metrics(font_file: str | None) -> tuple[int, int, int]:
    """(ascent, descent, capital height) of a font, in thousandths of its em; Inter's when it can't be read."""
    if font_file:
        try:
            from PIL import ImageFont

            ref = ImageFont.truetype(font_file, 1000)
            (ascent, descent), box = ref.getmetrics(), ref.getbbox("H", anchor="ls")
            return ascent, descent, -box[1]
        except OSError:
            pass
    return 969, 242, 727


def _capitals(size: int, font_file: str | None) -> tuple[float, float]:
    """(height of a capital, how far its middle is below the line's) in px, for text of an ASS size.
    An ASS size spans the font's ascent and descent."""
    ascent, descent, cap = _metrics(font_file)
    scale = size / (ascent + descent)
    return cap * scale, (ascent - (ascent + descent) / 2 - cap / 2) * scale


def _text_width(text: str, size: int, font_file: str | None, spacing: float = 1.0) -> float:
    """Width as libass draws it: an ASS font size is the line height (ascent + descent),
    not the em size Pillow uses, so measure at the equivalent em size."""
    if font_file:
        try:
            from PIL import ImageFont

            ref = ImageFont.truetype(font_file, 1000)  # big, so that rounding does not tell
            asc, desc = ref.getmetrics()
            return ref.getlength(text) * size / max(1, asc + desc) + spacing * len(text)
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


def _silence_before(lines: list[dict], i: int) -> float:
    """Seconds without singing before line i; before the first line, since the song began."""
    end = lines[i - 1]["words"][-1]["end"] if i else 0.0
    return lines[i]["words"][0]["start"] - end


def _has_run_up(lines: list[dict], i: int) -> bool:
    return _silence_before(lines, i) >= RUNUP_MIN_SILENCE - TOLERANCE


def _has_break_bar(lines: list[dict], i: int) -> bool:
    """Whether line i opens a section after a break long enough for a bar."""
    opens = not i or lines[i].get("section", 0) != lines[i - 1].get("section", 0)
    return opens and _silence_before(lines, i) >= BAR_MIN_BREAK - TOLERANCE


def line_windows(lines: list[dict], break_bar: bool = True) -> list[tuple[float, float, int]]:
    """(show, hide, slot) for every line, with no two lines in the same slot at once.

    Lines go up in pairs (the last of an odd section alone), and each pair takes the
    other half of the block from the one before, except that the pair after a break
    bar takes the upper half. The slot indexes SLOT_Y."""
    pairs: list[list[int]] = []
    for i, ln in enumerate(lines):
        if pairs and len(pairs[-1]) == 1 and lines[pairs[-1][0]].get("section", 0) == ln.get("section", 0):
            pairs[-1].append(i)
        else:
            pairs.append([i])
    first = [lines[p[0]]["words"][0]["start"] for p in pairs]
    end = [lines[p[-1]]["words"][-1]["end"] for p in pairs]
    section = [lines[p[0]].get("section", 0) for p in pairs]
    run_up = [_has_run_up(lines, p[0]) for p in pairs]

    show: list[float] = []
    hide: list[float] = []
    halves: list[int] = []  # 0 for the upper half of the block, 1 for the lower
    opening = 0.0  # when the current section's first pair is due
    for n in range(len(pairs)):
        alone = break_bar and _has_break_bar(lines, pairs[n][0])  # after the bar, not with it
        half = 0 if alone or not n else 1 - halves[n - 1]
        if not n or section[n] != section[n - 1]:
            opening = up = first[n] - (BAR_LEAD if alone else LEAD_IN)
        else:  # just in time, so that the singer usually reads two lines
            up = max(opening, first[n] - NEXT_EARLY - FADE)
        stays = n + 1 < len(pairs) and section[n + 1] == section[n]
        hide.append(first[n + 1] + FADE if stays else end[n] + LINGER)
        if half in halves:  # the last pair that had this half of the screen: usually the one two back
            p = n - 1 - halves[::-1].index(half)
            # the earliest it may leave: the next pair has started, or before a break, its last word
            floor = end[p] + AFTER_LAST_WORD
            if section[p] == section[p + 1]:
                latest = first[n] - (RUNUP_TIME + FADE if run_up[n] else BEFORE_FIRST_WORD)
                floor = max(floor, min(first[p + 1] + FADE, latest))
            up = max(up, floor, min(hide[p], first[n] - NEXT_EARLY - FADE))
            hide[p] = min(hide[p], up)
        show.append(max(0.0, up))
        halves.append(half)

    return [(show[n], hide[n], 2 * halves[n] + k) for n, p in enumerate(pairs) for k in range(len(p))]


def _pill(w: int, h: int) -> str:
    """ASS drawing of a w x h bar with round ends."""
    r = h // 2
    k = round(r * 0.45)  # control point inset that makes a bezier look circular
    return (f"m {r} 0 l {w - r} 0 b {w - k} 0 {w} {k} {w} {r} b {w} {h - k} {w - k} {h} {w - r} {h} "
            f"l {r} {h} b {k} {h} 0 {h - k} 0 {r} b 0 {k} {k} 0 {r} 0")


def _box(x0: int, y0: int, x1: int, y1: int) -> str:
    return f"m {x0} {y0} l {x1} {y0} {x1} {y1} {x0} {y1}"


def _run_up_box(slot: int, size: int, font_file: str | None) -> tuple[int, int]:
    """(top, height) of the run-up bar of a line in a position, for text of an ASS size."""
    cap, below = _capitals(size, font_file)
    h = round(cap * RUNUP_PER_CAP)
    return round(SLOT_Y[slot] + below - h / 2), h


def _run_up_events(word_start: float, x: int, y: int, h: int, fill: str, edge: str):
    """(start, end, ASS text) of a run-up bar whose front reaches x as the word starts, h px tall from y down.

    ASS has no gradient, so the bar is a stack of boxes that all end at the front, each starting further along
    than the one below: their opacities add up to a ramp from the tail to the front, with no seams."""
    step = RUNUP_TAIL // RUNUP_STEPS
    origin = x - RUNUP_TRAVEL
    for k in range(RUNUP_STEPS):
        length = RUNUP_TAIL - k * step
        alpha = round(255 * (1 - 1 / (RUNUP_STEPS - k)))
        e = RUNUP_EDGE
        shapes = [(fill, _box(0, 0, length, h)),
                  (edge, " ".join((_box(0, -e, length, 0), _box(0, h, length, h + e),
                                   _box(length, -e, length + e, h + e))))]
        for colour, shape in shapes:
            look = r"\an7\1c%s&\1a&H%02X&" % (_inline_colour(colour), alpha)
            draw = r"\p1}m 0 0 %s{\p0}" % shape
            # sliding in; the clip keeps the tail from showing behind the point the bar comes out of
            yield word_start - RUNUP_TIME, word_start, r"{%s\move(%d,%d,%d,%d)\clip(%d,0,%d,%d)\fad(%d,0)%s" % (
                look, origin - length, y, x - length, y, origin, W, H, RUNUP_FADE_IN * 1000, draw)
            # shrinking: each box narrows towards the front, which keeps the fade inside what is left
            yield word_start, word_start + RUNUP_SHRINK, r"{%s\move(%d,%d,%d,%d)\t(\fscx0)\fad(0,%d)%s" % (
                look, x - length, y, x, y, RUNUP_SHRINK * 1000, draw)


class BreakBar(NamedTuple):
    start: float
    full: float  # when it is full and the lyrics after the break start to appear
    intro: bool


def _fit(lines: list[dict], i: int, font_file: str | None) -> tuple[int, float]:
    """(ASS font size, width in px) of line i, made smaller when it is too long for the screen."""
    plain = " ".join(w["text"] for w in lines[i]["words"])
    width = _text_width(plain, LYRIC_SIZE, font_file)
    max_w = RUNUP_TEXT_W if _has_run_up(lines, i) else MAX_TEXT_W
    if width <= max_w:
        return LYRIC_SIZE, width
    # the letter spacing (1 px each) does not shrink with the font
    size = int(LYRIC_SIZE * (max_w - len(plain)) / (width - len(plain)))
    return size, _text_width(plain, size, font_file)  # rounding the size down narrows the line


def _has_title_card(doc: dict) -> bool:
    return bool(doc.get("title")) and doc["lines"][0]["words"][0]["start"] - LEAD_IN - 0.5 > 2.5


def _bar_y(doc: dict, bar: BreakBar) -> int:
    """The centre line of a break bar."""
    return BAR_TITLE_Y if bar.intro and _has_title_card(doc) else BAR_Y


class Line(NamedTuple):
    show: float
    hide: float
    slot: int  # its position, an index into SLOT_Y
    size: int  # ASS font size
    width: float  # px
    run_up: tuple[int, int] | None  # (top, height) of its run-up bar, if it has one


def _layout(lines: list[dict], font_file: str | None, break_bar: bool) -> list[Line]:
    """How every line is shown, the same for the video and the preview page."""
    out = []
    for i, (show, hide, slot) in enumerate(line_windows(lines, break_bar)):
        size, width = _fit(lines, i, font_file)
        run_up = _run_up_box(slot, size, font_file) if _has_run_up(lines, i) else None
        out.append(Line(show, hide, slot, size, width, run_up))
    return out


def screen(doc: dict, style: Style | None = None, break_bar: bool = True) -> dict:
    """Everything the preview page needs to draw the video's picture: the frame's size, the font and colours, the
    fades, the run-up bar's figures, for every line its show and hide times, its position (an index into SLOT_Y),
    its em size in px and its run-up bar, if it has one (when its front touches the first letter, its top and
    height), and for every break bar its times and centre line."""
    st = style or Style()
    family, font_file = resolve_font(st.font)
    lines = doc["lines"]
    ascent, descent, _ = _metrics(font_file)
    shown = []
    for ln, line in zip(lines, _layout(lines, font_file, break_bar)):
        run_up = None
        if line.run_up:
            y, h = line.run_up
            run_up = {"at": ln["words"][0]["start"], "y": y, "h": h}
        size = line.size * 1000 / (ascent + descent)  # an ASS size is not the em size
        shown.append({"show": line.show, "hide": line.hide, "slot": line.slot, "size": round(size, 2),
                      "runUp": run_up})
    bars = [{"start": b.start, "full": b.full, "y": _bar_y(doc, b)} for b in break_bars(doc)] if break_bar else []
    return {"width": W, "height": H, "font": family,
            "highlight": _css_colour(st.highlight), "text": _css_colour(st.text),
            "fade": FADE, "barFade": BAR_FADE / 1000,
            "runUpShape": {"time": RUNUP_TIME, "travel": RUNUP_TRAVEL, "tail": RUNUP_TAIL, "shrink": RUNUP_SHRINK,
                           "fadeIn": RUNUP_FADE_IN, "edge": RUNUP_EDGE, "steps": RUNUP_STEPS},
            "lines": shown, "bars": bars}


def break_bars(doc: dict) -> list[BreakBar]:
    """Every break bar, in seconds: one for each break of BAR_MIN_BREAK or more. The video and the preview page both take
    their times from here."""
    lines = doc["lines"]
    win = line_windows(lines)
    bars = []
    for i in range(len(lines)):
        if not _has_break_bar(lines, i):
            continue
        full = lines[i]["words"][0]["start"] - BAR_LEAD
        cleared = max((hide for _, hide, _ in win[:i]), default=0.0)
        start = cleared + BAR_DELAY if i else BAR_INTRO_START
        bars.append(BreakBar(start, full, not i))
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
Style: RunUp,{family},20,{hi},{hi},{ol},&H80000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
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
    if _has_title_card(doc):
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
    for bar in break_bars(doc) if break_bar else []:
        t0, full, cy = bar.start, bar.full, _bar_y(doc, bar)
        top, bottom = cy - BAR_H // 2, cy + BAR_H // 2
        t1 = full + FADE  # it stays, full, while it fades out
        place = r"\an7\pos(%d,%d)\fad(%d,%d)" % (x0, top, BAR_FADE, FADE * 1000)
        fill_ms = (_cs(full) - _cs(t0)) * 10  # on the same centisecond grid as the event times
        reveal = r"\clip(%d,%d,%d,%d)\t(0,%d,\clip(%d,%d,%d,%d))" % (
            x0, top, x0, bottom, fill_ms, x0, top, x1, bottom)
        add(t0, t1, "BreakBar", r"{%s\1c&HFFFFFF&\1a&HC0&\p1}%s{\p0}" % (place, pill))
        add(t0, t1, "BreakBar", r"{%s\1c%s&%s\p1}%s{\p0}" % (place, hi, reveal, pill), layer=1)

    for ln, (show, hide, slot, fs, width, run_up) in zip(lines, _layout(lines, font_file, break_bar)):
        words = ln["words"]
        size = r"\fs%d" % fs if fs < LYRIC_SIZE else ""
        first = words[0]["start"]
        if run_up:
            y, h = run_up
            for t0, t1, bar in _run_up_events(first, round(W / 2 - width / 2), y, h, hi, ol):
                add(t0, t1, "RunUp", bar, layer=2)
        text = r"{\an5\pos(960,%d)\fad(%d,%d)%s}" % (SLOT_Y[slot], FADE * 1000, FADE * 1000, size)
        text += r"{\k%d}" % _cs(words[0]["start"] - show)
        for j, w in enumerate(words):
            text += r"{\kf%d}%s" % (_cs(w["end"] - w["start"]), _esc(w["text"]))
            if j + 1 < len(words):
                text += r"{\k%d} " % _cs(words[j + 1]["start"] - w["end"])
        add(show, hide, "Lyric", text, layer=1)
    return head + "\n".join(ev) + "\n"
