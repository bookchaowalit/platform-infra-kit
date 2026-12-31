"""The big-headed body of prod ai stickman (style: chibi) and its simple face: small dark eyes with a
glint, thick brows, a mouth of one line, pink cheeks and ears (a part of prod_stickman_blend.py, which
runs inside Blender). What it feels is in prod_stickman_feel.py. The head looks along x, its left is y."""

import math
from itertools import pairwise

import bmesh
import prod_stickman_being as beings
import prod_stickman_face as faces
import prod_stickman_feel as feel
import prod_stickman_looks as looks
import prod_stickman_scary as scary
from mathutils import Vector as V
from prod_stickman_stage import ball, empty, linear, material, put

SKULL = faces.SKULL
SIZES = {  # along and across, up, how big the head is, as in prod_stickman_body.py
    "adult": (0.97, 0.78, 1.3),
    "child": (0.74, 0.56, 1.14),
    "teen": (0.88, 0.69, 1.24),
    "elder": (0.94, 0.74, 1.27),
    "big": (1.2, 0.8, 1.36),
    "tall": (0.97, 0.94, 1.3),
}
ARM = 0.345  # each half of an arm: it has to come around the head
EYES = (0.084, -0.036)  # aside, up
GLASSES = (0.084, -0.036, 0.072, 0.285)  # the same, radius, ahead
WIDE, HIGH = 0.027, 0.036  # half an eye
NONE = (0.001,) * 3
APART = {
    "hug": 1.15,
    "shake": 1.55,
    "highfive": 1.6,
    "push": 1.5,
}  # how far two stand from each other when they touch
COVER = {"long", "bob"}  # hair over the ears


def mixed(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def beam(name, m, points, r, thin=0.35):
    """A round stroke through points that ends in thinner tips."""

    def build(bm):
        rows, last = [], len(points) - 1
        for i, p in enumerate(points):
            way = (V(points[min(i + 1, last)]) - V(points[max(i - 1, 0)])).normalized()
            a = way.cross(V((1, 0, 0))).normalized()
            b = way.cross(a)
            k = r * (thin + (1 - thin) * math.sin(math.pi * i / last) ** 0.6)
            rows.append([bm.verts.new(V(p) + (a * math.cos(t) + b * math.sin(t)) * k) for t in (j * math.pi / 5 for j in range(10))])  # fmt: skip
        for x, y in pairwise(rows):
            for j in range(10):
                bm.faces.new((x[j], x[(j + 1) % 10], y[(j + 1) % 10], y[j]))
        bm.faces.new(rows[0][::-1])
        bm.faces.new(rows[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return put(faces.mesh_of(name, m, build), name=name)


def bow(name, m, wide, high, r):
    """An arch in the plane of the face."""
    ts = [i / 12 * 2 - 1 for i in range(13)]
    return beam(name, m, [(0, wide * t, high * (1 - t * t)) for t in ts], r)


def plate(name, m, edge):
    def build(bm):
        bm.faces.new([bm.verts.new((0, *edge(k * math.pi / 20))) for k in range(40)])

    return put(faces.mesh_of(name, m, build), name=name)


def on_skull(o, y, z, over=0.0, r=SKULL, shape="ball"):
    """Laid on the ball of the head; its own x then points away from it. shape: of a head that is no ball."""
    if shape != "ball":
        d = 0.02

        def at(a, b):
            return V((beings.ahead(shape, a / r, b / r) * r, a, b))

        n = (at(y + d, z) - at(y - d, z)).cross(at(y, z + d) - at(y, z - d)).normalized()  # fmt: skip
        o.location = at(y, z) + n * over
        o.rotation_euler = (0, -math.asin(max(-1.0, min(1.0, n.z))), math.atan2(n.y, n.x))  # fmt: skip
        return
    x = math.sqrt(max(0.0, r * r - y * y - z * z))
    k = (r + over) / r
    o.location = (x * k, y * k, z * k)
    o.rotation_euler = (0, -math.asin(z / r), math.atan2(y, x))


def spot(name, m, y, z, half, head, over=0.0, thick=0.004, shape="ball"):
    o = ball(1, m, name=name)
    o.scale = (thick, *half)
    on_skull(o, y, z, over, shape=shape)
    o.parent = head
    return o


class Face:
    def __init__(self, head, skin, col, clothes, being=None, ground=None):
        """being: what prod_stickman_being.py read; ground: the mesh that its mouth lies on."""
        shape = self.shape = being["head"] if being else "ball"
        ink = material("ink", (0.01, 0.01, 0.012), 0.3)
        white = material("glint_eye", (0.95, 0.95, 0.94), 0.25)
        glint = material("glint", (1, 1, 1), 0.3, 1.0)
        pink = material("heart", (0.85, 0.03, 0.12), 0.35)
        rose = material("blush", mixed(col, (0.95, 0.25, 0.22), 0.3), 0.8)
        on = {x["kind"] for x in clothes.get("wear", [])}
        self.eyes, self.moving = [], []
        for side, lr in ((1, "l"), (-1, "r")):
            y, z = side * EYES[0], EYES[1]
            rim = spot(f"rim_{lr}", ink, y, z, (0.053, 0.062), head, shape=shape)
            ball_ = spot(f"eyeball_{lr}", white, y, z, (0.05, 0.059), head, 0.003, shape=shape)  # fmt: skip
            at = empty(f"eye_{lr}")
            at.parent = head
            dot = ball(1, ink, name=f"pupil_{lr}")
            shine = [ball(1, glint, (0.009, 0.009, 0.016), f"glint_{lr}"), ball(1, glint, (0.009, -0.009, -0.016), f"glint_{lr}_small")]  # fmt: skip
            love = plate(f"heart_{lr}", pink, lambda a: tuple(0.055 * v for v in faces.heart(a)))  # fmt: skip
            love.location.x = 0.008
            arch = bow(f"ink_shut_{lr}", ink, 0.036, 0.026, 0.0085)
            lid = bow(f"ink_lid_{lr}", ink, 0.043, 0.006, 0.008)
            for o in (dot, *shine, love, arch, lid):
                o.parent = at
            brow = bow(f"ink_brow_{lr}", ink, 0.04, 0.011, 0.0085)
            cheek = spot(f"cheek_{lr}", rose, side * 0.146, -0.098, (0.034, 0.019), head, shape=shape)  # fmt: skip
            brow.parent = head
            self.eyes.append((side, at, dot, shine, love, arch, lid, brow, cheek, rim, ball_))  # fmt: skip
            self.moving += [at, dot, *shine, love, arch, lid, brow, cheek, rim, ball_]
            if (not being or being["ears"] == "human") and clothes.get("hair", {}).get("kind") not in COVER and not on & {"headphones", "helmet"}:  # fmt: skip
                ear = ball(1, skin, (-0.005, side * 0.268, -0.055), f"ear_{lr}")
                ear.scale, ear.rotation_euler = (0.028, 0.04, 0.05), (0, 0, side * -0.35)  # fmt: skip
                inner = ball(1, rose, (0.02, side * 0.284, -0.055), f"blush_ear_{lr}")
                inner.scale, inner.rotation_euler = (0.01, 0.014, 0.024), (0, 0, side * -0.35)  # fmt: skip
                ear.parent = inner.parent = head
        own = [x["color"] for x in clothes.get("wear", []) if x["kind"] == "tired" and x["color"] != looks.WEAR["tired"]]  # fmt: skip
        tired = material("blush_tired", linear(own[0]) if own else mixed(col, (0.2, 0.1, 0.32), 0.38), 0.8)  # fmt: skip
        self.bags = [spot(f"tired_{s}", tired, s * EYES[0], EYES[1] - 0.05, (0.038, 0.02), head, shape=shape) for s in (1, -1)]  # fmt: skip
        self.tired = "tired" in on
        self.moving += self.bags
        skull = put(ground) if ground else faces.round_("mouth_ground", glint, SKULL)
        skull.parent, skull.hide_render = head, True
        colours = {"line": ink, "hole": material("mouth", (0.2, 0.015, 0.025), 0.7),
                   "tongue": material("tongue", (0.8, 0.16, 0.17), 0.6), "teeth": material("tooth", (0.96, 0.96, 0.94), 0.3)}  # fmt: skip
        odd = being or {}
        self.odd = scary.Eyes(self, being) if "eyes" in odd else None
        self.maw = scary.Maw(being, skull, head) if "maw" in odd else None
        self.pale = bool(self.odd or self.maw)  # no pink cheeks
        self.mouth = {}
        for i, (k, m) in enumerate(colours.items()):
            layer = faces.Layer(f"mouth_{k}", m, skull, 0.0025 + 0.0016 * i)
            layer.o.parent, layer.o.location.z = head, -0.122
            self.mouth[k] = layer
            if self.maw and self.maw.kind == "none":
                layer.o.hide_render = True
        if self.maw and self.maw.over:
            self.mouth["maw"] = self.maw.over

    def put(self, face, shut, gaze):
        """face: the numbers of prod_stickman_feel; gaze: (aside, up) of the eyes, -1 to 1."""
        x = dict(zip(feel.NAMES, face))
        shut = max(0.0, min(1.0, shut))
        half = min(1.12, x["open"] / 0.8) * (1 - 0.35 * x["low"])
        stare = max(0.0, min(1.0, (x["open"] - 1.02) / 0.05)) * (1 - shut)
        loving, closed = x["heart"] > 0.5, shut > 0.72
        for side, at, dot, shine, love, arch, lid, brow, cheek, rim, ground in self.eyes:  # fmt: skip
            on_skull(at, side * EYES[0] + 0.016 * gaze[0], EYES[1] + 0.014 * gaze[1], 0.004, shape=self.shape)  # fmt: skip
            big = 0.72 + 0.28 * min(1.4, x["pupil"])
            high = max(0.14, half * (1 - shut))
            here = not (closed or loving)
            dot.scale = (0.005, WIDE * big, HIGH * big * high) if here else NONE
            dot.location.z = -0.4 * HIGH * (1 - min(1.0, high))
            for o, r, z in zip(shine, (0.0095, 0.0055), (0.4, -0.4)):
                # in the dark of the eye, also under a heavy lid
                r *= 0.55 + 0.45 * min(1.0, high)
                o.location.z = dot.location.z + z * HIGH * big * high
                o.scale = (0.003, r * big, r * big * 1.15) if here and high > 0.45 else NONE  # fmt: skip
            love.scale = (1, 1, 1) if loving and not closed else NONE
            joy = x["joy"] > 0.5
            arch.scale = (1, 1, 1 if joy else -0.55) if closed else NONE
            arch.location.z = -0.01 if joy else 0.0
            heavy = here and high < 0.8 and shut < 0.3
            lid.scale = (1, 1, 1) if heavy else NONE
            lid.location = (0.005, 0, dot.location.z + HIGH * big * high * 0.92)
            lid.rotation_euler = (side * x["slant"], 0, 0)
            for o, k in ((rim, 0.0085), (ground, 0.0)):
                shown = stare > 0.02 and not closed
                o.scale = (0.004, 0.046 * stare + k, 0.055 * stare + k) if shown else NONE  # fmt: skip
            up = EYES[1] + 0.074 + 0.7 * x["lift"] + 0.018 * x["odd"] * side
            on_skull(brow, side * (EYES[0] + 0.004), up, 0.004, shape=self.shape)
            brow.rotation_euler.x = side * x["brow"] + 0.12 * x["odd"]
            k = 0.85 + 0.35 * x["blush"]
            cheek.scale = (0.004, 0.034 * k, 0.019 * k) if not self.pale else NONE
        if self.odd:
            self.odd.put(self, x, shut)
        weary = self.tired or x["open"] < 0.36
        for o in self.bags:
            o.scale = (
                (0.004, 0.038, 0.02) if weary and not closed and not self.pale else NONE
            )
        x |= {"wide": 0.68 * x["wide"], "teeth": 0.38 if x["teeth"] > 0.8 else 0.0}
        shapes = feel.mouth(self.maw.feel(x) if self.maw else x)
        w, c, s, top, low = shapes["hole"]
        shapes["line"] = (w + 0.009, c, s, top + 0.0082, low - 0.0082)
        for name, layer in self.mouth.items():
            for key, v in zip(layer.keys, shapes.get(name, ())):
                key.value = v
        if self.maw:
            self.maw.put(shapes)

    def key(self, frame):
        for layer in self.mouth.values():
            for key in layer.keys:
                key.keyframe_insert("value", frame=frame)


def reached(goal, neck, spine, aside, size):
    """(where a hand goes that was meant for a small head, how much longer the arm is for it): the same
    spot of the big one, or beside it, never in it. aside: the way out on the side of that hand. All in
    metres of the body before it is given its size."""
    wide, high, big = size
    was, now = neck + spine * 0.24, neck + spine * 0.24 * big / high
    grown = V((big / wide, big / wide, big / high))
    d = goal - was
    near = 1 - max(0.0, min(1.0, (d.length - 0.3) / 0.22))
    near = near * near * (3 - 2 * near)
    there = now + V([a * b for a, b in zip(d, grown)])
    goal = goal.lerp(there, near)
    top = now.z + 0.12
    if goal.z > top:  # no arm is longer than the head is high
        goal.z = top + 0.25 * (goal.z - top)
    room = grown * SKULL + V((0.075, 0.075, 0.075))
    e = V([a / b for a, b in zip(goal - now, room)])
    if e.length < 1:  # out of it, level
        flat = V((e.x, e.y, 0)) + V((aside.x, aside.y, 0)) * 0.12
        flat = flat.normalized() * math.sqrt(max(0.0, 1 - e.z * e.z))
        goal = V((now.x + flat.x * room.x, now.y + flat.y * room.y, goal.z))
    up = max(0.0, min(1.0, (goal.z - neck.z) / 0.4))
    return goal, 0.11 * up * up * (3 - 2 * up)


# Where the hair ends, for each way around the head from the face (0) to the back (pi), as angles over
# the middle of the head. One row: both sides alike; two: the left side and the right one.
SIDE = [(0.98, 0.16), (1.09, -0.2), (1.2, -0.24), (1.34, -0.16), (1.74, -0.14), (1.98, -0.36), (2.4, -0.6), (math.pi, -0.66)]  # fmt: skip
LOW = [
    (0.96, 0.1),
    (1.1, -0.5),
    (1.24, -0.86),
    (1.7, -0.9),
    (math.pi, -0.9),
]  # over the ears
CURTAIN = [(0.0, 0.86), (0.16, 0.7), (0.45, 0.52), (0.75, 0.36)]
SWEPT = ([(0.0, 0.62), (0.3, 0.74), (0.46, 0.8), (0.6, 0.62), (0.8, 0.4)], [(0.0, 0.62), (0.3, 0.5), (0.58, 0.4), (0.8, 0.32)])  # fmt: skip
UP = [(0.0, 0.66), (0.4, 0.62), (0.75, 0.44)]
ENDS = {
    "short": (SWEPT[0] + SIDE, SWEPT[1] + SIDE),
    "ponytail": (SWEPT[0] + SIDE, SWEPT[1] + SIDE),
    "bun": (CURTAIN + SIDE, CURTAIN + SIDE),
    "long": (CURTAIN + LOW, CURTAIN + LOW),
    "bob": (SWEPT[0] + LOW, SWEPT[1] + LOW),
    "spiky": (UP + SIDE, UP + SIDE),
    "curly": (UP + SIDE, UP + SIDE),
}


def along(points, t):
    """A smooth line through points, without waves of its own."""
    n = len(points)
    i = max(0, min(n - 2, sum(t >= x for x, _ in points) - 1))

    def slope(j):
        if j in (0, n - 1):
            return 0.0
        (a, u), (b, v), (c, w) = points[j - 1 : j + 2]
        p, q = (v - u) / (b - a), (w - v) / (c - b)
        return 0.0 if p * q <= 0 else 2 * p * q / (p + q)

    (a, u), (b, v) = points[i], points[i + 1]
    d = b - a
    k = max(0.0, min(1.0, (t - a) / d))
    return (u * (2 * k**3 - 3 * k**2 + 1) + d * slope(i) * (k**3 - 2 * k**2 + k)
            + v * (3 * k**2 - 2 * k**3) + d * slope(i + 1) * (k**3 - k**2))  # fmt: skip


def ends(kind, turn):
    low = along(ENDS[kind][0 if turn >= 0 else 1], abs(turn))
    if kind == "spiky" and abs(turn) < 0.9:
        low += 0.13 * abs((turn / 0.3 + 0.5) % 1 * 2 - 1) - 0.07
    if kind == "curly":
        low += 0.05 * math.cos(turn * 14)
    return low


def out_to(up, turn):
    """How far the hair is from the middle of the head."""
    r = 0.288 + 0.03 * max(0.0, math.sin(up)) ** 2
    if abs(turn) > 1.6:  # fuller at the back
        r += 0.012 * math.cos(up) * (abs(turn) - 1.6) / 1.54
    return r


def on_hair(up, turn, over=0.0):
    r = out_to(up, turn) + over
    return V((r * math.cos(up) * math.cos(turn) - 0.006, r * math.cos(up) * math.sin(turn), r * math.sin(up)))  # fmt: skip


def cap(kind, m, under=False):
    """All of the hair as one piece with a smooth edge, a little thick where it ends.
    under: flat, for a hat over it."""
    around, down = 160, 18

    def build(bm):
        top = bm.verts.new(on_hair(math.pi / 2, 0))
        rows = []
        for j in range(1, down + 4):
            row = []
            for i in range(around):
                turn = (i / around * 2 - 1) * math.pi
                low = ends(kind, turn)
                k = min(1.0, j / down)
                up = math.pi / 2 + (low - math.pi / 2) * k
                over = 0.0
                if j >= down:  # round the edge and under it
                    over = (0.0, -0.007, -0.018, -0.04)[j - down]
                    up += (0.0, -0.016, -0.016, 0.02)[j - down]
                spot = on_hair(up, turn, over)
                if under:  # as near to the skull as it goes
                    spot = spot.normalized() * min(spot.length, 0.279 + min(0.0, over))
                row.append(bm.verts.new(spot))
            rows.append(row)
        for i in range(around):
            bm.faces.new((top, rows[0][i], rows[0][(i + 1) % around]))
            for a, b in pairwise(rows):
                bm.faces.new((a[i], b[i], b[(i + 1) % around], a[(i + 1) % around]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return put(faces.mesh_of("hair", m, build), name="hair")


def light(m):
    """The soft bright band on the hair, on the side the light comes from: a piece of the same shape."""
    rows, last = 5, 24

    def build(bm):
        grid = []
        for i in range(last + 1):
            k = i / last
            half = 0.05 * math.sin(math.pi * k) ** 0.6 + 0.001
            turn, mid = -0.2 - 0.95 * k, 1.02 - 0.1 * math.sin(math.pi * k)
            grid.append([bm.verts.new(on_hair(mid + half * (2 * j / rows - 1), turn, 0.0025)) for j in range(rows + 1)])  # fmt: skip
        for a, b in pairwise(grid):
            for j in range(rows):
                bm.faces.new((a[j], b[j], b[j + 1], a[j + 1]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    return put(faces.mesh_of("glint_hair", m, build), name="glint_hair")


def hairdo(kind, col, m, hat_on, drawn):
    """The hair of a big head, but for what hangs or stands out of it."""
    out = [cap(kind, m, hat_on)]
    if drawn and not hat_on and kind not in ("curly", "spiky"):
        out.append(light(material("glint_hair", mixed(col, (1, 1, 1), 0.13), 0.5)))
    return out
