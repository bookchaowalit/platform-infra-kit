"""prod-ai menu: a restaurant or cafe menu, for print and for posting, in the brand look.

Push menu.txt and, if you like, pictures of the dishes (they go in a band on top):

  # ร้านอาหารบ้านสวน
  ## เปิดทุกวัน 10:00–21:00 · โทร 053-123-456
  section ของทานเล่น
  - ปีกไก่ทอดน้ำปลา | 89 | ทอดกรอบ เสิร์ฟพร้อมน้ำจิ้มแจ่ว
  - เฟรนช์ฟรายส์ | 59
  section จานหลัก
  - ข้าวผัดปู | 129 | ปูก้อนเต็มคำ ★
  - ต้มยำกุ้งน้ำข้น | 159-199
  note: ราคารวม VAT แล้ว · สั่งกลับบ้านได้ทุกเมนู

  #        the restaurant          ##      a line under it (hours, phone)
  section  a heading               -       name | price | a short description
  note:    small print at the bottom (one or more lines)

A price is written as you like (89, 159-199, 1,290). A ★ in a description marks the
dish as recommended (it is shown in the accent colour).

Settings:
  THEME=light    light (cream paper) or dark
  ACCENT=#..     section headings and recommended dishes (else the brand COLOR, else #B5452B)
  COLUMNS=auto   1 or 2 columns on the A4 page (auto: 2 when the menu is long)
  PAPER=coated   as prod print
Output: menu_a4_01.png ... (A4 with 3 mm bleed, 300 dpi) and their print-shop files from
prod print (CMYK PDF and TIFF with crop marks, a proof), menu_post_01.jpg ... (4:5) and
menu_story_01.jpg ... (9:16) for posting; a long menu runs to more pages.
"""

import os
import pathlib
import re
import sys
import tempfile
import time

PICTURE = {".jpg", ".jpeg", ".png", ".webp"}
THEMES = {
    "light": {
        "bg": (250, 246, 238),
        "ink": (34, 28, 24),
        "soft": (112, 100, 90),
        "rule": (210, 198, 182),
    },
    "dark": {
        "bg": (24, 22, 20),
        "ink": (244, 238, 228),
        "soft": (176, 166, 154),
        "rule": (74, 68, 62),
    },
}
A4_MM, BLEED_MM, SAFE_MM = (210, 297), 3.0, 8.0


def fail(msg):
    sys.exit(f"menu: {msg}")


def mm(v, dpi=300):
    return round(v / 25.4 * dpi)


def parse(text):
    """(title, sub, sections [{name, items [{name, price, desc, star}]}], notes)."""
    title, sub, sections, notes = "", "", [], []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("## "):
            sub = line[3:].strip()
        elif line.startswith("# "):
            title = line[2:].strip()
        elif line.lower().startswith("note:"):
            notes.append(line[5:].strip())
        elif line.lower().startswith("section "):
            sections.append({"name": line[8:].strip(), "items": []})
        elif line.startswith(("- ", "* ")):
            if not sections:
                sections.append({"name": "", "items": []})
            parts = [p.strip() for p in line[2:].split("|")]
            if not parts[0]:
                fail(
                    f"menu.txt line {n}: a dish needs a name: - name | price | description"
                )
            desc = " ".join(parts[2:]) if len(parts) > 2 else ""
            star = "★" in desc or "★" in parts[0]
            sections[-1]["items"].append({
                "name": parts[0].replace("★", "").strip(),
                "price": parts[1] if len(parts) > 1 else "",
                "desc": desc.replace("★", "").strip(),
                "star": star,
            })  # fmt: skip
        else:
            fail(
                f"menu.txt line {n}: '{line}' (a line starts with #, ##, section, - or note:)"
            )
    if not title:
        fail("menu.txt: no restaurant name (a line '# ...')")
    if not any(s["items"] for s in sections):
        fail("menu.txt: no dishes (lines '- name | price | description')")
    for s in sections:
        if not s["items"]:
            fail(f"menu.txt: section '{s['name']}' has no dishes")
    return title, sub, sections, notes


# ---------- laying out ----------


class Page:
    """One page of the menu: header, optional picture band, section blocks in columns."""

    def __init__(self, W, H, margin, fonts, theme, accent, u):
        self.W, self.H, self.m, self.fonts, self.t, self.accent, self.u = (
            W,
            H,
            margin,
            fonts,
            theme,
            accent,
            u,
        )

    def face(self, size, bold=False):
        return self.fonts.face(round(size * self.u), bold)

    def wrap(self, text, face, maxw):
        return self.fonts.pl.wrap(text, face, maxw) or [""]

    def head_lines(self, s, head, colw):
        return self.wrap(s["name"], head, colw) if s["name"] else []

    def section_height(self, s, colw):
        head, name, desc = self.face(40, True), self.face(30, True), self.face(24)
        hl = len(self.head_lines(s, head, colw))
        h = head.size * (1.5 + 1.2 * max(0, hl - 1)) + 14 * self.u
        price_w = (
            max((name.width(it["price"]) for it in s["items"]), default=0) + 24 * self.u
        )
        for it in s["items"]:
            nl = len(self.wrap(it["name"], name, colw - price_w))
            dl = len(self.wrap(it["desc"], desc, colw - price_w)) if it["desc"] else 0
            h += nl * name.size * 1.3 + dl * desc.size * 1.35 + 22 * self.u
        return h + 26 * self.u

    def draw_section(self, d, s, x, y, colw):
        head, name, desc = self.face(40, True), self.face(30, True), self.face(24)
        hl = self.head_lines(s, head, colw)  # a long heading wraps inside its column
        for i, line in enumerate(hl):
            head.draw(d, x, y + head.size * (1.0 + 1.2 * i), line, (*self.accent, 255))
        if hl:
            rule_y = y + head.size * (1.38 + 1.2 * (len(hl) - 1))
            d.line(
                (x, rule_y, x + colw, rule_y),
                fill=(*self.t["rule"], 255),
                width=max(1, round(2 * self.u)),
            )
        y += head.size * (1.5 + 1.2 * max(0, len(hl) - 1)) + 14 * self.u
        price_w = (
            max((name.width(it["price"]) for it in s["items"]), default=0) + 24 * self.u
        )
        for it in s["items"]:
            colour = self.accent if it["star"] else self.t["ink"]
            lines = self.wrap(it["name"], name, colw - price_w)
            for i, line in enumerate(lines):
                name.draw(d, x, y + name.size * (1.0 + 1.3 * i), line, (*colour, 255))
            if it["price"]:
                last = name.width(lines[-1])
                py = y + name.size * (1.0 + 1.3 * (len(lines) - 1))
                pw = name.width(it["price"])
                name.draw(d, x + colw - pw, py, it["price"], (*self.t["ink"], 255))
                # dotted leader from the name to the price
                dot, gap = max(2, round(3 * self.u)), round(12 * self.u)
                for dx in range(
                    round(x + last + 14 * self.u),
                    round(x + colw - pw - 12 * self.u),
                    gap,
                ):
                    d.ellipse(
                        (dx, py - dot - 2 * self.u, dx + dot, py - 2 * self.u),
                        fill=(*self.t["rule"], 255),
                    )
            y += len(lines) * name.size * 1.3
            if it["desc"]:
                for line in self.wrap(it["desc"], desc, colw - price_w):
                    desc.draw(d, x, y + desc.size * 1.0, line, (*self.t["soft"], 255))
                    y += desc.size * 1.35
            y += 22 * self.u
        return y + 26 * self.u

    def header_height(self, title, sub, band):
        t, s = self.face(84, True), self.face(30)
        h = t.size * 1.25 * len(self.wrap(title, t, self.W - 2 * self.m)) + 10 * self.u
        if sub:
            h += s.size * 1.4 * len(self.wrap(sub, s, self.W - 2 * self.m))
        h += 40 * self.u
        if band:
            h += self.band_h() + 44 * self.u
        return h

    def band_h(self):
        return round((self.W - 2 * self.m) * 0.3)

    def draw_header(self, img, d, title, sub, pictures):
        from PIL import Image, ImageOps

        t, s = self.face(84, True), self.face(30)
        y = self.m
        for line in self.wrap(title, t, self.W - 2 * self.m):
            t.draw(
                d, (self.W - t.width(line)) / 2, y + t.size, line, (*self.t["ink"], 255)
            )
            y += t.size * 1.25
        y += 10 * self.u
        if sub:
            for line in self.wrap(sub, s, self.W - 2 * self.m):
                s.draw(
                    d,
                    (self.W - s.width(line)) / 2,
                    y + s.size,
                    line,
                    (*self.t["soft"], 255),
                )
                y += s.size * 1.4
        y += 40 * self.u
        if pictures:
            n = len(pictures)
            gap = round(16 * self.u)
            bw = (self.W - 2 * self.m - gap * (n - 1)) // n
            bh = self.band_h()
            for i, p in enumerate(pictures):
                pic = ImageOps.fit(
                    ImageOps.exif_transpose(Image.open(p)).convert("RGB"),
                    (bw, bh),
                    Image.LANCZOS,
                )
                img.paste(pic, (self.m + i * (bw + gap), round(y)))
            y += bh + 44 * self.u
        return y

    def footer_height(self, notes):
        f = self.face(22)
        return sum(
            f.size * 1.45 * len(self.wrap(n, f, self.W - 2 * self.m)) for n in notes
        ) + (30 * self.u if notes else 0)

    def draw_footer(self, d, notes):
        f = self.face(22)
        lines = [line for n in notes for line in self.wrap(n, f, self.W - 2 * self.m)]
        y = self.H - self.m - len(lines) * f.size * 1.45
        for line in lines:
            f.draw(
                d,
                (self.W - f.width(line)) / 2,
                y + f.size,
                line,
                (*self.t["soft"], 255),
            )
            y += f.size * 1.45


def balance(heights, columns, room):
    """Sections in order, split into `columns` runs of about equal height, none over `room`:
    a list of index lists, or None when they do not fit."""
    total = sum(heights)
    target = total / columns
    cols, used = [[]], 0.0
    for i, h in enumerate(heights):
        left = len(heights) - i  # sections still to place, this one included
        open_cols = columns - len(cols)
        move = (
            cols[-1]
            and open_cols > 0
            and (used + h > room or used + h / 2 > target or left <= open_cols)
        )
        if move:
            cols.append([])
            used = 0.0
        if used + h > room:
            return None
        cols[-1].append(i)
        used += h
    return cols


def paginate(page, title, sub, sections, notes, pictures, columns):
    """Sections packed into pages of `columns` columns of about equal height:
    ([(first page?, [[section, ...] per column])], column width, column gap), or None."""
    colgap = round(48 * page.u)
    colw = (page.W - 2 * page.m - colgap * (columns - 1)) / columns
    heights = [page.section_height(s, colw) for s in sections]
    pages, i = [], 0
    while i < len(sections):
        first = not pages
        top = page.m + page.header_height(
            title, sub if first else "", bool(pictures) and first
        )
        room = page.H - page.m - page.footer_height(notes) - top
        if heights[i] > room:
            return None  # one section taller than a page: smaller type
        n = 1
        while i + n < len(sections) and balance(heights[i : i + n + 1], columns, room):
            n += 1  # as many sections as still fit this page
        cols = balance(heights[i : i + n], columns, room)
        pages.append((first, [[sections[i + k] for k in col] for col in cols]))
        i += n
    return pages, colw, colgap


def render(
    size,
    margin,
    fonts,
    theme,
    accent,
    title,
    sub,
    sections,
    notes,
    pictures,
    columns,
    base_u,
    bg_bleed=0,
):
    """Pages (RGB) at this size: the biggest type at which every section fits a column."""
    from PIL import Image, ImageDraw

    W, H = size
    done = None
    # with the pictures first; when the band leaves the first section no room even with small
    # type, the same page without the band
    for band in [pictures, []] if pictures else [[]]:
        for k in (1.0, 0.94, 0.88, 0.82, 0.76, 0.7, 0.64):
            page = Page(W, H, margin, fonts, theme, accent, base_u * k)
            done = paginate(page, title, sub, sections, notes, band, columns)
            if done:
                break
        if done:
            if pictures and not band:
                print(
                    f"{W}x{H}: the first section needs the whole page; the pictures are left out",
                    flush=True,
                )
            pictures = band
            break
    if not done:
        fail(
            "a section is too long for one page even with small type; split it in two sections"
        )
    plan, colw, colgap = done
    out = []
    for first, cols in plan:
        img = Image.new("RGB", (W, H), theme["bg"])
        d = ImageDraw.Draw(img)
        y = page.draw_header(
            img, d, title, sub if first else "", pictures if first else []
        )
        for c, col in enumerate(cols):
            x = page.m + c * (colw + colgap)
            yy = y
            for s in col:
                yy = page.draw_section(d, s, x, yy, colw)
        page.draw_footer(d, notes)
        out.append(img)
    return out


def menu(src, out):
    import prod_layout as pl
    import prod_print
    from prod_uipop import Fonts

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    script = folder / "menu.txt"
    if (
        not script.is_file()
    ):  # in a factory, a menu pushed with a dish comes as <name>_menu.txt
        own = sorted(folder.glob("*_menu.txt"))
        if own:
            script = own[0]
            if len(own) > 1:  # a restaurant has one menu
                print(
                    f"menu: {len(own)} menu files; {own[0].name} is used, not "
                    f"{', '.join(o.name for o in own[1:])} (push one menu.txt)",
                    flush=True,
                )
    if not script.is_file():
        fail("push menu.txt (see prod howto menu)")
    title, sub, sections, notes = parse(script.read_text(encoding="utf-8-sig"))
    pictures = sorted(
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in PICTURE
    )[:3]
    theme_name = os.environ.get("THEME", "light").strip().lower() or "light"
    if theme_name not in THEMES:
        fail(f"THEME must be light or dark: {theme_name}")
    theme = THEMES[theme_name]
    kit_colour, _logo, _c, _s, _font = pl.brand()
    raw = os.environ.get("ACCENT", "").strip()
    if raw and not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"ACCENT must look like #RRGGBB: {raw}")
    accent = (
        tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
        if raw
        else (kit_colour or (181, 69, 43))
    )
    dishes = sum(len(s["items"]) for s in sections)
    cols_raw = os.environ.get("COLUMNS", "auto").strip().lower() or "auto"
    if cols_raw not in ("auto", "1", "2"):
        fail(f"COLUMNS must be auto, 1 or 2: {cols_raw}")
    columns = (2 if dishes > 10 else 1) if cols_raw == "auto" else int(cols_raw)
    fonts = Fonts()
    t0 = time.time()
    # A4 with bleed at 300 dpi: the paper colour runs into the bleed, words keep the safe margin
    a4 = (mm(A4_MM[0] + 2 * BLEED_MM), mm(A4_MM[1] + 2 * BLEED_MM))
    a4_pages = render(a4, mm(BLEED_MM + SAFE_MM), fonts, theme, accent, title, sub, sections, notes,
                      pictures, columns, a4[0] / 1080 * 0.82)  # fmt: skip
    posts = render(
        (1080, 1350),
        76,
        fonts,
        theme,
        accent,
        title,
        sub,
        sections,
        notes,
        pictures[:2],
        1,
        1.0,
    )
    stories = render(
        (1080, 1920),
        76,
        fonts,
        theme,
        accent,
        title,
        sub,
        sections,
        notes,
        pictures[:2],
        1,
        1.0,
    )
    with tempfile.TemporaryDirectory() as tmp:
        for i, img in enumerate(a4_pages, 1):
            img.save(out / f"menu_a4_{i:02d}.png", dpi=(300, 300))
            img.save(pathlib.Path(tmp) / f"menu_a4_{i:02d}.png", dpi=(300, 300))
        env = {
            "SIZE": "A4",
            "ORIENT": "portrait",
            "FIT": "cover",
            "BLEED": f"{BLEED_MM:g}",
            "DPI": "300",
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
    for i, img in enumerate(posts, 1):
        img.save(out / f"menu_post_{i:02d}_4x5.jpg", quality=92)
    for i, img in enumerate(stories, 1):
        img.save(out / f"menu_story_{i:02d}_9x16.jpg", quality=92)
    print(f"{dishes} dishes in {len(sections)} section(s): {len(a4_pages)} A4 page(s) ({columns} column(s)), "
          f"{len(posts)} post(s), {len(stories)} story page(s) in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
