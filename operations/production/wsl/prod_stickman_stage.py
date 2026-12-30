"""What stands around the stickman of prod ai stickman: places, furniture, things to hold and signs
over the head (a part of prod_stickman_blend.py, which runs inside Blender)."""

import itertools
import math

import bmesh
import bpy
import prod_stickman_chart as charts
import prod_stickman_city as city
import prod_stickman_map as atlas_map
import prod_stickman_moves as moves
from mathutils import Vector as V

UP = V((0, 0, 1))


def linear(c):
    return [
        (x / 255 / 12.92 if x / 255 <= 0.04045 else ((x / 255 + 0.055) / 1.055) ** 2.4)
        for x in c
    ]


def material(name, col, rough=0.6, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*col, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


MESHES = {}


def shape(kind, m, size, smooth=True):
    """A mesh made once for each shape, size and material, then shared: a street has thousands."""
    k = (kind, m.name, tuple(round(x, 5) for x in size))
    if k not in MESHES:
        me = bpy.data.meshes.new(f"{kind}_{m.name}")
        bm = bmesh.new()
        if kind == "cube":
            bmesh.ops.create_cube(bm, size=1)
        elif kind == "ball":
            bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1)
        else:  # a rod, or a cone: radius below, radius above, height
            low, high, size = size[0], size[1], (1, 1, size[2])
            bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=low, radius2=high, depth=1)  # fmt: skip
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)
        for f in bm.faces:
            f.smooth = smooth and len(f.verts) < 5
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m)
        MESHES[k] = me
    return MESHES[k]


def put(mesh, loc=(0, 0, 0), name=None):
    o = bpy.data.objects.new(name or mesh.name, mesh)
    o.location = loc
    bpy.context.collection.objects.link(o)
    return o


def cube(loc, size, m, bevel=0.0, name=None):
    o = put(shape("cube", m, size, smooth=False), loc, name)
    if bevel:
        b = o.modifiers.new("bevel", "BEVEL")
        b.width, b.segments = bevel, 3
    return o


def ball(r, m, loc=(0, 0, 0), name=None):
    return put(shape("ball", m, (r, r, r)), loc, name)


def rod(r, m, name=None):
    o = put(shape("rod", m, (r, r, 1)), name=name)
    o.rotation_mode = "QUATERNION"
    return o


def cone(low, high, tall, loc, m):
    return put(shape("cone", m, (low, high, tall)), loc)


def between(o, a, b):
    d = b - a
    o.location = (a + b) / 2
    o.rotation_quaternion = d.to_track_quat("Z", "Y")
    o.scale = (1, 1, max(d.length, 1e-4))


def empty(name):
    o = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(o)
    return o


def lamp(name, kind, energy, size, col):
    light = bpy.data.lights.new(name, kind)
    light.energy, light.color = energy, col
    if kind == "AREA":
        light.size = size
    else:
        light.shadow_soft_size = size
    o = bpy.data.objects.new(name, light)
    bpy.context.collection.objects.link(o)
    return o


# ---------- the places ----------

TIMES = {  # sky colour, its strength, key light, rim light, share of lit windows
    "night": ((0.1, 0.14, 0.32), 0.8, (1.0, 0.8, 0.6), (0.4, 0.58, 1.0), 0.45),
    "dusk": ((0.55, 0.3, 0.36), 0.9, (1.0, 0.72, 0.5), (0.8, 0.45, 0.7), 0.3),
    "day": ((0.62, 0.78, 1.0), 0.75, (1.0, 0.95, 0.88), (0.85, 0.92, 1.0), 0.0),
}


def street(place, rnd):
    share = TIMES[place["time"]][4]
    cube((0, 0, -0.05), (90, 7, 0.1), material("road", (0.045, 0.047, 0.06), 0.28))
    cube((0, 3.6, 0.02), (90, 1.8, 0.16), material("walk", (0.28, 0.26, 0.24), 0.8))
    walls = [(0.75, 0.42, 0.28), (0.22, 0.5, 0.5), (0.85, 0.68, 0.36), (0.62, 0.3, 0.34), (0.34, 0.42, 0.62)]  # fmt: skip
    lit = material("lit", (1.0, 0.62, 0.25), 0.5, 1.9 if share else 0.0)
    dark = material("glass", (0.03, 0.05, 0.08), 0.15)
    trim = material("trim", (0.8, 0.76, 0.68), 0.7)
    shutter = material("shutter", (0.3, 0.32, 0.34), 0.5)
    for i in range(-10, 13):
        x, c = i * 3.1, walls[i % 5]
        h = 6.2 + rnd.random() * 2
        cube((x, 6.0, h / 2), (3.04, 3, h), material(f"wall{i}", c, 0.85), 0.02)
        cube((x, 4.47, 3.0), (3.04, 0.12, 0.16), trim)
        for floor in (3.9, 5.6):
            for dx in (-0.75, 0.75):
                on = rnd.random() < share
                cube((x + dx, 4.47, floor), (0.86, 0.1, 1.1), trim, 0.02)
                cube((x + dx, 4.43, floor), (0.7, 0.1, 0.94), lit if on else dark)
        if i % 3 == 0:
            cube((x, 4.46, 1.25), (2.5, 0.1, 2.3), lit)
            for k in range(3):
                cube((x - 0.8 + k * 0.8, 4.4, 0.55), (0.6, 0.3, 0.9), trim, 0.02)
        else:
            for k in range(12):
                cube((x, 4.45, 0.2 + k * 0.19), (2.5, 0.08, 0.17), shutter, 0.02)
        awning = [material(f"awning{i}", walls[(i + 2) % 5], 0.8), trim]
        for k in range(8):
            o = cube((x - 1.31 + k * 0.375, 4.0, 2.62), (0.375, 1.1, 0.04), awning[k % 2])  # fmt: skip
            o.rotation_euler.x = 0.35
    bulb = material("bulb", (1.0, 0.7, 0.32), 0.4, 22 if share else 1)
    black = material("wire", (0.01, 0.01, 0.012), 0.3)
    pts = [V((k * 0.55, 2.4, 3.55 - 0.35 * abs(math.sin(k * 0.55 * math.pi / 4)))) for k in range(-40, 61)]  # fmt: skip
    for a, b in itertools.pairwise(pts):
        between(rod(0.008, black), a, b)
        ball(0.05, bulb, a - UP * 0.06)
    pot, leaf = material("pot", (0.55, 0.22, 0.12), 0.8), material("leaf", (0.06, 0.26, 0.09), 0.6)  # fmt: skip
    for x in range(-20, 33, 4):
        plant(x + 1.2, 3.1, 0.1, pot, leaf, rnd)


def plant(x, y, z, pot, leaf, rnd):
    cone(0.17, 0.24, 0.36, (x, y, z + 0.18), pot)
    for _ in range(9):
        at = (x + rnd.uniform(-0.17, 0.17), y + rnd.uniform(-0.15, 0.15), z + 0.5 + rnd.uniform(0, 0.35))  # fmt: skip
        ball(0.13, leaf, at).scale = (1, 1, 1.6)


def room(place, rnd):
    share = TIMES[place["time"]][4]
    wall = material("wall", (0.2, 0.36, 0.36), 0.9)
    wood = material("wood", (0.3, 0.16, 0.08), 0.45)
    white = material("white", (0.82, 0.8, 0.76), 0.6)
    cube((0, 0, -0.05), (60, 9, 0.1), material("floor", (0.36, 0.21, 0.12), 0.4))
    cube((0, 3.6, 1.7), (60, 0.2, 3.4), wall)
    cube((0, 3.47, 0.09), (60, 0.06, 0.18), white)
    sky = material("sky", (0.05, 0.08, 0.2) if share else (0.6, 0.8, 1.0), 0.4, 1.2)
    books = [material(f"book{k}", c, 0.7) for k, c in enumerate([(0.6, 0.12, 0.08), (0.08, 0.25, 0.4), (0.7, 0.45, 0.1), (0.12, 0.32, 0.2)])]  # fmt: skip
    pot, leaf = material("pot", (0.55, 0.22, 0.12), 0.8), material("leaf", (0.06, 0.26, 0.09), 0.6)  # fmt: skip
    shade = material("shade", (1.0, 0.75, 0.45), 0.6, 3.0 if share else 0.4)
    for x in range(-18, 25, 6):
        cube((x, 3.48, 1.9), (1.7, 0.08, 1.5), white, 0.02)
        for dx in (-0.4, 0.4):
            cube((x + dx, 3.43, 1.9), (0.72, 0.06, 1.34), sky)
        for level in (0.9, 1.45, 2.0):
            cube((x + 2.8, 3.3, level), (1.5, 0.34, 0.05), wood, 0.01)
            at = x + 2.15
            while at < x + 3.3:
                w, h = rnd.uniform(0.05, 0.1), rnd.uniform(0.26, 0.4)
                cube((at, 3.3, level + 0.025 + h / 2), (w, 0.24, h), rnd.choice(books), 0.006)  # fmt: skip
                at += w + 0.008
        plant(x + 1.35, 3.0, 0.0, pot, leaf, rnd)
        between(rod(0.02, wood), V((x - 1.5, 3.0, 0)), V((x - 1.5, 3.0, 1.5)))
        cone(0.28, 0.16, 0.34, (x - 1.5, 3.0, 1.6), shade)


def aim(o, at, to):
    o.location = at
    o.rotation_euler = (V(to) - V(at)).to_track_quat("-Z", "Y").to_euler()


def studio(place, _rnd):
    c = material("backdrop", linear(place["color"]), 0.8)
    if place.get("deep"):  # room for rows of people: the wall is far away
        cube((0, 60, -0.05), (400, 400, 0.1), c)
        cube((0, 160, 60), (600, 0.2, 121), c)
        return
    cube((0, 0, -0.05), (90, 14, 0.1), c)
    cube((0, 4.5, 6.0), (90, 0.2, 12.2), c)
    # an even light on the backdrop, so that its colour is the one asked for
    aim(
        lamp("backdrop_light", "AREA", 260, 9, (1, 1, 1)), (0, -4.5, 6.5), (0, 4.5, 1.5)
    )


def tiles(place, rnd, wall, floor):
    """A long indoor street with a wall behind it: what office and cafe have in common."""
    cube((0, 0, -0.05), (60, 9, 0.1), material("floor", floor, 0.45))
    cube((0, 3.6, 1.7), (60, 0.2, 3.4), material("wall", wall, 0.9))
    cube(
        (0, 3.47, 0.09), (60, 0.06, 0.18), material("skirting", (0.82, 0.8, 0.76), 0.6)
    )
    dark = TIMES[place["time"]][4] > 0
    return (
        dark,
        material("pot", (0.75, 0.73, 0.7), 0.7),
        material("leaf", (0.06, 0.26, 0.09), 0.6),
    )


def office(place, rnd):
    dark, pot, leaf = tiles(place, rnd, (0.42, 0.5, 0.58), (0.2, 0.23, 0.28))
    wood, white = material("wood", (0.5, 0.34, 0.2), 0.5), material("white", (0.82, 0.82, 0.82), 0.5)  # fmt: skip
    black = material("black", (0.02, 0.02, 0.025), 0.35)
    sky = material("sky", (0.04, 0.07, 0.2) if dark else (0.6, 0.8, 1.0), 0.4, 1.1)
    tower, lit = material("tower", (0.05, 0.07, 0.13) if dark else (0.34, 0.46, 0.62), 0.6, 0.3), material("lit", (1.0, 0.75, 0.4), 0.5, 1.6 if dark else 0.0)  # fmt: skip
    glow = material("monitor", (0.35, 0.6, 0.9), 0.4, 1.4)
    lamp_ = material("panel", (1.0, 0.96, 0.9), 0.4, 2.5 if dark else 1.0)
    notes = [material(f"note{k}", c, 0.8) for k, c in enumerate([(0.95, 0.75, 0.15), (0.9, 0.35, 0.4), (0.3, 0.7, 0.5)])]  # fmt: skip
    for x in range(-18, 25, 6):
        cube((x, 3.48, 1.95), (2.7, 0.08, 1.7), white, 0.02)
        cube((x, 3.44, 1.95), (2.56, 0.05, 1.56), sky)
        for k in range(6):
            h, at = rnd.uniform(0.4, 1.2), x - 1.05 + k * 0.42
            cube((at, 3.41, 1.17 + h / 2), (0.36, 0.03, h), tower)
            for w in range(int(h / 0.16)):
                if rnd.random() < 0.6:
                    cube((at + rnd.choice((-0.08, 0.08)), 3.39, 1.27 + w * 0.16), (0.07, 0.02, 0.06), lit)  # fmt: skip
        cube((x, 3.4, 1.95), (0.05, 0.05, 1.6), white)
        cube((x + 3, 3.46, 1.85), (1.9, 0.05, 1.15), white, 0.02)
        for _ in range(7):
            cube((x + 3 + rnd.uniform(-0.75, 0.75), 3.42, 1.85 + rnd.uniform(-0.4, 0.4)), (0.17, 0.02, 0.17), rnd.choice(notes))  # fmt: skip
        for at in (x - 0.7, x + 2.9):
            cube((at, 2.75, 0.72), (1.7, 0.75, 0.05), wood, 0.01)
            for dx in (-0.78, 0.78):
                cube((at + dx, 2.75, 0.35), (0.05, 0.7, 0.7), white)
            cube((at, 2.85, 1.12), (0.72, 0.04, 0.44), black, 0.01)
            cube((at, 2.825, 1.12), (0.68, 0.01, 0.4), glow)
            cube((at, 2.87, 0.83), (0.08, 0.04, 0.2), black)
            cube((at + 0.6, 2.7, 0.79), (0.24, 0.32, 0.1), notes[0], 0.005)
        plant(x + 1.3, 3.0, 0.0, pot, leaf, rnd)
        cube((x, 1.2, 3.35), (1.6, 0.4, 0.05), lamp_)


def cafe(place, rnd):
    dark, pot, leaf = tiles(place, rnd, (0.55, 0.36, 0.24), (0.34, 0.3, 0.27))
    wood, cream = material("wood", (0.24, 0.12, 0.06), 0.45), material("cream", (0.85, 0.76, 0.62), 0.6)  # fmt: skip
    board, chalk = material("board", (0.03, 0.05, 0.045), 0.8), material("chalk", (0.85, 0.85, 0.8), 0.8)  # fmt: skip
    steel, bulb = material("steel", (0.6, 0.6, 0.62), 0.25), material("bulb", (1.0, 0.72, 0.36), 0.4, 14 if dark else 3)  # fmt: skip
    cups = [material(f"cup{k}", c, 0.4) for k, c in enumerate([(0.85, 0.82, 0.75), (0.75, 0.3, 0.16), (0.16, 0.36, 0.36)])]  # fmt: skip
    for x in range(-18, 25, 6):
        cube((x, 2.5, 0.52), (3.6, 0.7, 1.04), cream, 0.02)
        for k in range(12):
            cube((x - 1.65 + k * 0.3, 2.13, 0.52), (0.2, 0.03, 0.86), wood)
        cube((x, 2.45, 1.07), (3.8, 0.9, 0.07), wood, 0.02)
        cube(
            (x + 1.0, 2.55, 1.32), (0.7, 0.45, 0.42), steel, 0.04
        )  # the coffee machine
        cube((x + 1.0, 2.35, 1.2), (0.5, 0.12, 0.06), board, 0.01)
        for k in range(3):
            cone(0.05, 0.065, 0.12, (x - 1.2 + k * 0.17, 2.3, 1.165), cups[k])
        for k in range(3):  # the menu: lines of chalk, no words that could be wrong
            at = x - 1.2 + k * 1.2
            cube((at, 3.46, 2.35), (1.05, 0.05, 0.8), board, 0.02)
            for line in range(5):
                cube((at - 0.12, 3.425, 2.62 - line * 0.13), (rnd.uniform(0.35, 0.6), 0.01, 0.03), chalk)  # fmt: skip
                cube((at + 0.38, 3.425, 2.62 - line * 0.13), (0.1, 0.01, 0.03), chalk)
        cube((x, 3.35, 1.6), (3.2, 0.25, 0.04), wood, 0.01)
        for k in range(9):
            cone(0.05, 0.065, 0.13, (x - 1.4 + k * 0.35, 3.33, 1.685), rnd.choice(cups))
        for dx in (-1.1, 0.0, 1.1):
            between(rod(0.008, board), V((x + dx, 2.2, 2.35)), V((x + dx, 2.2, 3.4)))
            cone(0.17, 0.05, 0.16, (x + dx, 2.2, 2.35), board)
            ball(0.06, bulb, (x + dx, 2.2, 2.25))
        cone(0.4, 0.4, 0.04, (x + 3, 2.6, 0.74), wood)
        between(rod(0.03, steel), V((x + 3, 2.6, 0)), V((x + 3, 2.6, 0.74)))
        cone(0.05, 0.065, 0.12, (x + 3.1, 2.5, 0.82), cups[0])
        for dx in (-0.65, 0.65):
            cone(0.2, 0.2, 0.05, (x + 3 + dx, 2.6, 0.46), cream)
            between(rod(0.025, steel), V((x + 3 + dx, 2.6, 0)), V((x + 3 + dx, 2.6, 0.46)))  # fmt: skip
        plant(x + 2.1, 3.1, 0.0, pot, leaf, rnd)


# ---------- a city as a model ----------


def by_object(name, rough=0.7):
    """A material whose colour is that of each object that has it."""
    m = material(name, (1, 1, 1), rough)
    info = m.node_tree.nodes.new("ShaderNodeObjectInfo")
    m.node_tree.links.new(info.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])  # fmt: skip
    return m


def windows(share):
    """Walls with rows of windows, a share of them lit: one material for a whole city."""
    m = by_object("house", 0.8)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    shader = nodes["Principled BSDF"]

    def maths(kind, a, b=0.0):
        n = nodes.new("ShaderNodeMath")
        n.operation = kind
        for slot, v in zip(n.inputs, (a, b)):
            if isinstance(v, int | float):
                slot.default_value = v
            else:
                links.new(v, slot)
        return n.outputs[0]

    where = nodes.new("ShaderNodeNewGeometry")
    at, way = nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeSeparateXYZ")
    links.new(where.outputs["Position"], at.inputs[0])
    links.new(where.outputs["True Normal"], way.inputs[0])
    side = maths("GREATER_THAN", maths("ABSOLUTE", way.outputs["X"]), 0.5)
    along = maths("ADD", maths("MULTIPLY", at.outputs["Y"], side), maths("MULTIPLY", at.outputs["X"], maths("SUBTRACT", 1, side)))  # fmt: skip
    across, up = maths("DIVIDE", along, 0.2), maths("DIVIDE", at.outputs["Z"], city.FLOOR)  # fmt: skip
    pane = maths("MULTIPLY", maths("LESS_THAN", maths("ABSOLUTE", maths("SUBTRACT", maths("FRACT", across), 0.5)), 0.27),
                 maths("LESS_THAN", maths("ABSOLUTE", maths("SUBTRACT", maths("FRACT", up), 0.52)), 0.24))  # fmt: skip
    pane = maths("MULTIPLY", pane, maths("LESS_THAN", maths("ABSOLUTE", way.outputs["Z"]), 0.5))  # fmt: skip
    info = nodes.new("ShaderNodeObjectInfo")
    cell, noise = nodes.new("ShaderNodeCombineXYZ"), nodes.new("ShaderNodeTexWhiteNoise")  # fmt: skip
    links.new(maths("FLOOR", across), cell.inputs[0])
    links.new(maths("FLOOR", up), cell.inputs[1])
    links.new(maths("MULTIPLY", info.outputs["Random"], 97.0), cell.inputs[2])
    links.new(cell.outputs[0], noise.inputs["Vector"])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(pane, mix.inputs["Factor"])
    links.new(info.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = (0.05, 0.08, 0.13, 1)
    links.new(mix.outputs["Result"], shader.inputs["Base Color"])
    shader.inputs["Emission Color"].default_value = (1.0, 0.62, 0.25, 1)
    links.new(maths("MULTIPLY", maths("MULTIPLY", pane, maths("LESS_THAN", noise.outputs["Value"], share)), 3.0), shader.inputs["Emission Strength"])  # fmt: skip
    return m


def tint(o, col):
    o.color = (*col, 1)
    return o


def turn_into(o, at, col, fps):
    """An object of a by_object material turns into another colour at that second."""
    if at > 0:
        o.keyframe_insert("color", frame=1 + at * fps)
    tint(o, linear(col)).keyframe_insert("color", frame=1 + (at + 0.4 if at > 0 else 0) * fps)  # fmt: skip


def town(place, _rnd):
    """The city of prod_stickman_city.py; place: also has frames, fps, and groups and rest of city:."""
    share, fps, frames = TIMES[place["time"]][4], place["fps"], place["frames"]
    made = city.made(place["seed"], frames / fps)
    wall = windows(share * 1.1)
    block, park = material("block", (0.5, 0.48, 0.45), 0.9), material("grass", (0.12, 0.3, 0.08), 0.9)  # fmt: skip
    road, stone = material("road", (0.06, 0.063, 0.075), 0.6), material("stone", (0.55, 0.52, 0.47), 0.85)  # fmt: skip
    low, top = city.RIVER
    cube((0, 200 + top, -0.05), (400, 400, 0.1), road)
    cube((0, low - 200, -0.05), (400, 400, 0.1), road)
    cube((0, (low + top) / 2, -0.45), (400, top - low, 0.1), material("river", (0.03, 0.16, 0.22), 0.08))  # fmt: skip
    cube((0, (top + city.NEAR - city.ROAD) / 2, 0.0), (400, city.NEAR - city.ROAD - top, 0.02), stone)  # fmt: skip
    for y in (top, low):
        cube((0, y, -0.2), (400, 0.1, 0.5), stone)
    for i in city.bridges():
        x = (i + 0.5) * city.STEP
        cube((x, (low + top) / 2, -0.06), (city.ROAD, top - low + 0.4, 0.1), road)
        for side in (-1, 1):
            cube((x + side * city.ROAD / 2, (low + top) / 2, 0.06), (0.05, top - low + 0.4, 0.2), stone)  # fmt: skip
            for k in range(1, 5):
                cube((x, low + (top - low) * k / 5, -0.25), (city.ROAD * 0.8, 0.16, 0.4), stone)  # fmt: skip
    parks = {tuple(p) for p in made["parks"]}
    for x, y in city.blocks():
        at = (x + city.BLOCK / 2, y + city.BLOCK / 2)
        cube((*at, 0.02), (city.BLOCK, city.BLOCK, 0.05), park if at in parks else block)  # fmt: skip
    paints = city.painted(made["houses"], place["groups"], place["rest"], place["seed"])
    box, flat = shape("cube", wall, (1, 1, 1), smooth=False), by_object("roof", 0.9)
    lid = shape("cube", flat, (1, 1, 1), smooth=False)
    for (x, y, w, d, h, c), paint in zip(made["houses"], paints):
        o = tint(put(box, (x, y, h / 2 + 0.04)), city.WALLS[c])
        o.scale = (w, d, h)
        parts = [o]
        if h < 1.6 and c % 2:  # a small house has a tiled roof
            for k in range(3):
                r = tint(put(lid, (x, y, h + 0.07 + 0.08 * k)), (0.5, 0.17, 0.09))
                r.scale = (w * (1.06 - 0.3 * k), d * (1.06 - 0.12 * k), 0.08)
                parts.append(r)
        else:
            r = tint(put(lid, (x + w * 0.12, y, h + 0.12)), [v * 0.6 for v in city.WALLS[c]])  # fmt: skip
            r.scale = (w * 0.45, d * 0.4, 0.18)
            parts.append(r)
        if paint:
            for part in parts:
                turn_into(part, *paint, fps)
    leaf, bark = material("leaf", (0.07, 0.27, 0.08), 0.8), material("bark", (0.2, 0.12, 0.07), 0.9)  # fmt: skip
    crown, trunk = shape("ball", leaf, (1, 1, 1.2)), shape("rod", bark, (0.02, 0.02, 0.3))  # fmt: skip
    for x, y, size in made["trees"]:
        put(crown, (x, y, 0.22 + size)).scale = (size,) * 3
        put(trunk, (x, y, 0.15))
    glow = material("lamp", (1.0, 0.75, 0.4), 0.4, 14 if share else 0.4)
    pole = shape("rod", material("pole", (0.03, 0.03, 0.035), 0.5), (0.012, 0.012, 0.5))
    for x, y in made["lamps"]:
        put(pole, (x, y, 0.25))
        ball(0.035, glow, (x, y, 0.52))
    body, glass = by_object("car", 0.3), material("car_glass", (0.03, 0.04, 0.06), 0.1)
    under, cabin = shape("cube", body, (0.32, 0.15, 0.07), False), shape("cube", glass, (0.17, 0.13, 0.06), False)  # fmt: skip
    beam = shape("cube", material("beam", (1.0, 0.9, 0.7), 0.4, 9 if share else 0.5), (0.01, 0.12, 0.025), False)  # fmt: skip
    for x, y, way, fast, c in made["cars"]:
        o = tint(put(under, (x, y, 0.08)), city.CARS[c])
        for mesh, at in ((cabin, (-0.02, 0, 0.06)), (beam, (0.161, 0, 0))):
            put(mesh, at).parent = o
        side, sign_ = abs(way) == 2, 1 if way > 0 else -1
        o.rotation_euler.z = (0 if sign_ > 0 else math.pi) + (math.pi / 2 if side else 0)  # fmt: skip
        for frame in (1, frames):
            gone = sign_ * fast * (frame - 1) / fps
            o.location = (x, y + gone, 0.08) if side else (x + gone, y, 0.08)
            o.keyframe_insert("location", frame=frame)
        evenly(o)


def curves(thing):
    """The keys of one thing (Blender 4.4 and later keep them in layers)."""
    a = thing.animation_data.action
    if hasattr(a, "fcurves"):
        return list(a.fcurves)
    return [c for layer in a.layers for s in layer.strips for bag in s.channelbags for c in bag.fcurves]  # fmt: skip


def evenly(thing):
    for c in curves(thing):
        for k in c.keyframe_points:
            k.interpolation = "LINEAR"


def held(thing, frames):
    """It jumps after these frames, and is not on its way at them."""
    for c in curves(thing):
        for k in c.keyframe_points:
            if round(k.co.x) in frames:
                k.interpolation = "CONSTANT"


# ---------- a map as a model ----------

LAND = ((0.16, 0.36, 0.13), (0.26, 0.46, 0.17), (0.42, 0.48, 0.17), (0.2, 0.42, 0.24), (0.5, 0.44, 0.22))  # fmt: skip


def land(name, parts, m):
    """A plate in the shape of an area, from 0 to 1 high: its object is scaled to its height."""
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions, c.fill_mode = "2D", "BOTH"
    c.extrude = 0.5
    for part in parts:
        for ring in part:
            s = c.splines.new("POLY")
            s.points.add(len(ring) - 1)
            for p, (x, y) in zip(s.points, ring):
                p.co = (x, y, 0, 1)
            s.use_cyclic_u = True
    c.materials.append(m)
    o = bpy.data.objects.new(name, c)
    bpy.context.collection.objects.link(o)
    return o


def rise(o, at, low, high, fps, path="scale", axis=2):
    """One number of an object from low to high in 0.7 s, a little over it and back."""
    value = getattr(o, path)
    for k in range(9):
        value[axis] = low + (high - low) * moves.back(k / 8)
        o.keyframe_insert(path, index=axis, frame=1 + (at + 0.7 * k / 8) * fps)


def atlas(place, _rnd):
    """The map that prod_stickman_map.py made: place["made"]; pictures of the labels: place["pictures"]."""
    fps, made = place["fps"], place["made"]
    water = material("sea", (0.05, 0.27, 0.4), 0.35)
    cube((0, 0, -atlas_map.THICK - 0.05), (600, 600, 0.1), water)
    plate = by_object("land", 0.75)
    edge = material("border", (0.93, 0.92, 0.86), 0.8)
    for i, a in enumerate(made["areas"]):
        o = tint(land(a["code"], a["parts"], plate), LAND[i * 2 % len(LAND)])
        o.scale.z = atlas_map.THICK
        o.location.z = -atlas_map.THICK / 2
        line = land(a["code"] + "_border", a["parts"], edge)  # a thin light edge on top
        line.data.fill_mode, line.data.extrude, line.data.bevel_depth = "NONE", 0, 0.018
        line.data.bevel_resolution = 0
        if a["paint"]:
            turn_into(o, *a["paint"], fps)
        if a["up"]:
            at, up = a["up"]
            low, high = atlas_map.THICK, atlas_map.THICK + up
            rise(o, at, low, high, fps)
            rise(o, at, -low / 2, up - high / 2, fps, "location")
            rise(line, at, 0, up, fps, "location")
    pole = material("pin", (0.93, 0.92, 0.88), 0.5)
    for x, file in zip(made["labels"], place["pictures"]):
        label(x, file, place["tilt"], pole, fps, place["words"])


def label(x, file, tilt, pole, fps, size):
    """Words on a board over an area, turned up to the camera; it pops up at its second."""
    image = bpy.data.images.load(file)
    image.pack()
    high = 1.0
    wide = high * image.size[0] / image.size[1]
    me = bpy.data.meshes.new("label")
    rim = [(-wide / 2, 0), (wide / 2, 0), (wide / 2, high), (-wide / 2, high)]
    me.from_pydata([(a, 0, b) for a, b in rim], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for k, at in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[k].uv = at
    m = material("label", (1, 1, 1), 0.8)
    shader = m.node_tree.nodes["Principled BSDF"]
    picture = m.node_tree.nodes.new("ShaderNodeTexImage")
    picture.image = image
    links = m.node_tree.links
    links.new(picture.outputs["Color"], shader.inputs["Base Color"])
    links.new(picture.outputs["Alpha"], shader.inputs["Alpha"])
    links.new(picture.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 0.35
    me.materials.append(m)
    stem = max(0.5, x["pole"] / size) if x["pole"] > 1 else x["pole"]
    board, top = put(me, (0, 0, stem)), empty("label")
    board.rotation_euler.x = -tilt
    stick = put(shape("rod", pole, (0.03, 0.03, stem)), (0, 0, stem / 2))
    foot = ball(0.09, pole, (0, 0, 0.05))
    for o in (board, stick, foot):
        o.parent = top
    top.location = (x["x"], x["y"], x["z"])
    for k in range(3):
        rise(top, x["at"] + 0.15, 0.001, size, fps, axis=k)
    for o in (board, stick, foot):  # not there before
        o.hide_render = x["at"] > 0
        o.keyframe_insert("hide_render", frame=1)
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=1 + round((x["at"] + 0.15) * fps))


# ---------- a chart ----------


def seen_between(o, at, to, fps):
    """An object that is there from one second to another (None: to the end)."""
    first = 1 + round(at * fps)
    if first > 1:
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=1)
    o.hide_render = False
    o.keyframe_insert("hide_render", frame=first)
    if to is not None:
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=max(first, 1 + round(to * fps)))


def writing(w, y, fps):
    """Words of a chart on a clear plate that looks to the camera."""
    image = bpy.data.images.load(w["file"])
    image.pack()
    high = w["high"]
    wide = high * image.size[0] / image.size[1]
    me = bpy.data.meshes.new("words")
    rim = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    me.from_pydata(
        [(a * wide / 2, 0, b * high / 2) for a, b in rim], [], [(0, 1, 2, 3)]
    )
    uv = me.uv_layers.new()
    for k, (a, b) in enumerate(rim):
        uv.data[k].uv = ((a + 1) / 2, (b + 1) / 2)
    m = material("words", (1, 1, 1), 1.0)
    shader = m.node_tree.nodes["Principled BSDF"]
    picture = m.node_tree.nodes.new("ShaderNodeTexImage")
    picture.image = image
    links = m.node_tree.links
    links.new(picture.outputs["Color"], shader.inputs["Base Color"])
    links.new(picture.outputs["Alpha"], shader.inputs["Alpha"])
    links.new(picture.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 0.9
    me.materials.append(m)
    o = put(me, (w["x"], y, w["z"]))
    o.visible_shadow = False
    seen_between(o, w["at"], w["to"], fps)


def grown(o, keys, fps, path, axes, of=lambda k: k):
    """Numbers of an object along keys [(second, value)], straight from one to the next."""
    for t, k in keys:
        for axis in axes:
            getattr(o, path)[axis] = of(k)
            o.keyframe_insert(path, index=axis, frame=1 + t * fps)
    evenly(o)


def chart(made, fps):
    """The chart that prod_stickman_chart.py laid out."""
    back, foot = charts.BACK, charts.FOOT
    ends = [w["x"] for w in made["words"]] or [1.0]
    cx = (min(ends) + max(ends)) / 2
    light = lamp("chart_light", "AREA", 95, 4, (1, 0.97, 0.93))
    aim(light, (cx - 1.2, -4.2, 5.2), (cx, back, 1.6))
    if made["foot"]:
        a, b = made["foot"]
        dark = material("plinth", linear((30, 34, 44)), 0.6)
        cube(((a + b) / 2, back, foot / 2), (b - a, 0.6, foot), dark, 0.03, "plinth")
    for i, x in enumerate(made["bars"]):
        m = material(f"bar{i}", linear(x["color"]), 0.45)
        o = put(shape("cube", m, (x["wide"], 0.42, 1), False), (x["x"], back, foot), f"bar{i}")  # fmt: skip
        grown(o, x["keys"], fps, "scale", (2,))
        grown(o, x["keys"], fps, "location", (2,), lambda k: foot + k / 2)
        seen_between(o, x["keys"][0][0], None, fps)
    for i, x in enumerate(made["slices"]):
        m = material(f"slice{i}", linear(x["color"]), 0.45)
        o = land(f"slice{i}", [[x["ring"]]], m)
        o.data.extrude, o.data.bevel_depth = 0.12, 0.012
        o.rotation_euler.x = math.pi / 2
        o.location = (x["x"], back, x["z"])
        grown(o, x["keys"], fps, "scale", (0, 1))
        seen_between(o, x["keys"][0][0], None, fps)
    if made["line"]:
        drawn(made["line"], back, fps)
    for w in made["words"]:
        writing(w, back - 0.32, fps)


def drawn(x, y, fps):
    """The line of a chart, drawn from its first point to its last, each point with a ball."""
    m = material("line", linear(x["color"]), 0.4)
    c = bpy.data.curves.new("line", "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution = "3D", 0.045, 6
    c.use_fill_caps = True
    c.bevel_factor_mapping_end = "SPLINE"
    s = c.splines.new("POLY")
    s.points.add(len(x["points"]) - 1)
    for p, (a, b) in zip(s.points, x["points"]):
        p.co = (a, y, b, 1)
    c.materials.append(m)
    o = bpy.data.objects.new("line", c)
    bpy.context.collection.objects.link(o)
    for t, k in x["keys"]:
        c.bevel_factor_end = max(k, 0.0001)
        c.keyframe_insert("bevel_factor_end", frame=1 + t * fps)
    evenly(c)
    seen_between(o, x["keys"][0][0], None, fps)
    for (a, b), (t, _k) in zip(x["points"], x["keys"]):
        dot = ball(0.085, m, (a, y, b), "point")
        for k in range(3):
            rise(dot, t, 0.001, 1.0, fps, axis=k)
        seen_between(dot, t, None, fps)


# ---------- furniture and things to hold ----------


class Thing:
    """Parts on one empty: it is moved, turned and hidden as a whole. x is forward, y is left."""

    def __init__(self, name, parts):
        self.top = empty(name)
        self.parts = parts
        for o in parts:
            o.parent = self.top

    def show(self, on, loc=(0, 0, 0), turn=(0, 0, 0), size=1.0):
        for o in self.parts:
            o.hide_render = not on
        self.top.location, self.top.rotation_euler = loc, turn
        self.top.scale = (max(size, 0.001),) * 3

    def key(self, frame):
        for k in ("location", "rotation_euler", "scale"):
            self.top.keyframe_insert(k, frame=frame)
        for o in self.parts:
            o.keyframe_insert("hide_render", frame=frame)


def desk():
    wood, metal = material("desk", (0.5, 0.32, 0.18), 0.5), material("metal", (0.35, 0.36, 0.38), 0.3)  # fmt: skip
    seat = material("chair", (0.12, 0.2, 0.32), 0.7)
    lid = cube((0.68, 0, 0.85), (0.015, 0.36, 0.24), metal, 0.006)
    light = cube((0.671, 0, 0.85), (0.004, 0.33, 0.21), material("laptop_glow", (0.6, 0.8, 1.0), 0.4, 2.5))  # fmt: skip
    lid.rotation_euler.y = light.rotation_euler.y = 0.22
    legs = [cube((x, y, 0.34), (0.05, 0.05, 0.68), metal) for x in (0.36, 0.86) for y in (-0.6, 0.6)]  # fmt: skip
    return Thing("desk", [
        cube((0.61, 0, 0.7), (0.62, 1.35, 0.045), wood, 0.012), *legs, lid, light,
        cube((0.53, 0, 0.732), (0.25, 0.36, 0.018), metal, 0.006),
        cube((-0.03, 0, 0.42), (0.42, 0.42, 0.06), seat, 0.025), cube((-0.26, 0, 0.78), (0.05, 0.4, 0.46), seat, 0.025),
        put(shape("rod", metal, (0.03, 0.03, 0.4)), (-0.03, 0, 0.2)), put(shape("cone", metal, (0.24, 0.05, 0.05)), (-0.03, 0, 0.03)),
    ])  # fmt: skip


def bed():
    wood, sheet = material("bed", (0.3, 0.17, 0.09), 0.5), material("sheet", (0.86, 0.85, 0.82), 0.9)  # fmt: skip
    cover, pillow = (
        material("cover", (0.16, 0.3, 0.5), 0.9),
        ball(0.3, sheet, (-0.88, 0, 0.62)),
    )
    pillow.scale = (0.85, 1.35, 0.42)
    return Thing("bed", [
        cube((0, 0, 0.2), (2.3, 1.12, 0.2), wood, 0.02), cube((0, 0, 0.42), (2.2, 1.06, 0.25), sheet, 0.07),
        cube((-1.17, 0, 0.55), (0.08, 1.16, 1.1), wood, 0.03), pillow,
        cube((0.45, 0, 0.6), (1.3, 1.12, 0.2), cover, 0.08), cube((-0.18, 0, 0.62), (0.14, 1.13, 0.2), sheet, 0.06),
    ])  # fmt: skip


def money():
    paper, mark = material("note", (0.05, 0.3, 0.09), 0.8), material("mark", (0.5, 0.72, 0.45), 0.8)  # fmt: skip
    out = []
    for k in (-1, 0, 1):
        for size, m, x in (((0.006, 0.12, 0.24), paper, 0), ((0.008, 0.06, 0.1), mark, 0.001)):  # fmt: skip
            o = cube((x + 0.012 * k, -0.055 * k, 0.1), size, m)
            o.rotation_euler.x = 0.38 * k
            out.append(o)
    return Thing("money", out)


def cup():
    white, sleeve = material("paper", (0.85, 0.83, 0.78), 0.6), material("sleeve", (0.42, 0.22, 0.1), 0.8)  # fmt: skip
    return Thing("cup", [cone(0.055, 0.075, 0.2, (0, 0, 0.04), white), cone(0.066, 0.074, 0.09, (0, 0, 0.04), sleeve),
                         cone(0.082, 0.078, 0.025, (0, 0, 0.15), material("lid", (0.05, 0.05, 0.05), 0.4))])  # fmt: skip


def burger():
    bun = material("bun", (0.75, 0.4, 0.13), 0.55)
    top, low = ball(0.12, bun, (0, 0, 0.035)), ball(0.12, bun, (0, 0, -0.045))
    top.scale, low.scale = (1, 1, 0.62), (1, 1, 0.34)
    return Thing("burger", [top, low, cone(0.128, 0.128, 0.025, (0, 0, 0.022), material("salad", (0.2, 0.5, 0.1), 0.7)),
                            cone(0.122, 0.122, 0.035, (0, 0, -0.01), material("meat", (0.16, 0.06, 0.03), 0.8))])  # fmt: skip


def bag():
    paper, cord = material("bag", (0.7, 0.06, 0.05), 0.7), material("cord", (0.9, 0.88, 0.84), 0.7)  # fmt: skip
    cords = []
    for x in (-0.05, 0.05):
        for y in (-0.06, 0.06):
            o = rod(0.007, cord)
            between(o, V((x, y, -0.16)), V((x * 0.4, y * 0.3, 0.0)))
            cords.append(o)
    return Thing("bag", [cube((0, 0, -0.32), (0.14, 0.3, 0.34), paper, 0.01), cube((0.072, 0, -0.31), (0.004, 0.13, 0.13), cord), *cords])  # fmt: skip


def box():
    card, tape = material("card", (0.55, 0.36, 0.19), 0.85), material("tape", (0.78, 0.62, 0.4), 0.4)  # fmt: skip
    return Thing("box", [cube((0, 0, 0.03), (0.3, 0.36, 0.28), card, 0.01), cube((0, 0, 0.03), (0.304, 0.06, 0.284), tape),
                         cube((0.152, 0.09, 0.08), (0.004, 0.1, 0.07), material("label", (0.88, 0.88, 0.86), 0.7))])  # fmt: skip


def phone():
    screen = cube((-0.012, 0, 0), (0.004, 0.1, 0.19), material("glow", (0.5, 0.8, 1.0), 0.4, 5))  # fmt: skip
    return Thing("phone", [cube((0, 0, 0), (0.02, 0.12, 0.22), material("phone", (0.02, 0.02, 0.03), 0.2), 0.01), screen])  # fmt: skip


def sign(picture):
    """A board with the words of the picture prod_stickman.py drew: Blender cannot set Thai."""
    wood = material("sign", (0.42, 0.25, 0.12), 0.7)
    me = bpy.data.meshes.new("sign_face")
    me.from_pydata([(0.022, y, z) for y, z in ((-0.36, -0.22), (0.36, -0.22), (0.36, 0.22), (-0.36, 0.22))], [], [(0, 1, 2, 3)])  # fmt: skip
    uv = me.uv_layers.new()
    for k, at in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[k].uv = at
    m = material("words", (1, 1, 1), 0.8)
    image = m.node_tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(picture)
    image.image.pack()  # the saved .blend keeps it
    m.node_tree.links.new(image.outputs[0], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])  # fmt: skip
    me.materials.append(m)
    return Thing("sign", [cube((0, 0, 0), (0.035, 0.76, 0.48), wood, 0.012), put(me)])


def worn(kind, col, head, eyes=(0.09, 0.03, 0.078, 0.272)):
    """What tells the two characters apart: parts on the head, x is where the face looks."""
    out = []
    if kind == "cap":
        cloth = material("cap", col, 0.75)
        crown, brim = ball(1, cloth, (-0.04, 0, 0.13), "cap"), ball(1, cloth, (0.17, 0, 0.205), "brim")  # fmt: skip
        crown.scale, crown.rotation_euler.y = (0.252, 0.258, 0.19), -0.28
        brim.scale, brim.rotation_euler.y = (0.17, 0.17, 0.018), 0.06
        if eyes[1] < 0:  # at the edge of the cap over the simple face, not on it
            brim.location.z, brim.rotation_euler.y = 0.165, 0.16
        out = [crown, brim]
    elif kind == "bow":
        cloth = material("bow", col, 0.7)
        for side in (1, -1):
            loop = cone(0.09, 0.02, 0.15, (0.03, side * 0.095, 0.305), cloth)
            loop.rotation_euler.x = side * math.pi / 2
            loop.scale = (0.5, 1, 1)
            out.append(loop)
        out.append(ball(0.036, cloth, (0.03, 0, 0.305), "bow"))
    elif kind == "glasses":
        frame = material("glasses", col, 0.35)
        y, z, r, x = eyes  # aside, up, radius, ahead
        for side in (1, -1):
            bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.011, location=(x, side * y, z), rotation=(0, math.pi / 2, 0))  # fmt: skip
            out.append(bpy.context.object)
            out[-1].data.materials.append(frame)
        out.append(cube((x + 0.004, 0, z + 0.01), (0.012, 0.03, 0.014), frame, 0.004))
        for side in (1, -1):
            arm = rod(0.009, frame)
            between(
                arm,
                V((x - 0.012, side * (y + r - 0.003), z + 0.01)),
                V((0.0, side * 0.272, 0.05)),
            )
            out.append(arm)
    for o in out:
        o.parent = head


THINGS = {"phone": phone, "money": money, "cup": cup, "burger": burger, "bag": bag, "box": box}  # fmt: skip
SEATS = {"desk": desk, "bed": bed}


def carried(kind, right, left, f, tip, yaw):
    """Where a held thing is and how it is turned, from the two hands."""
    mid = (right + left) / 2
    # a bag hangs 0.49 m down: near the ground it lies down
    lies = math.acos(max(0.0, min(1.0, (right.z - 0.09) / 0.49)))
    return {
        "phone": lambda: (right + f * 0.04 + UP * 0.09, (0, 0.35, yaw)),
        "money": lambda: (right + f * 0.03 + UP * 0.03, (0, -0.1, yaw)),
        "cup": lambda: (right + f * (0.07 - 0.03 * tip) + UP * 0.02, (0, -1.0 * tip, yaw)),
        "burger": lambda: (mid + f * 0.03 + UP * 0.03, (0, 0, yaw)),
        "bag": lambda: (right, (0, -lies, yaw)),
        "box": lambda: (mid + f * 0.06, (0, 0, yaw)),
        "sign": lambda: (mid + f * 0.07 + UP * 0.05, (0, -0.08, yaw)),
    }[kind]()  # fmt: skip


# ---------- over the head ----------


class Tag:
    """The name of a character on a plate over the head: as large in the picture near and far."""

    def __init__(self, file):
        image = bpy.data.images.load(file)
        image.pack()
        self.wide = image.size[0] / image.size[1]
        me = bpy.data.meshes.new("tag")
        a = self.wide / 2
        me.from_pydata([(-a, 0, 0), (a, 0, 0), (a, 1, 0), (-a, 1, 0)], [], [(0, 1, 2, 3)])  # fmt: skip
        uv = me.uv_layers.new()
        for k, at in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv.data[k].uv = at
        m = material("tag", (0, 0, 0), 1.0)
        shader, links = m.node_tree.nodes["Principled BSDF"], m.node_tree.links
        picture = m.node_tree.nodes.new("ShaderNodeTexImage")
        picture.image = image
        links.new(picture.outputs["Alpha"], shader.inputs["Alpha"])
        links.new(picture.outputs["Color"], shader.inputs["Emission Color"])
        shader.inputs["Emission Strength"].default_value = 1.0
        me.materials.append(m)
        self.o = put(me, name="tag")
        self.o.rotation_mode = "QUATERNION"
        self.o.visible_shadow = self.o.visible_diffuse = self.o.visible_glossy = False

    def put(self, head, big, camera, seen, room, top=0.0, rise=1.0, free=0.96):
        """seen: how much of the world is in the picture, metres; room: the widest it may be;
        top: how far the hair or the hat goes over the middle of the head;
        rise: how far up the picture goes, for a metre away from the camera;
        free: how much of that nothing else covers."""
        size = min(0.052 * seen, room / self.wide)
        self.o.location = head + UP * (
            max(0.27 * big + 0.09, top * big + 0.03) + 0.02 * seen
        )
        turn, near = camera.rotation_euler.to_quaternion(), 1.0
        at = turn.inverted() @ (self.o.location - camera.location)
        face = turn.inverted() @ (head - camera.location)
        edge = -at.z * rise * free - size
        if (
            at.y > edge and abs(face.y) < -face.z * rise
        ):  # it would be cut: over the hat, not above it
            at.y, near = edge, 0.7
            self.o.location = camera.location + turn @ at * near
        self.o.scale = (size * near,) * 3
        self.o.rotation_quaternion = turn

    def key(self, frame):
        for k in ("location", "rotation_quaternion", "scale"):
            self.o.keyframe_insert(k, frame=frame)


def letter(text, col, size):
    c = bpy.data.curves.new(f"fx_{text}", "FONT")
    c.body, c.size, c.extrude, c.bevel_depth = text, size, 0.03, 0.012
    c.align_x, c.align_y = "CENTER", "CENTER"
    c.offset = 0.012  # bolder
    c.materials.append(material(f"fx_{text}", col, 0.5, 0.25))
    o = bpy.data.objects.new(f"fx_{text}", c)
    bpy.context.collection.objects.link(o)
    o.rotation_mode = "QUATERNION"
    return o


class Fx:
    """! ? z over the head, turned to the camera, and drops of sweat or tears on it."""

    def __init__(self, kinds, head, face=None, big=1.0):
        self.big = big  # how big the head is
        self.head, self.face = head, face or (lambda: head.location)
        red, violet, blue = (0.85, 0.02, 0.01), (0.12, 0.08, 0.6), (0.12, 0.35, 0.95)
        self.letters = {}
        for kind, text, col, size, count in (("exclaim", "!", red, 0.5, 1), ("question", "?", violet, 0.46, 1), ("zzz", "Z", blue, 0.34, 3)):  # fmt: skip
            if kind in kinds:
                self.letters[kind] = [letter(text, col, size) for _ in range(count)]
        self.drops = {}
        water = material("water", (0.06, 0.32, 0.95), 0.1, 0.12)
        for kind, count in (("sweat", 2), ("tears", 6)):
            if kind in kinds:
                self.drops[kind] = [ball(0.034, water, name=kind) for _ in range(count)]
        for row in self.drops.values():
            for o in row:
                o.parent = head

    def put(self, p, t, camera):
        now, since = p["fx"], p["since"]
        head = self.face()
        look = (camera.location - head).normalized()
        side = UP.cross(look).normalized()
        for kind, row in self.letters.items():
            for i, o in enumerate(row):
                o.hide_render = now != kind
                if kind == "zzz":
                    c = (t / 2.4 + i / 3) % 1.0
                    o.location = head + side * (0.2 * self.big + 0.3 * c) + UP * (0.28 * self.big + 0.5 * c) + look * 0.2  # fmt: skip
                    size = (0.35 + 0.75 * c) * min(1.0, 5 * c, 5 * (1 - c))
                else:
                    pop = moves.back(since / 0.22) * (
                        1 - moves.ease((since - 1.4) / 0.2)
                    )
                    o.location = head + side * 0.38 * self.big + UP * (0.2 * self.big + 0.02 * math.sin(t * 9)) + look * 0.1  # fmt: skip
                    size = pop
                o.scale = (max(size, 0.001),) * 3
                o.rotation_quaternion = look.to_track_quat("Z", "Y")
        for kind, row in self.drops.items():
            for i, o in enumerate(row):
                o.hide_render = now != kind
                s = 1 if i % 2 else -1
                if kind == "tears":
                    c = (t * 1.5 + (i // 2) / 3 + 0.2 * (i % 2)) % 1.0
                    # down the cheek, on the ball of the head
                    y, z = s * (0.095 + 0.05 * c), -0.01 - 0.2 * c
                else:
                    c = (t * 0.8 + 0.5 * i) % 1.0
                    y, z = s * 0.19, 0.12 - 0.17 * c
                o.location = (math.sqrt(max(0.27**2 - y * y - z * z, 0)), y, z)
                k = min(1.0, 6 * c, 6 * (1 - c)) * (1.35 if kind == "sweat" else 1.0)
                o.scale = (0.6 * max(k, 0.001), 0.8 * max(k, 0.001), 1.35 * max(k, 0.001))  # fmt: skip

    def key(self, frame):
        for row in (*self.letters.values(), *self.drops.values()):
            for o in row:
                o.keyframe_insert("location", frame=frame)
                o.keyframe_insert("scale", frame=frame)
                o.keyframe_insert("hide_render", frame=frame)
                if o.rotation_mode == "QUATERNION":
                    o.keyframe_insert("rotation_quaternion", frame=frame)


PLACES = {"street": street, "room": room, "studio": studio, "office": office, "cafe": cafe, "city": town, "map": atlas}  # fmt: skip
