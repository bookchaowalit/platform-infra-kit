"""prod-ai design documents in the brand look, free on the CPU (Pillow, OpenCV):

  brandguide  a brand guideline from the brand kit: logo use, colours, type, examples
  moodboard   pushed pictures laid out as a moodboard with their colour palette
  catalog     a product catalog from catalog.txt: A4 pages, print-shop files
  brochure    a tri-fold A4 brochure from brochure.md: outside and inside, fold lines
  stationery  a letterhead (PDF and Word), an envelope and an email signature

Text is set in the brand font (prod brand) or Kanit; Thai lines break between words.
"""

import colorsys
import os
import pathlib
import re
import sys
import tempfile
import time

from prod_ai import IMAGE

DPI = 300
BLEED_MM = 3.0


def fail(msg):
    sys.exit(msg)


def mm(v, dpi=DPI):
    return round(v / 25.4 * dpi)


def hex_of(c):
    return "#{:02X}{:02X}{:02X}".format(*c)


def cmyk_of(c):
    """A rough CMYK (percent) for a colour, to tell a print shop; prod print converts exactly."""
    r, g, b = (v / 255 for v in c)
    k = 1 - max(r, g, b)
    if k >= 1:
        return 0, 0, 0, 100
    return tuple(
        round(100 * v)
        for v in (
            (1 - r - k) / (1 - k),
            (1 - g - k) / (1 - k),
            (1 - b - k) / (1 - k),
            k,
        )
    )


def luminance(c):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(v) for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ink_on(c):
    return (
        (255, 255, 255)
        if contrast(c, (255, 255, 255)) >= contrast(c, (20, 20, 24))
        else (20, 20, 24)
    )


def tint(c, t):
    """c mixed toward white by t (0-1)."""
    return tuple(round(v + (255 - v) * t) for v in c)


def shade(c, t):
    return tuple(round(v * (1 - t)) for v in c)


def related(c):
    """(secondary, accent): a neighbour and the complement of c, kept as bright as c."""
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in c))
    out = []
    for dh in (0.08, 0.5):
        r, g, b = colorsys.hls_to_rgb(
            (h + dh) % 1, min(0.6, max(0.35, l)), min(1, max(0.45, s))
        )
        out.append((round(r * 255), round(g * 255), round(b * 255)))
    return tuple(out)


def palette(pixels, k=6):
    """k main colours of N x 3 RGB pixels, darkest first, each with its share."""
    import cv2
    import numpy as np

    data = np.float32(pixels.reshape(-1, 3))
    if len(data) > 60000:
        data = data[np.random.default_rng(0).choice(len(data), 60000, replace=False)]
    k = min(k, len(np.unique(data, axis=0)))
    _c, labels, centres = cv2.kmeans(data, k, None, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 30, 1.0),
                                     3, cv2.KMEANS_PP_CENTERS)  # fmt: skip
    share = np.bincount(labels.ravel(), minlength=k) / len(labels)
    cols = [(tuple(round(v) for v in centres[i]), float(share[i])) for i in range(k)]
    return sorted(cols, key=lambda x: luminance(x[0]))


def project_logo(project):
    """logo.png in the project, else its only picture (a logo pushed as cafe.png), else None."""
    project = pathlib.Path(project)
    if (project / "logo.png").is_file():
        return project / "logo.png"
    pics = [
        p
        for p in project.iterdir()
        if p.suffix.lower() in (".png", ".webp", ".jpg", ".jpeg")
        and not p.name.startswith((".", "_"))
    ]
    return pics[0] if len(pics) == 1 else None


def brand_kit(project=None, guess=False):
    """(name, accent colour, logo RGBA or None, font path or None). A logo.png pushed into the
    project is used before the kit's; the colour comes from ACCENT, the kit, else the logo."""
    from PIL import Image

    import prod_layout as pl

    colour, logo_path, _corner, _size, font = pl.brand()
    if (
        project is not None
    ):  # logo.png always; the only picture only for a tool whose input is the logo
        found = project_logo(project) if guess else (pathlib.Path(project) / "logo.png")
        if found is not None and found.is_file():
            logo_path = found
    raw = os.environ.get("ACCENT", "").strip()
    if raw:
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
            fail(f"ACCENT must look like #RRGGBB: {raw}")
        colour = tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
    logo = Image.open(logo_path).convert("RGBA") if logo_path else None
    if colour is None and logo is not None:  # the logo's own main colour
        import numpy as np

        a = np.asarray(logo)
        px = a[a[:, :, 3] > 200][:, :3]
        px = px[(px.max(axis=1) - px.min(axis=1)) > 40]  # leave greys out
        if len(px) > 50:
            colour = max(palette(px, 3), key=lambda x: x[1])[0]
    name = os.environ.get("BRAND_NAME", "").strip() or (
        os.environ.get("BRAND", "").strip() or "Brand"
    )
    return name, colour or (31, 78, 121), logo, font


class Type:
    """Faces and text drawing in the brand font with Kanit for missing letters."""

    def __init__(self):
        from prod_uipop import Fonts

        self.fonts = Fonts()
        self.pl = self.fonts.pl

    def face(self, size, bold=False):
        return self.fonts.face(size, bold)

    def lines(self, text, face, width):
        return self.pl.wrap(text, face, width) or [""]

    def block(
        self,
        d,
        x,
        y,
        text,
        size,
        width,
        fill,
        bold=False,
        gap=1.35,
        align="left",
        most=None,
    ):
        """Wrapped text from the top-left (x, y); returns the y under it."""
        face = self.face(size, bold)
        lines = self.lines(text, face, width)
        if most and len(lines) > most:
            lines = lines[:most]
            while lines[-1] and face.width(lines[-1] + "…") > width:
                lines[-1] = lines[-1][:-1]
            lines[-1] += "…"
        top, _bottom = face.ink("ก")
        for i, line in enumerate(lines):
            base = y - top + i * face.size * gap
            xx = (
                x
                if align == "left"
                else (
                    x + (width - face.width(line)) / 2
                    if align == "center"
                    else x + width - face.width(line)
                )
            )
            face.draw(d, xx, base, line, (*fill, 255))
        return y + len(lines) * face.size * gap


def fit_into(img, w, h, cover=True):
    """img resized to cover (or fit inside) w x h; cover crops the middle."""
    from PIL import Image

    s = (
        max(w / img.width, h / img.height)
        if cover
        else min(w / img.width, h / img.height)
    )
    im = img.resize(
        (max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS
    )
    if not cover:
        return im
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def open_rgba(path):
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("RGBA")


def save_pdf(pages, dest, dpi=DPI):
    pages = [p.convert("RGB") for p in pages]
    pages[0].save(dest, save_all=True, append_images=pages[1:], resolution=dpi)


def to_print(pages, out, stem, size, orient):
    """CMYK print files with bleed for each page (prod print), in out/print/."""
    import prod_print

    with tempfile.TemporaryDirectory() as tmp:
        for i, p in enumerate(pages, 1):
            p.convert("RGB").save(
                pathlib.Path(tmp) / f"{stem}_{i:02d}.png", dpi=(DPI, DPI)
            )
        env = {
            "SIZE": size,
            "ORIENT": orient,
            "FIT": "mirror",
            "BLEED": f"{BLEED_MM:g}",
            "DPI": str(DPI),
        }
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            (out / "print").mkdir(exist_ok=True)
            prod_print.print_files(tmp, out / "print")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def sheet(pages, dest, height=700):
    from PIL import Image

    thumbs = [
        p.convert("RGB").resize((round(p.width * height / p.height), height))
        for p in pages
    ]
    W = sum(t.width for t in thumbs) + 20 * (len(thumbs) + 1)
    out = Image.new("RGB", (W, height + 40), (40, 40, 44))
    x = 20
    for t in thumbs:
        out.paste(t, (x, 20))
        x += t.width + 20
    out.save(dest, quality=88)


# ---------- brandguide ----------


def brandguide(src, out):
    """A brand guideline (16:9 pages) from the brand kit (prod brand) or a pushed logo.png.

    BRAND_NAME='..'  the name on the cover (default: the kit's name)
    TAGLINE='..'     a line under it
    ACCENT=#RRGGBB   the main colour (default: the kit's, else the logo's)
    Pages: cover, the logo and its clear space and smallest size, what not to do with it,
    the colours (HEX, RGB, CMYK, tints, which text colour reads on each), the type, and
    two examples (a post and a name card).
    Output: brandguide.pdf, brandguide_01.png ..., brand_colors.css and brand_colors.json."""
    from PIL import Image, ImageDraw, ImageFilter

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    name, primary, logo, font = brand_kit(project, guess=True)
    if logo is None:
        fail(
            "brandguide: no logo: set up a brand kit (prod brand <name> logo.png) or push logo.png"
        )
    tagline = os.environ.get("TAGLINE", "").strip()
    W, H = 1920, 1080
    T = Type()
    secondary, accent = related(primary)
    dark, light = (28, 28, 32), (246, 244, 240)
    t0 = time.time()
    pages = []

    def page(title, number):
        im = Image.new("RGB", (W, H), light)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 24, H), fill=primary)
        T.block(d, 120, 70, title, 64, W - 240, dark, bold=True)
        T.block(
            d,
            W - 220,
            H - 70,
            f"{name}  {number:02d}",
            22,
            160,
            (120, 120, 126),
            align="right",
        )
        return im, d

    def logo_at(im, x, y, h, lg=logo):
        lw = round(lg.width * h / lg.height)
        if lw > W * 0.5:
            lw, h = round(W * 0.5), round(lg.height * W * 0.5 / lg.width)
        im.paste(
            lg.resize((lw, h), Image.LANCZOS),
            (round(x), round(y)),
            lg.resize((lw, h), Image.LANCZOS),
        )
        return lw, h

    # 1 cover
    im = Image.new("RGB", (W, H), primary)
    d = ImageDraw.Draw(im)
    lw, lh = logo_at(im, 140, 200, 320, readable(logo, primary))
    ink = ink_on(primary)
    y = T.block(d, 140, 200 + lh + 80, name, 96, W - 280, ink, bold=True)
    T.block(
        d, 140, y + 10, tagline or "คู่มือการใช้แบรนด์ (Brand Guidelines)", 36, W - 280, ink
    )
    pages.append(im)

    # 2 logo: on light, on the brand colour, on dark; clear space; smallest size
    im, d = page("โลโก้ (Logo)", 2)
    tiles = ((light, "บนพื้นสว่าง"), (primary, "บนสีแบรนด์"), (dark, "บนพื้นเข้ม"))
    tw, th = 500, 300
    for i, (bg, label) in enumerate(tiles):
        x = 120 + i * (tw + 60)
        d.rectangle((x, 220, x + tw, 220 + th), fill=bg, outline=(210, 210, 214))
        lg = readable(logo, bg)
        s = min((tw - 120) / lg.width, (th - 120) / lg.height)
        small = lg.resize((round(lg.width * s), round(lg.height * s)), Image.LANCZOS)
        im.paste(
            small, (x + (tw - small.width) // 2, 220 + (th - small.height) // 2), small
        )
        T.block(d, x, 540, label, 26, tw, (90, 90, 96))
    # clear space: a margin of a quarter of the logo's height all round
    cs_h = 140
    lw = round(logo.width * cs_h / logo.height)
    if lw > 520:
        lw, cs_h = 520, round(logo.height * 520 / logo.width)
    m = round(cs_h * 0.25)
    x0, y0 = 120 + m, 650 + m
    d.rectangle((x0 - m, y0 - m, x0 + lw + m, y0 + cs_h + m), outline=accent, width=3)
    d.rectangle((x0, y0, x0 + lw, y0 + cs_h), outline=(180, 180, 186), width=1)
    logo_at(im, x0, y0, cs_h)
    T.block(d, x0 + lw + m + 60, 660, "พื้นที่ว่างรอบโลโก้: อย่างน้อย 1/4 ของความสูงโลโก้ทุกด้าน "
            "ห้ามมีตัวอักษรหรือภาพอื่นในกรอบสีนี้", 28, 760, dark)  # fmt: skip
    T.block(
        d,
        x0 + lw + m + 60,
        800,
        "ขนาดเล็กสุด: สูง 24 px บนจอ, 10 mm บนกระดาษ",
        28,
        760,
        dark,
    )
    pages.append(im)

    # 3 what not to do
    im, d = page("สิ่งที่ห้ามทำกับโลโก้", 3)
    lg = readable(logo, (255, 255, 255))
    base_h = 150
    base = lg.resize((round(lg.width * base_h / lg.height), base_h), Image.LANCZOS)
    if base.width > 320:
        base = lg.resize((320, round(lg.height * 320 / lg.width)), Image.LANCZOS)
    wrong = []
    wrong.append(
        (base.resize((round(base.width * 1.6), round(base.height * 0.7))), "ห้ามยืดหรือบีบ")
    )
    wrong.append((base.rotate(18, expand=True, resample=Image.BICUBIC), "ห้ามหมุน"))
    r, g, b, a = base.split()
    wrong.append((Image.merge("RGBA", (b, r, g, a)), "ห้ามเปลี่ยนสี"))
    wrong.append((base.filter(ImageFilter.GaussianBlur(0)), "ห้ามวางบนภาพที่รก"))
    tw, th = 380, 320
    for i, (pic, label) in enumerate(wrong):
        x = 120 + i * (tw + 40)
        if i == 3:
            import numpy as np

            noise = (np.random.default_rng(2).random((th, tw, 3)) * 255).astype("uint8")
            tile = Image.fromarray(noise).filter(ImageFilter.GaussianBlur(3))
        else:
            tile = Image.new("RGB", (tw, th), (255, 255, 255))
        s = min(1.0, (tw - 60) / pic.width, (th - 60) / pic.height)
        pic = pic.resize(
            (max(1, round(pic.width * s)), max(1, round(pic.height * s))), Image.LANCZOS
        )
        tile.paste(pic, ((tw - pic.width) // 2, (th - pic.height) // 2), pic)
        im.paste(tile, (x, 240))
        dd = ImageDraw.Draw(im)
        dd.line((x + 20, 260, x + 80, 320), fill=(220, 40, 40), width=8)
        dd.line((x + 80, 260, x + 20, 320), fill=(220, 40, 40), width=8)
        T.block(dd, x, 600, label, 30, tw, dark)
    pages.append(im)

    # 4 colours
    im, d = page("สี (Colours)", 4)
    swatches = (
        ("สีหลัก", primary),
        ("สีรอง", secondary),
        ("สีเน้น", accent),
        ("สีเข้ม", dark),
        ("สีพื้น", light),
    )
    sw = 300
    for i, (label, c) in enumerate(swatches):
        x = 120 + i * (sw + 34)
        d.rectangle((x, 220, x + sw, 520), fill=c, outline=(210, 210, 214))
        txt = ink_on(c)
        T.block(d, x + 24, 240, label, 30, sw - 48, txt, bold=True)
        ratio = contrast(c, txt)
        T.block(d, x + 24, 460, f"ตัวอักษรนี้อ่านได้ {ratio:.1f}:1", 20, sw - 48, txt)
        c_, m_, y_, k_ = cmyk_of(c)
        info = f"HEX {hex_of(c)}|RGB {c[0]} {c[1]} {c[2]}|CMYK {c_} {m_} {y_} {k_}"
        yy = 540
        for line in info.split("|"):
            yy = T.block(d, x, yy, line, 24, sw, dark)
        for j, t in enumerate((0.2, 0.4, 0.6, 0.8)):
            tx = x + j * (sw // 4)
            d.rectangle((tx, 680, tx + sw // 4 - 6, 760), fill=tint(c, t))
        T.block(d, x, 772, "อ่อนลง 20-80%", 18, sw, (120, 120, 126))
    T.block(d, 120, 860, "CMYK เป็นค่าประมาณ ไฟล์สำหรับโรงพิมพ์ใช้ prod print แปลงสีให้ตรงกระดาษ "
            "ตัวเลข x:1 คือความต่างของสีตัวอักษรกับพื้น ควรได้ 4.5:1 ขึ้นไป", 24, W - 240, (90, 90, 96))  # fmt: skip
    pages.append(im)

    # 5 type
    im, d = page("ตัวอักษร (Typography)", 5)
    font_name = pathlib.Path(font).stem if font else "Kanit"
    T.block(d, 120, 200, f"ฟอนต์: {font_name}", 32, W - 240, (90, 90, 96))
    y = 270
    for label, size, bold in (
        ("หัวเรื่อง", 80, True),
        ("หัวข้อรอง", 52, True),
        ("เนื้อความ", 32, False),
        ("คำอธิบายภาพ", 22, False),
    ):
        T.block(d, 120, y + size * 0.25, f"{label} {size}px", 20, 260, accent)
        y = (
            T.block(
                d,
                400,
                y,
                "สวัสดีครับ ยินดีต้อนรับ Welcome 0123456789",
                size,
                W - 520,
                dark,
                bold=bold,
            )
            + 30
        )
    pages.append(im)

    # 6 examples: a post and a name card
    im, d = page("ตัวอย่างการใช้งาน", 6)
    post = Image.new("RGB", (480, 600), primary)
    pd = ImageDraw.Draw(post)
    small = readable(logo, primary)
    s = 90 / small.height
    small = small.resize((max(1, round(small.width * s)), 90), Image.LANCZOS)
    if small.width > 300:
        small = small.resize(
            (300, max(1, round(small.height * 300 / small.width))), Image.LANCZOS
        )
    post.paste(small, (40, 40), small)
    T.block(pd, 40, 300, "โปรโมชันใหม่ เดือนนี้เท่านั้น", 52, 400, ink_on(primary), bold=True)
    pd.rounded_rectangle((40, 500, 280, 560), 30, fill=accent)
    T.block(pd, 40, 510, "สั่งซื้อเลย", 30, 240, ink_on(accent), bold=True, align="center")
    im.paste(post, (120, 220))
    card = Image.new("RGB", (900, 550), (255, 255, 255))
    cd = ImageDraw.Draw(card)
    cd.rectangle((0, 0, 900, 30), fill=primary)
    lg = readable(logo, (255, 255, 255))
    s = 110 / lg.height
    lg = lg.resize((max(1, round(lg.width * s)), 110), Image.LANCZOS)
    if lg.width > 360:
        lg = lg.resize((360, max(1, round(lg.height * 360 / lg.width))), Image.LANCZOS)
    card.paste(lg, (60, 90), lg)
    yy = T.block(cd, 60, 290, "ชื่อ นามสกุล", 44, 780, dark, bold=True)
    T.block(cd, 60, yy, "ตำแหน่ง | 08x-xxx-xxxx | name@brand.com", 26, 780, (90, 90, 96))
    im.paste(card, (700, 240))
    d.rectangle((700, 240, 1600, 790), outline=(210, 210, 214))
    pages.append(im)

    for i, p in enumerate(pages, 1):
        p.save(out / f"brandguide_{i:02d}.png")
    save_pdf(pages, out / "brandguide.pdf", dpi=144)
    css = (
        ":root {\n"
        + "".join(
            f"  --brand-{k}: {hex_of(c)};\n"
            for k, c in (
                ("primary", primary),
                ("secondary", secondary),
                ("accent", accent),
                ("dark", dark),
                ("light", light),
            )
        )
        + "}\n"
    )
    (out / "brand_colors.css").write_text(css, encoding="utf-8")
    import json

    (out / "brand_colors.json").write_text(json.dumps(
        {k: {"hex": hex_of(c), "rgb": list(c), "cmyk": list(cmyk_of(c))}
         for k, c in (("primary", primary), ("secondary", secondary), ("accent", accent), ("dark", dark), ("light", light))},
        indent=2), encoding="utf-8")  # fmt: skip
    print(f"brandguide: {len(pages)} pages for {name}, main colour {hex_of(primary)} -> brandguide.pdf, "
          f"brand_colors.css in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


def readable(logo, bg):
    from prod_namecard import readable_logo

    return readable_logo(logo, bg, ink_on(bg))


# ---------- moodboard ----------


def moodboard(src, out):
    """The project's pictures laid out as a moodboard with their colour palette.

    TITLE='..'     a heading; WORDS='calm, natural, premium' keywords under it
    SIZE=wide      wide (1920x1080), A3 (landscape, print) or square (2000x2000)
    COLORS=6       colours in the palette (3-10)
    Output: moodboard.jpg (and moodboard.pdf for A3), palette.txt and palette.css."""
    import numpy as np
    from PIL import Image, ImageDraw

    out = pathlib.Path(out)
    files = [f for f in sorted(pathlib.Path(src).iterdir() if pathlib.Path(src).is_dir() else [pathlib.Path(src)])
             if f.suffix.lower() in IMAGE and not f.name.startswith((".", "_"))]  # fmt: skip
    if len(files) < 2:
        fail("moodboard: push at least 2 pictures")
    size = os.environ.get("SIZE", "wide").strip().lower() or "wide"
    dims = {
        "wide": (1920, 1080),
        "a3": (mm(420, 200), mm(297, 200)),
        "square": (2000, 2000),
    }
    if size not in dims:
        fail(f"SIZE must be wide, A3 or square: {size}")
    W, H = dims[size]
    k = int(float(os.environ.get("COLORS", "6") or 6))
    if not 3 <= k <= 10:
        fail("COLORS must be 3-10")
    title = os.environ.get("TITLE", "").strip()
    words = [w.strip() for w in os.environ.get("WORDS", "").split(",") if w.strip()]
    t0 = time.time()
    T = Type()
    u = min(W, H)
    pad = round(u * 0.025)
    bg = (244, 241, 236)
    board = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(board)
    pics = [open_rgba(f).convert("RGB") for f in files[:24]]
    # palette from every picture
    px = np.concatenate(
        [
            np.asarray(p.resize((120, round(120 * p.height / p.width)))).reshape(-1, 3)
            for p in pics
        ]
    )
    cols = palette(px, k)
    header = 0
    if title or words:
        y = (
            T.block(
                d, pad, pad, title, round(u * 0.05), W * 0.6, (30, 30, 34), bold=True
            )
            if title
            else pad
        )
        if words:
            T.block(
                d,
                pad,
                y,
                "  ·  ".join(words),
                round(u * 0.022),
                W * 0.6,
                (100, 100, 106),
            )
        header = round(u * 0.14)
    strip = round(u * 0.09)
    area_top, area_h = pad + header, H - 2 * pad - header - strip - pad
    # masonry: columns by count, each picture keeps its shape, columns end at the same line
    ncol = 2 if len(pics) <= 3 else (3 if len(pics) <= 8 else 4)
    if W < H:
        ncol = max(2, ncol - 1)
    colw = (W - pad * (ncol + 1)) / ncol
    columns = [[] for _ in range(ncol)]
    heights = [0.0] * ncol
    for p in sorted(pics, key=lambda p: -p.height / p.width):
        i = heights.index(min(heights))
        columns[i].append(p)
        heights[i] += colw * p.height / p.width + pad
    for i, col in enumerate(columns):
        if not col:
            continue
        natural = sum(colw * p.height / p.width for p in col)
        gaps = pad * (len(col) - 1)
        scale = (
            area_h - gaps
        ) / natural  # stretch or squeeze each picture's height a little: cropped
        y = area_top
        x = round(pad + i * (colw + pad))
        for j, p in enumerate(col):
            h = (
                round(colw * p.height / p.width * scale)
                if j < len(col) - 1
                else round(area_top + area_h - y)
            )
            board.paste(fit_into(p, round(colw), max(1, h)), (x, round(y)))
            y += h + pad
    # the palette
    sy = H - pad - strip
    sw = (W - pad * (k + 1)) / k
    rows = []
    for i, (c, share) in enumerate(cols):
        x = round(pad + i * (sw + pad))
        d.rounded_rectangle(
            (x, sy, round(x + sw), sy + strip), round(strip * 0.15), fill=c
        )
        T.block(
            d,
            x + round(strip * 0.15),
            sy + strip * 0.55,
            hex_of(c),
            round(strip * 0.22),
            sw,
            ink_on(c),
            bold=True,
        )
        rows.append(f"{hex_of(c)}\t{c[0]} {c[1]} {c[2]}\t{share * 100:.0f}%")
    board.save(out / "moodboard.jpg", quality=92)
    if size == "a3":
        save_pdf([board], out / "moodboard.pdf", dpi=200)
    (out / "palette.txt").write_text(
        "hex\trgb\tshare of the pictures\n" + "\n".join(rows) + "\n", encoding="utf-8"
    )
    (out / "palette.css").write_text(
        ":root {\n"
        + "".join(f"  --mood-{i + 1}: {hex_of(c)};\n" for i, (c, _s) in enumerate(cols))
        + "}\n",
        encoding="utf-8",
    )
    print(
        f"moodboard: {len(pics)} pictures, {k} colours -> moodboard.jpg, palette.txt in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- catalog ----------


def parse_catalog(text):
    """(title, sub, info, [(section, [item])]) from catalog.txt; item: name, price, desc, image, sku."""
    title, sub, info, sections = "", "", "", []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif line.startswith("# "):
            title = line[2:].strip()
        elif re.match(r"(?i)^(sub|info)\s*:", line):
            key, _, value = line.partition(":")
            if key.strip().lower() == "sub":
                sub = value.strip()
            else:
                info = value.strip()
        elif line.startswith("- "):
            parts = [p.strip() for p in line[2:].split("|")]
            if not parts[0]:
                raise ValueError(f"line {n}: an item needs a name")
            parts += [""] * (5 - len(parts))
            if not sections:
                sections.append(("", []))
            sections[-1][1].append(
                {
                    "name": parts[0],
                    "price": parts[1],
                    "desc": parts[2],
                    "image": parts[3],
                    "sku": parts[4],
                }
            )
        else:
            raise ValueError(
                f"line {n}: start with '# ', '## ', '- ', 'sub:' or 'info:': {line}"
            )
    if not any(items for _s, items in sections):
        raise ValueError(
            "no items (a line '- name | price | description | picture.jpg | code')"
        )
    return title, sub, info, [(s, items) for s, items in sections if items]


def catalog(src, out):
    """A product catalog from a pushed catalog.txt:
        # ชื่อแคตตาล็อก
        sub: คอลเลกชันฤดูร้อน
        info: LINE @shop · 08x-xxx-xxxx
        ## หมวด
        - ชื่อสินค้า | 390.- | คำอธิบาย | picture.jpg | SKU-01
    COLS=2         products across (2 or 3); rows follow (3 or 4 a page)
    ACCENT=#hex    the price and heading colour (default: the brand's)
    PAPER=coated   for the print files (as prod print)
    Output: catalog.pdf (every page, for the screen), catalog_01.png ..., catalog_sheet.jpg
    and print/ (CMYK print files with 3 mm bleed per page)."""
    from PIL import Image, ImageDraw

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    spec = project / "catalog.txt"
    if not spec.is_file():
        fail("catalog: push a catalog.txt (see prod tools catalog)")
    try:
        title, sub, info, sections = parse_catalog(spec.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        fail(f"catalog.txt: {e}")
    cols = int(float(os.environ.get("COLS", "2") or 2))
    if cols not in (2, 3):
        fail("COLS must be 2 or 3")
    rows = 3
    name, accent, logo, _font = brand_kit(project)
    W, H = mm(210), mm(297)
    T = Type()
    margin = mm(14)
    dark, grey, paper = (28, 28, 32), (110, 110, 116), (255, 255, 255)
    t0 = time.time()
    pages = []
    # the cover: the first item's picture, the title over a band
    cover = Image.new("RGB", (W, H), accent)
    cd = ImageDraw.Draw(cover)
    first = next((it for _s, items in sections for it in items if it["image"]), None)
    if first and (project / first["image"]).is_file():
        cover.paste(
            fit_into(
                open_rgba(project / first["image"]).convert("RGB"), W, round(H * 0.62)
            ),
            (0, 0),
        )
    cd.rectangle((0, round(H * 0.62), W, H), fill=accent)
    ink = ink_on(accent)
    y = T.block(
        cd,
        margin,
        round(H * 0.66),
        title or name,
        mm(13),
        W - 2 * margin,
        ink,
        bold=True,
    )
    if sub:
        T.block(cd, margin, y + mm(2), sub, mm(6), W - 2 * margin, ink)
    if logo is not None:
        lg = readable(logo, accent)
        s = mm(16) / lg.height
        lg = lg.resize((max(1, round(lg.width * s)), mm(16)), Image.LANCZOS)
        cover.paste(lg, (W - margin - lg.width, H - margin - lg.height), lg)
    pages.append(cover)
    cellw = (W - 2 * margin - (cols - 1) * mm(6)) / cols
    top = margin + mm(16)
    cellh = (H - top - margin - mm(10) - (rows - 1) * mm(6)) / rows
    # room under each picture: a name of two lines, a description of three and the code
    text_h = (
        mm(2.5) + mm(4.6) * 1.35 * 2 + mm(3.2) * 1.35 * 3 + mm(0.5) + mm(2.6) * 1.35
    )
    photo_h = round(max(cellh * 0.35, cellh - text_h))
    missing = []
    for section, items in sections:
        for start in range(0, len(items), cols * rows):
            im = Image.new("RGB", (W, H), paper)
            d = ImageDraw.Draw(im)
            T.block(
                d,
                margin,
                margin,
                section or title,
                mm(7),
                W - 2 * margin,
                accent,
                bold=True,
            )
            d.line(
                (margin, margin + mm(12), W - margin, margin + mm(12)),
                fill=accent,
                width=mm(0.6),
            )
            for j, it in enumerate(items[start : start + cols * rows]):
                r, c = divmod(j, cols)
                x = round(margin + c * (cellw + mm(6)))
                y = round(top + r * (cellh + mm(6)))
                ph = photo_h
                d.rectangle((x, y, round(x + cellw), y + ph), fill=(242, 241, 238))
                if it["image"]:
                    p = project / it["image"]
                    if p.is_file():
                        pic = fit_into(
                            open_rgba(p), round(cellw) - mm(4), ph - mm(4), cover=False
                        )
                        im.paste(
                            pic,
                            (
                                x + (round(cellw) - pic.width) // 2,
                                y + (ph - pic.height) // 2,
                            ),
                            pic,
                        )
                    else:
                        missing.append(it["image"])
                price_w = (
                    T.face(mm(4.6), True).width(it["price"]) + mm(3)
                    if it["price"]
                    else 0
                )
                ty = T.block(
                    d,
                    x,
                    y + ph + mm(2.5),
                    it["name"],
                    mm(4.6),
                    max(cellw * 0.35, cellw - price_w),
                    dark,
                    bold=True,
                    most=2,
                )
                if it["price"]:
                    T.block(
                        d,
                        x,
                        y + ph + mm(2.5),
                        it["price"],
                        mm(4.6),
                        cellw,
                        accent,
                        bold=True,
                        align="right",
                    )
                if it["desc"]:
                    ty = T.block(d, x, ty, it["desc"], mm(3.2), cellw, grey, most=3)
                if it["sku"]:
                    T.block(
                        d, x, ty + mm(0.5), it["sku"], mm(2.6), cellw, (150, 150, 156)
                    )
            foot = f"{info}    {len(pages) + 1}" if info else str(len(pages) + 1)
            T.block(
                d,
                margin,
                H - margin - mm(3),
                foot,
                mm(2.8),
                W - 2 * margin,
                grey,
                align="right",
            )
            pages.append(im)
    if missing:
        fail(f"catalog: pictures not in the project: {', '.join(sorted(set(missing)))}")
    for i, p in enumerate(pages, 1):
        p.save(out / f"catalog_{i:02d}.png", dpi=(DPI, DPI))
    save_pdf(pages, out / "catalog.pdf")
    sheet(pages, out / "catalog_sheet.jpg")
    to_print(pages, out, "catalog", "A4", "portrait")
    n = sum(len(items) for _s, items in sections)
    print(f"catalog: {n} products in {len(sections)} section(s), {len(pages)} pages -> catalog.pdf, print/ "
          f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- brochure ----------


def parse_brochure(text):
    """Up to six panels from brochure.md, split by ---: [{title, sub, body lines, image}]."""
    panels = []
    for n, chunk in enumerate(re.split(r"^\s*---\s*$", text, flags=re.MULTILINE), 1):
        p = {"title": "", "sub": "", "body": [], "image": ""}
        for raw in chunk.splitlines():
            line = raw.rstrip()
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                p["title"] = s.lstrip("#").strip()
            elif re.match(r"(?i)^image\s*:", s):
                p["image"] = s.split(":", 1)[1].strip()
            elif re.match(r"(?i)^sub\s*:", s):
                p["sub"] = s.split(":", 1)[1].strip()
            else:
                p["body"].append(s)
        if any((p["title"], p["sub"], p["body"], p["image"])):
            panels.append(p)
    if not panels:
        raise ValueError("no panels")
    if len(panels) > 6:
        raise ValueError(f"{len(panels)} panels: a tri-fold has 6 (split by ---)")
    return panels + [{"title": "", "sub": "", "body": [], "image": ""}] * (
        6 - len(panels)
    )


def brochure(src, out):
    """A tri-fold A4 brochure (folded in three, roll fold) from a pushed brochure.md: six
    panels split by ---, in reading order: 1 the front cover, 2-4 the inside, 5 the flap seen
    on opening, 6 the back (contact). In each panel: `# heading`, `sub: ...`, text lines
    (`- ` for points) and `image: picture.jpg`.
    ACCENT=#hex  heading colour (default: the brand's)
    Output: brochure_outside.png and brochure_inside.png (A4 landscape, 300 dpi),
    brochure_preview.jpg (both with the folds dashed), brochure.pdf and print/ (CMYK)."""
    from PIL import Image, ImageDraw

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    spec = project / "brochure.md"
    if not spec.is_file():
        fail("brochure: push a brochure.md (see prod tools brochure)")
    try:
        panels = parse_brochure(spec.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        fail(f"brochure.md: {e}")
    name, accent, logo, _font = brand_kit(project)
    T = Type()
    W, H = mm(297), mm(210)
    widths = (mm(97), mm(100), mm(100))  # the panel that folds in is 3 mm narrower
    dark, grey = (28, 28, 32), (90, 90, 96)
    t0 = time.time()
    missing = []

    def draw_panel(im, x, w, p, cover=False):
        d = ImageDraw.Draw(im)
        pad = mm(8)
        y = pad
        if cover:
            d.rectangle((x, 0, x + w, H), fill=accent)
            ink = ink_on(accent)
            if p["image"]:
                path = project / p["image"]
                if path.is_file():
                    im.paste(
                        fit_into(open_rgba(path).convert("RGB"), w, round(H * 0.58)),
                        (x, 0),
                    )
                else:
                    missing.append(p["image"])
            y = round(H * 0.62)
            y = T.block(
                d, x + pad, y, p["title"] or name, mm(9), w - 2 * pad, ink, bold=True
            )
            if p["sub"]:
                y = T.block(d, x + pad, y + mm(1), p["sub"], mm(4.5), w - 2 * pad, ink)
            for line in p["body"]:  # the cover's own lines, under the title
                text = line.removeprefix("- ")
                y = T.block(d, x + pad, y + mm(1), text, mm(3.4), w - 2 * pad, ink)
            if y > H - pad - mm(14):
                fail(
                    "brochure: the cover has more text than fits above the logo; shorten it"
                )
            if logo is not None:
                lg = readable(logo, accent)
                s = mm(12) / lg.height
                lg = lg.resize((max(1, round(lg.width * s)), mm(12)), Image.LANCZOS)
                if lg.width > w - 2 * pad:
                    lg = lg.resize(
                        (
                            w - 2 * pad,
                            max(1, round(lg.height * (w - 2 * pad) / lg.width)),
                        ),
                        Image.LANCZOS,
                    )
                im.paste(lg, (x + pad, H - pad - lg.height), lg)
            return
        if p["image"]:
            path = project / p["image"]
            if path.is_file():
                ph = round(H * 0.36)
                im.paste(
                    fit_into(open_rgba(path).convert("RGB"), w - 2 * pad, ph),
                    (x + pad, y),
                )
                y += ph + mm(5)
            else:
                missing.append(p["image"])
        if p["title"]:
            y = T.block(
                d, x + pad, y, p["title"], mm(6.5), w - 2 * pad, accent, bold=True
            ) + mm(1)
        if p["sub"]:
            y = T.block(
                d, x + pad, y, p["sub"], mm(4.2), w - 2 * pad, dark, bold=True
            ) + mm(1)
        for line in p["body"]:
            if line.startswith("- "):
                d.ellipse(
                    (x + pad, y + mm(1.6), x + pad + mm(1.6), y + mm(3.2)), fill=accent
                )
                y = T.block(
                    d, x + pad + mm(4), y, line[2:], mm(3.6), w - 2 * pad - mm(4), dark
                ) + mm(0.8)
            else:
                y = T.block(d, x + pad, y, line, mm(3.6), w - 2 * pad, grey) + mm(1.5)
        if y > H - pad:
            fail(
                f"brochure: the panel '{p['title'] or p['body'][:1]}' has more text than fits; shorten it"
            )

    outside = Image.new("RGB", (W, H), (255, 255, 255))
    inside = Image.new("RGB", (W, H), (255, 255, 255))
    # outside, left to right: 5 the flap (97 mm), 6 the back, 1 the cover; inside: 2, 3, 4 (97 mm)
    xs_out = (0, widths[0], widths[0] + widths[1])
    draw_panel(outside, xs_out[0], widths[0], panels[4])
    draw_panel(outside, xs_out[1], widths[1], panels[5])
    draw_panel(outside, xs_out[2], W - xs_out[2], panels[0], cover=True)
    xs_in = (0, mm(100), mm(200))
    for i, x in enumerate(xs_in):
        draw_panel(inside, x, (mm(100) if i < 2 else W - x), panels[1 + i])
    if missing:
        fail(
            f"brochure: pictures not in the project: {', '.join(sorted(set(missing)))}"
        )
    outside.save(out / "brochure_outside.png", dpi=(DPI, DPI))
    inside.save(out / "brochure_inside.png", dpi=(DPI, DPI))
    previews = []
    for im, folds in ((outside, xs_out[1:]), (inside, xs_in[1:])):
        p = im.copy()
        d = ImageDraw.Draw(p)
        for fx in folds:
            for yy in range(0, H, mm(6)):
                d.line((fx, yy, fx, yy + mm(3)), fill=(255, 60, 60), width=mm(0.4))
        previews.append(p)
    sheet(previews, out / "brochure_preview.jpg")
    save_pdf([outside, inside], out / "brochure.pdf")
    to_print([outside, inside], out, "brochure", "A4", "landscape")
    used = sum(1 for p in panels if any((p["title"], p["sub"], p["body"], p["image"])))
    print(f"brochure: {used} of 6 panels -> brochure_outside.png, brochure_inside.png, brochure.pdf, print/ "
          f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- stationery ----------


def stationery(src, out):
    """A letterhead, an envelope and an email signature from a pushed stationery.txt
    (the same lines as namecard.txt: company, tagline, name, role, phone, email, line, web,
    address; one block).
    Output: letterhead.pdf (A4, print), letterhead.docx (a Word template to type letters in:
    the header and footer are set), envelope_dl.pdf (220x110 mm), signature.html (paste into
    Gmail or Outlook) and stationery_sheet.jpg."""
    from PIL import Image, ImageDraw

    from prod_namecard import parse

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    spec = project / "stationery.txt"
    if not spec.is_file():
        spec = project / "namecard.txt"
    if not spec.is_file():
        fail(
            "stationery: push a stationery.txt (company:, name:, phone:, email:, web:, address: ...)"
        )
    person = parse(spec.read_text(encoding="utf-8-sig"))[0]
    name, accent, logo, _font = brand_kit(project)
    company = person.get("company") or name
    T = Type()
    dark, grey = (28, 28, 32), (100, 100, 106)
    t0 = time.time()
    contact = "  ·  ".join(
        v
        for v in (
            person.get("phone"),
            person.get("email"),
            person.get("web"),
            person.get("line"),
        )
        if v
    )
    # letterhead
    W, H = mm(210), mm(297)
    lh = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(lh)
    m = mm(20)
    d.rectangle((0, 0, W, mm(4)), fill=accent)
    x = m
    if logo is not None:
        lg = readable(logo, (255, 255, 255))
        s = mm(16) / lg.height
        lg = lg.resize((max(1, round(lg.width * s)), mm(16)), Image.LANCZOS)
        lh.paste(lg, (m, mm(14)), lg)
        x = m + lg.width + mm(6)
    y = T.block(d, x, mm(15), company, mm(5.5), W - x - m, dark, bold=True)
    if person.get("tagline"):
        T.block(d, x, y, person["tagline"], mm(3.4), W - x - m, grey)
    d.line((m, mm(36), W - m, mm(36)), fill=accent, width=mm(0.5))
    fy = H - mm(22)
    d.line((m, fy, W - m, fy), fill=(220, 220, 224), width=mm(0.3))
    y = T.block(
        d,
        m,
        fy + mm(3),
        person.get("address", ""),
        mm(3),
        W - 2 * m,
        grey,
        align="center",
    )
    T.block(d, m, y, contact, mm(3), W - 2 * m, grey, align="center")
    lh.save(out / "letterhead.png", dpi=(DPI, DPI))
    save_pdf([lh], out / "letterhead.pdf")
    # envelope DL
    EW, EH = mm(220), mm(110)
    env = Image.new("RGB", (EW, EH), (255, 255, 255))
    ed = ImageDraw.Draw(env)
    ex = mm(12)
    if logo is not None:
        lg2 = lg.resize(
            (round(lg.width * 0.75), round(lg.height * 0.75)), Image.LANCZOS
        )
        env.paste(lg2, (mm(12), mm(10)), lg2)
        ex = mm(12) + lg2.width + mm(4)
    yy = T.block(ed, ex, mm(10), company, mm(4.2), mm(110), dark, bold=True)
    T.block(ed, ex, yy, person.get("address", ""), mm(2.8), mm(90), grey)
    ed.rectangle((0, EH - mm(3), EW, EH), fill=accent)
    save_pdf([env], out / "envelope_dl.pdf")
    # Word letterhead: the picture parts in the header and footer, a Thai font for the body
    try:
        import docx
        from docx.shared import Mm, Pt
    except ImportError:
        docx = None
    if docx is not None:
        doc = docx.Document()
        sec = doc.sections[0]
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.top_margin, sec.bottom_margin = Mm(42), Mm(30)
        sec.left_margin = sec.right_margin = Mm(20)
        sec.header_distance, sec.footer_distance = Mm(8), Mm(8)
        with tempfile.TemporaryDirectory() as tmp:
            head = lh.crop((0, 0, W, mm(38)))
            foot = lh.crop((0, fy - mm(2), W, H - mm(4)))
            hp, fp = pathlib.Path(tmp) / "h.png", pathlib.Path(tmp) / "f.png"
            head.save(hp, dpi=(DPI, DPI))
            foot.save(fp, dpi=(DPI, DPI))
            sec.header.paragraphs[0].paragraph_format.left_indent = Mm(-20)
            sec.header.paragraphs[0].add_run().add_picture(str(hp), width=Mm(210))
            sec.footer.paragraphs[0].paragraph_format.left_indent = Mm(-20)
            sec.footer.paragraphs[0].add_run().add_picture(str(fp), width=Mm(210))
        style = doc.styles["Normal"]
        style.font.name = "Sarabun"
        style.font.size = Pt(15)
        style.element.rPr.rFonts.set(docx.oxml.ns.qn("w:cs"), "Sarabun")
        style.element.rPr.rFonts.set(docx.oxml.ns.qn("w:eastAsia"), "Sarabun")
        doc.add_paragraph("วันที่ ...")
        doc.add_paragraph("เรียน ...")
        doc.add_paragraph("")
        doc.save(out / "letterhead.docx")
    # email signature: inline styles only (mail programs drop style sheets)
    from html import escape as esc

    c = hex_of(accent)
    rows = "".join(
        f"<div>{esc(v)}</div>"
        for v in (
            person.get("phone"),
            person.get("email"),
            person.get("web"),
            person.get("line"),
        )
        if v
    )
    html = (f'<table cellpadding="0" cellspacing="0" style="font-family:Arial,sans-serif;font-size:13px;color:#333">'
            f'<tr><td style="border-left:4px solid {c};padding-left:12px">'
            f'<div style="font-size:16px;font-weight:bold;color:#111">{esc(person.get("name", ""))}</div>'
            f'<div style="color:{c}">{esc(person.get("role", ""))}</div>'
            f'<div style="font-weight:bold;margin-top:6px">{esc(company)}</div>{rows}</td></tr></table>\n')  # fmt: skip
    (out / "signature.html").write_text(html, encoding="utf-8")
    sheet([lh, env], out / "stationery_sheet.jpg")
    word = (
        "letterhead.docx, "
        if docx is not None
        else "(no python-docx: run ai-setup for the Word file) "
    )
    print(
        f"stationery: {company} -> letterhead.pdf, {word}envelope_dl.pdf, signature.html in {time.time() - t0:.0f}s",
        flush=True,
    )
