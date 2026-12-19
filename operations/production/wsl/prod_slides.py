"""prod-ai slides: a deck from a short Markdown outline, in the brand look.

Each .md file pushed with the project becomes one deck. Slides are split by a line
`---`; what a slide holds sets its layout:

  # ชื่อการนำเสนอ                cover: the title big, the line under it smaller
  ## แผนงานไตรมาส 1              (a picture on the cover fills it, darkened)

  ---
  ## สิ่งที่เราทำ                 bullets: the heading, then the points
  - ออกแบบโลโก้และแบรนด์
  - ทำคอนเทนต์ 12 ชิ้นต่อเดือน
  ![](team.jpg)                  with a picture: points on the left, the picture on the right

  ---
  ## 50%                         a number as the heading: a big number with its line
  ลูกค้ากลับมาซื้อซ้ำ

  ---
  > งานเร็วและตรงใจมาก            a quote, with who said it
  คุณเอ, ร้านกาแฟ

  ---
  ## ภาพจากงานจริง                 a picture alone: it fills the slide, the heading on it
  ![](event.jpg)

  ---
  ## ขอบคุณครับ                    a heading alone: a section slide

A line `Note: ...` goes into the speaker notes. Pictures are named as pushed.

Settings:
  ASPECT=16:9   16:9, 4:3, 1:1 or 4:5 (1:1 and 4:5 make an Instagram carousel)
  THEME=light   light or dark
  ACCENT=#..    bars, bullets and numbers (else the brand COLOR, else #2F6BFF)
  NUMBERS=1     page numbers (0: none)
  BRAND=name    the brand kit's font, colour and logo (prod brand)
Output per deck: <name>.pptx (editable in PowerPoint, Keynote and Google Slides; text
in the brand font, Kanit for Thai, which the viewing computer needs installed), <name>.pdf,
<name>_01_16x9.jpg ... (one picture a slide, named by shape: 1x1 and 4x5 go straight to
prod post --carousel), <name>_sheet.jpg (every slide).
"""

import os
import pathlib
import re
import sys
import time

SIZES = {
    "16:9": (1920, 1080),
    "4:3": (1440, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}
EMU = 6350  # EMU per pixel: 1920 px = 13.333 in, PowerPoint's 16:9
PICTURE = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_LINE = re.compile(r"^!\[[^\]]*\]\((?P<src>[^)]+)\)\s*$")
NUMBER = re.compile(r"^\D{0,3}\d[\d,.]*\s*\S{0,4}$")
THEMES = {
    "light": {"bg": (250, 249, 246), "ink": (22, 22, 26), "soft": (96, 96, 104)},
    "dark": {"bg": (17, 18, 22), "ink": (246, 246, 248), "soft": (168, 168, 178)},
}


def fail(msg):
    sys.exit(f"slides: {msg}")


def colour(raw, key):
    raw = raw.strip()
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"{key} must look like #RRGGBB: {raw}")
    return tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))


# ---------- the outline ----------


def parse(text, name="slides.md"):
    """Slides from a Markdown outline: [{kind, title, sub, points, text, picture, notes}]."""
    slides = []
    chunks = re.split(r"^\s*---\s*$", text, flags=re.MULTILINE)
    for n, chunk in enumerate(chunks, 1):
        s = {
            "h1": "",
            "h2": "",
            "points": [],
            "text": [],
            "picture": "",
            "quote": [],
            "notes": [],
        }
        for raw in chunk.splitlines():
            line = raw.strip()
            if not line:
                continue
            low = line.lower()
            if low.startswith("note:"):
                s["notes"].append(line[5:].strip())
            elif line.startswith("# "):
                s["h1"] = line[2:].strip()
            elif line.startswith("## "):
                s["h2"] = line[3:].strip()
            elif re.match(r"^([-*•]|\d+[.)])\s+", line):
                s["points"].append(re.sub(r"^([-*•]|\d+[.)])\s+", "", line))
            elif line.startswith(">"):
                s["quote"].append(line.lstrip("> ").strip())
            elif IMAGE_LINE.match(line):
                if s["picture"]:
                    fail(f"{name} slide {n}: one picture a slide")
                s["picture"] = IMAGE_LINE.match(line)["src"].strip()
            else:
                s["text"].append(line)
        if not any(
            (s["h1"], s["h2"], s["points"], s["text"], s["picture"], s["quote"])
        ):
            continue  # an empty chunk (a --- at the end)
        slides.append(shape(s, n, name))
    if not slides:
        fail(f"{name}: no slides (see prod howto slides)")
    return slides


def shape(s, n, name):
    body = s["text"]
    out = {
        "notes": "\n".join(s["notes"]),
        "picture": s["picture"],
        "points": s["points"],
    }
    if s["h1"]:
        return {
            **out,
            "kind": "cover",
            "title": s["h1"],
            "sub": s["h2"] or " ".join(body),
        }
    if s["quote"]:
        return {
            **out,
            "kind": "quote",
            "title": " ".join(s["quote"]),
            "sub": " ".join(body),
        }
    title = s["h2"]
    if title and NUMBER.match(title) and not s["points"] and not s["picture"]:
        return {**out, "kind": "stat", "title": title, "sub": " ".join(body)}
    if s["picture"] and not s["points"] and not body:
        return {**out, "kind": "picture", "title": title, "sub": ""}
    if s["picture"]:
        return {**out, "kind": "split", "title": title, "sub": " ".join(body)}
    if s["points"] or body:
        return {**out, "kind": "bullets", "title": title, "sub": " ".join(body)}
    if title:
        return {**out, "kind": "section", "title": title, "sub": ""}
    fail(f"{name} slide {n}: nothing to show")
    return None


# ---------- layout: boxes in pixels, drawn twice (a picture and the .pptx) ----------


class Deck:
    def __init__(self, W, H, fonts, theme, accent, logo):
        self.W, self.H, self.fonts = W, H, fonts
        self.t, self.accent, self.logo = theme, accent, logo
        self.m = round(min(W, H) * 0.075)  # the margin
        self.u = min(W, H)  # sizes follow the short side
        self.smallest = max(
            14, round(self.u * 0.024)
        )  # text never gets smaller than this
        self.where = ""  # the slide being laid out, for a message

    def fit(self, text, box_w, box_h, size, bold, most=6, gap=1.3):
        """The biggest size (from `size` down) at which the text fits the box: (size, lines)."""
        while True:
            face = self.fonts.face(size, bold)
            lines = self.fonts.pl.wrap(text, face, box_w) or [""]
            if (len(lines) <= most and len(lines) * size * gap <= box_h
                    and max(face.width(x) for x in lines) <= box_w):  # fmt: skip
                return size, lines
            if size <= self.smallest:
                self.too_much(text)
            size = max(self.smallest, int(size * 0.92))

    def too_much(self, text):
        short = text if len(text) <= 30 else text[:30] + "…"
        fail(
            f"{self.where}: too much to fit ('{short}'); shorten it, or split the slide with a line ---"
        )

    def text(
        self,
        items,
        text,
        box,
        size,
        colour,
        bold=False,
        align="left",
        most=6,
        valign="top",
    ):
        """A text block: the size fitted to its box (x, y, w, h)."""
        if not text:
            return 0
        x, y, w, h = box
        size, lines = self.fit(text, w, h, size, bold, most)
        height = len(lines) * size * 1.3
        if valign == "middle":
            y += (h - height) / 2
        elif valign == "bottom":
            y += h - height
        items.append({"t": "text", "box": (x, y, w, height), "lines": lines, "size": size,
                      "colour": colour, "bold": bold, "align": align, "raw": text})  # fmt: skip
        return height

    def points(self, items, points, box, size, colour):
        """Bullets: one size for all (the biggest that fits), an accent dot each."""
        x, y, w, h = box
        indent = size * 1.1
        while True:
            face = self.fonts.face(size, False)
            wrapped = [self.fonts.pl.wrap(p, face, w - indent) or [""] for p in points]
            height = sum(len(lines) * size * 1.3 for lines in wrapped) + size * 0.6 * (
                len(points) - 1
            )
            if height <= h:
                break
            if size <= self.smallest:
                self.too_much(points[-1])
            size = max(self.smallest, int(size * 0.92))
        for p, lines in zip(points, wrapped, strict=True):
            items.append(
                {
                    "t": "dot",
                    "x": x + size * 0.32,
                    "y": y + size * 0.62,
                    "r": size * 0.16,
                }
            )
            items.append({"t": "text", "box": (x + indent, y, w - indent, len(lines) * size * 1.3),
                          "lines": lines, "size": size, "colour": colour, "bold": False,
                          "align": "left", "raw": p})  # fmt: skip
            y += len(lines) * size * 1.3 + size * 0.6

    def bar(self, items, x, y, w=None, h=None):
        items.append({"t": "rect", "box": (x, y, w or self.u * 0.08, h or self.u * 0.009),
                      "colour": self.accent, "alpha": 1.0})  # fmt: skip

    def layout(self, slide, page, pages, folder, numbers):
        W, H, m, u, t = self.W, self.H, self.m, self.u, self.t
        items, bg = [], t["bg"]
        kind = slide["kind"]
        ink, soft = t["ink"], t["soft"]
        pic = folder / slide["picture"] if slide["picture"] else None
        if kind == "cover":
            if pic:
                items.append({"t": "image", "box": (0, 0, W, H), "path": pic})
                items.append(
                    {
                        "t": "rect",
                        "box": (0, 0, W, H),
                        "colour": (0, 0, 0),
                        "alpha": 0.5,
                    }
                )
                ink, soft = (255, 255, 255), (225, 225, 230)
            top = H * 0.34
            self.bar(items, m, top - u * 0.05)
            used = self.text(items, slide["title"], (m, top, W - 2 * m, H * 0.34), round(u * 0.12),
                             ink, bold=True, most=3)  # fmt: skip
            self.text(items, slide["sub"], (m, top + used + u * 0.03, W - 2 * m, H * 0.16),
                      round(u * 0.05), soft, most=2)  # fmt: skip
            if self.logo:
                items.append(
                    {"t": "logo", "box": (m, H - m - u * 0.08, u * 0.26, u * 0.08)}
                )
        elif kind == "section":
            self.bar(items, (W - u * 0.08) / 2, H * 0.4)
            self.text(items, slide["title"], (m, H * 0.43, W - 2 * m, H * 0.3), round(u * 0.09),
                      ink, bold=True, align="center", most=3)  # fmt: skip
        elif kind == "stat":
            self.text(items, slide["title"], (m, H * 0.2, W - 2 * m, H * 0.36), round(u * 0.26),
                      self.accent, bold=True, align="center", most=1, valign="bottom")  # fmt: skip
            self.text(items, slide["sub"], (m * 2, H * 0.6, W - 4 * m, H * 0.2), round(u * 0.05),
                      ink, align="center", most=2)  # fmt: skip
        elif kind == "quote":
            self.text(items, "“", (m, H * 0.12, u * 0.3, u * 0.2), round(u * 0.22), self.accent,
                      bold=True, most=1)  # fmt: skip
            used = self.text(items, slide["title"], (m * 1.4, H * 0.3, W - 2.8 * m, H * 0.42),
                             round(u * 0.075), ink, bold=True, most=5)  # fmt: skip
            if slide["sub"]:
                self.bar(items, m * 1.4, H * 0.3 + used + u * 0.04, u * 0.04)
                self.text(items, slide["sub"], (m * 1.4, H * 0.3 + used + u * 0.07, W - 2.8 * m, H * 0.1),
                          round(u * 0.045), soft, most=1)  # fmt: skip
        elif kind == "picture":
            items.append({"t": "image", "box": (0, 0, W, H), "path": pic})
            if slide["title"]:
                items.append(
                    {"t": "fade", "box": (0, H * 0.45, W, H * 0.55), "alpha": 0.7}
                )
                self.text(items, slide["title"], (m, H * 0.66, W - 2 * m, H * 0.34 - m), round(u * 0.07),
                          (255, 255, 255), bold=True, most=2, valign="bottom")  # fmt: skip
        else:  # bullets, split
            wide = W > H * 1.1
            split = kind == "split"
            text_w = (W - 2 * m) * (0.5 if split and wide else 1.0)
            if (
                split and not wide
            ):  # a tall slide: the picture on top, the points under it
                items.append(
                    {"t": "image", "box": (m, m, W - 2 * m, H * 0.42), "path": pic}
                )
                top = m + H * 0.42 + u * 0.05
            else:
                top = m
                if split:
                    items.append({"t": "image", "box": (m + text_w + u * 0.06, m,
                                                        W - 2 * m - text_w - u * 0.06, H - 2 * m), "path": pic})  # fmt: skip
            used = self.text(items, slide["title"], (m, top, text_w, H * 0.2), round(u * 0.085),
                             ink, bold=True, most=2)  # fmt: skip
            y = top + used + u * 0.025
            if slide["title"]:
                self.bar(items, m, y)
                y += u * 0.05
            if slide["sub"]:
                y += self.text(
                    items,
                    slide["sub"],
                    (m, y, text_w, H * 0.16),
                    round(u * 0.048),
                    soft,
                    most=3,
                )
                y += u * 0.03
            if slide["points"]:
                self.points(items, slide["points"], (m, y, text_w, H - m - y - u * 0.04),
                            round(u * 0.056), ink)  # fmt: skip
        if numbers and kind not in ("cover", "picture"):
            self.text(items, f"{page}/{pages}", (W - m - u * 0.2, H - m * 0.75, u * 0.2, u * 0.04),
                      round(u * 0.026), soft, align="right", most=1)  # fmt: skip
        if self.logo and kind not in ("cover", "picture"):
            items.append({"t": "logo", "box": (m, H - m * 0.75, u * 0.14, u * 0.04)})
        return bg, items


# ---------- drawing: a picture ----------


def upright(path):
    """A picture the right way up (a phone photo's EXIF says how to turn it), in RGB."""
    from PIL import Image, ImageOps

    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def cover_crop(img, w, h):
    """The middle of img at the shape of w x h: (left, top, right, bottom) as fractions."""
    r, R = img.width / img.height, w / h
    if r > R:
        cut = (1 - R / r) / 2
        return cut, 0.0, cut, 0.0
    cut = (1 - r / R) / 2
    return 0.0, cut, 0.0, cut


def logo_size(logo, w, h):
    k = min(w / logo.width, h / logo.height)
    return logo.width * k, logo.height * k


def paint(deck, bg, items):
    from PIL import Image, ImageDraw

    W, H = deck.W, deck.H
    page = Image.new("RGBA", (W, H), (*bg, 255))
    for it in items:
        kind = it["t"]
        if kind == "image":
            x, y, w, h = map(round, it["box"])
            img = upright(it["path"])
            left, top, right, bottom = cover_crop(img, w, h)
            img = img.crop(
                (
                    img.width * left,
                    img.height * top,
                    img.width * (1 - right),
                    img.height * (1 - bottom),
                )
            )
            page.paste(img.resize((w, h), Image.LANCZOS), (x, y))
        elif kind == "rect":
            x, y, w, h = it["box"]
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(layer).rectangle(
                (x, y, x + w - 1, y + h - 1),
                fill=(*it["colour"], int(255 * it["alpha"])),
            )
            page.alpha_composite(layer)
        elif kind == "fade":
            x, y, w, h = map(round, it["box"])
            ramp = (
                Image.linear_gradient("L")
                .resize((w, h))
                .point(lambda v, a=it["alpha"]: int(v * a))
            )
            black = Image.new("RGBA", (w, h), (0, 0, 0, 255))
            black.putalpha(ramp)
            page.alpha_composite(black, (x, y))
        elif kind == "dot":
            d = ImageDraw.Draw(page)
            d.ellipse(
                (
                    it["x"] - it["r"],
                    it["y"] - it["r"],
                    it["x"] + it["r"],
                    it["y"] + it["r"],
                ),
                fill=(*deck.accent, 255),
            )
        elif kind == "logo" and deck.logo is not None:
            x, y, w, h = it["box"]
            lw, lh = logo_size(deck.logo, w, h)
            page.alpha_composite(
                deck.logo.resize((round(lw), round(lh)), Image.LANCZOS),
                (round(x), round(y + (h - lh) / 2)),
            )
        elif kind == "text":
            x, y, w, _h = it["box"]
            face = deck.fonts.face(it["size"], it["bold"])
            d = ImageDraw.Draw(page)
            for i, line in enumerate(it["lines"]):
                lw = face.width(line)
                lx = (
                    x + (w - lw) / 2
                    if it["align"] == "center"
                    else x + w - lw
                    if it["align"] == "right"
                    else x
                )
                face.draw(
                    d, lx, y + it["size"] * (1.0 + 1.3 * i), line, (*it["colour"], 255)
                )
    return page.convert("RGB")


# ---------- drawing: the .pptx ----------


def font_name(path):
    from PIL import ImageFont

    return ImageFont.truetype(str(path), 20).getname()[0]


def complex_font(run, family):
    """The font for Thai (complex script) and East Asian text too, not only Latin. The schema
    wants them in the order latin, ea, cs, right after latin."""
    from pptx.oxml.ns import qn

    rPr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        for old in rPr.findall(qn(tag)):
            rPr.remove(old)
    after = rPr.find(qn("a:latin"))
    for tag in ("a:ea", "a:cs"):
        el = rPr.makeelement(qn(tag), {"typeface": family})
        if after is not None:
            after.addnext(el)
        else:
            rPr.append(el)
        after = el


def set_alpha(shape, alpha):
    """A see-through fill (python-pptx has no setting for it)."""
    from pptx.oxml.ns import qn

    srgb = shape.fill._xPr.find(qn("a:solidFill")).find(qn("a:srgbClr"))
    el = srgb.makeelement(qn("a:alpha"), {"val": str(int(alpha * 100000))})
    srgb.append(el)


def fade_fill(shape, alpha):
    """Black, see-through at the top to `alpha` at the bottom (a gradient with alpha stops)."""
    from pptx.oxml.ns import qn

    spPr = shape.fill._xPr
    for old in spPr.findall(qn("a:solidFill")) + spPr.findall(qn("a:noFill")):
        spPr.remove(old)
    grad = spPr.makeelement(qn("a:gradFill"), {"rotWithShape": "1"})
    stops = grad.makeelement(qn("a:gsLst"), {})
    for pos, a in ((0, 0.0), (100000, alpha)):
        gs = stops.makeelement(qn("a:gs"), {"pos": str(pos)})
        clr = gs.makeelement(qn("a:srgbClr"), {"val": "000000"})
        clr.append(clr.makeelement(qn("a:alpha"), {"val": str(int(a * 100000))}))
        gs.append(clr)
        stops.append(gs)
    grad.append(stops)
    grad.append(grad.makeelement(qn("a:lin"), {"ang": "5400000", "scaled": "0"}))
    geom = spPr.find(qn("a:prstGeom"))
    geom.addnext(grad)


def build_pptx(deck, pages, dest, family, tmp):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Emu, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(deck.W * EMU), Emu(deck.H * EMU)
    blank = prs.slide_layouts[6]
    e = lambda v: Emu(round(v * EMU))  # noqa: E731
    for n, (bg, items, notes) in enumerate(pages, 1):
        s = prs.slides.add_slide(blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor(*bg)
        for it in items:
            kind = it["t"]
            if kind == "image":
                x, y, w, h = it["box"]
                from PIL import Image

                src = pathlib.Path(tmp) / f"p{n}_{len(s.shapes)}.jpg"
                upright(it["path"]).save(src, quality=92)
                pic = s.shapes.add_picture(str(src), e(x), e(y), e(w), e(h))
                with Image.open(src) as img:
                    pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = (
                        cover_crop(img, w, h)
                    )
            elif kind in ("rect", "dot"):
                if kind == "rect":
                    x, y, w, h = it["box"]
                    shp = s.shapes.add_shape(
                        MSO_SHAPE.RECTANGLE, e(x), e(y), e(w), e(h)
                    )
                    rgb, alpha = it["colour"], it["alpha"]
                else:
                    r = it["r"]
                    shp = s.shapes.add_shape(
                        MSO_SHAPE.OVAL,
                        e(it["x"] - r),
                        e(it["y"] - r),
                        e(2 * r),
                        e(2 * r),
                    )
                    rgb, alpha = deck.accent, 1.0
                shp.fill.solid()
                shp.fill.fore_color.rgb = RGBColor(*rgb)
                shp.line.fill.background()
                shp.shadow.inherit = False
                if alpha < 1:
                    set_alpha(shp, alpha)
            elif kind == "fade":
                x, y, w, h = it["box"]
                shp = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, e(x), e(y), e(w), e(h))
                shp.line.fill.background()
                shp.shadow.inherit = False
                fade_fill(shp, it["alpha"])
            elif kind == "logo" and deck.logo_path is not None:
                x, y, w, h = it["box"]
                lw, lh = logo_size(deck.logo, w, h)
                s.shapes.add_picture(
                    str(deck.logo_path), e(x), e(y + (h - lh) / 2), e(lw), e(lh)
                )
            elif kind == "text":
                x, y, w, h = it["box"]
                box = s.shapes.add_textbox(e(x), e(y), e(w), e(h + it["size"] * 0.4))
                tf = box.text_frame
                tf.word_wrap = True
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                tf.vertical_anchor = MSO_ANCHOR.TOP
                p = tf.paragraphs[0]
                p.alignment = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}.get(
                    it["align"], PP_ALIGN.LEFT
                )
                p.line_spacing = 1.15
                run = p.add_run()
                run.text = it["raw"]
                run.font.size = Pt(it["size"] * EMU / 12700)
                run.font.bold = it["bold"]
                run.font.name = family
                complex_font(
                    run, family
                )  # Thai is a complex script: its own font setting
                run.font.color.rgb = RGBColor(*it["colour"])
        if notes:
            s.notes_slide.notes_text_frame.text = notes
    prs.save(dest)


# ---------- the tool ----------


def sheet(pictures, dest):
    from PIL import Image

    w = 480
    tiles = [p.resize((w, round(p.height * w / p.width))) for p in pictures]
    h = max(t.height for t in tiles)
    cols = min(4, len(tiles))
    rows = -(-len(tiles) // cols)
    out = Image.new(
        "RGB", (cols * w + (cols + 1) * 12, rows * h + (rows + 1) * 12), (60, 60, 64)
    )
    for i, t in enumerate(tiles):
        out.paste(t, (12 + (i % cols) * (w + 12), 12 + (i // cols) * (h + 12)))
    out.save(dest, quality=88)


def slides(src, out):
    import tempfile

    from PIL import Image

    import prod_layout as pl
    from prod_uipop import Fonts

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    outlines = (
        [src]
        if src.is_file() and src.suffix.lower() == ".md"
        else sorted(folder.glob("*.md"))
    )
    outlines = [p for p in outlines if p.name.lower() not in ("readme.md", "howto.md")]
    if not outlines:
        fail("push an outline: a .md file with the slides (see prod howto slides)")
    aspect = os.environ.get("ASPECT", "16:9").strip() or "16:9"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    theme_name = os.environ.get("THEME", "light").strip().lower() or "light"
    if theme_name not in THEMES:
        fail(f"THEME must be light or dark: {theme_name}")
    W, H = SIZES[aspect]
    kit_colour, logo_path, _c, _s, font_path = pl.brand()
    raw = os.environ.get("ACCENT", "").strip()
    accent = colour(raw, "ACCENT") if raw else (kit_colour or (47, 107, 255))
    numbers = os.environ.get("NUMBERS", "1").strip() not in ("0", "no", "off")
    fonts = Fonts()
    family = font_name(font_path or pl.kanit("Kanit-Regular.ttf"))
    logo = Image.open(logo_path).convert("RGBA") if logo_path else None
    t0 = time.time()
    for outline in outlines:
        deck_slides = parse(outline.read_text(encoding="utf-8-sig"), outline.name)
        for i, s in enumerate(deck_slides, 1):
            if s["picture"]:
                p = folder / s["picture"]
                if not p.is_file() or p.suffix.lower() not in PICTURE:
                    fail(
                        f"{outline.name} slide {i}: no picture {s['picture']} pushed (jpg, png or webp)"
                    )
        deck = Deck(W, H, fonts, THEMES[theme_name], accent, logo)
        deck.logo_path = logo_path
        stem = outline.stem
        pages, pictures = [], []
        with tempfile.TemporaryDirectory() as tmp:
            for n, s in enumerate(deck_slides, 1):
                deck.where = f"{outline.name} slide {n}"
                bg, items = deck.layout(s, n, len(deck_slides), folder, numbers)
                pages.append((bg, items, s["notes"]))
                pic = paint(deck, bg, items)
                pic.save(
                    out / f"{stem}_{n:02d}_{aspect.replace(':', 'x')}.jpg", quality=92
                )
                pictures.append(pic)
            build_pptx(deck, pages, out / f"{stem}.pptx", family, tmp)
        pictures[0].save(
            out / f"{stem}.pdf",
            save_all=True,
            append_images=pictures[1:],
            resolution=144,
        )
        sheet(pictures, out / f"{stem}_sheet.jpg")
        kinds = ", ".join(s["kind"] for s in deck_slides)
        print(
            f"{outline.name}: {len(deck_slides)} slides ({kinds}) -> {stem}.pptx, {stem}.pdf",
            flush=True,
        )
    print(
        f"done in {time.time() - t0:.0f}s ({W}x{H}, {theme_name}, font {family})",
        flush=True,
    )
