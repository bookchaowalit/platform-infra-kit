"""prod-ai design assets, free on the CPU (Pillow, OpenCV, cairosvg):

packaging     a tuck-end box: the dieline (cut and fold lines) at your size, your
              artwork on each side, print files and a 3D-looking preview
iconset       a logo into every app and website icon: favicon, Apple, Android, PWA, macOS
pattern       a seamless repeating pattern from motifs, or a photo made to tile
signage       shop signs at their real sizes: roll-up, banner, A-frame, window, table tent
grid          layout grids (columns, gutters, margins, baseline) and a type scale
contactsheet  numbered pages of pictures with their names, for a client to choose from
restorephoto  old photos: scratches and dust filled, faded colour and contrast brought back
"""

import os
import pathlib
import re
import sys
import tempfile
import time

from prod_ai import IMAGE
from prod_design import (
    DPI,
    Type,
    brand_kit,
    fit_into,
    hex_of,
    mm,
    open_rgba,
    save_pdf,
)

SVG_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}">\n'


def fail(msg):
    sys.exit(msg)


def pictures(src, least=1, skip=()):
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(src.iterdir())
    files = [
        f
        for f in files
        if f.suffix.lower() in IMAGE
        and not f.name.startswith((".", "_"))
        and not f.stem.endswith(skip)
    ]
    if len(files) < least:
        fail(f"push at least {least} picture(s)")
    return files


def env_num(key, default, lo, hi, kind=float):
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    try:
        v = kind(float(raw))
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo}-{hi}: {raw}")
    return v


# ---------- packaging ----------


def box_panels(w, d, h, glue=15.0):
    """Panels of a straight tuck-end box (mm), the flat sheet's origin at the top left.
    {name: (x, y, width, height)} and the sheet's size. Body row: glue, front, right side,
    back, left side; the top tuck closes on the front, the bottom tuck on the back."""
    tuck = min(15.0, d * 0.6)
    y0 = d + tuck  # room for the top lid and its tuck
    x = 0.0
    p = {}
    p["glue"] = (x, y0, glue, h)  # full height: its edge on the front is one fold
    x += glue
    for name, width in (("front", w), ("right", d), ("back", w), ("left", d)):
        p[name] = (x, y0, width, h)
        x += width
    fx, bx = p["front"][0], p["back"][0]
    p["top"] = (fx, y0 - d, w, d)
    p["top_tuck"] = (fx, y0 - d - tuck, w, tuck)
    p["bottom"] = (bx, y0 + h, w, d)
    p["bottom_tuck"] = (bx, y0 + h + d, w, tuck)
    dust = d * 0.75
    for side in ("right", "left"):
        sx = p[side][0]
        p[f"{side}_dust_top"] = (sx, y0 - dust, d, dust)
        p[f"{side}_dust_bottom"] = (sx, y0 + h, d, dust)
    return p, (x, y0 + h + d + tuck)


def dieline_svg(panels, size, bleed=3.0):
    """The dieline as SVG (mm): cut lines solid red, folds dashed blue, bleed dotted green."""
    W, H = size[0] + 2 * bleed, size[1] + 2 * bleed
    out = [SVG_HEAD.format(w=f"{W:.2f}", h=f"{H:.2f}")]
    out.append(
        f'<g transform="translate({bleed},{bleed})" fill="none" stroke-width="0.3">\n'
    )
    for x, y, w, h in panels.values():
        out.append(f'<rect x="{x - bleed:.2f}" y="{y - bleed:.2f}" width="{w + 2 * bleed:.2f}" height="{h + 2 * bleed:.2f}" '
                   'stroke="#2a9d3a" stroke-dasharray="0.6 1.2" stroke-width="0.15"/>\n')  # fmt: skip
    edges = {}
    for x, y, w, h in panels.values():
        for seg in (
            ((x, y), (x + w, y)),
            ((x + w, y), (x + w, y + h)),
            ((x, y + h), (x + w, y + h)),
            ((x, y), (x, y + h)),
        ):
            key = tuple(
                sorted(
                    (
                        tuple(round(v, 3) for v in seg[0]),
                        tuple(round(v, 3) for v in seg[1]),
                    )
                )
            )
            edges[key] = edges.get(key, 0) + 1
    for (a, b), count in edges.items():
        if count > 1:  # shared by two panels: a fold
            out.append(
                f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#1f5fd6" stroke-dasharray="3 2"/>\n'
            )
        else:
            out.append(
                f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#e02424"/>\n'
            )
    out.append("</g>\n</svg>\n")
    return "".join(out)


def packaging(src, out):
    """A straight tuck-end box at your size.

    SIZE=60x40x120   width x depth x height of the box in mm (the front is width x height)
    Artwork: push front.png, back.png, left.png, right.png, top.png and bottom.png (any of
    them; a missing side gets the brand colour and, on the front, the logo). Each fills its
    panel and the 3 mm bleed: make it a little larger than the panel.
    Output: box_dieline.svg and .pdf (cut red, fold blue dashed: give it to the box maker),
    box_flat.png (the artwork laid out flat, with the dieline), box_print.pdf (CMYK, for
    printing; the dieline is not printed) and box_mockup.jpg (front, side and top in 3D)."""
    import numpy as np
    from PIL import Image

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    raw = os.environ.get("SIZE", "60x40x120").strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(mm)?", raw)
    if not m:
        fail(f"SIZE must be width x depth x height in mm, like 60x40x120: {raw}")
    w, d, h = (float(m.group(i)) for i in (1, 2, 3))
    if not all(15 <= v <= 500 for v in (w, d, h)):
        fail("SIZE: each side 15-500 mm")
    t0 = time.time()
    panels, size = box_panels(w, d, h)
    svg = dieline_svg(panels, size)
    (out / "box_dieline.svg").write_text(svg, encoding="utf-8")
    import cairosvg

    cairosvg.svg2pdf(bytestring=svg.encode(), write_to=str(out / "box_dieline.pdf"))
    _name, accent, logo, _font = brand_kit(project)
    bleed = 3.0
    W, H = mm(size[0] + 2 * bleed), mm(size[1] + 2 * bleed)
    flat = Image.new("RGB", (W, H), (255, 255, 255))
    art = {}
    for side in ("front", "back", "left", "right", "top", "bottom"):
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            if (project / f"{side}{ext}").is_file():
                art[side] = open_rgba(project / f"{side}{ext}").convert("RGB")
                break

    def paint(pname, grow):
        x, y, pw, ph = panels[pname]
        g = bleed if grow else 0.0  # the sheet's (0, 0) is the bleed's corner
        box = (
            mm(x + bleed - g),
            mm(y + bleed - g),
            mm(x + bleed + pw + g),
            mm(y + bleed + ph + g),
        )
        bw, bh = box[2] - box[0], box[3] - box[1]
        if pname in art:
            pic = fit_into(art[pname], mm(pw + 2 * bleed), mm(ph + 2 * bleed))
            if not grow:  # the panel's own part of the same picture
                pic = pic.crop((mm(bleed), mm(bleed), mm(bleed) + bw, mm(bleed) + bh))
            flat.paste(pic, box[:2])
        else:
            flat.paste(
                Image.new(
                    "RGB", (bw, bh), accent if pname != "glue" else (255, 255, 255)
                ),
                box[:2],
            )

    for pname in panels:  # bleed past the outer edges
        paint(pname, True)
    for pname in panels:  # each panel's own area wins over a neighbour's bleed
        paint(pname, False)
    if "front" not in art and logo is not None:
        from prod_design import readable

        fx, fy, fw, fh = panels["front"]
        lg = readable(logo, accent)
        s = min(mm(fw * 0.6) / lg.width, mm(fh * 0.3) / lg.height)
        lg = lg.resize(
            (max(1, round(lg.width * s)), max(1, round(lg.height * s))), Image.LANCZOS
        )
        flat.paste(
            lg,
            (
                mm(fx + bleed + fw / 2) - lg.width // 2,
                mm(fy + bleed + fh / 2) - lg.height // 2,
            ),
            lg,
        )
    art_only = flat.copy()
    # the dieline drawn over a copy for checking
    from io import BytesIO

    lines = Image.open(
        BytesIO(
            cairosvg.svg2png(bytestring=svg.encode(), output_width=W, output_height=H)
        )
    ).convert("RGBA")
    flat.paste(lines, (0, 0), lines)
    flat.save(out / "box_flat.png", dpi=(DPI, DPI))
    # print file: the artwork, CMYK, cut size = the whole flat sheet (bleed already drawn)
    with tempfile.TemporaryDirectory() as tmp:
        import prod_print

        art_only.save(pathlib.Path(tmp) / "box.png", dpi=(DPI, DPI))
        env = {
            "SIZE": f"{size[0]:.1f}x{size[1]:.1f}mm",
            "ORIENT": "auto",
            "FIT": "cover",
            "BLEED": "3",
            "DPI": str(DPI),
            "MARKS": "1",
        }
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            (pathlib.Path(tmp) / "p").mkdir()
            prod_print.print_files(tmp, pathlib.Path(tmp) / "p")
            made = sorted((pathlib.Path(tmp) / "p").glob("*_print.pdf"))
            if made:
                made[0].replace(out / "box_print.pdf")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    # mockup: front, right side and top as a box seen from above and the right
    def face(pname):
        x, y, pw, ph = panels[pname]
        return np.asarray(
            art_only.crop(
                (mm(x + bleed), mm(y + bleed), mm(x + bleed + pw), mm(y + bleed + ph))
            ).convert("RGB")
        )

    import cv2

    scale = 900 / max(w + d, h + d)
    fw_, fh_, dd = w * scale, h * scale, d * scale
    ox, oy = 120, 120 + dd * 0.5
    canvas = np.full(
        (round(fh_ + dd * 0.5 + 260), round(fw_ + dd * 0.87 + 260), 3), 236, np.uint8
    )
    quads = {
        "front": [(ox, oy), (ox + fw_, oy), (ox + fw_, oy + fh_), (ox, oy + fh_)],
        "right": [
            (ox + fw_, oy),
            (ox + fw_ + dd * 0.87, oy - dd * 0.5),
            (ox + fw_ + dd * 0.87, oy + fh_ - dd * 0.5),
            (ox + fw_, oy + fh_),
        ],
        "top": [
            (ox + dd * 0.87, oy - dd * 0.5),
            (ox + fw_ + dd * 0.87, oy - dd * 0.5),
            (ox + fw_, oy),
            (ox, oy),
        ],
    }
    shading = {"front": 1.0, "right": 0.78, "top": 1.08}
    for pname, q in quads.items():
        tex = face(pname)
        th_, tw_ = tex.shape[:2]
        src_q = np.float32([(0, 0), (tw_, 0), (tw_, th_), (0, th_)])
        mtx = cv2.getPerspectiveTransform(src_q, np.float32(q))
        warped = cv2.warpPerspective(tex, mtx, (canvas.shape[1], canvas.shape[0]))
        mask = cv2.warpPerspective(
            np.full((th_, tw_), 255, np.uint8), mtx, (canvas.shape[1], canvas.shape[0])
        )
        lit = np.clip(warped.astype(np.float32) * shading[pname], 0, 255).astype(
            np.uint8
        )
        canvas[mask > 127] = lit[mask > 127]
    Image.fromarray(canvas).save(out / "box_mockup.jpg", quality=90)
    have = ", ".join(sorted(art)) or "none (brand colour and logo)"
    print(f"packaging: {w:g}x{d:g}x{h:g} mm box, flat sheet {size[0]:.0f}x{size[1]:.0f} mm, artwork: {have} -> "
          f"box_dieline.pdf, box_print.pdf, box_mockup.jpg in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- iconset ----------

ICON_SIZES = {
    "favicon": (16, 32, 48),
    "apple-touch-icon": (180,),
    "android": (192, 512),
    "ios": (20, 29, 40, 58, 60, 76, 80, 87, 120, 152, 167, 180, 1024),
    "macos": (16, 32, 64, 128, 256, 512, 1024),
    "windows": (70, 150, 310),
}


def square_icon(logo, size, bg, pad):
    """The logo centred on a square of `bg` (None: transparent) with `pad` (share) around it."""
    from PIL import Image

    canvas = Image.new("RGBA", (size, size), (*bg, 255) if bg else (0, 0, 0, 0))
    inner = max(1, round(size * (1 - 2 * pad)))
    s = min(inner / logo.width, inner / logo.height)
    lg = logo.resize(
        (max(1, round(logo.width * s)), max(1, round(logo.height * s))), Image.LANCZOS
    )
    canvas.alpha_composite(
        lg, ((size - lg.width) // 2, (size - lg.height) // 2)
    )  # alpha kept as it is
    return canvas


def iconset(src, out):
    """Every app and website icon from one logo (a pushed logo.png or the brand kit's).

    BG=#hex|none   the square behind the logo (default: white; none keeps it transparent,
                   except where a platform asks for a solid icon: Apple and iOS)
    PAD=0.12       space around the logo, as a share of the icon (0-0.3)
    Android's adaptive and maskable icons keep the logo inside the middle 66%.
    Output: icons/ with favicon.ico (16, 32, 48), favicon-32.png, apple-touch-icon.png,
    android-192.png and -512.png, maskable-512.png, ios/ (every iPhone and iPad size and
    1024 for the App Store), macos/ and icon.icns, windows/ tiles, site.webmanifest and
    head.html (the lines for a web page's <head>), and icons_sheet.jpg."""
    import json

    from PIL import Image

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    project = src if src.is_dir() else src.parent
    _name, _accent, logo, _font = brand_kit(project, guess=True)
    if (project / "icon.png").is_file():
        logo = open_rgba(project / "icon.png")
    if logo is None:
        fail(
            "iconset: push logo.png (best square, at least 1024 px) or set up a brand kit"
        )
    bbox = logo.getchannel("A").getbbox()
    if bbox:
        logo = logo.crop(bbox)
    raw = os.environ.get("BG", "#FFFFFF").strip()
    if raw.lower() == "none":
        bg = None
    elif re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        bg = tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
    else:
        fail(f"BG must be #RRGGBB or none: {raw}")
    pad = env_num("PAD", 0.12, 0.0, 0.3)
    if max(logo.size) < 512:
        print(
            f"note: the logo is only {max(logo.size)} px; large icons will look soft (1024 px is best)",
            flush=True,
        )
    t0 = time.time()
    icons = out / "icons"
    for sub in ("ios", "macos", "windows"):
        (icons / sub).mkdir(parents=True, exist_ok=True)
    solid = bg or (255, 255, 255)
    fav = [square_icon(logo, s, bg, pad * 0.5) for s in ICON_SIZES["favicon"]]
    fav[-1].save(icons / "favicon.ico", sizes=[(s, s) for s in ICON_SIZES["favicon"]])
    fav[1].save(icons / "favicon-32.png")
    square_icon(logo, 180, solid, pad).convert("RGB").save(
        icons / "apple-touch-icon.png"
    )
    for s in ICON_SIZES["android"]:
        square_icon(logo, s, bg, pad).save(icons / f"android-{s}.png")
    square_icon(logo, 512, solid, 0.22 + pad * 0.5).save(
        icons / "maskable-512.png"
    )  # inside the safe circle
    for s in ICON_SIZES["ios"]:
        square_icon(logo, s, solid, pad).convert("RGB").save(
            icons / "ios" / f"ios-{s}.png"
        )
    mac = [square_icon(logo, s, bg, pad) for s in ICON_SIZES["macos"]]
    for s, im in zip(ICON_SIZES["macos"], mac):
        im.save(icons / "macos" / f"macos-{s}.png")
    mac[-1].save(icons / "icon.icns")
    for s in ICON_SIZES["windows"]:
        square_icon(logo, s, bg, pad).save(icons / "windows" / f"tile-{s}.png")
    colour = hex_of(solid)
    manifest = {
        "name": os.environ.get("BRAND_NAME", _name),
        "icons": [{"src": "android-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "android-512.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
        "theme_color": colour, "background_color": colour, "display": "standalone",
    }  # fmt: skip
    (icons / "site.webmanifest").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (icons / "head.html").write_text(
        '<link rel="icon" href="/favicon.ico" sizes="any">\n<link rel="icon" type="image/png" href="/favicon-32.png">\n'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n<link rel="manifest" href="/site.webmanifest">\n'
        f'<meta name="theme-color" content="{colour}">\n', encoding="utf-8")  # fmt: skip
    shown = [
        square_icon(logo, 256, bg, pad),
        square_icon(logo, 256, solid, pad),
        square_icon(logo, 256, solid, 0.22 + pad * 0.5),
    ]
    canvas = Image.new("RGB", (256 * 3 + 80, 296), (210, 210, 214))
    for i, im in enumerate(shown):
        canvas.paste(im, (20 + i * 276, 20), im)
    canvas.save(out / "icons_sheet.jpg", quality=90)
    count = sum(1 for _ in icons.rglob("*.png")) + 2
    print(f"iconset: {count} icons -> icons/ (favicon.ico, Apple, Android, iOS, macOS, Windows, site.webmanifest) "
          f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- pattern ----------


def make_seamless(img, band=0.15):
    """A photo texture made to tile: a band at each edge is crossfaded with the part just past
    the opposite edge, and that part cut off, so the last column runs straight into the first
    (the tile comes out `band` smaller each way)."""
    import numpy as np
    from PIL import Image

    a = np.asarray(img.convert("RGB")).astype(np.float32)
    for axis in (1, 0):
        n = a.shape[axis]
        b = max(2, int(n * band))
        ramp = np.linspace(0.0, 1.0, b, dtype=np.float32)
        ramp = ramp[None, :, None] if axis == 1 else ramp[:, None, None]
        head = a[:, :b] if axis == 1 else a[:b]
        tail = a[:, n - b :] if axis == 1 else a[n - b :]
        mixed = head * ramp + tail * (1 - ramp)
        a = (
            np.concatenate([mixed, a[:, b : n - b]], axis=1)
            if axis == 1
            else np.concatenate([mixed, a[b : n - b]], axis=0)
        )
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def pattern(src, out):
    """A seamless repeating pattern from the project's motifs (PNG with transparency is best).

    LAYOUT=halfdrop  grid, halfdrop (every other column moved half down), brick (every other
                     row moved half across), mirror (flipped to make a symmetric tile),
                     scatter (random places, turns and sizes)
    TILE=1200     the tile's side in pixels (200-4000); SCALE=0.35 the motif's size in the tile
    BG=#hex       background (default: a light tint of the brand colour); SEED=1 for scatter
    PHOTO=1       instead: each picture made into a seamless texture as it is
    Output: pattern_tile.png (repeats with no seam), pattern_preview.jpg (3 x 3 tiles) and
    pattern_A3.png (an A3 sheet at 300 dpi for print or fabric)."""
    import numpy as np
    from PIL import Image

    out = pathlib.Path(out)
    files = pictures(src)
    layout = os.environ.get("LAYOUT", "halfdrop").strip().lower() or "halfdrop"
    if layout not in ("grid", "halfdrop", "brick", "mirror", "scatter"):
        fail(f"LAYOUT must be grid, halfdrop, brick, mirror or scatter: {layout}")
    T = int(env_num("TILE", 1200, 200, 4000))
    scale = env_num("SCALE", 0.35, 0.05, 1.0)
    rng = np.random.default_rng(int(env_num("SEED", 1, 0, 1e6)))
    _n, accent, _logo, _f = brand_kit()
    raw = os.environ.get("BG", "").strip()
    bg = (
        tuple(int(raw[i : i + 2], 16) for i in (1, 3, 5))
        if re.fullmatch(r"#[0-9A-Fa-f]{6}", raw)
        else tuple(round(v + (255 - v) * 0.85) for v in accent)
    )
    t0 = time.time()
    if os.environ.get("PHOTO") == "1":
        for f in files:
            tile = make_seamless(open_rgba(f))
            tile.save(out / f"{f.stem}_tile.png")
            prev = Image.new("RGB", (tile.width * 3, tile.height * 3))
            for i in range(3):
                for j in range(3):
                    prev.paste(tile, (i * tile.width, j * tile.height))
            prev.resize(
                (
                    min(2400, prev.width),
                    round(min(2400, prev.width) * prev.height / prev.width),
                )
            ).save(out / f"{f.stem}_preview.jpg", quality=88)
        print(
            f"pattern: {len(files)} photo(s) made seamless -> <name>_tile.png, <name>_preview.jpg in {time.time() - t0:.0f}s",
            flush=True,
        )
        return
    motifs = [open_rgba(f) for f in files]
    tile = Image.new("RGBA", (T, T), (*bg, 255))

    def put(m, cx, cy, size, angle=0.0):
        s = size / max(m.width, m.height)
        im = m.resize(
            (max(1, round(m.width * s)), max(1, round(m.height * s))), Image.LANCZOS
        )
        if angle:
            im = im.rotate(angle, expand=True, resample=Image.BICUBIC)
        for dx in (-T, 0, T):  # wrap around the edges: the tile repeats with no seam
            for dy in (-T, 0, T):
                x, y = round(cx + dx - im.width / 2), round(cy + dy - im.height / 2)
                if -im.width < x < T and -im.height < y < T:
                    layer = Image.new("RGBA", (T, T), (0, 0, 0, 0))
                    layer.paste(
                        im, (x, y)
                    )  # copied as it is: its own transparency kept once
                    tile.alpha_composite(layer)

    size = T * scale
    if layout == "scatter":
        count = max(4, round(1.6 / (scale * scale)))
        for k in range(count):
            put(
                motifs[k % len(motifs)],
                rng.uniform(0, T),
                rng.uniform(0, T),
                size * rng.uniform(0.7, 1.15),
                rng.uniform(-40, 40),
            )
    elif layout == "mirror":
        half = Image.new("RGBA", (T // 2, T // 2), (*bg, 255))
        m = motifs[0]
        s = (T // 2) * 0.8 / max(m.width, m.height)
        im = m.resize(
            (max(1, round(m.width * s)), max(1, round(m.height * s))), Image.LANCZOS
        )
        half.alpha_composite(im, ((T // 2 - im.width) // 2, (T // 2 - im.height) // 2))
        from PIL import ImageOps

        top = Image.new("RGBA", (T, T // 2))
        top.paste(half, (0, 0))
        top.paste(ImageOps.mirror(half), (T // 2, 0))
        tile.paste(top, (0, 0))
        tile.paste(ImageOps.flip(top), (0, T // 2))
    else:
        n = max(2, round(1 / scale / 1.4))
        n += n % 2  # an even count: the half step lines up again where the tile repeats
        step = T / n
        k = 0
        for i in range(n):
            for j in range(n):
                cx, cy = (i + 0.5) * step, (j + 0.5) * step
                if layout == "halfdrop" and i % 2:
                    cy += step / 2
                if layout == "brick" and j % 2:
                    cx += step / 2
                put(motifs[k % len(motifs)], cx, cy, min(size, step * 0.85))
                k += 1
    tile = tile.convert("RGB")
    tile.save(out / "pattern_tile.png")
    prev = Image.new("RGB", (T * 3, T * 3))
    for i in range(3):
        for j in range(3):
            prev.paste(tile, (i * T, j * T))
    prev.resize((1800, 1800)).save(out / "pattern_preview.jpg", quality=88)
    A3w, A3h = mm(297), mm(420)
    sheet_ = Image.new("RGB", (A3w, A3h))
    for x in range(0, A3w, T):
        for y in range(0, A3h, T):
            sheet_.paste(tile, (x, y))
    sheet_.save(out / "pattern_A3.png", dpi=(DPI, DPI))
    print(f"pattern: {layout}, {len(motifs)} motif(s), {T} px tile -> pattern_tile.png, pattern_preview.jpg, pattern_A3.png "
          f"in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- signage ----------

SIGNS = {  # name: (width mm, height mm, dpi): large prints are seen from far, so fewer dpi
    "rollup": (850, 2000, 100),
    "xstand": (600, 1600, 100),
    "banner": (3000, 1000, 60),
    "aframe": (594, 841, 150),
    "poster": (420, 594, 200),
    "window": (600, 900, 150),
    "tabletent": (
        100,
        150,
        300,
    ),  # one face; the sheet is two faces, 100x300 mm, folded
    "shelf": (100, 70, 300),
}


def signage(src, out):
    """Shop signs at their real sizes, laid out by prod ai layout with your text and pictures,
    then made into print files at the size and resolution a sign printer wants.

    SIGN=rollup   one or more, comma-separated: rollup (85x200 cm), xstand (60x160),
                  banner (300x100, vinyl), aframe (A1), poster (A2), window (60x90),
                  tabletent (10x15 cm a side, printed 10x30 and folded), shelf (10x7 cm, shelf talker)
    TITLE, SUB, PRICE, CTA, INFO, STYLE: as prod ai layout
    Output per sign: <name>_<sign>.jpg (the design) and print/<name>_<sign>_print.pdf (CMYK,
    3 mm bleed, crop marks), and signage.txt (sizes and dpi)."""
    import prod_layout
    import prod_print

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    names = [
        s.strip().lower()
        for s in (os.environ.get("SIGN", "") or "rollup").split(",")
        if s.strip()
    ]
    for s in names:
        if s not in SIGNS:
            fail(f"SIGN must be one or more of {', '.join(SIGNS)}: {s}")
    t0 = time.time()
    rows = ["sign\tsize\tdpi\tpixels"]
    for sign in names:
        wmm, hmm, dpi = SIGNS[sign]
        wpx, hpx = mm(wmm, dpi), mm(hmm, dpi)
        with tempfile.TemporaryDirectory() as tmp:
            env = {"SIZE": f"{wpx}x{hpx}"}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                prod_layout.layout(src, tmp)
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            made = sorted(
                p
                for p in pathlib.Path(tmp).glob(f"*_{wpx}x{hpx}.*")
                if p.suffix in (".jpg", ".png")
            )
            if not made:
                fail(f"signage: layout made no {sign}")
            pdir = pathlib.Path(tmp) / "p"
            pdir.mkdir()
            for p in made:
                stem = p.stem.rsplit("_", 1)[0] + f"_{sign}"
                dest = out / f"{stem}.jpg"
                from PIL import Image

                with Image.open(p) as im:
                    face = im.convert("RGB")
                if sign == "tabletent":  # both sides read the same once folded
                    two = Image.new("RGB", (face.width, face.height * 2))
                    two.paste(face.rotate(180), (0, 0))
                    two.paste(face, (0, face.height))
                    face = two
                face.save(dest, quality=92, dpi=(dpi, dpi))
                face.save(pdir / f"{stem}.png", dpi=(dpi, dpi))
            env = {
                "SIZE": f"{wmm}x{hmm * (2 if sign == 'tabletent' else 1)}mm",
                "ORIENT": "auto",
                "FIT": "mirror",
                "BLEED": "3",
                "DPI": str(max(150, dpi)),
                "ONLY": "",  # the designs made above, whatever ONLY picked
            }
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                (out / "print").mkdir(exist_ok=True)
                prod_print.print_files(pdir, out / "print")
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
        sheet_h = hmm * (2 if sign == "tabletent" else 1)
        folded = ", folded in two" if sign == "tabletent" else ""
        rows.append(
            f"{sign}\t{wmm / 10:g}x{sheet_h / 10:g} cm{folded}\t{dpi}\t{wpx}x{hpx}"
        )
    (out / "signage.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(
        f"signage: {', '.join(names)} -> <name>_<sign>.jpg, print/ in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- grid and type scale ----------

GRIDS = {  # name: (width, height, columns, margin, gutter) in px
    "post": (1080, 1350, 6, 64, 24),
    "story": (1080, 1920, 4, 72, 24),
    "square": (1080, 1080, 6, 64, 24),
    "wide": (1920, 1080, 12, 96, 24),
    "web": (1440, 1024, 12, 80, 24),
    "mobile": (390, 844, 4, 16, 16),
    "a4": (2480, 3508, 12, 236, 59),
}
SCALES = {
    "minor-third": 1.2,
    "major-third": 1.25,
    "perfect-fourth": 1.333,
    "golden": 1.618,
}


def type_scale(base, ratio, steps=6):
    return [round(base * ratio**i) for i in range(-1, steps)]


def grid(src, out):
    """Layout grids for designing (columns, gutters, margins, a baseline) and a type scale.

    GRID=post,story,web   any of post, story, square, wide, web, mobile, a4
    BASE=16 SCALE=major-third   the type scale: body size in px and the step (minor-third,
                   major-third, perfect-fourth, golden)
    Output: grid_<name>.png (transparent, to lay over a design), grid_<name>.svg, grids.txt
    (sizes in pixels), typescale.png (each size in the brand font, Thai and Latin) and
    typescale.css (the sizes as CSS variables)."""
    from PIL import Image, ImageDraw

    out = pathlib.Path(out)
    names = [
        s.strip().lower()
        for s in (os.environ.get("GRID", "") or "post,story,web").split(",")
        if s.strip()
    ]
    for n in names:
        if n not in GRIDS:
            fail(f"GRID must be one or more of {', '.join(GRIDS)}: {n}")
    base = env_num("BASE", 16, 8, 64)
    sc = os.environ.get("SCALE", "major-third").strip().lower() or "major-third"
    if sc not in SCALES:
        fail(f"SCALE must be one of {', '.join(SCALES)}: {sc}")
    t0 = time.time()
    rows = ["grid\tsize\tcolumns\tcolumn\tgutter\tmargin\tbaseline"]
    for n in names:
        W, H, cols, margin, gutter = GRIDS[n]
        col = (W - 2 * margin - (cols - 1) * gutter) / cols
        baseline = 8 if W < 2000 else 24
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">\n'
        ]
        for i in range(cols):
            x = margin + i * (col + gutter)
            d.rectangle(
                (round(x), margin, round(x + col), H - margin), fill=(255, 40, 90, 46)
            )
            svg.append(
                f'<rect x="{x:.1f}" y="{margin}" width="{col:.1f}" height="{H - 2 * margin}" fill="#ff285a" fill-opacity="0.18"/>\n'
            )
        for y in range(margin, H - margin, baseline):
            d.line((margin, y, W - margin, y), fill=(0, 170, 255, 70))
            svg.append(
                f'<line x1="{margin}" y1="{y}" x2="{W - margin}" y2="{y}" stroke="#00aaff" stroke-opacity="0.3" stroke-width="1"/>\n'
            )
        d.rectangle(
            (margin, margin, W - margin, H - margin),
            outline=(255, 40, 90, 160),
            width=2,
        )
        svg.append(
            f'<rect x="{margin}" y="{margin}" width="{W - 2 * margin}" height="{H - 2 * margin}" fill="none" stroke="#ff285a"/>\n</svg>\n'
        )
        im.save(out / f"grid_{n}.png")
        (out / f"grid_{n}.svg").write_text("".join(svg), encoding="utf-8")
        rows.append(f"{n}\t{W}x{H}\t{cols}\t{col:.1f}\t{gutter}\t{margin}\t{baseline}")
    (out / "grids.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    sizes = type_scale(base, SCALES[sc], 7)  # small, body, h6 ... h1
    T = Type()
    labels = ["small", "body", "h6", "h5", "h4", "h3", "h2", "h1"][: len(sizes)]
    H = sum(round(s * 1.6) for s in sizes) + 120
    im = Image.new("RGB", (1600, H), (250, 249, 246))
    d = ImageDraw.Draw(im)
    y = 40
    for label, s in zip(labels, sizes):
        T.block(d, 40, y + s * 0.3, f"{label} {s}px", 18, 200, (200, 60, 90))
        y = (
            T.block(
                d,
                260,
                y,
                "ภาษาไทยอ่านง่าย Readable text 123",
                s,
                1300,
                (30, 30, 34),
                bold=s >= base * 1.5,
            )
            + 8
        )
    im.save(out / "typescale.png")
    css = (
        ":root {\n"
        + "".join(
            f"  --text-{l}: {s / 16:.3f}rem; /* {s}px */\n"
            for l, s in zip(labels, sizes)
        )
        + "}\n"
    )
    (out / "typescale.css").write_text(css, encoding="utf-8")
    print(f"grid: {', '.join(names)}; type scale {sc} from {base:g}px: {', '.join(map(str, sizes))} -> grid_*.png, "
          f"typescale.png in {time.time() - t0:.0f}s", flush=True)  # fmt: skip


# ---------- contactsheet ----------


def shown_name(f):
    """The name a picture was pushed under (a factory step links it under a safe name)."""
    return f.resolve().name if f.is_symlink() else f.name


def contactsheet(src, out):
    """Numbered pages of the project's pictures with their file names, for a client to choose.

    COLS=4         pictures across (2-8); ROWS=5 down (A4 pages)
    TITLE='..'     a heading on each page (default: the project's name)
    Output: contactsheet.pdf (A4, every page), contactsheet_01.jpg ... and contactsheet.txt
    (number and file name, for the client to answer with numbers)."""
    from PIL import Image, ImageDraw

    out = pathlib.Path(out)
    src = pathlib.Path(src)
    files = pictures(src)
    cols = int(env_num("COLS", 4, 2, 8))
    rows = int(env_num("ROWS", 5, 1, 10))
    title = os.environ.get("TITLE", "").strip() or (
        src.name if src.is_dir() else src.parent.name
    )
    W, H = mm(210, 200), mm(297, 200)
    T = Type()
    m = mm(10, 200)
    cw = (W - 2 * m - (cols - 1) * mm(3, 200)) / cols
    ch = (H - 2 * m - mm(12, 200) - (rows - 1) * mm(3, 200)) / rows
    t0 = time.time()
    pages = []
    per = cols * rows
    for start in range(0, len(files), per):
        im = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(im)
        T.block(
            d,
            m,
            m,
            f"{title}   {start + 1}-{min(start + per, len(files))} / {len(files)}",
            mm(4, 200),
            W - 2 * m,
            (40, 40, 44),
            bold=True,
        )
        for j, f in enumerate(files[start : start + per]):
            r, c = divmod(j, cols)
            x = round(m + c * (cw + mm(3, 200)))
            y = round(m + mm(12, 200) + r * (ch + mm(3, 200)))
            ph = round(ch - mm(6, 200))
            art = open_rgba(f)  # a cut-out lies on the page's white, not on black
            flat = Image.new("RGB", art.size, (255, 255, 255))
            flat.paste(art, mask=art.getchannel("A"))
            pic = fit_into(flat, round(cw), ph, cover=False)
            im.paste(
                pic, (x + (round(cw) - pic.width) // 2, y + (ph - pic.height) // 2)
            )
            n = start + j + 1
            T.block(
                d,
                x,
                y + ph + mm(1, 200),
                f"{n}  {shown_name(f)}",
                mm(2.4, 200),
                cw,
                (70, 70, 76),
                most=1,
            )
        pages.append(im)
    for i, p in enumerate(pages, 1):
        p.save(out / f"contactsheet_{i:02d}.jpg", quality=88)
    save_pdf(pages, out / "contactsheet.pdf", dpi=200)
    (out / "contactsheet.txt").write_text(
        "".join(f"{i}\t{shown_name(f)}\n" for i, f in enumerate(files, 1)),
        encoding="utf-8",
    )
    print(
        f"contactsheet: {len(files)} pictures on {len(pages)} page(s) -> contactsheet.pdf in {time.time() - t0:.0f}s",
        flush=True,
    )


# ---------- restorephoto ----------


def scratches(cv2, np, gray, strength):
    """A mask of thin bright or dark lines and dust specks that are not part of the picture."""
    k = max(3, round(min(gray.shape) / 300) * 2 + 1)
    tophat = cv2.morphologyEx(
        gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    )
    blackhat = cv2.morphologyEx(
        gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    )
    level = max(tophat.max(), blackhat.max(), 1)
    thresh = (1.1 - strength) * 0.5 * level
    mask = ((tophat > thresh) | (blackhat > thresh)).astype(np.uint8) * 255
    # keep thin things (lines, specks), not real edges: drop wide blobs
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    keep = np.zeros_like(mask)
    for i in range(1, n):
        _x, _y, w, h, area = stats[i]
        long_side, short_side = max(w, h), max(1, min(w, h))
        if area <= k * k * 2 or (long_side / short_side > 6 and area / (w * h) < 0.5):
            keep[labels == i] = 255
    return cv2.dilate(keep, np.ones((3, 3), np.uint8))


def restorephoto(src, out):
    """Old photos cleaned: scratches, cracks and dust filled from around them, faded colour
    and contrast brought back, a yellow or red cast taken off, light noise taken away.

    STRENGTH=0.6   how eagerly scratches and dust are found (0.1-1; higher finds fainter ones)
    COLOR=1        bring faded colour back (0: leave colour; a black and white photo stays so)
    FACE=0         1: also sharpen faces with prod ai face (on the GPU)
    Output: <name>_restored.jpg, <name>_mask.png (what was filled) and <name>_compare.jpg.
    Bigger: prod ai upscale; a torn corner or a hole: prod ai edit MASK=."""
    import cv2
    import numpy as np

    from prod_photo import auto_levels, gray_world

    out = pathlib.Path(out)
    files = pictures(src, skip=("_restored", "_mask", "_compare"))
    strength = env_num("STRENGTH", 0.6, 0.1, 1.0)
    colour = os.environ.get("COLOR", "1") != "0"
    t0 = time.time()
    for f in files:
        img = cv2.imread(str(f), cv2.IMREAD_COLOR)
        if img is None:
            print(f"{f.name}: cannot be read, skipped", flush=True)
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        mask = scratches(cv2, np, gray, strength)
        filled = cv2.inpaint(img, mask, 5, cv2.INPAINT_TELEA)
        spread = img.max(axis=2).astype(int) - img.min(axis=2).astype(int)
        # black and white: nearly every pixel has three equal channels (a little colour, as on a
        # hand-tinted photo, counts as colour)
        mono = float(np.percentile(spread, 99)) < 12
        res = cv2.fastNlMeansDenoisingColored(filled, None, 4, 4, 7, 21)
        if colour and not mono:
            res = gray_world(res, 0.8)
        res = auto_levels(res, 0.8)
        if mono:
            res = cv2.cvtColor(
                cv2.cvtColor(res, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR
            )
        cv2.imwrite(
            str(out / f"{f.stem}_restored.jpg"), res, [cv2.IMWRITE_JPEG_QUALITY, 93]
        )
        cv2.imwrite(str(out / f"{f.stem}_mask.png"), mask)
        h = 900
        a = cv2.resize(img, (round(img.shape[1] * h / img.shape[0]), h))
        b = cv2.resize(res, (a.shape[1], h))
        cv2.imwrite(
            str(out / f"{f.stem}_compare.jpg"),
            np.hstack([a, b]),
            [cv2.IMWRITE_JPEG_QUALITY, 88],
        )
        share = (mask > 0).mean() * 100
        print(
            f"{f.name}: {share:.1f}% filled{' (black and white)' if mono else ''} -> {f.stem}_restored.jpg",
            flush=True,
        )
    if os.environ.get("FACE") == "1":
        import prod_face

        with tempfile.TemporaryDirectory() as tmp:
            for p in out.glob("*_restored.jpg"):
                (pathlib.Path(tmp) / p.name).write_bytes(p.read_bytes())
            prod_face.face(tmp, out)
    print(f"done in {time.time() - t0:.0f}s", flush=True)
