"""Art styles that are made from a finished picture of a character (a part of prod_character.py): plain numpy and
Pillow. A picture goes in and comes out with its transparency, so that it still stands before anything."""

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

INK = (22, 20, 24)


def _noise(size, cell, seed=7):
    """Soft spots, 0 to 1."""
    w, h = size
    rng = np.random.default_rng(seed)
    small = rng.random((max(2, h // cell + 2), max(2, w // cell + 2)))
    im = Image.fromarray((small * 255).astype("uint8")).resize((w, h), Image.BICUBIC)
    return np.asarray(im).astype(float) / 255


def _split(im):
    a = np.asarray(im.convert("RGBA")).astype(float)
    return a[..., :3], a[..., 3] / 255


def _join(rgb, alpha):
    a = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0, 1) * 255])
    return Image.fromarray(a.round().astype("uint8"), "RGBA")


def _gray(rgb):
    return rgb @ np.array([0.3, 0.59, 0.11])


def _solid(im):
    """Colours that go on behind the edge, so that no dark rim comes when it is made small."""
    rgb, alpha = _split(im)
    soft = im.filter(ImageFilter.GaussianBlur(3))
    s, sa = _split(soft)
    k = alpha[..., None]
    return rgb * k + np.where(sa[..., None] > 0.01, s, 255) * (1 - k), alpha


def _edges(im, least=26):
    """The lines of the picture, 0 to 1: dark ones of its own, its edge, and where colours meet."""
    rgb, alpha = _solid(im)
    g = Image.fromarray(np.clip(_gray(rgb), 0, 255).astype("uint8"))
    e = np.asarray(g.filter(ImageFilter.FIND_EDGES)).astype(float)
    e[:2], e[-2:], e[:, :2], e[:, -2:] = 0, 0, 0, 0
    dark = np.clip((70 - _gray(rgb)) / 45, 0, 1) * alpha
    big = np.asarray(Image.fromarray((alpha * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5))) / 255  # fmt: skip
    near = (big > 0.5) & (alpha > 0.5) & (np.asarray(Image.fromarray((alpha * 255).astype("uint8")).filter(ImageFilter.MinFilter(5))) < 128)  # fmt: skip
    if near.any() and (dark[near] > 0.5).mean() > 0.5:  # it has its lines
        return dark
    rim = np.clip(big - alpha, 0, 1)
    return np.clip(np.maximum.reduce([dark, rim, (e > least) * 0.8 * alpha]), 0, 1)


def _dots(size, tone, cell, angle):
    """A screen of dots: 1 where ink goes, for tone 0 (light) to 1 (dark)."""
    w, h = size
    y, x = np.mgrid[0:h, 0:w].astype(float)
    a = np.radians(angle)
    u, v = (x * np.cos(a) + y * np.sin(a)) / cell, (-x * np.sin(a) + y * np.cos(a)) / cell  # fmt: skip
    wave = (np.cos(2 * np.pi * u) + np.cos(2 * np.pi * v)) / 4 + 0.5
    return np.clip((tone - (1 - wave)) * 5 + 0.5, 0, 1)


def _few(im, n):
    """The same with n colours, those of the character itself."""
    rgb, alpha = _solid(im)
    flat = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8"))
    few = flat.quantize(n, Image.MEDIANCUT, dither=Image.NONE).convert("RGB")
    return np.asarray(few).astype(float), alpha


def flat(im):
    rgb, alpha = _few(im.filter(ImageFilter.MedianFilter(5)), 12)
    return _join(rgb, alpha)


def silhouette(im):
    _rgb, alpha = _split(im)
    return _join(np.full((*alpha.shape, 3), INK, float), alpha)


def lineart(im):
    line = _edges(im)
    _rgb, alpha = _split(im)
    k = line[..., None]
    return _join(np.array(INK) * k + 255 * (1 - k), np.maximum(alpha, line))


def pixel(im, tall=96):
    w, h = im.size
    small = (max(1, round(w * tall / h)), tall)
    rgb, alpha = _solid(im)
    s = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")).resize(small, Image.BOX)
    s = s.quantize(20, Image.MEDIANCUT, dither=Image.NONE).convert("RGB")
    a = Image.fromarray((alpha * 255).astype("uint8")).resize(small, Image.BOX)
    a = a.point(lambda v: 255 if v > 110 else 0)
    out = Image.merge("RGBA", (*s.split(), a))
    grown = a.filter(ImageFilter.MaxFilter(3))
    rim = ImageChops.subtract(grown, a)
    back = Image.new("RGBA", small, (*INK, 0))
    back.putalpha(rim)
    back.alpha_composite(out)
    return back.resize((w, h), Image.NEAREST)


def manga(im):
    rgb, alpha = _solid(im)
    tone = np.clip(1 - _gray(rgb) / 255, 0, 1)
    ink = _dots(im.size, np.where(tone > 0.16, tone * 0.85, 0), max(4, im.size[1] / 110), 45)  # fmt: skip
    ink = np.where(tone > 0.72, 1.0, ink)
    ink = np.maximum(ink * (alpha > 0.5), _edges(im))
    k = ink[..., None]
    return _join(np.array(INK) * k + 255 * (1 - k), np.maximum(alpha, ink))


def comic(im):
    rgb, alpha = _few(im, 14)
    rgb = np.clip((rgb - 128) * 1.18 + 134, 0, 255)
    tone = np.clip(1 - _gray(rgb) / 255, 0, 1)
    d = _dots(im.size, tone * 0.62, max(5, im.size[1] / 90), 30)[..., None]
    rgb = rgb * (1 - 0.32 * d)
    k = _edges(im)
    return _join(np.array(INK) * k[..., None] + rgb * (1 - k[..., None]), np.maximum(alpha, k))  # fmt: skip


def paper(im):
    rgb, alpha = _few(im, 12)
    grain = (_noise(im.size, 2) - 0.5) * 16 + (_noise(im.size, 14, 3) - 0.5) * 12
    a = Image.fromarray((alpha * 255).astype("uint8"))
    r = max(3, im.size[1] // 90) | 1
    wide = np.asarray(a.filter(ImageFilter.MaxFilter(r * 2 + 1)).filter(ImageFilter.ModeFilter(7))) / 255  # fmt: skip
    edge = np.array([250, 247, 240]) + grain[..., None] * 0.6
    body = edge * (1 - alpha[..., None]) + (rgb + grain[..., None]) * alpha[..., None]
    cut = _join(body, wide)
    shade = Image.new("RGBA", im.size, (20, 20, 30, 0))
    dark = Image.fromarray((wide * 95).astype("uint8"))
    dark = ImageChops.offset(dark, r, r).filter(ImageFilter.GaussianBlur(r))
    shade.putalpha(dark)
    shade.alpha_composite(cut)
    return shade


def film1930(im):
    """Black, white and gray with the grain of an old film."""
    rgb, alpha = _few(im, 9)
    g = np.clip((_gray(rgb) - 118) * 1.35 + 134, 8, 244) + (_noise(im.size, 2, 5) - 0.5) * 26  # fmt: skip
    k = _edges(im)
    g = g * (1 - k) + 14 * k
    return _join(np.dstack([g * 1.0, g * 0.985, g * 0.94]), np.maximum(alpha, k))


def watercolor(im):
    rgb, alpha = _solid(im)
    soft = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")).filter(ImageFilter.MedianFilter(7)).filter(ImageFilter.GaussianBlur(2))  # fmt: skip
    c = np.asarray(soft).astype(float)
    pool = _noise(im.size, max(8, im.size[1] // 14), 11) * 0.6 + _noise(im.size, 5, 12) * 0.4  # fmt: skip
    a = Image.fromarray((alpha * 255).astype("uint8"))
    inner = np.asarray(a.filter(ImageFilter.GaussianBlur(5))) / 255
    rim = np.clip(1 - np.abs(inner - 0.62) / 0.16, 0, 1) * alpha  # the paint gathers at its edge  # fmt: skip
    c = 255 - (255 - c) * (0.62 + 0.42 * pool + 0.3 * rim)[..., None]
    k = _edges(im) * 0.55
    c = c * (1 - k[..., None]) + np.array([58, 50, 66]) * k[..., None]
    wet = np.clip((np.asarray(a.filter(ImageFilter.GaussianBlur(1.6))) / 255 - 0.5 + (pool - 0.5) * 0.5) * 6 + 0.5, 0, 1)  # fmt: skip
    return _join(c, np.maximum(wet * (alpha > 0.02), k))


def horror(im):
    rgb, alpha = _solid(im)
    g = _gray(rgb)[..., None]
    c = g + (rgb - g) * 0.6  # paler and darker, but a white ghost stays white
    c = 255 * np.clip(c / 255, 0, 1) ** 1.4 * np.array([0.94, 1.0, 0.97])
    # stains, soft and wide
    spots = Image.fromarray((255 * _noise(im.size, 40, 22)).clip(0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(14))  # fmt: skip
    c *= (0.84 + 0.32 * np.asarray(spots, float) / 255)[..., None]
    h = im.size[1]
    y = np.linspace(1.08, 0.66, h)[:, None, None]
    k = _edges(im, 20)[..., None]
    return _join(c * y * (1 - k) + 6 * k, np.maximum(alpha, k[..., 0]))


def abstract(im):
    """Its colours as planes: every triangle has one."""
    plain = im.convert("RGBA")
    plain = Image.merge("RGBA", (*plain.convert("RGB").filter(ImageFilter.MaxFilter(9)).split(), plain.getchannel("A")))  # without its lines  # fmt: skip
    rgb, _a = _solid(plain)
    alpha = _split(im)[1]
    w, h = im.size
    rng = np.random.default_rng(3)
    cell = max(10, h // 16)
    xs, ys = np.arange(-cell, w + 2 * cell, cell), np.arange(-cell, h + 2 * cell, cell)
    gx, gy = np.meshgrid(xs, ys)
    px = gx + rng.uniform(-0.33, 0.33, gx.shape) * cell
    py = gy + rng.uniform(-0.33, 0.33, gy.shape) * cell
    out, mask = Image.new("RGB", (w, h), "white"), Image.new("L", (w, h), 0)
    d, md = ImageDraw.Draw(out), ImageDraw.Draw(mask)
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            q = [(px[j + b, i + a], py[j + b, i + a]) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]  # fmt: skip
            for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                x = min(w - 1, max(0, round(sum(p[0] for p in t) / 3)))
                y = min(h - 1, max(0, round(sum(p[1] for p in t) / 3)))
                if alpha[y, x] > 0.4:
                    d.polygon(t, tuple(int(v) for v in rgb[y, x]))
                    md.polygon(t, 255)
    face = _edges(im, 60) * 0.85  # who it is stays to be seen
    k = face[..., None]
    base = np.asarray(out).astype(float) * (1 - k) + np.array(INK) * k
    return _join(base, np.maximum(np.asarray(mask) / 255, face * (alpha > 0.5)))


def riso(im):
    """Two inks that do not quite meet."""
    rgb, alpha = _solid(im)
    warm = np.clip(1 - rgb[..., 2] / 255, 0, 1) * alpha
    cool = np.clip(1 - rgb[..., 0] / 255, 0, 1) * alpha
    s = max(2, im.size[1] // 140)
    a = _dots(im.size, warm * 0.95, max(4, im.size[1] / 120), 15)
    b = _dots(im.size, np.roll(cool, (s, s), (0, 1)) * 0.95, max(4, im.size[1] / 120), 75)  # fmt: skip
    k = np.roll(_edges(im), (s, s), (0, 1))
    c = np.full((*alpha.shape, 3), 250.0)
    c = c * (1 - a[..., None] * (1 - np.array([255, 84, 96]) / 255))
    c = c * (1 - np.maximum(b, k)[..., None] * (1 - np.array([24, 92, 190]) / 255))
    return _join(c, np.maximum.reduce([alpha, np.roll(alpha, (s, s), (0, 1)), k]))


def dream(im):
    """A shape that flows, in colours that turn with the height."""
    w, h = im.size
    y, x = np.mgrid[0:h, 0:w]
    dx = np.sin(y / h * 11) * w * 0.022
    dy = np.sin(x / w * 7) * h * 0.012
    xx, yy = np.clip(x + dx, 0, w - 1).astype(int), np.clip(y + dy, 0, h - 1).astype(int)  # fmt: skip
    rgb, alpha = _solid(im)
    c, a = rgb[yy, xx], alpha[yy, xx]
    t = (y / h)[..., None]
    g = _gray(c)[..., None] / 255
    veil = np.array([255, 150, 190]) * (1 - t) + np.array([70, 150, 255]) * t
    return _join(c * 0.6 + veil * g * 0.52, a)


def caricature(im):
    """The upper part wide, the lower part narrow: a head like a balloon."""
    w, h = im.size
    out = np.zeros((h, w, 4), "uint8")
    src = np.asarray(im.convert("RGBA"))
    rows = np.flatnonzero(src[..., 3].max(axis=1) > 8)
    if not len(rows):
        return im
    top, low = rows[0], rows[-1]
    cols = np.flatnonzero(src[..., 3].max(axis=0) > 8)
    mid = (cols[0] + cols[-1]) / 2
    most = min(mid, w - mid) / max(1.0, (cols[-1] - cols[0]) / 2)
    for y in range(h):
        k = np.clip((y - top) / max(1, low - top), 0, 1)
        wide = min(most, 1.34 - 0.72 * float(k) ** 0.7)
        xs = np.clip((np.arange(w) - mid) / wide + mid, 0, w - 1).round().astype(int)
        out[y] = src[y, xs]
    return Image.fromarray(out, "RGBA")


STYLES = {f.__name__: f for f in (flat, silhouette, lineart, pixel, manga, comic, paper, film1930, watercolor, horror, abstract, riso, dream, caricature)}  # fmt: skip


def apply(im, finish):
    """im as it is when there is nothing to do for the finish here."""
    return STYLES[finish](im.convert("RGBA")) if finish in STYLES else im
