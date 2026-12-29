"""The Blender side of prod ai stickman: one shot, built, moved by prod_stickman_moves.py and rendered.

blender -b --factory-startup -P prod_stickman_blend.py -- <job.json>   (prod_stickman.py starts it)
Every frame is keyed on the objects, so the saved .blend can be opened and changed by hand."""

import json
import math
import os
import pathlib
import random
import sys

import bpy
from mathutils import Vector as V

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_stickman_moves as moves  # noqa: E402
import prod_stickman_stage as stage  # noqa: E402
from prod_stickman_stage import (  # noqa: E402
    TIMES, UP, aim, ball, between, cube, empty, lamp, linear, material, rod,
)  # fmt: skip

FACING = {"side": 0.0, "front": -1.05, "close": -1.15, "wide": -1.15}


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
    def __init__(self, look, acts, picture=None):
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
        kinds = {a["hold"] for a in acts} - {"none"}
        self.things = {k: stage.sign(picture) if k == "sign" else stage.THINGS[k]() for k in sorted(kinds)}  # fmt: skip
        seats = {moves.SEATS[a["move"]] for a in acts if a["move"] in moves.SEATS}
        self.seats = {k: stage.SEATS[k]() for k in sorted(seats)}
        self.glow = lamp("phone_light", "POINT", 0, 0.1, (0.55, 0.8, 1))
        self.moving = [*self.rods.values(), *self.joints.values(), *self.hands, *self.feet, self.head, *self.eyes,
                       *self.brows, self.mouth, self.scarf, self.tail, self.glow]  # fmt: skip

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
            leg = world(p["feet"][i]) - hip
            # square to the leg: forward for who stands, up for who lies on the back
            knee, ankle = ik(hip, hip + leg, 0.43, 0.43, UP * leg.dot(f) - f * leg.z)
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
            self.eyes[i].scale = (0.45, 0.85 * p["eye"] * (1 + 0.2 * p["lid"]), 1.35 * p["eye"] * (1 - 0.88 * p["lid"]))  # fmt: skip
            self.brows[i].location = (0.262, side * 0.09, 0.125 + p["brow_up"])
            self.brows[i].rotation_euler = (side * p["brow"], 0, 0)
        self.mouth.location = (0.256, 0, -0.085)
        self.mouth.scale = (0.35, *p["mouth"])
        self.scarf.location = c + spine * 0.09
        self.scarf.rotation_euler = (0, p["lean"], yaw)
        self.tail.location = c - f * 0.12 + s * 0.05 - UP * 0.12
        self.tail.rotation_euler = (0, 0.35 + p["flap"], yaw)
        left, right = self.hands[0].location, self.hands[1].location
        for kind, thing in self.things.items():
            on = p["hold"] == kind
            thing.show(on, *stage.carried(kind, right, left, f, p["tip"], yaw))
        for kind, seat in self.seats.items():
            seat.show(p["seat"] == kind, base, (0, 0, yaw), p["grown"])
        self.glow.data.energy = 7 if p["hold"] == "phone" else 0
        self.glow.location = right - f * 0.08 + UP * 0.14

    def key(self, frame):
        for o in self.moving:
            o.keyframe_insert("location", frame=frame)
            o.keyframe_insert("rotation_quaternion" if o.rotation_mode == "QUATERNION" else "rotation_euler", frame=frame)  # fmt: skip
            o.keyframe_insert("scale", frame=frame)
        for thing in (*self.things.values(), *self.seats.values()):
            thing.key(frame)
        self.glow.data.keyframe_insert("energy", frame=frame)


# ---------- camera, light, render ----------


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
    stage.PLACES[place["kind"]](place, random.Random(place["seed"]))
    if place["time"] == "day":
        sun = lamp("sun", "SUN", 2.0 if place["kind"] == "street" else 0.6, 0.05, warm)
        sun.rotation_euler = (0.75, 0.25, 0.5)
    dim = 0.55 if place["time"] == "day" else 1.0
    key = lamp("key", "AREA", 260 * dim, 2.2, warm)
    rim = lamp("rim", "AREA", 300 * dim, 1.6, cool)
    man = Stickman(job["character"], shot["do"], job.get("sign_picture"))
    fx = stage.Fx({a.get("fx", "none") for a in shot["do"]}, man.head)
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
        turn = yaw * (1 - p["side"])
        man.put(p, x, y, turn)
        man.key(i + 1)
        low = (
            min(p["hip"], moves.HIP) - p["aim"][1]
        )  # the camera does not hop with a jump
        cx, cy = x + p["aim"][0] * math.cos(turn), y + p["aim"][0] * math.sin(turn)
        hip = low if hip is None else hip + (low - hip) * min(1, 5 / fps)
        at, to, lens, stop = view(kind, cx, cy, hip, t, tall)
        if shot.get("zoom") is not None and t > shot["zoom"]:
            k = moves.ease((t - shot["zoom"]) / 0.16)
            to = moves.mix(list(to), list(man.head.location), 0.85 * k)
            lens *= 1 + (0.35 if kind == "close" else 0.8) * k
        aim(cam, at, to)
        focus.location = to
        fx.put(p, t, cam)
        fx.key(i + 1)
        cam.data.lens, cam.data.dof.aperture_fstop = lens, stop
        aim(key, (cx + 1.5, cy - 2.7, 2.9), (cx, cy, 1.1))
        aim(rim, (cx - 2.0, cy + 1.8, 2.8), (cx, cy, 1.2))
        for o in (cam, focus, key, rim):
            o.keyframe_insert("location", frame=i + 1)
            o.keyframe_insert("rotation_euler", frame=i + 1)
        cam.data.keyframe_insert("lens", frame=i + 1)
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
