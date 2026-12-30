"""Where every point of a face goes for a blink, a smile or an open mouth (prod_facerig.py): plain numbers, no
Blender. u is to the right as one looks at the face, v up; Left and Right are the person's own, as in ARKit."""

import numpy as np

SIDES = {"Left": 1, "Right": -1}  # the person's left is on our right
# points of the 478 the face finder gives, from our left to our right
LIDS = {
    "Right": ((33, 246, 161, 160, 159, 158, 157, 173, 133), (33, 7, 163, 144, 145, 153, 154, 155, 133)),
    "Left": ((362, 398, 384, 385, 386, 387, 388, 466, 263), (362, 382, 381, 380, 374, 373, 390, 249, 263)),
}  # fmt: skip
BROWS = {"Right": (70, 63, 105, 66, 107), "Left": (336, 296, 334, 293, 300)}
UPPER = (78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308)
CORNERS = (61, 291)  # where the red of the lips ends
LOWER = (78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308)
TOP, BOTTOM, CHIN, NOSE, EARS = 0, 17, 152, 1, (234, 454)
MOUTHS = {  # what a drawn mouth of prod_lips.py is made of
    "x": {},
    "a": {"jawOpen": 0.75, "mouthLowerDownLeft": 0.2, "mouthLowerDownRight": 0.2},
    "i": {"jawOpen": 0.2, "mouthStretchLeft": 0.5, "mouthStretchRight": 0.5, "mouthSmileLeft": 0.25, "mouthSmileRight": 0.25},
    "u": {"jawOpen": 0.22, "mouthPucker": 0.85},
    "e": {"jawOpen": 0.42, "mouthStretchLeft": 0.35, "mouthStretchRight": 0.35},
    "o": {"jawOpen": 0.5, "mouthFunnel": 0.7},
}  # fmt: skip


def soft(x):
    """0 below 0, 1 above 1, a soft step between them."""
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def rising(curve):
    """A curve [(u, v)] with its points in the order of u, none above another."""
    c = np.array(sorted(map(tuple, np.asarray(curve, float))))
    return c[np.concatenate([[True], np.diff(c[:, 0]) > 1e-9])]


def of_points(p):
    """The parts of a face from the 478 points [(u, v)]."""
    p = np.asarray(p, float)
    eyes = {}
    for side in SIDES:
        up, low = (rising(p[list(ids)]) for ids in LIDS[side])
        eyes[side] = {"upper": up, "lower": low, "brow": rising(p[list(BROWS[side])])}
    line = rising([*(p[list(UPPER)] + p[list(LOWER)]) / 2, *p[list(CORNERS)]])
    return {"eyes": eyes, "mouth": line, "top": p[TOP, 1], "bottom": p[BOTTOM, 1], "chin": p[CHIN], "nose": p[NOSE],
            "wide": abs(p[EARS[1], 0] - p[EARS[0], 0]) / 2, "ajar": float(np.max(p[list(UPPER), 1] - p[list(LOWER), 1]))}  # fmt: skip


def alike(eyes, middles):
    """Both eyes as large as they are together: one of them may be found too small. eyes: {side: (upper, lower)} in a
    picture; middles: {side: (x, y)} of the same place in both."""
    ring = {s: np.vstack(e) - middles[s] for s, e in eyes.items()}
    size = {s: np.prod(np.ptp(x, 0)) for s, x in ring.items()}
    if max(size.values()) > 2.2 * min(
        size.values()
    ):  # so unlike that one of them must be wrong, or wants to be
        return eyes
    out = {}
    for s, other in (("Left", "Right"), ("Right", "Left")):
        both = np.vstack([ring[s], ring[other] * [-1, 1]])
        x = np.linspace(both[:, 0].min(), both[:, 0].max(), 13)
        ups, lows = [], []
        for whose, way in ((s, 1), (other, -1)):
            for k, rows in zip(eyes[whose], (ups, lows)):
                c = rising((k - middles[whose]) * [way, 1])
                rows.append(np.interp(x, c[:, 0], c[:, 1]))
        up, low = np.min(ups, 0), np.max(lows, 0)
        up[[0, -1]] = low[[0, -1]] = (up[[0, -1]] + low[[0, -1]]) / 2
        out[s] = (np.column_stack([x, up]) + middles[s], np.column_stack([x, low]) + middles[s])  # fmt: skip
    return out


def with_lids(face, lids):
    """The parts with the lids where the picture shows them; lids: {side: {upper, lower}}."""
    for side, x in (lids or {}).items():
        face["eyes"][side].update(upper=rising(x["upper"]), lower=rising(x["lower"]))
    return face


def by_hand(row):
    """The parts from face.yaml, when no face was found (an animal, a robot): eyes [[left, top, right, bottom]] twice,
    from our left to our right, mouth [[x, y], ...] along the line between the lips, chin [x, y]; v is up here too."""
    eyes = {}
    boxes = sorted(row["eyes"], key=lambda b: b[0])
    for side, (a, top, b, low) in zip(("Right", "Left"), boxes):
        t = np.linspace(-1, 1, 9)
        x, mid, half = (a + b) / 2 + t * (b - a) / 2, (top + low) / 2, (top - low) / 2
        arch = half * np.sqrt(1 - t**2)
        lift = mid + half + 0.35 * (b - a)
        eyes[side] = {"upper": np.column_stack([x, mid + arch]), "lower": np.column_stack([x, mid - arch]),
                      "brow": np.column_stack([x[::2], np.full(5, lift)])}  # fmt: skip
    line = rising(row["mouth"])
    chin = np.asarray(row["chin"], float)
    lip = 0.12 * np.ptp(line[:, 0])
    ends = [b for box in boxes for b in (box[0], box[2])]
    return {"eyes": eyes, "mouth": line, "top": line[:, 1].max() + lip, "bottom": line[:, 1].min() - lip, "chin": chin,
            "nose": np.array([line[:, 0].mean(), (line[:, 1].mean() + boxes[0][1]) / 2]), "wide": 0.75 * (max(ends) - min(ends)), "ajar": 0.0}  # fmt: skip


def mouth_of(face):
    """(middle, half the width, line at u) of the mouth."""
    line = face["mouth"]
    a, b = line[0, 0], line[-1, 0]
    return (a + b) / 2, (b - a) / 2, lambda u: np.interp(u, line[:, 0], line[:, 1])


def drop(face):
    """How far the lower lip goes down in a wide open mouth."""
    middle, half, line = mouth_of(face)
    return float(min(0.5 * (line(middle) - face["chin"][1]), 1.0 * half))


def jaw(face, p, side):
    """How much of the way down each point goes with the jaw (0 to 1). side: -1 is below the line of the lips."""
    middle, half, line = mouth_of(face)
    u, v = p[:, 0], p[:, 1]
    x = (u - middle) / half
    lip = np.sqrt(np.clip(1 - x**2, 0, 1))
    long = max(1e-9, float(line(middle) - face["chin"][1]))
    down = (line(u) - v) / long
    broad = soft((1 - np.abs(u - middle) / (0.95 * face["wide"])) / 0.6)
    k = lip + (broad - lip) * soft(down / 0.7)
    return np.where(side < 0, k * (1 - soft((down - 1.05) / 0.8)), 0.0)


def knots(v, old, new):
    """Heights moved so that each of old lands on that of new, evenly between them (each a list of rows)."""
    out = np.zeros_like(v)
    for a, b, c, d in zip(old, old[1:], new, new[1:]):
        on = (v >= a) & (v < b)
        t = (v - a) / np.maximum(b - a, 1e-9)
        out = np.where(on, c + t * (d - c) - v, out)
    return out


def lids(eye, u):
    """(lower, upper, highest, lowest) of what moves at an eye, for each u; the lashes are inside."""
    up, low = np.interp(u, *eye["upper"].T), np.interp(u, *eye["lower"].T)
    a, b = eye["upper"][0, 0], eye["upper"][-1, 0]
    on = (u > a) & (u < b)
    tall = np.where(on, np.maximum(up - low, 0), 0.0)
    up, low = up + 0.12 * tall, low - 0.1 * tall
    wide = b - a
    brow = np.interp(u, *eye["brow"].T)
    high = up + np.clip(
        0.4 * (brow - up), 0.07 * wide, 0.3 * wide
    )  # the brow is no lid
    return low, np.maximum(up, low), high, low - 0.6 * wide, on


def shut_line(eye, n=15):
    """[(u, v)] where the lids meet, and how thick the lashes are drawn there: a shut eye is a line."""
    a, b = eye["upper"][0, 0], eye["upper"][-1, 0]
    u = np.linspace(a + 0.02 * (b - a), b - 0.02 * (b - a), n)
    low, up, *_ = lids(eye, u)
    x = np.linspace(-1, 1, n)
    return np.column_stack([u, low + 0.085 * (up - low)]), 0.05 * (b - a) * np.sqrt(1 - 0.9 * x**2)  # fmt: skip


def shapes(face, p, side):
    """{name: [(right, up, out)] for each point}. p: [(u, v)]; side: -1 for what is below the line of the lips."""
    u, v = np.asarray(p, float).T
    p = np.column_stack([u, v])
    zero = np.zeros(len(u))
    out = {}

    def put(name, du=zero, dv=zero, push=zero):
        out[name] = np.column_stack([du, dv, push])

    for word, s in SIDES.items():
        eye = face["eyes"][word]
        low, up, high, under, on = lids(eye, u)
        tall, wide = np.where(on, up - low, 0), np.ptp(eye["upper"][:, 0])
        centre = eye["upper"][:, 0].mean()
        old = [under, low, up, high]
        put(f"eyeBlink{word}", dv=np.where(on, knots(v, old, [under, low + 0.07 * tall, low + 0.1 * tall, high]), 0))  # fmt: skip
        put(f"eyeSquint{word}", dv=np.where(on, knots(v, old, [under, low + 0.28 * tall, up - 0.1 * tall, high]), 0))  # fmt: skip
        put(f"eyeWide{word}", dv=np.where(on, knots(v, old, [under, low - 0.05 * tall, up + 0.2 * tall, high]), 0))  # fmt: skip
        # the eye itself turns: what is drawn between the lids slides, the lids stay
        y = np.where(on, (v - (low + up) / 2) / np.maximum(tall / 2, 1e-9), 9)
        x = (u - centre) / (wide / 2)
        ball = np.where(on, np.clip(1 - y**2, 0, 1) * np.clip(1 - x**2, 0, 1), 0)
        most = float(tall.max()) if on.any() else 0.0
        put(f"eyeLookOut{word}", du=0.17 * s * wide * ball)
        put(f"eyeLookIn{word}", du=-0.17 * s * wide * ball)
        put(f"eyeLookUp{word}", dv=0.2 * most * ball)
        put(f"eyeLookDown{word}", dv=-0.2 * most * ball)
        brow = eye["brow"]
        clear = float(np.mean(brow[:, 1]) - np.max(eye["upper"][:, 1]))
        step = max(0.3 * clear, 0.12 * wide)
        inner = brow[0] if s > 0 else brow[-1]
        outer = brow[-1] if s > 0 else brow[0]
        free = soft(
            (v - up) / max(0.5 * clear, 1e-9)
        )  # the lid stays when the brow comes down

        def round_(c, r, wide=wide):
            return np.exp(-(((u - c[0]) / (r * wide)) ** 2) - ((v - c[1]) / (0.35 * wide)) ** 2)  # fmt: skip

        put(f"browDown{word}", du=-0.1 * s * step * round_(inner, 0.5), dv=-0.8 * step * free * np.maximum(round_(inner, 0.5), 0.6 * round_(brow.mean(0), 0.6)))  # fmt: skip
        put(f"browOuterUp{word}", dv=step * free * np.maximum(round_(outer, 0.45), 0.7 * round_(brow.mean(0), 0.5)))  # fmt: skip
        inside = out.get("browInnerUp", np.zeros((len(u), 3)))
        put("browInnerUp", dv=np.maximum(inside[:, 1], step * free * round_(inner, 0.5)))  # fmt: skip

    middle, half, line = mouth_of(face)
    level = line(u)
    x = (u - middle) / half
    lip = np.sqrt(np.clip(1 - x**2, 0, 1))
    j, far = jaw(face, p, side), drop(face)
    above = np.where(side > 0, lip * np.exp(-np.abs(v - level) / (0.35 * half)), 0)
    put("jawOpen", dv=-far * j + 0.07 * far * above, push=-0.12 * far * j)
    put("jawForward", push=0.22 * half * j)
    for word, s in SIDES.items():
        put(f"jaw{word}", du=0.22 * s * half * j)
    ring = soft(1 - np.hypot(x / 1.6, (v - level) / (1.1 * half)))
    put("mouthPucker", du=-0.45 * (u - middle) * ring, push=0.2 * half * ring)
    lips = np.where(side > 0, 1.0, -1.0) * lip * np.exp(-(((v - level) / (0.4 * half)) ** 2))  # fmt: skip
    put("mouthFunnel", du=-0.32 * (u - middle) * ring, dv=0.13 * half * lips, push=0.16 * half * ring)  # fmt: skip
    tall_up, tall_low = max(face["top"] - float(line(middle)), 0.08 * half), max(float(line(middle)) - face["bottom"], 0.08 * half)  # fmt: skip
    for word, s in SIDES.items():
        near = soft(0.5 + 0.8 * s * x)
        corner = np.array([middle + s * half, float(line(middle + s * half))])
        w = np.exp(-(((u - corner[0]) ** 2 + (v - corner[1]) ** 2) / (0.62 * half) ** 2))  # fmt: skip
        cheek = np.exp(-(((u - corner[0] - 0.35 * s * half) ** 2 + (v - corner[1] - 0.75 * half) ** 2) / (0.6 * half) ** 2))  # fmt: skip
        put(f"mouthSmile{word}", du=0.22 * s * half * w, dv=0.3 * half * w + 0.06 * half * cheek, push=0.1 * half * cheek)  # fmt: skip
        put(f"mouthFrown{word}", du=0.04 * s * half * w, dv=-0.26 * half * w)
        put(f"mouthStretch{word}", du=0.24 * s * half * w, dv=-0.05 * half * w)
        put(f"mouth{word}", du=0.25 * s * half * ring)
        put(f"mouthUpperUp{word}", dv=0.6 * tall_up * near * above)
        put(f"mouthLowerDown{word}", dv=np.where(side < 0, -0.6 * tall_low * near * lip * np.exp(-np.abs(v - level) / (0.4 * half)), 0))  # fmt: skip
    puff = sum(np.exp(-(((u - middle - 1.35 * s * half) ** 2 + (v - line(middle) - 0.1 * half) ** 2) / (0.6 * half) ** 2)) for s in (1, -1))  # fmt: skip
    put("cheekPuff", push=0.28 * half * puff)
    return out


def spoken(sheet, frames, fps, blinks=True):
    """[{name: value}] a frame from a time sheet of prod_lips.lip_sheet: soft from mouth to mouth, a blink now and then."""
    names = sorted({n for m in MOUTHS.values() for n in m})
    v = np.zeros((frames, len(names)))
    f = 0
    for d, n in sheet:
        for name, x in MOUTHS["xaiueo"[d - 1]].items():
            v[f : f + n, names.index(name)] = x
        f += n
    r = max(1, round(0.07 * fps))
    k = np.hanning(2 * r + 1)[1:-1] if r > 1 else np.ones(1)
    k /= k.sum()
    v = np.column_stack([np.convolve(np.pad(c, len(k) // 2, mode="edge"), k, "valid") for c in v.T])  # fmt: skip
    out = [dict(zip(names, map(float, row))) for row in v]
    if blinks:
        for i, row in enumerate(out):
            row.update(blink(i / fps))
    return out


def blink(t):
    """Both eyes, about every three seconds and never quite evenly."""
    k = max(np.exp(-(((t - at) / 0.055) ** 2)) for at in (n * 2.9 + 1.1 + 0.5 * np.sin(n * 2.3) for n in range(int(t / 2.9) + 2)))  # fmt: skip
    k = float(k) if k > 0.02 else 0.0
    return {"eyeBlinkLeft": k, "eyeBlinkRight": k}


SHOW = (  # what the reel shows without a voice: (seconds, values)
    (0.5, {}),
    (0.6, {"eyeBlinkLeft": 1, "eyeBlinkRight": 1}),
    (0.9, {"mouthSmileLeft": 1, "mouthSmileRight": 1, "eyeSquintLeft": 0.5, "eyeSquintRight": 0.5}),
    (0.9, {"jawOpen": 0.9, "browInnerUp": 1, "browOuterUpLeft": 1, "browOuterUpRight": 1, "eyeWideLeft": 1, "eyeWideRight": 1}),
    (0.9, {"browDownLeft": 1, "browDownRight": 1, "mouthFrownLeft": 1, "mouthFrownRight": 1}),
    (0.7, {"mouthPucker": 1}),
    (0.8, {"eyeLookOutLeft": 1, "eyeLookInRight": 1, "mouthSmileLeft": 0.8}),
    (0.7, {"jawOpen": 0.7, "mouthSmileLeft": 0.9, "mouthSmileRight": 0.9}),
    (0.5, {}),
)  # fmt: skip


def reel(fps):
    """[{name: value}] a frame: each of SHOW, held and changed softly."""
    out, before = [], {}
    for long, now in SHOW:
        n = round(long * fps)
        for i in range(n):
            t = float(soft(i / fps / 0.22))
            out.append({k: before.get(k, 0) * (1 - t) + now.get(k, 0) * t for k in {*before, *now}})  # fmt: skip
        before = now
    return out
