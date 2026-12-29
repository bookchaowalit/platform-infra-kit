"""The Blender side of prod ai stickman: one shot, built, moved by prod_stickman_moves.py and rendered.

blender -b --factory-startup -P prod_stickman_blend.py -- <job.json>   (prod_stickman.py starts it)
Every frame is keyed on the objects, so the saved .blend can be opened and changed by hand."""

import itertools
import json
import math
import os
import pathlib
import random
import sys

import bmesh
import bpy
from mathutils import Vector as V

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_stickman_moves as moves  # noqa: E402

UP = V((0, 0, 1))
FACING = {"side": 0.0, "front": -1.05, "close": -1.15, "wide": -1.15}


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


def studio(place, _rnd):
    c = material("backdrop", linear(place["color"]), 0.8)
    cube((0, 0, -0.05), (90, 14, 0.1), c)
    cube((0, 4.5, 6.0), (90, 0.2, 12.2), c)
    # an even light on the backdrop, so that its colour is the one asked for
    aim(
        lamp("backdrop_light", "AREA", 260, 9, (1, 1, 1)), (0, -4.5, 6.5), (0, 4.5, 1.5)
    )


# ---------- the character ----------


def ik(a, t, l1, l2, bend):
    d = t - a
    n = max(min(d.length, (l1 + l2) * 0.999), 1e-3)
    u = d.normalized()
    k = (l1 * l1 - l2 * l2 + n * n) / (2 * n)
    h = math.sqrt(max(l1 * l1 - k * k, 0))
    b = (bend - u * bend.dot(u)).normalized()
    return a + u * k + b * h, a + u * n


class Stickman:
    def __init__(self, look):
        skin = material("skin", linear(look["skin"]), 0.45)
        ink = material("ink", (0.01, 0.01, 0.012), 0.3)
        cloth = material("scarf", linear(look["scarf"]), 0.8)
        r = 0.052
        self.rods = {n: rod(r, skin, n) for n in ("torso", "neck", "upper_arm_l", "upper_arm_r", "forearm_l", "forearm_r", "thigh_l", "thigh_r", "shin_l", "shin_r")}  # fmt: skip
        self.joints = {n: ball(r * 1.02, skin, name=n) for n in ("hip", "chest", "elbow_l", "elbow_r", "knee_l", "knee_r", "ankle_l", "ankle_r")}  # fmt: skip
        self.hands = [ball(0.07, skin, name=f"hand_{s}") for s in "lr"]
        self.feet = [ball(0.085, skin, name=f"foot_{s}") for s in "lr"]
        self.head = empty("head")
        self.skull = ball(0.27, skin, name="skull")
        self.eyes = [ball(0.042, ink, name=f"eye_{s}") for s in "lr"]
        self.brows = [cube((0, 0, 0), (0.016, 0.1, 0.02), ink, 0.008, f"brow_{s}") for s in "lr"]  # fmt: skip
        self.mouth = ball(0.05, ink, name="mouth")
        for o in (self.skull, *self.eyes, *self.brows, self.mouth):
            o.parent = self.head
        bpy.ops.mesh.primitive_torus_add(major_radius=0.1, minor_radius=0.05)
        self.scarf = bpy.context.object
        self.scarf.name = "scarf"
        self.scarf.data.materials.append(cloth)
        bpy.ops.object.shade_smooth()
        self.tail = cube((0, 0, 0), (0.035, 0.11, 0.4), cloth, 0.015, "scarf_tail")
        self.phone = cube((0, 0, 0), (0.02, 0.12, 0.22), material("phone", (0.02, 0.02, 0.03), 0.2), 0.01, "phone")  # fmt: skip
        self.screen = cube((0, 0, 0), (0.004, 0.1, 0.19), material("glow", (0.5, 0.8, 1.0), 0.4, 5), name="phone_screen")  # fmt: skip
        self.screen.parent = self.phone
        self.screen.location = (-0.012, 0, 0)
        self.glow = lamp("phone_light", "POINT", 0, 0.1, (0.55, 0.8, 1))
        self.moving = [*self.rods.values(), *self.joints.values(), *self.hands, *self.feet, self.head, *self.eyes,
                       *self.brows, self.mouth, self.scarf, self.tail, self.phone, self.glow]  # fmt: skip

    def put(self, p, x, y, yaw):
        f = V((math.cos(yaw), math.sin(yaw), 0))
        s = V((-f.y, f.x, 0))
        base = V((x, y, 0))

        def world(q):
            return base + f * q[0] + s * q[1] + UP * q[2]

        spine = UP * math.cos(p["lean"]) + f * math.sin(p["lean"])
        h = world((0, 0, p["hip"]))
        c = h + spine * 0.46 * p["stretch"]
        n = c + spine * 0.12 * p["stretch"]
        between(self.rods["torso"], h, c)
        between(self.rods["neck"], c, n)
        self.joints["hip"].location, self.joints["chest"].location = h, c
        e = p["elbow"]
        for i, (side, lr) in enumerate(((1, "l"), (-1, "r"))):
            hip = h + s * side * 0.05
            knee, ankle = ik(hip, world(p["feet"][i]), 0.43, 0.43, f)
            between(self.rods[f"thigh_{lr}"], hip, knee)
            between(self.rods[f"shin_{lr}"], knee, ankle)
            self.joints[f"knee_{lr}"].location = knee
            self.joints[f"ankle_{lr}"].location = ankle
            self.feet[i].location = ankle + f * 0.05
            self.feet[i].scale = (1.35, 0.85, 0.6)
            self.feet[i].rotation_euler.z = yaw
            shoulder = c + s * side * 0.05
            elbow, hand = ik(shoulder, world(p["hands"][i]), 0.31, 0.31, -f * (1 - e) - UP * (0.4 + e) + s * side * (0.5 - 0.2 * e))  # fmt: skip
            between(self.rods[f"upper_arm_{lr}"], shoulder, elbow)
            between(self.rods[f"forearm_{lr}"], elbow, hand)
            self.joints[f"elbow_{lr}"].location = elbow
            self.hands[i].location = hand
        self.head.location = n + spine * 0.24
        self.head.rotation_euler = (p["tilt"], p["nod"], yaw + p["turn"])
        q = 1 / math.sqrt(p["stretch"])
        self.head.scale = (q, q, p["stretch"])
        for i, side in enumerate((1, -1)):
            self.eyes[i].location = (0.255, side * 0.085, 0.03)
            self.eyes[i].scale = (0.45, 0.85 * p["eye"], 1.35 * p["eye"])
            self.brows[i].location = (0.262, side * 0.09, 0.125 + p["brow_up"])
            self.brows[i].rotation_euler = (side * p["brow"], 0, 0)
        self.mouth.location = (0.256, 0, -0.085)
        self.mouth.scale = (0.35, *p["mouth"])
        self.scarf.location = c + spine * 0.09
        self.scarf.rotation_euler = (0, p["lean"], yaw)
        self.tail.location = c - f * 0.12 + s * 0.05 - UP * 0.12
        self.tail.rotation_euler = (0, 0.35 + p["flap"], yaw)
        has = p["hold"] == "phone"
        self.phone.hide_render = self.screen.hide_render = not has
        self.glow.data.energy = 7 if has else 0
        self.phone.location = self.hands[1].location + f * 0.04 + UP * 0.09
        self.phone.rotation_euler = (0, 0.35, yaw)
        self.glow.location = self.phone.location - f * 0.12 + UP * 0.05

    def key(self, frame):
        for o in self.moving:
            o.keyframe_insert("location", frame=frame)
            o.keyframe_insert("rotation_quaternion" if o.rotation_mode == "QUATERNION" else "rotation_euler", frame=frame)  # fmt: skip
            o.keyframe_insert("scale", frame=frame)
        for o in (self.phone, self.screen):
            o.keyframe_insert("hide_render", frame=frame)
        self.glow.data.keyframe_insert("energy", frame=frame)


# ---------- camera, light, render ----------


def aim(o, at, to):
    o.location = at
    o.rotation_euler = (V(to) - V(at)).to_track_quat("-Z", "Y").to_euler()


def view(kind, x, y, hip, t, tall):
    """Where the camera is, what it looks at, its lens and its aperture; it goes with the body."""
    low = moves.HIP - hip  # how far down the body is (sitting)
    if kind == "side":
        at, to, lens, stop = (x + 2.7, y - 3.3, 1.0), (x + 0.1, y, 1.02 - 0.3 * low), 40, 1.8  # fmt: skip
    elif kind == "close":
        at, to, lens, stop = (x + 0.95, y - 2.1, 1.32 - low), (x, y, 1.38 - low), 46, 1.6  # fmt: skip
    elif kind == "wide":
        at, to, lens, stop = (x + 1.2, y - 6.2, 1.5), (x, y, 1.15 - 0.2 * low), 36, 2.8  # fmt: skip
    else:
        at, to, lens, stop = (x + 0.8, y - 3.5, 1.1 - 0.2 * low), (x, y, 1.0 - 0.3 * low), 38, 2.0  # fmt: skip
    if not tall:  # a wide picture is lower: stand further away
        at = tuple(b + (a - b) * 1.35 for a, b in zip(at, to))
    push = 1 - 0.15 * (1 - math.exp(-t / 7.5))  # a slow move in, never past 15%
    at = tuple(b + (a - b) * push for a, b in zip(at, to))
    return (*at[:2], max(at[2], 0.25)), to, lens, stop


def gpu():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.refresh_devices()
        except TypeError:
            continue
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            return True
    return False


def main(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    shot, place = job["shot"], job["place"]
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU" if gpu() else "CPU"
    sc.cycles.samples = job["samples"]
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 5
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = job["size"]
    sc.render.fps = job["fps"]
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sky, strength, warm, cool, _share = TIMES[place["time"]]
    sc.world = bpy.data.worlds.new("sky")
    sc.world.use_nodes = True
    back = sc.world.node_tree.nodes["Background"]
    back.inputs[0].default_value = (*sky, 1)
    back.inputs[1].default_value = strength
    if place["kind"] == "studio":
        back.inputs[0].default_value = (0.5, 0.5, 0.5, 1)
    {"street": street, "room": room, "studio": studio}[place["kind"]](place, random.Random(place["seed"]))  # fmt: skip
    if place["time"] == "day":
        sun = lamp("sun", "SUN", 2.0 if place["kind"] == "street" else 0.6, 0.05, warm)
        sun.rotation_euler = (0.75, 0.25, 0.5)
    dim = 0.55 if place["time"] == "day" else 1.0
    key = lamp("key", "AREA", 260 * dim, 2.2, warm)
    rim = lamp("rim", "AREA", 300 * dim, 1.6, cool)
    man = Stickman(job["character"])
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    focus = empty("focus")
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus

    frames, fps = job["frames"], job["fps"]
    sc.frame_start, sc.frame_end = 1, frames
    kind, yaw = shot["camera"], FACING[shot["camera"]]
    walked = moves.travelled(shot["do"], frames / fps)
    if walked:
        yaw = 0.0  # who walks goes along the street, seen from the side and in front
    x0, y = shot["at"] - walked / 2, 0.6
    tall = job["size"][1] > job["size"][0]
    hip, lips = None, shot.get("lips")
    acts = [{**a, "voiced": True} for a in shot["do"]] if lips else shot["do"]
    for i in range(frames):
        t = i / fps
        p = moves.pose(acts, t)
        if lips:
            p["mouth"] = moves.spoken(p["mouth"], lips[i])
        if walked:
            p["turn"] -= 0.35  # the face a little to the camera
        x = x0 + p["go"]
        man.put(p, x, y, yaw)
        man.key(i + 1)
        low = min(p["hip"], moves.HIP)  # the camera does not hop with a jump
        hip = low if hip is None else hip + (low - hip) * min(1, 5 / fps)
        at, to, lens, stop = view(kind, x, y, hip, t, tall)
        aim(cam, at, to)
        focus.location = to
        cam.data.lens, cam.data.dof.aperture_fstop = lens, stop
        aim(key, (x + 1.5, y - 2.7, 2.9), (x, y, 1.1))
        aim(rim, (x - 2.0, y + 1.8, 2.8), (x, y, 1.2))
        for o in (cam, focus, key, rim):
            o.keyframe_insert("location", frame=i + 1)
            o.keyframe_insert("rotation_euler", frame=i + 1)
    if job.get("blend"):
        bpy.ops.wm.save_as_mainfile(filepath=job["blend"], compress=True)
    done = []
    for n in job.get("only") or range(1, frames + 1):
        sc.frame_set(n)
        sc.render.filepath = os.path.join(job["out"], f"{n:04d}.png")
        bpy.ops.render.render(write_still=True)
        done.append(n)
    print("RESULT " + json.dumps({"frames": len(done), "device": sc.cycles.device}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main(
        json.loads(pathlib.Path(sys.argv[sys.argv.index("--") + 1]).read_text("utf-8"))
    )
