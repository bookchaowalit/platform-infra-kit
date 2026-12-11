"""prod-ai screen: a screen recording made to look finished: zoom in where you
click and type, a smoother and bigger pointer, the screen on a background.

  prod-ai screen <input> <out>

For each video in the project:

- The pointer is found in the picture (an arrow: dark inside, a light rim; only
  where the picture moves or where it last was). A click is the pointer
  stopping and the screen changing right beside it; typing is small changes
  in one place while the pointer is still or hidden. Nothing is installed on
  the Mac and no recording app is needed: any recording with the pointer in it.
- Zoom: the view eases in to ZOOM at each click or bit of typing, follows the
  pointer while in, and eases out when nothing happens for a while.
- CURSOR=smooth takes the arrow out of the picture and draws a new one SIZE
  times bigger along a steadied path (other pointers, a hand or a text bar, are
  left as they were). CURSOR=keep leaves the pointer alone.
- FRAME=1 puts the screen with round corners and a shadow on a background.

Output: <name>_screen.mp4, <name>_zooms.txt (one line per zoom: start, end,
x, y in the recording's pixels; edit it, push it back into the project and run
again to change the zooms) and <name>_check.jpg (the pointer's path, the clicks
in red and the typing in yellow).

Settings (prod ai screen <project> KEY=VALUE):
  ZOOM=2         how far in (1.2 - 4; 1: no zoom)
  CURSOR=smooth  smooth (redrawn, steadier, SIZE) or keep
  SIZE=1.5       pointer size against the recorded one (1 - 3)
  FRAME=1        the screen on a background (0: the picture alone)
  BG='#1d2b64,#7a4bc2'   two colours of the background (one is plain), blur
                 (the screen itself, blurred) or a picture in the project
  PAD=0.06       space around the screen (part of the shorter side)
  ASPECT=source  16:9, 9:16, 1:1 or 4:5 (a narrow one follows the action)
  RES=1080       short side in pixels: 720, 1080, 1440 or 2160
  HOLD=1.5       seconds the zoom stays after the last click or key
  EASE=0.6       seconds a zoom in or out takes
  LUFS=-14       sound evened to this loudness, -1 dBTP peaks (off: as recorded)
"""

import itertools
import os
import pathlib
import subprocess
import sys
import time

import cv2
import numpy as np

from prod_ai import (
    COPY_AUDIO,
    IMAGE,
    VIDEO,
    env_lufs,
    inputs,
    level_video,
    nvenc_ok,
    video_info,
)
from prod_assemble import SHAPES, venc
from prod_gen import env_float

# The macOS arrow (tip at 0, 0; in points, 2 pixels each on a Retina screen):
# its white outline and its black inside.
OUTER = [(-0.4, -1.5), (-1.0, -0.8), (-0.9, 11.5), (-0.2, 12.3), (0.9, 12.5), (2.6, 11.4), (4.1, 14.8),
         (5.2, 15.6), (6.5, 15.5), (7.4, 14.8), (7.7, 13.1), (6.4, 10.0), (8.6, 9.6), (9.2, 8.8),
         (9.1, 7.5), (0.3, -1.4)]  # fmt: skip
INNER = [(0.0, -0.1), (0.0, 11.0), (0.8, 11.5), (2.9, 9.7), (4.9, 14.2), (6.1, 14.6), (6.7, 13.3),
         (4.9, 9.0), (7.8, 8.9), (8.2, 8.0)]  # fmt: skip
# The classic arrow (older macOS, Windows): a sharp outline and a black inside.
CLASSIC = [
    (0, 0),
    (0, 15.5),
    (3.6, 12.2),
    (6.2, 18.4),
    (8.6, 17.4),
    (6.1, 11.6),
    (10.8, 11.2),
]
ARROWS = {
    "macos": (OUTER, INNER),
    "classic": (
        CLASSIC,
        [(4.5 + (x - 4.5) * 0.8, 11 + (y - 11) * 0.8) for x, y in CLASSIC],
    ),
}
SCALES = (
    1.0,
    1.25,
    1.5,
    2.0,
    2.5,
    3.0,
    3.5,
    4.0,
)  # pixels per unit (a 1x pointer is about 1)
GOOD = 120.0  # arrow score to accept (rim minus inside, less their spread; 0-255)
SMALL = 960  # width of the copy the changes are measured on


# ---------------------------------------------------------------- pointer finder


def shape(points, scale, pad, s=8):
    """A filled polygon (points, tip at 0, 0) at `scale` pixels per point, the
    tip at (pad, pad) points; anti-aliased, 0-1."""
    w, h = int((12 + 2 * pad) * scale * s), int((19 + 2 * pad) * scale * s)
    img = np.zeros((h, w), np.uint8)
    pts = [((x + pad) * scale * s, (y + pad) * scale * s) for x, y in points]
    cv2.fillPoly(img, [np.round(np.array(pts)).astype(np.int32)], 255, cv2.LINE_AA)
    return (
        cv2.resize(img, (w // s, h // s), interpolation=cv2.INTER_AREA).astype(
            np.float32
        )
        / 255
    )


def arrow_masks(name, scale):
    """(inside, rim, whole) masks of an arrow at `scale`, and where its tip is."""
    pad = 2.5
    out_pts, in_pts = ARROWS[name]
    outer_soft, inner = shape(out_pts, scale, pad), shape(in_pts, scale, pad)
    outer = outer_soft > 0.5
    k = round(scale * 0.4)
    if k >= 1:
        ring = np.ones((2 * k + 1, 2 * k + 1), np.uint8)
        inside = cv2.erode((inner > 0.5).astype(np.uint8), ring).astype(bool)
        rim = outer & ~cv2.dilate((inner > 0.05).astype(np.uint8), ring).astype(bool)
    else:  # a 1x pointer: the rim is a pixel wide, so keep the pixels it fully covers
        inside = inner > 0.75
        rim = (outer_soft > 0.75) & (inner < 0.1)
    g = 2 * max(1, k) + 1
    whole = cv2.dilate(
        outer.astype(np.uint8), np.ones((g + 2, g + 2), np.uint8)
    ).astype(bool)
    return inside, rim, whole, (round(pad * scale), round(pad * scale))


class Finder:
    def __init__(self):
        self.t = {}
        for name in ARROWS:
            for sc in SCALES:
                inside, rim, whole, hot = arrow_masks(name, sc)
                if inside.sum() < 20 or rim.sum() < 12:
                    continue  # too thin at this size to tell an arrow
                # the rim on each side of the inside's middle: a real arrow is
                # light all round, an edge between two colours only on one side
                cx = np.nonzero(inside)[1].mean()
                left = rim.copy()
                left[:, int(cx) :] = False
                right = rim & ~left
                if left.sum() < 4 or right.sum() < 4:
                    continue
                ki = (inside / inside.sum()).astype(np.float32)
                kr = (rim / rim.sum()).astype(np.float32)
                kl = (left / left.sum()).astype(np.float32)
                kg = (right / right.sum()).astype(np.float32)
                self.t[(name, sc)] = (ki, kr, whole, hot, kl, kg)
        self.lock = None  # once found: the recording's arrow (shape, size)
        self.votes = {}  # before that: how often each (shape, size) won
        self.scores = []  # scores of the arrow once found

    def good(self):
        """Score to accept: fixed until the arrow is known, then a share of
        how well it usually matches (a small arrow matches less well)."""
        if self.lock is None or len(self.scores) < 10:
            return GOOD
        return max(70.0, 0.6 * float(np.median(self.scores[-300:])))

    @property
    def scale(self):
        return self.lock[1] if self.lock else None

    def score(self, roi, key):
        """Arrow score at every place in roi (top-left anchored)."""
        ki, kr, _whole, _hot, kl, kg = self.t[key]
        h, w = ki.shape
        if roi.shape[0] < h or roi.shape[1] < w:
            return None
        f = roi.astype(np.float32)
        f2 = f * f

        def mean(img, k):
            return cv2.matchTemplate(img, k, cv2.TM_CCORR)

        mi, mr = mean(f, ki), mean(f, kr)
        vi = np.maximum(mean(f2, ki) - mi * mi, 0)
        vr = np.maximum(mean(f2, kr) - mr * mr, 0)
        rim = np.minimum(mean(f, kl), mean(f, kg))
        return (rim - mi) - np.sqrt(vi) - np.sqrt(vr)

    def best(self, gray, box):
        """(score, x, y, (shape, scale)) of the best arrow in box (x0, y0, x1,
        y1); x, y the tip."""
        x0, y0, x1, y1 = (int(v) for v in box)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(gray.shape[1], x1), min(gray.shape[0], y1)
        roi = gray[y0:y1, x0:x1]
        keys = [self.lock] if self.lock else list(self.t)
        found = []
        for key in keys:
            r = self.score(roi, key)
            if r is None or not r.size:
                continue
            _a, m, _b, loc = cv2.minMaxLoc(r)
            hot = self.t[key][3]
            found.append((m, x0 + loc[0] + hot[0], y0 + loc[1] + hot[1], key))
        if not found:
            return (-1e9, 0, 0, None)
        top = max(found, key=lambda f: f[0])
        if self.lock is None and top[0] >= GOOD:
            # a small arrow also fits inside a big one: of those that match about
            # as well at the same tip, the biggest is the pointer's size
            fits = [
                f
                for f in found
                if f[3][0] == top[3][0]
                and f[0] >= max(GOOD, 0.85 * top[0])
                and abs(f[1] - top[1]) <= 3 * f[3][1]
                and abs(f[2] - top[2]) <= 3 * f[3][1]
            ]
            top = max(fits, key=lambda f: f[3][1])
        return top

    def size(self):
        return 16 * (self.scale or 2.0)


def changes(prev, cur, k):
    """Boxes (x0, y0, x1, y1, pixels) of what changed, in full-size pixels."""
    d = cv2.absdiff(prev, cur)
    m = (d > 14).astype(np.uint8)
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
    n, _lab, st, _c = cv2.connectedComponentsWithStats(m, connectivity=8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a >= 16:  # a speck of one or two pixels is the video's compression
            out.append((x / k, y / k, (x + w) / k, (y + h) / k, a / (k * k)))
    return out


def gray_frames(f, info):
    w, h = info["w"], info["h"]
    p = subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(f),
            "-map",
            "0:v:0",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "gray",
            "-",
        ],
        stdout=subprocess.PIPE,
    )
    n = w * h
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w)
    p.wait()


def track(f, info, fd):
    """Per frame: (x, y, kind) of the pointer (kind 'arrow', 'other' or None
    when not seen) and the boxes of what changed."""
    w = info["w"]
    k = min(1.0, SMALL / w)
    fps = float(info["fps"]) if info["fps"] else 30.0
    pos, change = [], []
    prev_small = None
    last = None  # (x, y)
    kind = None  # what the pointer last was: 'arrow' or 'other'
    recent = [False] * 4  # the last frames: did something pointer-sized move near it
    for gray in gray_frames(f, info):
        small = cv2.resize(
            gray,
            (round(info["w"] * k), round(info["h"] * k)),
            interpolation=cv2.INTER_AREA,
        )
        boxes = changes(prev_small, small, k) if prev_small is not None else []
        prev_small = small
        change.append(boxes)
        size = fd.size()
        looks = []
        if last:
            r = 2.5 * size
            looks.append((last[0] - r, last[1] - r, last[0] + r, last[1] + r))
        movers = [b for b in boxes if b[2] - b[0] < 8 * size and b[3] - b[1] < 8 * size]
        movers.sort(key=lambda b: -b[4])
        for b in movers[:6]:
            m = size
            looks.append((b[0] - m, b[1] - m, b[2] + m, b[3] + m))
        if not looks and last is None and len(pos) % 15 == 0 and len(pos) < 60 * fps:
            # now and then all of it, in the first minute (a pointer that has not
            # moved yet); after that only where the picture moves
            looks.append((0, 0, gray.shape[1], gray.shape[0]))
        top = (-1e9, 0, 0, None)
        for box in looks:
            r = fd.best(gray, box)
            if r[0] > top[0]:
                top = r
        if top[0] >= fd.good():
            fd.scores.append(top[0])
            if fd.lock is None:
                # the same shape and size winning three times is the pointer
                fd.votes[top[3]] = fd.votes.get(top[3], 0) + 1
                if fd.votes[top[3]] >= 3:
                    fd.lock = top[3]
            last = (top[1], top[2])
            kind = "arrow"
            recent = [False] * 4
            pos.append((top[1], top[2], "arrow"))
            continue
        # not an arrow: a pointer of another shape moving near where it was?
        near = [
            b
            for b in movers
            if last
            and b[4] >= 0.25 * size * size
            and abs((b[0] + b[2]) / 2 - last[0]) < 6 * size
            and abs((b[1] + b[3]) / 2 - last[1]) < 6 * size
        ]
        recent = [*recent[1:], bool(near)]
        if near and (sum(recent) >= 2 or kind == "other"):
            # one change where the arrow was is the arrow going away; a hand or
            # text bar keeps moving
            b = max(near, key=lambda b: b[4])
            last = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            kind = "other"
            pos.append((last[0], last[1], "other"))
        elif last and kind == "other":
            pos.append((last[0], last[1], "other"))  # a hand or text bar, resting
        else:
            # an arrow gone without moving: hidden (macOS hides it while you type)
            kind = None
            pos.append((last[0], last[1], None) if last else (None, None, None))
    if fd.lock is None:
        # no arrow seen often enough: a recording without a pointer (a phone, or
        # the pointer hidden); a few chance matches are not one
        pos = [(None, None, None)] * len(pos)
    return pos, change


# ---------------------------------------------------------------- clicks and typing


def events(pos, change, fps, size, hold, width, height, lead=0.4):
    """[(start, end, x, y, kind)]: clicks and typing, with lead and hold."""
    n = len(pos)
    xy = np.array(
        [(p[0], p[1]) if p[0] is not None else (np.nan, np.nan) for p in pos], float
    )
    speed = np.full(n, np.nan)
    speed[1:] = np.hypot(*(xy[1:] - xy[:-1]).T)
    still = np.nan_to_num(speed, nan=0.0) < max(1.5, 0.08 * size)
    seen = np.array([p[2] is not None for p in pos])
    out = []
    # clicks: the pointer has stopped, then something near it (not the pointer) changes
    reach = 10 * size
    area = width * height
    i = 1
    last_click = -1e9
    while i < n:
        if seen[i] and still[i] and still[i - 1]:
            x, y = xy[i]
            if (
                sum(b[4] for b in change[i]) > area * 0.03
                and (i - last_click) > 0.5 * fps
            ):
                # a new page or a dialog: a big change anywhere; the view goes
                # to all that changed, as far in as it fits
                bs = change[i]
                x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs)
                x1, y1 = max(b[2] for b in bs), max(b[3] for b in bs)
                fit = min(
                    width / ((x1 - x0) * 1.15 + 1), height / ((y1 - y0) * 1.15 + 1)
                )
                t = i / fps
                out.append(
                    (
                        t - lead,
                        t + hold,
                        (x0 + x1) / 2,
                        (y0 + y1) / 2,
                        max(1.0, fit),
                        "page",
                    )
                )
                last_click = i
                i += 1
                continue
            for b in change[i]:
                bx, by = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                own = (
                    abs(bx - x) < 1.2 * size
                    and abs(by - y) < 1.4 * size
                    and b[4] < 3 * size * size
                )
                near = (
                    b[0] - reach <= x <= b[2] + reach
                    and b[1] - reach <= y <= b[3] + reach
                )
                if near and not own and (i - last_click) > 0.5 * fps:
                    t = i / fps
                    out.append((t - lead, t + hold, float(x), float(y), None, "click"))
                    last_click = i
                    break
        i += 1
    # typing: small changes in one place, the pointer still or hidden, repeated
    hits = []
    for i in range(n):
        if seen[i] and not still[i]:
            continue
        for b in change[i]:
            w, h = b[2] - b[0], b[3] - b[1]
            if w < 6 * size and h < 3 * size and b[4] < 12 * size * size:
                bx, by = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                if (
                    seen[i]
                    and abs(bx - xy[i][0]) < 1.5 * size
                    and abs(by - xy[i][1]) < 1.5 * size
                ):
                    continue  # the pointer itself
                hits.append((i / fps, bx, by))
    run = []
    for h in [*hits, (1e9, 0, 0)]:
        if run and (h[0] - run[-1][0] > 1.2 or abs(h[2] - run[-1][2]) > 4 * size):
            if len(run) >= 4 and run[-1][0] - run[0][0] >= 0.6:
                x = float(np.median([r[1] for r in run]))
                y = float(np.median([r[2] for r in run]))
                out.append((run[0][0] - lead, run[-1][0] + hold, x, y, None, "typing"))
            run = []
        run.append(h)
    return sorted(out)


def read_zooms(path):
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        p = line.split()
        if len(p) < 4:
            sys.exit(f"{path.name} line {n}: start end x y [zoom]")
        try:
            a, b, x, y = (float(v) for v in p[:4])
            z = float(p[4]) if len(p) > 4 and p[4] not in ("-", "auto") else None
        except ValueError:
            sys.exit(f"{path.name} line {n}: start end x y [zoom] are numbers")
        if z is not None and not 1 <= z <= 4:
            sys.exit(f"{path.name} line {n}: zoom between 1 and 4")
        out.append((a, b, x, y, z, p[5] if len(p) > 5 else "edited"))
    return sorted(out)


# ---------------------------------------------------------------- camera


def camera(ev, pos, n, fps, w, h, view_ar, zoom, ease):
    """Per frame the middle of the view and how far in: toward the latest
    zoom that has started and not ended, eased by a spring."""
    t = np.arange(n) / fps
    target = np.tile([w / 2, h / 2], (n, 1)).astype(float)
    zt = np.ones(n)
    for i in range(n):
        on = [e for e in ev if e[0] <= t[i] <= e[1]]
        if on:
            e = on[-1]
            zt[i] = e[4] if e[4] is not None else zoom
            target[i] = e[2:4]
    # while in, keep a seen pointer inside the view
    for i in range(n):
        if zt[i] > 1.01 and pos[i][2] is not None:
            vw, vh = view_size(w, h, view_ar, zt[i])
            px, py = pos[i][0], pos[i][1]
            mx, my = 0.3 * vw, 0.3 * vh
            cx, cy = target[i]
            target[i] = (min(max(cx, px - mx), px + mx), min(max(cy, py - my), py + my))
    # a narrow view at zoom 1 follows the action too
    if view_ar < w / h * 0.8:
        for i in range(n):
            if zt[i] <= 1.01 and pos[i][2] is not None:
                target[i] = (pos[i][0], h / 2)
    # critically damped springs: settled in about EASE seconds
    om = 4.7 / ease
    dt = 1 / fps
    c, v = target[0].copy(), np.zeros(2)
    lz, vz = np.log(zt[0]), 0.0
    out, z = np.zeros((n, 2)), np.ones(n)
    for i in range(n):
        v += (om * om * (target[i] - c) - 2 * om * v) * dt
        c += v * dt
        vz += (om * om * (np.log(zt[i]) - lz) - 2 * om * vz) * dt
        lz += vz * dt
        out[i], z[i] = c, max(1.0, np.exp(lz))
    return out, z


def view_size(w, h, view_ar, z):
    vh = h / z
    vw = vh * view_ar
    if vw > w / z:
        vw = w / z
        vh = vw / view_ar
    return vw, vh


def view_box(c, z, w, h, view_ar):
    vw, vh = view_size(w, h, view_ar, z)
    x0 = min(max(c[0] - vw / 2, 0), w - vw)
    y0 = min(max(c[1] - vh / 2, 0), h - vh)
    return x0, y0, vw, vh


# ---------------------------------------------------------------- drawing


def hex_bgr(s):
    s = s.strip().lstrip("#")
    if len(s) != 6:
        sys.exit(f"BG: colours as #rrggbb, got {s!r}")
    r, g, b = int(s[:2], 16), int(s[2:4], 16), int(s[4:], 16)
    return np.array([b, g, r], np.float32)


def background(spec, cw, ch, src):
    if spec in ("blur", "none"):
        return None
    f = src / spec
    if f.is_file() and f.suffix.lower() in IMAGE:
        img = cv2.imread(str(f))
        s = max(cw / img.shape[1], ch / img.shape[0])
        img = cv2.resize(
            img,
            (round(img.shape[1] * s) + 1, round(img.shape[0] * s) + 1),
            interpolation=cv2.INTER_AREA,
        )
        y0, x0 = (img.shape[0] - ch) // 2, (img.shape[1] - cw) // 2
        return cv2.GaussianBlur(img[y0 : y0 + ch, x0 : x0 + cw], (0, 0), 6).astype(
            np.float32
        )
    cols = [hex_bgr(c) for c in spec.split(",")]
    if len(cols) == 1:
        cols *= 2
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    u = (xx / cw * 0.6 + yy / ch * 0.4)[..., None]
    return cols[0] * (1 - u) + cols[1] * u


def round_mask(w, h, r):
    m = np.zeros((h * 4, w * 4), np.uint8)
    r4 = r * 4
    cv2.rectangle(m, (r4, 0), (w * 4 - r4, h * 4), 255, -1)
    cv2.rectangle(m, (0, r4), (w * 4, h * 4 - r4), 255, -1)
    for cx, cy in (
        (r4, r4),
        (w * 4 - r4, r4),
        (r4, h * 4 - r4),
        (w * 4 - r4, h * 4 - r4),
    ):
        cv2.circle(m, (cx, cy), r4, 255, -1, cv2.LINE_AA)
    return (
        cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)[
            ..., None
        ]
        / 255
    )


_sprites = {}


def sprite(height):
    """The drawn arrow, `height` pixels tall: (bgr, alpha, tip x, tip y)."""
    hq = max(8, round(height))
    if hq in _sprites:
        return _sprites[hq]
    sc = hq / 16.0
    pad = 2.5
    outer, inner = shape(OUTER, sc, pad), shape(INNER, sc, pad)
    shift = np.float32([[1, 0, 0.3 * sc], [0, 1, 0.8 * sc]])
    shadow = cv2.warpAffine(outer, shift, outer.shape[::-1])
    shadow = cv2.GaussianBlur(shadow, (0, 0), max(0.8, sc * 0.9)) * 0.4
    alpha = np.maximum(outer, shadow)
    white = np.clip(outer - inner, 0, 1)
    rgb = np.repeat((white / np.maximum(alpha, 1e-6) * 255)[..., None], 3, axis=2)
    out = (rgb, alpha[..., None], round(pad * sc), round(pad * sc))
    _sprites[hq] = out
    return out


def put(canvas, spr, x, y):
    rgb, a, hx, hy = spr
    h, w = a.shape[:2]
    x0, y0 = round(x) - hx, round(y) - hy
    xa, ya = max(0, x0), max(0, y0)
    xb, yb = min(canvas.shape[1], x0 + w), min(canvas.shape[0], y0 + h)
    if xa >= xb or ya >= yb:
        return
    s = (slice(ya - y0, yb - y0), slice(xa - x0, xb - x0))
    region = canvas[ya:yb, xa:xb].astype(np.float32)
    canvas[ya:yb, xa:xb] = (region * (1 - a[s]) + rgb[s] * a[s]).astype(np.uint8)


def smooth_path(pos, fps):
    """The arrow's tip per frame, steadied (zero-lag Gaussian over each stretch
    it is seen), or None where it is not an arrow."""
    n = len(pos)
    out = [None] * n
    sig = 0.045 * fps
    i = 0
    while i < n:
        if pos[i][2] != "arrow":
            i += 1
            continue
        j = i
        while j < n and pos[j][2] == "arrow":
            j += 1
        xy = np.array([(p[0], p[1]) for p in pos[i:j]], np.float32)
        if j - i > 3 and sig > 0.5:
            k = int(3 * sig)
            g = np.exp(-0.5 * (np.arange(-k, k + 1) / sig) ** 2)
            g /= g.sum()
            padded = np.pad(xy, ((k, k), (0, 0)), mode="edge")
            xy = np.stack(
                [np.convolve(padded[:, c], g, mode="valid") for c in range(2)], 1
            )
        for m in range(i, j):
            out[m] = xy[m - i]
        i = j
    return out


def erase(frame, fd, x, y):
    """Take the arrow out of the picture where its tip is at (x, y)."""
    whole, hot = fd.t[fd.lock][2:4]
    h, w = whole.shape
    x0, y0 = round(x) - hot[0], round(y) - hot[1]
    xa, ya = max(0, x0), max(0, y0)
    xb, yb = min(frame.shape[1], x0 + w), min(frame.shape[0], y0 + h)
    if xa >= xb or ya >= yb:
        return
    m = whole[ya - y0 : yb - y0, xa - x0 : xb - x0].astype(np.uint8) * 255
    p = 4
    xa2, ya2 = max(0, xa - p), max(0, ya - p)
    xb2, yb2 = min(frame.shape[1], xb + p), min(frame.shape[0], yb + p)
    roi = frame[ya2:yb2, xa2:xb2]
    mm = np.zeros(roi.shape[:2], np.uint8)
    mm[ya - ya2 : ya - ya2 + m.shape[0], xa - xa2 : xa - xa2 + m.shape[1]] = m
    frame[ya2:yb2, xa2:xb2] = cv2.inpaint(roi, mm, 3, cv2.INPAINT_TELEA)


# ---------------------------------------------------------------- one video


def settings():
    aspect = os.environ.get("ASPECT", "source")
    if aspect != "source" and aspect not in SHAPES:
        sys.exit(f"ASPECT: source or one of {', '.join(SHAPES)}")
    cur = os.environ.get("CURSOR", "smooth")
    if cur not in ("smooth", "keep"):
        sys.exit("CURSOR: smooth or keep")
    frame = os.environ.get("FRAME", "1")
    if frame not in ("0", "1"):
        sys.exit("FRAME: 0 or 1")
    res = os.environ.get("RES", "1080")
    if res not in ("720", "1080", "1440", "2160"):
        sys.exit("RES: 720, 1080, 1440 or 2160")
    zoom = env_float("ZOOM", 2.0, 1.0, 4.0)
    if 1.0 < zoom < 1.2:
        sys.exit("ZOOM: 1 (no zoom) or 1.2 - 4")
    return {
        "zoom": zoom,
        "cursor": cur,
        "size": env_float("SIZE", 1.5, 1.0, 3.0),
        "frame": frame == "1",
        "bg": os.environ.get("BG", "#1d2b64,#7a4bc2").strip(),
        "pad": env_float("PAD", 0.06, 0.0, 0.25),
        "aspect": aspect,
        "res": int(res),
        "hold": env_float("HOLD", 1.5, 0.3, 10.0),
        "ease": env_float("EASE", 0.6, 0.2, 2.0),
        "lufs": env_lufs(),
    }


def layout(w, h, s):
    """Canvas size, the screen's box in it (x, y, w, h) and the view's shape."""
    src_ar = w / h
    if s["aspect"] == "source":
        a, b = w, h
    else:
        a, b = SHAPES[s["aspect"]]
    can_ar = a / b
    short = s["res"]
    cw, ch = (short * can_ar, short) if can_ar >= 1 else (short, short / can_ar)
    cw, ch = round(cw / 2) * 2, round(ch / 2) * 2
    if not s["frame"]:
        pad = 0
    else:
        pad = round(s["pad"] * min(cw, ch))
    aw, ah = cw - 2 * pad, ch - 2 * pad
    if 0.75 <= can_ar / src_ar <= 1.34:
        view_ar = src_ar  # the whole screen fits: show it all at zoom 1
    else:
        view_ar = aw / ah  # a narrow canvas: crop and follow
    bw, bh = (aw, aw / view_ar) if aw / ah < view_ar else (ah * view_ar, ah)
    bw, bh = round(bw / 2) * 2, round(bh / 2) * 2
    bx, by = (cw - bw) // 2, (ch - bh) // 2
    if not s["frame"]:
        cw, ch, bx, by = bw, bh, 0, 0
    return (cw, ch), (bx, by, bw, bh), view_ar


def check_image(dest, f, info, pos, ev):
    mid = info["duration"] / 2
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{mid:.2f}",
            "-i",
            str(f),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    img = np.frombuffer(raw, np.uint8).reshape(info["h"], info["w"], 3).copy()
    img = (img * 0.55 + 255 * 0.45).astype(np.uint8)
    lw = max(2, info["w"] // 600)
    pts = [(round(p[0]), round(p[1])) for p in pos if p[2] is not None]
    for a, b in itertools.pairwise(pts):
        cv2.line(img, a, b, (200, 120, 40), lw, cv2.LINE_AA)
    for e in ev:
        col = (0, 190, 240) if e[5] == "typing" else (40, 40, 230)
        cv2.circle(img, (round(e[2]), round(e[3])), 14 * lw, col, lw * 2, cv2.LINE_AA)
        cv2.putText(img, f"{e[0] + 0.4:.1f}s", (round(e[2]) + 16 * lw, round(e[3]) + 6 * lw),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6 * lw, col, lw, cv2.LINE_AA)  # fmt: skip
    s = 1600 / info["w"]
    img = cv2.resize(img, (1600, round(info["h"] * s)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(dest), img, [cv2.IMWRITE_JPEG_QUALITY, 90])


def polish(f, out, src, s, nv):
    t0 = time.time()
    cv2.setNumThreads(os.cpu_count() or 4)
    info = video_info(f)
    if not info:
        print(f"{f.name}: no video stream, skipped")
        return
    w, h = info["w"], info["h"]
    fps = float(info["fps"]) if info["fps"] else 30.0
    fd = Finder()
    pos, change = track(f, info, fd)
    n = len(pos)
    if not n:
        print(f"{f.name}: no frames, skipped")
        return
    size = fd.size()
    seen = sum(p[2] == "arrow" for p in pos)
    edited = src / f"{f.stem}_zooms.txt"
    if edited.is_file():
        ev = read_zooms(edited)
        print(f"{f.name}: zooms from {edited.name} ({len(ev)})")
    else:
        ev = events(pos, change, fps, size, s["hold"], w, h)
    look = time.time() - t0
    (cw, ch), (bx, by, bw, bh), view_ar = layout(w, h, s)
    zoom = s["zoom"] if s["zoom"] > 1 else 1.0
    centre, z = camera(
        ev if zoom > 1 else [], pos, n, fps, w, h, view_ar, zoom, s["ease"]
    )
    path = smooth_path(pos, fps) if s["cursor"] == "smooth" and fd.scale else [None] * n
    bg = background(s["bg"], cw, ch, src) if s["frame"] else None
    mask = round_mask(bw, bh, round(0.018 * min(cw, ch))) if s["frame"] else None
    shade = None
    if s["frame"]:
        sh = np.zeros((ch, cw), np.float32)
        r = round(0.018 * min(cw, ch))
        cv2.rectangle(
            sh,
            (bx + r, by + r + round(0.01 * ch)),
            (bx + bw - r, by + bh - r + round(0.01 * ch)),
            1.0,
            -1,
        )
        sh = cv2.GaussianBlur(sh, (0, 0), 0.02 * min(cw, ch))
        shade = (1 - 0.5 * sh)[..., None]
    dest = out / f"{f.stem}_screen.mp4"
    audio = info.get("audio")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{cw}x{ch}", "-r", f"{fps:.5f}", "-i", "-",
           "-i", str(f), "-map", "0:v", "-map", "1:a?", *venc(nv, final=True),
           *(["-c:a", "copy"] if audio in COPY_AUDIO else ["-c:a", "aac", "-b:a", "192k"]),
           "-shortest", "-movflags", "+faststart", str(dest)]  # fmt: skip
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    dec = subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(f),
            "-map",
            "0:v:0",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-",
        ],
        stdout=subprocess.PIPE,
    )
    nb = w * h * 3
    rec_size = 16 * (fd.scale or 2.0)
    for i in range(n):
        b = dec.stdout.read(nb)
        if len(b) < nb:
            break
        fr = np.frombuffer(b, np.uint8).reshape(h, w, 3).copy()
        if path[i] is not None:
            erase(fr, fd, pos[i][0], pos[i][1])
        x0, y0, vw, vh = view_box(centre[i], z[i], w, h, view_ar)
        xa, ya = int(np.floor(x0)), int(np.floor(y0))
        xb, yb = min(w, int(np.ceil(x0 + vw))), min(h, int(np.ceil(y0 + vh)))
        crop = fr[ya:yb, xa:xb]
        k = bw / vw
        interp = cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC
        view = cv2.resize(
            crop, (round((xb - xa) * k), round((yb - ya) * k)), interpolation=interp
        )
        ox, oy = round((x0 - xa) * k), round((y0 - ya) * k)
        view = view[oy : oy + bh, ox : ox + bw]
        if view.shape[0] != bh or view.shape[1] != bw:
            view = cv2.resize(view, (bw, bh), interpolation=cv2.INTER_LINEAR)
        if path[i] is not None:
            px, py = path[i]
            put(view, sprite(rec_size * s["size"] * k), (px - x0) * k, (py - y0) * k)
        if s["frame"]:
            if bg is None:
                small = cv2.resize(
                    fr,
                    (max(1, cw // 16), max(1, ch // 16)),
                    interpolation=cv2.INTER_AREA,
                )
                back = (
                    cv2.resize(cv2.GaussianBlur(small, (0, 0), 2), (cw, ch)).astype(
                        np.float32
                    )
                    * 0.6
                )
            else:
                back = bg
            canvas = back * shade
            region = canvas[by : by + bh, bx : bx + bw]
            canvas[by : by + bh, bx : bx + bw] = (
                region * (1 - mask) + view.astype(np.float32) * mask
            )
            outf = np.clip(canvas, 0, 255).astype(np.uint8)
        else:
            outf = view
        enc.stdin.write(outf.tobytes())
    dec.stdout.close()
    dec.wait()
    enc.stdin.close()
    if enc.wait() != 0:
        sys.exit(f"{f.name}: encoding failed")
    lines = [
        f"# {f.name}: zooms: start end (seconds), x y (the recording's pixels), zoom",
        "# (- for ZOOM) and what it was. Edit, delete or add lines, push back as",
        f"# {f.stem}_zooms.txt and run again to change them.",
    ]
    lines += [
        f"{a:7.2f} {b:7.2f} {x:6.0f} {y:6.0f} {'-' if zz is None else f'{zz:.2f}':>5}  {kind}"
        for a, b, x, y, zz, kind in ev
    ]
    (out / f"{f.stem}_zooms.txt").write_text("\n".join(lines) + "\n")
    check_image(out / f"{f.stem}_check.jpg", f, info, pos, ev)
    note = level_video(dest, s["lufs"])
    clicks = sum(e[5] in ("click", "page") for e in ev)
    typing = sum(e[5] == "typing" for e in ev)
    print(
        f"{dest.name}: {cw}x{ch}, {n / fps:.1f}s; pointer seen as an arrow in {seen} of {n} frames"
        + (
            f" (about {rec_size:.0f} px)"
            if fd.scale
            else " (none found: no zoom on clicks, pointer left as is)"
        )
        + f"; {len(ev)} zoom(s) ({clicks} click(s), {typing} typing)"
        + f"; looked in {look:.0f}s, done in {time.time() - t0:.0f}s{note}",
        flush=True,
    )


def screen(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    s = settings()
    files = [f for f in inputs(src, VIDEO) if not f.stem.endswith("_screen")]
    if not files:
        sys.exit(f"no videos in {src}")
    nv = nvenc_ok()
    for f in files:
        polish(f, out, src, s, nv)
