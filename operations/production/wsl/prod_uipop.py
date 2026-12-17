"""prod-ai uipop: phone-screen pop-ups over video ("digital / iOS core" reels).

Cards that look like a phone's own interface slide in over each pushed video at
the times you give, then go: a notification, a pop-up with two buttons (AirDrop
style), highlighted text under the copy menu, a folder with a name. Drawn here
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
FADE_IN, FADE_OUT, SLIDE = 0.18, 0.15, 0.22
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
    return {**out, "card": (*card, 244), "ink": ink, "accent": accent, "select": select}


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
    return shadowed(card, unit * 0.045, unit)


def draw_popup(parts, width, unit, fonts, pal):
    from PIL import Image, ImageDraw

    title = parts[0]
    message = parts[1] if len(parts) > 1 else ""
    left = parts[2] if len(parts) > 2 and parts[2] else "ปฏิเสธ"
    right = parts[3] if len(parts) > 3 and parts[3] else "ยอมรับ"
    width = min(width, unit * 0.78)
    pad = unit * 0.045
    tf, mf, btn = (
        fonts.face(unit * 0.04, bold=True),
        fonts.face(unit * 0.031),
        fonts.face(unit * 0.036),
    )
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
    card = Image.new("RGBA", (int(width), h), pal["card"])
    d = ImageDraw.Draw(card)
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
    for word, cx, colour in (
        (left, width / 4, pal["accent"]),
        (right, width * 3 / 4, pal["accent"]),
    ):
        word = fonts.lines(word, btn, width / 2 - pad, 1)[0]
        btn.draw(d, cx - btn.width(word) / 2, base, word, colour)
    return shadowed(card, unit * 0.05, unit)


def draw_select(parts, width, unit, fonts, pal):
    """The copy menu (dark pill and pointer) over a line of highlighted text with
    its two handles, on one transparent canvas."""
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
    out = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    mx = (box_w - menu_w) / 2
    d.rounded_rectangle((mx, 0, mx + menu_w, menu_h), menu_h * 0.3, fill=pal["menu"])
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
    accent = pal["accent"]
    # a note card behind the text (as in a notes app), so it reads on any picture
    d.rounded_rectangle(
        (0, sel_top - unit * 0.025, box_w - 1, box_h - 1), unit * 0.03, fill=pal["card"]
    )
    for i, line in enumerate(lines):
        y0 = sel_top + i * line_h
        lw = face.width(line)
        lx = (box_w - lw) / 2
        d.rectangle(
            (lx - unit * 0.008, y0, lx + lw + unit * 0.008, y0 + line_h),
            fill=pal["select"],
        )
    for i, line in enumerate(lines):
        y0 = sel_top + i * line_h
        lx = (box_w - face.width(line)) / 2
        face.draw(d, lx, y0 + line_h * 0.78, line, pal["ink"])
    knob = unit * 0.012
    first_x = (box_w - face.width(lines[0])) / 2 - unit * 0.008
    last_x = (box_w + face.width(lines[-1])) / 2 + unit * 0.008
    bottom = sel_top + line_h * len(lines)
    stroke = max(2, int(unit * 0.004))
    d.line(
        (first_x, sel_top - knob, first_x, sel_top + line_h), fill=accent, width=stroke
    )
    d.ellipse(
        (first_x - knob, sel_top - 3 * knob, first_x + knob, sel_top - knob),
        fill=accent,
    )
    d.line((last_x, bottom - line_h, last_x, bottom + knob), fill=accent, width=stroke)
    d.ellipse(
        (last_x - knob, bottom + knob, last_x + knob, bottom + 3 * knob), fill=accent
    )
    return out, 0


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
    return out, 0


DRAW = {
    "notify": draw_notify,
    "popup": draw_popup,
    "select": draw_select,
    "folder": draw_folder,
}


def card_image(cue, W, H, fonts, pal):
    """(RGBA image, x, y) of one card on a W x H video."""
    scale = env_float("SCALE", 1, 0.6, 1.6)
    # a phone-width card on tall video, narrower on wide; card and shadow fit the width
    unit = min(min(W, H * 0.62) * scale, W * 0.96 / (0.85 + 2 * SHADOW))
    width = unit * 0.85
    img, _pad = DRAW[cue["kind"]](cue["parts"], width, unit, fonts, pal)
    x = (W - img.width) / 2
    if cue["kind"] == "folder" and cue["where"] == "bottom":
        x = W * 0.06
    x = int(max(0, min(W - img.width, x)))
    y = {
        "top": H * 0.07,
        "middle": (H - img.height) / 2,
        "bottom": H * 0.93 - img.height,
    }[cue["where"]]
    return img, x, int(max(0, min(H - img.height, y)))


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


def overlay_filter(cards, hdr=False, fps=None):
    """ffmpeg filter: each card fades in while it slides a little (down from the
    top, up elsewhere), stays, then fades out. hdr: the video is made SDR first."""
    chain, last = [], "0:v"
    # a constant frame rate first: a screen recording that holds one frame for seconds
    # would otherwise give the cards no frame to be drawn on
    steps = [f"fps={fps}"] if fps else []
    if hdr:
        steps.append(TO_SDR)
    if steps:
        chain.append(f"[0:v]{','.join(steps)}[base]")
        last = "base"
    for i, (cue, x, y, h) in enumerate(cards, 1):
        s, e = cue["start"], cue["end"]
        move = -1 if cue["where"] == "top" else 1
        chain.append(
            f"[{i}:v]format=rgba,fade=in:st={s:.3f}:d={FADE_IN}:alpha=1,"
            f"fade=out:st={max(s, e - FADE_OUT):.3f}:d={FADE_OUT}:alpha=1[c{i}]"
        )
        dy = f"{move * h * 0.12:.1f}*max(0\\,1-(t-{s:.3f})/{SLIDE})"
        chain.append(
            f"[{last}][c{i}]overlay=x={x}:y='{y}+{dy}':eval=frame"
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
    cards, args = [], []
    for i, cue in enumerate(cues, 1):
        img, x, y = card_image(cue, W, H, fonts, pal)
        path = pathlib.Path(tmp) / f"{f.stem}_card{i}.png"
        img.save(path)
        cards.append((cue, x, y, img.height))
        args += ["-loop", "1", "-t", f"{duration:.3f}", "-i", path]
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
    ffmpeg("-i", f, *args, "-filter_complex", overlay_filter(cards, hdr, rate(info)),
           "-map", "[out]", "-map", "0:a:0?", "-c:v", "libx264", "-crf", "18",
           "-preset", "medium", *audio, "-movflags", "+faststart",
           dest)  # fmt: skip
    check_sheet(dest, cues, out / f"{f.stem}_check.jpg")
    print(f"{f.name}: {len(cues)} card(s), {duration:.1f}s in {time.time() - t0:.0f}s -> {dest.name}",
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
