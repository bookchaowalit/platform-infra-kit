"""prod-ai mograph: motion graphics from a short script (kinetic text, price, logo, button).

Scenes play one after another, each with its own moves, drawn here frame by frame
in the brand font (Thai in Kanit) and the brand colour. Free and local, on the CPU.

What to show, one scene per line, in mograph.txt in the project:

  3    title   ลดราคาใหญ่ | ทุกชิ้นในร้าน
  2.5  words   สด ใหม่ ทุกวัน
  2.5  number  50% | ส่วนลดสูงสุด
  3    price   390.- | 590.-
  3    lower   คุณเอ | เจ้าของร้าน
  3    cta     สั่งเลย | LINE @shop
  2.5  logo    ร้านของเรา

The first number is the scene's length in seconds (left out: a length that fits the
kind). Parts are split by |. A line may end with @top, @middle or @bottom; # starts
a comment. The kinds:
  title   the first part as large as the frame takes, broken into lines between words;
          the rest smaller, on a block at the foot
  words   the words come up one by one, stacked at the left (split by |, else by spaces);
          the last one in the accent colour
  number  a number counts up, standing on a block that rises with it: 50% fills half of the
          frame (50%, 1,200+, ฿99); a label under it
  price   the old price (second part) is struck through and shrinks to the top; the new one
          fills the width; a note (third part) under it
  lower   a name and a role at the bottom left (a lower third); on a field, the first
          letter of the name fills the rest, tone on tone
  cta     a wide button that breathes softly; a line under it
  logo    the brand logo comes up; a line under it
Without mograph.txt, TITLE ('headline|sub'), PRICE ('new|old'), CTA ('button|line')
make the scenes, then the logo when the brand kit has one.

Behind the graphics: each pushed picture (a slow zoom) or video (its own sound kept;
held on its last frame when shorter, kept whole when longer: the graphics end first)
gets its own <name>_mograph.mp4, dimmed by DIM, with the type on compact solid blocks;
with none, one mograph.mp4 on BG, where the type fills the frame.
Every text keeps a contrast of 4.5:1 or more with what is behind it (the log gives the
lowest); a scene too short to read is named in the log.

Settings:
  ASPECT=9:16    9:16, 1:1, 4:5 or 16:9 (1080 px on the short side)
  BG=blocks      blocks (flat fields, each scene on another: the accent, a near-black, an
                 off-white; the change of field is the cut), gradient (from the accent to a
                 neighbour colour), or a colour like #101820
  ACCENT=#..     the main colour: fields, blocks and the button (else the brand COLOR, else
                 #FFC83D)
  INK=#..        the text colour where it can be read (else near-black or off-white, by
                 contrast); BG=blocks also uses it as its dark (or light) field
  AT=top         where the scenes sit: top, middle or bottom (a line's own @ wins; a lower
                 third stays low). Left out: the calmest part of the picture or video behind,
                 so the product stays in view; with none behind, each kind has its own place
  DIM=0.15       how much a picture or video behind is darkened (0-0.8)
  FPS=30         frames a second (24-60)
  ALPHA=1        also mograph_alpha.mov: the graphics alone, transparent (ProRes 4444),
                 on compact blocks, to lay over your own footage in Final Cut Pro (0: not made)
  BRAND=name     the brand kit's font, colour and logo (prod brand)
Output: the video(s), mograph_alpha.mov, and mograph_check.jpg: one frame of each scene.
"""

import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

KINDS = ("title", "words", "number", "price", "lower", "cta", "logo")
LENGTH = {
    "title": 3.0,
    "number": 2.5,
    "price": 3.0,
    "lower": 3.5,
    "cta": 3.0,
    "logo": 2.5,
}
LINE = re.compile(
    r"^\s*(?:(?P<len>\d+(?:\.\d+)?)\s+)?(?P<kind>[a-z]+)\b\s*(?P<text>.*?)\s*"
    r"(?:@(?P<at>top|middle|bottom))?\s*$"
)
SIZES = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "16:9": (1920, 1080),
}
OUT = 0.35  # seconds a scene takes to leave (with BG=blocks the next one covers it)
PICTURE = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}


def fail(msg):
    sys.exit(f"mograph: {msg}")


def env_num(key, default, lo, hi):
    raw = os.environ.get(key, "").strip()
    try:
        v = float(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo:g}-{hi:g}: {raw}")
    return v


def colour(raw, key):
    raw = raw.strip()
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"{key} must look like #RRGGBB: {raw}")
    return tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))


def split(text):
    return [p.strip() for p in text.split("|") if p.strip()]


def default_length(kind, parts):
    if kind == "words":
        n = len(parts) if len(parts) > 1 else len((parts[0] if parts else "").split())
        return round(min(5.0, max(2.0, 0.9 + 0.45 * n)), 2)
    return LENGTH[kind]


def parse(text):
    """Scenes from a mograph.txt: [{kind, parts, length, at}]."""
    scenes = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        m = LINE.match(line)
        if not m or m["kind"] not in KINDS:
            fail(f"mograph.txt line {n}: '{raw.strip()}' (a kind: {', '.join(KINDS)})")
        kind, parts = m["kind"], split(m["text"])
        if not parts and kind != "logo":
            fail(f"mograph.txt line {n}: {kind} needs text")
        length = float(m["len"]) if m["len"] else default_length(kind, parts)
        if not 0.8 <= length <= 30:
            fail(f"mograph.txt line {n}: a scene is 0.8-30 seconds")
        scenes.append(
            {"kind": kind, "parts": parts, "length": length, "at": m["at"] or ""}
        )
    return scenes


def from_env(have_logo):
    """Scenes from TITLE, PRICE and CTA when there is no mograph.txt."""
    scenes = []
    for key, kind in (("TITLE", "title"), ("PRICE", "price"), ("CTA", "cta")):
        parts = split(os.environ.get(key, ""))
        if parts:
            scenes.append(
                {"kind": kind, "parts": parts, "length": LENGTH[kind], "at": ""}
            )
    if scenes and have_logo:
        scenes.append({"kind": "logo", "parts": [], "length": LENGTH["logo"], "at": ""})
    return scenes


def count_parts(text):
    """'1,200+' -> ('', 1200.0, '+', 0 decimals, commas); None when there is no number."""
    m = re.fullmatch(r"(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)", text.strip())
    if not m:
        return None
    digits = m[2]
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    return m[1], float(digits.replace(",", "")), m[3], decimals, "," in digits


def show_count(parts, p):
    pre, value, post, decimals, commas = parts
    v = value * p
    body = f"{v:,.{decimals}f}" if commas else f"{v:.{decimals}f}"
    return f"{pre}{body}{post}"


# ---------- easing ----------


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(v, hi))


def out_cubic(p):
    return 1 - (1 - clamp(p)) ** 3


def out_quint(p):
    return 1 - (1 - clamp(p)) ** 5


def in_cubic(p):
    return clamp(p) ** 3


def in_out(p):
    p = clamp(p)
    return 4 * p**3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def spring(t, k=10.0, w=14.0):
    """0 to 1 with a small overshoot, t in seconds."""
    if t <= 0:
        return 0.0
    return 1 - math.exp(-k * t) * (math.cos(w * t) + k / w * math.sin(w * t))


# ---------- colour ----------

DARK, LIGHT = (20, 20, 22), (255, 255, 255)
READABLE = 4.5  # the lowest contrast any text may have on what is behind it


def luminance(c):
    """Relative luminance (WCAG), 0-1."""
    lin = [
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        for v in (x / 255 for x in c)
    ]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    """1 (the same) to 21 (black on white)."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def worst(c, grounds):
    """The lowest contrast of a colour over several grounds (a gradient's stops)."""
    return min(contrast(c, g) for g in grounds)


def ink_on(c, dark=DARK, light=LIGHT):
    """The text colour for a ground, or for a list of grounds: dark or light, by contrast."""
    grounds = [c] if isinstance(c[0], (int, float)) else list(c)
    best = max((dark, light), key=lambda ink: worst(ink, grounds))
    if worst(best, grounds) >= READABLE:
        return best
    # one of the two always reaches 4.5 on a single colour
    return max((best, (0, 0, 0), (255, 255, 255)), key=lambda ink: worst(ink, grounds))


def to_oklch(c):
    lin = [
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        for v in (x / 255 for x in c)
    ]
    r, g, b = lin
    lms = (
        0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
        0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
        0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
    )
    lc, m, s = (max(0.0, v) ** (1 / 3) for v in lms)
    light = 0.2104542553 * lc + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * lc - 2.4285922050 * m + 0.4505937099 * s
    b2 = 0.0259040371 * lc + 0.7827717662 * m - 0.8086757660 * s
    return light, math.hypot(a, b2), math.degrees(math.atan2(b2, a)) % 360


def from_oklch(light, chroma, hue):
    """An sRGB colour; less chroma when the screen cannot show it (never a hue shift)."""
    for _ in range(40):
        a = chroma * math.cos(math.radians(hue))
        b2 = chroma * math.sin(math.radians(hue))
        lc = (light + 0.3963377774 * a + 0.2158037573 * b2) ** 3
        m = (light - 0.1055613458 * a - 0.0638541728 * b2) ** 3
        s = (light - 0.0894841775 * a - 1.2914855480 * b2) ** 3
        lin = (
            4.0767416621 * lc - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * lc + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * lc - 0.7034186147 * m + 1.7076147010 * s,
        )
        if all(-0.0005 <= v <= 1.0005 for v in lin) or chroma < 0.002:
            break
        chroma *= 0.93
    out = []
    for v in lin:
        v = clamp(v)
        v = 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
        out.append(round(v * 255))
    return tuple(out)


def palette(accent, ink=None):
    """The three fields: the accent, a near-black and an off-white that lean to its hue.
    INK takes the place of the dark or the light one, whichever it is nearer to."""
    _, chroma, hue = to_oklch(accent)
    tint = min(1.0, chroma / 0.08)  # a grey accent stays grey
    pal = {
        "accent": accent,
        "dark": from_oklch(0.19, 0.022 * tint, hue),
        "light": from_oklch(0.97, 0.014 * tint, hue),
    }
    if ink:
        pal["dark" if luminance(ink) < 0.18 else "light"] = ink
    return pal


def stand_out(accent, grounds):
    """The accent as a text colour on these grounds, or None when it cannot be read there.
    It is only ever made lighter: a yellow made darker turns to mud."""
    if worst(accent, grounds) >= READABLE:
        return accent
    if max(luminance(g) for g in grounds) > 0.18:
        return None
    light, chroma, hue = to_oklch(accent)
    while light < 0.95:
        light += 0.02
        c = from_oklch(light, chroma, hue)
        if worst(c, grounds) >= READABLE:
            return c
    return None


def gradient_stops(accent, n=128):
    """A clean ramp from the accent to a neighbour hue, in OKLab, on which one ink reads.
    Yellows go to orange (never to brown), the rest a little round the wheel."""
    light, chroma, hue = to_oklch(accent)
    ink = ink_on(accent)
    chroma2 = chroma
    if luminance(ink) < 0.18:  # dark text: stay light
        hue2 = hue - 38 if 40 <= hue <= 125 else hue + 32
        light2 = max(light - 0.14, 0.7)
    else:  # white text: go deeper
        hue2, light2 = hue + 28, max(light - 0.12, 0.22)
        chroma2 = chroma * 0.95
    a, b = from_oklch(light, chroma, hue), from_oklch(light2, chroma2, hue2)
    for _ in range(40):  # both ends must hold the ink
        if contrast(ink, b) >= READABLE + 0.2:
            break
        light2 += 0.02 if luminance(ink) < 0.18 else -0.02
        b = from_oklch(light2, chroma2, hue2)
    lab = []
    for c in (a, b):
        lt, ch, hu = to_oklch(c)
        lab.append((lt, ch * math.cos(math.radians(hu)), ch * math.sin(math.radians(hu))))  # fmt: skip
    stops = []
    for i in range(n):
        p = i / (n - 1)
        lt, x, y = (u + (v - u) * p for u, v in zip(*lab, strict=True))
        stops.append(from_oklch(lt, math.hypot(x, y), math.degrees(math.atan2(y, x))))
    return stops


# ---------- the plan: which field each scene stands on ----------

FIGURE = re.compile(
    r"(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)"
)  # what stands before a number, the number, after
CTA_PRESS = 0.012  # how much the button breathes


def plan(scenes, pal, logo_light=None):
    """A field ('accent', 'dark' or 'light') for each scene: [(at the start, at the end)].

    Two scenes in a row never share a field, as the change of field is the cut between
    them. Words and buttons go where the accent stands out most, a number where one ink
    reads on the field and on the accent block that rises behind it. A price with an old
    price starts on a quiet field and ends on the accent."""
    accent = pal["accent"]
    figure = sorted(
        ("dark", "light"), key=lambda k: contrast(pal[k], accent), reverse=True
    )
    # dark text on the accent: it reads on the light field too
    same_ink = (
        "light"
        if luminance(ink_on(accent, pal["dark"], pal["light"])) < 0.18
        else "dark"
    )
    other = "dark" if same_ink == "light" else "light"
    logo = [figure[0], figure[1]]
    if logo_light is not None:
        logo = ["dark", "light"] if logo_light else ["light", "dark"]
    likes = {
        "title": ["accent", *figure],
        "words": [*figure, "accent"],
        "number": [same_ink, "accent", other],
        "price": ["accent", *figure],
        "lower": [figure[1], figure[0], "accent"],
        "cta": [*figure, "accent"],
        "logo": [*logo, "accent"],
    }
    out, prev, own = [], None, {}
    for s in scenes:
        kind = s["kind"]
        if kind == "price" and len(s["parts"]) > 1:
            start = next(k for k in figure if k != prev)
            out.append((start, "accent"))
            prev = "accent"
            continue
        free = [k for k in likes[kind] if k != prev]
        if kind == "logo" and logo_light is not None and prev == likes[kind][0]:
            free = free[1:]
        pick = free[0]
        if own.get(kind) == pick and len(free) > 1 and kind in ("title", "words"):
            pick = free[1]  # the same kind again: another field than last time
        own[kind] = prev = pick
        out.append((pick, pick))
    return out


# ---------- setting type: line breaks and sizes ----------

LEAD = 1.06  # baseline to baseline, in sizes (the mean of the two lines)
CLEAR = 0.15  # the least air between the ink of two lines (tone marks, tails)
STICKY = 0.8  # what a break in a wrong place costs
# words that lead to the next one, and words that belong to the one before
HEADS = {"ทุก", "ใน", "ที่", "การ", "ความ", "ของ", "และ", "หรือ", "ไม่", "จะ", "เพื่อ", "จาก", "กับ", "ให้", "โดย",
         "แบบ", "สำหรับ", "ทั้ง", "ต้อง", "เป็น", "มี", "ถึง", "แค่", "เพียง", "the", "a", "of", "to", "for", "and"}  # fmt: skip
TAILS = {"ๆ", "ได้", "แล้ว", "นะ", "ค่ะ", "คะ", "ครับ", "เลย", "บาท", "%", "ปี", "วัน", "ชิ้น", "นี้", "นั้น",
         "เดียว", "กัน"}  # fmt: skip


def stack(rows):
    """Baselines of lines set one under another, and the whole height, from the top of
    the ink. rows: [(size, ink top, ink bottom)], the ink per size from the baseline."""
    base, out = 0.0, []
    for i, (size, top, _bottom) in enumerate(rows):
        if i == 0:
            base = -top * size
        else:
            above, _t, low = rows[i - 1]
            base += max(LEAD * (size + above) / 2, low * above - top * size + CLEAR * min(size, above))  # fmt: skip
        out.append(base)
    return out, base + rows[-1][2] * rows[-1][0]


def break_cost(left, right, spaced):
    """How bad a line break between two words is (0: at a space)."""
    if left in HEADS or right in TAILS:
        return STICKY
    if left[-1:].isdigit() or right[:1] in "%/-":
        return STICKY
    return 0.0 if spaced or right in HEADS else 0.08


def set_lines(units, measure, maxw, maxh, most=3, cap=1e9, ratio=1.7, least=1):
    """Break words into lines and size each line so the block fills maxw x maxh best.

    units: [(word, a space before it)]; measure(text) -> (width, ink top, ink bottom)
    for size 1. One or two lines each fill the width (the bigger at most `ratio` times
    the other); three or more share one size, as mixed sizes read as an accident there,
    unless each word is its own line. `cap` is the largest size. Returns [(text, size)]."""
    from itertools import combinations, pairwise

    n = len(units)
    join = lambda a, b: "".join((" " if sp and i else "") + w for i, (w, sp) in enumerate(units[a:b]))  # noqa: E731  # fmt: skip
    phrases = any(sp for _w, sp in units[1:])  # the writer's own spaces come first
    best, best_score = None, -1e9
    lo, hi = min(least, n), min(most if n <= 14 else min(most, 4), n)
    for k in range(lo, hi + 1):
        for cuts in combinations(range(1, n), k - 1):
            ends = (0, *cuts, n)
            lines = [join(a, b) for a, b in pairwise(ends)]
            inks = [measure(x) for x in lines]
            sizes = [min(cap, maxw / max(w, 1e-6)) for w, _t, _b in inks]
            floor = min(sizes)
            sizes = [min(s, (ratio if k < 3 or k == n else 1) * floor) for s in sizes]
            _, high = stack([(s, t, b) for s, (_w, t, b) in zip(sizes, inks, strict=True)])  # fmt: skip
            if high > maxh:
                sizes = [s * maxh / high for s in sizes]
            area = sum(s * s * w for s, (w, _t, _b) in zip(sizes, inks, strict=True))
            wide = [s * w for s, (w, _t, _b) in zip(sizes, inks, strict=True)]
            score = area / (maxw * maxh) + 1.2 * min(sizes) / maxw
            # use the width, keep the lines alike, and no more lines than it takes
            score += 0.5 * max(wide) / maxw - 0.1 * (1 - min(wide) / max(wide)) - 0.03 * k  # fmt: skip
            for c in cuts:
                score -= break_cost(units[c - 1][0], units[c][0], units[c][1])
                score -= 0.2 if phrases and not units[c][1] else 0
            if score > best_score:
                best, best_score = list(zip(lines, sizes, strict=True)), score
    return best


def read_time(text):
    """Seconds a viewer needs for a text: half a second to find it, then 16 characters
    a second (Thai vowel and tone marks are not counted)."""
    import unicodedata

    n = sum(1 for c in text if not c.isspace() and unicodedata.category(c) != "Mn")
    return round(0.5 + n / 16, 2)


def monogram(name):
    """The first letter of a name, without its title: 'คุณเอมอร' -> 'อ'."""
    name = re.sub(
        r"^(คุณ|นางสาว|นาง|นาย|ดร\.|(?:Mrs|Mr|Ms|Dr)(?:\.|\s))\s*", "", name.strip()
    )
    m = re.search(r"[ก-ฮA-Za-z]", name)
    return m[0].upper() if m else ""


def safe_box(W, H):
    """Left, top, right, bottom that apps keep free: a 9:16 post has the app's own
    buttons and caption over its top and, more so, its bottom."""
    if H > W * 1.5:
        return W * 0.07, H * 0.13, W * 0.93, H * 0.8
    if H > W:
        return W * 0.07, H * 0.07, W * 0.93, H * 0.93
    return W * 0.06, H * 0.08, W * 0.94, H * 0.92


# ---------- drawing ----------


class Sprite:
    """A drawn line of text cut to its ink; `base` is the baseline from its top."""

    def __init__(self, img, base):
        self.img, self.base = img, base
        self.w, self.h = img.size


class Look:
    """Sizes, colours and fonts for one frame size."""

    def __init__(self, W, H, fonts, pal):
        self.W, self.H, self.fonts, self.pal = W, H, fonts, pal
        self.unit = min(W, H)
        self.safe = safe_box(W, H)
        self.cache, self.inks, self.pairs = {}, {}, []

    def ink(self, grounds, want=None):
        """The text colour on these grounds: `want` when it reads there."""
        if want and worst(want, grounds) >= READABLE:
            c = want
        else:
            c = ink_on(grounds, self.pal["dark"], self.pal["light"])
        self.pairs.append((worst(c, grounds), c, grounds[0]))
        return c

    def measure(self, bold):
        """Width and ink of a text at size 1, for set_lines."""

        def of(text):
            key = (text, bold)
            if key not in self.inks:
                face, top, low = self.fonts.face(200, bold), 0, 0
                for part, font in face.runs(text):
                    box = font.getbbox(part, anchor="ls")
                    top, low = min(top, box[1]), max(low, box[3])
                self.inks[key] = (face.width(text) / 200, top / 200, low / 200)
            return self.inks[key]

        return of

    def draw_line(self, text, size, fill, bold=True):
        from PIL import Image, ImageDraw

        size = max(8, int(size))
        key = (text, size, fill, bold)
        if key in self.cache:
            return self.cache[key]
        face = self.fonts.face(size, bold)
        img = Image.new("RGBA", (int(face.width(text)) + 2 * size, 3 * size), (*fill, 0))  # fmt: skip
        face.draw(ImageDraw.Draw(img), size, int(1.8 * size), text, (*fill, 255))
        box = img.getchannel("A").getbbox() or (0, 0, 1, 1)
        spr = Sprite(img.crop(box), int(1.8 * size) - box[1])
        self.cache[key] = spr
        return spr

    def units(self, text):
        """The words of a text: [(word, a space before it)]."""
        out, space = [], False
        for t in self.fonts.pl.tokens(text):
            if t == " ":
                space = True
            else:
                out.append((t, space))
                space = False
        return out or [("", False)]

    def lockup(self, text, maxw, maxh, bold=True, **how):
        """Text set to fill a box: ([(line, size, baseline)], width, height)."""
        units = text if isinstance(text, list) else self.units(text)
        measure = self.measure(bold)
        rows = [(t, int(s)) for t, s in set_lines(units, measure, maxw, maxh, **how)]
        inks = [measure(t) for t, _s in rows]
        bases, high = stack([(s, a, b) for (_t, s), (_w, a, b) in zip(rows, inks, strict=True)])  # fmt: skip
        wide = max(self.draw_line(t, s, DARK, bold).w for t, s in rows)  # its ink
        return Lockup([(t, s, y) for (t, s), y in zip(rows, bases, strict=True)], wide, high, bold)  # fmt: skip

    def figure(self, text, size, fill, like=None):
        """A number or a price as one sprite: big digits, and what stands beside them
        small (a baht sign or % at the top of the digits, '.-' or a word at the foot).
        like: the text whose layout it takes, so a number that counts up keeps the one it ends with."""
        from PIL import Image

        parts = FIGURE.fullmatch(text.strip())
        shape = FIGURE.fullmatch((like or text).strip())
        if not parts or not shape or (len(shape[1].strip()) > 3 and len(shape[2]) < 3):
            return self.draw_line(text, size, fill)
        pre, digits, post = (p.strip() for p in parts.groups())
        big = self.draw_line(digits, size, fill)
        gap, bits = int(size * 0.05), []
        for t, before in ((pre, True), (post, False)):
            if t:
                foot = t[0] in ".-" or len(t) > 2
                bits.append((before, foot, self.draw_line(t, size * (0.42 if foot else 0.5), fill)))  # fmt: skip
        over = max([0] + [b.base - big.base for _p, foot, b in bits if foot])
        under = max([big.h - big.base] + [b.h - b.base for _p, foot, b in bits if foot])
        wide = big.w + sum(b.w + gap for _p, _f, b in bits)
        img = Image.new("RGBA", (wide, big.base + over + under), (*fill, 0))
        x = 0
        for before in (True, None, False):
            if before is None:
                img.paste(big.img, (x, over))
                x += big.w
                continue
            for p, foot, b in bits:
                if p is before:
                    x += 0 if before else gap
                    y = over + big.base - b.base if foot else over
                    img.paste(b.img, (x, y))
                    x += b.w + (gap if before else 0)
        return Sprite(img, over + big.base)

    def fit_figure(self, text, maxw, maxh):
        """The size at which a figure fills maxw x maxh."""
        probe = self.figure(text, 300, DARK)
        return int(min(300 * maxw / probe.w, 300 * maxh / probe.h))


def type_faces(own_font):
    """The brand font, or Kanit in its heaviest weight. A Thai-only brand font has no
    digits or Latin letters: big ones then come from the heavy Kanit, not a thin one."""
    import prod_layout as pl
    from prod_uipop import Fonts

    fonts = Fonts()
    small, heavy = fonts.face, str(pl.kanit("Kanit-Bold.ttf"))
    if own_font is None:
        fonts.bold = heavy
    fonts.face = lambda size, bold=False: (
        pl.Face(fonts.bold, size, heavy) if bold else small(size)
    )
    return fonts


class Lockup:
    def __init__(self, rows, w, h, bold):
        self.rows, self.w, self.h, self.bold = rows, w, h, bold


def paste(layer, img, x, y):
    """img laid over the layer with its corner at (x, y); may hang off the frame."""
    x, y = round(x), round(y)
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(img.width, layer.width - x), min(img.height, layer.height - y)
    if right > left and bottom > top:
        layer.alpha_composite(img.crop((left, top, right, bottom)), (x + left, y + top))


def rise(layer, spr, x, y, p):
    """A line comes up out of its own foot, as from behind an edge, p 0..1."""
    if p <= 0:
        return
    shift = round((1 - out_quint(p)) * spr.h)
    if shift < spr.h:
        paste(layer, spr.img.crop((0, 0, spr.w, spr.h - shift)), x, y + shift)


def grown(box, p, side, eased=False):
    """The part of a box that shows when it grows from one side, p 0..1 (eased: p is
    already on its curve)."""
    x0, y0, x1, y1 = box
    e = p if eased else in_out(p)
    if side == "left":
        return x0, y0, x0 + (x1 - x0) * e, y1
    if side == "right":
        return x1 - (x1 - x0) * e, y0, x1, y1
    if side == "top":
        return x0, y0, x1, y0 + (y1 - y0) * e
    return x0, y1 - (y1 - y0) * e, x1, y1


def block(layer, box, fill, p=1.0, side="left", eased=False):
    """A solid block that grows from one side."""
    from PIL import ImageDraw

    x0, y0, x1, y1 = (round(v) for v in grown(box, p, side, eased))
    if p > 0 and x1 > x0 and y1 > y0:
        ImageDraw.Draw(layer).rectangle((x0, y0, x1 - 1, y1 - 1), fill=(*fill, 255))


def centre_y(scene, look):
    return {"top": 0.27, "bottom": 0.7}.get(scene["at"], 0.5) * look.H


SWEEP = 0.3  # seconds a new field takes to cover the one before
RISE = 0.45  # seconds a line takes to come up


class Scene:
    """One scene. On a field (blocks, a gradient, a plain colour) the type fills the
    frame; over footage, and in the transparent layer, it stands on compact blocks."""

    def __init__(self, spec, look, logo=None, field=None, cut=False, ahead=0.0):
        """field: the colours behind the scene [(start), (end)], each a list of colours
        (a gradient has several); None: over footage. cut: the next scene's field covers
        this one, so it stays to its last frame (else it is wiped off). ahead: seconds already played when
        the scene starts, so a video does not open on an empty frame."""
        self.kind, self.parts, self.d = spec["kind"], spec["parts"], spec["length"]
        self.spec, self.look, self.logo = spec, look, logo
        self.field, self.ahead = field, ahead
        if self.kind == "number" and not count_parts(self.parts[0]):
            self.kind = "title"  # nothing to count
        self.leaves = 0.0 if cut else OUT
        self.steps = []  # (starts, takes, draw(layer, p, t))
        self.settle = 0.0
        self.alive = False  # moves as long as it shows
        self.tail = " ".join(self.parts[1:])
        getattr(self, f"{self.kind}_{'over' if field is None else 'field'}")()
        for at, takes, _draw in self.steps:
            self.settle = max(self.settle, at + takes)
        # everything is in well before the scene ends; a short scene plays faster
        room = max(0.3, (self.d - self.leaves) * 0.6)
        self.pace = clamp(room / self.settle, 0.25, 1.0) if self.settle else 1.0
        self.settle *= self.pace

    # ---- time ----

    def still(self, t):
        """True when this frame looks like the one before (no need to draw it again)."""
        return not self.alive and self.settle <= t < self.d - self.leaves

    def draw(self, frame, t):
        from PIL import Image

        layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        now = (t + self.ahead) / self.pace
        for at, takes, draw in self.steps:
            p = (now - at) / takes if takes else float(now >= at)
            if p > 0:
                draw(layer, clamp(p), now - at)
        if self.leaves:  # wiped off from the left, solid to the end
            gone = in_cubic((t - (self.d - self.leaves)) / self.leaves)
            if gone > 0:
                layer.paste((0, 0, 0, 0), (0, 0, round(gone * layer.width), layer.height))  # fmt: skip
        frame.alpha_composite(layer)

    # ---- parts ----

    def add(self, at, takes, draw):
        self.steps.append((at, takes, draw))

    def add_block(self, box, fill, at, takes=SWEEP, side="left"):
        self.add(at, takes, lambda f, p, _t: block(f, box, fill, p, side))

    def add_lines(self, lock, x, y, fill, at, step=0.08, centre=None):
        """The lines of a lockup, one after another; centre: the x they are centred on."""
        for i, (text, size, base) in enumerate(lock.rows):
            spr = self.look.draw_line(text, size, fill, lock.bold)
            left = centre - spr.w / 2 if centre is not None else x
            self.add(at + i * step, RISE,
                     lambda f, p, _t, s=spr, a=left, b=y + base - spr.base: rise(f, s, a, b, p))  # fmt: skip

    def place(self, h, default="middle"):
        """Top of a group h high, inside the safe area."""
        _l, top, _r, bottom = self.look.safe
        at = self.spec["at"] or default
        if self.field is None:
            y = centre_y({"at": at}, self.look) - h / 2
        else:
            y = {"top": top, "bottom": bottom - h}.get(at, (top + bottom - h) / 2)
        return max(top, min(y, bottom - h))

    def band(self, grounds):
        """A block colour that parts from what is behind it: the accent, if it does."""
        accent = self.look.pal["accent"]
        return accent if worst(accent, grounds) >= 1.3 else self.quiet(grounds)

    def quiet_pair(self):
        return self.look.pal["dark"], self.look.pal["light"]

    def quiet(self, grounds):
        """The dark or the light field, whichever parts more from these grounds."""
        return max(self.quiet_pair(), key=lambda c: worst(c, grounds))

    # ---- title ----

    def title_field(self):
        """The headline fills the upper field; the smaller line stands on a second
        block that comes up from the foot and carries it."""
        L, g = self.look, self.field[0]
        left, top, right, bottom = L.safe
        wide, pad, tail = right - left, L.unit * 0.06, self.tail
        ink = L.ink(g)
        if not tail:
            head = L.lockup(self.parts[0], wide, (bottom - top) * 0.86, most=4, cap=L.unit * 0.62)  # fmt: skip
            self.add_lines(head, left, self.place(head.h), ink, 0.05)
            return
        sub = L.lockup(tail, wide, (bottom - top) * 0.2, bold=False, most=2, cap=L.unit * 0.115, ratio=1)  # fmt: skip
        foot = sub.h + 2 * pad
        head = L.lockup(self.parts[0], wide, bottom - top - foot - pad, most=4, cap=L.unit * 0.5)  # fmt: skip
        split = self.place(head.h + pad + foot, "bottom") + head.h + pad
        fill = self.quiet(g) if g == [L.pal["accent"]] else self.band(g)
        self.add_block((0, split, L.W, L.H), fill, 0.1, 0.4, "bottom")
        self.add_lines(head, left, split - pad - head.h, ink, 0.05)
        want = stand_out(L.pal["accent"], [fill])
        self.add_lines(sub, left, split + pad, L.ink([fill], want), 0.35)

    def title_over(self):
        L = self.look
        left, _t, right, _b = L.safe
        pad = L.unit * 0.035
        fill, under = L.pal["accent"], self.quiet([L.pal["accent"]])
        head = L.lockup(self.parts[0], right - left - 2 * pad, L.H * (0.2 if L.H > L.W else 0.3),
                        most=2, cap=L.unit * 0.24, ratio=1.35)  # fmt: skip
        sub = None
        if self.tail:
            sub = L.lockup(self.tail, right - left - 2 * pad, L.H * 0.12, bold=False, most=2, cap=L.unit * 0.07, ratio=1)  # fmt: skip
        h = head.h + 2 * pad
        y = self.place(h + (sub.h + 1.5 * pad if sub else 0))
        self.add_block((left, y, left + head.w + 2 * pad, y + h), fill, 0)
        self.add_lines(head, left + pad, y + pad, L.ink([fill]), 0.15)
        if sub:
            box = (left, y + h, left + sub.w + 2 * pad, y + h + sub.h + 1.5 * pad)
            self.add_block(box, under, 0.2)
            self.add_lines(sub, left + pad, y + h + 0.75 * pad, L.ink([under]), 0.35)

    # ---- words ----

    def word_units(self):
        words = self.parts if len(self.parts) > 1 else self.parts[0].split()
        return [(w, i > 0) for i, w in enumerate(words)]

    def step(self, n):
        """Seconds between words: all are in after half of the scene."""
        return min(0.32, max(0.03, (self.d * 0.5 - RISE) / max(1, n - 1)))

    def words_field(self):
        """Words stacked at the left as one block of type; the last one in the accent."""
        L, g = self.look, self.field[0]
        left, top, right, bottom = L.safe
        units = self.word_units()
        n = len(units)
        lock = L.lockup(units, right - left, bottom - top, most=6, ratio=1.8 if n < 4 else 1, cap=L.unit * 0.42,
                        least=n if n <= 4 and L.H >= L.W else 1)  # fmt: skip
        y, i, step = self.place(lock.h), 0, self.step(n)
        ink, hot = L.ink(g), stand_out(L.pal["accent"], g)
        if hot:
            L.ink(g, hot)
        mark_fill = self.band(g)
        for text, size, base in lock.rows:
            face, x, done = L.fonts.face(size, True), left, ""
            while i < n and len(done) < len(text):
                word = units[i][0]
                x = left + face.width(done + " ") if done else left
                last = i == n - 1
                mark = last and not hot  # the accent cannot be read here: a block of it
                fill = (L.ink([mark_fill]) if mark else hot) if last else ink
                spr = L.draw_line(word, size, fill)
                yy = y + base - spr.base
                if mark:  # it goes under every word: the line above may reach into it
                    air = size * 0.1
                    box = (0 if x == left else x - air, yy - air, x + spr.w + 2 * air, yy + spr.h + air)  # fmt: skip
                    self.add_block(box, mark_fill, i * step)
                    self.steps.insert(0, self.steps.pop())
                self.add(i * step, RISE, lambda f, p, _t, s=spr, a=x, b=yy: rise(f, s, a, b, p))  # fmt: skip
                done = f"{done} {word}" if done else word
                i += 1

    def words_over(self):
        L = self.look
        left, _t, right, _b = L.safe
        units, pal = self.word_units(), L.pal
        n, pad = len(units), L.unit * 0.028
        lock = L.lockup(units, (right - left) * 0.82, L.H * 0.34, most=5, ratio=1, cap=L.unit * 0.17,
                        least=n if n <= 4 and L.H >= L.W else 1)  # fmt: skip
        rows = [(L.draw_line(t, s, (0, 0, 0)), t, s) for t, s, _y in lock.rows]
        # one height for every block: the ink of all the lines together
        up = max(s.base for s, _t2, _z in rows)
        down = max(s.h - s.base for s, _t2, _z in rows)
        high = up + down + 2 * pad
        gap = L.unit * 0.012
        y, step = self.place(len(rows) * (high + gap) - gap), self.step(len(rows))
        dark = self.quiet([pal["accent"]])
        for i, (spr, text, size) in enumerate(rows):
            fill = pal["accent"] if i == len(rows) - 1 else dark
            top = y + i * (high + gap)
            self.add_block((left, top, left + spr.w + 2 * pad, top + high), fill, i * step)  # fmt: skip
            word = L.draw_line(text, size, L.ink([fill]))
            self.add(i * step + 0.1, RISE,
                     lambda f, p, _t, s=word, b=top + pad + up - word.base: rise(f, s, left + pad, b, p))  # fmt: skip

    # ---- number ----

    def counting(self, size, fill, x, foot, at, takes, lift=0.0):
        """The number runs up with its left at x and its foot at `foot`, at one size;
        lift: how far below it starts (it rides up on the block)."""
        L, parts = self.look, count_parts(self.parts[0])

        def draw(f, p, _t):
            e = out_cubic(p)
            spr = L.figure(show_count(parts, e), size, fill, like=self.parts[0])
            paste(f, spr.img, x, foot + (1 - e) * lift - spr.h)

        self.add(at, takes, draw)

    def count_time(self):
        return clamp(self.d - 1.2, 0.4, 1.1)

    def number_field(self):
        """The number stands on a block that rises to its share of the frame (50%: half);
        without a % the block is just the ground it stands on."""
        L, g = self.look, self.field[0]
        left, top, right, bottom = L.safe
        pad, fill = L.unit * 0.05, L.pal["accent"]
        if worst(fill, g) < 1.3:  # an accent field: the block that can hold its ink
            ink = ink_on(g, L.pal["dark"], L.pal["light"])
            fill = max(self.quiet_pair(), key=lambda c: contrast(c, ink))
        _pre, value, post, _d, _c = count_parts(self.parts[0])
        share = value / 100 if post.strip().startswith("%") and value <= 100 else None
        takes, wide, text = self.count_time(), L.W > L.H, self.parts[0]
        stand, lift = L.unit * 0.02, 0.0
        cap = L.unit * 0.125

        def set_label(w, h):
            return L.lockup(self.tail, w, h, bold=False, most=2 if not wide else 3, cap=cap, ratio=1) if self.tail else None  # fmt: skip

        if wide:  # the block comes in from the left; number and label on its two sides
            edge = L.W * (share if share is not None else 0.56)
            zones = [(left, min(right, edge - pad), [fill]), (max(left, edge + pad), right, g)]  # fmt: skip
            if min(z[1] - z[0] for z in zones) >= L.W * 0.3 and self.tail:
                (x, x1, on), (lx, lx1, on2) = zones
                label = set_label(lx1 - lx, (bottom - top) * 0.6)
                size = L.fit_figure(text, x1 - x, (bottom - top) * 0.8)
                foot = L.H / 2 + L.figure(text, size, DARK).h / 2
                under = foot - label.h
            else:
                x, x1, on = max(zones, key=lambda z: z[1] - z[0])
                lx, on2 = x, on
                label = set_label(x1 - x, (bottom - top) * 0.24)
                low = label.h + pad if label else 0
                size = L.fit_figure(text, x1 - x, (bottom - top) * 0.8 - low)
                high = L.figure(text, size, DARK).h
                foot = self.place(high + low) + high
                under = foot + pad
            box, side = (0, 0, edge, L.H), "left"
        else:  # the block rises from the foot
            x = lx = left
            label = set_label(right - left, (bottom - top) * 0.24)
            low = label.h + pad if label else 0
            size = L.fit_figure(text, right - left, (bottom - top) * 0.72 - low)
            high = L.figure(text, size, DARK).h
            level = L.H * (1 - share) if share is not None else self.place(high + pad + low) + high + stand  # fmt: skip
            if level - stand - top >= 0.3 * (bottom - top) and level <= bottom - low:
                size = min(size, L.fit_figure(text, right - left, level - stand - top))
                foot, under, lift = level - stand, level + pad, L.unit * 0.25
                on, on2 = g, [fill]
            elif level > L.H / 2:  # a small share: all of it above the edge
                under = min(bottom, level - pad) - (label.h if label else 0)
                foot, on, on2 = (under - pad if label else under), g, g
            else:  # a big share: all of it on the block
                size = min(size, L.fit_figure(text, right - left, bottom - max(top, level + pad) - low))  # fmt: skip
                foot = max(top, level + pad) + L.figure(text, size, DARK).h
                under, on, on2 = foot + pad, [fill], [fill]
            box, side = (0, level, L.W, L.H), "bottom"
        self.add(0.1, takes, lambda f, p, _t: block(f, box, fill, out_cubic(p), side, eased=True))  # fmt: skip
        both = ink_on([*g, fill], L.pal["dark"], L.pal["light"])
        same = worst(both, [*g, fill]) >= READABLE
        # one ink for the field and the block; without one, the block is up first
        at = 0.1 if same or on == g else 0.1 + takes * 0.7
        self.counting(size, L.ink([*g, fill] if same else on), x, foot, at, takes, lift)
        if label:
            late = 0.1 + takes * (0.55 if same or on2 == g else 0.9)
            self.add_lines(label, lx, under, L.ink([*g, fill] if same else on2), late)

    def number_over(self):
        L, pal = self.look, self.look.pal
        left, _t, right, _b = L.safe
        pad = L.unit * 0.04
        size = L.fit_figure(self.parts[0], (right - left) * 0.62, L.H * (0.16 if L.H > L.W else 0.26))  # fmt: skip
        full = L.figure(self.parts[0], size, DARK)
        label = None
        if self.tail:
            label = L.lockup(self.tail, right - left - 2 * pad, L.H * 0.12, bold=False, most=2, cap=L.unit * 0.07, ratio=1)  # fmt: skip
        h = full.h + 2 * pad
        y = self.place(h + (label.h + 1.5 * pad if label else 0))
        self.add_block((left, y, left + full.w + 2 * pad, y + h), pal["accent"], 0)
        self.counting(
            size,
            L.ink([pal["accent"]]),
            left + pad,
            y + h - pad,
            0.2,
            self.count_time(),
        )
        if label:
            fill = self.quiet([pal["accent"]])
            box = (left, y + h, left + label.w + 2 * pad, y + h + label.h + 1.5 * pad)
            self.add_block(box, fill, 0.45)
            self.add_lines(label, left + pad, y + h + 0.75 * pad, L.ink([fill]), 0.6)

    # ---- price ----

    def struck(self, text, size, fill, line):
        """The old price as (sprite, draw with the line p across it)."""
        from PIL import ImageDraw

        spr = self.look.draw_line(text, size, fill)
        thick = max(4, spr.h * 0.13)

        def at(p):
            if p <= 0:
                return spr.img
            img = spr.img.copy()
            mid = spr.base * 0.52  # through the middle of the digits
            ImageDraw.Draw(img).rectangle((0, mid - thick / 2, spr.w * out_cubic(p), mid + thick / 2), fill=(*line, 255))  # fmt: skip
            return img

        return spr, at

    def price_field(self):
        """The old price alone first, large; it is struck, shrinks to the top, and the
        accent field pushes up under it with the new price across the frame."""
        from PIL import Image

        L, pal = self.look, self.look.pal
        g, end = self.field
        left, top, right, bottom = L.safe
        wide, pad = right - left, L.unit * 0.055
        new, old = self.parts[0], self.parts[1] if len(self.parts) > 1 else None
        note = " ".join(self.parts[2:])
        two = end != g  # blocks: the field itself changes
        sheet = end if two or not old else [self.band(g)]
        split, at = 0.0, 0.05
        if old:
            quiet = L.ink(g)
            line = pal["accent"] if worst(pal["accent"], g) >= 2.2 else quiet
            big = L.fit_figure(old, wide * 0.8, (bottom - top) * 0.4)
            spr, strike = self.struck(old, big, quiet, line)
            small = min(1.0, L.unit * 0.115 / spr.h, wide * 0.6 / spr.w)
            split = top + spr.h * small + pad
            y0 = top + (bottom - top - spr.h) / 2
            at = 0.75

            def draw_old(f, _p, t):
                e = in_out((t - at) / 0.4)
                k = 1 + (small - 1) * e
                img = strike((t - 0.35) / 0.3)
                if k < 0.999:
                    img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)  # fmt: skip
                paste(f, img, left, y0 + (top - y0) * e)

            self.add(0.0, at + 0.4, draw_old)
            self.add_block((0, split, L.W, L.H), sheet[0], at, 0.4, "bottom")
        room = bottom - split - pad if old else bottom - top
        extra = L.lockup(note, wide, room * 0.25, bold=False, most=2, cap=L.unit * 0.1, ratio=1) if note else None  # fmt: skip
        low = extra.h + pad if extra else 0
        size = L.fit_figure(new, wide, room * 0.8 - low)
        ink = L.ink(sheet)
        fig = L.figure(new, size, ink)
        group = fig.h + low
        y = self.place(group)
        if old:  # in the middle of its own field, not under the app's caption
            y = max(split + pad, min((split + L.H - group) / 2, bottom - group))

        def draw_new(f, _p, t):
            k = 0.86 + 0.14 * spring(t, 11, 13)
            img = fig.img
            if abs(k - 1) > 0.002:
                img = img.resize((round(img.width * k), round(img.height * k)), Image.BILINEAR)  # fmt: skip
            paste(f, img, left, y + fig.h - img.height)

        self.add(at + (0.24 if old else 0.0), 0.6, draw_new)
        if extra:
            self.add_lines(extra, left, y + fig.h + pad, ink, at + 0.45)

    def price_over(self):
        L, pal = self.look, self.look.pal
        left, _t, right, _b = L.safe
        pad = L.unit * 0.04
        size = L.fit_figure(self.parts[0], (right - left) * 0.66, L.H * (0.14 if L.H > L.W else 0.24))  # fmt: skip
        ink = L.ink([pal["accent"]])
        fig = L.figure(self.parts[0], size, ink)
        dark = self.quiet([pal["accent"]])
        note = " ".join(self.parts[2:])
        extra = L.lockup(note, right - left - 2 * pad, L.H * 0.1, bold=False, most=2, cap=L.unit * 0.055, ratio=1) if note else None  # fmt: skip
        old_h, at = 0, 0.0
        if len(self.parts) > 1:
            spr, strike = self.struck(self.parts[1], L.fit_figure(self.parts[1], fig.w * 0.5, L.unit * 0.075),
                                      L.ink([dark]), stand_out(pal["accent"], [dark]) or pal["accent"])  # fmt: skip
            old_h, at = spr.h + 1.5 * pad, 0.45
        h = fig.h + 2 * pad
        y = self.place(old_h + h + (extra.h + 1.5 * pad if extra else 0))
        if old_h:
            self.add_block((left, y, left + spr.w + 2 * pad, y + old_h), dark, 0)

            def draw_old(f, _p, t, top=y + 0.75 * pad):
                img = strike((t - 0.3) / 0.3)
                rise(f, Sprite(img, spr.base), left + pad, top, t / 0.3)

            self.add(0.12, 0.6, draw_old)
        y += old_h
        self.add_block((left, y, left + fig.w + 2 * pad, y + h), pal["accent"], at)
        self.add(at + 0.15, RISE, lambda f, p, _t: rise(f, fig, left + pad, y + pad, p))
        if extra:
            box = (left, y + h, left + extra.w + 2 * pad, y + h + extra.h + 1.5 * pad)
            self.add_block(box, dark, at + 0.25)
            self.add_lines(extra, left + pad, y + h + 0.75 * pad, L.ink([dark]), at + 0.4)  # fmt: skip

    # ---- a name ----

    def lower_field(self):
        """The name and the role low on the field; the rest of the frame is a block of the
        accent with the first letter of the name in it, tone on tone, as a monogram."""
        L, g = self.look, self.field[0]
        left, top, right, bottom = L.safe
        pad, wide = L.unit * 0.06, L.W > L.H
        x = L.W * 0.36 + pad if wide else left
        role = L.lockup(self.tail, right - x, (bottom - top) * 0.2, bold=False, most=2, cap=L.unit * 0.09, ratio=1) if self.tail else None  # fmt: skip
        low = role.h + pad if role else 0
        whole = [(w, i > 0) for i, w in enumerate(self.parts[0].split())]
        name = L.lockup(whole, right - x, (bottom - top) * 0.5 - low, most=3, cap=L.unit * 0.3, ratio=1.35)  # fmt: skip
        y = self.place(name.h + low, "bottom")
        box = (0, 0, x - pad, L.H) if wide else (0, 0, L.W, y - pad)
        fill, side = self.band(g), "bottom" if wide else "top"
        if wide or box[3] > L.H * 0.25:
            self.add_block(box, fill, 0.0, 0.4, side)
            room = (box[2] - left - pad, bottom - top) if wide else (right - left, box[3] - top - pad)  # fmt: skip
            sign = monogram(self.parts[0])
            if sign and min(room) > L.unit * 0.2:
                light, chroma, hue = to_oklch(fill)
                tone = from_oklch(light + (-0.09 if light > 0.45 else 0.09), chroma, hue)  # fmt: skip
                size = L.fit_figure(sign, *room)
                spr = L.draw_line(sign, size, tone)
                foot = bottom if wide else box[3] - pad
                self.add(
                    0.15, 0.6, lambda f, p, _t: rise(f, spr, left, foot - spr.h, p)
                )
        ink = L.ink(g)
        self.add_lines(name, x, y, ink, 0.15)
        if role:
            self.add_lines(role, x, y + name.h + pad, ink, 0.35)

    def lower_over(self):
        L, pal = self.look, self.look.pal
        left, _t, right, bottom = L.safe
        pad = L.unit * 0.028
        maxw = (right - left) * 0.72
        name = L.lockup(self.parts[0], maxw, L.H * 0.12, most=1, cap=L.unit * 0.085)
        dark = self.quiet([pal["accent"]])
        role = L.lockup(self.tail, maxw, L.H * 0.08, bold=False, most=1, cap=L.unit * 0.05) if self.tail else None  # fmt: skip
        h = name.h + 2 * pad
        low = role.h + 1.5 * pad if role else 0
        y = self.place(h + low) if self.spec["at"] in ("top", "middle") else bottom - h - low  # fmt: skip
        self.add_block((left, y, left + name.w + 2 * pad, y + h), dark, 0)
        self.add_lines(name, left + pad, y + pad, L.ink([dark]), 0.12)
        if role:
            self.add_block((left, y + h, left + role.w + 2 * pad, y + h + low), pal["accent"], 0.15)  # fmt: skip
            self.add_lines(role, left + pad, y + h + 0.75 * pad, L.ink([pal["accent"]]), 0.28)  # fmt: skip

    # ---- the button ----

    def button(self, maxw, maxh, cap, fill, at_y, line, line_ink, line_back=None):
        """A button that says one thing, and the line under it; everything centred."""
        from PIL import Image, ImageDraw

        L = self.look
        left, _t, right, _b = L.safe
        mid, pad = (left + right) / 2, L.unit * 0.06
        word = L.lockup(self.parts[0], maxw - 2 * pad, maxh - 2 * pad, most=2, cap=cap, ratio=1)  # fmt: skip
        tall = word.h + 2.2 * pad
        full = max(word.w + 2.4 * pad, maxw if self.field is not None else 0)
        gap = L.unit * 0.05
        y = self.place(tall + (gap + line.h if line else 0))
        img = Image.new("RGBA", (round(full), round(tall)), (*fill, 0))
        ImageDraw.Draw(img).rounded_rectangle((0, 0, img.width - 1, img.height - 1), L.unit * 0.035, fill=(*fill, 255))  # fmt: skip
        ink = L.ink([fill])
        flat = img.copy()
        rows = []
        for text, size, base in word.rows:
            spr = L.draw_line(text, size, ink)
            rows.append((spr, (full - spr.w) / 2, 1.1 * pad + base - spr.base))
            paste(flat, spr.img, *rows[-1][1:])

        def draw(f, _p, t):
            if t < 0.75:
                now = img.copy()
                for i, (spr, x, top) in enumerate(rows):
                    rise(now, spr, x, top, (t - 0.15 - 0.08 * i) / RISE)
                cut = now.width * in_out(t / SWEEP)
                paste(f, now.crop((0, 0, max(1, round(cut)), now.height)), mid - full / 2, y)  # fmt: skip
                return
            k = 1 + CTA_PRESS * math.sin(math.pi * clamp((t % 1.5) / 0.5)) ** 2
            big = flat
            if k > 1.0005:
                big = flat.resize((round(flat.width * k), round(flat.height * k)), Image.BICUBIC)  # fmt: skip
            paste(f, big, mid - big.width / 2, y + (tall - big.height) / 2)

        self.add(0.0, 0.75, draw)
        self.alive = True
        if line:
            top = y + tall + gap
            if line_back:
                p2 = L.unit * 0.025
                box = (mid - line.w / 2 - p2, top - p2, mid + line.w / 2 + p2, top + line.h + p2)  # fmt: skip
                self.add_block(box, line_back, 0.35)
            self.add_lines(line, 0, top, line_ink, 0.4, centre=mid)

    def cta_field(self):
        L, g = self.look, self.field[0]
        left, top, right, bottom = L.safe
        wide, high = right - left, bottom - top
        line = L.lockup(self.tail, wide, high * 0.2, bold=False, most=2, cap=L.unit * 0.13, ratio=1) if self.tail else None  # fmt: skip
        self.button(wide, high * 0.6, L.unit * 0.34, self.band(g), None, line, L.ink(g))  # fmt: skip

    def cta_over(self):
        L, pal = self.look, self.look.pal
        left, _t, right, _b = L.safe
        wide = right - left
        dark = self.quiet([pal["accent"]])
        line = L.lockup(self.tail, wide * 0.8, L.H * 0.1, bold=False, most=2, cap=L.unit * 0.065, ratio=1) if self.tail else None  # fmt: skip
        self.button(wide * 0.8, L.H * (0.18 if L.H > L.W else 0.3), L.unit * 0.15, pal["accent"], None,
                    line, L.ink([dark]), dark)  # fmt: skip

    # ---- the logo ----

    def logo_field(self):
        self.sign_off(self.field[0])

    def logo_over(self):
        self.sign_off(None)

    def sign_off(self, g):
        """The logo and a line under it, centred. Without a logo the words are it."""
        from PIL import Image

        L, pal = self.look, self.look.pal
        left, top, right, bottom = L.safe
        wide, mid, pad = right - left, (left + right) / 2, L.unit * 0.05
        words = " ".join(self.parts)
        if self.logo is None:
            if g is None:
                self.title_over()
            else:
                lock = L.lockup(words, wide, (bottom - top) * 0.7, most=3, cap=L.unit * 0.4)  # fmt: skip
                self.add_lines(lock, left, self.place(lock.h), L.ink(g), 0.05)
            return
        big = 1.0 if g is not None else 0.62
        k = min(wide * 0.62 * big / self.logo.width, (bottom - top) * 0.42 * big / self.logo.height)  # fmt: skip
        logo = self.logo.resize((max(1, round(self.logo.width * k)), max(1, round(self.logo.height * k))), Image.LANCZOS)  # fmt: skip
        line = L.lockup(words, wide * (1 if g is not None else 0.7), (bottom - top) * 0.2, most=2,
                        cap=L.unit * (0.14 if g is not None else 0.07), ratio=1) if words else None  # fmt: skip
        h = logo.height + (line.h + pad if line else 0)
        y = self.place(h)
        ink = None
        if g is not None:
            ink = L.ink(g)
        else:  # on footage: one card, its colour the one the logo parts from
            card = pal["dark"] if light_picture(self.logo) else pal["light"]
            w = max(logo.width, line.w if line else 0)
            self.add_block((mid - w / 2 - pad, y - pad, mid + w / 2 + pad, y + h + pad), card, 0)  # fmt: skip
            ink = L.ink([card])

        spr = Sprite(logo, logo.height)
        self.add(0.12, 0.5, lambda f, p, _t: rise(f, spr, mid - logo.width / 2, y, p))
        if line:
            self.add_lines(line, 0, y + logo.height + pad, ink, 0.35, centre=mid)


def light_picture(img):
    """True when a logo's own ink is light (it needs a dark ground)."""
    small = img.convert("RGBA").resize((64, 64))
    seen = [luminance(p[:3]) for p in small.getdata() if p[3] > 128]
    return bool(seen) and sum(seen) / len(seen) > 0.3


# ---------- the video ----------


def ffmpeg(*args):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
        check=True,
    )


def media_info(f):
    import json

    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(f)],
                         capture_output=True, text=True, check=True).stdout  # fmt: skip
    data = json.loads(out)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    dur = float((v or {}).get("duration") or data["format"].get("duration") or 0)
    start = lambda s: float((s or {}).get("start_time") or 0)  # noqa: E731
    return {"video": v is not None, "audio": a is not None, "duration": dur,
            "lead": start(v) - start(a) if v and a else 0.0}  # fmt: skip


def frames_of(scenes, fps):
    """(scene number, time in the scene, True when it looks like the frame before)."""
    start, i = 0.0, 0
    for n, scene in enumerate(scenes):
        for k in range(round((start + scene.d) * fps) - i):
            t = (i + k) / fps - start
            yield n, t, bool(k) and scene.still(t) and scene.still(t - 1 / fps)
        i = round((start + scene.d) * fps)
        start += scene.d


def pipe(scenes, look, fps, mode, args, picture):
    """Every frame of the graphics, piped into ffmpeg; picture(scene number, time) -> Image."""
    proc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", mode,
         "-s", f"{look.W}x{look.H}", "-r", str(fps), "-i", "-", *map(str, args)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    n, drawn, last = 0, 0, None
    try:
        for scene, t, same in frames_of(scenes, fps):
            if last is None or not same:
                last = picture(scene, t).tobytes()
                drawn += 1
            proc.stdin.write(last)
            n += 1
        proc.stdin.close()
    except BrokenPipeError:
        pass
    if proc.wait() != 0:
        fail("ffmpeg could not write the graphics")
    return n, drawn


def render_layer(scenes, look, fps, dest):
    """The graphics alone, transparent: a ProRes 4444 .mov."""
    from PIL import Image

    def picture(n, t):
        frame = Image.new("RGBA", (look.W, look.H), (0, 0, 0, 0))
        scenes[n].draw(frame, t)
        return frame

    return pipe(scenes, look, fps, "rgba",
                ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                 "-qscale:v", "11", "-vendor", "apl0", dest], picture)  # fmt: skip


def swept(old, new, p, side):
    """The new field sweeps over the old frame from one side; both stay solid."""
    W, H = new.size
    x0, y0, x1, y1 = (round(v) for v in grown((0, 0, W, H), p, side))
    out = old.copy()
    if x1 > x0 and y1 > y0:
        out.paste(new.crop((x0, y0, x1, y1)), (x0, y0))
    return out


def render_fields(scenes, look, fps, grounds, dest):
    """The finished video when there is no footage: the scenes on their fields.
    grounds: a colour for each scene (each sweeps over the one before), or one picture
    behind them all."""
    from PIL import Image

    sweeps, ends = ("left", "bottom", "right", "bottom"), {}

    def one(n, t):
        if isinstance(grounds, list):
            frame = Image.new("RGBA", (look.W, look.H), (*grounds[n], 255))
        else:
            frame = grounds.copy()
        scenes[n].draw(frame, t)
        return frame

    def picture(n, t):
        frame = one(n, t)
        if isinstance(grounds, list) and n and t < SWEEP:
            if n - 1 not in ends:
                ends[n - 1] = one(n - 1, scenes[n - 1].d)
            frame = swept(ends[n - 1], frame, (t + 1 / fps) / SWEEP, sweeps[n % 4])
        return frame.convert("RGB")

    return pipe(scenes, look, fps, "rgb24",
                ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                 "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-color_primaries", "bt709",
                 "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart", dest], picture)  # fmt: skip


def background_args(bg, look, total, fps, dim):
    """ffmpeg input args and the filter that makes the background [bg]."""
    W, H = look.W, look.H
    cover = (  # non-square pixels (a camera's 32:27) are made square first
        f"scale=trunc(iw*sar/2)*2:ih,setsar=1,"
        f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
    )
    darken = f",drawbox=c=black@{dim:.2f}:t=fill" if dim > 0 else ""
    if bg.suffix.lower() in PICTURE:
        n = round(total * fps)
        zoom = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
                f"zoompan=z='1+0.08*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s={W}x{H}:fps={fps}")  # fmt: skip
        return [
            "-loop",
            "1",
            "-t",
            f"{total:.3f}",
            "-i",
            bg,
        ], f"[0:v]{zoom}{darken},format=rgb24[bg]"
    info = media_info(bg)
    from prod_uipop import HDR, TO_SDR, transfer

    # a phone's HDR clip (HLG or PQ) is made SDR first: the graphics are SDR, as most posts are watched
    sdr = f"{TO_SDR}," if transfer(bg) in HDR else ""
    hold = max(0.0, total - info["duration"])
    pad = f",tpad=stop_mode=clone:stop_duration={hold + 0.1:.3f}" if hold > 0 else ""
    return (
        ["-i", bg],
        f"[0:v]{sdr}fps={fps},{cover}{pad},trim=duration={total:.3f},setpts=PTS-STARTPTS{darken},format=rgb24[bg]",
    )


def gradient(look, stops):
    """The ramp as a picture, from the top left down to the bottom right, with a little
    noise so that it shows no bands."""
    import numpy as np
    from PIL import Image

    at = np.linspace(0, 1, look.W)[None, :] * 0.25 + np.linspace(0, 1, look.H)[:, None] * 0.75  # fmt: skip
    marks = np.linspace(0, 1, len(stops))
    noise = np.random.default_rng(1).random(at.shape)
    ramp = [np.interp(at, marks, [s[i] for s in stops]) + noise for i in range(3)]
    img = np.clip(np.stack(ramp, axis=2), 0, 255).astype("uint8")
    return Image.fromarray(img).convert("RGBA")


def compose(layer, bg_args, bg_filter, total, dest, audio, lead=0.0):
    """lead: seconds the picture starts after the sound (the picture is moved to 0, so the
    sound is moved by as much, either way)."""
    keep = f"atrim=start={lead:.3f}," if lead > 0 else ""
    late = f",adelay={-lead * 1000:.0f}:all=1" if lead < 0 else ""
    sound = (
        ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "192k",
         "-af", f"{keep}asetpts=PTS-STARTPTS{late},atrim=0:{total:.3f}"]
        if audio
        else []
    )  # fmt: skip
    ffmpeg(*bg_args, "-i", layer, "-filter_complex",
           f"{bg_filter};[bg][1:v]overlay=0:0:format=auto:eof_action=pass,format=yuv420p[out]",
           "-map", "[out]", *sound, "-c:v", "libx264", "-crf", "18", "-preset", "medium",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-t", f"{total:.3f}", "-movflags", "+faststart", dest)  # fmt: skip


def check_sheet(video, scenes, dest, fps, tmp):
    """One frame of every scene (at rest), six to a row."""
    from PIL import Image

    tiles, start = [], 0.0
    for i, s in enumerate(scenes):
        at = max(start, start + min(s.d - s.leaves - 1 / fps, s.settle + 0.15))
        start += s.d
        pic = pathlib.Path(tmp) / f"check{i}.png"
        ffmpeg(
            "-ss",
            f"{at:.3f}",
            "-i",
            video,
            "-frames:v",
            "1",
            "-vf",
            "scale=-2:480",
            pic,
        )
        tiles.append(Image.open(pic).convert("RGB"))
    w, h = tiles[0].size
    cols = min(6, len(tiles))
    rows = math.ceil(len(tiles) / cols)
    sheet = Image.new("RGB", (w * cols, h * rows), (0, 0, 0))
    for i, tile in enumerate(tiles):
        sheet.paste(tile, ((i % cols) * w, (i // cols) * h))
    sheet.save(dest, quality=88)


def calm_place(greys):
    """top, middle or bottom: where the pictures have the least going on. greys: rows of
    0-255 values, any size, the shape of the frame."""
    bands = {"top": (0.13, 0.42), "middle": (0.35, 0.65), "bottom": (0.55, 0.8)}
    busy = dict.fromkeys(bands, 0.0)
    for grey in greys:
        h = len(grey)
        for name, (a, b) in bands.items():
            rows = range(int(a * h), max(int(a * h) + 1, int(b * h) - 1))
            steps = [
                abs(grey[y][x] - grey[y][x + 1]) + abs(grey[y][x] - grey[y + 1][x])
                for y in rows
                for x in range(len(grey[0]) - 1)
            ]
            busy[name] += sum(steps) / len(steps)
    # the middle holds the subject more often than not: it must be clearly calmer
    busy["middle"] *= 1.3
    return min(busy, key=busy.get)


def still_grey(f, W, H):
    """A picture, or the middle of a video, as a small grey copy cut to the frame's shape."""
    from PIL import Image, ImageOps

    if f.suffix.lower() in VIDEO:
        at = media_info(f)["duration"] / 2
        import io

        got = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", str(f), "-frames:v", "1",
                              "-f", "image2pipe", "-c:v", "png", "-"], check=False, capture_output=True)  # fmt: skip
        if not got.stdout:
            return [[0] * 10 for _ in range(10)]
        img = Image.open(io.BytesIO(got.stdout))
    else:
        try:
            img = ImageOps.exif_transpose(Image.open(f))
        except OSError as e:
            fail(f"{f.name}: cannot read this picture ({e})")
    small = ImageOps.fit(img.convert("L"), (90, max(2, round(90 * H / W))))
    data = list(small.getdata())
    return [data[i : i + 90] for i in range(0, len(data), 90)]


def still_picture(f, tmp):
    """A picture as a PNG ffmpeg can loop, the right way up (a phone photo's EXIF)."""
    from PIL import Image, ImageOps

    try:
        img = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
    except OSError as e:
        fail(f"{f.name}: cannot read this picture ({e})")
    dest = pathlib.Path(tmp) / f"bg_{f.stem}.png"
    img.save(dest)
    return dest


def mograph(src, out):
    from PIL import Image

    import prod_layout as pl

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    t0 = time.time()
    aspect = os.environ.get("ASPECT", "9:16").strip() or "9:16"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    W, H = SIZES[aspect]
    fps = int(env_num("FPS", 30, 24, 60))
    dim = env_num("DIM", 0.15, 0, 0.8)
    kit_colour, logo_path, _corner, _size, own_font = pl.brand()
    raw = os.environ.get("ACCENT", "").strip()
    accent = colour(raw, "ACCENT") if raw else (kit_colour or (255, 200, 61))
    script = folder / "mograph.txt"
    if script.is_file():
        scenes = parse(script.read_text(encoding="utf-8-sig"))
    else:
        scenes = from_env(logo_path is not None)
    if not scenes:
        fail(
            "nothing to show: push a mograph.txt (see prod howto mograph), or set TITLE"
        )
    if (
        any(s["kind"] == "logo" for s in scenes)
        and logo_path is None
        and not all(s["parts"] for s in scenes if s["kind"] == "logo")
    ):
        fail(
            "a logo scene needs a brand kit with a logo (prod brand <name> logo.png) or text"
        )
    if src.is_file() and src.suffix.lower() in PICTURE | VIDEO:
        media = [src]  # one file named: that one only
    else:
        media = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in PICTURE | VIDEO
                       and not p.stem.endswith(("_mograph", "_check")) and p.stem != "mograph")  # fmt: skip
    stems = {}
    for p in media:  # sale.jpg and sale.mp4 would both write sale_mograph.mp4
        stems.setdefault(p.stem, []).append(p.name)
    same = [", ".join(n) for n in stems.values() if len(n) > 1]
    if same:
        fail("two backgrounds share a name, rename one: " + "; ".join(same))
    bg_raw = os.environ.get("BG", "").strip().lower() or "blocks"
    plain = None if bg_raw in ("blocks", "gradient") else colour(bg_raw, "BG")
    ink_raw = os.environ.get("INK", "").strip()
    pal = palette(accent, colour(ink_raw, "INK") if ink_raw else None)
    at = os.environ.get("AT", "").strip().lower()
    if not at and media:
        at = calm_place([still_grey(m, W, H) for m in media])
        print(f"the calmest part of the picture: {at} (AT= sets it)", flush=True)
    if at and at not in ("top", "middle", "bottom"):
        fail(f"AT must be top, middle or bottom: {at}")
    for s in scenes:
        if not s["at"] and s["kind"] != "lower":
            s["at"] = at
    look = Look(W, H, type_faces(own_font), pal)
    logo = Image.open(logo_path).convert("RGBA") if logo_path is not None else None
    if logo is not None:
        logo = logo.crop(logo.getchannel("A").getbbox())
    alpha = os.environ.get("ALPHA", "1").strip() not in ("0", "no", "off")
    fields, grounds = None, None
    if not media:
        if bg_raw == "blocks":
            names = plan(scenes, pal, light_picture(logo) if logo else None)
            fields = [([pal[a]], [pal[b]]) for a, b in names]
            grounds = [pal[a] for a, _b in names]
        else:
            stops = [plain] if plain else gradient_stops(accent)
            fields = [(stops, stops)] * len(scenes)
            grounds = gradient(look, stops)
    # the type on its own blocks: for footage, and for the transparent layer
    over = [Scene(s, look, logo) for s in scenes] if media or alpha else []
    cut = bg_raw == "blocks"
    built = over if media else [
        Scene(s, look, logo, field, cut=cut, ahead=0.0 if i else 0.2)
        for i, (s, field) in enumerate(zip(scenes, fields, strict=True))
    ]  # fmt: skip
    for i, (s, b) in enumerate(zip(scenes, built, strict=True), 1):
        need, has = read_time(" ".join(s["parts"])), b.d - b.leaves - 0.3
        if need > has:
            print(f"scene {i} ({s['kind']}): {b.d:g}s is short for its text, give it {need + b.leaves + 0.3:.1f}s", flush=True)  # fmt: skip
    total = sum(s.d for s in built)
    print(f"mograph: {len(built)} scene(s), {total:.1f}s, {W}x{H} at {fps} fps, accent #{''.join(f'{c:02X}' for c in accent)}",
          flush=True)  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        layer = pathlib.Path(tmp) / "layer.mov"
        results = []
        if not media:
            dest = out / "mograph.mp4"
            frames, drawn = render_fields(built, look, fps, grounds, dest)
            results.append(dest)
        if over:
            frames, drawn = render_layer(over, look, fps, layer)
        low = min(look.pairs, default=(21.0, None, None))[0]
        print(
            f"graphics: {frames} frames ({drawn} drawn) in {time.time() - t0:.0f}s, "
            f"lowest text contrast {low:.1f}:1"
            + ("" if low >= READABLE else " (hard to read: change ACCENT, INK or BG)"),
            flush=True,
        )
        if media:
            for m in media:
                bg = still_picture(m, tmp) if m.suffix.lower() in PICTURE else m
                info = (
                    media_info(m)
                    if m.suffix.lower() in VIDEO
                    else {"audio": False, "lead": 0.0, "duration": 0.0}
                )
                # a longer video keeps its length: the graphics end, the video goes on
                length = max(total, info["duration"])
                args, filt = background_args(bg, look, length, fps, dim)
                dest = out / f"{m.stem}_mograph.mp4"
                compose(layer, args, filt, length, dest, info["audio"], info["lead"])
                results.append(dest)
        if alpha:
            (out / "mograph_alpha.mov").write_bytes(layer.read_bytes())
        check_sheet(results[0], built, out / "mograph_check.jpg", fps, tmp)
    for r in results:
        print(f"-> {r.name}", flush=True)
    print(f"done in {time.time() - t0:.0f}s", flush=True)
