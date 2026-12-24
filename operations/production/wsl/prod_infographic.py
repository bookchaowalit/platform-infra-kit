"""prod-ai infographic: an infographic from a short outline, in the brand look.

Each .txt pushed with the project (that is not a script of another tool) becomes one
infographic. The blocks go one under another, in the order written:

  # 5 เรื่องที่ควรรู้ก่อนดื่มกาแฟ
  ## ข้อมูลจากร้านกาแฟลมเย็น
  stat 80% | คนไทยดื่มกาแฟทุกวัน
  stat 2 แก้ว | ต่อวัน กำลังดี
  step ตื่นนอน | ดื่มน้ำเปล่าก่อน 1 แก้ว
  step สาย ๆ | กาแฟแก้วแรกหลังอาหารเช้า
  bar ยอดขายต่อเดือน (แก้ว) | ม.ค. 1200 | ก.พ. 1500 | มี.ค. 1800
  check ไม่ดื่มหลังบ่าย 3
  check ดื่มน้ำตามทุกครั้ง
  text ข้อความธรรมดา หนึ่งย่อหน้า
  source: กรมอนามัย 2026

  #      the title (one)            ##     the line under it
  stat   a big number | its label (two or three side by side)
  step   a numbered step | what to do (joined by a line)
  bar    a bar chart: its title | label value | label value ...
  check  a point with a tick     text   a short paragraph
  source where the numbers come from (small, at the bottom)

Settings:
  ASPECT=4:5     4:5 (feed), 9:16 (story), 1:1 or A4 (portrait, 300 dpi for printing)
  THEME=light    light or dark
  ACCENT=#..     the colour of numbers, bars and ticks (else the brand COLOR, else #2A7DE1)
Output per outline: <name>.png (and <name>.jpg for posting) and, for A4, <name>.pdf.
"""

import os
import pathlib
import re
import sys
import time

SIZES = {
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "A4": (2480, 3508),
}
THEMES = {
    "light": {
        "bg": (248, 248, 245),
        "ink": (22, 24, 28),
        "soft": (98, 102, 110),
        "card": (255, 255, 255),
    },
    "dark": {
        "bg": (18, 20, 24),
        "ink": (242, 242, 240),
        "soft": (160, 164, 172),
        "card": (30, 33, 39),
    },
}
KINDS = ("stat", "step", "bar", "check", "text")
OTHER_SCRIPTS = {
    "mograph.txt",
    "stickers.txt",
    "namecard.txt",
    "ui.txt",
    "vo.txt",
    "posttext.txt",
    "pages.txt",
}


def fail(msg):
    sys.exit(f"infographic: {msg}")


def is_outline(path):
    """A .txt whose first line is a title ('# ...'): other tools' files (order.txt, a cuts list,
    a script) are left alone."""
    if path.name.lower() in OTHER_SCRIPTS:
        return False
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                return line.strip().startswith("# ")
    except (OSError, UnicodeDecodeError):
        return False
    return False


def number(raw):
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def parse(text, name="infographic.txt"):
    """(title, sub, blocks, source); blocks [{kind, ...}], stats and steps grouped."""
    title, sub, source, blocks = "", "", "", []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            sub = line[3:].strip()
            continue
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        if line.lower().startswith("source:"):
            source = line.split(":", 1)[1].strip()
            continue
        kind, _sep, rest = line.partition(" ")
        kind = kind.lower()
        if kind not in KINDS or not rest.strip():
            fail(
                f"{name} line {n}: '{line}' (a line starts with #, ##, {', '.join(KINDS)} or source:)"
            )
        parts = [p.strip() for p in rest.split("|")]
        if kind == "stat":
            if len(parts) != 2 or not all(parts):
                fail(f"{name} line {n}: stat <number> | <label>")
            item = {"value": parts[0], "label": parts[1]}
        elif kind == "step":
            item = {"head": parts[0], "body": " ".join(parts[1:])}
        elif kind == "bar":
            pairs = []
            for p in parts[1:]:
                label, _s, value = p.rpartition(" ")
                v = number(value)
                if not label or v is None or v < 0:
                    fail(
                        f"{name} line {n}: bar <title> | <label> <number 0 or more> | ... ('{p}')"
                    )
                pairs.append((label.strip(), v, value))
            if not pairs:
                fail(f"{name} line {n}: a bar chart needs at least one 'label number'")
            item = {"title": parts[0], "pairs": pairs}
        else:
            item = {"text": " ".join(parts)}
        if blocks and blocks[-1]["kind"] == kind and kind in ("stat", "step", "check"):
            blocks[-1]["items"].append(
                item
            )  # stats side by side, steps and ticks in one list
        else:
            blocks.append({"kind": kind, "items": [item]})
    if not title:
        fail(f"{name}: no title (a line '# ...')")
    if not blocks:
        fail(f"{name}: nothing under the title (stat, step, bar, check or text)")
    for b in blocks:
        if b["kind"] == "stat" and len(b["items"]) > 3:
            fail(
                f"{name}: at most 3 stats side by side (put a line of another kind between them)"
            )
    return title, sub, blocks, source


# ---------- drawing ----------


class Sheet:
    def __init__(self, W, H, fonts, theme, accent, scale):
        self.W, self.H, self.fonts, self.t, self.accent = W, H, fonts, theme, accent
        self.u = W / 1080 * scale  # every size is set for a 1080 px wide sheet
        self.m = round(W * 0.075)
        self.over = False  # some text needed more lines than its place allows

    def face(self, size, bold=False):
        return self.fonts.face(round(size * self.u), bold)

    def lines(self, text, face, maxw, most=4):
        lines = self.fonts.pl.wrap(text, face, maxw) or [""]
        if (
            len(lines) > most
        ):  # never cut words off: the page is laid out again, smaller
            self.over = True
        return lines[:most]

    def text(self, d, x, y, text, face, fill, maxw, align="left", most=4, draw=True):
        """Wrapped text from y (its top); returns the height used."""
        lines = self.lines(text, face, maxw, most)
        gap = face.size * 1.3
        if draw:
            for i, line in enumerate(lines):
                lx = x + (maxw - face.width(line)) / 2 if align == "center" else x
                face.draw(d, lx, y + face.size * 1.02 + i * gap, line, (*fill, 255))
        return len(lines) * gap

    def block_stat(self, d, y, items, draw):
        t, n = self.t, len(items)
        gap = 24 * self.u
        w = (self.W - 2 * self.m - gap * (n - 1)) / n
        small = self.face(30)
        # every number on one line, in one size: the biggest at which the longest fits its box
        size = 92 if n < 3 else 72
        big = self.face(size, True)
        while (
            max(big.width(it["value"]) for it in items) > w - 40 * self.u and size > 30
        ):
            size -= 4
            big = self.face(size, True)
        heights = []
        for i, it in enumerate(items):
            x = self.m + i * (w + gap)
            h = 28 * self.u
            vh = self.text(
                d,
                x + 20 * self.u,
                y + h,
                it["value"],
                big,
                self.accent,
                w - 40 * self.u,
                "center",
                1,
                False,
            )
            lh = self.text(
                d,
                x + 20 * self.u,
                y + h + vh,
                it["label"],
                small,
                t["soft"],
                w - 40 * self.u,
                "center",
                3,
                False,
            )
            heights.append(h + vh + lh + 28 * self.u)
        box_h = max(heights)
        if draw:
            for i, it in enumerate(items):
                x = self.m + i * (w + gap)
                d.rounded_rectangle(
                    (x, y, x + w, y + box_h),
                    radius=round(22 * self.u),
                    fill=(*t["card"], 255),
                )
                h = 28 * self.u
                vh = self.text(
                    d,
                    x + 20 * self.u,
                    y + h,
                    it["value"],
                    big,
                    self.accent,
                    w - 40 * self.u,
                    "center",
                    1,
                )
                self.text(
                    d,
                    x + 20 * self.u,
                    y + h + vh,
                    it["label"],
                    small,
                    t["soft"],
                    w - 40 * self.u,
                    "center",
                    3,
                )
        return box_h

    def block_step(self, d, y, items, draw):
        t = self.t
        r = 30 * self.u
        x = self.m
        head, body = self.face(36, True), self.face(30)
        tx = x + 2 * r + 26 * self.u
        maxw = self.W - self.m - tx
        y0, centres = y, []
        for i, it in enumerate(items):
            hh = self.text(
                d, tx, y, it["head"], head, t["ink"], maxw, most=2, draw=draw
            )
            bh = (
                self.text(
                    d, tx, y + hh, it["body"], body, t["soft"], maxw, most=3, draw=draw
                )
                if it["body"]
                else 0
            )
            centres.append(y + r)
            y += max(2 * r, hh + bh) + 30 * self.u
        if draw:
            if len(centres) > 1:
                d.line(
                    (x + r, centres[0], x + r, centres[-1]),
                    fill=(*self.accent, 255),
                    width=max(3, round(4 * self.u)),
                )
            num = self.face(30, True)
            for i, cy in enumerate(centres, 1):
                d.ellipse((x, cy - r, x + 2 * r, cy + r), fill=(*self.accent, 255))
                s = str(i)
                num.draw(
                    d,
                    x + r - num.width(s) / 2,
                    cy + num.size * 0.36,
                    s,
                    (255, 255, 255, 255),
                )
        return y - y0 - 30 * self.u

    def block_bar(self, d, y, items, draw):
        t = self.t
        it = items[0]
        title, label, val = self.face(34, True), self.face(28), self.face(28, True)
        y0 = y
        y += (
            self.text(
                d,
                self.m,
                y,
                it["title"],
                title,
                t["ink"],
                self.W - 2 * self.m,
                most=2,
                draw=draw,
            )
            + 12 * self.u
        )
        lw = max(label.width(lab) for lab, _v, _r in it["pairs"]) + 20 * self.u
        vw = max(val.width(raw) for _l, _v, raw in it["pairs"]) + 16 * self.u
        inner = self.W - 2 * self.m
        stacked = lw > inner * 0.35  # long labels go above their bar, not beside it
        if stacked:
            lw = 0
        if vw > inner * 0.4:  # a value too wide for the row: smaller type, or stop
            self.over = True
        span = max(1, inner - lw - vw)
        top = max(v for _l, v, _r in it["pairs"]) or 1
        bh = 40 * self.u
        for lab, v, raw in it["pairs"]:
            if stacked:
                y += (
                    self.text(
                        d, self.m, y, lab, label, t["soft"], inner, most=2, draw=draw
                    )
                    + 4 * self.u
                )
            if draw:
                if not stacked:
                    label.draw(d, self.m, y + bh * 0.72, lab, (*t["soft"], 255))
                w = max(4 * self.u, span * v / top)
                d.rounded_rectangle((self.m + lw, y, self.m + lw + w, y + bh), radius=round(8 * self.u),
                                    fill=(*self.accent, 255))  # fmt: skip
                val.draw(
                    d,
                    self.m + lw + w + 12 * self.u,
                    y + bh * 0.72,
                    raw,
                    (*t["ink"], 255),
                )
            y += bh + (24 if stacked else 16) * self.u
        return y - y0 - (24 if stacked else 16) * self.u

    def block_check(self, d, y, items, draw):
        t = self.t
        face = self.face(32)
        s = 34 * self.u
        tx = self.m + s + 20 * self.u
        y0 = y
        for it in items:
            h = self.text(
                d,
                tx,
                y,
                it["text"],
                face,
                t["ink"],
                self.W - self.m - tx,
                most=3,
                draw=draw,
            )
            if draw:
                cy = y + face.size * 0.66
                d.rounded_rectangle(
                    (self.m, cy - s / 2, self.m + s, cy + s / 2),
                    radius=round(8 * self.u),
                    fill=(*self.accent, 255),
                )
                w = max(3, round(4 * self.u))
                d.line((self.m + s * 0.24, cy, self.m + s * 0.43, cy + s * 0.2, self.m + s * 0.78, cy - s * 0.22),
                       fill=(255, 255, 255, 255), width=w, joint="curve")  # fmt: skip
            y += max(h, s) + 18 * self.u
        return y - y0 - 18 * self.u

    def block_text(self, d, y, items, draw):
        face = self.face(30)
        return self.text(
            d,
            self.m,
            y,
            items[0]["text"],
            face,
            self.t["soft"],
            self.W - 2 * self.m,
            most=6,
            draw=draw,
        )

    def page(self, title, sub, blocks, source, logo, draw):
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (self.W, self.H), (*self.t["bg"], 255))
        d = ImageDraw.Draw(img)
        y = self.m
        if draw:
            d.rectangle(
                (self.m, y, self.m + 90 * self.u, y + 10 * self.u),
                fill=(*self.accent, 255),
            )
        y += 34 * self.u
        y += self.text(
            d,
            self.m,
            y,
            title,
            self.face(64, True),
            self.t["ink"],
            self.W - 2 * self.m,
            most=3,
            draw=draw,
        )
        if sub:
            y += 6 * self.u + self.text(
                d,
                self.m,
                y + 6 * self.u,
                sub,
                self.face(32),
                self.t["soft"],
                self.W - 2 * self.m,
                most=2,
                draw=draw,
            )
        y += 44 * self.u
        for b in blocks:
            y += (
                getattr(self, "block_" + b["kind"])(d, y, b["items"], draw)
                + 48 * self.u
            )
        foot = self.face(24)
        if source or logo is not None:
            y += 8 * self.u
            if draw:
                d.line(
                    (self.m, y, self.W - self.m, y),
                    fill=(*self.t["soft"], 90),
                    width=max(1, round(2 * self.u)),
                )
            y += 22 * self.u
            fh = foot.size * 1.4
            if logo is not None:
                k = min(160 * self.u / logo.width, 56 * self.u / logo.height)
                small = logo.resize(
                    (max(1, round(logo.width * k)), max(1, round(logo.height * k))),
                    Image.LANCZOS,
                )
                if draw:
                    img.alpha_composite(
                        small, (round(self.W - self.m - small.width), round(y))
                    )
                fh = max(fh, small.height)
            if (
                source
            ):  # measured even when not drawn: a long source makes the page smaller
                room = (
                    self.W
                    - 2 * self.m
                    - (small.width + 30 * self.u if logo is not None else 0)
                )
                fh = max(
                    fh,
                    self.text(
                        d,
                        self.m,
                        y,
                        f"ที่มา: {source}",
                        foot,
                        self.t["soft"],
                        room,
                        most=3,
                        draw=draw,
                    ),
                )
            y += fh
        return img.convert("RGB"), y + self.m


def infographic(src, out):
    from PIL import Image

    import prod_layout as pl
    from prod_uipop import Fonts

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    outlines = (
        [src]
        if src.is_file() and src.suffix == ".txt"
        else sorted(p for p in folder.glob("*.txt") if is_outline(p))
    )
    if not outlines:
        fail("push an outline .txt (see prod howto infographic)")
    aspect = os.environ.get("ASPECT", "4:5").strip() or "4:5"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    theme = os.environ.get("THEME", "light").strip().lower() or "light"
    if theme not in THEMES:
        fail(f"THEME must be light or dark: {theme}")
    kit_colour, logo_path, _c, _s, _font = pl.brand()
    raw = os.environ.get("ACCENT", "").strip()
    if raw and not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"ACCENT must look like #RRGGBB: {raw}")
    accent = (
        tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
        if raw
        else (kit_colour or (42, 125, 225))
    )
    logo = Image.open(logo_path).convert("RGBA") if logo_path else None
    W, H = SIZES[aspect]
    fonts = Fonts()
    t0 = time.time()
    for outline in outlines:
        title, sub, blocks, source = parse(
            outline.read_text(encoding="utf-8-sig"), outline.name
        )
        scale = 1.4  # a tall page with little on it gets bigger type, up to 140%
        while True:  # the biggest size at which it all fits the page
            sheet = Sheet(W, H, fonts, THEMES[theme], accent, scale)
            _img, used = sheet.page(title, sub, blocks, source, logo, draw=False)
            if used <= H and not sheet.over:
                break
            if scale <= 0.62:
                fail(
                    f"{outline.name}: too much for one {aspect} page; shorten it, split it in two, or use ASPECT=9:16"
                )
            scale -= 0.04
        img, used = sheet.page(title, sub, blocks, source, logo, draw=True)
        stem = outline.stem
        img.save(out / f"{stem}.png", dpi=(300, 300) if aspect == "A4" else (72, 72))
        img.save(out / f"{stem}.jpg", quality=92)
        if aspect == "A4":
            img.save(out / f"{stem}.pdf", resolution=300)
        print(
            f"{outline.name}: {len(blocks)} block(s), {W}x{H}, text at {scale:.0%} -> {stem}.png",
            flush=True,
        )
    print(f"done in {time.time() - t0:.0f}s", flush=True)
