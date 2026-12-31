"""What a picture of film: goes through after Blender (a part of prod_stickman.py): filters on the lens, a second
picture in the first, light in the air, old cameras. Only numbers in rows (numpy) and Pillow.

finish(folder, job) changes the pictures 0001.png ... of a shot where they lie; in extra/ are the other passes:
matte (the people alone), second (another camera), far (another focus), grid0 to grid3."""

import math
import pathlib
import shutil

import prod_stickman_film as film


def load(path, mode="RGB"):
    import numpy as np
    from PIL import Image

    with Image.open(path) as im:
        return np.asarray(im.convert(mode), dtype=np.float32) / 255


def blur(a, r):
    """A soft picture: r is how many pixels."""
    import numpy as np
    from PIL import Image, ImageFilter

    if r < 0.3:
        return a
    one = a.ndim == 2
    im = Image.fromarray(
        (np.clip(a, 0, 1) * 255).astype("uint8"), "L" if one else "RGB"
    )
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) / 255


def shifted(a, dx, dy=0, fill=None):
    """The picture moved by whole pixels; the edge is drawn out, or fill comes in."""
    import numpy as np

    dx, dy = round(dx), round(dy)
    h, w = a.shape[:2]
    ys, xs = np.arange(h) - dy, np.arange(w) - dx
    out = a[np.clip(ys, 0, h - 1)][:, np.clip(xs, 0, w - 1)]
    if fill is not None:
        out = out.copy()
        out[(ys < 0) | (ys >= h)] = fill
        out[:, (xs < 0) | (xs >= w)] = fill
    return out


def sized(a, w, h):
    import numpy as np
    from PIL import Image

    mode = "L" if a.ndim == 2 else "RGB" if a.shape[2] == 3 else "RGBA"
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"), mode)
    return np.asarray(im.resize((max(1, round(w)), max(1, round(h))), Image.LANCZOS), dtype=np.float32) / 255  # fmt: skip


def bent(a, xs, ys):
    """The picture with its points taken from (xs, ys)."""
    import numpy as np

    h, w = a.shape[:2]
    return a[np.clip(ys, 0, h - 1).astype(int), np.clip(xs, 0, w - 1).astype(int)]


def grid_of(h, w):
    import numpy as np

    return np.mgrid[0:h, 0:w].astype(np.float32)


def screen(a, b):
    return 1 - (1 - a) * (1 - b)


def mixed(a, b, k):
    return a * (1 - k) + b * k


def grey(a):
    return (a @ [0.3, 0.59, 0.11])[..., None]


def bright(a, over=0.72):
    """Only what is lighter than that."""
    return a * ((grey(a) - over) / (1 - over)).clip(0, 1)


# ---------- one after another ----------


def words(a, rows, color=(1, 1, 1)):
    """Letters of an old camera: [(x, y as shares of the picture, size, text)]."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    h, w = a.shape[:2]
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    for x, y, size, text in rows:
        face = ImageFont.load_default(max(8, round(size * w)))
        d.text(
            (x * w, y * h), text, fill=tuple(round(c * 255) for c in color), font=face
        )
    return np.asarray(im, dtype=np.float32) / 255


def do_second(a, x, kind, t):
    import numpy as np

    h, w = a.shape[:2]
    b, m = x.get("second"), x.get("matte")
    if b is None:
        return a
    if kind == "mirror":  # a glass on the wall beside them, with the face in it
        ww, hh = round(w * 0.44), round(h * 0.4)
        x0, y0 = round(w * 0.51), round(h * 0.13)
        part = sized(b[:, ::-1], ww, ww * h / w)
        top = max(0, round((part.shape[0] - hh) * 0.35))
        part = part[top : top + hh]
        hh = part.shape[0]
        ys, xs = grid_of(hh, ww)
        shine = np.exp(-(((xs / ww * 0.7 + ys / hh - 0.75) / 0.09) ** 2))[..., None]
        part = screen(part * [0.93, 0.98, 1.0], shine * 0.22)
        e = max(3, round(w * 0.022))
        out = a.copy()
        out[y0 - e : y0 + hh + e, x0 - e : x0 + ww + e] = (0.34, 0.2, 0.11)
        out[y0 - e // 2 : y0 + hh + e // 2, x0 - e // 2 : x0 + ww + e // 2] = (0.72, 0.52, 0.28)  # fmt: skip
        out[y0 : y0 + hh, x0 : x0 + ww] = part
        return out
    if kind == "double":  # the place is seen in the body
        k = m[..., 3:] if m is not None else 0
        paper = mixed(blur(a, w * 0.02), 1.0, 0.72)
        inside = np.clip((b - 0.5) * 1.5 + 0.42, 0, 1)
        return paper * (1 - k) + mixed(a * 0.8, inside, 0.6) * k
    if kind == "multiple":
        far = blur(b, w * 0.002)
        return screen(a * 0.88, (shifted(far, -w * 0.2) + shifted(far[:, ::-1], w * 0.2)) * 0.2)  # fmt: skip
    return screen(a * 0.86, blur(b, w * 0.004) * (0.3 + 0.12 * math.sin(t * 1.6)))


def do_matte(a, x, name, t):
    """What needs to know where the people are."""
    import numpy as np

    m = x.get("matte")
    if m is None:
        return a
    h, w = a.shape[:2]
    k = m[..., 3]
    if name == "dark":  # only a shape, and light behind it
        ys, xs = grid_of(h, w)
        glow = np.exp(-(((xs / w - 0.5) / 0.6) ** 2 + ((ys / h - 0.42) / 0.5) ** 2))[..., None]  # fmt: skip
        back = np.clip(mixed(a, blur(a, w * 0.02), 0.5) * 0.75 + glow * [0.42, 0.33, 0.2], 0, 1)  # fmt: skip
        return mixed(back, np.array([0.022, 0.02, 0.04]), k[..., None])
    if name == "isolate":
        back = mixed(grey(a) * [0.8, 0.86, 1.0], blur(a, w * 0.012), 0.35) * 0.5
        return mixed(blur(back, w * 0.008), a, k[..., None])
    if name == "shadow":  # much larger than they are, on what is behind them
        big = sized(k, w * 1.42, h * 1.42)
        ys, xs = np.nonzero(k > 0.5)
        if not len(xs):
            return a
        cx, foot = xs.mean(), ys.max()
        s = np.zeros((h, w), np.float32)
        x0, y0 = round(w * 0.3 + cx - cx * 1.42), round(foot * 0.96 - foot * 1.42)
        ax, ay = max(0, x0), max(0, y0)
        bx, by = min(w, x0 + big.shape[1]), min(h, y0 + big.shape[0])
        s[ay:by, ax:bx] = big[ay - y0 : by - y0, ax - x0 : bx - x0]
        s = blur(s, w * 0.006)[..., None] * 0.74 * (1 - k[..., None])
        return a * (1 - s) + a * [0.1, 0.09, 0.2] * s
    if name == "puddle":  # the ground in front of them is wet
        ys, _ = np.nonzero(k > 0.5)
        line = min(h - 8, int(ys.max()) if len(ys) else round(h * 0.8))
        line = min(line, round(h * 0.86))
        deep = h - line
        rows = np.arange(deep)
        wave = (w * 0.006 * np.sin(rows / h * 260 + t * 5) * (0.3 + rows / deep)).astype(int)  # fmt: skip
        up = a[np.clip(line - rows, 0, h - 1)]
        up = np.stack([np.roll(r, s, 0) for r, s in zip(up, wave)])
        fade = (0.74 - 0.4 * rows / deep)[:, None, None]
        out = a.copy()
        out[line:] = (
            a[line:] * (1 - fade) + blur(up, w * 0.002) * [0.82, 0.9, 1.0] * fade
        )
        return out
    return a


def do_glass(a, name, much, t, i):
    import numpy as np

    h, w = a.shape[:2]
    ys, xs = grid_of(h, w)
    if (
        name == "anamorphic"
    ):  # a wide film, streaks of blue light and black above and below
        s = bright(a, 0.93)
        for r in (0.03, 0.09, 0.2):
            n = max(1, round(w * r))
            s = (s + shifted(s, n, fill=0) + shifted(s, -n, fill=0)) / 2.4
        a = np.clip(a + blur(s, 1.2) * [0.05, 0.14, 0.34], 0, 1)
        wide = w * 1.0 / 2.39 if w > h else h * 0.74
        bar = round((h - wide) / 2)
        a = a.copy()
        a[:bar] = a[h - bar :] = 0
        return a
    if name == "tilt_shift":
        off = np.abs(ys / h - 0.52)
        out = np.clip(mixed(grey(a), a, 1.35), 0, 1)
        for edge, r in ((0.13, 0.004), (0.2, 0.009), (0.29, 0.017)):
            out = mixed(out, blur(out, w * r * much), ((off - edge) / 0.07).clip(0, 1)[..., None])  # fmt: skip
        return out
    if name == "digital_zoom":  # nothing new is seen, only larger dots
        ww, hh = round(w / much), round(h / much)
        x0, y0 = (w - ww) // 2, round((h - hh) * 0.4)
        part = a[y0 : y0 + hh, x0 : x0 + ww]
        dots = max(1.0, 1 + (much - 1) * 2.2)
        small = sized(part, ww / dots, hh / dots)
        from PIL import Image

        im = Image.fromarray((np.clip(small, 0, 1) * 255).astype("uint8"))
        return np.asarray(im.resize((w, h), Image.NEAREST if much > 1.15 else Image.LANCZOS), dtype=np.float32) / 255  # fmt: skip
    if name == "flare":
        cx, cy = w * (0.16 + 0.02 * t), h * 0.13
        r = np.hypot(xs - cx, ys - cy) / w
        light = np.exp(-((r / 0.13) ** 2))[..., None] * [1.0, 0.9, 0.66] + np.exp(-r / 0.34)[..., None] * [0.5, 0.36, 0.2]  # fmt: skip
        light += (np.exp(-((ys - cy) / h / 0.004) ** 2) * np.exp(-np.abs(xs - cx) / w / 0.5))[..., None] * [0.5, 0.5, 0.6]  # fmt: skip
        for k, (d, size, c) in enumerate(((0.45, 0.05, (0.3, 0.5, 0.25)), (0.8, 0.09, (0.2, 0.3, 0.5)), (1.25, 0.035, (0.5, 0.3, 0.2)), (1.6, 0.13, (0.18, 0.12, 0.3)))):  # fmt: skip
            gx, gy = (
                cx + (w * 0.5 - cx) * 2 * d * 0.8,
                cy + (h * 0.5 - cy) * 2 * d * 0.8,
            )
            q = np.hypot(xs - gx, ys - gy) / w
            light += (1 / (1 + np.exp(np.clip((q - size) * 260, -60, 60))))[..., None] * np.array(c) * (0.8 + 0.1 * k)  # fmt: skip
        return screen(a, np.clip(light * 0.8 * much, 0, 1))
    if (
        name == "whacking"
    ):  # the lens is loose: the plane that is sharp leans, light gets in
        a = shifted(a, w * 0.012 * math.sin(t * 5), h * 0.006 * math.sin(t * 7))
        lean = (xs / w - 0.5) * math.cos(t * 1.1) + (ys / h - 0.42) * math.sin(t * 1.1 + 0.6)  # fmt: skip
        a = mixed(a, blur(a, w * 0.016), ((np.abs(lean) - 0.12) / 0.2).clip(0, 1)[..., None])  # fmt: skip
        leak = np.exp(-(((xs / w - 1.02 - 0.1 * math.sin(t * 2)) / 0.3) ** 2))[
            ..., None
        ]
        return screen(a, leak * [0.95, 0.42, 0.14] * 0.8)
    if name == "prism":
        side = np.clip((np.hypot((xs / w - 0.5) * 1.1, (ys / h - 0.45)) - 0.17) / 0.24, 0, 1)[..., None]  # fmt: skip
        d = w * (0.13 + 0.015 * math.sin(t * 1.4))
        ghost = (np.stack([shifted(a[..., c], d * q, d * 0.35 * q) for c, q in enumerate((0.88, 1.0, 1.12))], -1)
                 + np.stack([shifted(a[..., c], -d * q, -d * 0.2 * q) for c, q in enumerate((1.12, 1.0, 0.88))], -1)) / 2  # fmt: skip
        out = mixed(a, ghost, side * 0.72)
        band = np.exp(-(((xs / w + ys / h * 0.4 - 1.12) / 0.05) ** 2))[..., None]
        hue = np.stack([np.clip(1 - np.abs((xs / w + ys / h * 0.4 - c) / 0.045), 0, 1) for c in (1.08, 1.12, 1.16)], -1)  # fmt: skip
        return screen(out, band * hue * 0.65)
    if name in ("diffusion", "soft"):
        k = 1.0 if name == "diffusion" else 1.25
        halo = blur(a, w * 0.022 * k)
        out = screen(a * 0.9, bright(halo, 0.35) * 0.55 * much * k)
        return mixed(out, blur(a, w * 0.006), 0.35 if name == "diffusion" else 0.75)
    return a


def do_scene(a, name, value, t, i):
    """Light in the air, water, glass, old cameras."""
    import numpy as np

    h, w = a.shape[:2]
    ys, xs = grid_of(h, w)
    if name == "wash":
        return np.clip(mixed(a, 1.0, value * 0.42) ** 0.94, 0, 1)
    if name == "glow":
        if value == "lamp":  # one lamp that is in the picture
            cx, cy = w * 0.17, h * 0.27
            r = np.hypot(xs - cx, ys - cy) / w
            out = screen(a, np.exp(-r / 0.2)[..., None] * [0.95, 0.62, 0.26] * 0.85)
            cord = (np.abs(xs - cx) < w * 0.004) & (ys < cy)
            out[cord] = (0.08, 0.06, 0.06)
            hood = (np.abs(xs - cx) < w * (0.03 + 0.05 * ((ys - cy + h * 0.045) / (h * 0.045)).clip(0, 1))) & (ys > cy - h * 0.045) & (ys < cy)  # fmt: skip
            out[hood] = (0.62, 0.22, 0.14)
            out[np.hypot(xs - cx, ys - cy - h * 0.004) < w * 0.032] = (1.0, 0.95, 0.78)
            return out
        lean = xs / w * 0.95 + ys / h * 0.62 * h / w * 0.62
        beams = ((0.5, 0.1, 0.5), (0.74, 0.05, 0.4), (0.92, 0.085, 0.46)) if value == "shafts" else ((0.72, 0.17, 0.4),)  # fmt: skip
        light = sum(s / (1 + np.exp((np.abs(lean - c - 0.01 * math.sin(t + k)) - r) * 70)) for k, (c, r, s) in enumerate(beams))  # fmt: skip
        light = light * np.clip(1.12 - ys / h * 0.75, 0.2, 1)
        out = screen(a, light[..., None] * [1.0, 0.88, 0.62] * 0.72)
        rnd = np.random.default_rng(3)  # dust in the light
        for x, y, r, f in rnd.random((46, 4)):
            px, py = int((x + 0.02 * math.sin(t * (0.5 + f) + 9 * x)) * w) % w, int((y - t * 0.018 * (0.4 + f)) % 1 * h)  # fmt: skip
            if light[py, px] > 0.12:
                s = max(1, round(w * 0.0028 * (0.5 + r)))
                out[py : py + s, px : px + s] = mixed(out[py : py + s, px : px + s], np.array([1.0, 0.96, 0.82]), 0.75)  # fmt: skip
        return out
    if name == "grade" and value == "night":
        g = mixed(grey(a), a, 0.5) * [0.4, 0.55, 0.98]
        return np.clip(g * (0.82 - 0.28 * np.abs(xs / w - 0.5)[..., None]), 0, 1)
    if name == "grade":
        return np.clip((a**0.62) * [1.08, 1.0, 0.86], 0, 1)
    if name == "pane":  # a window between us: what is on it and what it throws back
        lean = xs / w + ys / h * 0.55
        shine = sum(np.exp(-(((lean - c) / r) ** 2)) * s for c, r, s in ((0.42, 0.035, 0.3), (0.53, 0.012, 0.24), (1.16, 0.06, 0.24)))  # fmt: skip
        out = screen(
            mixed(a, a * [0.86, 0.97, 0.98] + 0.04, 0.8), shine[..., None] * 0.8
        )
        return screen(out, blur(a[:, ::-1], w * 0.012) * 0.13)
    if name == "keyhole":
        r = w * (0.17 + 1.5 * value**2.4)
        cx, cy = w * 0.5, h * 0.4
        hole = (np.hypot(xs - cx, ys - cy) < r) | ((np.abs(xs - cx) < r * (0.42 + 0.5 * ((ys - cy) / (r * 2.6)).clip(0, 1))) & (ys > cy) & (ys < cy + r * 2.6))  # fmt: skip
        k = blur(hole.astype(np.float32), max(0.8, w * 0.004))[..., None]
        return a * k + np.array([0.02, 0.014, 0.012]) * (1 - k)
    if name == "peephole":  # the lens in a door: it bends what is outside
        r, cx, cy = w * 0.46, w * 0.5, h * 0.42
        far = np.hypot(xs - cx, ys - cy) / r
        push = 1 + 0.55 * np.clip(far, 0, 1.2) ** 2
        out = bent(a, cx + (xs - cx) * push * 0.8, cy + (ys - cy) * push * 0.8)
        k = (1 / (1 + np.exp((far - 0.97) * 60)))[..., None]
        edge = np.clip(1.15 - far**3, 0.12, 1)[..., None]
        return out * edge * k + np.array([0.012, 0.01, 0.01]) * (1 - k)
    if name == "underwater":
        dx = w * 0.009 * np.sin(ys / h * 21 + t * 2.3) + w * 0.004 * np.sin(ys / h * 47 - t * 3.1)  # fmt: skip
        out = bent(a, xs + dx, ys + h * 0.003 * np.sin(xs / w * 14 + t * 2))
        deep = (ys / h)[..., None]
        out = mixed(out * [0.42, 0.84, 0.98], np.array([0.02, 0.27, 0.42]), 0.26 + 0.3 * deep)  # fmt: skip
        net = np.sin(xs / w * 19 + 2.2 * np.sin(ys / h * 23 + t * 1.3)) + np.sin(ys / h * 34 + 2.0 * np.sin(xs / w * 13 - t * 1.1))  # fmt: skip
        out = screen(out, (np.clip(1 - np.abs(net) * 2.6, 0, 1) * (1 - ys / h) ** 1.2)[..., None] * [0.32, 0.5, 0.44])  # fmt: skip
        rnd = np.random.default_rng(8)
        for x, y, r, f in rnd.random((26, 4)):
            px = (x + 0.018 * math.sin(t * 2.4 + 20 * f)) * w
            py = ((y - t * (0.13 + 0.12 * f)) % 1.1) * h
            s = w * (0.006 + 0.014 * r)
            x0, x1, y0, y1 = (int(max(0, q)) for q in (px - s - 2, px + s + 3, py - s - 2, py + s + 3))  # fmt: skip
            part = out[y0:y1, x0:x1]
            if part.size:
                q = np.hypot(xs[y0:y1, x0:x1] - px, ys[y0:y1, x0:x1] - py) / s
                ring = (np.exp(-(((q - 0.86) / 0.13) ** 2)) + 0.14 * (q < 0.86))[
                    ..., None
                ]
                out[y0:y1, x0:x1] = screen(part, ring * 0.62)
        return out
    if name in ("cctv", "found"):
        rnd = np.random.default_rng(i)
        s = int(t)
        if name == "cctv":
            r2 = ((xs / w - 0.5) ** 2 + (ys / h - 0.5) ** 2)[..., None]
            out = grey(a) * [0.74, 0.98, 0.82] * (1.06 - 0.75 * r2)
            out = out * (0.9 + 0.1 * np.sin(ys * math.pi / 2))[..., None]
            out = np.clip(out + rnd.normal(0, 0.035, (h, w, 1)), 0, 1)
            return words(out, [(0.05, 0.035, 0.05, "CAM 02"), (0.05, 0.065, 0.042, f"22:14:{(7 + s) % 60:02d}")])  # fmt: skip
        out = np.stack([shifted(a[..., 0], w * 0.004), a[..., 1], shifted(a[..., 2], -w * 0.004)], -1)  # fmt: skip
        out = mixed(grey(out), out, 0.74) * [1.02, 0.98, 0.88]
        out = np.clip(out * 0.94 + rnd.normal(0, 0.05, (h, w, 1)), 0, 1)
        band = round((t * 0.31 % 1) * h)
        out[band : band + max(2, h // 90)] = shifted(out[band : band + max(2, h // 90)], w * 0.03) * 1.12  # fmt: skip
        out = words(out, [(0.12, 0.035, 0.05, "REC"), (0.7, 0.035, 0.05, f"0:{s // 60:02d}:{s % 60:02d}")])  # fmt: skip
        if t % 1 < 0.6:
            out[np.hypot(xs - w * 0.075, ys - h * 0.049) < w * 0.018] = (0.9, 0.1, 0.1)
        e, q = round(w * 0.05), max(2, w // 220)
        n = round(w * 0.12)
        for x0, y0, sx, sy in ((e, e, 1, 1), (w - e, e, -1, 1), (e, h - e, 1, -1), (w - e, h - e, -1, -1)):  # fmt: skip
            xa, xb = sorted((x0, x0 + sx * n))
            ya, yb = sorted((y0, y0 + sy * n))
            out[y0 - q // 2 : y0 + q, xa:xb] = 0.92
            out[ya:yb, x0 - q // 2 : x0 + q] = 0.92
        return np.clip(out, 0, 1)
    return a


def do_time(a, folder, i, name, fps):
    """What was there a moment ago stays in the picture."""
    import numpy as np

    old = folder / "extra/plain"

    def before(k, kind=None):
        f = (folder / "extra" / kind if kind else old) / f"{i - k:04d}.png"
        return (
            load(f, "RGBA" if kind else "RGB") if i - k >= 1 and f.is_file() else None
        )

    if name == "step":  # two pictures over each other
        b = before(max(1, round(fps / 8)))
        return a if b is None else mixed(a, b, 0.42)
    now = before(0, "matte")
    own = 0 if now is None else now[..., 3:]
    steps = [round(fps * x) for x in ((0.36, 0.27, 0.18, 0.09) if name == "trail" else [0.05 * k for k in range(14, 0, -1)])]  # fmt: skip
    ghosts = a.copy()
    if name == "exposure":  # light stays, what moves runs into lines
        total, most, n = a.copy(), a.copy(), 1
        for k in steps:
            if (b := before(k)) is not None:
                total, most, n = total + b, np.maximum(most, b), n + 1
        ghosts = mixed(total / n, most, 0.45)
        return ghosts * (1 - own) + a * own
    for n, k in enumerate(steps):
        m = before(k, "matte")
        if m is not None:
            c = np.array([(0.36, 0.66, 1.0), (0.5, 0.56, 1.0), (0.72, 0.5, 1.0), (1.0, 0.56, 0.8)][n % 4])  # fmt: skip
            alpha = m[..., 3:] * (0.24 + 0.13 * n)
            ghosts = ghosts * (1 - alpha) + mixed(m[..., :3], c, 0.6) * alpha
    return ghosts * (1 - own) + a * own


ORDER = ("wash", "grade", "puddle", "shadow", "isolate", "dark", "mirror", "double", "multiple", "superimpose", "trail", "exposure", "step",
         "underwater", "glow", "pane", "soft", "diffusion", "prism", "whacking", "tilt_shift", "flare", "digital_zoom", "anamorphic",
         "keyhole", "peephole", "cctv", "found")  # fmt: skip


def one(args):
    """One picture, as film: wants it."""
    import numpy as np
    from PIL import Image

    folder, i, plan, long, fps = args
    folder = pathlib.Path(folder)
    file, extra, t = folder / f"{i:04d}.png", folder / "extra", (i - 1) / fps
    if plan.get("special") == "grid":  # four cameras, with a line between them
        rows = [load(extra / f"grid{n}" / f"{i:04d}.png") for n in range(len(plan["views"]))][:4]  # fmt: skip
        while len(rows) < 4:
            rows.append(rows[-1] * 0)
        a = np.concatenate(
            [np.concatenate(rows[:2], 1), np.concatenate(rows[2:], 1)], 0
        )
        h, w = a.shape[:2]
        e = max(1, round(w * 0.004))
        a = a.copy()
        a[h // 2 - e : h // 2 + e] = 1
        a[:, w // 2 - e : w // 2 + e] = 1
    else:
        a = load(file)
    h, w = a.shape[:2]
    if (extra / "far").is_dir():  # one half is sharp close by, the other one far away
        b = load(extra / "far" / file.name)
        k = (1 / (1 + np.exp(-(grid_of(h, w)[1] / w - 0.5) * 34)))[..., None]
        a = b * (1 - k) + a * k if film.near_on_right(plan) else a * (1 - k) + b * k
    has = {n: load(extra / n / file.name, "RGBA" if n == "matte" else "RGB") for n in ("matte", "second") if (extra / n / file.name).is_file()}  # fmt: skip
    does = film.finishing(plan, t, long)
    for name in ORDER:
        if name not in does:
            continue
        v = does[name]
        if name in ("mirror", "double", "multiple", "superimpose"):
            a = do_second(a, has, name, t)
        elif name in ("dark", "isolate", "shadow", "puddle"):
            a = do_matte(a, has, name, t)
        elif name in ("trail", "exposure", "step"):
            a = do_time(a, folder, i, name, fps)
        elif name == "keyhole":
            a = do_scene(a, name, film.ease(t / max(0.1, long * 0.85)), t, i)
        elif name in (
            "wash",
            "grade",
            "underwater",
            "glow",
            "pane",
            "peephole",
            "cctv",
            "found",
        ):
            a = do_scene(a, name, v, t, i)
        else:
            a = do_glass(a, name, v, t, i)
    # not over the file itself: the pictures after this one may still look at it
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype("uint8")).convert("RGBA").save(extra / f"done_{file.name}")  # fmt: skip


def finish(folder, plan, long, fps, frames):
    """All pictures of a shot; frames: their numbers."""
    from concurrent.futures import ProcessPoolExecutor

    folder = pathlib.Path(folder)
    extra = folder / "extra"
    if not extra.is_dir() and not film.finishing(plan, 0, long):
        return
    extra.mkdir(exist_ok=True)
    if plan.get("time") in ("trail", "exposure", "step"):
        (extra / "plain").mkdir(exist_ok=True)
        for n in frames:
            shutil.copy(folder / f"{n:04d}.png", extra / "plain")
    from PIL import Image

    with Image.open(next(folder.rglob("[0-9]*.png"))) as im:
        workers = max(
            1, min(4, 9_000_000 // (im.width * im.height))
        )  # big ones need room
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(one, [(str(folder), n, plan, long, fps) for n in frames], chunksize=4))  # fmt: skip
    for n in frames:
        (extra / f"done_{n:04d}.png").replace(folder / f"{n:04d}.png")
    shutil.rmtree(extra)
