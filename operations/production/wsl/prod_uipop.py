"""prod-ai uipop: phone-screen pop-ups over video ("digital / iOS core" reels).

Cards that look like a phone's own interface come in over each pushed video at
the times you give, each moving its own way: a notification drops from the top
on a spring; a pop-up with two buttons (AirDrop style) springs up, a pointer
comes in and clicks its button; the copy menu rises in and the highlight sweeps
across the text; a folder drops in and bounces. Drawn here
from scratch (no real app icons, no Apple artwork), in the brand font with Thai
in Kanit. Free and local; it does not wait for the GPU.

What to show, one line per card, in <name>_ui.txt next to the video (or ui.txt
for every video of the project):

  0.5-3   notify   ชื่อแอป | ข้อความแจ้งเตือน
  3-6     popup    AirDrop | อยากรับวันดี ๆ ไหม | ปฏิเสธ | ยอมรับ
  6-9     select   ข้อความที่ถูกเลือกไว้
  9-12    folder   งานวันนี้
  1:02-1:05 notify Reminder | ไปออกกำลังกาย @bottom

Times are seconds or m:ss. Parts are split by |. A line may end with @top,
@middle or @bottom to move that card; # starts a comment. Without a file,
TEXT='..' (and TITLE='..') shows one notification from 0.5 s to near the end.

Settings:
  THEME=light   light (white cards) or dark (dark grey cards)
  ACCENT=#0A84FF  the colour of buttons, the selection and the app tile
  SCALE=1       card size (0.6-1.6)
  BRAND=name    the brand kit's font (prod brand); Kanit when none
  MOTION=lively lively (the moves above) or soft (a short fade and small slide)
A card of ui.txt that a shorter clip cannot hold is left out for that clip.
Output per video: <name>_ui.mp4 with its first sound track, and <name>_check.jpg:
the frame in the middle of each card (up to 6), to check the timing.
"""

import os
import pathlib
import re
import sys
import tempfile
import time

from prod_ai import COPY_AUDIO, VIDEO, inputs, video_info
from prod_gen import env_float
from prod_sfx import ffmpeg

KINDS = ("notify", "popup", "select", "folder")
WHERE = {"notify": "top", "popup": "middle", "select": "middle", "folder": "bottom"}
LINE = re.compile(
    r"^\s*(?P<a>[\d:.]+)\s*-\s*(?P<b>[\d:.]+)\s+(?P<kind>[a-z]+)\s+(?P<text>.+?)\s*$"
)
SHADOW = 0.035  # room around a card for its shadow, in units
MENU = ("คัดลอก", "เลือกทั้งหมด", "ค้นหา")  # the copy menu's words


def fail(msg):
    sys.exit(f"uipop: {msg}")


def seconds(raw):
    """1.5, 75 or 1:15 (m:ss) as seconds."""
    parts = raw.split(":")
    if len(parts) > 2 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise ValueError(raw)
    value = float(parts[-1])
    if len(parts) == 2:
        value += 60 * float(parts[0])
    return value


def parse_cues(text, duration, shared=False):
    """Cue lines as dicts (start, end, kind, parts, where), checked and kept
    inside the video. Errors name the line. shared (ui.txt, for clips of any
    length): a card that does not fit this clip is left out with a note."""
    cues = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        where = None
        at = re.search(r"\s@(top|middle|bottom)\s*$", line)
        if at:
            where, line = at[1], line[: at.start()]
        m = LINE.match(line)
        if not m:
            fail(
                f"line {n}: write it as 'START-END KIND text', e.g. '0.5-3 notify App | message': {raw!r}"
            )
        kind = m["kind"]
        if kind not in KINDS:
            fail(f"line {n}: {kind} is not one of {', '.join(KINDS)}")
        try:
            start, end = seconds(m["a"]), seconds(m["b"])
        except ValueError:
            fail(f"line {n}: times are seconds or m:ss: {m['a']}-{m['b']}")
        end = min(end, duration)
        if end - start < 0.5 - 1e-6 and shared:
            print(
                f"ui.txt line {n}: left out, the clip is {duration:.1f} s", flush=True
            )
            continue
        if end - start < 0.5 - 1e-6:  # 0.9-1.4 is 0.4999.. in floats
            fail(
                f"line {n}: a card needs at least 0.5 s inside the video ({duration:.1f} s)"
            )
        parts = [p.strip() for p in m["text"].split("|")]
        if not parts[0]:
            fail(f"line {n}: no text")
        cues.append({"start": start, "end": end, "kind": kind, "parts": parts,
                     "where": where or WHERE[kind]})  # fmt: skip
    return cues


def cues_for(f, duration):
    own, shared = f.with_name(f"{f.stem}_ui.txt"), f.with_name("ui.txt")
    for path in (own, shared):
        if path.is_file():
            cues = parse_cues(
                path.read_text(encoding="utf-8"), duration, shared=path == shared
            )
            if not cues and path == shared:  # a short clip among longer ones: skip it
                print(
                    f"{f.name}: no card of ui.txt fits its {duration:.1f} s, skipped",
                    flush=True,
                )
                return []
            if not cues:
                fail(f"{path.name} has no card for {f.name} ({duration:.1f} s)")
            print(f"{f.name}: {len(cues)} card(s) from {path.name}", flush=True)
            return cues
    text = os.environ.get("TEXT", "").strip()
    if not text:
        fail(
            f"no {own.name} or ui.txt for {f.name}, and no TEXT='..' (see prod howto uipop)"
        )
    title = os.environ.get("TITLE", "").strip() or "ข้อความใหม่"
    if duration < 0.8:
        fail(f"{f.name} is too short for a card ({duration:.1f} s, needs 0.8 s)")
    start = min(0.5, duration * 0.15)
    end = max(start + 0.5, duration - 0.3)
    return [{"start": start, "end": end, "kind": "notify",
             "parts": [title, text], "where": "top"}]  # fmt: skip


# ---------- drawing ----------


def hex_rgb(raw):
    raw = raw.strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        fail(f"ACCENT must be a colour like #0A84FF: {raw}")
    return tuple(int(raw[i : i + 2], 16) for i in (0, 2, 4))


def palette():
    theme = os.environ.get("THEME", "light").strip().lower()
    if theme not in ("light", "dark"):
        fail(f"THEME must be light or dark: {theme}")
    accent = hex_rgb(os.environ.get("ACCENT", "#0A84FF"))
    if theme == "dark":
        card, ink = (44, 44, 46), (245, 245, 247)
        out = {"soft": (174, 174, 178), "line": (72, 72, 74), "menu": (58, 58, 60, 250)}
    else:
        card, ink = (255, 255, 255), (29, 29, 31)
        out = {
            "soft": (110, 110, 115),
            "line": (216, 216, 220),
            "menu": (40, 40, 42, 245),
        }
    # the selection: the accent mixed into the card, opaque, so the text keeps its contrast
    select = tuple(int(c + (a - c) * 0.3) for c, a in zip(card, accent, strict=True))
    # a held button: the card a shade darker (lighter on dark cards)
    press = tuple(int(c * 0.86) if theme == "light" else min(255, c + 30) for c in card)
    return {**out, "card": (*card, 244), "ink": ink, "accent": accent, "select": select,
            "press": (*press, 250)}  # fmt: skip


def clip_lines(lines, face, width, most):
    """At most `most` lines, each within `width`: a word too long to break (a link)
    or the last line kept is cut with an ellipsis."""

    def cut(line):
        while line and face.width(line + "…") > width:
            line = line[:-1]
        return line + "…"

    over = len(lines) > most
    lines = lines[:most]
    lines = [cut(x) if face.width(x) > width else x for x in lines]
    if over and not lines[-1].endswith("…"):
        lines[-1] = cut(lines[-1])
    return lines


class Fonts:
    def __init__(self):
        import prod_layout as pl

        self.pl = pl
        font = pl.brand()[4]
        self.bold = str(font or pl.kanit("Kanit-SemiBold.ttf"))
        self.regular = str(font or pl.kanit("Kanit-Regular.ttf"))
        self.fallback = str(pl.kanit("Kanit-Regular.ttf"))

    def face(self, size, bold=False):
        return self.pl.Face(self.bold if bold else self.regular, size, self.fallback)

    def lines(self, text, face, width, most):
        return clip_lines(self.pl.wrap(text, face, width) or [""], face, width, most)


def shadowed(card, radius, unit):
    """The card on a transparent canvas with a soft drop shadow under it."""
    from PIL import Image, ImageDraw, ImageFilter

    pad = int(unit * SHADOW)
    w, h = card.size
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    shade = Image.new("L", out.size, 0)
    ImageDraw.Draw(shade).rounded_rectangle(
        (pad, pad + unit * 0.012, pad + w, pad + h + unit * 0.012), radius, fill=70
    )
    shade = shade.filter(ImageFilter.GaussianBlur(unit * 0.02))
    out.paste((0, 0, 0, 255), (0, 0), shade)
    mask = Image.new("L", card.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
    alpha = card.getchannel("A")
    from PIL import ImageChops

    card.putalpha(ImageChops.multiply(alpha, mask))
    out.alpha_composite(card, (pad, pad))
    return out, pad


def draw_notify(parts, width, unit, fonts, pal):
    from PIL import Image, ImageDraw

    title, body = parts[0], " ".join(parts[1:]) or ""
    pad, tile = unit * 0.035, unit * 0.085
    tf, bf = fonts.face(unit * 0.034, bold=True), fonts.face(unit * 0.032)
    text_w = width - 3 * pad - tile
    body_lines = fonts.lines(body, bf, text_w, 3) if body else []
    h = int(pad * 2 + tf.size * 1.35 + len(body_lines) * bf.size * 1.3)
    h = max(h, int(tile + 2 * pad))
    card = Image.new("RGBA", (int(width), h), pal["card"])
    d = ImageDraw.Draw(card)
    d.rounded_rectangle(
        (pad, pad, pad + tile, pad + tile), tile * 0.24, fill=pal["accent"]
    )
    d.rounded_rectangle((pad + tile * 0.28, pad + tile * 0.3, pad + tile * 0.72, pad + tile * 0.7),
                        tile * 0.08, outline=(255, 255, 255), width=max(2, int(tile * 0.06)))  # fmt: skip
    x = pad * 2 + tile
    y = pad + tf.size
    tf.draw(d, x, y, fonts.lines(title, tf, text_w * 0.78, 1)[0], pal["ink"])
    now = bf.width("เมื่อสักครู่")
    bf.draw(d, width - pad - now, y, "เมื่อสักครู่", pal["soft"])
    for i, line in enumerate(body_lines):
        bf.draw(d, x, y + (i + 1) * bf.size * 1.3, line, pal["ink"])
    img, _pad = shadowed(card, unit * 0.045, unit)
    return {"img": img}


def draw_popup(parts, width, unit, fonts, pal):
    """The pop-up, a copy with its right button held down (for the pointer's
    click), and where that button is."""
    from PIL import Image, ImageDraw

    title = parts[0]
    message = parts[1] if len(parts) > 1 else ""
    left = parts[2] if len(parts) > 2 and parts[2] else "ปฏิเสธ"
    right = parts[3] if len(parts) > 3 and parts[3] else "ยอมรับ"
    width = min(width, unit * 0.78)
    pad = unit * 0.045
    tf, mf, btn = (fonts.face(unit * 0.04, bold=True), fonts.face(unit * 0.031),
                   fonts.face(unit * 0.036))  # fmt: skip
    t_lines = fonts.lines(title, tf, width - 2 * pad, 2)
    m_lines = fonts.lines(message, mf, width - 2 * pad, 3) if message else []
    top_h = (
        pad * 1.6
        + len(t_lines) * tf.size * 1.25
        + len(m_lines) * mf.size * 1.3
        + pad * 0.6
    )
    row = btn.size * 2.4
    h = int(top_h + row)

    def draw(pressed):
        card = Image.new("RGBA", (int(width), h), pal["card"])
        d = ImageDraw.Draw(card)
        if pressed:  # the held button darkens, as a phone shows a touch
            d.rectangle((width / 2, top_h, width, h), fill=pal["press"])
        y = pad * 1.2 + tf.size
        for line in t_lines:
            tf.draw(d, (width - tf.width(line)) / 2, y, line, pal["ink"])
            y += tf.size * 1.25
        for line in m_lines:
            mf.draw(d, (width - mf.width(line)) / 2, y, line, pal["soft"])
            y += mf.size * 1.3
        line_w = max(1, int(unit * 0.003))
        d.line((0, top_h, width, top_h), fill=pal["line"], width=line_w)
        d.line((width / 2, top_h, width / 2, h), fill=pal["line"], width=line_w)
        base = top_h + row / 2 + btn.size * 0.35
        for word, cx in ((left, width / 4), (right, width * 3 / 4)):
            word = fonts.lines(word, btn, width / 2 - pad, 1)[0]
            btn.draw(d, cx - btn.width(word) / 2, base, word, pal["accent"])
        return shadowed(card, unit * 0.05, unit)

    img, spad = draw(False)
    alt, _ = draw(True)
    return {
        "img": img,
        "alt": alt,
        "target": (spad + width * 3 / 4, spad + top_h + row / 2),
    }


def draw_select(parts, width, unit, fonts, pal):
    """The copy menu (dark pill and pointer) over a note card of text, with the
    text highlighted between two handles (img) and without (base), and the span
    the highlight sweeps across."""
    from PIL import Image, ImageDraw

    text = " ".join(parts)
    face = fonts.face(unit * 0.05, bold=True)
    mf = fonts.face(unit * 0.03)
    lines = fonts.lines(text, face, width * 0.92, 3)
    line_h = face.size * 1.35
    text_w = max(face.width(x) for x in lines)
    words = list(MENU)
    seg_w = [mf.width(w) + unit * 0.05 for w in words]
    menu_w, menu_h = sum(seg_w), mf.size * 2.3
    tip = menu_h * 0.3
    box_w = int(max(text_w + unit * 0.06, menu_w) + unit * 0.04)
    sel_top = menu_h + tip + unit * 0.03
    box_h = int(sel_top + line_h * len(lines) + unit * 0.06)
    accent = pal["accent"]
    edge = unit * 0.008

    def draw(highlight):
        out = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(out)
        mx = (box_w - menu_w) / 2
        d.rounded_rectangle(
            (mx, 0, mx + menu_w, menu_h), menu_h * 0.3, fill=pal["menu"]
        )
        cx = box_w / 2
        d.polygon(
            [(cx - tip, menu_h - 1), (cx + tip, menu_h - 1), (cx, menu_h + tip)],
            fill=pal["menu"],
        )
        x = mx
        for i, (word, w) in enumerate(zip(words, seg_w, strict=True)):
            if i:
                d.line(
                    (x, menu_h * 0.25, x, menu_h * 0.75),
                    fill=(110, 110, 115),
                    width=max(1, int(unit * 0.002)),
                )
            mf.draw(
                d,
                x + (w - mf.width(word)) / 2,
                menu_h * 0.5 + mf.size * 0.35,
                word,
                (255, 255, 255),
            )
            x += w
        # a note card behind the text (as in a notes app), so it reads on any picture
        d.rounded_rectangle(
            (0, sel_top - unit * 0.025, box_w - 1, box_h - 1),
            unit * 0.03,
            fill=pal["card"],
        )
        if highlight:
            for i, line in enumerate(lines):
                y0 = sel_top + i * line_h
                lx = (box_w - face.width(line)) / 2
                d.rectangle(
                    (lx - edge, y0, lx + face.width(line) + edge, y0 + line_h),
                    fill=pal["select"],
                )
        for i, line in enumerate(lines):
            y0 = sel_top + i * line_h
            face.draw(
                d, (box_w - face.width(line)) / 2, y0 + line_h * 0.78, line, pal["ink"]
            )
        if highlight:
            knob = unit * 0.012
            first_x = (box_w - face.width(lines[0])) / 2 - edge
            last_x = (box_w + face.width(lines[-1])) / 2 + edge
            bottom = sel_top + line_h * len(lines)
            stroke = max(2, int(unit * 0.004))
            d.line(
                (first_x, sel_top - knob, first_x, sel_top + line_h),
                fill=accent,
                width=stroke,
            )
            d.ellipse(
                (first_x - knob, sel_top - 3 * knob, first_x + knob, sel_top - knob),
                fill=accent,
            )
            d.line(
                (last_x, bottom - line_h, last_x, bottom + knob),
                fill=accent,
                width=stroke,
            )
            d.ellipse(
                (last_x - knob, bottom + knob, last_x + knob, bottom + 3 * knob),
                fill=accent,
            )
        return out

    left = (box_w - text_w) / 2 - edge - unit * 0.014
    return {"img": draw(True), "base": draw(False),
            "sweep": (max(0.0, left), min(float(box_w), box_w - left))}  # fmt: skip


def draw_folder(parts, width, unit, fonts, pal):
    from PIL import Image, ImageDraw

    label = parts[0]
    w = unit * 0.32
    h = w * 0.78
    face = fonts.face(unit * 0.036, bold=True)
    name = fonts.lines(label, face, unit * 0.42, 2)
    box_w = int(max(w, max(face.width(x) for x in name) + unit * 0.05) + unit * 0.04)
    box_h = int(h + unit * 0.03 + len(name) * face.size * 1.3 + unit * 0.03)
    out = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    x0 = (box_w - w) / 2
    accent = pal["accent"]
    light = tuple(min(255, int(c + (255 - c) * 0.35)) for c in accent)
    r = w * 0.07
    d.rounded_rectangle((x0, 0, x0 + w * 0.42, h * 0.26), r, fill=accent)
    d.rounded_rectangle((x0, h * 0.1, x0 + w, h), r, fill=accent)
    d.rounded_rectangle(
        (x0 + w * 0.07, h * 0.18, x0 + w * 0.93, h * 0.68),
        r * 0.5,
        fill=(255, 255, 255),
    )
    d.rounded_rectangle((x0, h * 0.3, x0 + w, h), r, fill=light)
    y = h + unit * 0.03
    for line in name:
        lw = face.width(line)
        d.rounded_rectangle((box_w / 2 - lw / 2 - unit * 0.015, y, box_w / 2 + lw / 2 + unit * 0.015,
                             y + face.size * 1.25), face.size * 0.3, fill=(*accent, 235))  # fmt: skip
        face.draw(d, box_w / 2 - lw / 2, y + face.size * 0.95, line, (255, 255, 255))
        y += face.size * 1.3
    return {"img": out}


def draw_pointer(unit):
    """A mouse pointer: white arrow, dark edge, soft shadow."""
    from PIL import Image, ImageDraw, ImageFilter

    s = unit * 0.075
    pts = [
        (0, 0),
        (0, 0.86),
        (0.22, 0.66),
        (0.37, 1.0),
        (0.5, 0.94),
        (0.35, 0.61),
        (0.62, 0.61),
    ]
    m = int(s * 0.25)
    size = (int(s * 0.62) + 2 * m, int(s) + 2 * m)
    shade = Image.new("L", size, 0)
    ImageDraw.Draw(shade).polygon(
        [(m + x * s + 2, m + y * s + 3) for x, y in pts], fill=90
    )
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste((0, 0, 0, 255), (0, 0), shade.filter(ImageFilter.GaussianBlur(s * 0.04)))
    ImageDraw.Draw(out).polygon([(m + x * s, m + y * s) for x, y in pts], fill=(255, 255, 255),
                                outline=(17, 17, 17), width=max(2, int(s * 0.06)))  # fmt: skip
    return out, (m, m)  # the tip


DRAW = {
    "notify": draw_notify,
    "popup": draw_popup,
    "select": draw_select,
    "folder": draw_folder,
}


def card_image(cue, W, H, fonts, pal):
    """(card, x, y): the card's pictures (img; alt, base, target, sweep when the
    kind has them) and where its img sits at rest on a W x H video."""
    scale = env_float("SCALE", 1, 0.6, 1.6)
    # a phone-width card on tall video, narrower on wide; card and shadow fit the width
    unit = min(min(W, H * 0.62) * scale, W * 0.96 / (0.85 + 2 * SHADOW))
    card = DRAW[cue["kind"]](cue["parts"], unit * 0.85, unit, fonts, pal)
    card["unit"] = unit
    img = card["img"]
    x = (W - img.width) / 2
    if cue["kind"] == "folder" and cue["where"] == "bottom":
        x = W * 0.06
    x = int(max(0, min(W - img.width, x)))
    y = {
        "top": H * 0.07,
        "middle": (H - img.height) / 2,
        "bottom": H * 0.93 - img.height,
    }[cue["where"]]
    return card, x, int(max(0, min(H - img.height, y)))


# ---------- motion ----------
#
# Each card moves as a phone's own interface does, by kind: a notification drops
# from the top edge on a spring and goes back up; a pop-up springs up from small,
# then a pointer comes in, clicks its right button (the button darkens) and the
# pop-up shrinks away; the copy menu rises in and the highlight sweeps across the
# text; a folder drops in and bounces. MOTION=soft keeps the gentle fade and small
# slide for every card. Times shrink to fit a short card.


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(v, hi))


def spring(t, k=12.0, w=16.0):
    """0 to 1 with a small overshoot (a damped spring), t in seconds."""
    import math

    if t <= 0:
        return 0.0
    return 1 - math.exp(-k * t) * (math.cos(w * t) + k / w * math.sin(w * t))


def out_cubic(p):
    p = clamp(p)
    return 1 - (1 - p) ** 3


def in_cubic(p):
    p = clamp(p)
    return p**3


def in_out(p):
    p = clamp(p)
    return 4 * p**3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def bounce(p):
    """Ease out with bounces (a dropped object), 0 to 1."""
    p = clamp(p)
    n, d = 7.5625, 2.75
    if p < 1 / d:
        return n * p * p
    if p < 2 / d:
        p -= 1.5 / d
        return n * p * p + 0.75
    if p < 2.5 / d:
        p -= 2.25 / d
        return n * p * p + 0.9375
    p -= 2.625 / d
    return n * p * p + 0.984375


def motion():
    raw = os.environ.get("MOTION", "lively").strip().lower()
    if raw not in ("lively", "soft"):
        fail(f"MOTION must be lively or soft: {raw}")
    return raw


def pose(kind, t, length, rest, size, screen, style="lively", target=None):
    """How the card looks t seconds after it starts, for a card shown `length`
    seconds: dx, dy (pixels from rest), scale, alpha, and the kind's extras
    (pressed button, pointer place and scale, highlight share). rest = (x, y),
    size = (w, h) of the card picture, screen = (W, H), target = the button the
    pointer clicks, in the card picture."""
    y = rest[1]
    h = size[1]
    W, H = screen
    out_len = min(0.3, length * 0.2)
    u = t  # time since the card started
    v = (t - (length - out_len)) / out_len if out_len > 0 else 0  # 0..1 while leaving
    p = {"dx": 0.0, "dy": 0.0, "scale": 1.0, "alpha": 1.0, "pressed": False,
         "pointer": None, "sweep": 1.0}  # fmt: skip
    if style == "soft":
        p["alpha"] = clamp(u / 0.18) * (1 - clamp(v))
        p["dy"] = (-1 if y < H * 0.3 else 1) * h * 0.12 * (1 - clamp(u / 0.22))
        return p
    leaving = v > 0
    if kind == "notify":
        drop = y + h  # from just above the top edge
        p["dy"] = -drop * (1 - spring(u)) if not leaving else -drop * in_cubic(v)
        p["alpha"] = clamp(u / 0.12)
    elif kind == "popup":
        p["scale"] = (
            0.6 + 0.4 * spring(u, 10, 18) if not leaving else 1 - 0.15 * in_cubic(v)
        )
        p["alpha"] = clamp(u / 0.12) * (1 - in_cubic(v) if leaving else 1)
        # the pointer: comes in once the pop-up has settled, clicks, then goes
        a = min(0.6, length * 0.2)  # settles
        move = min(0.6, length * 0.2)
        click = a + move
        if length >= 1.6 and not leaving:
            bx, by = target or (size[0] * 0.75, size[1] * 0.85)
            tx, ty = rest[0] + bx, rest[1] + by
            sx, sy = W * 0.92, H * 0.9
            q = in_out((u - a) / move)
            if u >= a:
                p["pointer"] = {"x": sx + (tx - sx) * q, "y": sy + (ty - sy) * q,
                                "scale": 0.85 if click <= u < click + 0.12 else 1.0,
                                "alpha": clamp((u - a) / 0.15) * (1 - clamp((u - click - 0.5) / 0.25))}  # fmt: skip
            p["pressed"] = click <= u < click + 0.2
    elif kind == "select":
        rise = h * 0.08
        p["dy"] = (
            rise * (1 - out_cubic(u / 0.35)) if not leaving else rise * in_cubic(v)
        )
        p["alpha"] = clamp(u / 0.2) * (1 - in_cubic(v) if leaving else 1)
        start = min(0.4, length * 0.15)
        p["sweep"] = in_out((u - start) / min(0.8, length * 0.3))
    elif kind == "folder":
        fall = min(H * 0.25, y + h) * min(1.0, length / 1.4)  # a short card drops less
        # the drop keeps going while it leaves, so a short card never jumps
        p["dy"] = -fall * (1 - bounce(u / min(0.7, length * 0.5)))
        p["alpha"] = clamp(u / 0.1) * (1 - in_cubic(v) if leaving else 1)
        if leaving:
            p["scale"] = 1 - 0.4 * in_cubic(v)
    return p


def timeline(cue, size, rest, screen, fps, style="lively", target=None):
    """[(pose, seconds)]: one pose a frame while something moves, and one long
    pose while the card holds still (same pose in a row: one entry)."""
    length = cue["end"] - cue["start"]
    n = max(1, round(length * fps))
    out = []
    last = None
    for i in range(n):
        # first frame at the card start, last at its end: the card is wholly gone by then
        t = i * length / (n - 1) if n > 1 else 0.0
        q = pose(cue["kind"], t, length, rest, size, screen, style, target)
        key =(round(q["dx"]), round(q["dy"]), round(q["scale"], 3), round(q["alpha"], 2), q["pressed"],
               None if not q["pointer"] else (round(q["pointer"]["x"]), round(q["pointer"]["y"]),
                                              q["pointer"]["scale"], round(q["pointer"]["alpha"], 2)),
               round(q["sweep"], 3))  # fmt: skip
        if key == last:
            out[-1] = (out[-1][0], out[-1][1] + 1 / fps)
        else:
            out.append((q, 1 / fps))
            last = key
    return out


def render_pose(q, card, rest, screen, pointer):
    """The whole frame (W x H, transparent) with the card in pose q."""
    from PIL import Image

    W, H = screen
    frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img = card.get("alt") if q["pressed"] and card.get("alt") else card["img"]
    if "base" in card and q["sweep"] < 1:
        img = card["base"].copy()
        x0, x1 = card["sweep"]
        cut = int(x0 + (x1 - x0) * clamp(q["sweep"]))
        if cut > 0:
            img.paste(card["img"].crop((0, 0, cut, img.height)), (0, 0))
    if q["scale"] != 1:
        w = max(1, round(img.width * q["scale"]))
        h = max(1, round(img.height * q["scale"]))
        img = img.resize((w, h), Image.BILINEAR)
    if q["alpha"] < 1:
        a = img.getchannel("A").point(lambda v, f=q["alpha"]: int(v * f))
        img = img.copy()
        img.putalpha(a)
    x = rest[0] + (card["img"].width - img.width) / 2 + q["dx"]
    y = rest[1] + (card["img"].height - img.height) / 2 + q["dy"]
    _paste(frame, img, x, y)
    if q["pointer"]:
        p = q["pointer"]
        arrow, (tx, ty) = pointer
        if p["scale"] != 1:
            arrow = arrow.resize(
                (round(arrow.width * p["scale"]), round(arrow.height * p["scale"])),
                Image.BILINEAR,
            )
            tx, ty = tx * p["scale"], ty * p["scale"]
        if p["alpha"] < 1:
            arrow = arrow.copy()
            arrow.putalpha(
                arrow.getchannel("A").point(lambda v, f=p["alpha"]: int(v * f))
            )
        _paste(frame, arrow, p["x"] - tx, p["y"] - ty)
    return frame


def _paste(frame, img, x, y):
    """alpha_composite that allows a picture partly (or wholly) off the frame."""
    x, y = round(x), round(y)
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(img.width, frame.width - x), min(img.height, frame.height - y)
    if right <= left or bottom <= top:
        return
    frame.alpha_composite(img.crop((left, top, right, bottom)), (x + left, y + top))


def write_frames(cue, card, rest, screen, fps, folder, pointer, style):
    """The card's frames as a numbered PNG sequence at the video's frame rate:
    a frame where something moves is drawn, a still one is a hard link to the
    frame before (no drawing, no disk). Returns the ffmpeg pattern and the count."""
    import os

    folder.mkdir(parents=True, exist_ok=True)
    steps = timeline(
        cue, card["img"].size, rest, screen, fps, style, card.get("target")
    )
    n = 0
    for q, seconds in steps:
        first = folder / f"f{n:05d}.png"
        render_pose(q, card, rest, screen, pointer).save(first, compress_level=1)
        n += 1
        for _ in range(round(seconds * fps) - 1):
            os.link(first, folder / f"f{n:05d}.png")
            n += 1
    return folder / "f%05d.png", n


def overlay_filter(cues, hdr=False, fps=None):
    """ffmpeg filter: each card's frames (whole-frame, transparent) laid over the
    video from its start time. hdr: the video is made SDR first."""
    chain, last = [], "0:v"
    # a constant frame rate first: a screen recording that holds one frame for seconds
    # would otherwise give the cards no frame to be drawn on
    steps = [f"fps={fps}"] if fps else []
    if hdr:
        steps.append(TO_SDR)
    if steps:
        chain.append(f"[0:v]{','.join(steps)}[base]")
        last = "base"
    for i, cue in enumerate(cues, 1):
        s, e = cue["start"], cue["end"]
        chain.append(f"[{i}:v]format=rgba,setpts=PTS-STARTPTS+{s:.3f}/TB[c{i}]")
        chain.append(
            f"[{last}][c{i}]overlay=x=0:y=0:eof_action=pass"
            f":enable='between(t\\,{s:.3f}\\,{e:.3f})'[v{i}]"
        )
        last = f"v{i}"
    sdr = (
        ",setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"
        if hdr
        else ""
    )
    chain.append(f"[{last}]crop=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p{sdr}[out]")
    return ";".join(chain)


# ---------- video ----------


# HDR video (a phone's HLG or PQ) is turned into SDR first: the cards are SDR,
# and posts are watched in SDR almost everywhere
HDR = {"arib-std-b67", "smpte2084"}
TO_SDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
          "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv")  # fmt: skip


def transfer(f):
    """The video's colour transfer (bt709, arib-std-b67 for HLG, smpte2084 for PQ ...)."""
    import subprocess

    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=color_transfer", "-of", "csv=p=0", str(f)],
                         capture_output=True, text=True, check=False).stdout  # fmt: skip
    return out.strip().split(",")[0]


def rate(info):
    """The frame rate to keep: the clip's own average (30 when unknown), at most 60."""
    fps = float(info.get("fps") or 0)
    return f"{min(fps, 60):.3f}".rstrip("0").rstrip(".") if fps > 0 else "30"


def check_sheet(dest, cues, out):
    """The frame in the middle of each card, side by side (up to 6)."""
    picks = cues[:6]
    args, labels = [], []
    for i, cue in enumerate(picks):
        args += ["-ss", f"{(cue['start'] + cue['end']) / 2:.3f}", "-i", dest]
        labels.append(f"[{i}:v]scale=-2:480,setsar=1[f{i}]")
    tiles = "".join(f"[f{i}]" for i in range(len(picks)))
    stack = f"{tiles}hstack=inputs={len(picks)}[s]" if len(picks) > 1 else "[f0]copy[s]"
    ffmpeg(*args, "-filter_complex", ";".join([*labels, stack]), "-map", "[s]",
           "-frames:v", "1", "-q:v", "3", out)  # fmt: skip


def uipop_one(f, out, fonts, pal, tmp):
    info = video_info(f)
    if not info:
        fail(f"{f.name}: no video stream")
    W, H, duration = info["w"], info["h"], info["duration"]
    cues = cues_for(f, duration)
    if not cues:
        return
    t0 = time.time()
    fps = rate(info)
    style = motion()
    pointer = None
    args = []
    for i, cue in enumerate(cues, 1):
        card, x, y = card_image(cue, W, H, fonts, pal)
        if cue["kind"] == "popup" and pointer is None:
            pointer = draw_pointer(card["unit"])
        folder = pathlib.Path(tmp) / f"{f.stem}_card{i}"
        listing, _frames = write_frames(
            cue, card, (x, y), (W, H), float(fps), folder, pointer, style
        )
        args += ["-framerate", fps, "-i", listing]
    dest = out / f"{f.stem}_ui.mp4"
    # sound that fits an .mp4 as it is is copied; any other (a camera's PCM or mu-law) becomes AAC
    audio = (
        ["-c:a", "copy"]
        if info.get("audio") in COPY_AUDIO
        else ["-c:a", "aac", "-b:a", "192k"]
    )
    hdr = transfer(f) in HDR
    if hdr:
        print(f"{f.name}: HDR video, made SDR (bt709) under the cards", flush=True)
    # the first sound track only: the copy-or-AAC choice above is for that one
    ffmpeg("-i", f, *args, "-filter_complex", overlay_filter(cues, hdr, fps),
           "-map", "[out]", "-map", "0:a:0?", "-c:v", "libx264", "-crf", "18",
           "-preset", "medium", *audio, "-movflags", "+faststart",
           dest)  # fmt: skip
    check_sheet(dest, cues, out / f"{f.stem}_check.jpg")
    print(f"{f.name}: {len(cues)} card(s) ({style}), {duration:.1f}s in {time.time() - t0:.0f}s -> {dest.name}",
          flush=True)  # fmt: skip


def uipop(src, out):
    out = pathlib.Path(out)
    files = inputs(src, VIDEO)
    if not pathlib.Path(src).is_file():
        # a folder: leave out results of an earlier run (day_ui.mp4 beside day.mp4); a
        # source that is only named like one (login_ui.mp4) is kept
        # every video of the folder, so ONLY cannot hide a result's source
        stems = {
            p.stem for p in pathlib.Path(src).iterdir() if p.suffix.lower() in VIDEO
        }
        done = [f for f in files if f.stem.endswith("_ui") and f.stem[:-3] in stems]
        for f in done:
            print(
                f"{f.name}: left out (a result beside its source; run it by name to use it)",
                flush=True,
            )
        files = [f for f in files if f not in done]
    stems = {}
    for f in files:  # day.mov and day.mp4 would both write day_ui.mp4
        stems.setdefault(f.stem, []).append(f.name)
    same = [names for names in stems.values() if len(names) > 1]
    if same:
        fail(
            "two videos share a name, rename one: "
            + "; ".join(", ".join(n) for n in same)
        )
    fonts, pal = Fonts(), palette()
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            uipop_one(f, out, fonts, pal, tmp)
