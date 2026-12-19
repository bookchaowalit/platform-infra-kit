"""prod-ai namecard: business cards ready for a print shop, in the brand look.

Push namecard.txt (and the brand kit gives the logo, colour and font). One card per
person, people split by a line `---`; `company` and `tagline` go on the front:

  company: ร้านกาแฟลมเย็น
  tagline: กาแฟคั่วเองทุกวัน
  name: สมชาย ใจดี
  role: ผู้จัดการร้าน
  phone: 081-234-5678
  email: somchai@lomyen.co
  line: @lomyen
  web: lomyen.co
  address: 12 ถนนนิมมานเหมินท์ เชียงใหม่
  ---
  name: สมหญิง ใจงาม
  role: บาริสต้า
  phone: 089-876-5432

A person's block may leave out company and tagline: the first block's are used.

Each card is 90x55 mm (the Thai size), drawn at 300 dpi with 3 mm bleed: the front the
logo (or the company name) on the brand colour, the back the name, role and contacts.
Then prod print makes the print-shop files: CMYK PDF and TIFF with crop marks, and a proof.

Settings:
  STYLE=color    color (a coloured front, a white back) or white (both white, colour accents)
  ACCENT=#..     the colour (else the brand COLOR, else #1F4E79)
  SIZE=card      card (90x55 mm) or card-eu (85x55 mm)
  PAPER=coated   as prod print (coated or uncoated)
Output per card: cardNN_front.png and cardNN_back.png (with bleed), cardNN_front_print.pdf,
cardNN_back_print.pdf (and .tif, _proof.jpg), print.txt, and namecards.jpg (every card,
front and back, as cut).
"""

import os
import pathlib
import re
import sys
import tempfile
import time

KEYS = (
    "company",
    "tagline",
    "name",
    "role",
    "phone",
    "email",
    "line",
    "web",
    "address",
)
CONTACT = (
    ("phone", "โทร"),
    ("email", "อีเมล"),
    ("line", "LINE"),
    ("web", "เว็บ"),
    ("address", "ที่อยู่"),
)
CARD_MM = {"card": (90, 55), "card-eu": (85, 55)}
BLEED_MM, SAFE_MM, DPI = 3.0, 5.0, 300  # SAFE as prod print's proof draws it


def fail(msg):
    sys.exit(f"namecard: {msg}")


def mm(v):
    return round(v / 25.4 * DPI)


def pt(v):
    return round(v / 72 * DPI)


def parse(text):
    """People from namecard.txt: [{key: value}], company and tagline carried from the first."""
    people = []
    for n, chunk in enumerate(re.split(r"^\s*---\s*$", text, flags=re.MULTILINE), 1):
        person = {}
        for raw in chunk.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            key, sep, value = line.partition(":")
            key = key.strip().lower()
            if not sep or key not in KEYS:
                fail(
                    f"card {n}: '{line}' (a line is key: value; keys: {', '.join(KEYS)})"
                )
            if value.strip():
                person[key] = value.strip()
        if person:
            people.append(person)
    if not people:
        fail("namecard.txt has no card (see prod howto namecard)")
    for i, p in enumerate(people, 1):
        for key in ("company", "tagline"):
            if key not in p and key in people[0]:
                p[key] = people[0][key]
        if "name" not in p:
            fail(f"card {i}: no name")
    return people


def ink_on(c):
    return (24, 24, 26) if lum(c) > 150 else (255, 255, 255)


def lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def readable_logo(logo, bg, colour):
    """The logo as it is when it stands out on bg; else one colour (its shape kept), so a white
    logo made for a dark front still shows on a white back."""
    from PIL import Image, ImageStat

    alpha = logo.getchannel("A")
    mask = alpha.point(lambda v: 255 if v > 128 else 0)
    if not mask.getbbox():
        return logo
    # one colour only when nearly all of it would vanish: a light badge with dark letters keeps
    # its own colours (its letters show), a plain white logo does not
    grey = logo.convert("L")
    near = grey.point(lambda v: 255 if abs(v - lum(bg)) < 60 else 0)
    hidden = ImageStat.Stat(near, mask).mean[0] / 255
    if hidden < 0.9:
        return logo
    flat = Image.new("RGBA", logo.size, (*colour, 255))
    flat.putalpha(alpha)
    return flat


class Card:
    def __init__(self, size_mm, fonts, accent, logo, style):
        self.W = mm(size_mm[0] + 2 * BLEED_MM)
        self.H = mm(size_mm[1] + 2 * BLEED_MM)
        self.trim = mm(BLEED_MM)
        self.safe = mm(BLEED_MM + SAFE_MM)
        self.fonts, self.accent, self.logo, self.style = fonts, accent, logo, style

    def face(self, size, bold=False):
        return self.fonts.face(size, bold)

    def fitted(self, text, size, bold, maxw):
        """The face at which text fits maxw, down to 6 pt; a line still too long stops the run."""
        face = self.face(size, bold)
        while face.width(text) > maxw and size > pt(6):
            size -= 2
            face = self.face(size, bold)
        if face.width(text) > maxw:
            short = text if len(text) <= 30 else text[:30] + "…"
            fail(
                f"'{short}' is too long for one line of the card even at 6 pt; shorten it"
            )
        return face

    def front(self, p):
        from PIL import Image, ImageDraw

        color = self.style == "color"
        bg = self.accent if color else (255, 255, 255)
        img = Image.new("RGBA", (self.W, self.H), (*bg, 255))
        d = ImageDraw.Draw(img)
        ink = ink_on(bg)
        inner_w = self.W - 2 * self.safe
        block = []  # (picture or text, height)
        if self.logo is not None:
            logo = readable_logo(self.logo, bg, ink if color else self.accent)
            k = min(
                inner_w * 0.6 / logo.width,
                (self.H - 2 * self.safe) * 0.45 / logo.height,
            )
            logo = logo.resize(
                (max(1, round(logo.width * k)), max(1, round(logo.height * k))),
                Image.LANCZOS,
            )
            block.append(("logo", logo, logo.height))
        if p.get("company") and (self.logo is None):
            face = self.fitted(p["company"], pt(16), True, inner_w)
            block.append(("text", (p["company"], face), face.size * 1.3))
        if p.get("tagline"):
            face = self.fitted(p["tagline"], pt(8), False, inner_w)
            block.append(("text", (p["tagline"], face), face.size * 1.3))
        gap = mm(2.5)
        total = sum(h for _k, _v, h in block) + gap * max(0, len(block) - 1)
        y = (self.H - total) / 2
        for kind, value, h in block:
            if kind == "logo":
                img.alpha_composite(
                    value, (round((self.W - value.width) / 2), round(y))
                )
            else:
                text, face = value
                top, _b = face.ink(text)
                face.draw(
                    d, (self.W - face.width(text)) / 2, y - top, text, (*ink, 255)
                )
            y += h + gap
        if not color:  # a thin colour band along the bottom, into the bleed
            d.rectangle(
                (0, self.H - self.trim - mm(2), self.W, self.H),
                fill=(*self.accent, 255),
            )
        return img.convert("RGB")

    def back(self, p):
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (self.W, self.H), (255, 255, 255, 255))
        d = ImageDraw.Draw(img)
        x = self.safe
        inner_w = self.W - 2 * self.safe
        ink, soft = (24, 24, 26), (96, 98, 104)
        if self.logo is not None:  # small, top right
            logo = readable_logo(self.logo, (255, 255, 255), self.accent)
            k = min(mm(14) / logo.width, mm(8) / logo.height)
            small = logo.resize(
                (max(1, round(logo.width * k)), max(1, round(logo.height * k))),
                Image.LANCZOS,
            )
            img.alpha_composite(small, (self.W - self.safe - small.width, self.safe))
            name_w = inner_w - small.width - mm(3)
        else:
            name_w = inner_w
        y = self.safe
        name = self.fitted(p["name"], pt(12), True, name_w)
        top, _b = name.ink(p["name"])
        name.draw(d, x, y - top, p["name"], (*ink, 255))
        y += name.size * 1.25
        if p.get("role"):
            role = self.fitted(p["role"], pt(8), False, name_w)
            top, _b = role.ink(p["role"])
            role.draw(d, x, y - top, p["role"], (*soft, 255))
            y += role.size * 1.3
        y += mm(1.5)
        d.rectangle((x, y, x + mm(9), y + mm(0.6)), fill=(*self.accent, 255))
        lines = [(label, p[key]) for key, label in CONTACT if p.get(key)]
        if lines:
            size = pt(7)
            label_w = max(self.face(size, True).width(lab) for lab, _v in lines) + mm(
                2.5
            )
            room = self.H - self.safe - (y + mm(3))
            step = min(size * 1.45, room / len(lines))
            if step < pt(6) * 1.2:
                fail(
                    f"card for {p['name']}: too many contact lines to fit; leave some out"
                )
            size = min(size, round(step / 1.45))
            yy = self.H - self.safe - step * len(lines)
            for label, value in lines:
                lf = self.face(size, True)
                vf = self.fitted(value, size, False, inner_w - label_w)
                top, _b = lf.ink(label)
                lf.draw(d, x, yy - top, label, (*self.accent, 255))
                top, _b = vf.ink(value)
                vf.draw(d, x + label_w, yy - top, value, (*ink, 255))
                yy += step
        if self.style == "color":  # the colour edge on the right, into the bleed
            d.rectangle(
                (self.W - self.trim - mm(2), 0, self.W, self.H),
                fill=(*self.accent, 255),
            )
        return img.convert("RGB")


def preview(pairs, card, dest):
    """Every card as cut (no bleed), front beside back, on a grey table."""
    from PIL import Image, ImageDraw, ImageFilter

    t = card.trim
    cw, ch = card.W - 2 * t, card.H - 2 * t
    k = 520 / cw
    w, h = round(cw * k), round(ch * k)
    pad = 40
    sheet = Image.new(
        "RGB", (2 * w + 3 * pad, len(pairs) * (h + pad) + pad), (214, 214, 210)
    )
    for i, (front, back) in enumerate(pairs):
        for j, side in enumerate((front, back)):
            cut = side.crop((t, t, t + cw, t + ch)).resize((w, h), Image.LANCZOS)
            x, y = pad + j * (w + pad), pad + i * (h + pad)
            shadow = Image.new("L", sheet.size, 0)
            ImageDraw.Draw(shadow).rectangle(
                (x + 6, y + 8, x + w + 6, y + h + 8), fill=90
            )
            sheet.paste(
                (150, 150, 146), (0, 0), shadow.filter(ImageFilter.GaussianBlur(8))
            )
            sheet.paste(cut, (x, y))
    sheet.save(dest, quality=90)


def namecard(src, out):
    from PIL import Image

    import prod_layout as pl
    import prod_print
    from prod_uipop import Fonts

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    script = folder / "namecard.txt"
    if not script.is_file():
        fail("push namecard.txt (see prod howto namecard)")
    people = parse(script.read_text(encoding="utf-8-sig"))
    size = os.environ.get("SIZE", "card").strip().lower() or "card"
    if size not in CARD_MM:
        fail(f"SIZE must be {' or '.join(CARD_MM)}: {size}")
    style = os.environ.get("STYLE", "color").strip().lower() or "color"
    if style not in ("color", "white"):
        fail(f"STYLE must be color or white: {style}")
    kit_colour, logo_path, _c, _s, _font = pl.brand()
    raw = os.environ.get("ACCENT", "").strip()
    if raw and not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"ACCENT must look like #RRGGBB: {raw}")
    accent = (
        tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
        if raw
        else (kit_colour or (31, 78, 121))
    )
    logo = Image.open(logo_path).convert("RGBA") if logo_path else None
    card = Card(CARD_MM[size], Fonts(), accent, logo, style)
    t0 = time.time()
    pairs = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, p in enumerate(people, 1):
            front, back = card.front(p), card.back(p)
            for side, img in (("front", front), ("back", back)):
                img.save(out / f"card{i:02d}_{side}.png", dpi=(DPI, DPI))
                img.save(pathlib.Path(tmp) / f"card{i:02d}_{side}.png", dpi=(DPI, DPI))
            pairs.append((front, back))
        preview(pairs, card, out / "namecards.jpg")
        env = {
            "SIZE": size,
            "ORIENT": "landscape",
            "FIT": "cover",
            "BLEED": f"{BLEED_MM:g}",
            "DPI": f"{DPI}",
        }
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            prod_print.print_files(tmp, out)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    print(
        f"{len(people)} card(s), {size} {style}, in {time.time() - t0:.0f}s -> namecards.jpg and the print files",
        flush=True,
    )
