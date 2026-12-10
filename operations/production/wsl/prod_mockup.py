"""prod-ai mockup: designs shown on things, a shirt, a mug, a frame on a wall
(offline, no GPU).

  prod-ai mockup <project-folder> <out>

Every picture in the project is a design. Each one is put on every scene: the
design is bent to the scene's print area (in perspective; around the mug), the
scene's light and shadow go over it, and on fabric it follows the folds. The
design's own pixels are never redrawn, so what the client sees is the real
artwork. A PNG with a transparent background prints only its shapes; a
picture on a plain white background has the white taken away on fabric and
mugs (WHITE=keep prints it).

Scenes, by name (ON=):
  shirt        white t-shirt, laid flat         shirt-black  black t-shirt
  tote         canvas tote bag                  mug          white mug
  frame        framed poster on a living-room wall
  canvas       large landscape canvas on a wall
  phone        a phone in a hand, the design on its screen (posts, stories)
Your own scenes: push a photo with a <name>_area.png next to it (same size,
white where the design goes, black elsewhere; four straight sides). They are
used along with the built-in ones; KEEP=1 also keeps them in ~/art/mockups/
for later projects (the name then works in ON=).

Settings (prod mockup <project> KEY=VALUE):
  ON=all          scenes, comma-separated (default all, your own included)
  FIT=auto        cover (fill the print area, the design's edges cut off as
                  needed) or contain (the whole design, SIZE of the area);
                  auto: cover on frame, canvas and phone, else contain
  SIZE=0.8        contain: how much of the print area the design fills (0.2-1)
  POS=center      contain: center or top of the print area
  WHITE=auto      drop (white touching the edges becomes see-through), keep,
                  or auto (drop on fabric and mugs when the design has a
                  white background and no transparency)
  SURFACE=flat    your own scenes: flat (paper, screen, wall), fabric (folds)
                  or screen (lit, no shading)
  SHADE=1         how strongly the scene's light and folds show (0-1.5)
  ONLY='<glob>'   only matching design names

Output: <design>_<scene>.jpg per design and scene, mockup_sheet.jpg (all of
them side by side) and mockup.txt (print areas, fit, what was cut off, and
designs too small for a sharp result).

The built-in scenes were drawn with Stable Diffusion XL (CreativeML
OpenRAIL++-M, commercial use allowed) for this tool; no stock photos.
"""

import fnmatch
import json
import os
import pathlib
import re
import shutil
import sys

import numpy as np

from prod_ai import IMAGE

LIBRARY = pathlib.Path(__file__).resolve().parent / "mockups"
OWN = pathlib.Path.home() / "art" / "mockups"
SURFACES = ("flat", "fabric", "screen")
MAX_DESIGNS = 20
MAX_OUTPUTS = 200


def fail(msg):
    sys.exit(f"mockup: {msg}")


def env_float(key, default, lo, hi):
    raw = os.environ.get(key, "").strip()
    try:
        v = float(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo}-{hi}: {raw}")
    return v


def env_choice(key, default, allowed):
    v = os.environ.get(key, "").strip().lower() or default
    if v not in allowed:
        fail(f"{key} must be {', '.join(allowed)}: {v}")
    return v


def env_bg():
    raw = os.environ.get("BG", "").strip().lstrip("#")
    if not raw or raw.lower() == "auto":
        return None
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        fail(f"BG must be #RRGGBB or auto: {raw}")
    return tuple(int(raw[i : i + 2], 16) / 255 for i in (0, 2, 4))


def natural(p):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


# ---------- scenes ----------


def order_corners(pts):
    pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
    s, d = pts.sum(1), pts[:, 1] - pts[:, 0]
    return np.array(
        [pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]],
        dtype=np.float32,
    )


def quad_from_mask(path, size):
    import cv2
    from PIL import Image

    m = Image.open(path).convert("L")
    if m.size != size:
        fail(f"{path.name} is {m.size[0]}x{m.size[1]}, its photo {size[0]}x{size[1]}")
    m = (np.asarray(m) > 127).astype(np.uint8)
    contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        fail(f"{path.name} has no white area")
    c = max(contours, key=cv2.contourArea)
    if cv2.contourArea(c) < 0.002 * size[0] * size[1]:
        fail(f"{path.name}: the white area is too small")
    peri = cv2.arcLength(c, True)
    for eps in (0.01, 0.02, 0.03, 0.05):
        poly = cv2.approxPolyDP(c, eps * peri, True)
        if len(poly) == 4:
            return order_corners(poly)
    return order_corners(cv2.boxPoints(cv2.minAreaRect(c)))


def pair_scenes(folder, surface):
    found = []
    if not folder.is_dir():
        return found
    for area in sorted(folder.glob("*_area.png"), key=natural):
        stem = area.name[: -len("_area.png")]
        photo = next(
            (
                p
                for p in sorted(folder.iterdir())
                if p.stem == stem and p.suffix.lower() in IMAGE
            ),
            None,
        )
        if not photo:
            fail(f"{area.name}: no photo named {stem}.jpg or .png next to it")
        found.append(
            {
                "name": re.sub(r"[^\w-]+", "-", stem).lower(),
                "path": photo,
                "area": area,
                "kind": surface,
                "fit": "contain" if surface == "fabric" else "cover",
                "own": True,
            }
        )
    return found


def scenes(src, surface):
    lib = []
    index = LIBRARY / "mockups.json"
    if index.exists():
        for name, meta in json.loads(index.read_text()).items():
            lib.append(meta | {"name": name, "path": LIBRARY / meta["file"]})
    own = pair_scenes(OWN, surface)
    pushed = pair_scenes(src, surface) if src.is_dir() else []
    on = [
        s.strip().lower() for s in os.environ.get("ON", "all").split(",") if s.strip()
    ]
    mine = {s["name"] for s in pushed}  # pushed again: this project's copy wins
    available = {s["name"]: s for s in lib + own if s["name"] not in mine}
    if on and on != ["all"]:
        missing = [n for n in on if n not in available and n not in mine]
        if missing:
            fail(
                f"no scene named {', '.join(missing)}; there are: "
                + ", ".join([*available, *mine])
            )
        chosen = [available[n] for n in on if n in available]
    else:
        chosen = list(available.values())
    return chosen + pushed, pushed


# ---------- designs ----------


def load_design(path):
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(path))
    alpha = img.mode in ("RGBA", "LA", "PA") or (
        img.mode == "P" and "transparency" in img.info
    )
    rgba = np.asarray(img.convert("RGBA"), dtype=np.float32) / 255
    if alpha:
        a = rgba[..., 3]
        if (a < 0.5).mean() > 0.01:
            ys, xs = np.nonzero(a > 0.06)
            if not len(ys):
                fail(f"{path.name} is fully transparent")
            rgba = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
        else:
            alpha = False
    if not alpha:
        rgba[..., 3] = 1
    return rgba, alpha


def white_background(rgba):
    h, w = rgba.shape[:2]
    band = max(2, round(0.02 * min(h, w)))
    edge = np.concatenate(
        [
            rgba[:band].reshape(-1, 4),
            rgba[-band:].reshape(-1, 4),
            rgba[:, :band].reshape(-1, 4),
            rgba[:, -band:].reshape(-1, 4),
        ]
    )
    return (edge[:, :3].min(1) > 0.9).mean() > 0.9


def drop_white(rgba):
    """White connected to the edges becomes transparent, with a soft edge;
    white inside the design (letters, highlights) stays."""
    import cv2

    rgb = rgba[..., :3]
    near = (rgb.min(-1) > 0.86).astype(np.uint8)
    _, labels = cv2.connectedComponents(near, connectivity=4)
    edge = np.unique(
        np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    )
    edge = edge[edge > 0]
    bg = np.isin(labels, edge)
    whiteness = np.clip((rgb.min(-1) - 0.80) / 0.17, 0, 1)
    soft = cv2.GaussianBlur(bg.astype(np.float32), (0, 0), 0.8)
    out = rgba.copy()
    out[..., 3] *= 1 - np.maximum(bg * whiteness, soft * whiteness)
    keep = out[..., 3] > 0.02
    if not keep.any():
        fail("the design is all white")
    ys, xs = np.nonzero(keep)
    return out[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]


def cover_cut(rgba, cw, ch):
    h, w = rgba.shape[:2]
    scale = max(cw / w, ch / h)
    return 1 - (cw * ch) / (w * scale * h * scale)


def edge_colour(rgba):
    h, w = rgba.shape[:2]
    band = max(2, round(0.02 * min(h, w)))
    edge = np.concatenate(
        [
            rgba[:band, :, :3].reshape(-1, 3),
            rgba[-band:, :, :3].reshape(-1, 3),
            rgba[:, :band, :3].reshape(-1, 3),
            rgba[:, -band:, :3].reshape(-1, 3),
        ]
    )
    return tuple(np.median(edge, 0))


def fit_canvas(rgba, cw, ch, fit, size, pos, bg=None):
    """The design on a canvas of the print area's shape, premultiplied: transparent,
    or filled with bg (paper and screens, so what was there before is covered)."""
    from PIL import Image

    h, w = rgba.shape[:2]
    canvas = np.zeros((ch, cw, 4), np.float32)
    if bg is not None:
        canvas[...] = (*bg, 1.0)
    if fit == "cover":
        scale = max(cw / w, ch / h)
    else:
        scale = size * min(cw / w, ch / h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    pre = rgba.copy()
    pre[..., :3] *= pre[..., 3:]
    img = Image.fromarray((pre * 255 + 0.5).astype(np.uint8), "RGBA")
    img = np.asarray(img.resize((nw, nh), Image.LANCZOS), np.float32) / 255
    x = (cw - nw) // 2
    y = (ch - nh) // 2 if pos == "center" or fit == "cover" else round(0.06 * ch)
    sx0, sy0 = max(0, -x), max(0, -y)
    dx0, dy0 = max(0, x), max(0, y)
    ww, hh = min(nw - sx0, cw - dx0), min(nh - sy0, ch - dy0)
    piece = img[sy0 : sy0 + hh, sx0 : sx0 + ww]
    under = canvas[dy0 : dy0 + hh, dx0 : dx0 + ww]
    canvas[dy0 : dy0 + hh, dx0 : dx0 + ww] = piece + under * (1 - piece[..., 3:])
    cut = 1 - (ww * hh) / (nw * nh)
    return canvas, scale, cut


# ---------- placing ----------


def quad_layer(canvas, corners, W, H):
    import cv2

    ch, cw = canvas.shape[:2]
    src = np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]])
    M = cv2.getPerspectiveTransform(src, np.float32(corners))
    return cv2.warpPerspective(
        canvas, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT
    ).clip(0, 1)


def mug_layer(canvas, m, W, H):
    """Around a cylinder: the front of the mug faces the camera; theta is how
    far round each side the print goes, b how much the rim ellipse curves."""
    import cv2

    ch, cw = canvas.shape[:2]
    cx, R, top, bottom, b = m["cx"], m["radius"], m["top"], m["bottom"], m["b"]
    theta = np.radians(m["theta"])
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    xn = (xs - cx) / R
    inside = np.abs(xn) < 0.999
    phi = np.arcsin(np.clip(xn, -0.999, 0.999))
    u = (phi + theta) / (2 * theta)
    ytop = top - b + b * np.cos(phi)
    v = (ys - ytop) / (bottom - top)
    mapx = np.where(inside, u * cw, -10).astype(np.float32)
    mapy = np.where(inside, v * ch, -10).astype(np.float32)
    return cv2.remap(
        canvas, mapx, mapy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT
    ).clip(0, 1)


def displace(layer, L, alpha, amount):
    """Fabric folds bend the print a little: shift it along the light's gradient."""
    import cv2

    g = cv2.GaussianBlur(L, (0, 0), 2.5)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)[alpha > 0.5]
    if not mag.size or np.percentile(mag, 99) <= 1e-6:
        return layer
    k = amount / np.percentile(mag, 99)
    H, W = L.shape
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    return cv2.remap(
        layer,
        xs + gx * k,
        ys + gy * k,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
    )


def light_plane(L, region, where):
    """The broad light on a flat surface as a plane (brighter to one side),
    fitted to the area itself or to a ring of wall just outside it, so a
    picture that was there before does not darken the new one."""
    import cv2

    if where == "outside":
        m = region.astype(np.uint8)
        side = max(8, round(0.03 * np.sqrt(region.sum())))
        near = cv2.dilate(m, np.ones((3, 3), np.uint8), iterations=side // 3)
        far = cv2.dilate(near, np.ones((3, 3), np.uint8), iterations=side)
        sample = (far > 0) & (near == 0)
    else:
        sample = region
    ys, xs = np.nonzero(sample)
    if len(ys) < 50:
        return np.ones_like(L)
    A = np.stack([np.ones_like(xs), xs, ys], 1).astype(np.float64)
    coef, *_ = np.linalg.lstsq(A, L[ys, xs].astype(np.float64), rcond=None)
    H, W = L.shape
    yy, xx = np.mgrid[0:H, 0:W]
    plane = (coef[0] + coef[1] * xx + coef[2] * yy).astype(np.float32)
    ref = np.percentile(plane[region], 90)
    return np.clip(plane / max(ref, 1e-3), 0.6, 1.05)


def render(rgba, scene_rgb, meta, opts, transparent):
    import cv2

    S = scene_rgb.astype(np.float32) / 255
    H, W = S.shape[:2]
    L = S @ np.float32([0.299, 0.587, 0.114])
    kind = meta["kind"]
    if kind == "mug":
        cw = round(2 * np.radians(meta["theta"]) * meta["radius"])
        ch = round(meta["bottom"] - meta["top"])
    else:
        c = np.float32(meta["corners"])
        cw = round((np.linalg.norm(c[1] - c[0]) + np.linalg.norm(c[2] - c[3])) / 2)
        ch = round((np.linalg.norm(c[3] - c[0]) + np.linalg.norm(c[2] - c[1])) / 2)
    fit = opts["fit"]
    if fit == "auto":
        fit = meta.get("fit", "contain")
        # a logo or lettering, or a shape far from the area's: show it whole
        if fit == "cover" and (transparent or cover_cut(rgba, cw, ch) > 0.15):
            fit = "contain"
    bg = None
    if kind in ("flat", "screen") and (fit == "contain" or transparent):
        bg = opts["bg"] or ((1.0, 1.0, 1.0) if transparent else edge_colour(rgba))
    size = opts["size"] if fit == "contain" and kind in ("fabric", "mug") else 1.0
    if fit == "contain" and kind in ("flat", "screen"):
        size = opts["size_flat"]
    canvas, scale, cut = fit_canvas(rgba, cw, ch, fit, size, opts["pos"], bg)
    if kind == "mug":
        layer = mug_layer(canvas, meta, W, H)
    else:
        layer = quad_layer(canvas, meta["corners"], W, H)
    alpha = layer[..., 3]
    region = alpha > 0.5
    if not region.any():
        return None, ["the design does not show in this scene"]
    if kind == "fabric":
        side = min(cw, ch)
        layer = displace(layer, L, alpha, 0.006 * side * opts["shade"])
        alpha = layer[..., 3]
    color = np.where(
        alpha[..., None] > 1e-4, layer[..., :3] / np.maximum(alpha, 1e-4)[..., None], 0
    )
    strength = opts["shade"]
    if kind == "screen":
        out = color + meta.get("gloss", 0.25) * S
        opacity = 1.0
    else:
        if kind == "fabric":
            Ls = cv2.GaussianBlur(L, (0, 0), 1.2)
            ref = np.median(Ls[region])
            shade = np.clip(Ls / max(ref, 1e-3), 0.25, 1.5)
            opacity = meta.get("opacity", 0.95)
        elif kind == "mug":
            Ls = cv2.GaussianBlur(L, (0, 0), 1.5)
            ref = np.percentile(Ls[region], 92)
            shade = np.clip(Ls / max(ref, 1e-3), 0.15, 1.35)
            opacity = 0.97
        else:  # flat: only the broad light, no texture of what was there before
            shade = light_plane(L, region, meta.get("light", "inside"))
            opacity = 1.0
        shade = shade**strength
        out = color * shade[..., None]
    a = (alpha * opacity)[..., None]
    result = S * (1 - a) + np.clip(out, 0, 1) * a
    notes = [f"print area {cw}x{ch} px, {fit}"]
    if bg is not None and fit == "contain":
        notes.append(
            "on " + "#{:02X}{:02X}{:02X}".format(*(round(v * 255) for v in bg))
        )
    if fit == "cover" and cut > 0.02:
        notes.append(
            f"{cut:.0%} of the design is outside the area (FIT=contain shows all)"
        )
    if scale > 1.6:
        notes.append(
            f"design enlarged {scale:.1f}x here: it may look soft; a bigger file is better"
        )
    return (result * 255 + 0.5).clip(0, 255).astype(np.uint8), notes


# ---------- main ----------


def mockup(src, out):
    from PIL import Image, ImageOps

    src, out = pathlib.Path(src), pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    surface = env_choice("SURFACE", "flat", SURFACES)
    opts = {
        "size_flat": env_float("SIZE", 0.9, 0.2, 1.0),
        "fit": env_choice("FIT", "auto", ("auto", "cover", "contain")),
        "size": env_float("SIZE", 0.8, 0.2, 1.0),
        "bg": env_bg(),
        "pos": env_choice("POS", "center", ("center", "top")),
        "white": env_choice("WHITE", "auto", ("auto", "drop", "keep")),
        "shade": env_float("SHADE", 1.0, 0.0, 1.5),
    }
    chosen, pushed = scenes(src, surface)
    if not chosen:
        fail("no scenes: the built-in library is missing and none were pushed")
    skip = {s["path"].resolve() for s in pushed} | {s["area"].resolve() for s in pushed}
    only = os.environ.get("ONLY", "").strip()
    designs = sorted(
        (
            p
            for p in (src.iterdir() if src.is_dir() else [src])
            if p.is_file()
            and p.suffix.lower() in IMAGE
            and not p.name.startswith((".", "_"))
            and p.resolve() not in skip
            and not p.name.endswith("_area.png")
            and (not only or fnmatch.fnmatch(p.name, only))
        ),
        key=natural,
    )
    if not designs:
        fail(f"no designs in {src}" + (f" (ONLY={only})" if only else ""))
    if len(designs) > MAX_DESIGNS:
        fail(f"{len(designs)} designs: at most {MAX_DESIGNS} (use ONLY=)")
    if len(designs) * len(chosen) > MAX_OUTPUTS:
        fail(
            f"{len(designs) * len(chosen)} pictures: at most {MAX_OUTPUTS} (use ON= or ONLY=)"
        )

    loaded = []
    for s in chosen:
        img = np.asarray(ImageOps.exif_transpose(Image.open(s["path"])).convert("RGB"))
        if s.get("area"):
            s["corners"] = quad_from_mask(
                s["area"], (img.shape[1], img.shape[0])
            ).tolist()
        loaded.append((s, img))

    report = [
        f"mockup: {len(designs)} design(s) x {len(chosen)} scene(s)",
        "scenes: " + ", ".join(s["name"] for s in chosen),
        "",
    ]
    made = []
    for d in designs:
        rgba, alpha = load_design(d)
        stem = re.sub(r"[^\w.-]+", "-", d.stem)
        white_bg = not alpha and white_background(rgba)
        report.append(
            f"{d.name}  {rgba.shape[1]}x{rgba.shape[0]}"
            + (", transparent background" if alpha else "")
            + (", white background" if white_bg else "")
        )
        dropped = None
        for s, img in loaded:
            design = rgba
            wants_drop = opts["white"] == "drop" or (
                opts["white"] == "auto" and white_bg and s["kind"] in ("fabric", "mug")
            )
            if wants_drop and not alpha:
                if dropped is None:
                    dropped = drop_white(rgba)
                design = dropped
            pic, notes = render(design, img, s, opts, alpha or design is not rgba)
            if wants_drop and not alpha:
                notes.append("white background taken away")
            if pic is None:
                report.append(f"  {s['name']}: skipped, {notes[0]}")
                continue
            dest = out / f"{stem}_{s['name']}.jpg"
            Image.fromarray(pic).save(dest, quality=92, subsampling=0, optimize=True)
            made.append(dest)
            report.append(f"  {dest.name}: " + "; ".join(notes))
            print(f"{dest.name}: {'; '.join(notes)}", flush=True)
        report.append("")

    if os.environ.get("KEEP") == "1" and pushed:
        OWN.mkdir(parents=True, exist_ok=True)
        for s in pushed:
            shutil.copy2(s["path"], OWN / f"{s['name']}{s['path'].suffix.lower()}")
            shutil.copy2(s["area"], OWN / f"{s['name']}_area.png")
        report.append("kept in ~/art/mockups/: " + ", ".join(s["name"] for s in pushed))
    if made:
        from prod_layout import sheet

        sheet(made, out / "mockup_sheet.jpg")
    report.append(
        "Built-in scenes: drawn with Stable Diffusion XL for this tool (CreativeML OpenRAIL++-M)."
    )
    (out / "mockup.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"mockup: {len(made)} picture(s) in {out}")
    if not made:
        fail("nothing was made")
