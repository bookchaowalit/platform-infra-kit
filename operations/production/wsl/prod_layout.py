"""prod-ai layout: posters, social posts, banners and carousels from pictures
and Thai text, laid out with the brand kit (offline, no GPU).

  prod-ai layout <project-folder> <out>

Every picture in the project becomes a design with the text below. Pictures
are cropped around faces, or around the busiest part when there are none; a
cut-out (PNG with a transparent background, from prod ai rmbg) is placed
whole on a colour taken from it. The accent colour (price, button) is taken
from the picture too, unless ACCENT is given. Text is set in the brand font
(prod brand) or Kanit (SIL Open Font License), Thai lines break between
words.

Settings (prod layout <project> KEY=VALUE):
  TITLE='text'     big headline; | starts a new line
  SUB='text'       a line or two under it
  PRICE='199.-'    a price tag in the accent colour
  CTA='text'       a button, e.g. 'สั่งซื้อ LINE @shop'
  INFO='text'      small print: date, place, contact
  SIZE=post        one or more, comma-separated: post (1080x1350, 4:5),
                   square (1080x1080), story (1080x1920), wide (1920x1080),
                   cover (1640x624, Facebook page cover), A5, A4, A3, A2
                   (portrait print at 300 dpi; add -l for landscape, e.g.
                   A4-l), or WxH in pixels, e.g. 1200x628
  STYLE=overlay    overlay (text on the picture over a dark fade), split
                   (picture and a colour panel for the text) or frame
                   (picture inset on a light background, text below)
  WHOLE=0          frame: 1 shows the whole picture, nothing cut off (artwork for sale;
                   see-through parts come out white). Other styles and a carousel stay as they are
  TEXT_POS=auto    overlay: where the text goes, auto (the calmer side),
                   top or bottom (left or right on wide sizes)
  ALIGN=auto       left or center (auto: left on wide sizes, else center)
  FOCUS=auto       crop: auto, center, top, bottom, left or right
  ACCENT=#RRGGBB   price, button and line colour (default: from the picture;
                   first: the first picture's, on every design of a series)
  BG=#RRGGBB       panel or background colour (default: from the picture)
  COLOR=#RRGGBB    text colour on pictures (default: the brand's, else white)
  CAROUSEL=0       1: all pictures are pages of one post, in name order: the
                   text goes on the first page, every page gets page dots
  BRAND=<name>     brand kit in ~/art/brand/<name>/ (default: "default" if it
                   exists); LOGO=0 leaves the logo out, LOGO_POS=tr|tl|br|bl
  ONLY='<glob>'    only matching picture names

Different text per picture, or text-only pages: push a pages.txt, blocks
split by a line of ---, each line 'key: value' with the keys title, sub,
price, cta, info, image (a picture's file name; leave it out for a page of
text on a colour) and style. More than one block makes a carousel.

With no picture and no pages.txt, TITLE alone gives a page of text.

Output per design and size: <name>_<size>.jpg (PNG for print sizes, 3 mm
bleed included, and the print-shop files from prod print in print/),
layout_sheet.jpg (every design side by side) and layout.txt (sizes, colours,
contrast and warnings: text too small for a phone, a picture enlarged too
much).
"""

import colorsys
import fnmatch
import functools
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

from prod_ai import IMAGE, MODELS, fetch_model

KANIT_URL = (
    "https://raw.githubusercontent.com/google/fonts/"
    "ce1dc756e1fdd58eec3dfa6a1955786a2a311868/ofl/kanit/"
)
KANIT = {
    "Kanit-Bold.ttf": "5dec5b080dab13de9d2295437c0ff3ec05c9e75587dfc31358c005eb4efa5e70",
    "Kanit-SemiBold.ttf": "67e64baf1a7e6e076435518ff0e6bf25c4d74b98143cd1a2688db906c0abce11",
    "Kanit-Regular.ttf": "27170c049660b2f962d3ed28441fd20f4c743503ca031fec9c2b4542d6c52736",
    "OFL.txt": "eb998cc5a685b240cdb46a0b5747e70334c8c57bbd7b1f6b044d75719358df67",
}
SCREEN = {
    "post": (1080, 1350),
    "square": (1080, 1080),
    "story": (1080, 1920),
    "wide": (1920, 1080),
    "cover": (1640, 624),
}
PAPER = {"A5": (148, 210), "A4": (210, 297), "A3": (297, 420), "A2": (420, 594)}
DPI = 300
BLEED_MM = 3
SAFE = {  # top, bottom, left, right: share of the side kept free of text and logo
    "story": (0.12, 0.2, 0, 0),  # app buttons, name and caption
    "cover": (0.06, 0.06, 0.13, 0.13),  # phones show the middle only
}
MAX_PAGES = 30
THAI = re.compile("[฀-๿]")
WHITE, INK = (255, 255, 255), (20, 20, 22)


def fail(msg):
    sys.exit(f"layout: {msg}")


def hex_rgb(raw, key):
    raw = raw.strip()
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"{key} must look like #RRGGBB: {raw}")
    return tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))


def env_colour(key):
    raw = os.environ.get(key, "").strip()
    return hex_rgb(raw, key) if raw else None


def env_choice(key, default, allowed):
    v = os.environ.get(key, "").strip().lower() or default
    if v not in allowed:
        fail(f"{key}={v}: give one of {', '.join(allowed)}")
    return v


# ---------- sizes ----------


def sizes():
    """[(label, W, H, bleed_px, print_name or None)] from SIZE."""
    out = []
    for raw in (os.environ.get("SIZE", "") or "post").split(","):
        name = raw.strip()
        if not name:
            continue
        low = name.lower()
        m = re.fullmatch(r"(a[2-5])(-l)?", low)
        if low in SCREEN:
            out.append((low, *SCREEN[low], 0, None))
        elif m:
            paper = m.group(1).upper()
            w, h = PAPER[paper]
            if m.group(2):
                w, h = h, w
            b = round(BLEED_MM / 25.4 * DPI)
            px = lambda mm: round(mm / 25.4 * DPI)  # noqa: E731
            out.append(
                (paper + (m.group(2) or ""), px(w) + 2 * b, px(h) + 2 * b, b, paper)
            )
        elif m := re.fullmatch(r"(\d{3,5})x(\d{3,5})", low):
            w, h = int(m.group(1)), int(m.group(2))
            if not (200 <= w <= 8000 and 200 <= h <= 8000):
                fail(f"SIZE={name}: each side 200-8000 pixels")
            out.append((low, w, h, 0, None))
        else:
            fail(
                f"SIZE={name}: give post, square, story, wide, cover, A5-A2 "
                "(A4-l for landscape) or WxH pixels"
            )
    if not out or len(out) > 8:
        fail("SIZE: give 1 to 8 sizes")
    return out


# ---------- brand and fonts ----------


def kanit(name):
    return fetch_model(MODELS / "fonts" / "kanit" / name, KANIT_URL + name, KANIT[name])


def brand():
    """(text colour or None, logo path or None, logo corner, logo size, font path or None)."""
    root = pathlib.Path(os.environ.get("PROD_ROOT", pathlib.Path.home() / "art"))
    name = os.environ.get("BRAND", "").strip() or "default"
    d = root / "brand" / name
    kit = {"COLOR": "", "LOGO_POS": "tr", "LOGO_SIZE": "0.16"}
    if not d.is_dir():
        if name != "default":
            fail(
                f"no brand kit {d} (add one with: prod brand {name} <logo.png> [font.ttf])"
            )
        print("brand: none (no ~/art/brand/default)")
        return None, None, "tr", 0.16, None
    env = d / "brand.env"
    for line in env.read_text().splitlines() if env.exists() else []:
        k, _, v = line.partition("=")
        if k in kit and v.strip():
            kit[k] = v.strip().strip("'\"")
    colour = hex_rgb(kit["COLOR"], "brand COLOR") if kit["COLOR"] else None
    fonts = sorted(
        (p for p in d.iterdir() if p.suffix.lower() in (".ttf", ".otf")),
        key=lambda p: p.stat().st_mtime,
    )
    logo = d / "logo.png"
    use_logo = logo.is_file() and os.environ.get("LOGO", "1") != "0"
    print(f"brand: {name}" + (f" (font {fonts[-1].name})" if fonts else ""))
    try:
        size = min(0.4, max(0.05, float(kit["LOGO_SIZE"])))
    except ValueError:
        size = 0.16
    return (
        colour,
        logo if use_logo else None,
        kit["LOGO_POS"],
        size,
        fonts[-1] if fonts else None,
    )


@functools.lru_cache
def charset(path):
    """Code points a font has (from fontconfig), for falling back to Kanit."""
    out = subprocess.run(
        ["fc-query", "-f", "%{charset}", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    have = set()
    for part in out.split():
        a, _, b = part.partition("-")
        have.update(range(int(a, 16), int(b or a, 16) + 1))
    return frozenset(have)


class Face:
    """A font at one size; characters the brand font lacks are drawn in Kanit."""

    def __init__(self, path, size, fallback):
        from PIL import ImageFont

        size = max(8, int(size))
        load = lambda p: ImageFont.truetype(
            str(p), size, layout_engine=ImageFont.Layout.RAQM
        )  # noqa: E731
        self.size = size
        self.fonts = [load(path)]
        self.have = None
        if fallback and pathlib.Path(path) != pathlib.Path(fallback):
            self.fonts.append(load(fallback))
            self.have = charset(path)

    def runs(self, text):
        if self.have is None:
            return [(text, self.fonts[0])]
        parts = []
        for ch in text:
            if ch.isspace() or unicodedata.category(ch).startswith("M"):
                i = parts[-1][1] if parts else 0
            else:
                i = 0 if ord(ch) in self.have else 1
            if parts and parts[-1][1] == i:
                parts[-1][0] += ch
            else:
                parts.append([ch, i])
        return [(t, self.fonts[i]) for t, i in parts]

    def width(self, text):
        return sum(f.getlength(t) for t, f in self.runs(text))

    def ink(self, text):
        """Highest and lowest ink, relative to the baseline (top < 0)."""
        top, bottom = -0.7 * self.size, 0.1 * self.size
        for t, f in self.runs(text):
            if t.strip():
                box = f.getbbox(t, anchor="ls")
                top, bottom = min(top, box[1]), max(bottom, box[3])
        return top, bottom

    def draw(self, d, x, y, text, fill):
        for t, f in self.runs(text):
            d.text((x, y), t, font=f, fill=fill, anchor="ls")
            x += f.getlength(t)


# ---------- text ----------


def tokens(line):
    """Words and spaces; Thai is split into words (pythainlp), so lines break
    between them."""
    out = []
    for part in re.split(r"(\s+)", line):
        if not part:
            continue
        if part.isspace():
            out.append(" ")
        elif THAI.search(part):
            from pythainlp.tokenize import word_tokenize

            for t in word_tokenize(part, engine="newmm", keep_whitespace=False):
                if out and out[-1] != " " and len(t) == 1 and THAI.match(t):
                    out[-1] += t  # a lone letter belongs to its neighbour
                else:
                    out.append(t)
        else:
            out.append(part)
    return out


def japanese(words):
    """The same with Japanese, which has no spaces, cut between its letters: never before a closing sign or a small letter."""
    for t in words:
        yield from re.findall(r"[「『（]*(?:[\u3040-\u30ff\u3400-\u9fff][、。！？）」』ーぁぃぅぇぉっゃゅょァィゥェォッャュョ・]*|[^\u3040-\u30ff\u3400-\u9fff「『（]+)|[「『（]+", t)  # fmt: skip


def wrap(text, face, maxw):
    lines = []
    for hard in text.split("|"):
        cur = ""
        for t in japanese(tokens(hard.strip())):
            if cur.strip() and t != " " and face.width((cur + t).rstrip()) > maxw:
                lines.append(cur.rstrip())
                cur = t
            else:
                cur += t
        if cur.strip():
            lines.append(cur.strip())
    return lines


def fit(text, path, fallback, maxw, hi, lo, max_lines):
    """The largest size (hi down to lo) at which text fits maxw in max_lines;
    lines are then evened out. Returns face, lines, overflowed."""
    hi = max(hi, lo)
    own = len([x for x in text.split("|") if x.strip()])
    if own > 1 and own < max_lines:  # the writer's own breaks, if they stay big
        face, lines, over = fit(text, path, fallback, maxw, hi, 0.72 * hi, own)
        if not over:
            return face, lines, over
    size = hi
    while True:
        face = Face(path, size, fallback)
        lines = wrap(text, face, maxw)
        widest = max((face.width(x) for x in lines), default=0)
        ok = len(lines) <= max_lines and widest <= maxw
        if ok or size <= lo:
            break
        size = max(lo, size * 0.93)
    if ok and len(lines) > 1:  # balance: narrower lines while the count stays
        for k in range(1, 12):
            trial = wrap(text, face, maxw * (1 - 0.04 * k))
            if len(trial) != len(lines):
                break
            lines = trial
    return face, lines, not ok


class Block:
    """The stacked text of one design, measured for a box width."""

    def __init__(self, page, fonts, width, unit, scale, story):
        bold, semi, regular, fallback = fonts
        self.items, self.warn = [], []
        u = unit * scale
        gap = 0.03 * u
        if page.get("bar"):
            self.items.append(("bar", 0.012 * unit, None, gap * 1.2))
        if page.get("title"):
            face, lines, over = fit(
                page["title"],
                bold,
                fallback,
                width,
                0.125 * u,
                0.05 * unit,
                4 if story else 3,
            )
            self.items.append(("lines", face, lines, gap * 0.9))
            if over:
                self.warn.append(
                    "title too long for the space; shortened lines or fewer words read better"
                )
        if page.get("sub"):
            face, lines, over = fit(
                page["sub"], regular, fallback, width, 0.048 * u, 0.03 * unit, 3
            )
            self.items.append(("lines", face, lines, gap * 1.3))
            if over:
                self.warn.append("SUB too long for the space")
        pills = []
        if page.get("price"):
            pills.append(
                (
                    "price",
                    Face(semi, max(0.07 * u, 0.045 * unit), fallback),
                    page["price"].strip(),
                )
            )
        if page.get("cta"):
            pills.append(
                (
                    "cta",
                    Face(semi, max(0.04 * u, 0.03 * unit), fallback),
                    page["cta"].strip(),
                )
            )
        if pills:
            self.items.append(("pills", pills, None, gap * 1.2))
        if page.get("info"):
            face, lines, over = fit(
                page["info"], regular, fallback, width, 0.032 * u, 0.026 * unit, 2
            )
            self.items.append(("lines", face, lines, 0))
            if over:
                self.warn.append("INFO too long for the space")
        self.width = width
        self.height = self.measure()

    @staticmethod
    def pill_size(face, text):
        return face.width(text) + 1.3 * face.size, 1.55 * face.size

    def pill_rows(self, pills):
        sizes = [self.pill_size(f, t) for _, f, t in pills]
        if (
            len(pills) == 2
            and sizes[0][0] + sizes[1][0] + 0.4 * pills[1][1].size <= self.width
        ):
            return [[0, 1]], sizes
        return [[i] for i in range(len(pills))], sizes

    def line_steps(self, face, lines):
        """Baseline offsets: at least 1.25 em apart, more where Thai marks
        above and below would touch."""
        out, prev_bottom = [], None
        for i, ln in enumerate(lines):
            top, bottom = face.ink(ln)
            if i == 0:
                out.append(-top)
            else:
                step = max(1.25 * face.size, prev_bottom - top + 0.08 * face.size)
                out.append(out[-1] + step)
            prev_bottom = bottom
        return out, out[-1] + prev_bottom if lines else 0

    def measure(self):
        h = 0
        for kind, a, b, after in self.items:
            if kind == "bar":
                h += a
            elif kind == "lines":
                h += self.line_steps(a, b)[1]
            else:
                rows, sizes = self.pill_rows(a)
                h += sum(max(sizes[i][1] for i in r) for r in rows) + 0.35 * a[0][
                    1
                ].size * (len(rows) - 1)
            h += after
        return h

    def draw(self, d, x0, y, align, colour, accent):
        def xpos(w):
            return x0 + (self.width - w) / 2 if align == "center" else x0

        for kind, a, b, after in self.items:
            if kind == "bar":
                w = self.width * 0.14 if align == "left" else self.width * 0.12
                d.rounded_rectangle(
                    [xpos(w), y, xpos(w) + w, y + a], radius=a / 2, fill=accent
                )
                y += a
            elif kind == "lines":
                offs, h = self.line_steps(a, b)
                for ln, off in zip(b, offs, strict=True):
                    a.draw(d, xpos(a.width(ln)), y + off, ln, colour)
                y += h
            else:
                rows, sizes = self.pill_rows(a)
                for r in rows:
                    gap = 0.4 * a[-1][1].size
                    total = sum(sizes[i][0] for i in r) + gap * (len(r) - 1)
                    rh = max(sizes[i][1] for i in r)
                    x = xpos(total)
                    for i in r:
                        kind_i, face, text = a[i]
                        w, h = sizes[i]
                        top = y + (rh - h) / 2
                        box = [x, top, x + w, top + h]
                        if kind_i == "price" or len(a) == 1:
                            d.rounded_rectangle(box, radius=h / 2, fill=accent)
                            ink = ink_for(accent)
                        else:  # a button next to the price: outlined
                            d.rounded_rectangle(
                                box,
                                radius=h / 2,
                                outline=colour,
                                width=max(2, int(face.size * 0.08)),
                            )
                            ink = colour
                        base = top + h / 2 + (face.size * 0.36)
                        face.draw(d, x + 0.65 * face.size, base, text, ink)
                        x += w + gap
                    y += rh + 0.35 * a[0][1].size
                y -= 0.35 * a[0][1].size
            y += after
        return y


# ---------- colour ----------


def luminance(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = c[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ink_for(bg):
    return WHITE if contrast(WHITE, bg) >= contrast(INK, bg) else INK


def hexc(c):
    return "#" + "".join(f"{v:02X}" for v in c[:3])


def hsv(rgb):
    return colorsys.rgb_to_hsv(*(v / 255 for v in rgb))


def rgb(h, s, v):
    return tuple(round(x * 255) for x in colorsys.hsv_to_rgb(h, s, v))


def palette(img):
    """Accent (vivid, or None), dominant colour, from the picture's opaque pixels."""
    import cv2
    import numpy as np

    small = img.copy()
    small.thumbnail((160, 160))
    arr = np.asarray(small.convert("RGBA"))
    px = arr[arr[:, :, 3] > 128][:, :3].astype(np.float32)
    if len(px) < 50:
        return None, (60, 60, 64)
    k = min(6, len(px) // 10)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centres = cv2.kmeans(px, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    share = np.bincount(labels.ravel(), minlength=k) / len(labels)
    best, score = None, 0.0
    for c, sh in zip(centres, share, strict=True):
        _, s, v = hsv(c)
        sc = s * v**0.5 * min(1.0, sh * 8)
        if s > 0.28 and v > 0.3 and sc > score:
            best, score = c, sc
    dominant = tuple(int(x) for x in centres[int(share.argmax())])
    if best is None:
        h, s, _ = hsv(dominant)
        return (rgb(h, 0.65, 0.85) if s > 0.25 else None), dominant
    h, s, v = hsv(best)
    return rgb(h, min(0.95, max(0.6, s * 1.15)), min(0.98, max(0.8, v))), dominant


def tones(accent, dominant):
    """Dark panel and light background in the picture's colour family."""
    h, s, _ = hsv(dominant)
    if s < 0.12 and accent:  # a grey picture: take the accent's hue
        h, s, _ = hsv(accent)
    ha, sa, _ = hsv(accent) if accent else (h, s, 0)
    return rgb(h, min(s, 0.45), 0.17), rgb(ha, min(sa, 0.07), 0.96)


# ---------- pictures ----------


def keyed_png(path, img):
    """A PNG whose see-through part is one named colour, as RGBA. Pillow loses that colour when the
    file has 2, 4 or 16 bits a colour, so the pixels are read as they are in the file."""
    import cv2
    import numpy as np
    from PIL import Image

    depth = pathlib.Path(path).read_bytes()[24]
    a = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if (
        a.ndim == 2
    ):  # grey: a small depth is stretched to 0-255 by the reader, its key is not
        key = img.info["transparency"]
        key = key * 255 // (2**depth - 1) if depth < 8 else key
        seen = (a != key) * 255
        a = np.dstack([a, a, a])
    else:
        seen = (a[..., 3] > 0) * 255
        a = a[..., 2::-1]
    if a.dtype == np.uint16:
        a = a >> 8
    out = Image.fromarray(np.dstack([a, seen]).astype("uint8"), "RGBA")
    img.load()  # the turn of a picture may stand after its pixels
    turn = img.getexif()
    if turn:
        out.info["exif"] = turn.tobytes()
    return out


def load(path, whole=False):
    """The picture and whether it is a cut-out. whole: artwork as it is, white paper under see-through parts."""
    from PIL import Image, ImageOps

    img = Image.open(path)
    if whole and img.format == "PNG" and img.mode != "P" and "transparency" in img.info:
        img = keyed_png(path, img)
    img = ImageOps.exif_transpose(img)
    if whole:
        if img.has_transparency_data:  # every kind Pillow knows
            img = img.convert("RGBA")
            sheet = Image.new("RGBA", img.size, "white")
            sheet.alpha_composite(img)
            img = sheet
        return img.convert("RGB"), False
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        alpha = img.getchannel("A")
        hist = alpha.histogram()
        if sum(hist[:128]) > 0.05 * img.width * img.height:
            bbox = alpha.point(lambda a: 255 if a > 16 else 0).getbbox()
            return img.crop(bbox) if bbox else img, True
    return img.convert("RGB"), False


@functools.lru_cache
def face_detector(h):
    from prod_reframe import detector

    return detector(h)


def focus_point(img):
    """Where the subject is (0-1, 0-1): faces if any, else the busiest part."""
    import cv2
    import numpy as np

    mode = env_choice(
        "FOCUS", "auto", ("auto", "center", "top", "bottom", "left", "right")
    )
    fixed = {"center": (0.5, 0.5), "top": (0.5, 0.15), "bottom": (0.5, 0.85)}
    fixed |= {"left": (0.15, 0.5), "right": (0.85, 0.5)}
    if mode in fixed:
        return fixed[mode], None
    from prod_reframe import AW

    w, h = img.size
    sh = max(16, round(h * AW / w))
    small = cv2.cvtColor(np.asarray(img.resize((AW, sh))), cv2.COLOR_RGB2BGR)
    try:
        det = face_detector(sh)
        _, faces = det.detect(small)
    except (
        OSError,
        RuntimeError,
        SystemExit,
        ImportError,
    ) as e:  # faces are optional here
        print(f"face detection skipped: {e}")
        faces = None
    if faces is not None and len(faces):
        x0 = faces[:, 0].min() / AW
        y0 = faces[:, 1].min() / sh
        x1 = (faces[:, 0] + faces[:, 2]).max() / AW
        y1 = (faces[:, 1] + faces[:, 3]).max() / sh
        return ((x0 + x1) / 2, (y0 + y1) / 2), (x0, y0 - 0.3 * (y1 - y0), x1, y1)
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    e = np.hypot(cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1))
    e = cv2.GaussianBlur(e, (0, 0), AW / 25) ** 2
    if e.sum() <= 0:
        return (0.5, 0.5), None
    ys, xs = np.mgrid[0:sh, 0:AW]
    return (
        float((xs * e).sum() / e.sum() / AW),
        float((ys * e).sum() / e.sum() / sh),
    ), None


def crop_to(img, W, H, focus, anchor=(0.5, 0.5)):
    """Crop img to the W:H shape with the focus point at anchor in the frame,
    then resize. Returns the picture and how much it was enlarged."""
    from PIL import Image

    (fx, fy), box = focus
    w, h = img.size
    if w / h > W / H:
        cw, ch = h * W / H, h
    else:
        cw, ch = w, w * H / W
    x = min(max(fx * w - anchor[0] * cw, 0), w - cw)
    y = min(max(fy * h - anchor[1] * ch, 0), h - ch)
    if box:  # keep every face in the frame when it fits
        bx0, by0, bx1, by1 = (box[0] * w, box[1] * h, box[2] * w, box[3] * h)
        x = min(max(x, bx1 - cw), bx0) if bx1 - bx0 <= cw else x
        y = min(max(y, by1 - ch), by0) if by1 - by0 <= ch else y
        x, y = min(max(x, 0), w - cw), min(max(y, 0), h - ch)
    out = img.crop((round(x), round(y), round(x + cw), round(y + ch)))
    return out.resize((W, H), Image.Resampling.LANCZOS), W / cw


def busy(img, box):
    """How much detail is in box (x0, y0, x1, y1 as shares) of img."""
    import cv2
    import numpy as np

    w, h = img.size
    part = img.crop(
        (int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h))
    )
    part.thumbnail((200, 200))
    g = cv2.cvtColor(np.asarray(part.convert("RGB")), cv2.COLOR_RGB2GRAY).astype(
        np.float32
    )
    return float(np.abs(cv2.Laplacian(g, cv2.CV_32F)).mean())


def place_cutout(canvas, cut, box, shadow=True):
    """Paste a cut-out picture whole and centred in box, with a soft shadow."""
    from PIL import Image, ImageFilter

    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    s = min(bw / cut.width, bh / cut.height)
    w, h = max(1, round(cut.width * s)), max(1, round(cut.height * s))
    pic = cut.resize((w, h), Image.Resampling.LANCZOS)
    x, y = round(x0 + (bw - w) / 2), round(y0 + (bh - h) / 2)
    if shadow:
        r = max(4, int(0.03 * min(canvas.size)))
        a = pic.getchannel("A").point(lambda v: int(v * 0.45))
        sh = Image.new("RGBA", (w + 4 * r, h + 4 * r), (0, 0, 0, 0))
        sh.paste(Image.new("RGBA", (w, h), (0, 0, 0, 255)), (2 * r, 2 * r), a)
        sh = sh.filter(ImageFilter.GaussianBlur(r))
        canvas.alpha_composite(sh, (x - 2 * r, y - 2 * r + r // 2))
    canvas.alpha_composite(pic, (x, y))
    return s


def whole_box(box, size):
    """The largest box of the picture's own shape in the middle of box: nothing of it is cut off."""
    x0, y0, x1, y1 = box
    k = min((x1 - x0) / size[0], (y1 - y0) / size[1])
    w, h = max(1, round(size[0] * k)), max(1, round(size[1] * k))
    x, y = x0 + (x1 - x0 - w) // 2, y0 + (y1 - y0 - h) // 2
    return x, y, x + w, y + h


def extend(img, W, H, side, focus):
    """The picture whole-ish on the side away from the text, blending into a
    blurred, darker copy of itself that fills the rest."""
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter

    back, _ = crop_to(img, max(8, W // 8), max(8, H // 8), focus)
    back = back.resize((W, H), Image.Resampling.BICUBIC).filter(
        ImageFilter.GaussianBlur(min(W, H) / 60)
    )
    canvas = ImageEnhance.Brightness(back).enhance(0.6).convert("RGBA")
    zones = {"bottom": (0, 0, W, 0.64 * H), "top": (0, 0.36 * H, W, H)}
    zones |= {"left": (0.4 * W, 0, W, H), "right": (0, 0, 0.6 * W, H)}
    x0, y0, x1, y1 = (round(v) for v in zones[side])
    pic, enlarged = crop_to(img, x1 - x0, y1 - y0, focus)
    n = (y1 - y0) if side in ("top", "bottom") else (x1 - x0)
    t = np.linspace(0, 1, n, dtype=np.float32)
    feather = 0.22
    # opaque away from the text, see-through toward it
    ramp = (
        np.clip((1 - t) / feather, 0, 1)
        if side in ("bottom", "right")
        else np.clip(t / feather, 0, 1)
    )
    ramp = ramp * ramp * (3 - 2 * ramp)
    a = (
        np.repeat(ramp[:, None], x1 - x0, 1)
        if side in ("top", "bottom")
        else np.repeat(ramp[None, :], y1 - y0, 0)
    )
    mask = Image.fromarray((a * 255).astype(np.uint8), "L")
    canvas.paste(pic, (x0, y0), mask)
    return canvas, enlarged


def fade(W, H, side, start, end, strength):
    """An RGBA layer, black, opaque `strength` from `end` to the `side` edge,
    fading out toward `start` (pixels along the axis)."""
    import numpy as np
    from PIL import Image

    n = H if side in ("top", "bottom") else W
    t = np.arange(n, dtype=np.float32)
    if side in ("bottom", "right"):
        ramp = np.clip((t - start) / max(1, end - start), 0, 1)
    else:
        ramp = np.clip((start - t) / max(1, start - end), 0, 1)
    ramp = (ramp * ramp * (3 - 2 * ramp)) * strength * 255
    a = (
        np.repeat(ramp[:, None], W, 1)
        if side in ("top", "bottom")
        else np.repeat(ramp[None, :], H, 0)
    )
    layer = np.zeros((H, W, 4), np.uint8)
    layer[:, :, 3] = a.astype(np.uint8)
    return Image.fromarray(layer, "RGBA")


def fade_strength(canvas, region, colour):
    """The least fade that gives the text 4.5:1 contrast over the brightest
    tenth of the picture under it."""
    import numpy as np

    part = canvas.crop(tuple(int(v) for v in region)).convert("RGB")
    part.thumbnail((200, 200))
    arr = np.asarray(part).reshape(-1, 3)
    if not len(arr):
        return 0.5
    lum = arr @ np.array([0.2126, 0.7152, 0.0722])
    bright = arr[lum >= np.percentile(lum, 90)].mean(0)
    for k in range(6, 19):
        a = k / 20
        if contrast(colour, tuple(bright * (1 - a))) >= 4.5:
            return a
    return 0.9


# ---------- one design ----------


def safe_box(label, W, H, bleed):
    top, bottom, left, right = SAFE.get(label, (0, 0, 0, 0))
    m = 0.065 * min(W - 2 * bleed, H - 2 * bleed) + bleed
    return (m + left * W, m + top * H, W - m - right * W, H - m - bottom * H), m


def logo_rect(logo, corner, share, area, W, H):
    if not logo:
        return None
    from PIL import Image

    img = Image.open(logo).convert("RGBA")
    w = share * min(W, 1.25 * H)  # wide sizes: a share of a narrower width
    h = w * img.height / img.width
    if h > 0.14 * H:
        h, w = 0.14 * H, 0.14 * H * img.width / img.height
    x0, y0, x1, y1 = area
    x = x1 - w if corner[1] == "r" else x0
    y = y0 if corner[0] == "t" else y1 - h
    return img.resize((max(1, round(w)), max(1, round(h))), Image.Resampling.LANCZOS), (
        x,
        y,
        x + w,
        y + h,
    )


def avoid(region, rect, gap):
    """Shrink the text region so it does not run under the logo."""
    if not rect:
        return region
    x0, y0, x1, y1 = region
    if rect[2] <= x0 or rect[0] >= x1 or rect[3] <= y0 or rect[1] >= y1:
        return region
    if rect[1] <= y0 + 1:  # logo along the top
        return (x0, rect[3] + gap, x1, y1)
    return (x0, y0, x1, rect[1] - gap)


def place_block(page, ctx, region, align, story):
    """A Block that fits region, smaller until it does."""
    x0, y0, x1, y1 = region
    unit = ctx["unit"]
    scale, block = 1.0, None
    for _ in range(14):
        block = Block(page, ctx["fonts"], x1 - x0, unit, scale, story)
        if block.height <= y1 - y0:
            return block, False
        scale *= 0.9
    return block, True


def dots(d, W, y, n, i, colour, unit):
    r = max(4, 0.009 * unit)
    gap = 3.2 * r
    x = W / 2 - gap * (n - 1) / 2
    for k in range(n):
        if k == i:
            d.ellipse(
                [x - r * 1.25, y - r * 1.25, x + r * 1.25, y + r * 1.25], fill=colour
            )
        else:
            d.ellipse(
                [x - r, y - r, x + r, y + r], outline=colour, width=max(2, int(r / 2.5))
            )
        x += gap
    if i < n - 1:  # more to swipe
        cx = W / 2 + gap * (n - 1) / 2 + gap * 1.2
        d.line(
            [(cx - r, y - r * 1.6), (cx + r * 0.6, y), (cx - r, y + r * 1.6)],
            fill=colour,
            width=max(2, int(r / 1.8)),
            joint="curve",
        )


def design(page, ctx, size, pageno, pages):
    """One finished design. Returns the RGB picture and notes."""
    from PIL import Image, ImageDraw, ImageFilter

    label, W, H, bleed, _ = size
    wide = W > H * 1.15
    story = label == "story"
    notes = []
    area, m = safe_box(label, W, H, bleed)
    unit = min(W - 2 * bleed, H - 2 * bleed) if not wide else (H - 2 * bleed) * 1.55
    ctx = ctx | {"unit": unit}
    img, cutout = (None, False) if not page.get("image") else page["imgdata"]
    accent, dominant = ctx["accent"], (60, 60, 64)
    if (
        img is not None or ctx["project_palette"]
    ):  # text pages take the first picture's colours
        pa, dominant = page["palette"] if img is not None else ctx["project_palette"]
        accent = accent or pa
    accent = accent or (242, 183, 5)
    dark, light = tones(accent, dominant)
    style = page.get("style") or ctx["style"]
    if img is None:
        style = "plain"
    has_text = any(page.get(k) for k in ("title", "sub", "price", "cta", "info"))
    side_by_side = wide or (style == "split" and W > H * 0.9)
    align = (
        ctx["align"]
        if ctx["align"] != "auto"
        else ("left" if side_by_side else "center")
    )
    canvas = Image.new("RGBA", (W, H), (*(ctx["bg"] or dark), 255))
    gap = 0.03 * unit
    enlarged = 1.0
    shadow_text = False

    lg = logo_rect(ctx["logo"], ctx["logo_pos"], ctx["logo_size"], area, W, H)
    region = area
    if pages > 1:  # room for the page dots
        region = (region[0], region[1], region[2], region[3] - 0.05 * unit)

    if style == "overlay":
        colour = ctx["colour"] or WHITE
        pos = ctx["text_pos"]
        if wide:
            if pos not in ("left", "right"):
                pos = (
                    "right"
                    if img is not None
                    and not cutout
                    and busy(img, (0, 0, 0.5, 1)) < busy(img, (0.5, 0, 1, 1))
                    else "left"
                )
        elif pos not in ("top", "bottom"):
            pos = "bottom"
            if img is not None and not cutout and has_text:
                probe, _ = crop_to(img, W // 4, H // 4, page["focus"])
                if busy(probe, (0, 0, 1, 0.4)) * 1.3 < busy(probe, (0, 0.6, 1, 1)):
                    pos = "top"
        if cutout:
            canvas = Image.new("RGBA", (W, H), (*(ctx["bg"] or dark), 255))
            glow = Image.new("RGBA", (W, H), (*light, 0))
            ga = Image.new("L", (W, H), 0)
            ImageDraw.Draw(ga).ellipse([W * 0.1, H * 0.05, W * 0.9, H * 0.7], fill=60)
            glow.putalpha(ga.filter(ImageFilter.GaussianBlur(min(W, H) * 0.15)))
            canvas.alpha_composite(glow)
        else:
            anchor = {
                "bottom": (0.5, 0.36),
                "top": (0.5, 0.64),
                "left": (0.68, 0.45),
                "right": (0.32, 0.45),
            }[pos]
            keep = min(
                img.width / img.height / (W / H), W / H / (img.width / img.height)
            )
            if has_text and keep < 0.62:  # cropping would lose too much: extend
                canvas, enlarged = extend(img, W, H, pos, page["focus"])
            else:
                pic, enlarged = crop_to(
                    img, W, H, page["focus"], anchor if has_text else (0.5, 0.5)
                )
                canvas = pic.convert("RGBA")
        if wide:
            half = (area[2] - area[0]) * 0.5
            region = (
                (area[0], region[1], area[0] + half, region[3])
                if pos == "left"
                else (area[2] - half, region[1], area[2], region[3])
            )
        else:
            lim = 0.5 if not story else 0.42
            region = (
                (region[0], region[3] - lim * H, region[2], region[3])
                if pos == "bottom"
                else (region[0], region[1], region[2], region[1] + lim * H)
            )
        if lg and ((lg[1][1] <= area[1] + 1) == (pos == "top")) and not wide:
            corner = ("b" if pos == "top" else "t") + ctx["logo_pos"][1]
            lg = logo_rect(ctx["logo"], corner, ctx["logo_size"], area, W, H)
        region = avoid(region, lg[1] if lg else None, gap)
        block, over = (
            place_block(page, ctx, region, align, story) if has_text else (None, False)
        )
        if block:
            bh = block.height
            if wide:
                y = region[1] + (region[3] - region[1] - bh) / 2
            else:
                y = region[3] - bh if pos == "bottom" else region[1]
            tbox = (region[0], y, region[2], y + bh)
            if cutout:
                pic_box = (
                    (area[0], area[1], area[2], tbox[1] - gap)
                    if pos == "bottom"
                    else (area[0], tbox[3] + gap, area[2], area[3])
                )
                if wide:
                    pic_box = (
                        (
                            area[2] - (area[2] - area[0]) * 0.48,
                            area[1],
                            area[2],
                            area[3],
                        )
                        if pos == "left"
                        else (
                            area[0],
                            area[1],
                            area[0] + (area[2] - area[0]) * 0.48,
                            area[3],
                        )
                    )
                enlarged = 1 / place_cutout(canvas, img, pic_box)
            else:
                k = fade_strength(canvas, tbox, colour)
                if wide:
                    edge = tbox[2] + 0.12 * W if pos == "left" else tbox[0] - 0.12 * W
                    end = tbox[2] if pos == "left" else tbox[0]
                    canvas.alpha_composite(fade(W, H, pos, edge, end, k))
                else:
                    start = tbox[1] - 0.2 * H if pos == "bottom" else tbox[3] + 0.2 * H
                    end = tbox[1] if pos == "bottom" else tbox[3]
                    canvas.alpha_composite(fade(W, H, pos, start, end, k))
                shadow_text = True
            notes.append(f"text {pos}")
        elif cutout:
            enlarged = 1 / place_cutout(canvas, img, area)
        if pages > 1 and not block and not cutout:
            canvas.alpha_composite(fade(W, H, "bottom", H * 0.8, H, 0.45))
        dot_colour = colour
    else:
        if style == "split":
            if W > H * 0.9:
                pic_box = (0, 0, round(W * (0.52 if wide else 0.46)), H)
                panel = (pic_box[2], 0, W, H)
            else:
                pic_box = (0, 0, W, round(H * (0.5 if H < W * 1.6 else 0.55)))
                panel = (0, pic_box[3], W, H)
            panel_colour = ctx["bg"] or dark
            canvas = Image.new("RGBA", (W, H), (*panel_colour, 255))
            if cutout:
                canvas.paste((*light, 255), pic_box)
                pad = 0.06 * min(pic_box[2] - pic_box[0], pic_box[3] - pic_box[1])
                enlarged = 1 / place_cutout(
                    canvas,
                    img,
                    (
                        pic_box[0] + pad + bleed,
                        pic_box[1] + pad + bleed,
                        pic_box[2] - pad,
                        pic_box[3] - pad,
                    ),
                )
            elif img is not None:
                pic, enlarged = crop_to(
                    img, pic_box[2] - pic_box[0], pic_box[3] - pic_box[1], page["focus"]
                )
                canvas.paste(pic, pic_box[:2])
            if W > H * 0.9:
                region = (panel[0] + m * 0.8, region[1], area[2], region[3])
            else:
                region = (region[0], panel[1] + m * 0.9, region[2], region[3])
            bgc = panel_colour
        elif style == "frame":
            bgc = ctx["bg"] or light
            canvas = Image.new("RGBA", (W, H), (*bgc, 255))
            if wide:
                pic_box = (
                    area[0],
                    area[1],
                    area[0] + (area[2] - area[0]) * 0.5,
                    area[3],
                )
                region = (pic_box[2] + 1.2 * m - bleed, region[1], region[2], region[3])
            else:
                share = 0.62 if H > W * 1.1 else 0.55
                pic_box = (
                    area[0],
                    area[1],
                    area[2],
                    area[1] + (area[3] - area[1]) * share,
                )
                region = (region[0], pic_box[3] + 0.9 * m - bleed, region[2], region[3])
            pic_box = tuple(round(v) for v in pic_box)
            if cutout:
                enlarged = 1 / place_cutout(canvas, img, pic_box)
            elif img is not None:
                whole = page.get("whole")
                if whole:
                    clear = avoid(
                        pic_box, lg[1] if lg else None, gap
                    )  # the logo goes over nothing
                    pic_box = whole_box(tuple(round(v) for v in clear), img.size)
                pw, ph = pic_box[2] - pic_box[0], pic_box[3] - pic_box[1]
                if whole:
                    pic, enlarged = img.resize((pw, ph), Image.LANCZOS), pw / img.width
                else:
                    pic, enlarged = crop_to(img, pw, ph, page["focus"])
                r = max(6, int(0.022 * unit))
                mask = Image.new("L", (pw, ph), 0)
                ImageDraw.Draw(mask).rounded_rectangle(
                    [0, 0, pw - 1, ph - 1], radius=0 if whole else r, fill=255
                )
                sh = Image.new("RGBA", (pw + 6 * r, ph + 6 * r), (0, 0, 0, 0))
                sh.paste((0, 0, 0, 70), (3 * r, 3 * r), mask)
                canvas.alpha_composite(
                    sh.filter(ImageFilter.GaussianBlur(r * 1.2)),
                    (pic_box[0] - 3 * r, pic_box[1] - 3 * r + r // 2),
                )
                canvas.paste(pic, pic_box[:2], mask)
        else:  # plain: text on colour
            bgc = ctx["bg"] or dark
            canvas = Image.new("RGBA", (W, H), (*bgc, 255))
            glow = Image.new("RGBA", (W, H), (*accent, 0))
            ga = Image.new("L", (W, H), 0)
            ImageDraw.Draw(ga).ellipse([-0.3 * W, -0.3 * H, 0.7 * W, 0.6 * H], fill=55)
            glow.putalpha(ga.filter(ImageFilter.GaussianBlur(min(W, H) * 0.2)))
            canvas.alpha_composite(glow)
        colour = ink_for(bgc)
        if ctx["colour"] and contrast(ctx["colour"], bgc) >= 4.5:
            colour = ctx["colour"]
        region = avoid(region, lg[1] if lg else None, gap)
        page = page | {"bar": has_text}
        block, over = (
            place_block(page, ctx, region, align, story) if has_text else (None, False)
        )
        if block:
            y = region[1] + max(0, (region[3] - region[1] - block.height) / 2)
            if style == "frame" and not wide:
                y = region[1]
        dot_colour = colour
        notes.append(
            f"background {hexc(bgc)}, text contrast {contrast(colour, bgc):.1f}:1"
        )

    if lg:
        canvas.alpha_composite(lg[0], (round(lg[1][0]), round(lg[1][1])))
    if block:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        block.draw(ImageDraw.Draw(layer), region[0], y, align, colour, accent)
        if shadow_text:
            a = layer.getchannel("A").filter(ImageFilter.GaussianBlur(0.006 * unit + 2))
            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            sh.putalpha(a.point(lambda v: int(v * 0.55)))
            canvas.alpha_composite(sh, (0, max(1, int(0.003 * unit))))
        canvas.alpha_composite(layer)
        notes += block.warn
        if over:
            notes.append("text shrunk to the smallest size and still tight: say less")
        small = [it[1].size for it in block.items if it[0] == "lines"]
        sl, sr = SAFE.get(label, (0, 0, 0, 0))[2:]
        phone = W * (1 - sl - sr) / 1080 * 26  # about 9 pt on a phone screen
        if not bleed and small and min(small) < phone:
            notes.append(f"smallest text {min(small)} px: hard to read on a phone")
    if pages > 1:
        d = ImageDraw.Draw(canvas)
        dots(d, W, area[3] - 0.015 * unit, pages, pageno, dot_colour, unit)
    if enlarged > 1.6:
        notes.append(
            f"picture enlarged {enlarged:.1f}x: soft; try prod ai upscale first"
        )
    return canvas.convert("RGB"), [f"style {style}", f"accent {hexc(accent)}", *notes]


# ---------- pages ----------

KEYS = ("title", "sub", "price", "cta", "info", "image", "style")


def read_pages(src, pictures):
    """The pages: from pages.txt, else one per picture (or one carousel)."""
    pages_txt = src / "pages.txt" if src.is_dir() else None
    by_name = {p.name: p for p in pictures}
    if pages_txt and pages_txt.is_file():
        pages = []
        for n, block in enumerate(
            re.split(
                r"^\s*---+\s*$",
                pages_txt.read_text(encoding="utf-8"),
                flags=re.MULTILINE,
            ),
            1,
        ):
            page = {}
            for line in block.splitlines():
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                k, sep, v = line.partition(":")
                k = k.strip().lower()
                if not sep or k not in KEYS:
                    fail(
                        f"pages.txt block {n}: '{line.strip()}' (keys: {', '.join(KEYS)})"
                    )
                page[k] = v.strip()
            if not page:
                continue
            if "image" in page:
                if page["image"] not in by_name:
                    fail(
                        f"pages.txt block {n}: no picture {page['image']} in the project"
                    )
                page["image"] = by_name[page["image"]]
            if "style" in page and page["style"] not in ("overlay", "split", "frame"):
                fail(f"pages.txt block {n}: style is overlay, split or frame")
            pages.append(page)
        print(f"pages.txt: {len(pages)} page(s)")
        return pages, len(pages) > 1
    text = {k: os.environ.get(k.upper(), "").strip() for k in KEYS[:5]}
    if os.environ.get("CAROUSEL", "0") == "1" and pictures:
        pages = [{"image": p} for p in pictures]
        pages[0] |= text
        return pages, len(pages) > 1
    if not pictures:
        if not text["title"]:
            fail("no pictures, no pages.txt and no TITLE: nothing to lay out")
        return [dict(text)], False
    return [{"image": p} | text for p in pictures], False


def natural(p):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def sheet(files, dest):
    from PIL import Image

    thumbs = []
    for f in files:
        im = Image.open(f).convert("RGB")
        im.thumbnail((10_000, 420))
        thumbs.append(im)
    rows, row, width = [], [], 0
    for t in thumbs:
        if row and width + t.width > 2400:
            rows.append(row)
            row, width = [], 0
        row.append(t)
        width += t.width + 16
    rows.append(row)
    W = max(sum(t.width + 16 for t in r) for r in rows) + 16
    H = sum(max(t.height for t in r) + 16 for r in rows) + 16
    out = Image.new("RGB", (W, H), (32, 32, 36))
    y = 16
    for r in rows:
        x = 16
        for t in r:
            out.paste(t, (x, y))
            x += t.width + 16
        y += max(t.height for t in r) + 16
    out.save(dest, quality=88)


def layout(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    only = os.environ.get("ONLY", "").strip()
    pictures = sorted(
        (
            p
            for p in (src.iterdir() if src.is_dir() else [src])
            if p.is_file()
            and p.suffix.lower() in IMAGE
            and not p.name.startswith((".", "_"))
            and (not only or fnmatch.fnmatch(p.name, only))
        ),
        key=natural,
    )
    pages, carousel = read_pages(src, pictures)
    if len(pages) > MAX_PAGES:
        fail(
            f"{len(pages)} pages: at most {MAX_PAGES} (use ONLY= or split the project)"
        )
    size_list = sizes()
    colour, logo, logo_pos, logo_size, brand_font = brand()
    logo_pos = os.environ.get("LOGO_POS", "").strip().lower() or logo_pos
    if logo_pos not in ("tr", "tl", "br", "bl"):
        fail("LOGO_POS must be tr, tl, br or bl")
    bold, semi, regular = (
        kanit(n) for n in ("Kanit-Bold.ttf", "Kanit-SemiBold.ttf", "Kanit-Regular.ttf")
    )
    kanit("OFL.txt")
    fallback = None
    if brand_font:
        bold = semi = regular = brand_font
        fallback = MODELS / "fonts" / "kanit" / "Kanit-SemiBold.ttf"
    ctx = {
        "fonts": (bold, semi, regular, fallback),
        "style": env_choice("STYLE", "overlay", ("overlay", "split", "frame")),
        "text_pos": env_choice(
            "TEXT_POS", "auto", ("auto", "top", "bottom", "left", "right")
        ),
        "align": env_choice("ALIGN", "auto", ("auto", "left", "center")),
        "accent": None
        if os.environ.get("ACCENT", "").strip().lower() == "first"
        else env_colour("ACCENT"),
        "bg": env_colour("BG"),
        "colour": env_colour("COLOR") or colour,
        "logo": logo,
        "logo_pos": logo_pos,
        "logo_size": logo_size,
    }
    for p in pages:
        if p.get("image"):
            p["whole"] = (
                os.environ.get("WHOLE", "0") == "1"
                and (p.get("style") or ctx["style"]) == "frame"
                and not carousel
            )
            img, cut = load(p["image"], p["whole"])
            p["imgdata"] = (img, cut)
            p["palette"] = palette(img)
            p["focus"] = ((0.5, 0.5), None) if cut or p["whole"] else focus_point(img)
    ctx["project_palette"] = next((p["palette"] for p in pages if p.get("image")), None)
    if (
        os.environ.get("ACCENT", "").strip().lower() == "first"
        and ctx["project_palette"]
    ):
        # one price and button colour for the series: the first page of a pages.txt, else the first
        # picture by name (as prod ai grade MATCH=first)
        shown = [p for p in pages if p.get("image")]
        ordered = src.is_dir() and (src / "pages.txt").is_file()
        first = shown[0] if ordered else min(shown, key=lambda p: p["image"].name)
        ctx["accent"] = first["palette"][0] or (
            242,
            183,
            5,
        )  # a grey first picture: the default, for all

    report = [
        f"layout: {len(pages)} page(s){' (carousel)' if carousel else ''}, sizes {', '.join(s[0] for s in size_list)}",
        "",
    ]
    made, prints = [], {}
    for i, page in enumerate(pages):
        stem = page["image"].stem if page.get("image") else "text"
        stem = re.sub(r"[^\w.-]+", "-", stem)
        if carousel or len(pages) > 1 and not page.get("image"):
            stem = f"{i + 1:02d}_{stem}"
        for size in size_list:
            pic, notes = design(page, ctx, size, i, len(pages) if carousel else 1)
            label, W, H, bleed, paper = size
            if paper:
                dest = out / f"{stem}_{label}.png"
                pic.save(dest, dpi=(DPI, DPI))
                prints.setdefault(label, []).append(dest)
            else:
                dest = out / f"{stem}_{label}.jpg"
                pic.save(dest, quality=92, subsampling=0, optimize=True)
            made.append(dest)
            report.append(
                f"{dest.name}  {W}x{H}"
                + (f" (with {BLEED_MM} mm bleed)" if bleed else "")
            )
            report += [f"  {n}" for n in notes]
            print(f"{dest.name}: {'; '.join(notes)}", flush=True)
    sheet(made, out / "layout_sheet.jpg")
    if prints:
        import prod_print

        for label, files in prints.items():
            with tempfile.TemporaryDirectory() as tmp:
                for f in files:
                    shutil.copy2(f, tmp)
                old = {
                    k: os.environ.get(k) for k in ("SIZE", "ORIENT", "ONLY", "BLEED")
                }
                os.environ |= {
                    "SIZE": label.split("-")[0],
                    "ORIENT": "auto",
                    "ONLY": "*",
                    "BLEED": str(BLEED_MM),
                }
                try:
                    (out / "print").mkdir(exist_ok=True)
                    prod_print.print_files(tmp, out / "print")
                finally:
                    for k, v in old.items():
                        if v is None:
                            os.environ.pop(k, None)
                        else:
                            os.environ[k] = v
        report += [
            "",
            "print/: CMYK PDF and TIFF for the print shop (prod print), see print/print.txt",
        ]
    report += [
        "",
        "Fonts: Kanit by Cadson Demak, SIL Open Font License 1.1"
        if not brand_font
        else f"Font: {brand_font.name} (brand kit)",
    ]
    (out / "layout.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"layout: {len(made)} file(s) in {out}")
