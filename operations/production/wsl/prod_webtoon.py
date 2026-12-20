"""prod-ai webtoon: an episode in one long vertical strip, with Thai speech bubbles.

Push the panels (drawings, prod gen or prod sketch pictures) and a script, one .txt per
episode. The panels go one under another at the strip's width, each with its bubbles:

  # ตอนที่ 1 · วันแรกที่ร้าน
  01.png
  box: เช้าวันจันทร์ ที่ร้านกาแฟเล็ก ๆ
  say tl: มีใครอยู่ไหมคะ
  say br: สวัสดีครับ! เชิญเลย
  ---
  02.png
  think tr: ร้านนี้หอมจัง
  shout b: ว้าว!
  sfx c: ติ๊ง!

A line that names a pushed picture starts a panel; the lines under it go on it. `# ...`
is the episode title (a title card on top); `---` leaves a longer gap (a new scene).
The kinds: say (a round bubble with a tail), think (a bubble with little circles),
shout (a spiky bubble), box (a narration box), sfx (big lettering on the art).
Where it sits: tl, t, tr, l, c, r, bl, b, br (top-left ... bottom-right; say goes t
by default, box tl, sfx c).

Settings:
  WIDTH=800      the strip's width (Webtoon and LINE Webtoon take 800)
  FONT=mali      mali (rounded, comic), itim (hand-lettered), sarabun or kanit; or a pushed .ttf
  SIZE=1         letter size (0.6-1.8)
  GUTTER=120     the white between panels, in pixels (a --- leaves three times as much)
  ACCENT=#E8453C sound-effect colour
Output per episode: <name>_strip.png (the whole strip), <name>_001.jpg ... (cut into
800x1280 pieces at most, under 2 MB each, as Webtoon Canvas takes them), <name>_thumb.jpg
(1080x1080 from the first panel), <name>.html (read it in a browser, as on a phone).
"""

import html
import math
import os
import pathlib
import re
import sys
import time

KINDS = ("say", "think", "shout", "box", "sfx")
PLACES = {"tl": (0.28, 0.16), "t": (0.5, 0.14), "tr": (0.72, 0.16),
          "l": (0.28, 0.5), "c": (0.5, 0.5), "r": (0.72, 0.5),
          "bl": (0.28, 0.84), "b": (0.5, 0.86), "br": (0.72, 0.84)}  # fmt: skip
DEFAULT_PLACE = {"say": "t", "think": "t", "shout": "t", "box": "tl", "sfx": "c"}
PICTURE = {".jpg", ".jpeg", ".png", ".webp"}
LINE = re.compile(r"^(?P<kind>[a-z]+)(?:\s+(?P<at>[a-z]{1,2}))?\s*:\s*(?P<text>.+)$")
PIECE_H = 1280  # Webtoon Canvas: at most 800x1280 a piece
PIECE_BYTES = 2 * 1024 * 1024


def fail(msg):
    sys.exit(f"webtoon: {msg}")


def env_num(key, default, lo, hi):
    raw = os.environ.get(key, "").strip()
    try:
        v = float(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo:g}-{hi:g}: {raw}")
    return v


def parse(text, pictures, name="webtoon.txt"):
    """An episode: (title, [panel]), a panel {file, gap_before, lines: [{kind, at, text}]}."""
    title, panels, scene = "", [], False
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            if not panels and not title:
                title = line.lstrip("#").strip()
            continue  # a comment after the title
        if line == "---":
            scene = True
            continue
        if re.fullmatch(r"page\s*:?[\d\s]*", line, re.IGNORECASE):
            continue  # a printed page break (prod ai comicpage): the strip has no pages
        if line in pictures:
            panels.append({"file": line, "scene": scene, "lines": []})
            scene = False
            continue
        m = LINE.match(line)
        if not m or m["kind"] not in KINDS:
            if pathlib.Path(line).suffix.lower() in PICTURE:
                fail(f"{name} line {n}: no picture {line} pushed")
            fail(
                f"{name} line {n}: '{line}' (a picture's name, or {', '.join(KINDS)} [place]: text)"
            )
        if not panels:
            fail(f"{name} line {n}: a line before the first panel's picture")
        at = m["at"] or DEFAULT_PLACE[m["kind"]]
        if at not in PLACES:
            fail(f"{name} line {n}: place {at}: {', '.join(PLACES)}")
        panels[-1]["lines"].append(
            {"kind": m["kind"], "at": at, "text": m["text"].strip()}
        )
    return title, panels


def is_script(text, pictures):
    """A .txt is an episode when one of its lines names a pushed picture."""
    return any(line.strip() in pictures for line in text.splitlines())


# ---------- drawing ----------


class Pen:
    def __init__(self, font_path, fallback, scale, accent):
        import prod_layout as pl

        self.pl, self.font_path, self.fallback = pl, font_path, fallback
        self.scale, self.accent = scale, accent

    def face(self, size, path=None):
        return self.pl.Face(
            path or self.font_path, round(size * self.scale), self.fallback
        )

    def block(self, text, face, maxw):
        lines = self.pl.wrap(text, face, maxw) or [""]
        w = max(face.width(x) for x in lines)
        return lines, w, len(lines) * face.size * 1.25

    def write(
        self,
        d,
        lines,
        face,
        cx,
        top,
        fill,
        stroke=0,
        stroke_fill=None,
        align="center",
        left=0,
    ):
        for i, line in enumerate(lines):
            x = cx - face.width(line) / 2 if align == "center" else left
            y = top + face.size * (1.0 + 1.25 * i)
            for t, f in face.runs(line):
                d.text((x, y), t, font=f, fill=fill, anchor="ls",
                       stroke_width=stroke, stroke_fill=stroke_fill)  # fmt: skip
                x += f.getlength(t)


def tail_points(cx, cy, rx, ry, tx, ty, width):
    """A triangle from the ellipse's edge towards (tx, ty)."""
    ang = math.atan2(ty - cy, tx - cx)
    ex, ey = cx + rx * 0.8 * math.cos(ang), cy + ry * 0.8 * math.sin(ang)
    nx, ny = -math.sin(ang), math.cos(ang)
    length = max(rx, ry) * 0.55
    tip = (ex + length * math.cos(ang), ey + length * math.sin(ang))
    return [(ex + nx * width, ey + ny * width), (ex - nx * width, ey - ny * width), tip]


def spikes(cx, cy, rx, ry, n=18):
    pts = []
    for i in range(n * 2):
        a = math.pi * i / n
        k = 1.22 if i % 2 == 0 else 0.98
        pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return pts


def clear_of(rect, placed, H, W=None, margin=10):
    """rect (x0, y0, x1, y1) moved as little as it can so it covers none of the ones placed
    before: where it was asked, then just below, above, left and right of each of them (left
    and right only when W is given). It takes the nearest clear place; when there is none (a
    short, crowded panel), the place where it covers the least."""
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0

    def inside(x, y):
        x = x if W is None else min(max(x, 12), W - w - 12)
        return x, min(max(y, 12), H - h - 12)

    def covered(x, y):
        area = 0.0
        for r in placed:
            dx = min(x + w + margin, r[2] + margin) - max(x, r[0])
            dy = min(y + h + margin, r[3] + margin) - max(y, r[1])
            if dx > 0 and dy > 0:
                area += dx * dy
        return area

    tries = [inside(x0, y0)]
    for r in placed:
        tries += [inside(x0, r[3] + margin), inside(x0, r[1] - margin - h)]
        if W is not None:
            tries += [inside(r[2] + margin, y0), inside(r[0] - margin - w, y0)]
    x, y = min(tries, key=lambda t: (covered(*t), abs(t[0] - x0) + abs(t[1] - y0)))
    return x, y, x + w, y + h


def draw_line(pen, img, item, placed, phase):
    """One bubble, box or sound effect on a panel picture (RGB, the strip's width), in two
    passes over all of a panel's lines: "tail" places each (clear of the ones placed before)
    and draws the tails and thought circles; "body" draws the bubbles, boxes and words over
    every tail, so no tail covers another bubble's words."""
    from PIL import ImageDraw

    d = ImageDraw.Draw(img)
    W, H = img.size
    fx, fy = PLACES[item["at"]]
    kind, text = item["kind"], item["text"]
    ink, white = (20, 20, 20), (255, 255, 255)
    edge = max(2, round(3 * W / 800))
    if kind == "sfx":
        if phase == "tail":
            return
        import prod_layout as pl

        face = pen.face(W * 0.11, str(pl.kanit("Kanit-SemiBold.ttf")))
        lines, w, h = pen.block(text, face, W * 0.8)
        cx = min(max(W * fx, w / 2 + 16), W - w / 2 - 16)
        cy = min(max(H * fy, h / 2 + 16), H - h / 2 - 16)
        pen.write(d, lines, face, cx, cy - h / 2, (*pen.accent, 255),
                  stroke=round(face.size * 0.09), stroke_fill=white)  # fmt: skip
        return
    face = pen.face(W * 0.039)
    pad = face.size * 0.7
    if kind == "box":
        lines, w, h = pen.block(text, face, W * 0.6)
        bw, bh = w + 2 * pad, h + 1.4 * pad
        if phase == "tail":
            x0 = min(max(W * fx - bw / 2, 12), W - bw - 12)
            y0 = min(max(H * fy - bh / 2, 12), H - bh - 12)
            x0, y0, _x1, _y1 = clear_of((x0, y0, x0 + bw, y0 + bh), placed, H, W)
            placed.append((x0, y0, x0 + bw, y0 + bh))
            item["_at"] = (x0, y0)
            return
        x0, y0 = item["_at"]
        d.rectangle(
            (x0, y0, x0 + bw, y0 + bh), fill=(255, 248, 214), outline=ink, width=edge
        )
        pen.write(d, lines, face, 0, y0 + pad * 0.6, ink, align="left", left=x0 + pad)
        return
    lines, w, h = pen.block(text, face, W * 0.38)
    rx, ry = w / 2 * 1.32 + pad, h / 2 * 1.45 + pad * 0.8
    tx, ty = W * 0.5, H * 0.55  # the tail points into the panel
    if phase == "tail":
        cx = min(max(W * fx, rx + 14), W - rx - 14)
        cy = min(max(H * fy, ry + 14), H - ry - 14)
        k = 1.25 if kind == "shout" else 1.05  # spikes reach past the oval
        left, top, _x1, _y1 = clear_of(
            (cx - rx * k, cy - ry * k, cx + rx * k, cy + ry * k), placed, H, W
        )
        cx, cy = left + rx * k, top + ry * k
        box = (cx - rx * k, cy - ry * k, cx + rx * k, cy + ry * k)
        if any(
            box[0] < r[2] and r[0] < box[2] and box[1] < r[3] and r[1] < box[3]
            for r in placed
        ):
            short = text if len(text) <= 24 else text[:24] + "…"
            print(f"warning: '{short}' overlaps a bubble before it: the panel is too small for "
                  "both; shorten one or give it another place", flush=True)  # fmt: skip
        placed.append((cx - rx * k, cy - ry * k, cx + rx * k, cy + ry * k))
        item["_at"] = (cx, cy)
        if kind == "say":
            d.polygon(
                tail_points(cx, cy, rx, ry, tx, ty, rx * 0.16),
                fill=white,
                outline=ink,
                width=edge,
            )
        elif kind == "think":  # little circles towards the panel
            ang = math.atan2(ty - cy, tx - cx)
            for k2, r in ((1.18, ry * 0.16), (1.42, ry * 0.1)):
                px, py = cx + rx * k2 * math.cos(ang), cy + ry * k2 * math.sin(ang)
                d.ellipse(
                    (px - r, py - r, px + r, py + r),
                    fill=white,
                    outline=ink,
                    width=edge,
                )
        return
    cx, cy = item["_at"]
    if kind == "shout":
        d.polygon(spikes(cx, cy, rx, ry), fill=white, outline=ink, width=edge)
    else:
        d.ellipse(
            (cx - rx, cy - ry, cx + rx, cy + ry), fill=white, outline=ink, width=edge
        )
        if kind == "say":  # the tail's base under the bubble's white
            inner = tail_points(
                cx, cy, rx - edge * 2, ry - edge * 2, tx, ty, rx * 0.16 - edge * 1.5
            )[:2]
            d.polygon([inner[0], inner[1], (cx, cy)], fill=white)
    pen.write(d, lines, face, cx, cy - h / 2, ink)


def title_card(pen, W, title):
    from PIL import Image, ImageDraw

    import prod_layout as pl

    face = pen.face(W * 0.065, str(pl.kanit("Kanit-SemiBold.ttf")))
    lines, _w, h = pen.block(title, face, W * 0.84)
    card = Image.new("RGB", (W, round(h + W * 0.24)), (255, 255, 255))
    d = ImageDraw.Draw(card)
    pen.write(d, lines, face, W / 2, W * 0.1, (20, 20, 20))
    bar = W * 0.08
    d.rectangle(
        (
            W / 2 - bar / 2,
            card.height - W * 0.08,
            W / 2 + bar / 2,
            card.height - W * 0.08 + 5,
        ),
        fill=pen.accent,
    )
    return card


def save_piece(img, dest):
    for q in (90, 84, 78, 70, 62):
        img.save(dest, quality=q, optimize=True)
        if dest.stat().st_size <= PIECE_BYTES:
            return
    fail(f"{dest.name}: over 2 MB even at quality 62")


def reader(dest, title, pieces):
    from urllib.parse import quote

    imgs = "\n".join(
        f'<img src="{html.escape(quote(p))}" alt="">' for p in pieces
    )  # a # in a name
    dest.write_text(
        "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        f"<title>{html.escape(title or dest.stem)}</title>"
        "<style>body{margin:0;background:#222}img{display:block;width:100%;max-width:800px;margin:0 auto}</style>\n"
        f"{imgs}\n",
        encoding="utf-8",
    )


def webtoon(src, out):
    from PIL import Image, ImageOps

    import prod_layout as pl
    from prod_manga import FALLBACK_FONT, FONT_DIR, FONT_NAMES

    src, out = pathlib.Path(src), pathlib.Path(out)
    folder = src if src.is_dir() else src.parent
    pictures = {
        p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() in PICTURE
    }
    if not pictures:
        fail("push the panels (pictures) and a script .txt (see prod howto webtoon)")
    scripts = []
    for p in sorted(folder.glob("*.txt")):
        text = p.read_text(encoding="utf-8-sig")
        if is_script(text, pictures):
            scripts.append((p, text))
    if not scripts:
        fail(
            "no script: a .txt with the panels' picture names (see prod howto webtoon)"
        )
    W = int(env_num("WIDTH", 800, 400, 1600))
    scale = env_num("SIZE", 1.0, 0.6, 1.8)  # the sizes already follow WIDTH
    gutter = int(env_num("GUTTER", 120, 0, 800) * W / 800)
    raw = os.environ.get("ACCENT", "").strip() or "#E8453C"
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"ACCENT must look like #RRGGBB: {raw}")
    accent = tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
    want = os.environ.get("FONT", "").strip() or "mali"
    if want.lower() in FONT_NAMES and (FONT_DIR / FONT_NAMES[want.lower()]).is_file():
        font = str(FONT_DIR / FONT_NAMES[want.lower()])
    elif (folder / want).is_file() and want.lower().endswith((".ttf", ".otf")):
        font = str(folder / want)
    elif want.lower() in FONT_NAMES and pathlib.Path(FALLBACK_FONT).is_file():
        print(f"font {want} missing (run ai-setup): using Waree", flush=True)
        font = FALLBACK_FONT
    else:
        fail(
            f"FONT: {', '.join(FONT_NAMES)}, or a .ttf/.otf pushed into the project: {want}"
        )
    pen = Pen(font, str(pl.kanit("Kanit-Regular.ttf")), scale, accent)
    t0 = time.time()
    for script, text in scripts:
        title, panels = parse(text, pictures, script.name)
        parts = (
            [(0, title_card(pen, W, title))] if title else []
        )  # (white above, picture)
        first = None
        for panel in panels:
            img = ImageOps.exif_transpose(Image.open(folder / panel["file"]))
            if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
                art = img.convert("RGBA")  # see-through parts on the strip's white
                img = Image.new("RGB", art.size, (255, 255, 255))
                img.paste(art, mask=art.getchannel("A"))
            img = img.convert("RGB")
            img = img.resize(
                (W, max(1, round(img.height * W / img.width))), Image.LANCZOS
            )
            if first is None:
                first = img.copy()  # the thumbnail: the art without its bubbles
            placed = []
            for phase in (
                "tail",
                "body",
            ):  # every tail first, then the bubbles over them
                for item in panel["lines"]:
                    draw_line(pen, img, item, placed, phase)
            parts.append((gutter * (3 if panel["scene"] else 1) if parts else 0, img))
        height = (
            sum(gap + p.height for gap, p in parts) + gutter
        )  # white at the end too
        strip = Image.new("RGB", (W, height), (255, 255, 255))
        y = 0
        for gap, p in parts:
            y += gap
            strip.paste(p, (0, y))
            y += p.height
        stem = script.stem
        strip.save(out / f"{stem}_strip.png", optimize=True)
        names = []
        # the pieces: at most 800 wide (a wider strip is made smaller) and 1280 tall, equal
        # in height (none a thin sliver)
        shrink = min(1.0, 800 / W)
        most = math.floor(PIECE_H / shrink)  # the strip's rows a piece may hold
        count = math.ceil(strip.height / most)
        cut = min(most, math.ceil(strip.height / count))
        count = math.ceil(strip.height / cut)
        for k in range(count):
            name = f"{stem}_{k + 1:03d}.jpg"
            piece = strip.crop((0, k * cut, W, min(strip.height, (k + 1) * cut)))
            if shrink < 1:
                piece = piece.resize(
                    (800, min(PIECE_H, max(1, round(piece.height * shrink)))),
                    Image.LANCZOS,
                )
            save_piece(piece, out / name)
            names.append(name)
        side = min(first.size)
        thumb = first.crop(
            ((first.width - side) // 2, 0, (first.width + side) // 2, side)
        )
        thumb.resize((1080, 1080), Image.LANCZOS).save(
            out / f"{stem}_thumb.jpg", quality=90
        )
        reader(out / f"{stem}.html", title, names)
        lines = sum(len(p["lines"]) for p in panels)
        print(f"{script.name}: {len(panels)} panels, {lines} bubbles, {strip.height} px tall -> "
              f"{len(names)} pieces of {W}x{PIECE_H} at most", flush=True)  # fmt: skip
    print(
        f"done in {time.time() - t0:.0f}s (font {pathlib.Path(font).stem})", flush=True
    )
