"""The big-headed body of prod ai stickman (style: chibi) and its simple face: small dark eyes with a
glint, thick brows, a mouth of one line, pink cheeks and ears (a part of prod_stickman_blend.py, which
runs inside Blender). What it feels is in prod_stickman_feel.py. The head looks along x, its left is y."""

import math
from itertools import pairwise

import bmesh
import bpy
import prod_stickman_face as faces
import prod_stickman_feel as feel
import prod_stickman_looks as looks
from mathutils import Vector as V
from prod_stickman_stage import ball, empty, linear, material, put

SKULL = faces.SKULL
SIZES = {  # along and across, up, how big the head is, as in prod_stickman_body.py
    "adult": (0.95, 0.66, 1.5),
    "child": (0.72, 0.48, 1.3),
    "teen": (0.86, 0.58, 1.42),
    "elder": (0.92, 0.62, 1.45),
    "big": (1.2, 0.68, 1.55),
    "tall": (0.95, 0.8, 1.5),
}
ARM = 0.345  # each half of an arm: it has to come around the head
EYES = (0.094, -0.004)  # aside, up
GLASSES = (0.094, -0.004, 0.076, 0.285)  # the same, radius, ahead
WIDE, HIGH = 0.027, 0.042  # half an eye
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


def on_skull(o, y, z, over=0.0, r=SKULL):
    """Laid on the ball of the head; its own x then points away from it."""
    x = math.sqrt(max(0.0, r * r - y * y - z * z))
    k = (r + over) / r
    o.location = (x * k, y * k, z * k)
    o.rotation_euler = (0, -math.asin(z / r), math.atan2(y, x))


def spot(name, m, y, z, half, head, over=0.0, thick=0.004):
    o = ball(1, m, name=name)
    o.scale = (thick, *half)
    on_skull(o, y, z, over)
    o.parent = head
    return o


class Face:
    def __init__(self, head, skin, col, clothes):
        ink = material("ink", (0.01, 0.01, 0.012), 0.3)
        white = material("glint_eye", (0.95, 0.95, 0.94), 0.25)
        glint = material("glint", (1, 1, 1), 0.3, 1.0)
        pink = material("heart", (0.85, 0.03, 0.12), 0.35)
        rose = material("blush", mixed(col, (0.95, 0.2, 0.22), 0.42), 0.8)
        on = {x["kind"] for x in clothes.get("wear", [])}
        self.eyes, self.moving = [], []
        for side, lr in ((1, "l"), (-1, "r")):
            y, z = side * EYES[0], EYES[1]
            rim = spot(f"rim_{lr}", ink, y, z, (0.053, 0.062), head)
            ground = spot(f"eyeball_{lr}", white, y, z, (0.05, 0.059), head, 0.003)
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
            brow = bow(f"ink_brow_{lr}", ink, 0.046, 0.013, 0.0115)
            cheek = spot(f"cheek_{lr}", rose, side * 0.152, -0.078, (0.036, 0.021), head)  # fmt: skip
            brow.parent = head
            self.eyes.append((side, at, dot, shine, love, arch, lid, brow, cheek, rim, ground))  # fmt: skip
            self.moving += [at, dot, *shine, love, arch, lid, brow, cheek, rim, ground]
            if clothes.get("hair", {}).get("kind") not in COVER and not on & {"headphones", "helmet"}:  # fmt: skip
                ear = ball(1, skin, (-0.005, side * 0.268, -0.035), f"ear_{lr}")
                ear.scale, ear.rotation_euler = (0.028, 0.04, 0.05), (0, 0, side * -0.35)  # fmt: skip
                inner = ball(1, rose, (0.02, side * 0.284, -0.035), f"blush_ear_{lr}")
                inner.scale, inner.rotation_euler = (0.01, 0.014, 0.024), (0, 0, side * -0.35)  # fmt: skip
                ear.parent = inner.parent = head
        own = [x["color"] for x in clothes.get("wear", []) if x["kind"] == "tired" and x["color"] != looks.WEAR["tired"]]  # fmt: skip
        tired = material("blush_tired", linear(own[0]) if own else mixed(col, (0.2, 0.1, 0.32), 0.38), 0.8)  # fmt: skip
        self.bags = [spot(f"tired_{s}", tired, s * EYES[0], EYES[1] - 0.05, (0.038, 0.02), head) for s in (1, -1)]  # fmt: skip
        self.tired = "tired" in on
        self.moving += self.bags
        skull = faces.round_("mouth_ground", glint, SKULL)
        skull.parent, skull.hide_render = head, True
        colours = {"line": ink, "hole": material("mouth", (0.2, 0.015, 0.025), 0.7),
                   "tongue": material("tongue", (0.8, 0.16, 0.17), 0.6), "teeth": material("tooth", (0.96, 0.96, 0.94), 0.3)}  # fmt: skip
        self.mouth = {}
        for i, (k, m) in enumerate(colours.items()):
            layer = faces.Layer(f"mouth_{k}", m, skull, 0.0025 + 0.0016 * i)
            layer.o.parent, layer.o.location.z = head, -0.112
            self.mouth[k] = layer

    def put(self, face, shut, gaze):
        """face: the numbers of prod_stickman_feel; gaze: (aside, up) of the eyes, -1 to 1."""
        x = dict(zip(feel.NAMES, face))
        shut = max(0.0, min(1.0, shut))
        half = min(1.12, x["open"] / 0.8) * (1 - 0.35 * x["low"])
        stare = max(0.0, min(1.0, (x["open"] - 1.02) / 0.05)) * (1 - shut)
        loving, closed = x["heart"] > 0.5, shut > 0.72
        for side, at, dot, shine, love, arch, lid, brow, cheek, rim, ground in self.eyes:  # fmt: skip
            on_skull(at, side * EYES[0] + 0.016 * gaze[0], EYES[1] + 0.014 * gaze[1], 0.004)  # fmt: skip
            big = 0.72 + 0.28 * min(1.4, x["pupil"])
            high = max(0.14, half * (1 - shut))
            here = not (closed or loving)
            dot.scale = (0.005, WIDE * big, HIGH * big * high) if here else NONE
            dot.location.z = -0.4 * HIGH * (1 - min(1.0, high))
            for o, r in zip(shine, (0.0095, 0.0055)):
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
            up = 0.085 + 0.75 * x["lift"] + 0.018 * x["odd"] * side
            on_skull(brow, side * (EYES[0] + 0.004), up, 0.004)
            brow.rotation_euler.x = side * x["brow"] + 0.12 * x["odd"]
            k = 0.85 + 0.35 * x["blush"]
            cheek.scale = (0.004, 0.036 * k, 0.021 * k)
        weary = self.tired or x["open"] < 0.36
        for o in self.bags:
            o.scale = (0.004, 0.038, 0.02) if weary and not closed else NONE
        x |= {"wide": 0.68 * x["wide"], "teeth": 0.38 if x["teeth"] > 0.8 else 0.0}
        shapes = feel.mouth(x)
        w, c, s, top, low = shapes["hole"]
        shapes["line"] = (w + 0.009, c, s, top + 0.0082, low - 0.0082)
        for name, layer in self.mouth.items():
            for key, v in zip(layer.keys, shapes[name]):
                key.value = v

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


def shine(col, head, parts):
    """The bright band on the hair, on the side the light comes from. parts: the shapes of the hair."""
    m = material("glint_hair", mixed(col, (1, 1, 1), 0.22), 0.4)
    bpy.context.view_layer.update()
    middle, up = V((-0.02, 0, 0.0)), 0.77

    def way(turn):
        return V((math.cos(up) * math.cos(turn), math.cos(up) * math.sin(turn), math.sin(up)))  # fmt: skip

    def far(turn):
        """How far out a ray from outside meets the hair first."""
        d, out = way(turn), 0.27
        for o in parts:
            back = o.matrix_world.inverted()
            begin = back @ (middle + d)
            hit, spot, *_ = o.ray_cast(begin, (back @ middle) - begin)
            if hit:
                out = max(out, (o.matrix_world @ spot - middle).length)
        return out

    def at(turn):  # over the small bumps, not down into them
        near = [far(turn + k * 0.07) for k in range(-3, 4)]
        return middle + way(turn) * (max(near[3], sum(near) / 7) + 0.004)

    for name, a, b in (("long", -0.35, -0.85), ("short", -0.98, -1.08)):
        o = beam(f"glint_hair_{name}", m, [at(a + (b - a) * i / 10) for i in range(11)], 0.012, 0.5)  # fmt: skip
        o.parent = head
