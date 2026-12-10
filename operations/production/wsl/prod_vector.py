"""prod-ai vector: pictures made into vector files (SVG, PDF, EPS) that scale to
any size without blur (offline, no GPU).

  prod-ai vector <project-folder> <out>

For logos, drawings, line art, icons and lettering: each picture is cleaned
into a few flat colours (the brand colours are taken from the picture
itself), then traced into smooth curves by VTracer (MIT or Apache 2.0). A
plain white background is taken away, so the shapes stand alone. Small
pictures are enlarged before tracing, for smoother curves. Photos can be
traced too, but come out as a poster of flat colours.

Settings (prod vector <project> KEY=VALUE):
  MODE=auto       color, bw (one ink colour: line art, scans, stamps) or auto
                  (bw when the picture is black on white)
  COLORS=auto     how many flat colours (2-24); auto picks the fewest that
                  still look like the picture
  BG=auto         drop (the background colour round the edges goes), all
                  (every patch of that colour goes, letter holes too), keep,
                  or auto (drop when the background is white or near it)
  DETAIL=normal   fine (keeps small dots and sharp corners), normal or
                  smooth (rounder curves, small specks gone)
  INK=#000000     bw: the colour of the lines
  ONLY='<glob>'   only matching picture names

Output per picture: <name>.svg (web, Figma, Illustrator, Canva), <name>.pdf
and <name>.eps (print shops, cutting plotters), <name>_check.png (the
picture | the vector, to compare), and vector.txt: the colours (hex), the
number of shapes, how closely the vector matches the picture, and warnings
(a photo, a very small picture).
"""

import fnmatch
import os
import pathlib
import re
import sys
import tempfile

import numpy as np

from prod_ai import IMAGE

MAX_PICTURES = 30
TRACE_SIDE = 2400  # long side the picture is traced at
DETAILS = {  # filter_speckle (at 1x), corner_threshold, length_threshold, splice_threshold
    "fine": (2, 45, 3.5, 45),
    "normal": (4, 60, 4.0, 45),
    "smooth": (10, 90, 6.0, 60),
}


def fail(msg):
    sys.exit(f"vector: {msg}")


def env_choice(key, default, allowed):
    v = os.environ.get(key, "").strip().lower() or default
    if v not in allowed:
        fail(f"{key} must be {', '.join(allowed)}: {v}")
    return v


def env_colour(key, default):
    raw = os.environ.get(key, "").strip().lstrip("#") or default
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        fail(f"{key} must be #RRGGBB: {raw}")
    return "#" + raw.upper()


def natural(p):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def hexc(rgb):
    return "#{:02X}{:02X}{:02X}".format(*(int(v) for v in rgb))


# ---------- colours ----------


def lab(rgb_u8):
    import cv2

    return cv2.cvtColor(rgb_u8.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(
        -1, 3
    ).astype(np.float32) * np.float32([100 / 255, 1, 1]) - np.float32([0, 128, 128])


def kmeans(samples, k):
    import cv2

    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2)
    cv2.setRNGSeed(7)
    _, labels, centres = cv2.kmeans(samples, k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    dist = np.linalg.norm(samples - centres[labels.ravel()], axis=1)
    return centres, dist


def flatness(lab_img, scale):
    """True where the colour is even over a few pixels: inside shapes, not on
    the soft edges between them."""
    import cv2

    side = max(5, 2 * round(scale) + 1)  # an enlarged picture has wider soft edges
    k = np.ones((side, side), np.uint8)
    spread = np.zeros(lab_img.shape[:2], np.float32)
    for c in range(3):
        ch = np.ascontiguousarray(lab_img[..., c])
        spread = np.maximum(spread, cv2.dilate(ch, k) - cv2.erode(ch, k))
    return spread < 8


def pick_colours(lab_px, flat, wanted):
    """The fewest flat colours that still look like the picture: on average
    under about 3.5 Lab units off (hard to see), and no even patch, such as
    small text in its own colour, more than 12 off; or COLORS."""
    rng = np.random.default_rng(7)
    idx = rng.choice(len(lab_px), min(len(lab_px), 80_000), replace=False)
    sample, sample_flat = lab_px[idx], flat[idx]
    distinct = len(np.unique(sample.round(), axis=0))
    if wanted:
        centres, dist = kmeans(sample, min(wanted, distinct))
        return centres, dist.mean(), False
    best = None
    for k in range(2, 25):
        if k > distinct:
            break
        centres, dist = kmeans(sample, k)
        best = (centres, dist.mean())
        off = ((dist > 12) & sample_flat).mean()
        if dist.mean() < 3.5 and off < 0.0005:
            return drop_blends(centres, sample, sample_flat), dist.mean(), False
    return best[0], best[1], best[1] > 6.0  # still far off with 24: a photo


def drop_blends(centres, sample, sample_flat):
    """A colour found almost only on the soft edges between two others is a
    blend, not a colour of the design: fold it into its neighbours, or the
    shapes get ragged rims."""
    while len(centres) > 2:
        lab_ids = assign(sample, centres)
        shares = [
            (sample_flat[lab_ids == c].mean() if (lab_ids == c).any() else 0.0)
            for c in range(len(centres))
        ]
        worst = int(np.argmin(shares))
        if shares[worst] >= 0.3:
            break
        centres = np.delete(centres, worst, axis=0)
    return centres


def assign(lab_px, centres):
    out = np.empty(len(lab_px), np.int32)
    for i in range(0, len(lab_px), 400_000):
        d = ((lab_px[i : i + 400_000, None, :] - centres[None]) ** 2).sum(-1)
        out[i : i + 400_000] = d.argmin(1)
    return out


# ---------- one picture ----------


def load(path):
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(path))
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (
        img.mode == "P" and "transparency" in img.info
    )
    return img.convert("RGBA"), has_alpha


def prepare(img):
    """Enlarged (or reduced) so the long side is about TRACE_SIDE, then the
    noise of JPEG and scans smoothed without softening edges."""
    import cv2
    from PIL import Image

    w, h = img.size
    scale = min(4.0, TRACE_SIDE / max(w, h))
    if abs(scale - 1) > 0.05:
        img = img.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
    else:
        scale = 1.0
    rgba = np.asarray(img).copy()
    rgba[..., :3] = cv2.bilateralFilter(rgba[..., :3], 7, 30, 5)
    return rgba, scale


def background(labels, alpha, centres, mode):
    """The background cluster and the mask of what goes."""
    import cv2

    h, w = labels.shape
    border = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    border_a = np.concatenate([alpha[0], alpha[-1], alpha[:, 0], alpha[:, -1]])
    border = border[border_a > 127]
    if mode == "keep" or len(border) < 0.5 * 2 * (h + w):
        return None, None
    ids, counts = np.unique(border, return_counts=True)
    b = ids[counts.argmax()]
    if counts.max() < 0.85 * len(border):
        return None, None
    light = centres[b][0] > 88 and np.hypot(*centres[b][1:]) < 10
    if mode == "auto" and not light:
        return None, None
    same = (labels == b).astype(np.uint8)
    if mode == "all":
        return b, same.astype(bool)
    _, comp = cv2.connectedComponents(same, connectivity=4)
    edge = np.unique(np.concatenate([comp[0], comp[-1], comp[:, 0], comp[:, -1]]))
    return b, np.isin(comp, edge[edge > 0])


def trace(rgba, cfg):
    import vtracer

    h, w = rgba.shape[:2]
    return vtracer.Config(**cfg).convert_pixels(rgba.tobytes(), w, h)


def resize_svg(svg, w, h, tw, th):
    """Traced at tw x th; the file says w x h so it opens at the picture's size."""
    return re.sub(
        r'<svg version="1.1" xmlns="http://www.w3.org/2000/svg" width="\d+" height="\d+">',
        f'<svg version="1.1" xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {tw} {th}">',
        svg,
        count=1,
    )


def export(svg_path, pdf, eps, png, width):
    """PDF, EPS and a PNG to check against, drawn by CairoSVG (no desktop
    needed, so it is as quick in a queued job as by hand)."""
    import cairosvg

    try:
        cairosvg.svg2pdf(url=str(svg_path), write_to=str(pdf))
        cairosvg.svg2eps(url=str(svg_path), write_to=str(eps))
        cairosvg.svg2png(url=str(svg_path), write_to=str(png), output_width=width)
    except Exception as e:  # noqa: BLE001 - name the picture, then stop
        fail(f"could not write the PDF/EPS of {svg_path.name}: {e}")


def on_white(rgba):
    a = rgba[..., 3:4].astype(np.float32) / 255
    return rgba[..., :3].astype(np.float32) * a + 255 * (1 - a)


def check(path, png, out, stem, gone=None):
    """The picture and the vector side by side, and how closely they match."""
    from PIL import Image, ImageDraw

    orig = Image.open(path).convert("RGBA")
    w, h = orig.size
    vec = Image.open(png).convert("RGBA").resize((w, h), Image.LANCZOS)
    ref = np.asarray(orig).copy()
    if gone is not None:  # what was taken away on purpose does not count
        from PIL import Image as _I

        m = np.asarray(_I.fromarray(gone.astype(np.uint8) * 255).resize((w, h))) > 127
        ref[m] = (255, 255, 255, 0)
    a, b = on_white(ref), on_white(np.asarray(vec))
    match = 1 - np.abs(a - b).mean() / 255
    side = 900
    s = min(1.0, side / max(w, h))
    tw, th = max(1, round(w * s)), max(1, round(h * s))
    sheet = Image.new("RGB", (tw * 2 + 48, th + 56), (236, 236, 236))
    sheet.paste(
        Image.fromarray(a.astype(np.uint8)).resize((tw, th), Image.LANCZOS), (16, 40)
    )
    sheet.paste(
        Image.fromarray(b.astype(np.uint8)).resize((tw, th), Image.LANCZOS),
        (tw + 32, 40),
    )
    d = ImageDraw.Draw(sheet)
    d.text((16, 14), "picture", fill=(60, 60, 60))
    d.text((tw + 32, 14), f"vector ({match:.0%} the same)", fill=(60, 60, 60))
    sheet.save(out / f"{stem}_check.png", optimize=True)
    return match


def vectorize(path, out, opts):
    img, _ = load(path)
    w0, h0 = img.size
    rgba, scale = prepare(img)
    th, tw = rgba.shape[:2]
    alpha = rgba[..., 3]
    opaque = alpha > 127
    if not opaque.any():
        fail(f"{path.name} is fully transparent")
    notes = []
    if max(w0, h0) < 400:
        notes.append(
            f"small picture ({w0}x{h0}): enlarged {scale:.1f}x to trace, fine detail is a guess"
        )
    lab_all = lab(np.ascontiguousarray(rgba[..., :3]))
    flat = flatness(lab_all.reshape(th, tw, 3), scale).ravel()
    centres, err, photo = pick_colours(
        lab_all[opaque.ravel()], flat[opaque.ravel()], opts["colors"]
    )
    labels = assign(lab_all, centres).reshape(th, tw)
    labels[~opaque] = -1
    if photo:
        notes.append(
            "looks like a photo: traced as a poster of flat colours (vector suits logos, drawings and line art)"
        )
    bg, gone = background(labels, alpha, centres, opts["bg"])
    keep = opaque.copy()
    if gone is not None:
        keep &= ~gone
        bg_px = rgba[gone][:, :3]
        bg_rgb = np.median(bg_px[:: max(1, len(bg_px) // 50_000)], axis=0)
        notes.append(f"background {hexc(bg_rgb)} taken away")
    # the colour of each cluster: the median of its own pixels, so brand colours stay exact
    used = [c for c in np.unique(labels[keep]) if c >= 0]
    flat = rgba[..., :3].reshape(-1, 3)
    lab_flat = labels.ravel()
    colours = {}
    for c in used:
        px = flat[lab_flat == c]
        colours[c] = (
            np.median(px[:: max(1, len(px) // 50_000)], axis=0).round().astype(np.uint8)
        )
    q = np.zeros((th, tw, 4), np.uint8)
    for c, rgb in colours.items():
        m = (labels == c) & keep
        q[m, :3] = rgb
        q[m, 3] = 255

    lum = {c: float(centres[c][0]) for c in used}
    chroma = {c: float(np.hypot(*centres[c][1:])) for c in used}
    mode = opts["mode"]
    if mode == "auto":
        dark = [c for c in used if lum[c] < 35 and chroma[c] < 12]
        mode = (
            "bw"
            if len(used) <= 2
            and dark
            and (
                len(used) == 1
                or bg is not None
                or all(lum[c] > 85 and chroma[c] < 10 for c in used if c not in dark)
            )
            else "color"
        )
    speckle, corner, length, splice = DETAILS[opts["detail"]]
    cfg = {
        "mode": "spline",
        "filter_speckle": max(1, round(speckle * scale)),
        "corner_threshold": corner,
        "length_threshold": length,
        "splice_threshold": splice,
        "path_precision": 2,
    }
    if mode == "bw":
        ink = np.zeros((th, tw, 4), np.uint8)
        dark = q[..., 3] > 0
        if len(used) > 1:
            light_ids = [c for c in used if lum[c] >= 50]
            for c in light_ids:
                dark &= labels != c
        ink[..., :3] = 255
        ink[dark, :3] = 0
        ink[..., 3] = 255
        svg = trace(ink, cfg | {"clustering": "bw", "binary_threshold": 128})
        svg = re.sub(r'fill="#[0-9A-Fa-f]{6}"', f'fill="{opts["ink"]}"', svg)
        palette = [opts["ink"]]
    else:
        svg = trace(
            q,
            cfg
            | {
                "clustering": "color-cluster",
                "color_precision": 8,
                "layer_difference": 1,
            },
        )
        palette = sorted({hexc(v) for v in colours.values()})
    svg = resize_svg(svg, w0, h0, tw, th)
    stem = re.sub(r"[^\w.-]+", "-", path.stem)
    svg_path = out / f"{stem}.svg"
    svg_path.write_text(svg, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        png = pathlib.Path(tmp) / "render.png"
        export(svg_path, out / f"{stem}.pdf", out / f"{stem}.eps", png, w0)
        match = check(path, png, out, stem, gone)
    shapes = svg.count("<path")
    if match < 0.93 and not photo:
        notes.append(
            "the vector differs from the picture: try DETAIL=fine or more COLORS"
        )
    if shapes > 4000:
        notes.append(f"{shapes} shapes: heavy for cutting plotters and slow to edit")
    return {
        "name": path.name,
        "size": (w0, h0),
        "mode": mode,
        "palette": palette,
        "shapes": shapes,
        "kb": svg_path.stat().st_size // 1024,
        "match": match,
        "err": err,
        "notes": notes,
        "files": [svg_path.name, f"{stem}.pdf", f"{stem}.eps", f"{stem}_check.png"],
    }


def vector(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw_colors = os.environ.get("COLORS", "auto").strip().lower() or "auto"
    if raw_colors != "auto" and not (
        raw_colors.isdigit() and 2 <= int(raw_colors) <= 24
    ):
        fail(f"COLORS must be auto or 2-24: {raw_colors}")
    opts = {
        "mode": env_choice("MODE", "auto", ("auto", "color", "bw")),
        "colors": None if raw_colors == "auto" else int(raw_colors),
        "bg": env_choice("BG", "auto", ("auto", "drop", "all", "keep")),
        "detail": env_choice("DETAIL", "normal", tuple(DETAILS)),
        "ink": env_colour("INK", "000000"),
    }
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
    if not pictures:
        fail(f"no pictures in {src}" + (f" (ONLY={only})" if only else ""))
    if len(pictures) > MAX_PICTURES:
        fail(f"{len(pictures)} pictures: at most {MAX_PICTURES} (use ONLY=)")
    report = [f"vector: {len(pictures)} picture(s)", ""]
    for p in pictures:
        r = vectorize(p, out, opts)
        line = (
            f"{r['name']} ({r['size'][0]}x{r['size'][1]}): {r['mode']}, "
            f"{len(r['palette'])} colour(s), {r['shapes']} shapes, {r['kb']} KB, "
            f"{r['match']:.0%} the same"
        )
        print(line + ("; " + "; ".join(r["notes"]) if r["notes"] else ""), flush=True)
        report += [
            line,
            "  colours: " + " ".join(r["palette"]),
            "  files: " + ", ".join(r["files"]),
        ]
        report += [f"  {n}" for n in r["notes"]]
        report.append("")
    report.append(
        "Traced with VTracer (visioncortex, MIT or Apache 2.0); PDF and EPS by CairoSVG."
    )
    (out / "vector.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"vector: {len(pictures)} picture(s) in {out}")
