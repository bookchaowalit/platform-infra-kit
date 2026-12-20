"""prod-ai illustration, comics and architecture presentation, free on the CPU (Pillow, OpenCV):

charsheet  a character reference sheet: the views side by side on height lines, expressions
           and poses, the colour palette with codes, notes (A3)
comicpage  printed comic or manga pages from panels and a script (the webtoon script, with
           page: lines): panel layouts, gutters, Thai speech bubbles; PDF and print files
floorplan  a floor plan made presentable: each room coloured and named with its area, a
           legend, a north arrow and a scale bar, from a plan picture and rooms.txt
"""

import math
import os
import pathlib
import re
import sys

from prod_ai import IMAGE

DPI = 300
THAI = re.compile(r"[฀-๿]")
VIEW_ORDER = ("front", "three-quarter", "threequarter", "34", "side", "back")
VIEW_NAMES = {"front": "หน้า / Front", "three-quarter": "เฉียง / 3/4", "threequarter": "เฉียง / 3/4", "34": "เฉียง / 3/4",
              "side": "ข้าง / Side", "back": "หลัง / Back"}  # fmt: skip


def fail(msg):
    sys.exit(msg)


def mm(v):
    return round(v * DPI / 25.4)


def pictures(src):
    src = pathlib.Path(src)
    if src.is_file():
        return [src] if src.suffix.lower() in IMAGE else []
    return sorted(
        p
        for p in src.iterdir()
        if p.suffix.lower() in IMAGE
        and not p.name.startswith((".", "_"))
        and p.stem.lower() != "logo"
    )


def fonts():
    import prod_layout as pl

    font = pl.brand()[4]
    bold = str(font or pl.kanit("Kanit-SemiBold.ttf"))
    reg = str(font or pl.kanit("Kanit-Regular.ttf"))
    return pl, bold, reg, str(pl.kanit("Kanit-Regular.ttf"))


def cut_out(img):
    """RGBA with the background see-through: kept when the picture has transparency, else the
    colour of the corners is taken out when they agree (a plain backdrop)."""
    import numpy as np
    from PIL import Image

    im = img.convert("RGBA")
    a = np.asarray(im).astype(np.int16)
    if (a[:, :, 3] < 250).any():  # the picture's own transparency, however little
        return im
    _h, _w = a.shape[:2]
    corners = np.concatenate([a[:8, :8, :3].reshape(-1, 3), a[:8, -8:, :3].reshape(-1, 3),
                              a[-8:, :8, :3].reshape(-1, 3), a[-8:, -8:, :3].reshape(-1, 3)])  # fmt: skip
    bg = np.median(corners, axis=0)
    if np.abs(corners - bg).max() > 30:
        return im  # a busy background: kept as it is
    import cv2

    far = (np.abs(a[:, :, :3] - bg).max(axis=2) > 28).astype(np.uint8)
    _n, labels = cv2.connectedComponents(1 - far)
    edge = (
        set(labels[0, :]) | set(labels[-1, :]) | set(labels[:, 0]) | set(labels[:, -1])
    )
    mask = np.isin(
        labels,
        [k for k in edge if k != 0]
        + ([0] if 0 in edge and (far == 0)[labels == 0].all() else []),
        invert=True,
    )
    alpha = (mask * 255).astype(np.uint8)
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
    out = np.asarray(im).copy()
    out[:, :, 3] = alpha
    return Image.fromarray(out, "RGBA")


# ---------- charsheet ----------


def charsheet(src, out):
    """A character reference sheet (A3 landscape) from the pushed pictures: those named front,
    three-quarter (or 34), side and back stand in a row at one height on guide lines; the
    others (expressions, poses, props) go in a grid below. character.txt: name:, height:
    (e.g. 160 cm) and notes, one a line. The palette is taken from the views.
    Output: <name>_sheet.png, <name>_sheet.pdf, palette.txt."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageOps

    import prod_design as pd

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    pics = pictures(root)
    if not pics:
        fail(
            "push the character's pictures: front.png, side.png, back.png (and expressions, poses)"
        )
    meta, notes = {}, []
    txt = root / "character.txt"
    if txt.is_file():
        for raw in txt.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            m = re.match(r"^(name|height)\s*:\s*(.+)$", s, re.IGNORECASE)
            if m:
                meta[m.group(1).lower()] = m.group(2).strip()
            elif s:
                notes.append(s.lstrip("-• ").strip())
    name = meta.get("name") or os.environ.get("NAME", "").strip() or "Character"
    views = sorted(
        (p for p in pics if p.stem.lower() in VIEW_ORDER),
        key=lambda p: VIEW_ORDER.index(p.stem.lower()),
    )
    others = [p for p in pics if p not in views]
    if not views:
        views, others = others[:1], others[1:]
    _bname, accent, logo, _f = pd.brand_kit(root)
    pl, bold, reg, fallback = fonts()
    W, H = mm(420), mm(297)
    sheet = Image.new("RGB", (W, H), (250, 250, 252))
    d = ImageDraw.Draw(sheet)
    m = mm(14)
    title = pl.Face(bold, mm(13), fallback)
    title.draw(d, m, m + title.size * 0.85, name, (*accent, 255))
    small = pl.Face(reg, mm(4.2), fallback)
    label = pl.Face(bold, mm(4.6), fallback)
    if meta.get("height"):
        h_text = (
            f"ส่วนสูง {meta['height']}"
            if THAI.search(name + meta["height"])
            else f"height {meta['height']}"
        )
        small.draw(d, m, m + title.size * 1.45, h_text, (100, 100, 108, 255))
    # the views, all at one height, standing on one floor line
    cuts = [cut_out(ImageOps.exif_transpose(Image.open(p))) for p in views]
    boxes = [c.getchannel("A").getbbox() or (0, 0, c.width, c.height) for c in cuts]
    cuts = [c.crop(b) for c, b in zip(cuts, boxes)]
    top_y, floor = m + mm(30), mm(176)
    tall = floor - top_y
    lane_w = (W - 2 * m - mm(70)) / max(1, len(cuts))
    scale = min(min(tall / c.height, lane_w * 0.86 / c.width) for c in cuts)
    tallest = max(c.height for c in cuts) * scale
    for k in range(5):  # guide lines from the floor to the top of the tallest view
        y = floor - k * tallest / 4
        d.line((m, y, W - m - mm(70), y), fill=(222, 222, 230), width=2)
    for i, (c, p) in enumerate(zip(cuts, views)):
        im = c.resize(
            (max(1, round(c.width * scale)), max(1, round(c.height * scale))),
            Image.LANCZOS,
        )
        x = round(m + i * lane_w + (lane_w - im.width) / 2)
        sheet.paste(im, (x, floor - im.height), im)
        tag = VIEW_NAMES.get(p.stem.lower(), p.stem)
        label.draw(
            d,
            m + i * lane_w + (lane_w - label.width(tag)) / 2,
            floor + mm(9),
            tag,
            (60, 60, 68, 255),
        )
    d.line((m, floor, W - m - mm(70), floor), fill=(170, 170, 180), width=3)
    # the palette from the views
    px = np.concatenate(
        [np.asarray(c)[np.asarray(c)[:, :, 3] > 200][:, :3] for c in cuts]
    )
    if len(px) > 20000:
        px = px[np.random.default_rng(1).choice(len(px), 20000, replace=False)]
    pal = (
        [c for c, share in pd.palette(px, 7) if share > 0.02][:6]
        if len(px) > 50
        else []
    )
    x0 = W - m - mm(60)
    label.draw(d, x0, top_y + label.size, "สี / Colours", (60, 60, 68, 255))
    rows = []
    for k, c in enumerate(pal):
        y = top_y + mm(8) + k * mm(20)
        d.rounded_rectangle((x0, y, x0 + mm(16), y + mm(16)), radius=mm(2), fill=c)
        hexv = pd.hex_of(c)
        small.draw(d, x0 + mm(20), y + mm(7), hexv, (40, 40, 46, 255))
        small.draw(
            d,
            x0 + mm(20),
            y + mm(13),
            "RGB " + ",".join(str(v) for v in c),
            (120, 120, 128, 255),
        )
        rows.append(hexv)
    # expressions and poses
    y0 = floor + mm(20)
    if len(others) > 10:
        fail(f"too many extra pictures for one sheet ({len(others)}); keep 10 or fewer")
    if others:
        cell_h = H - y0 - m
        cell_w = min(mm(46), (W - 2 * m - mm(110)) / len(others))
        for i, p in enumerate(others):
            c = cut_out(ImageOps.exif_transpose(Image.open(p)))
            box = c.getchannel("A").getbbox() or (0, 0, c.width, c.height)
            c = c.crop(box)
            s = min((cell_w - mm(4)) / c.width, (cell_h - mm(10)) / c.height)
            im = c.resize(
                (max(1, round(c.width * s)), max(1, round(c.height * s))), Image.LANCZOS
            )
            x = round(m + i * cell_w + (cell_w - im.width) / 2)
            d.rounded_rectangle(
                (m + i * cell_w + mm(1), y0, m + (i + 1) * cell_w - mm(1), H - m),
                radius=mm(3),
                fill=(255, 255, 255),
                outline=(228, 228, 234),
                width=2,
            )
            sheet.paste(im, (x, y0 + mm(2)), im)
            tag = p.stem.replace("_", " ")
            while small.width(tag) > cell_w - mm(4) and len(tag) > 3:
                tag = tag[:-1]
            small.draw(
                d,
                m + i * cell_w + (cell_w - small.width(tag)) / 2,
                H - m - mm(2),
                tag,
                (100, 100, 108, 255),
            )
    # notes
    nx = W - m - mm(100)
    ny = y0
    if notes:
        label.draw(d, nx, ny + label.size, "โน้ต / Notes", (60, 60, 68, 255))
        ny += mm(9)
        for note in notes:
            for line in pl.wrap("• " + note, small, mm(98)):
                ny += small.size * 1.45
                if ny > H - m:
                    fail("the notes are too long for the sheet; keep them short")
                small.draw(d, nx, ny, line, (50, 50, 56, 255))
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((mm(40), mm(14)))
        sheet.paste(lg, (W - m - lg.width, m), lg)
    stem = re.sub(r"[^\w฀-๿-]+", "_", name).strip("_") or "character"
    sheet.save(out / f"{stem}_sheet.png", dpi=(DPI, DPI))
    pd.save_pdf([sheet], out / f"{stem}_sheet.pdf", DPI)
    (out / "palette.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(
        f"{name}: {len(views)} views, {len(others)} more, {len(pal)} colours -> {stem}_sheet.png",
        flush=True,
    )


# ---------- comicpage ----------

PAGE_SIZES = {"B5": (182, 257), "A4": (210, 297), "A5": (148, 210), "US": (168, 260)}
AUTO_ROWS = {
    1: [1],
    2: [1, 1],
    3: [1, 2],
    4: [2, 2],
    5: [2, 1, 2],
    6: [2, 2, 2],
    7: [2, 3, 2],
    8: [2, 2, 2, 2],
    9: [3, 3, 3],
}


def parse_pages(text, pics, name):
    """[(rows or None, [panel])]: 'page:' or 'page: 1 2 2' (panels per row) starts a page; the
    rest is the webtoon script (a picture's name, then say/think/shout/box/sfx lines)."""
    import prod_webtoon as wt

    pages, chunk, rows = [], [], None
    title = ""

    def close():
        if any(
            c.strip() and not c.strip().startswith("#") for c in chunk
        ):  # blanks and comments make no page
            _t, panels = wt.parse("\n".join(chunk), pics, name)
            pages.append((rows, panels))

    for raw in text.splitlines():
        s = raw.strip()
        m = re.match(r"^page\s*:?\s*([\d\s]*)$", s, re.IGNORECASE)
        if m:
            close()
            chunk = []
            rows = [int(x) for x in m.group(1).split()] if m.group(1).strip() else None
            continue
        if (
            s.startswith("#")
            and not title
            and not pages
            and not any(c.strip() for c in chunk)
        ):
            title = s.lstrip("#").strip()
            continue
        chunk.append(raw)
    close()
    for n, (r, panels) in enumerate(pages, 1):
        if not panels:
            fail(f"{name}: page {n} has no panels")
        if r is not None and sum(r) != len(panels):
            fail(
                f"{name}: page {n} says {'+'.join(map(str, r))} = {sum(r)} panels but has {len(panels)}"
            )
        if r is None and len(panels) not in AUTO_ROWS:
            fail(
                f"{name}: page {n} has {len(panels)} panels; give its layout, e.g. page: 3 3 3 2"
            )
    return title, pages


def comicpage(src, out):
    """Comic or manga pages for print from the panels and a script .txt: the webtoon script
    (a picture's name, then say/think/shout/box/sfx [place]: text) with 'page:' lines to start
    each page; 'page: 1 2 2' gives the panels per row (otherwise a layout is picked).
    SIZE=B5 (A4, A5, US), GUTTER=4 mm, FONT=mali (itim, sarabun, kanit), LETTERS=1 (0.6-1.8),
    RTL=1 reads right to left (manga). Output: <name>_p01.png ..., <name>.pdf, print/ (CMYK with
    bleed for the printer), <name>.jpg (the pages side by side)."""
    from PIL import Image, ImageDraw, ImageOps

    import prod_design as pd
    import prod_layout as pl
    import prod_webtoon as wt
    from prod_manga import FALLBACK_FONT, FONT_DIR, FONT_NAMES

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    pics = {
        p.name for p in root.iterdir() if p.is_file() and p.suffix.lower() in wt.PICTURE
    }
    scripts = [
        (p, p.read_text(encoding="utf-8-sig")) for p in sorted(root.glob("*.txt"))
    ]
    scripts = [(p, t) for p, t in scripts if wt.is_script(t, pics)]
    if not scripts:
        fail("push the panels and a script .txt (prod howto comicpage)")
    size = os.environ.get("SIZE", "B5").strip().upper() or "B5"
    if size not in PAGE_SIZES:
        fail(f"SIZE must be one of {', '.join(PAGE_SIZES)}")
    gutter = mm(float(os.environ.get("GUTTER", "4") or 4))
    letters = float(os.environ.get("LETTERS", "1") or 1)
    if not 0.6 <= letters <= 1.8:
        fail("LETTERS: 0.6 to 1.8")
    rtl = os.environ.get("RTL", "0") == "1"
    want = (os.environ.get("FONT", "") or "mali").strip().lower()
    if want in FONT_NAMES and (FONT_DIR / FONT_NAMES[want]).is_file():
        font = str(FONT_DIR / FONT_NAMES[want])
    elif pathlib.Path(FALLBACK_FONT).is_file():
        font = FALLBACK_FONT
    else:
        font = str(pl.kanit("Kanit-Regular.ttf"))
    W, H = (mm(v) for v in PAGE_SIZES[size])
    margin = mm(12)
    cw = W - 2 * margin
    for script, text in scripts:
        _title, pages = parse_pages(text, pics, script.name)
        out_pages = []
        for rows, panels in pages:
            rows = rows or AUTO_ROWS[len(panels)]
            page = Image.new("RGB", (W, H), (255, 255, 255))
            d = ImageDraw.Draw(page)
            row_h = (H - 2 * margin - gutter * (len(rows) - 1)) / len(rows)
            k = 0
            for r, count in enumerate(rows):
                pw = (cw - gutter * (count - 1)) / count
                for c in range(count):
                    col = count - 1 - c if rtl else c
                    x = margin + col * (pw + gutter)
                    y = margin + r * (row_h + gutter)
                    panel = panels[k]
                    k += 1
                    with Image.open(root / panel["file"]) as im:
                        im = ImageOps.exif_transpose(im)
                        if im.mode in ("RGBA", "LA", "PA"):
                            art = im.convert("RGBA")
                            im = Image.new("RGB", art.size, (255, 255, 255))
                            im.paste(art, mask=art.getchannel("A"))
                        art = pd.fit_into(im.convert("RGB"), round(pw), round(row_h))
                    # letters the same size in every panel: the pen's scale follows the panel width
                    pen = wt.Pen(
                        font,
                        str(pl.kanit("Kanit-Regular.ttf")),
                        letters * (cw * 0.65) / art.width,
                        (232, 69, 60),
                    )
                    placed = []
                    for phase in ("tail", "body"):
                        for item in panel["lines"]:
                            wt.draw_line(pen, art, item, placed, phase)
                    page.paste(art, (round(x), round(y)))
                    d.rectangle(
                        (
                            round(x),
                            round(y),
                            round(x) + art.width - 1,
                            round(y) + art.height - 1,
                        ),
                        outline=(20, 20, 20),
                        width=max(3, mm(0.5)),
                    )
            out_pages.append(page)
        stem = script.stem
        for n, p in enumerate(out_pages, 1):
            p.save(out / f"{stem}_p{n:02d}.png", dpi=(DPI, DPI))
        pd.save_pdf(out_pages, out / f"{stem}.pdf", DPI)
        pd.to_print(
            out_pages,
            out,
            stem,
            "{}x{}mm".format(*PAGE_SIZES[size]),
            "portrait",
        )
        pd.sheet(out_pages[:6], out / f"{stem}.jpg", 800)
        print(
            f"{script.name}: {len(out_pages)} pages ({size}) -> {stem}.pdf, print/",
            flush=True,
        )


# ---------- floorplan ----------

ROOM_COLOURS = [
    (("นอน", "bed"), (196, 219, 244)), (("น้ำ", "bath", "toilet", "wc", "ส้วม"), (190, 232, 232)),
    (("ครัว", "kitchen"), (250, 230, 180)), (("นั่งเล่น", "living", "lounge", "รับแขก"), (205, 236, 200)),
    (("ทาน", "dining", "อาหาร"), (247, 214, 190)), (("ทำงาน", "office", "study"), (226, 214, 244)),
    (("จอด", "garage", "parking"), (222, 222, 226)), (("ระเบียง", "balcony", "terrace", "ซักล้าง", "laundry"), (236, 228, 212)),
]  # fmt: skip
SPARE = [
    (244, 205, 214),
    (214, 236, 214),
    (230, 222, 200),
    (204, 224, 240),
    (240, 226, 204),
]


def parse_rooms(text):
    """(meta, rooms): title:, scale: 1:100, north: 0, metre: <px a metre>; rooms as
    'name | x,y (% of the plan, a point inside the room) | area text'."""
    meta, rooms = {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^(title|scale|north|metre|meter)\s*:\s*(.+)$", s, re.IGNORECASE)
        if m:
            meta[m.group(1).lower().replace("meter", "metre")] = m.group(2).strip()
            continue
        parts = [p.strip() for p in s.split("|")]
        if len(parts) < 2 or not re.fullmatch(r"[\d.]+\s*,\s*[\d.]+", parts[1]):
            fail(
                f"rooms.txt line {n}: name | x,y | area (x,y in % of the plan: a point inside the room)"
            )
        x, y = (float(v) for v in parts[1].split(","))
        if not (0 <= x <= 100 and 0 <= y <= 100):
            fail(f"rooms.txt line {n}: x,y are % of the plan, 0 to 100")
        rooms.append(
            {"name": parts[0], "at": (x, y), "area": parts[2] if len(parts) > 2 else ""}
        )
    if not rooms:
        fail("rooms.txt has no rooms (name | x,y | area)")
    return meta, rooms


def room_colour(name, k):
    low = name.lower()
    for keys, c in ROOM_COLOURS:
        if any(key in low for key in keys):
            return c
    return SPARE[k % len(SPARE)]


def floorplan(src, out):
    """A floor plan made presentable from a plan picture (a scan, a photo taken square on, or an
    export) and rooms.txt: 'ห้องนอน 1 | 30,40 | 12 ตร.ม.' a line (a point inside each room in %
    of the plan), plus title:, scale: 1:100 with metre: <pixels in a metre> or DPI=<the scan's
    dpi> for a scale bar, north: <degrees> for the arrow. GAP=5 closes doorways (in % of the
    plan's width) so a colour stays in its room. Output: floorplan.png, floorplan.pdf, rooms.csv."""
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageOps

    import prod_design as pd

    src, out = pathlib.Path(src), pathlib.Path(out)
    root = src if src.is_dir() else src.parent
    plans = [src] if src.is_file() else pictures(root)  # a named picture is the plan
    if not plans:
        fail("push the plan picture and rooms.txt")
    if not (root / "rooms.txt").is_file():
        fail(
            "push rooms.txt: name | x,y | area, one room a line (x,y = % of the plan, a point inside the room)"
        )
    meta, rooms = parse_rooms((root / "rooms.txt").read_text(encoding="utf-8"))
    with Image.open(plans[0]) as im:
        dpi_info = im.info.get("dpi", (0, 0))[0]
        plan = ImageOps.exif_transpose(im).convert("L")
    first_w = plan.width  # metre: and the dpi are about the picture as pushed
    long_side = max(plan.size)
    if long_side > 4000:
        plan = plan.resize(
            (
                round(plan.width * 4000 / long_side),
                round(plan.height * 4000 / long_side),
            ),
            Image.LANCZOS,
        )
    g = np.asarray(plan)
    ink = cv2.adaptiveThreshold(
        g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15
    )
    gap = float(os.environ.get("GAP", "5") or 5)
    if not 0.2 <= gap <= 15:
        fail("GAP: 0.2 to 15 (% of the plan's width)")
    k = max(3, int(plan.width * gap / 100) | 1)
    walls = cv2.morphologyEx(
        ink, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
    )
    free = (walls == 0).astype(np.uint8)
    _n, labels = cv2.connectedComponents(free, connectivity=4)
    border = (
        set(labels[0, :]) | set(labels[-1, :]) | set(labels[:, 0]) | set(labels[:, -1])
    )
    colour = np.full((*g.shape, 3), 255, np.uint8)
    rows, used = [["room", "area", "share of the plan"]], {}
    for i, r in enumerate(rooms):
        x = min(plan.width - 1, int(r["at"][0] / 100 * plan.width))
        y = min(plan.height - 1, int(r["at"][1] / 100 * plan.height))
        lab = labels[y, x]
        if free[y, x] == 0 or lab == 0:
            fail(
                f"{r['name']}: the point {r['at'][0]:g},{r['at'][1]:g} is on a line; move it inside the room"
            )
        if lab in border:
            fail(f"{r['name']}: its colour runs out of the plan (an open doorway or a gap in a wall); "
                 f"raise GAP (now {gap:g}) or draw the opening closed")  # fmt: skip
        if lab in used:
            fail(
                f"{r['name']} and {used[lab]} are in one space; raise GAP to close the doorway between them, or merge them"
            )
        used[lab] = r["name"]
        mask = labels == lab
        share = (
            mask.mean()
        )  # a closed room may be most of the plan: leaks show at the edge
        c = room_colour(r["name"], i)
        colour[mask] = c
        _ys, _xs = np.nonzero(mask)
        dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
        cy, cx = np.unravel_index(
            np.argmax(dist), dist.shape
        )  # the roomiest point: the label's place
        r.update(colour=c, centre=(cx, cy), room=dist.max())
        rows.append([r["name"], r["area"], f"{share:.3f}"])
    # the plan's own lines over the colours
    lines = np.where(ink > 0, 40, 255).astype(np.uint8)
    shaded = (colour.astype(np.float32) * (lines[:, :, None] / 255.0)).astype(np.uint8)
    art = Image.fromarray(shaded)
    _bname, accent, logo, _f = pd.brand_kit(root)
    pl, bold, reg, fallback = fonts()
    side = max(art.size)
    unit = side / 1000
    d = ImageDraw.Draw(art)
    for r in rooms:
        cx, cy = r["centre"]
        size = max(12, min(28 * unit, r["room"] * 0.45))
        f1 = pl.Face(bold, size, fallback)
        f2 = pl.Face(reg, size * 0.8, fallback)
        texts = [(r["name"], f1)] + ([(r["area"], f2)] if r["area"] else [])
        h = sum(f.size * 1.25 for _t, f in texts)
        y = cy - h / 2
        for t, f in texts:
            y += f.size
            f.draw(d, cx - f.width(t) / 2, y, t, (25, 25, 30, 255))
            y += f.size * 0.25
    # the frame: title, legend, north arrow, scale bar
    pad = round(60 * unit)
    panel_w = round(320 * unit)
    fl = pl.Face(reg, 20 * unit, fallback)
    legend_h = sum(max(44 * unit, len(pl.wrap(r["name"] + (f"  {r['area']}" if r["area"] else ""), fl, panel_w - 44 * unit))
                       * fl.size * 1.25 + 14 * unit) for r in rooms)  # fmt: skip
    # tall enough for the title, the legend, the arrow and the scale bar, even beside a wide plan
    W, Hh = (
        art.width + panel_w + 3 * pad,
        round(max(art.height + 2 * pad, 2 * pad + 160 * unit + legend_h + 300 * unit)),
    )
    sheet = Image.new("RGB", (W, Hh), (255, 255, 255))
    sheet.paste(art, (pad, pad))
    d = ImageDraw.Draw(sheet)
    px = art.width + 2 * pad
    ft = pl.Face(bold, 34 * unit, fallback)
    y = pad + ft.size
    title = meta.get("title") or (
        "แปลนพื้น" if any(THAI.search(r["name"]) for r in rooms) else "Floor plan"
    )
    for line in pl.wrap(title, ft, panel_w):
        ft.draw(d, px, y, line, (*accent, 255))
        y += ft.size * 1.2
    fl = pl.Face(reg, 20 * unit, fallback)
    y += 20 * unit
    for r in rooms:
        d.rounded_rectangle(
            (px, y, px + 30 * unit, y + 30 * unit),
            radius=5 * unit,
            fill=r["colour"],
            outline=(120, 120, 126),
        )
        label = r["name"] + (f"  {r['area']}" if r["area"] else "")
        for j, line in enumerate(pl.wrap(label, fl, panel_w - 44 * unit)):
            fl.draw(
                d,
                px + 44 * unit,
                y + 22 * unit + j * fl.size * 1.25,
                line,
                (40, 40, 46, 255),
            )
        y += max(
            44 * unit,
            len(pl.wrap(label, fl, panel_w - 44 * unit)) * fl.size * 1.25 + 14 * unit,
        )
    # north arrow
    ang = math.radians(float(meta.get("north", "0") or 0))
    ax, ay, ar = px + 60 * unit, Hh - pad - 170 * unit, 46 * unit
    tip = (ax + ar * math.sin(ang), ay - ar * math.cos(ang))
    left = (ax + ar * 0.45 * math.sin(ang - 2.5), ay - ar * 0.45 * math.cos(ang - 2.5))
    right = (ax + ar * 0.45 * math.sin(ang + 2.5), ay - ar * 0.45 * math.cos(ang + 2.5))
    d.polygon([tip, left, (ax, ay), right], fill=(30, 30, 36))
    d.ellipse(
        (ax - ar * 1.15, ay - ar * 1.15, ax + ar * 1.15, ay + ar * 1.15),
        outline=(150, 150, 156),
        width=max(2, round(2 * unit)),
    )
    fn = pl.Face(bold, 24 * unit, fallback)
    fn.draw(
        d,
        tip[0] + (tip[0] - ax) * 0.45 - fn.width("N") / 2,
        tip[1] + (tip[1] - ay) * 0.45 + fn.size * 0.4,
        "N",
        (30, 30, 36, 255),
    )
    # scale bar: pixels in a metre from metre:, or scale: with the scan's dpi
    per_m = None
    s = (
        art.width / first_w
    )  # the plan may have been made smaller than the pushed picture
    if meta.get("metre"):
        per_m = float(meta["metre"]) * s
    elif meta.get("scale") and (os.environ.get("DPI") or dpi_info):
        m = re.fullmatch(r"1\s*:\s*(\d+)", meta["scale"])
        if not m:
            fail("scale: like 1:100")
        dpi = float(os.environ.get("DPI") or dpi_info)
        per_m = dpi / 0.0254 / int(m.group(1)) * s
    fits = (
        [
            v
            for v in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100)
            if v * per_m <= panel_w * 0.9
        ]
        if per_m
        else []
    )
    if per_m and not fits:
        print(
            "note: no scale bar (even 10 cm is wider than the space beside the plan)",
            flush=True,
        )
        per_m = None
    if per_m:
        span = fits[-1]  # the longest round length that fits beside the plan
        span = f"{span:g}"
        span_m = float(span)
        bx, by = px, Hh - pad - 40 * unit
        seg = span_m * per_m / 2
        for k2 in range(2):
            d.rectangle(
                (bx + k2 * seg, by, bx + (k2 + 1) * seg, by + 14 * unit),
                fill=(30, 30, 36) if k2 == 0 else (255, 255, 255),
                outline=(30, 30, 36),
            )
        fs = pl.Face(reg, 18 * unit, fallback)
        fs.draw(d, bx, by - 8 * unit, "0", (30, 30, 36, 255))
        fs.draw(
            d,
            bx + 2 * seg - fs.width(f"{span} m"),
            by - 8 * unit,
            f"{span} m",
            (30, 30, 36, 255),
        )
        # no "1:100" printed: the bar stays right at any print size, a ratio would not
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((panel_w * 0.6, 80 * unit))
        sheet.paste(
            lg,
            (
                round(W - pad - lg.width),
                round(Hh - pad - lg.height - (90 * unit if per_m else 0)),
            ),
            lg,
        )
    sheet.save(out / "floorplan.png")
    pd.save_pdf([sheet], out / "floorplan.pdf", 200)
    import csv

    with open(out / "rooms.csv", "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(
            rows
        )  # names and areas with commas stay in their column
    print(
        f"{plans[0].name}: {len(rooms)} rooms coloured -> floorplan.png"
        + ("" if per_m else " (no scale bar: add metre: or scale: with DPI)"),
        flush=True,
    )
