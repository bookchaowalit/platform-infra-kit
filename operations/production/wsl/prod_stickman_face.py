"""The cartoon face of prod ai stickman in Blender: eyes with whites, pupils and lids, brows, and a mouth
with teeth and a tongue. What it feels is in prod_stickman_feel.py. The head looks along x, its left is y."""

import math
from itertools import pairwise

import bmesh
import bpy
import prod_stickman_feel as feel
from prod_stickman_stage import cube, empty, material, put

SKULL = 0.27
EYE = 0.084  # its radius
TURN, RISE = 0.34, 0.17  # where the eyes are on the skull, radians
BRIMS = {"cap", "helmet", "beanie"}  # they come down to the brows
BROW = 0.29  # how far from the middle of the head
GLASSES = (
    0.086,
    0.043,
    0.092,
    0.312,
)  # aside, up, radius, ahead: what fits over these eyes
PUPIL = (
    0.17,
    0.42,
    0.65,
)  # the smallest, the usual and the largest, of the radius of the eye
ROWS, ACROSS = 6, 28
NONE = (0.001,) * 3


def mesh_of(name, m, build):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    return me


def round_(name, m, r):
    def build(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=r)

    return put(mesh_of(name, m, build))


def patch(name, m, edge, over):
    """A piece of the eyeball itself, a little over it. edge(a): its outline for a pupil of 1. A shape
    key makes it grow from the smallest to the largest."""
    rings, steps, r = 5, 32, EYE * over

    def spot(v, size):
        y, z = v[0] * size, v[1] * size
        return r * math.sqrt(max(0.0, 1 - y * y - z * z)), r * y, r * z

    plan = [
        (i / rings, k * 2 * math.pi / steps)
        for i in range(rings + 1)
        for k in range(steps)
    ]
    middle = [
        sum(edge(k * 2 * math.pi / steps)[j] for k in range(steps)) / steps
        for j in (0, 1)
    ]
    flat = [[c + (e - c) * i for c, e in zip(middle, edge(a))] for i, a in plan]

    def build(bm):
        vs = [bm.verts.new(spot(v, PUPIL[0])) for v in flat]
        for i in range(rings):
            for k in range(steps):
                j = (k + 1) % steps
                bm.faces.new((vs[i * steps + k], vs[(i + 1) * steps + k], vs[(i + 1) * steps + j], vs[i * steps + j]))  # fmt: skip

    o = put(mesh_of(name, m, build))
    o.shape_key_add(name="Basis")
    big = o.shape_key_add(name="big", from_mix=False)
    for v, k in zip(flat, big.data):
        k.co = spot(v, PUPIL[2])
    return o


def disc(size, at=(0.0, 0.0)):
    return lambda a: (at[0] + size * math.cos(a), at[1] + size * math.sin(a))


def heart(a):
    x = 16 * math.sin(a) ** 3
    z = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
    return x * 0.066, (z + 2) * 0.066


def lid(name, skin, ink, way):
    """Half a ball over the eye with a line on its edge: way 1 is the upper one."""
    r = EYE * 1.14

    def build(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=r)
        gone = [v for v in bm.verts if v.co.z * way < -1e-4]
        bmesh.ops.delete(bm, geom=gone, context="VERTS")

    o = put(mesh_of(name, skin, build))
    o.rotation_mode = "YXZ"  # first up or down, then the slant
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.0042, major_segments=48, minor_segments=8)  # fmt: skip
    edge = bpy.context.object
    edge.name = f"{name}_edge"
    edge.data.materials.append(ink)
    bpy.ops.object.shade_smooth()
    edge.parent = o
    return o


class Layer:
    """One layer of the mouth: a strip whose width, curve and edges are shape keys, laid on the skull."""

    def __init__(self, name, m, skull, over, gaps=False):
        build = gaps if callable(gaps) else self.gaps if gaps else self.strip
        self.o = put(mesh_of(name, m, build), name=name)
        # a point was made as (across, the way down, a bit of width)
        rest = [tuple(v.co) for v in self.o.data.vertices]
        base = self.o.shape_key_add(name="Basis")
        for (_u, _down, thick), k in zip(rest, base.data):
            k.co = (0.4, thick, 0.0)
        self.keys = []
        for i, part in enumerate(("wide", "curve", "skew", "upper", "lower")):
            key = self.o.shape_key_add(name=part, from_mix=False)
            key.slider_min, key.slider_max = -1.0, 1.0
            for (u, down, thick), k in zip(rest, key.data):
                h = math.sqrt(max(0.0, 1 - u * u))
                y, z = [(u, 0), (0, u * u), (0, u), (0, h * (1 - down)), (0, h * down)][
                    i
                ]
                k.co = (0.4, thick + y, z)
            self.keys.append(key)
        wrap = self.o.modifiers.new("skull", "SHRINKWRAP")
        wrap.target, wrap.offset = skull, over
        wrap.wrap_method, wrap.wrap_mode = "PROJECT", "ABOVE_SURFACE"
        wrap.use_project_x = wrap.use_negative_direction = True
        wrap.use_positive_direction = False

    @staticmethod
    def strip(bm):
        across = [math.sin((k / ACROSS - 0.5) * math.pi) for k in range(ACROSS + 1)]
        rows = [
            [bm.verts.new((u, i / ROWS, 0)) for u in across] for i in range(ROWS + 1)
        ]
        for a, b in pairwise(rows):
            for k in range(ACROSS):
                bm.faces.new((a[k], b[k], b[k + 1], a[k + 1]))

    @staticmethod
    def gaps(bm):
        """The lines between teeth on teeth."""
        for u in (-0.68, -0.34, 0.0, 0.34, 0.68):
            rows = [[bm.verts.new((u, i / ROWS, d)) for d in (-0.0016, 0.0016)] for i in range(ROWS + 1)]  # fmt: skip
            for a, b in pairwise(rows):
                bm.faces.new((a[0], b[0], b[1], a[1]))
        across = [
            0.98 * math.sin((k / ACROSS - 0.5) * math.pi) for k in range(ACROSS + 1)
        ]
        rows = [[bm.verts.new((u, down, 0)) for down in (0.46, 0.54)] for u in across]
        for a, b in pairwise(rows):
            bm.faces.new((a[0], a[1], b[1], b[0]))


class Face:
    def __init__(self, head, skin, capped=False, front=None):
        """front: how far ahead the face of a head that is a box is; None: the head is a ball."""
        self.front = front
        self.most = 0.172 if capped else 1.0  # a brim is over it
        ink = material("ink", (0.01, 0.01, 0.012), 0.3)
        white = material("eyeball", (0.95, 0.95, 0.94), 0.25)
        glint = material("glint", (1, 1, 1), 0.3, 1.0)
        pink = material("heart", (0.85, 0.03, 0.12), 0.35)
        rose = material("blush", (0.95, 0.25, 0.28), 0.8)
        self.eyes, self.moving, self.grow = [], [], []
        for side, lr in ((1, "l"), (-1, "r")):
            at, far = empty(f"eye_{lr}"), SKULL - 0.022
            flat = far * math.cos(RISE)
            at.location = (flat * math.cos(TURN), side * flat * math.sin(TURN), far * math.sin(RISE))  # fmt: skip
            at.rotation_euler = (0, -RISE, side * TURN)
            at.scale = (0.68, 1.0, 1.13)
            if front:
                at.location, at.scale = (front - 0.012, side * 0.092, 0.036), (0.42, 1.0, 1.13)  # fmt: skip
                at.rotation_euler = (0, 0, 0)
            at.parent = head
            pupil, love = patch(f"pupil_{lr}", ink, disc(1), 1.045), patch(f"heart_{lr}", pink, heart, 1.045)  # fmt: skip
            shine = [patch(f"glint_{lr}", glint, disc(0.3, (0.36, 0.38)), 1.07),
                     patch(f"glint_{lr}_small", glint, disc(0.14, (-0.36, -0.36)), 1.07)]  # fmt: skip
            for o in shine:
                o.parent = pupil
            upper, lower = (
                lid(f"lid_{lr}", skin, ink, 1),
                lid(f"under_{lr}", skin, ink, -1),
            )
            for o in (round_(f"eyeball_{lr}", white, EYE), pupil, love, upper, lower):
                o.parent = at
            brow = cube((0, 0, 0), (0.022, 0.105, 0.026), ink, 0.012, f"brow_{lr}")
            cheek = round_(f"cheek_{lr}", rose, 1)
            cheek.location = (0.213, side * 0.148, -0.065)
            cheek.rotation_euler = (0, 0.2, side * 0.6)
            if front:
                cheek.location.x, cheek.rotation_euler = front, (0, 0, 0)
            brow.parent = cheek.parent = head
            self.eyes.append((side, pupil, love, upper, lower, brow, cheek))
            self.moving += [pupil, love, upper, lower, brow, cheek]
            self.grow += [
                o.data.shape_keys.key_blocks["big"] for o in (pupil, love, *shine)
            ]
        colours = {
            "line": ink,
            "hole": material("mouth", (0.16, 0.012, 0.02), 0.7),
            "tongue": material("tongue", (0.75, 0.13, 0.14), 0.6),
            "teeth": material("tooth", (0.96, 0.96, 0.94), 0.3),
            "gaps": ink,
        }
        # the skull itself gets a shell of ink in 2d: the mouth is laid on one that never has it
        skull = cube((0, 0, 0), (2 * front, 0.47, 0.44), glint, 0, "mouth_ground") if front else round_("mouth_ground", glint, SKULL)  # fmt: skip
        skull.parent, skull.hide_render = head, True
        self.mouth = {}
        for i, (k, m) in enumerate(colours.items()):
            layer = Layer(f"mouth_{k}", m, skull, 0.0025 + 0.0016 * i, k == "gaps")
            layer.o.parent, layer.o.location.z = head, -0.106
            self.mouth[k] = layer
        self.moving.append(self.mouth["gaps"].o)

    def put(self, face, shut, gaze):
        """face: the numbers of prod_stickman_feel; gaze: (aside, up) of the pupils, -1 to 1."""
        x = dict(zip(feel.NAMES, face))
        upper_at, lower_at = feel.lids(x, shut)
        loving = x["heart"] > 0.5
        for key in self.grow:
            key.value = (x["pupil"] * PUPIL[1] - PUPIL[0]) / (PUPIL[2] - PUPIL[0])
        for side, pupil, love, upper, lower, brow, cheek in self.eyes:
            aim = (0, RISE * 0.6 - 0.42 * gaze[1], -side * TURN * 0.75 + 0.5 * gaze[0])
            if self.front:
                aim = (0, -0.42 * gaze[1], 0.5 * gaze[0])
            pupil.rotation_euler = love.rotation_euler = aim
            pupil.scale, love.scale = (NONE, (1, 1, 1)) if loving else ((1, 1, 1), NONE)
            # level when shut: a slant would leave a gap
            level = 1 - max(0.0, min(1.0, shut))
            upper.rotation_euler = (side * x["slant"] * level, -upper_at, 0)
            lower.rotation_euler = (0, -lower_at, 0)
            up = 0.163 + 0.75 * x["lift"] + 0.018 * x["odd"] * side
            up = min(self.most, up)
            high = math.asin(min(0.95, up / BROW))
            ahead = BROW * math.cos(high)
            brow.location = (ahead * math.cos(0.37), side * ahead * math.sin(0.37), up)
            brow.rotation_euler = (
                side * x["brow"] + 0.12 * x["odd"],
                -high,
                side * 0.37,
            )
            if self.front:
                brow.location = (self.front + 0.008, side * 0.1, up)
                brow.rotation_euler = (side * x["brow"] + 0.12 * x["odd"], 0, 0)
            k = max(0.001, x["blush"])
            cheek.scale = (0.012 * k, 0.038 * k, 0.023 * k)
        shapes = feel.mouth(x)
        for name, values in shapes.items():
            for key, v in zip(self.mouth[name].keys, values):
                key.value = v
        self.mouth["gaps"].o.scale = (1, 1, 1) if shapes["gaps"][0] else NONE

    def key(self, frame):
        for key in (
            *self.grow,
            *(k for layer in self.mouth.values() for k in layer.keys),
        ):
            key.keyframe_insert("value", frame=frame)
