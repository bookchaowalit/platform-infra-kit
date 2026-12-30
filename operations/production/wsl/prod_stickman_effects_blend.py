"""Draws the effects of prod ai stickman: fire, smoke, water, blasts, confetti and broken things (a part of
prod_stickman_blend.py, which runs inside Blender). Where every piece is comes from prod_stickman_effects.py."""

import math
from itertools import pairwise

import bmesh
import bpy
import prod_stickman_effects as effects
from prod_stickman_stage import cone, cube, held, lamp, linear, material, put

GLOWS = ("fire", "explosion", "sparks", "magic", "fireworks")
WATER = ("splash", "fountain")
PAPER = ("#e2453c", "#2f7de1", "#ffcf33", "#35a86b", "#b45bd6")
GONE = 1e-4  # the size of a piece that is not there


def mesh(name, m, build):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    return me


def flame(bm):
    """A drop with its tip up, one wide and one high, the middle at 0."""
    rows, turns = [(0.0, -0.5), (0.3, -0.44), (0.47, -0.28), (0.5, -0.1), (0.4, 0.1), (0.22, 0.3), (0.0, 0.5)], 14  # fmt: skip
    turned(bm, rows, turns)


def turned(bm, rows, turns):
    """A shape that is round: rows are (how far from the middle, how high) from below to above."""
    rings = []
    for r, z in rows:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, z))] * turns)
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * k / turns), r * math.sin(2 * math.pi * k / turns), z)) for k in range(turns)])  # fmt: skip
    for a, b in pairwise(rings):
        for k in range(turns):
            corners = list(dict.fromkeys([a[k], a[(k + 1) % turns], b[(k + 1) % turns], b[k]]))  # fmt: skip
            if len(corners) > 2:
                bm.faces.new(corners).smooth = True


def burst(bm):
    """Flat with points, towards the camera, as a blast is drawn."""
    points = []
    for i in range(24):
        r, a = (1.0, 0.88)[i // 2 % 2] if i % 2 else 0.64, math.pi * i / 12
        points.append((r * math.sin(a), 0.0, r * math.cos(a)))
    flat(bm, points, 0.03)


def flat(bm, corners, thick):
    """A plate from its corners, thick metres deep."""
    middle = [sum(c[k] for c in corners) / len(corners) for k in range(3)]
    n = [0.0, 0.0, 0.0]
    for a, b in zip(corners, [*corners[1:], corners[0]]):
        p, q = (
            [a[k] - middle[k] for k in range(3)],
            [b[k] - middle[k] for k in range(3)],
        )
        n = [n[0] + p[1] * q[2] - p[2] * q[1], n[1] + p[2] * q[0] - p[0] * q[2], n[2] + p[0] * q[1] - p[1] * q[0]]  # fmt: skip
    long = math.hypot(*n) or 1.0
    n = [x / long * thick / 2 for x in n]
    front = [bm.verts.new([c[k] + n[k] for k in range(3)]) for c in corners]
    back = [bm.verts.new([c[k] - n[k] for k in range(3)]) for c in corners]
    bm.faces.new(front)
    bm.faces.new(back[::-1])
    for i in range(len(corners)):
        j = (i + 1) % len(corners)
        bm.faces.new((front[j], front[i], back[i], back[j]))


def star(bm):
    points = []
    for i in range(8):
        r, a = (1.0, 0.32)[i % 2], math.pi * i / 4
        points.append((r * math.sin(a), 0.0, r * math.cos(a)))
    flat(bm, points, 0.16)


def ball(bm):
    bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1)
    for f in bm.faces:
        f.smooth = True


def solid(thing):
    """The thing before it breaks, in one piece."""

    def build(bm):
        if thing == "heart":
            flat(bm, [(x, 0.0, z) for x, z in effects.heart(48)][::-1], 0.07)
        else:
            turned(bm, effects.ROUND[thing], 36)

    return build


SHAPES = {"flame": flame, "puff": ball, "drop": ball, "burst": burst, "star": star}


def see_through(m, clear):
    m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = clear
    return m


def tints(row, n):
    kind = row["kind"]
    colours = [linear(c) for c in row["colors"]]
    if kind == "confetti":
        colours = [linear(_rgb(c)) for c in PAPER] if row["mixed"] else colours
    out = {}
    glow = 1.0 if kind in GLOWS else 0.0
    # what breaks is a thing with a line around it; fire, smoke and water have none
    name = "thing" if kind == "break" else "fx"
    for i, c in enumerate(colours):
        m = material(f"{name}_{kind}{n}_{i}", c, 0.2 if kind in (*WATER, "break") else 0.9, glow)  # fmt: skip
        clear = 0.82 if kind in WATER else 0.5 if kind == "break" and row["thing"] == "glass" else 1.0  # fmt: skip
        out[i] = see_through(m, clear) if clear < 1 else m
    if kind == "explosion":
        out["smoke"] = material(f"fx_blast{n}", (0.2, 0.19, 0.2), 1.0)
    return out


def _rgb(c):
    return [int(c[i : i + 2], 16) for i in (1, 3, 5)]


class Effect:
    """One of them, keyed for the whole shot. at: where the middle of the shot is along the place."""

    def __init__(self, row, n, at, lit):
        self.row = row
        x, y = at + row["x"], 0.6 + row["back"]
        self.spot = (x, y, 0.0 if row["kind"] == "break" else row["up"])
        looks, meshes = tints(row, n), {}
        self.parts, self.whole, self.before, self.broken = [], None, {}, False
        for p in effects.pieces(row):
            m = looks[p["tint"] if p["tint"] == "smoke" else p["tint"] % (len(looks) - ("smoke" in looks))]  # fmt: skip
            if p["shape"] == "shard":
                me = mesh("shard", m, lambda bm, c=p["corners"]: flat(bm, c, 0.05 if row["thing"] == "heart" else 0.012))  # fmt: skip
                o = put(me)
            elif p["shape"] == "disc":
                o = cone(1, 1, 1, (0, 0, 0), m)
            elif p["shape"] == "paper":
                o = cube((0, 0, 0), (1, 1, 1), m)
            else:
                k = (p["shape"], m.name)
                if k not in meshes:
                    meshes[k] = mesh(p["shape"], m, SHAPES[p["shape"]])
                o = put(meshes[k])
            o.name = f"{row['kind']}_{len(self.parts):03d}"
            o.visible_shadow = row["kind"] not in GLOWS
            self.parts.append([o, p["move"], True])
        if row["kind"] == "break":
            self.whole = put(mesh("whole", looks[0], solid(row["thing"])))
            self.whole.name = f"{row['thing']}_whole"
        self.lamp = None
        if lit and row["kind"] in ("fire", "explosion"):
            self.lamp = lamp("fire_light", "POINT", 0, 0.25, looks[1].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:3])  # fmt: skip

    def key(self, i, fps, first):
        """Frame i from 0; first: nothing was keyed before it."""
        row, t = self.row, i / fps
        since, frame = t - row["at"], i + 1
        on = 0 <= since < row["seconds"] or (since >= 0 and not effects.KINDS[row["kind"]][0])  # fmt: skip
        size = row["size"] * effects.fade(row, t)
        for part in self.parts:
            o, move, there = part
            got = move(since) if on else None
            if self.whole and since < 0:
                got = None
            if got is None:
                if there or first:
                    o.scale = (GONE,) * 3
                    o.keyframe_insert("scale", frame=frame)
                    if first:
                        o.location = self.spot
                        o.keyframe_insert("location", frame=frame)
                part[2] = False
                continue
            p, wide, turn = got
            was = tuple(o.location)
            o.location = [a + b * row["size"] for a, b in zip(self.spot, p)]
            if there and math.dist(was, o.location) > 0.5 * row["size"]:
                # it begins again from its start: it does not fly back
                self.before.setdefault(o.name, set()).add(frame - 1)
            if (
                not there and not first
            ):  # else it would grow all the time since it was last seen
                o.scale = (GONE,) * 3
                o.keyframe_insert("scale", frame=frame - 1)
                o.keyframe_insert("location", frame=frame - 1)
                self.before.setdefault(o.name, set()).add(frame - 1)
            o.scale = [max(GONE, w * size) for w in wide]
            o.rotation_euler = turn
            for k in ("location", "scale", "rotation_euler"):
                o.keyframe_insert(k, frame=frame)
            part[2] = True
        if self.whole:
            drop = math.sqrt(2 * row["up"] / effects.GRAVITY)
            fallen = min(row["up"], effects.GRAVITY * (since + drop) ** 2 / 2) if since > -drop else 0.0  # fmt: skip
            self.whole.location = (*self.spot[:2], row["up"] - fallen)
            s = row["size"] if since < 0 else GONE
            if (
                since >= 0 and not self.broken and not first
            ):  # it does not get smaller first
                self.before[self.whole.name] = {frame - 1}
            self.broken = since >= 0
            self.whole.scale = (s, s, s)
            self.whole.keyframe_insert("location", frame=frame)
            self.whole.keyframe_insert("scale", frame=frame)
        if self.lamp:
            flash = 90 * max(0.0, 1 - since / 0.5) if row["kind"] == "explosion" else 22 + 5 * math.sin(t * 23) + 3 * math.sin(t * 37)  # fmt: skip
            self.lamp.location = (self.spot[0], self.spot[1] - 0.25, self.spot[2] + 0.45)  # fmt: skip
            self.lamp.data.energy = flash * size**2 if on and since >= 0 else 0
            self.lamp.data.keyframe_insert("energy", frame=frame)


def build(rows, at, frames, fps, lit):
    out = [Effect(r, n, at, lit) for n, r in enumerate(rows)]
    for e in out:
        for k, i in enumerate(frames):
            e.key(i, fps, not k)
        for name, before in e.before.items():  # it is there at once
            held(bpy.data.objects[name], before)
        for o in [e.whole, *(p[0] for p in e.parts)] if e.whole else []:
            o.scale = (
                1,
                1,
                1,
            )  # as big as it is when it is there: its line is measured before the first frame
    bpy.context.view_layer.update()
    return out
