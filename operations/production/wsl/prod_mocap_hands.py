"""The hands of the people prod_mocap.py follows (HANDS=1): 21 points a hand, then finger bones.

Finding: MediaPipe's palm finder and hand model in the OpenCV model zoo (Apache 2.0), looked for
only where the body's wrists are, so a hand always belongs to a person and a side. Turning: the
palm turns the Hand bone, each finger bends about its own knuckles, within what a hand can do. A
hand that is not seen rests half open, and comes and goes softly.
"""

import itertools
import math

import numpy as np
import prod_retarget as rt

ZOO = "https://huggingface.co/opencv"
FILES = {
    "palm": ("palm_detection_mediapipe_2023feb.onnx",
             f"{ZOO}/palm_detection_mediapipe/resolve/233e619dcea1759bf6de707b9b904fe30881ea55/",
             "78ff51c38496b7fc8b8ebdb6cc8c1abb02fa6c38427c6848254cdaba57fcce7c"),
    "hand": ("handpose_estimation_mediapipe_2023feb.onnx",
             f"{ZOO}/handpose_estimation_mediapipe/resolve/4b2a0b446e5cf2f11fb6b2c7251091c035d2c1f7/",
             "db0898ae717b76b075d9bf563af315b29562e11f8df5027a1ef07b02bef6d81c"),
}  # fmt: skip

# the hand model's points: the wrist, then four a finger from the knuckle to the tip
FINGERS = (("Thumb", (1, 2, 3, 4)), ("Index", (5, 6, 7, 8)), ("Middle", (9, 10, 11, 12)),
           ("Ring", (13, 14, 15, 16)), ("Pinky", (17, 18, 19, 20)))  # fmt: skip
SEVEN = (0, 5, 9, 13, 17, 1, 2)  # those the palm finder gives, in its order
HAND_LINES = [(0, 1), (0, 5), (0, 17), (5, 9), (9, 13), (13, 17)] + [
    (a, b) for _n, p in FINGERS for a, b in itertools.pairwise(p)
]
SIDES = (("Left", 1), ("Right", -1))

# A hand at rest in the T: palm down, the thumb to the front (-y). In lengths from the wrist to the
# middle knuckle: where each finger starts (along the hand, to the thumb's side) and its three bones.
HAND = {
    "Thumb": (0.25, 0.28, (0.48, 0.36, 0.30)),
    "Index": (0.97, 0.26, (0.46, 0.27, 0.22)),
    "Middle": (1.0, 0.02, (0.51, 0.31, 0.23)),
    "Ring": (0.94, -0.20, (0.47, 0.30, 0.23)),
    "Pinky": (0.84, -0.40, (0.36, 0.21, 0.20)),
}
THUMB = (0.72, 0.60, -0.35)  # its way at rest: along, to the front, up
# how a hand hangs when nobody uses it: bends of the three bones, degrees
LOOSE = {"Thumb": (8, 10, 10), "Index": (15, 22, 10), "Middle": (20, 27, 13), "Ring": (25, 30, 14),
         "Pinky": (30, 30, 14)}  # fmt: skip


# ---------- finding the points ----------


def anchors():
    out = []
    for cells, each in ((24, 2), (12, 6)):
        for y in range(cells):
            for x in range(cells):
                out += [((x + 0.5) / cells, (y + 0.5) / cells)] * each
    return np.array(out)


ANCHORS = anchors()


def window(pic, middle, side, size):
    """A square of the picture (black outside it), and how many of its pixels one of ours is."""
    import cv2

    k = side / size
    m = np.array([[k, 0, middle[0] - side / 2], [0, k, middle[1] - side / 2]])
    way = cv2.INTER_AREA if k > 1 else cv2.INTER_LINEAR
    if k > 2:  # a warp skips pixels when it makes things this much smaller
        big = window(pic, middle, side, int(size * math.ceil(k)))
        return cv2.resize(big, (size, size), interpolation=way)
    return cv2.warpAffine(
        pic, m, (size, size), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    )


def find_palms(net, pic, middle, side):
    """[(7 points in the picture, how sure)] of the palms in a square of it, the surest first."""
    x = window(pic, middle, side, 192)[..., ::-1].astype(np.float32)[None] / 255
    got = net.run(None, {net.get_inputs()[0].name: x})
    boxes, score = sorted(got, key=lambda a: -a.shape[-1])
    score = 1 / (1 + np.exp(-np.clip(score[0, :, 0], -50, 50)))
    out = []
    for i in np.argsort(-score):
        if score[i] < 0.4 or len(out) > 3:
            break
        at = boxes[0, i, 4:18].reshape(7, 2) / 192 + ANCHORS[i]
        at = (at - 0.5) * side + middle
        if all(np.linalg.norm(at.mean(0) - o[0].mean(0)) > 0.1 * side for o in out):
            out.append((at, float(score[i])))
    return out


def region(seven):
    """The square the hand model wants: (middle, side, turn), the fingers up."""
    a = seven[2] - seven[0]
    turn = math.atan2(a[0], -a[1])
    c, s = math.cos(turn), math.sin(turn)
    back = np.array([[c, s], [-s, c]])
    p = seven @ back.T
    low, high = p.min(0), p.max(0)
    side = 3.0 * max(high - low)
    middle = (low + high) / 2 - [0, 0.4 * (high - low)[1]]
    return back.T @ middle, side, turn


def hand_points(net, pic, square):
    """(21 points in the picture, 21 x 3 in metres: x right, y down, z away; how sure, how much a
    right hand) of the hand in that square."""
    import cv2

    middle, side, turn = square
    if not 8 < side < 1e5:
        return None
    c, s, k = math.cos(turn), math.sin(turn), side / 224
    r = np.array([[c, -s], [s, c]])
    m = np.column_stack([r * k, middle - r @ [112 * k, 112 * k]])
    big = 1 if k <= 1 else min(4, math.ceil(k))  # sampled finely, then made small
    n = 224 * big
    x = cv2.warpAffine(
        pic,
        m @ np.diag([1 / big, 1 / big, 1]),
        (n, n),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
    )
    if big > 1:
        x = cv2.resize(x, (224, 224), interpolation=cv2.INTER_AREA)
    x = x[..., ::-1].astype(np.float32)[None] / 255
    flat, sure, right, world = net.run(None, {net.get_inputs()[0].name: x})
    xy = flat.reshape(21, 3)[:, :2] @ m[:, :2].T + m[:, 2]
    world = world.reshape(21, 3).astype(float)
    world[:, :2] = world[:, :2] @ r.T
    return xy, world, float(sure[0, 0]), float(right[0, 0])


def body_size(p):
    """About half a metre in the picture, from the body's points."""
    d = [np.linalg.norm(p[a, :2] - p[b, :2]) for a, b in ((11, 23), (12, 24), (11, 12))]
    long = max(np.ptp(p[:, 0]), np.ptp(p[:, 1]))
    return max(d[0], d[1], 1.3 * d[2], 0.2 * long, 1.0)


def fits(got, p, s, size):
    """Whether the hand found is this person's, on this side: at the wrist, of the right size."""
    xy, _world, sure, right = got
    if sure < 0.6 or (right if s == 0 else 1 - right) > 0.8:
        return False
    wrists = [p[15 + i, :2] for i in (0, 1)]
    away = [np.linalg.norm(xy[0] - w) for w in wrists]
    span = np.linalg.norm(xy[9] - xy[0])
    return away[s] < 0.4 * size and 0.02 * size < span < 0.4 * size


def follow_hands(frames, people, palm, hand, here=None):
    """The hands on every frame. people: [f, 33, 4] of each person in the frames' own pixels.
    here: [f] of each person, where that person is in sight (the points between are made up).
    For each person (points [f, 2, 21, 2], metres [f, 2, 21, 3], seen [f, 2])."""
    n = len(people[0])
    out = [
        (np.zeros((n, 2, 21, 2)), np.zeros((n, 2, 21, 3)), np.zeros((n, 2), bool))
        for _ in people
    ]
    last = {}
    for f, pic in enumerate(frames):
        if f >= n:
            break
        found = {}
        for who, flat in enumerate(people):
            if here is not None and not here[who][f]:
                continue
            p = flat[f]
            size = body_size(p)
            for s in (0, 1):
                got = None
                if (who, s) in last:
                    got = hand_points(hand, pic, region(last[who, s][list(SEVEN)]))
                    if got and not fits(got, p, s, size):
                        got = None
                if got is None and p[15 + s, 3] > 0.2:
                    got = look_for(pic, p, s, size, palm, hand)
                if got is not None:
                    found[who, s] = got
        drop_twice(found, people, f)
        last = {k: v[0] for k, v in found.items()}
        for (who, s), got in found.items():
            out[who][0][f, s], out[who][1][f, s], out[who][2][f, s] = (
                got[0],
                got[1],
                True,
            )
    return out


def look_for(pic, p, s, size, palm, hand):
    """A hand near a wrist: where the palm finder says, else where the arm points."""
    tips = p[[17 + s, 19 + s], :2].mean(0)
    near = (p[15 + s, :2] + tips) / 2
    tries = [
        region(at) for at, _sure in find_palms(palm, pic, near, max(1.0 * size, 32))
    ]
    way = tips - p[15 + s, :2]
    if np.linalg.norm(way) > 1:
        tries.append(
            (p[15 + s, :2] + 1.2 * way, 0.62 * size, math.atan2(way[0], -way[1]))
        )
    good = []
    for square in tries:
        got = hand_points(hand, pic, square)
        if got and fits(got, p, s, size):
            good.append(
                (got[2] - np.linalg.norm(got[0][0] - p[15 + s, :2]) / size, got)
            )
    return max(good, key=lambda g: g[0])[1] if good else None


def drop_twice(found, people, f):
    """One hand is not two: it stays with the wrist it is nearer to."""
    keys = list(found)
    for i, a in enumerate(keys):
        for b in keys[i + 1 :]:
            if a not in found or b not in found:
                continue
            pa, pb = found[a][0], found[b][0]
            span = max(np.ptp(pa, 0).max(), np.ptp(pb, 0).max())
            if np.linalg.norm(pa - pb, axis=1).mean() < 0.25 * span:
                far = {
                    k: np.linalg.norm(found[k][0][0] - people[k[0]][f, 15 + k[1], :2])
                    for k in (a, b)
                }
                del found[max(far, key=far.get)]


# ---------- from points to finger bones ----------


def finger_bones(bones):
    """The skeleton with three bones a finger on each hand, named as Mixamo names them."""
    out = [dict(b) for b in bones]
    at = {b["name"]: i for i, b in enumerate(out)}
    for word, sign in SIDES:
        h = at[f"{word}Hand"]
        start = out[h]["head"]
        long = float(np.linalg.norm(out[h]["tail"] - start))
        for name, _points in FINGERS:
            along, front, parts = HAND[name]
            p = start + long * np.array([sign * along, -front, 0])
            way = rest_way(name, sign)
            up = h
            for k, part in enumerate(parts):
                out.append({"name": f"{word}Hand{name}{k + 1}", "parent": up, "head": p, "tail": p + part * long * way})  # fmt: skip
                up, p = len(out) - 1, p + part * long * way
    return out


def finger_names():
    return [f"{word}Hand{name}{k}" for word, _s in SIDES for name, _p in FINGERS for k in (1, 2, 3)]  # fmt: skip


def rest_way(name, sign):
    v = (THUMB[0], -THUMB[1], THUMB[2]) if name == "Thumb" else (1.0, 0, 0)
    return rt.unit(np.array([sign * v[0], v[1], v[2]]))


def palm_turn(w, sign):
    """How the palm is turned from the T, from the points of a hand with z up: [f, 3, 3]."""
    along = rt.unit(w[:, 9] - w[:, 0])
    side = w[:, 5] - w[:, 17]  # to the thumb's side
    x = sign * along
    y = -rt.unit(side - along * np.sum(side * along, 1, keepdims=True))
    return np.stack([x, y, np.cross(x, y)], -1)


def turn_vector(m):
    """A turn as one arrow: its axis, as long as its angle (under half a round)."""
    c = np.clip((np.trace(m) - 1) / 2, -1, 1)
    v = np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]])
    long = np.linalg.norm(v)
    angle = math.atan2(long / 2, c)
    if long > 1e-6:
        return v / long * angle
    if c > 0:
        return np.zeros(3)
    i = int(np.argmax(np.diag(m)))  # exactly half a round
    a = m[i] + np.eye(3)[i]
    return a / np.linalg.norm(a) * math.pi


def turn_matrix(v):
    long = float(np.linalg.norm(v))
    return rt.axis_turn(v / long, long) if long > 1e-9 else np.eye(3)


def capped(m, most):
    v = turn_vector(m)
    long = np.linalg.norm(v)
    return m if long <= most else turn_matrix(v / long * most)


def loose(sign):
    """The arrows [15, 3] of a hand nobody uses."""
    out = []
    for name, _points in FINGERS:
        axis = bend_axis(name, sign)
        out += [axis * math.radians(d) for d in LOOSE[name]]
    return np.array(out)


def bend_axis(name, sign):
    """What a finger closes about in the T."""
    if name != "Thumb":
        return np.array([0, float(sign), 0])
    way = rest_way(name, sign)
    # the thumb folds across the palm
    return rt.unit(np.cross(way, np.array([sign * 0.3, 0.5, -0.8])))


def finger_turns(w, palm, sign):
    """How each finger bone is turned against the one before it, as arrows: [f, 15, 3]."""
    most = math.radians
    y = np.array([0, float(sign), 0])
    out = np.zeros((len(w), 15, 3))
    for f in range(len(w)):
        q = w[f] @ palm[f]  # the points as if the hand lay in the T
        for n, (name, p) in enumerate(FINGERS):
            ways = [rt.unit(q[b] - q[a]) for a, b in itertools.pairwise(p)]
            if name == "Thumb":
                at, rest = np.eye(3), rest_way(name, sign)
                for k, way in enumerate(ways):
                    step = capped(
                        rt.align(at @ rest, way), most((60, 65, 80)[k])
                    )  # in the hand
                    out[f, k] = turn_vector(at.T @ step @ at)
                    at = step @ at
                continue
            close = math.atan2(-ways[0][2], sign * ways[0][0])
            close = float(np.clip(close, most(-30), most(100)))
            apart = math.asin(np.clip(sign * ways[0][1], -1, 1)) * max(
                0.0, math.cos(close)
            )
            apart = float(np.clip(apart, most(-25), most(25)))
            at = rt.axis_turn(y, close) @ rt.axis_turn(np.array([0, 0, 1.0]), apart)
            out[f, 3 * n] = turn_vector(at)
            for k in (1, 2):
                way = at.T @ ways[k]
                bend = math.atan2(-way[2], sign * way[0])
                bend = float(np.clip(bend, 0, most((0, 112, 85)[k])))
                out[f, 3 * n + k] = y * bend
                at = at @ rt.axis_turn(y, bend)
    return out


def share(seen, fps, gap=0.4, soft=0.3):
    """How much of the hand found is used on each frame (0-1): short gaps are bridged, a hand
    seen for a moment only is no hand, and it comes and goes softly."""
    n = len(seen)
    on = seen.copy()
    for value, least in ((False, gap), (True, 0.15)):
        edges = np.flatnonzero(np.diff(np.r_[-1, on.astype(int), -1]))
        for a, b in itertools.pairwise(edges):
            inside = a > 0 and b < n
            if (
                on[a] == value
                and b - a < least * fps
                and (inside or (value and b - a < n))
            ):
                on[a:b] = not value
    # how many frames to the nearest one without the hand
    i = np.arange(n)
    before = np.maximum.accumulate(np.where(on, -n, i))
    after = np.minimum.accumulate(np.where(on, 2 * n, i)[::-1])[::-1]
    far = np.minimum(i - before, after - i)
    x = np.clip(far / max(1.0, soft * fps), 0, 1)
    return x * x * (3 - 2 * x)


def steady(world, seen, fps, seconds, smooth, fill):
    """The points of one hand without holes and jumps. A hand's bones keep their length, so its
    size is taken out first."""
    w = np.stack([world[..., 0], world[..., 2], -world[..., 1]], -1)
    w = w - w[:, :1]
    w = w / np.maximum(np.linalg.norm(w[:, 9], axis=1), 1e-6)[:, None, None]
    w = fill(w, seen)
    if len(w) > 2:  # one wrong frame between two right ones
        w[1:-1] = np.median(np.stack([w[:-2], w[1:-1], w[2:]]), 0)
    return smooth(w, fps, seconds)


def add_hands(bones, turns, got, fps, seconds, smooth, fill):
    """(the skeleton with fingers, its turns, how much each hand is used [f, 2])."""
    more = finger_bones(bones)
    at = {b["name"]: i for i, b in enumerate(more)}
    n = len(turns)
    out = np.tile(np.eye(3), (n, len(more), 1, 1))
    out[:, : len(bones)] = turns
    use = np.zeros((n, 2))
    _points, world, seen = got
    for s, (word, sign) in enumerate(SIDES):
        hand, fore = at[f"{word}Hand"], at[f"{word}ForeArm"]
        rest = loose(sign)
        arrows = np.tile(rest, (n, 1, 1))
        if seen[:, s].sum() >= 3:
            use[:, s] = share(seen[:, s], fps)
        if use[:, s].any():
            w = steady(world[:, s], seen[:, s], fps, seconds, smooth, fill)
            palm = palm_turn(w, sign)
            found = smooth(finger_turns(w, palm, sign), fps, seconds)
            k = use[:, s, None, None]
            arrows = found * k + rest * (1 - k)
            twist = np.zeros(n)
            on = np.r_[0, (use[:, s] > 0).astype(int), 0]
            for a, b in np.flatnonzero(np.diff(on)).reshape(-1, 2):
                # each time the hand is there by itself: what came before says nothing about it
                way = np.unwrap(
                    [roll(out[f, fore], palm[f], sign) for f in range(a, b)]
                )
                way -= 2 * math.pi * np.round(np.median(way) / (2 * math.pi))
                twist[a:b] = np.clip(way, -math.pi / 2, math.pi / 2) * use[a:b, s]
                for f in range(a, b):
                    out[f, hand] = soft_blend(out[f, hand], palm[f], use[f, s])
            # half of the palm's roll is the forearm's: a wrist alone would wring the skin
            twist = smooth(twist / 2, fps, seconds)
            for f in range(n):
                along = out[f, fore] @ np.array([1.0, 0, 0])
                out[f, fore] = rt.axis_turn(along, twist[f]) @ out[f, fore]
        for i, (name, _p) in enumerate(FINGERS):
            up = hand
            for k in range(3):
                me = at[f"{word}Hand{name}{k + 1}"]
                for f in range(n):
                    out[f, me] = out[f, up] @ turn_matrix(arrows[f, 3 * i + k])
                up = me
    return more, out, use


def soft_blend(a, b, t):
    """From turn a to turn b by the shortest way."""
    return a @ turn_matrix(turn_vector(a.T @ b) * t)


def roll(fore, hand, sign):
    """How far the hand is rolled about the forearm."""
    x = np.array([float(sign), 0, 0])
    m = fore.T @ hand
    m = rt.align(m @ x, x) @ m
    return math.atan2(m[2, 1], m[1, 1])
