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
  title   the first part big, revealed line by line under a bar that grows; the rest smaller
  words   the words pop in one by one (split by |, else by spaces)
  number  a number counts up inside a ring that draws itself (50%, 1,200+, ฿99); a label under it
  price   the old price (second part) is struck through, then the new one springs in on a badge
  lower   a name and a role slide in at the bottom left (a lower third)
  cta     a button grows, then gently pulses; a smaller line under it
  logo    the brand logo springs in with a light passing over it; a line under it
Without mograph.txt, TITLE ('headline|sub'), PRICE ('new|old'), CTA ('button|line')
make the scenes, then the logo when the brand kit has one.

Behind the graphics: each pushed picture (a slow zoom) or video (its own sound kept;
held on its last frame when shorter, kept whole when longer: the graphics end first)
gets its own <name>_mograph.mp4, dimmed by DIM;
with none, one mograph.mp4 on BG.

Settings:
  ASPECT=9:16    9:16, 1:1, 4:5 or 16:9 (1080 px on the short side)
  BG=gradient    gradient (from the accent, dark), or a colour like #101820
  ACCENT=#..     the bar, badge and button colour (else the brand COLOR, else #FFC83D)
  INK=#..        the text colour (else white, or black on a light BG)
  AT=middle      where the scenes sit: top, middle or bottom (a line's own @ wins; a lower
                 third stays low); top keeps a product in the middle of the picture in view
  DIM=0.35       how much a picture or video behind is darkened (0-0.8)
  FPS=30         frames a second (24-60)
  ALPHA=1        also mograph_alpha.mov: the graphics alone, transparent (ProRes 4444),
                 to lay over your own footage in Final Cut Pro (0: not made)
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
OUT = 0.35  # seconds each scene takes to leave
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


# ---------- drawing ----------


class Look:
    """Sizes, colours and fonts for one frame size."""

    def __init__(self, W, H, fonts, accent, ink, soft, shadow):
        self.W, self.H, self.fonts = W, H, fonts
        self.unit = min(W, H)
        self.accent, self.ink, self.soft, self.shadow = accent, ink, soft, shadow
        self.cache = {}

    def text(self, text, size, fill, bold=True, maxw=None, most=3):
        """Text lines as one RGBA sprite (centred), with a soft shadow on footage."""
        from PIL import Image, ImageDraw, ImageFilter

        key = (text, size, fill, bold, maxw, most)
        if key in self.cache:
            return self.cache[key]
        maxw = maxw or self.W * 0.84
        while True:
            face = self.fonts.face(size, bold)
            lines = self.fonts.pl.wrap(text, face, maxw) or [""]
            if (
                len(lines) <= most and max(face.width(x) for x in lines) <= maxw
            ) or size < 24:
                break
            size = int(size * 0.9)
        lines = lines[:most]
        top, bottom = face.ink("".join(lines) or "ก")
        gap = face.size * 1.18
        pad = int(face.size * 0.25)
        w = int(max(face.width(x) for x in lines)) + 2 * pad
        h = int(gap * (len(lines) - 1) - top + bottom) + 2 * pad
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for i, line in enumerate(lines):
            x = (w - face.width(line)) / 2
            face.draw(d, x, pad - top + i * gap, line, (*fill, 255))
        if self.shadow:
            a = img.getchannel("A").filter(ImageFilter.GaussianBlur(face.size * 0.08))
            under = Image.new("RGBA", img.size, (0, 0, 0, 0))
            under.putalpha(a.point(lambda v: int(v * 0.55)))
            under.alpha_composite(img)
            img = under
        self.cache[key] = img
        return img

    def pill(self, w, h, fill, radius=None):
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
        r = int(h / 2 if radius is None else radius)
        ImageDraw.Draw(img).rounded_rectangle(
            (0, 0, img.width - 1, img.height - 1), r, fill=(*fill, 255)
        )
        return img


def put(frame, img, cx, cy, scale=1.0, alpha=1.0):
    """img centred at (cx, cy), scaled and faded; may hang off the frame."""
    from PIL import Image

    if alpha <= 0.003 or scale <= 0.01:
        return
    if abs(scale - 1) > 0.002:
        img = img.resize(
            (max(1, round(img.width * scale)), max(1, round(img.height * scale))),
            Image.BILINEAR,
        )
    if alpha < 0.997:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    x, y = round(cx - img.width / 2), round(cy - img.height / 2)
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(img.width, frame.width - x), min(img.height, frame.height - y)
    if right > left and bottom > top:
        frame.alpha_composite(img.crop((left, top, right, bottom)), (x + left, y + top))


def reveal(frame, img, cx, top, p):
    """img rises into a window at `top` (a line revealed from below), p 0..1."""
    if p <= 0:
        return
    shift = round((1 - out_cubic(p)) * img.height)
    part = img.crop((0, 0, img.width, img.height - shift))
    if part.height > 0:
        put(frame, part, cx, top + shift + part.height / 2)


def centre_y(scene, look):
    return {"top": 0.27, "bottom": 0.7}.get(scene["at"], 0.5) * look.H


def ink_on(c):
    lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    return (20, 20, 22) if lum > 150 else (255, 255, 255)


class Scene:
    def __init__(self, spec, look, logo):
        self.kind, self.parts, self.d = spec["kind"], spec["parts"], spec["length"]
        self.look, self.cy = look, centre_y(spec, look)
        self.logo = logo
        self.settle = {"title": 0.9, "words": self.d - OUT - 0.05, "number": 1.6,
                       "price": 1.4, "lower": 0.9, "cta": None, "logo": 1.3}[self.kind]  # fmt: skip
        self.at = spec["at"]
        self._shift = None
        self._rows = None
        self.count = clamp(self.d - OUT - 0.35, 0.3, 1.2)  # a short scene counts faster
        if self.kind == "number":
            self.settle = min(self.d - OUT, 0.15 + self.count + 0.35)
        if self.kind == "number" and not count_parts(self.parts[0]):
            self.kind = "title"  # nothing to count
            self.settle = 0.9
        self.pace = 1.0  # moves at their own speed; a short scene plays them faster
        if self.kind in ("title", "price", "lower", "logo"):
            self.pace = clamp((self.d - OUT - 0.1) / self.settle, 0.3, 1.0)
            self.settle *= self.pace

    def still(self, t):
        """True when this frame looks like the one before (no need to draw it again)."""
        return self.settle is not None and self.settle <= t < self.d - OUT

    def inside(self):
        """How far to move the scene up or down so it stays in the frame: measured once,
        at rest, so the whole scene moves together (no jumps while it animates)."""
        from PIL import Image

        if self._shift is None:
            # twice as tall: a part below the frame is measured too (top parts start inside)
            layer = Image.new("RGBA", (self.look.W, self.look.H * 2), (0, 0, 0, 0))
            getattr(self, "draw_" + self.kind)(
                layer, max(0.0, self.d - OUT - 0.01) / self.pace
            )
            box = layer.getchannel("A").getbbox()
            edge = self.look.H * 0.04
            self._shift = 0.0
            if box and box[3] > self.look.H - edge:
                self._shift = (self.look.H - edge) - box[3]
            if box and box[1] + self._shift < edge:
                self._shift = edge - box[1]
        return self._shift

    def draw(self, frame, t):
        from PIL import Image

        shift = self.inside()
        # a scene moved up is drawn on a taller canvas, so the part below the frame comes along
        layer = Image.new(
            "RGBA", (frame.width, frame.height * (2 if shift < 0 else 1)), (0, 0, 0, 0)
        )
        getattr(self, "draw_" + self.kind)(layer, t / self.pace)
        leave = in_cubic((t - (self.d - OUT)) / OUT)
        move = leave * self.look.H * 0.04 - shift
        if abs(move) > 0.01:
            layer = layer.transform(
                layer.size, Image.AFFINE, (1, 0, 0, 0, 1, move), Image.BILINEAR
            )
        if layer.height != frame.height:
            layer = layer.crop((0, 0, frame.width, frame.height))
        if leave > 0:
            layer.putalpha(layer.getchannel("A").point(lambda v: int(v * (1 - leave))))
        frame.alpha_composite(layer)

    # ---- the kinds ----

    def draw_title(self, f, t):
        L = self.look
        head = L.text(self.parts[0], int(L.unit * 0.145), L.ink)
        subs = (
            [L.text(" ".join(self.parts[1:]), int(L.unit * 0.068), L.soft, bold=False)]
            if len(self.parts) > 1
            else []
        )
        gap = L.unit * 0.03
        bar_h = L.unit * 0.012
        total = bar_h + gap + head.height + sum(gap + s.height for s in subs)
        y = self.cy - total / 2
        bar_w = L.unit * 0.22 * out_cubic(t / 0.45)
        if bar_w > 1:
            put(f, L.pill(bar_w, bar_h, L.accent), L.W / 2, y + bar_h / 2)
        y += bar_h + gap
        reveal(f, head, L.W / 2, y, (t - 0.1) / 0.5)
        y += head.height
        for i, s in enumerate(subs):
            y += gap
            reveal(f, s, L.W / 2, y, (t - 0.3 - 0.12 * i) / 0.5)
            y += s.height

    def word_rows(self):
        """Where each word sits: up to 4 short words one under another, more words in
        rows across; the size shrinks until they all fit (kept after the first frame)."""
        if self._rows is None:
            L = self.look
            words = self.parts if len(self.parts) > 1 else self.parts[0].split()
            size, maxw, maxh = int(L.unit * 0.17), L.W * 0.84, L.H * 0.8
            while True:
                sprites = [L.text(w, size, L.accent if i % 2 else L.ink, most=1)
                           for i, w in enumerate(words)]  # fmt: skip
                gap = size * 0.25
                if len(words) <= 4:
                    rows = [[i] for i in range(len(words))]
                else:
                    rows, width = [[]], 0.0
                    for i, s in enumerate(sprites):
                        if rows[-1] and width + gap + s.width > maxw:
                            rows.append([])
                            width = 0.0
                        width += (gap if rows[-1] else 0) + s.width
                        rows[-1].append(i)
                heights = [max(sprites[i].height for i in r) for r in rows]
                if sum(heights) <= maxh or size < 30:
                    break
                size = int(size * 0.85)
            y = self.cy - sum(heights) / 2
            places = [None] * len(words)
            for r, h in zip(rows, heights, strict=True):
                width = sum(sprites[i].width for i in r) + gap * (len(r) - 1)
                x = L.W / 2 - width / 2
                for i in r:
                    places[i] = (x + sprites[i].width / 2, y + h / 2)
                    x += sprites[i].width + gap
                y += h
            self._rows = (sprites, places)
        return self._rows

    def draw_words(self, f, t):
        sprites, places = self.word_rows()
        step = min(
            0.45, max(0.02, (self.d - OUT - 0.45) / max(1, len(sprites)))
        )  # all in before it leaves
        for i, (s, (x, y)) in enumerate(zip(sprites, places, strict=True)):
            local = t - i * step
            if local > 0:
                put(
                    f,
                    s,
                    x,
                    y,
                    scale=0.55 + 0.45 * spring(local),
                    alpha=clamp(local / 0.12),
                )

    def draw_number(self, f, t):
        from PIL import Image, ImageDraw

        L = self.look
        parts = count_parts(self.parts[0])
        p = in_out((t - 0.15) / self.count)
        r = L.unit * 0.3
        size = int(2 * r + L.unit * 0.04)
        ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(ring)
        box = (L.unit * 0.02, L.unit * 0.02, size - L.unit * 0.02, size - L.unit * 0.02)
        width = max(4, int(L.unit * 0.018))
        d.ellipse(box, outline=(*L.soft, 70), width=width)
        if p > 0:
            d.arc(box, -90, -90 + 360 * p, fill=(*L.accent, 255), width=width)
        label = (
            L.text(" ".join(self.parts[1:]), int(L.unit * 0.065), L.soft, bold=False)
            if len(self.parts) > 1
            else None
        )
        y = self.cy - (label.height + L.unit * 0.04 if label else 0) / 2
        put(
            f,
            ring,
            L.W / 2,
            y,
            scale=0.85 + 0.15 * out_cubic(t / 0.4),
            alpha=clamp(t / 0.25),
        )
        num = L.text(
            show_count(parts, p), int(L.unit * 0.17), L.ink, most=1, maxw=2 * r * 0.72
        )
        put(f, num, L.W / 2, y, alpha=clamp(t / 0.25))
        if label:
            put(
                f,
                label,
                L.W / 2,
                y + r + L.unit * 0.04 + label.height / 2,
                alpha=clamp((t - min(0.9, self.count * 0.6)) / 0.25),
            )

    def draw_price(self, f, t):
        from PIL import ImageDraw

        L = self.look
        new = L.text(self.parts[0], int(L.unit * 0.18), ink_on(L.accent), most=1)
        badge = L.pill(
            new.width + L.unit * 0.08,
            new.height + L.unit * 0.03,
            L.accent,
            radius=L.unit * 0.04,
        )
        badge.alpha_composite(
            new, ((badge.width - new.width) // 2, (badge.height - new.height) // 2)
        )
        old = (
            L.text(self.parts[1], int(L.unit * 0.09), L.soft, most=1)
            if len(self.parts) > 1
            else None
        )
        gap = L.unit * 0.03
        total = badge.height + (old.height + gap if old else 0)
        y = self.cy - total / 2
        if old:
            old = old.copy()
            strike = out_cubic((t - 0.25) / 0.35)
            if strike > 0:
                d = ImageDraw.Draw(old)
                box = old.getchannel("A").getbbox() or (0, 0, old.width, old.height)
                mid = (box[1] + box[3]) / 2  # through the middle of the digits
                d.line((old.width * 0.08, mid, old.width * (0.08 + 0.84 * strike), mid),
                       fill=(*L.accent, 255), width=max(3, int(L.unit * 0.008)))  # fmt: skip
            put(f, old, L.W / 2, y + old.height / 2, alpha=clamp(t / 0.2))
            y += old.height + gap
        local = t - (0.55 if old else 0.1)
        if local > 0:
            put(
                f,
                badge,
                L.W / 2,
                y + badge.height / 2,
                scale=0.5 + 0.5 * spring(local),
                alpha=clamp(local / 0.1),
            )
        if len(self.parts) > 2:
            note = L.text(
                " ".join(self.parts[2:]), int(L.unit * 0.06), L.soft, bold=False
            )
            put(
                f,
                note,
                L.W / 2,
                y + badge.height + gap + note.height / 2,
                alpha=clamp((local - 0.4) / 0.3),
            )

    def draw_lower(self, f, t):
        L = self.look
        name = L.text(self.parts[0], int(L.unit * 0.075), L.ink, most=1, maxw=L.W * 0.7)
        role = (
            L.text(
                " ".join(self.parts[1:]),
                int(L.unit * 0.05),
                L.soft,
                bold=False,
                most=1,
                maxw=L.W * 0.7,
            )
            if len(self.parts) > 1
            else None
        )
        h = name.height + (role.height if role else 0)
        left = L.W * 0.07 + L.unit * 0.03
        bottom = {"top": L.H * 0.14 + h, "middle": self.cy + h / 2}.get(
            self.at, L.H * (0.86 if L.H > L.W else 0.88)
        )
        bar = L.pill(L.unit * 0.012, h * out_cubic(t / 0.35), L.accent)
        if bar.height > 1:
            put(f, bar, L.W * 0.07, bottom - h + bar.height / 2)
        p = out_cubic((t - 0.15) / 0.5)
        slide = (1 - p) * L.unit * 0.08
        put(
            f,
            name,
            left + name.width / 2 - slide,
            bottom - h + name.height / 2,
            alpha=p,
        )
        if role:
            q = out_cubic((t - 0.3) / 0.5)
            put(
                f,
                role,
                left + role.width / 2 - (1 - q) * L.unit * 0.08,
                bottom - role.height / 2,
                alpha=q,
            )

    def draw_cta(self, f, t):
        L = self.look
        word = L.text(
            self.parts[0], int(L.unit * 0.1), ink_on(L.accent), most=1, maxw=L.W * 0.7
        )
        w, h = word.width + L.unit * 0.12, word.height + L.unit * 0.04
        grow = spring(t, 9, 12)
        pulse = 1 + 0.035 * math.sin(2 * math.pi * 1.4 * (t - 0.9)) if t > 0.9 else 1
        button = L.pill(max(h, w * clamp(grow, 0, 1.2)), h, L.accent)
        if (
            grow > 0.6 and button.width >= word.width
        ):  # the word once the button can hold it
            button.alpha_composite(
                word,
                ((button.width - word.width) // 2, (button.height - word.height) // 2),
            )
        line = (
            L.text(" ".join(self.parts[1:]), int(L.unit * 0.062), L.ink, bold=False)
            if len(self.parts) > 1
            else None
        )
        y = self.cy - (line.height + L.unit * 0.03 if line else 0) / 2
        put(f, button, L.W / 2, y, scale=pulse, alpha=clamp(t / 0.12))
        if line:
            put(
                f,
                line,
                L.W / 2,
                y + h / 2 + L.unit * 0.03 + line.height / 2,
                alpha=clamp((t - 0.5) / 0.3),
            )

    def draw_logo(self, f, t):
        from PIL import Image, ImageChops

        L = self.look
        if self.logo is None:  # no logo: the words are the sign-off, big
            line = L.text(" ".join(self.parts), int(L.unit * 0.13), L.ink)
            put(
                f,
                line,
                L.W / 2,
                self.cy,
                scale=0.6 + 0.4 * spring(t),
                alpha=clamp(t / 0.15),
            )
            return
        line = (
            L.text(" ".join(self.parts), int(L.unit * 0.065), L.ink, bold=False)
            if self.parts
            else None
        )
        y = self.cy
        if self.logo is not None:
            logo = self.logo
            sweep = (t - 0.55) / 0.6
            if (
                0 < sweep < 1
            ):  # a band of light passing over the logo, only where it has ink
                band = Image.new("L", logo.size, 0)
                x0 = int((sweep * 1.6 - 0.3) * logo.width)
                for i in range(int(logo.width * 0.18)):
                    x = x0 + i
                    v = int(130 * math.sin(math.pi * i / (logo.width * 0.18)))
                    for yy in range(0, logo.height, 2):
                        xx = x - int(yy * 0.35)
                        if 0 <= xx < logo.width:
                            band.putpixel((xx, yy), v)
                            if yy + 1 < logo.height:
                                band.putpixel((xx, yy + 1), v)
                band = ImageChops.multiply(band, logo.getchannel("A"))
                white = Image.new("RGBA", logo.size, (255, 255, 255, 0))
                white.putalpha(band)
                logo = logo.copy()
                logo.alpha_composite(white)
            if line:
                y -= (line.height + L.unit * 0.04) / 2
            put(f, logo, L.W / 2, y, scale=0.6 + 0.4 * spring(t), alpha=clamp(t / 0.15))
            y += logo.height / 2 + L.unit * 0.04
        if line:
            top = y if self.logo is not None else self.cy - line.height / 2
            put(f, line, L.W / 2, top + line.height / 2, alpha=clamp((t - 0.45) / 0.35))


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


def render_layer(scenes, look, fps, dest):
    """Every frame of the graphics, transparent, piped into a ProRes 4444 .mov."""
    from PIL import Image

    W, H = look.W, look.H
    total = sum(s.d for s in scenes)
    n = round(total * fps)
    proc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
         "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "prores_ks", "-profile:v", "4444",
         "-pix_fmt", "yuva444p10le", "-qscale:v", "11", "-vendor", "apl0", str(dest)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    start, i, last, drawn = 0.0, 0, None, 0
    try:
        for scene in scenes:
            frames = round((start + scene.d) * fps) - i
            for k in range(frames):
                t = (i + k) / fps - start
                if last is None or not (
                    k and scene.still(t) and scene.still(t - 1 / fps)
                ):
                    frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    scene.draw(frame, t)
                    last = frame.tobytes()
                    drawn += 1
                proc.stdin.write(last)
            i += frames
            start += scene.d
            last = None
        proc.stdin.close()
    except BrokenPipeError:
        pass
    if proc.wait() != 0:
        fail("ffmpeg could not write the graphics")
    return n, drawn


def background_args(bg, look, total, fps, dim, plain):
    """ffmpeg input args and the filter that makes the background [bg]."""
    W, H = look.W, look.H
    if bg is None:
        return [
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x{plain:06x}:s={W}x{H}:r={fps}:d={total:.3f}",
        ], "[0:v]format=rgb24[bg]"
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


def gradient(look, accent, dest):
    """A dark vertical gradient from the accent colour, as a picture."""
    from PIL import Image

    top = tuple(int(c * 0.32) for c in accent)
    bottom = tuple(int(c * 0.1) for c in accent)
    col = Image.new("RGB", (1, 256))
    for y in range(256):
        p = y / 255
        col.putpixel(
            (0, y),
            tuple(int(a + (b - a) * p) for a, b in zip(top, bottom, strict=True)),
        )
    col.resize((look.W, look.H), Image.BICUBIC).save(dest)
    return dest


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
        rest = s.settle if s.settle is not None else 1.0
        at = max(start, start + min(s.d - OUT - 1 / fps, rest + 0.15))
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
    from prod_uipop import Fonts

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    t0 = time.time()
    aspect = os.environ.get("ASPECT", "9:16").strip() or "9:16"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    W, H = SIZES[aspect]
    fps = int(env_num("FPS", 30, 24, 60))
    dim = env_num("DIM", 0.35, 0, 0.8)
    kit_colour, logo_path, _corner, _size, _font = pl.brand()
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
    bg_raw = os.environ.get("BG", "gradient").strip() or "gradient"
    plain = None if bg_raw == "gradient" else colour(bg_raw, "BG")
    ink_raw = os.environ.get("INK", "").strip()
    if ink_raw:
        ink = colour(ink_raw, "INK")
    else:
        ink = ink_on(plain) if plain and not media else (255, 255, 255)
    # the smaller lines: a softer ink on a plain background; on footage the ink itself
    # (with its shadow), as a grey line is lost on a bright picture
    soft = (
        ink
        if media
        else tuple(int(c * 0.78 + (128 if sum(ink) < 300 else 0) * 0.22) for c in ink)
    )
    at = os.environ.get("AT", "middle").strip().lower() or "middle"
    if at not in ("top", "middle", "bottom"):
        fail(f"AT must be top, middle or bottom: {at}")
    for s in scenes:
        if not s["at"] and s["kind"] != "lower":
            s["at"] = at
    look = Look(W, H, Fonts(), accent, ink, soft, shadow=bool(media))
    logo = None
    if logo_path is not None:
        logo = Image.open(logo_path).convert("RGBA")
        k = min(look.W * 0.5 / logo.width, look.H * 0.22 / logo.height)
        logo = logo.resize(
            (max(1, round(logo.width * k)), max(1, round(logo.height * k))),
            Image.LANCZOS,
        )
    built = [Scene(s, look, logo) for s in scenes]
    total = sum(s.d for s in built)
    print(f"mograph: {len(built)} scene(s), {total:.1f}s, {W}x{H} at {fps} fps, accent #{''.join(f'{c:02X}' for c in accent)}",
          flush=True)  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        layer = pathlib.Path(tmp) / "layer.mov"
        frames, drawn = render_layer(built, look, fps, layer)
        print(
            f"graphics: {frames} frames ({drawn} drawn) in {time.time() - t0:.0f}s",
            flush=True,
        )
        results = []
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
                args, filt = background_args(bg, look, length, fps, dim, 0)
                dest = out / f"{m.stem}_mograph.mp4"
                compose(layer, args, filt, length, dest, info["audio"], info["lead"])
                results.append(dest)
        else:
            if plain is None:
                pic = gradient(look, accent, pathlib.Path(tmp) / "bg.png")
                args, filt = background_args(pic, look, total, fps, 0, 0)
            else:
                args, filt = background_args(
                    None,
                    look,
                    total,
                    fps,
                    0,
                    (plain[0] << 16) | (plain[1] << 8) | plain[2],
                )
            dest = out / "mograph.mp4"
            compose(layer, args, filt, total, dest, False)
            results.append(dest)
        if os.environ.get("ALPHA", "1").strip() not in ("0", "no", "off"):
            (out / "mograph_alpha.mov").write_bytes(layer.read_bytes())
        check_sheet(results[0], built, out / "mograph_check.jpg", fps, tmp)
    for r in results:
        print(f"-> {r.name}", flush=True)
    print(f"done in {time.time() - t0:.0f}s", flush=True)
