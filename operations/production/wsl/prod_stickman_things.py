"""More things to hold for prod ai stickman: a book, a key, a flower, an umbrella, a cane, a gift, a
balloon, a microphone and a trophy (a part of prod_stickman_blend.py, which runs inside Blender)."""

import math

import bpy
from mathutils import Vector as V
from prod_stickman_stage import (
    UP, Thing, ball, between, cone, cube, material, rod,
)  # fmt: skip


def line(r, m, a, b):
    o = rod(r, m)
    between(o, V(a), V(b))
    return o


def ring(major, minor, m, loc, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, location=loc, rotation=turn)  # fmt: skip
    o = bpy.context.object
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    return o


def book():
    cover, page = material("cover_book", (0.55, 0.08, 0.07), 0.6), material("page", (0.9, 0.87, 0.78), 0.9)  # fmt: skip
    ink, out = material("print", (0.25, 0.25, 0.28), 0.9), []
    for s in (1, -1):  # open, its back away from the reader
        for size, m, x in (((0.014, 0.17, 0.25), cover, 0.012), ((0.022, 0.158, 0.235), page, -0.004)):  # fmt: skip
            o = cube((x + 0.018, s * 0.083, 0.06), size, m, 0.003)
            o.rotation_euler.z = s * 0.2
            out.append(o)
        for k in range(5):
            o = cube((0.0, s * 0.083, 0.14 - 0.036 * k), (0.004, 0.11, 0.007), ink)
            o.rotation_euler.z = s * 0.2
            out.append(o)
    return Thing("book", out)


def key():
    gold = material("key", (0.85, 0.55, 0.1), 0.25)
    return Thing("key", [ring(0.055, 0.016, gold, (0, 0, 0.21), (0, math.pi / 2, 0)), line(0.014, gold, (0, 0, 0.155), (0, 0, -0.02)),
                         cube((0, 0.028, 0.0), (0.016, 0.045, 0.022), gold), cube((0, 0.022, 0.045), (0.016, 0.034, 0.02), gold)])  # fmt: skip


def flower():
    stem, petal = material("stem", (0.08, 0.35, 0.08), 0.7), material("petal", (0.85, 0.05, 0.16), 0.6)  # fmt: skip
    out = [line(0.009, stem, (0, 0, -0.12), (0, 0, 0.2)), ball(0.036, material("heart", (0.95, 0.7, 0.08), 0.6), (-0.015, 0, 0.23))]  # fmt: skip
    for k in range(6):
        a = k * math.pi / 3
        o = ball(1, petal, (0, 0.055 * math.cos(a), 0.23 + 0.055 * math.sin(a)))
        o.scale, o.rotation_euler.x = (0.016, 0.042, 0.03), a
        out.append(o)
    leaf = ball(1, stem, (0, 0.045, 0.08))
    leaf.scale, leaf.rotation_euler.x = (0.01, 0.05, 0.022), 0.6
    return Thing("flower", [*out, leaf])


def umbrella():
    """Open; the hand holds it low on the stick."""
    steel = material("stick", (0.25, 0.25, 0.28), 0.3)
    cloth = [material("umbrella0", (0.8, 0.07, 0.07), 0.6), material("umbrella1", (0.93, 0.9, 0.84), 0.6)]  # fmt: skip
    for m in cloth:
        m.use_backface_culling = False
    out, sides, r, z = [line(0.011, steel, (0, 0, -0.1), (0, 0, 1.36))], 16, 0.7, 1.08
    me = bpy.data.meshes.new("canopy")
    rows = [(k / 6 * math.pi / 2.35) for k in range(7)]
    points = [(r * math.sin(a) / math.sin(rows[-1]) * math.cos(b), r * math.sin(a) / math.sin(rows[-1]) * math.sin(b), z + 0.27 * (math.cos(a) - math.cos(rows[-1])) / (1 - math.cos(rows[-1])))
              for a in rows for b in (2 * math.pi * j / sides for j in range(sides))]  # fmt: skip
    faces = [(i * sides + j, i * sides + (j + 1) % sides, (i + 1) * sides + (j + 1) % sides, (i + 1) * sides + j) for i in range(6) for j in range(sides)]  # fmt: skip
    me.from_pydata(points, [], faces)
    for m in cloth:
        me.materials.append(m)
    for n, f in enumerate(me.polygons):
        f.material_index, f.use_smooth = (n % sides) // 2 % 2, True
    o = bpy.data.objects.new("canopy", me)
    bpy.context.collection.objects.link(o)
    thick = o.modifiers.new("thick", "SOLIDIFY")
    thick.thickness = 0.008
    return Thing("umbrella", [*out, o, ball(0.02, steel, (0, 0, 1.37))])


def cane():
    wood = material("cane", (0.3, 0.15, 0.06), 0.45)
    out = [line(0.017, wood, (0, 0, 0), (0, 0, -0.76)), ball(0.022, wood, (0, 0, -0.75))]  # fmt: skip
    a = V((0, 0, 0))
    for k in range(1, 7):  # the round handle
        b = V((-0.05 + 0.05 * math.cos(k * math.pi / 6), 0, 0.05 * math.sin(k * math.pi / 6)))  # fmt: skip
        out += [line(0.017, wood, a, b), ball(0.017, wood, b)]
        a = b
    return Thing("cane", out)


def gift():
    paper, band = material("gift", (0.12, 0.36, 0.75), 0.5), material("band", (0.95, 0.75, 0.15), 0.4)  # fmt: skip
    out = [cube((0, 0, 0.03), (0.27, 0.27, 0.22), paper, 0.008), cube((0, 0, 0.03), (0.276, 0.05, 0.226), band), cube((0, 0, 0.03), (0.05, 0.276, 0.226), band)]  # fmt: skip
    for s in (1, -1):
        o = ball(1, band, (0, s * 0.055, 0.175))
        o.scale, o.rotation_euler.x = (0.028, 0.06, 0.034), s * 0.45
        out.append(o)
    return Thing("gift", [*out, ball(0.024, band, (0, 0, 0.155))])


def balloon():
    skin, cord = material("balloon", (0.9, 0.06, 0.1), 0.2), material("string", (0.85, 0.85, 0.85), 0.7)  # fmt: skip
    o = ball(1, skin, (0, -0.1, 1.02))
    o.scale = (0.2, 0.2, 0.245)
    return Thing("balloon", [o, cone(0.03, 0.008, 0.04, (0, -0.095, 0.77), skin), line(0.004, cord, (0, 0, -0.1), (0, -0.095, 0.76))])  # fmt: skip


def microphone():
    black, net = material("mic", (0.02, 0.02, 0.025), 0.4), material("net", (0.35, 0.36, 0.38), 0.35)  # fmt: skip
    return Thing("microphone", [cone(0.02, 0.03, 0.2, (0, 0, 0.02), black), ball(0.05, net, (0, 0, 0.15)), cone(0.052, 0.052, 0.012, (0, 0, 0.135), black)])  # fmt: skip


def trophy():
    gold, stone = material("trophy", (0.95, 0.62, 0.1), 0.18), material("foot", (0.05, 0.04, 0.04), 0.4)  # fmt: skip
    out = [cone(0.075, 0.075, 0.06, (0, 0, -0.1), stone), cone(0.05, 0.018, 0.07, (0, 0, -0.035), gold), line(0.018, gold, (0, 0, -0.02), (0, 0, 0.06)), cone(0.035, 0.11, 0.17, (0, 0, 0.13), gold)]  # fmt: skip
    return Thing("trophy", [*out, *(ring(0.05, 0.011, gold, (0, s * 0.115, 0.14), (0, math.pi / 2, 0)) for s in (1, -1))])  # fmt: skip


def clipboard():
    wood, paper = material("board", (0.42, 0.22, 0.09), 0.7), material("page", (0.93, 0.93, 0.9), 0.9)  # fmt: skip
    ink, steel = material("print", (0.35, 0.38, 0.45), 0.9), material("clip", (0.55, 0.58, 0.62), 0.3)  # fmt: skip
    out = [cube((0, 0, 0.02), (0.014, 0.24, 0.32), wood, 0.006), cube((0.009, 0, 0.005), (0.006, 0.2, 0.265), paper), cube((0.014, 0, 0.165), (0.018, 0.09, 0.035), steel, 0.004)]  # fmt: skip
    for k in range(5):
        out.append(cube((0.013, 0.02 * (k % 2), 0.095 - 0.042 * k), (0.003, 0.15 - 0.04 * (k % 2), 0.009), ink))  # fmt: skip
    return Thing("clipboard", out)


THINGS = {f.__name__: f for f in (book, key, flower, umbrella, cane, gift, balloon, microphone, trophy, clipboard)}  # fmt: skip


def carried(kind, right, left, f, _tip, yaw):
    """Where it is and how it is turned, from the two hands."""
    mid = (right + left) / 2
    return {
        "clipboard": lambda: (right + f * 0.07 + UP * 0.05, (0, -0.12, yaw)),
        "book": lambda: (mid + f * 0.02 + UP * 0.03, (0, -0.55, yaw)),
        "key": lambda: (right + f * 0.05 + UP * 0.05, (0, 0, yaw + 0.6)),
        "flower": lambda: (right + f * 0.05 + UP * 0.05, (0, 0.12, yaw)),
        "umbrella": lambda: (right + f * 0.03, (0, -0.2, yaw)),
        "cane": lambda: (right + f * 0.02 + UP * 0.02, (0, 0, yaw)),
        "gift": lambda: (mid + f * 0.07, (0, 0, yaw)),
        "balloon": lambda: (right, (0, 0, yaw)),
        "microphone": lambda: (right + f * 0.03 + UP * 0.06, (0, -0.55, yaw)),
        "trophy": lambda: (mid + f * 0.05 + UP * 0.06, (0, 0, yaw)),
    }[kind]()  # fmt: skip
