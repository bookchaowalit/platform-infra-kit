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
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Quaternion
from mathutils import Vector as V

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_stickman_animals as animals  # noqa: E402
import prod_stickman_being as beings  # noqa: E402
import prod_stickman_being_blend as being_blend  # noqa: E402
import prod_stickman_block as blocks  # noqa: E402
import prod_stickman_body as bodies  # noqa: E402
import prod_stickman_chart as charts  # noqa: E402
import prod_stickman_chibi as chibi  # noqa: E402
import prod_stickman_city as city  # noqa: E402
import prod_stickman_clothes as clothes  # noqa: E402
import prod_stickman_crowd as people  # noqa: E402
import prod_stickman_dread as dread  # noqa: E402
import prod_stickman_stop as stop  # noqa: E402
import prod_stickman_effects as effects  # noqa: E402
import prod_stickman_effects_blend as drawn_effects  # noqa: E402
import prod_stickman_face as faces  # noqa: E402
import prod_stickman_feel as feel  # noqa: E402
import prod_stickman_film as film  # noqa: E402
import prod_stickman_film_blend as film_blend  # noqa: E402
import prod_stickman_fingers as fingers  # noqa: E402
import prod_stickman_flat as flat  # noqa: E402
import prod_stickman_map as atlas  # noqa: E402
import prod_stickman_moves as moves  # noqa: E402
import prod_stickman_pet as pets  # noqa: E402
import prod_stickman_places as places  # noqa: E402
import prod_stickman_pov as pov  # noqa: E402
import prod_stickman_pov_blend as pov_blend  # noqa: E402
import prod_stickman_ride as rides  # noqa: E402
import prod_stickman_rooms as rooms  # noqa: E402
import prod_stickman_stage as stage  # noqa: E402
import prod_stickman_things as things  # noqa: E402
import prod_stickman_vehicles as vehicles  # noqa: E402
import prod_stickman_weather as weather  # noqa: E402
from prod_stickman_stage import (  # noqa: E402
    TIMES,
    UP,
    aim,
    ball,
    between,
    cube,
    empty,
    lamp,
    linear,
    material,
    rod,
)  # fmt: skip

SWING = 8.4  # the most an elbow turns around its arm, radians a second
CLOSE = 0.22  # the least from a shoulder to its hand, metres
BUILT = {**places.PLACES, **rooms.PLACES, **dread.PLACES, **stop.PLACES}
THINGS = {**stage.THINGS, **things.THINGS}
HIGH = ("above", "fly")  # cameras over a city or a map
TILT = {"city": 0.8, "map": 0.95}  # how far they look down
ROOM = {"sleep": 0.75, "fall": 0.55, "type": 0.35, "sign": 0.5}
FACING = {
    "side": 0.0,
    "front": -1.05,
    "close": -1.15,
    "wide": -1.15,
    "crowd": -1.3,
    "above": -1.3,
    "fly": -1.05,
    "chart": -1.05,
    "pov": -math.pi / 2,
}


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
    style = "round"  # or line (thin and black, a white head), block (made of boxes), chibi (a big head)
    inked = False  # it is drawn, not lit
    cartoon = None  # cartoon: eyes with pupils and lids, a mouth with teeth; simple: small dark eyes; else dots

    def __init__(self, look, acts, picture=None, lit=True, grows=False):
        before = set(bpy.data.objects)
        line, block = self.style == "line", self.style == "block"
        self.big = self.style == "chibi"  # its head
        self.size = chibi.SIZES[look.get("body", "adult")] if self.big else bodies.size_of(look)  # fmt: skip
        self.kind = b = look.get("being")  # what is no plain person
        self.being = None
        if b:
            look = {**look, "skin": b["color"], "clothes": beings.fits(b, look.get("clothes") or {})}  # fmt: skip
            self.size = beings.sized(self.size, b)
        self.limbs, self.thin = (b or {}).get("limbs", 1.0), (b or {}).get("thin", 1.0)
        self.hair_color = ((look.get("clothes") or {}).get("hair") or {}).get("color")
        skin = being_blend.stuff("skin", linear(b["color"]), b["stuff"]) if b else material("skin", (1, 1, 1) if line else linear(look["skin"]), 0.45)  # fmt: skip
        ink = material("ink", (0.01, 0.01, 0.012), 0.3)
        limb = material("limb", (0.01, 0.01, 0.012), 0.3) if line else skin
        if line and look.get("clothes"):  # only what is on the head
            look = {**look, "clothes": {k: v for k, v in look["clothes"].items() if k in ("hair", "wear")}}  # fmt: skip
        # how far aside the arms and the legs begin, and where the face is
        self.aside = (blocks.SHOULDER, blocks.HIP) if block else (0.0, 0.02) if line else (0.05, 0.05)  # fmt: skip
        self.front = blocks.FRONT if block else 0.255
        self.sole = 0.026 if line else 0.0  # how much thinner its feet are
        scarf = look.get("scarf") or [0, 0, 0]
        cloth = material("scarf", linear(scarf), 0.8)
        r = 0.025 if line else 0.052 * self.thin
        palm = 1 + 0.6 * (self.thin - 1)
        self.rods = {n: rod(r, limb, n) for n in ("torso", "neck", "upper_arm_l", "upper_arm_r", "forearm_l", "forearm_r", "thigh_l", "thigh_r", "shin_l", "shin_r")}  # fmt: skip
        self.joints = {n: ball(r * 1.02, limb, name=n) for n in ("hip", "chest", "elbow_l", "elbow_r", "knee_l", "knee_r", "ankle_l", "ankle_r")}  # fmt: skip
        self.hands = [
            ball(0.066 if line else 0.07 * palm, limb, name=f"hand_{s}") for s in "lr"
        ]
        self.feet = [
            ball(0.04 if line else 0.085 * palm, limb, name=f"foot_{s}") for s in "lr"
        ]
        self.head = empty("head")
        if block:
            self.skull = cube((0, 0, 0), (0.42, 0.47, 0.44), skin, 0.03, "skull")
        else:
            self.skull = ball(0.27, skin, name="skull")
        if line:  # a ring around the head, as thick as the body
            ring = ball(0.3, flat.ink(), name="line_head")
            ring.data = ring.data.copy()  # inside out: only its far side is seen
            ring.data.flip_normals()
            ring.data.materials[0].name = "ink_ring"  # a line needs no line of its own
            ring.parent = self.head
            ring.visible_shadow = ring.visible_diffuse = ring.visible_glossy = False  # fmt: skip
        self.drawn, self.gaze, dots = None, (0, 0), []
        if self.cartoon == "simple":
            self.drawn = chibi.Face(self.head, skin, linear(look["skin"]) if not line else (1, 1, 1), look.get("clothes") or {}, b, being_blend.mouth_ground(b) if b else None)  # fmt: skip
        elif self.cartoon:
            on = {x["kind"] for x in (look.get("clothes") or {}).get("wear", [])}
            self.drawn = faces.Face(
                self.head,
                skin,
                bool(on & faces.BRIMS) or look.get("wear") == "cap",
                self.front if block else None,
            )
        else:
            self.eyes = [ball(0.042, ink, name=f"eye_{s}") for s in "lr"]
            self.brows = [cube((0, 0, 0), (0.016, 0.1, 0.02), ink, 0.008, f"brow_{s}") for s in "lr"]  # fmt: skip
            self.mouth = ball(0.05, ink, name="mouth")
            dots = [*self.eyes, *self.brows, self.mouth]
        for o in (self.skull, *dots):
            o.parent = self.head
        over = {"cartoon": [faces.GLASSES], "simple": [chibi.GLASSES]}.get(self.cartoon, [])  # fmt: skip
        if not block:
            stage.worn(look.get("wear"), linear(scarf), self.head, *over)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.1, minor_radius=0.05)
        self.scarf = bpy.context.object
        self.scarf.name = "scarf"
        self.scarf.data.materials.append(cloth)
        bpy.ops.object.shade_smooth()
        self.tail = cube((0, 0, 0), (0.035, 0.11, 0.4), cloth, 0.015, "scarf_tail")
        self.scarf.hide_render = self.tail.hide_render = not look.get("scarf")
        self.boxes = None
        if block:
            self.boxes = blocks.Block(look, skin, self.head, blocks.GLASSES)
            for o in (*self.rods.values(), *self.joints.values(), *self.hands, *self.feet):  # fmt: skip
                o.hide_render = True
            self.scarf.scale = (1.25, 2.1, 1.3)
        self.clothes = (
            clothes.Clothes(
                self.put_on(look["clothes"]),
                self.head,
                *(over or [None]),
                (lambda *a: chibi.hairdo(*a, self.inked)) if self.big else None,
            )
            if look.get("clothes") and not block
            else None
        )
        if self.clothes and not self.clothes.bare_feet:
            for o in self.feet:
                o.hide_render = True
        kinds = {a["hold"] for a in acts} - {"none"}
        self.things = {k: stage.sign(picture) if k == "sign" else THINGS[k]() for k in sorted(kinds)}  # fmt: skip
        seats = {moves.SEATS[a["move"]] for a in acts if a["move"] in moves.SEATS}
        self.seats = {k: stage.SEATS[k]() for k in sorted(seats)}
        self.glow = (
            lamp("phone_light", "POINT", 0, 0.1, (0.55, 0.8, 1))
            if lit
            else empty("no_light")
        )
        self.moving = [*self.rods.values(), *self.joints.values(), *self.hands, *self.feet, self.head,
                       *(self.drawn.moving if self.drawn else dots), self.scarf, self.tail, self.glow]  # fmt: skip
        if self.clothes:
            self.moving += self.clothes.moving
        if self.boxes:
            self.moving += self.boxes.moving
        self.fingers = None
        if any(a.get("hand", "mitten") != "mitten" for a in acts) and not block and not (b and not b["arms"]):  # fmt: skip
            self.fingers = fingers.Fingers(limb, 0.7 if line else 1.0)
            self.moving += self.fingers.moving
        if b:
            self.become(b, skin)
        self.root, self.poles, self.seen = None, [None, None], None
        if (
            self.size != bodies.SIZES["adult"] or grows
        ):  # all of it hangs on one empty of that size
            self.root = empty("body")
            for o in set(bpy.data.objects) - before - {self.root}:
                if o.parent is None:
                    o.parent = self.root
            self.moving.append(self.root)

    def become(self, b, skin):
        """The parts of a being, in the place of those that it has not."""
        self.being = being_blend.Being(self, b, skin, self.inked)
        self.moving += self.being.moving
        gone = [] if b["under"] == "two" else [*(self.rods[f"{n}_{lr}"] for n in ("thigh", "shin") for lr in "lr"), *(self.joints[f"{n}_{lr}"] for n in ("knee", "ankle") for lr in "lr"), *self.feet]  # fmt: skip
        if not b["arms"]:
            gone += [*(self.rods[f"{n}_{lr}"] for n in ("upper_arm", "forearm") for lr in "lr"), *(self.joints[f"elbow_{lr}"] for lr in "lr"), *self.hands, self.rods["torso"], self.rods["neck"], self.joints["hip"], self.joints["chest"], self.scarf, self.tail]  # fmt: skip
        for o in gone:
            o.hide_render = True
        if self.being.jaw and self.drawn:  # it talks with a beak
            for layer in self.drawn.mouth.values():
                layer.o.hide_render = True
        if b["arms"] and b["stuff"] in ("fur", "metal", "wood"):  # paws, gloves
            for o in (*self.hands, *(self.feet if b["under"] == "two" else ())):
                o.data = o.data.copy()
                o.data.materials[0] = self.being.second
            if self.fingers:
                me = self.fingers.moving[0].data.copy()
                me.materials[0] = self.being.second
                for o in self.fingers.moving:
                    o.data = me

    def put_on(self, worn):
        """Without what the simple face draws by itself."""
        if self.cartoon != "simple":
            return worn
        return {**worn, "wear": [x for x in worn.get("wear", []) if x["kind"] != "tired"]}  # fmt: skip

    def top(self):
        """How far the hair or the hat goes over the middle of the head, for a head of the usual size."""
        bpy.context.view_layer.update()
        back = self.head.matrix_world.inverted()
        worn = [o for o in self.head.children_recursive if o.type == "MESH"]
        return max(((back @ o.matrix_world @ V(c)).z for o in worn for c in o.bound_box), default=0.27)  # fmt: skip

    def face(self):
        """Where the head is in the world."""
        at = self.head.location
        return self.root.location + at * self.root.scale if self.root else at

    def eased(self, i, pole, arm, since):
        """The way an elbow points, turned a little at most since seconds ago: where the arm comes to
        lie along the pole the elbow would jump to the other side."""
        u = arm.normalized()
        new = (pole - u * pole.dot(u)).normalized()
        if self.poles[i] and since is not None:
            old = self.poles[i] - u * self.poles[i].dot(u)
            old.normalize()
            way = math.atan2(old.cross(new).dot(u), old.dot(new))
            if abs(way) > SWING * since:
                new = Quaternion(u, math.copysign(SWING * since, way)) @ old
        self.poles[i] = new
        return new

    def put(self, p, x, y, yaw, flip=1, grip=None):
        """flip -1: the mirror image, so that the right hand is on the camera's side for who looks left.
        grip: (where the left and the right hand hold somebody, how sure they are)."""
        f = V((math.cos(yaw), math.sin(yaw), 0))
        s = V((-f.y, f.x, 0)) * flip
        base = V((x, y, 0))
        wide, high, big = self.size
        held = [None, None]
        # t: the second of this drawing
        since = None if self.seen is None else max(0.0, p.get("t", 0.0) - self.seen)
        self.seen = p.get("t", 0.0)
        if self.root:
            self.root.location, self.root.scale = bodies.sized((x, y), self.size, p)
        if grip:
            held = [None if q is None else V(q) for q in grip[0]]
            if self.root:  # from the world to the size of this body
                held = [q and V([(q[k] - self.root.location[k]) / self.root.scale[k] for k in range(3)]) for q in held]  # fmt: skip

        def world(q):
            return base + f * q[0] + s * q[1] + UP * q[2]

        # the hips go over one foot, the chest stays more in the middle
        spine = UP * math.cos(p["lean"]) + f * math.sin(p["lean"]) - s * 0.9 * p["sway"]
        spine.normalize()
        h = world((0, p["sway"], p["hip"] - self.sole))
        c = h + spine * 0.46 * p["stretch"]
        n = c + spine * 0.12 * p["stretch"]
        between(self.rods["torso"], h, c)
        between(self.rods["neck"], c, n)
        self.joints["hip"].location, self.joints["chest"].location = h, c
        bones = {"torso": (h, c)}
        for i, (side, lr) in enumerate(((1, "l"), (-1, "r"))):
            e = p["elbow"] + i * p["elbow_r"]
            hip = h + s * side * self.aside[1]
            leg = world(p["feet"][i]) - UP * self.sole - hip
            # square to the leg: forward for who stands, up for who lies on the back
            knee, ankle = ik(hip, hip + leg, 0.43, 0.43, UP * leg.dot(f) - f * leg.z)
            between(self.rods[f"thigh_{lr}"], hip, knee)
            between(self.rods[f"shin_{lr}"], knee, ankle)
            bones[f"thigh_{lr}"], bones[f"shin_{lr}"] = (hip, knee), (knee, ankle)
            self.joints[f"knee_{lr}"].location = knee
            self.joints[f"ankle_{lr}"].location = ankle
            self.feet[i].location = ankle + f * 0.05
            self.feet[i].scale = (1.35, 0.85, 0.6)
            self.feet[i].rotation_euler.z = yaw
            shoulder = c + s * side * self.aside[0]
            goal = p["hands"][i]
            if self.boxes:  # beside the box of the chest, not in it
                near = 1 - moves.ease((goal[0] - 0.1) / 0.12)
                over = (
                    0.012 if p["seat"] == "desk" else 0.0
                )  # its hands are thicker than the keys are low
                goal = [goal[0], side * moves.mix(side * goal[1], max(side * goal[1], 0.235), near), goal[2] + over]  # fmt: skip
            goal = world(goal)
            if self.limbs != 1.0:  # long arms hang lower and reach further
                goal = shoulder + (goal - shoulder) * self.limbs
                goal.z = max(goal.z, 0.05 + 0.03 * self.limbs)
            if self.big:
                goal, longer = chibi.reached(goal, n, spine, s * side, self.size)
            if held[i]:
                goal = goal.lerp(held[i], grip[1])
            # under a hand in front, behind the body for one that swings back
            down = moves.ease((goal - shoulder).dot(f) / 0.3)
            # the elbow hangs down and back; it goes out for a hand over the shoulder or on the hip
            out = (
                0.2
                + 0.6 * max(0.0, min(1.0, (goal.z - shoulder.z) / 0.3))
                + 1.4 * p["flare"]
            )
            pole = -f * 0.7 * (1 - e) - UP * (0.6 * down + 0.8 * e) + s * side * out  # fmt: skip
            near = (goal - shoulder).length
            if near < CLOSE:  # a hand goes around the shoulder, not through it
                goal = goal + s * side * CLOSE * (1 - (near / CLOSE) ** 2)
            pole = self.eased(i, pole, goal - shoulder, since)
            arm = (chibi.ARM + longer if self.big else 0.31) * self.limbs
            elbow, hand = ik(shoulder, goal, arm, arm, pole)
            between(self.rods[f"upper_arm_{lr}"], shoulder, elbow)
            between(self.rods[f"forearm_{lr}"], elbow, hand)
            bones[f"upper_arm_{lr}"], bones[f"forearm_{lr}"] = (
                (shoulder, elbow),
                (elbow, hand),
            )
            self.joints[f"elbow_{lr}"].location = elbow
            self.hands[i].location = hand
            if self.fingers:
                raised = moves.ease((p["hands"][i][2] - 0.9) / 0.16)
                self.fingers.put(i, p["fingers"][i], elbow, hand, n + spine * 0.24, raised)  # fmt: skip
        at = self.being.put(p, world, f, s, yaw, h, c, spine, flip, p.get("go", 0.0)) if self.being else None  # fmt: skip
        self.head.location = n + spine * 0.24 * big / high if at is None else at
        self.head.rotation_euler = (p["tilt"] * flip, p["nod"], yaw + p["turn"] * flip)
        q = 1 / math.sqrt(p["stretch"])
        self.head.scale = (q * big / wide, q * big / wide, p["stretch"] * big / high)
        if self.drawn:
            self.drawn.put(p["face"], p["shut"], self.gaze)
        if self.being:
            self.being.feel(p["face"])
            self.being.put_claws(f, self.thin)
        for i, side in enumerate(() if self.drawn else (1, -1)):
            self.eyes[i].location = (self.front, side * 0.085, 0.03)
            self.eyes[i].scale = (0.45, 0.85 * p["eye"] * (1 + 0.2 * p["lid"]), 1.35 * p["eye"] * (1 - 0.88 * p["lid"]))  # fmt: skip
            self.brows[i].location = (
                self.front + 0.007,
                side * 0.09,
                0.125 + p["brow_up"],
            )
            self.brows[i].rotation_euler = (side * p["brow"], 0, 0)
        if not self.drawn:
            self.mouth.location = (self.front + 0.001, 0, -0.085)
            self.mouth.scale = (0.35, *p["mouth"])
        self.scarf.location = c + spine * 0.09
        self.scarf.rotation_euler = (0, p["lean"], yaw)
        self.tail.location = c - f * 0.12 + s * 0.05 - UP * 0.12
        self.tail.rotation_euler = (0, 0.35 + p["flap"], yaw)
        if self.clothes:
            feet = {lr: o.location for lr, o in zip("lr", self.feet)}
            self.clothes.put(bones, feet, spine, f, p["stretch"], yaw)
        if self.boxes:
            self.boxes.put(bones, [o.location for o in self.feet], spine, f, p["stretch"], yaw)  # fmt: skip
        left, right = self.hands[0].location, self.hands[1].location
        if self.kind and not self.kind["arms"]:
            left, right = self.being.carries(self.head.location, f, s)
        for kind, thing in self.things.items():
            on = p["hold"] == kind
            thing.show(
                on,
                *(things if kind in things.THINGS else stage).carried(
                    kind, right, left, f, p["tip"], yaw
                ),
            )
        for kind, seat in self.seats.items():
            seat.show(p["seat"] == kind, base, (0, 0, yaw), p["grown"])
        if self.glow.data:
            self.glow.data.energy = 7 if p["hold"] == "phone" else 0
        self.glow.location = right - f * 0.08 + UP * 0.14

    def key(self, frame):
        for o in self.moving:
            o.keyframe_insert("location", frame=frame)
            o.keyframe_insert("rotation_quaternion" if o.rotation_mode == "QUATERNION" else "rotation_euler", frame=frame)  # fmt: skip
            o.keyframe_insert("scale", frame=frame)
        if self.drawn:
            self.drawn.key(frame)
        for thing in (*self.things.values(), *self.seats.values()):
            thing.key(frame)
        if self.glow.data:
            self.glow.data.keyframe_insert("energy", frame=frame)


# ---------- camera, light, render ----------


def view(kind, x, y, hip, t, tall, half=1.0):
    """Where the camera is, what it looks at, its lens and its aperture; it goes with the body.
    half: half the width that two of them need."""
    low = moves.HIP - hip  # how far down the body is (sitting)
    if kind == "side":
        at, to, lens, stop = (x + 2.7, y - 3.3, 1.0), (x + 0.1, y, 1.02 - 0.3 * low), 40, 1.8  # fmt: skip
    elif kind == "close":
        at, to, lens, stop = (x + 0.95, y - 2.1, 1.32 - low), (x, y, 1.38 - low), 46, 1.6  # fmt: skip
    elif kind == "two":  # both of them, from the head to the feet
        need = max(4.0, half * 4.1) if tall else max(3.4, half * 1.9)
        far = min(need, 4.6)  # not off the floor: a wider lens does the rest
        at, to, lens, stop = (
            (x, y - far, 1.2 - 0.2 * low),
            (x, y, 1.0 - 0.3 * low),
            38 * far / need,
            2.8,
        )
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


class Actor:
    """One body in the shot: where it stands, which way it looks and what it does."""

    said = ()  # [from, to] of its lines
    steady = False  # while a camera is worked out that has to show how much it grows
    aside = 0.0  # radians more that a face turns to the camera: 2d sees it straight from the side
    watched = False  # by the camera, which is the eyes of the one it talks to

    def __init__(self, look, part, picture, at, ahead, opened, flip=1, ride=None):
        self.ride = ride  # (what it is in or on, who of the two this is)
        self.grows = part.get("grows")  # its body becomes another one
        self.acts, self.lips = part["do"], part.get("lips")
        self.man = Stickman(look, self.acts, picture, grows=bool(self.grows))
        self.head = [o for o in self.man.head.children_recursive if o.type == "MESH"]
        self.fx = stage.Fx({a.get("fx", "none") for a in self.acts}, self.man.head, self.man.face, self.man.size[2] if self.man.big else 1.0)  # fmt: skip
        self.body, self.blown = look.get("body", "adult"), False
        self.at, self.ahead, self.opened, self.flip = at, ahead, opened, flip
        self.walks = any(a["move"] in moves.SPEED for a in self.acts)
        self.reads = self.aside > 0 and any(a.get("hold") == "sign" for a in self.acts)
        if self.lips:
            self.acts = [{**a, "voiced": True} for a in self.acts]
            self.fps = part["fps"]

    def move(self, t, middle):
        """The pose, the spot and the way it looks; place() puts it there."""
        if self.grows:
            sizes = chibi.SIZES if self.man.big else bodies.SIZES
            self.man.size, old = bodies.grown(sizes, self.grows, t)
            if self.steady:
                self.man.size = bodies.largest(sizes, self.grows)
            if self.man.kind:  # a being has a size of its own
                self.man.size = beings.sized(self.man.size, self.man.kind)
            p = self.p = bodies.bent(moves.pose(self.acts, t), "elder", old)
        else:
            p = self.p = bodies.bent(moves.pose(self.acts, t), self.body)
        self.grip = None
        if self.lips:
            p["mouth"] = moves.spoken(p["mouth"], self.lips[round(t * self.fps)])
            p["face"] = feel.speaking(p["face"], self.lips[round(t * self.fps)])
            i = round(t * self.fps)  # the head goes with the loud words
            near = [x[0] * x[2] for x in self.lips[max(0, i - 3) : i + 4]]
            p["nod"] += 0.07 * sum(near) / len(near) * (1 - p["side"])
        if self.ride:
            p = self.p = rides.seated(p, self.acts, *self.ride, t)
            p["seated"] = True
            p["hip"] += rides.shake(self.ride[0], t)
            p["go"] = rides.moved(self.ride[0], t)
        if self.walks or self.ride:
            p["turn"] -= (
                0.35 if self.walks else 0.55
            ) + self.aside  # the face a little to the camera
        if self.blown:
            p["flap"] += 0.5 + 0.25 * math.sin(t * 9)
        p["t"] = t
        self.x, self.y = middle + self.at[0] + p["go"], 0.6 + self.at[1]
        # who lies down is turned along the street
        # (not in 2d with a sign: it would be seen from its edge)
        self.yaw = self.ahead + self.opened * (1 - p["side"] * (not self.reads))

    def eye(self):
        """About where its head is."""
        wide, high, _head = self.man.size
        b = self.man.kind
        if b and not b["arms"]:
            x, y, z = beings.frame(b, self.p, self.p.get("t", 0.0), self.p["go"])["head"]  # fmt: skip
            c, s = math.cos(self.yaw), math.sin(self.yaw) * wide
            return V((self.x + (x * c) * wide - y * s, self.y + x * s + y * c * wide, z * high))  # fmt: skip
        ahead = math.sin(self.p["lean"]) * 0.8 * wide
        up = (self.p["hip"] + 0.8 * math.cos(self.p["lean"])) * high
        if self.man.big:
            up = self.p["hip"] * high + (0.58 * high + 0.24 * _head) * math.cos(self.p["lean"])  # fmt: skip
        return V(
            (
                self.x + ahead * math.cos(self.yaw),
                self.y + ahead * math.sin(self.yaw),
                up,
            )
        )

    def says(self, t):
        """(does it speak, when that line began or its last one ended)."""
        now = [a for a, b in self.said if a <= t < b]
        return bool(now), max(now or [b for _a, b in self.said if b <= t], default=-1)

    def looks(self, who, t, lens=None, high=False):
        """Where the pupils go: to who speaks or is spoken to, to the camera for who is alone, or as
        gaze: says. lens: where the camera is, once that is known."""
        p, to, me = self.p, self.p["gaze"], self.eye()
        if self.watched and to in (None, "me"):
            to = "camera"
        x = dict(zip(feel.NAMES, p["face"]))
        if to:  # asked for: the mood does not look away
            x |= {"aside": 0.0, "up": 0.0}
        act = [a for a in self.acts if a["at"] <= t + 1e-9][-1]
        if act.get("hold") in feel.READS and self.says(t)[0]:  # not to the book
            x |= {"aside": 0.0, "up": 0.0}
        goes = act["move"] in moves.SPEED or self.ride  # it looks where it goes
        others = [o for o in who.values() if o is not self]
        fixed = {"up": (0, 0.9), "down": (0, -0.9), "ahead": (0, 0)}
        if to in fixed:
            return feel.eyes(x, fixed[to], t)
        if to in ("left", "right"):  # of the picture
            at = me + V((-3 if to == "left" else 3, -0.8, 0))
        elif to in who and who[to] is not self:
            at = who[to].eye()
        elif to == "camera" or not (others or goes):
            at = me + V((0, -4, 0))
            if lens is not None:
                d, turn = V(lens) - me, self.yaw + p["turn"] * self.flip
                off = (math.atan2(d.y, d.x) - turn + math.pi) % (2 * math.pi) - math.pi
                if to or (
                    not high and abs(off) < 0.75
                ):  # who is seen from the side does not squint at it
                    at = V(lens)
        elif others and not goes:
            at = max(others, key=lambda o: o.says(t)).eye()
        else:
            return feel.eyes(x, None, t)
        d = at - me
        turn = self.yaw + p["turn"] * self.flip
        aside = (math.atan2(d.y, d.x) - turn + math.pi) % (2 * math.pi) - math.pi
        up = math.atan2(d.z, math.hypot(d.x, d.y)) + p["nod"]
        return feel.eyes(x, [max(-1, min(1, v)) for v in (aside / 0.75, up / 0.6)], t)

    def meets(self, who, t, lens, high):
        """The eyes again, now that the camera has its place."""
        if self.man.drawn:
            self.man.gaze = self.looks(who, t, lens, high)
            self.man.drawn.put(self.p["face"], self.p["shut"], self.man.gaze)

    def place(self, who, t):
        p, x, y, yaw = self.p, self.x, self.y, self.yaw
        if self.man.drawn:
            self.man.gaze = self.looks(who, t)
        self.man.put(p, x, y, yaw, self.flip, self.grip)
        wide, high, _head = self.man.size
        # the camera does not hop with a jump
        low = p["hip"] if self.ride else (min(p["hip"], moves.HIP) - p["aim"][1]) * high
        if self.man.kind:  # its head is lower, or it is small or tall
            low -= beings.lower_than(self.man.kind, high) + 1.05 * (1 - self.man.kind["size"]) * (high / self.man.kind["size"])  # fmt: skip
        self.seen = (
            x + p["aim"][0] * wide * math.cos(yaw),
            y + p["aim"][0] * wide * math.sin(yaw),
            low,
        )


ASIDE = 0.75  # metres that a third one goes back


def touch(who, row, t):
    """Two of them come close and hold each other: row is {do, at, seconds, who, by}."""
    pair = sorted((who[k] for k in row["who"]), key=lambda o: o.at[0])
    sizes = [o.man.size[1] for o in pair]
    middle = [(pair[0].x + pair[1].x) / 2, (pair[0].y + pair[1].y) / 2]
    for o in who.values():  # who stands between the two makes room for them
        if o not in pair and pair[0].x < o.x < pair[1].x:
            o.y += ASIDE * bodies.near(row, t)
            o.p = bodies.step({**o.p}, row, t)
    sure = []
    for i, (one, side) in enumerate(zip(pair, (1, -1))):
        k = bodies.near(row, t)
        both = (sizes[i], sizes[1 - i])
        one.p, go, hands = bodies.posed(one.p, row, t, side, one.x - middle[0], both, one is who[row["by"]], chibi.APART if one.man.big else bodies.APART)  # fmt: skip
        one.x += go[0]
        one.y += (middle[1] - one.y) * k + go[1]
        to = -0.15 if side > 0 else math.pi + 0.15
        turn = (to - one.yaw + math.pi) % (2 * math.pi) - math.pi  # the short way
        one.yaw += turn * k
        sure.append(hands)
    spots = [(o.x, o.y) for o in pair]
    for i, (one, side) in enumerate(zip(pair, (1, -1))):
        if sure[i] > 0:
            held = bodies.hold_of(row, t, side, spots[i], spots[1 - i], (sizes[i], sizes[1 - i]))  # fmt: skip
            one.grip = (held, sure[i])


class Pets:
    """The animals of a shot: they stand beside the characters, go with them or walk past."""

    def __init__(self, rows, who, goes, seconds):
        self.goes, self.seconds, self.rows = goes, seconds, []
        room = max(ROOM.get(a[k], 0) for o in who.values() for a in o.acts for k in ("move", "hold"))  # fmt: skip
        ends = max(abs(o.at[0]) for o in who.values())
        sides = [0, 0]
        for n, r in enumerate(rows):
            k = pets.KINDS[r["kind"]]
            body = animals.Animal(r["kind"], r["color"], n)
            x, y = r["at"], -0.15
            if x is None and goes:
                x = -ends - 0.35 - pets.reach(r["kind"]) - 0.75 * n
            elif x is None and len(who) == 2 and n == 0 and not room and k["far"] < 1:
                x, y = 0.0, -0.55  # between the two, a little in front
            elif x is None:
                side = 0 if sides[0] <= sides[1] else 1
                x = (1, -1)[side] * (ends + room + k["far"] + 0.8 * sides[side])
                sides[side] += 1
            yaw = 0.0 if goes else (-math.pi + 0.75 if x >= 0 else -0.75)
            if not goes and r["do"] in SPEED:
                yaw, y = (
                    math.pi if x > 0 else 0.0,
                    0.85 if len(who) < 3 else -1.0,
                )  # behind
            self.rows.append((body, r, x, y, yaw, pets.LATE * n))

    def put(self, t, middle, come, k):
        """Moves them; returns the ends of what the camera has to see."""
        out = []
        for body, r, x, y, yaw, late in self.rows:
            x = middle + x + come
            if not self.goes and r["do"] in SPEED:  # past the one who stands
                x += SPEED[r["do"]] * (t - self.seconds * 0.5) * math.cos(yaw)
            do = r["do"]
            if do == "call" and late and t + late < 1.3:  # no half a call at the start
                do = "stand"
            p = pets.going(r["kind"], do, t + late, k) if self.goes else pets.pose(r["kind"], do, t + late)  # fmt: skip
            body.put(p, x, 0.6 + y, yaw)
            if self.goes or r["do"] not in SPEED:
                far = 0.75 * pets.reach(r["kind"])
                out += (
                    [middle + come + 0.75] if self.goes else []
                )  # who walks leans ahead
                out += [x - far, x + far]
        return out

    def key(self, frame):
        for body, *_ in self.rows:
            body.key(frame)


def pace(acts, t):
    """1 while they go, less just before and after a stop: it eases."""
    a, b = max(0, t - 0.15), t + 0.15
    speed = (moves.travelled(acts, b) - moves.travelled(acts, a)) / (b - a)
    usual = [moves.SPEED[x["move"]] for x in acts if x["move"] in moves.SPEED]
    return min(1.0, speed / (0.9 * min(usual))) if usual else 0.0


SPEED = {"walk": 1.0, "run": 2.2}  # of an animal, metres a second


def cast(job):
    """{me, friend}: one alone looks to the camera, two look at each other or walk side by side."""
    shot, picture = job["shot"], job.get("sign_picture")
    me = {"do": shot["do"], "lips": shot.get("lips"), "fps": job["fps"]}
    if grows := job.get("grows"):
        me["grows"] = grows.get("me")
        shot = {**shot, **{k: {**shot[k], "grows": grows.get(k)} for k in ("friend", "third") if shot.get(k)}}  # fmt: skip
        trio = shot.get("third")
    if ride := job.get("ride"):

        def rider(who, look, part):
            seat = rides.seat_of(ride, who)
            at = (seat["x"], rides.LANE + seat["y"] - 0.6)
            return Actor(look, part, picture, at, 0.0, 0.0, ride=(ride, who))

        out = {"me": rider("me", job["character"], me)}
        if shot.get("friend"):
            out["friend"] = rider("friend", job["friend"], {**shot["friend"], "fps": job["fps"]})  # fmt: skip
        return out
    trio = shot.get("third")
    if shot.get("pov"):  # they stand in front of the eyes, one alone in the middle
        there = [k for k in ("friend", "third") if shot.get(k)]
        aside = (0.0,) if len(there) < 2 else (-0.36, 0.4)
        return {k: Actor(job[k], {**shot[k], "fps": job["fps"]}, picture, (x, 0), 0.0, FACING["pov"] - 0.9 * x)
                for k, x in zip(there, aside)}  # fmt: skip
    goes = moves.travelled(shot["do"], job["frames"] / job["fps"]) > 0
    if not shot.get("friend"):
        opened = 0.0 if goes else FACING[shot["camera"]]
        if (
            shot.get("film") and not goes
        ):  # to the front of the place, or down the street
            opened = math.radians(film.ALONG.get(shot["film"]["views"][0].get("frame"), -90))  # fmt: skip
        reads = any(a.get("hold") == "sign" for a in shot["do"])
        if job.get("look") == "2d" and (reads or not goes):
            opened = min(
                opened, -0.69
            )  # 2d looks straight from the side: turn as much as the camera did
        return {"me": Actor(job["character"], me, picture, (0, 0), 0.0, opened)}
    friend = {**shot["friend"], "fps": job["fps"]}
    if trio:
        return cast_three(job, me, friend, {**trio, "fps": job["fps"]}, picture, goes)
    if goes:
        return {"me": Actor(job["character"], me, picture, (-0.4, 0), 0.0, 0.0),
                "friend": Actor(job["friend"], friend, picture, (0.4, 0.4), 0.0, 0.0)}  # fmt: skip
    # a bed, a desk or who falls needs room between them
    far = (0.62 if Stickman.style == "chibi" else 0.5) + sum(
        max(ROOM.get(a[k], 0) for a in x["do"] for k in ("move", "hold"))
        for x in (me, friend)
    ) / 2
    return {"me": Actor(job["character"], me, picture, (-far, 0), 0.0, -0.75),
            "friend": Actor(job["friend"], friend, picture, (far, 0), math.pi, 0.75, -1)}  # fmt: skip


def cast_three(job, me, friend, third, picture, goes):
    """The third one stands between the other two and looks to the camera, or walks in front."""
    look = [job[k] for k in ("character", "friend", "third")]
    if goes:
        spots = ((-0.75, 0), (0.0, 0.45), (0.75, 0))
        return {k: Actor(a, b, picture, at, 0.0, 0.0) for k, a, b, at in zip(("me", "friend", "third"), look, (me, friend, third), spots)}  # fmt: skip
    room = max(ROOM.get(a[k], 0) for x in (me, friend, third) for a in x["do"] for k in ("move", "hold"))  # fmt: skip
    far = 0.95 + room
    # its right hand is on the camera's side for who is on its right
    first = next((r for r in job["shot"].get("touch", []) if "third" in r["who"]), None)
    flip = 1 if first and "friend" in first["who"] else -1
    return {"me": Actor(look[0], me, picture, (-far, 0), 0.0, -0.75),
            "friend": Actor(look[1], friend, picture, (far, 0), math.pi, 0.75, -1),
            "third": Actor(look[2], third, picture, (0.0, 0.3), 0.0, -math.pi / 2, flip)}  # fmt: skip


class Crowd:
    """Bodies that are moved but not seen, and people who are copies of them (collection instances)."""

    def __init__(self, crowd, middle, frames, fps):
        self.fps, self.men = fps, []
        home, groups = bpy.context.scene.collection, []
        for i, b in enumerate(crowd["bodies"]):
            before = set(bpy.data.objects)
            man = Stickman(b["look"], b["do"], lit=False)
            mine = bpy.data.collections.new(f"body_{i:02d}")
            for o in set(bpy.data.objects) - before:
                home.objects.unlink(o)
                mine.objects.link(o)
            if b["paint"]:
                paint(
                    {s.material for o in mine.objects for s in o.material_slots},
                    *b["paint"],
                    fps,
                )
            self.men.append((man, b))
            groups.append(mine)
        for i, (body, x, y, z, yaw, size, speed) in enumerate(crowd["people"]):
            o = empty(f"person_{i:03d}")
            o.instance_type, o.instance_collection = "COLLECTION", groups[body]
            o.empty_display_size = 0.2
            o.rotation_euler.z, o.scale = yaw, (size,) * 3
            for frame in (1, frames) if speed else (1,):
                o.location = (middle + x + speed * (frame - 1) / fps, y, z)
                if speed:
                    o.keyframe_insert("location", frame=frame)
            if speed:
                stage.evenly(o)

    def key(self, i):
        for man, b in self.men:
            p = moves.pose([{**a, "close": True} for a in b["do"]], b["phase"] + i / self.fps)  # fmt: skip
            man.put({**bodies.bent(p, b["look"].get("body")), "t": i / self.fps}, 0, 0, 0)  # fmt: skip
            man.key(i + 1)


FACIAL = ("ink", "eyeball", "glint", "heart", "blush", "mouth", "tongue", "tooth")


def paint(materials, at, col, fps):
    """Turns all of a body, but not its eyes and mouth, into one colour in a third of a second."""
    for m in materials:
        if m is None or m.name.startswith(FACIAL):
            continue
        shader = m.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
        # a node of its own: a drawn look puts another shader in the place of this one
        node = m.node_tree.nodes.new("ShaderNodeRGB")
        slot = node.outputs[0]
        slot.default_value = shader.default_value
        m.node_tree.links.new(slot, shader)
        if at > 0:
            slot.keyframe_insert("default_value", frame=1 + at * fps)
        slot.default_value = (*linear(col), 1)
        slot.keyframe_insert(
            "default_value", frame=1 + (at + 0.3 if at > 0 else 0) * fps
        )


def overview(crowd, shot, goes, size):
    """The camera that sees all of a crowd, or the middle of a street of people, and the character
    from where it starts to where it ends (goes: metres)."""
    room = (
        2.6 if shot.get("third") else 2.4 if shot.get("friend") else 1.0
    )  # also for who lies down
    spots = [(shot["at"] + x, y) for _b, x, y, *_ in crowd["people"]]
    if crowd["as"] == "street":  # they come and go: the middle of every lane
        spots = [(shot["at"] + side * 3.2, y) for _x, y in spots for side in (-1, 1)]
    spots += [(shot["at"] + side * (goes / 2 + room), people.LEAD) for side in (-1, 1)]
    points = [(x, y, z) for x, y in spots for z in (0.0, 1.75)]
    return people.seen_from(points, size, 0.42 if crowd["as"] == "street" else 0.62)


def wide_view(shot, place):
    """The points that a camera from high above has in its picture."""
    if place["kind"] == "city":
        return [(shot["at"] + x, y, z) for x, y, z in city.seen()]
    return atlas.seen(place["of"], place["made"], place["show"])


def around(at, to, turn):
    """The camera goes a little way round what it looks at."""
    x, y = at[0] - to[0], at[1] - to[1]
    c, s = math.cos(turn), math.sin(turn)
    return [to[0] + x * c - y * s, to[1] + x * s + y * c, at[2]]


def down(above, near, k):
    """From over the city down to the character: there after two thirds of the shot (k: 0 to 1)."""
    k = moves.ease(min(1, k / 0.68))
    at, to, lens, stop = near
    # most of the way is far from the ground: the distance shrinks by the same share all the time
    far, close = math.dist(*above), math.dist(at, to)
    left = (far * (close / far) ** k - close) / (far - close)
    return (moves.mix(list(at), list(above[0]), left), moves.mix(list(to), list(above[1]), left),
            35 + (lens - 35) * k, stop + (16 - stop) * left)  # fmt: skip


def bad_weather(sort, place, shot, who, ride, middle, frames, fps):
    """Rain, a storm, snow or wind; nothing falls into a cabin or under an umbrella."""
    goes = moves.travelled(shot["do"], frames / fps)
    far, dry = goes, None
    if ride:
        far = abs(rides.moved(ride, frames / fps))
        if ride["kind"] not in ("motorbike", "bicycle"):
            half = rides.KINDS[ride["kind"]]["size"][1] / 2 + 0.1
            dry = lambda _x, y: abs(y - rides.LANE) < half  # noqa: E731
    elif goes:  # who walks keeps a dry lane
        lanes = [0.45 + o.at[1] for o in who.values() if any(a["hold"] == "umbrella" for a in o.acts)]  # fmt: skip
        if lanes:
            dry = lambda _x, y: any(abs(y - a) < 0.75 for a in lanes)  # noqa: E731
    else:
        spots = [(middle + o.at[0] + 0.2 * math.cos(o.ahead + o.opened), 0.6 + o.at[1] + 0.2 * math.sin(o.ahead + o.opened)) for o in who.values() if any(a["hold"] == "umbrella" for a in o.acts)]  # fmt: skip
        if spots:
            dry = lambda x, y: any(math.hypot(x - a, y - b) < 0.68 for a, b in spots)  # noqa: E731
    if place["kind"] == "bus_stop":
        dry = stop.dry(place)
    weather.fall(sort, place, shot["at"], far, frames, fps, dry)
    if sort == "storm":
        flash = lamp("lightning", "SUN", 0, 0.1, (0.75, 0.85, 1.0))
        flash.rotation_euler = (0.6, -0.5, 0.0)
        weather.lightning(flash, 7.0, frames / fps, fps)
    for o in who.values():
        o.blown = sort in ("storm", "wind")


def heads(who, sc):
    """{who: [left, top, right, bottom]} of every head in the picture as it stands, 0 to 1 from the top left."""
    graph, out = bpy.context.evaluated_depsgraph_get(), {}
    for name, one in who.items():
        spots = []
        for o in one.head:
            if o.hide_render:
                continue
            shape = o.evaluated_get(graph)
            rows = shape.data.vertices
            for i in range(0, len(rows), max(1, len(rows) // 150)):
                q = world_to_camera_view(sc, sc.camera, shape.matrix_world @ rows[i].co)
                if q.z > 0:  # not behind the camera
                    spots.append((q.x, 1 - q.y))
        if spots:
            xs, ys = zip(*spots)
            out[name] = [round(x, 3) for x in (min(xs), min(ys), max(xs), max(ys))]
    return out


def main(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    shot, place = job["shot"], job["place"]
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU" if gpu() else "CPU"
    sc.cycles.samples = job["samples"]
    sc.cycles.use_denoising = True
    # on the processor this step took a third of the time of each picture
    sc.cycles.denoising_use_gpu = sc.cycles.device == "GPU"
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
    if place["kind"] in places.OUTDOORS and place["time"] == "day":
        back.inputs[0].default_value = (*places.SKY, 1)
    sort = place.get("weather")
    if sort in weather.GREY and not _share:
        back.inputs[0].default_value = (*weather.GREY[sort], 1)
    crowd = job.get("crowd")
    if crowd and crowd["as"] == "grid":
        place = {**place, "deep": True}
    if place["kind"] == "city":
        place = {"groups": [], "rest": None, **place, **job.get("city", {}), "frames": job["frames"], "fps": job["fps"]}  # fmt: skip
    if place["kind"] == "map":
        tilt = {"above": 0.6, "fly": 0.3}.get(shot["camera"], 0.0)
        place = {**place, "made": job["made"], "pictures": job["label_pictures"], "show": job["map"]["show"], "tilt": tilt, "fps": job["fps"]}  # fmt: skip
        crowd = job["made"]["crowd"]
        far = math.dist(*people.seen_from(wide_view(shot, place), job["size"], TILT["map"]))  # fmt: skip
        place["words"] = far / 23 if shot["camera"] == "above" else 0.42  # their size
    if place["kind"] in ("ruin", "ruin_yard", "bus_stop"):
        if place.get("feet"):
            place = {**place, "skin": job["character"]["skin"]}
        place = {**place, "frames": job["frames"], "fps": job["fps"]}
    if place["kind"] == "train":
        place = {**place, "frames": job["frames"], "fps": job["fps"], "open": shot["camera"] == "crowd"}  # fmt: skip
    {**stage.PLACES, **BUILT}[place["kind"]](place, random.Random(place["seed"]))  # fmt: skip
    ride = job.get("ride")
    if ((crowd and shot["camera"] == "crowd") or ride) and place["kind"] not in (
        "studio",
        *BUILT,
    ):  # the ground in front too
        cube(
            (0, -23, -0.06),
            (90, 40, 0.1),
            material("ground", (0.045, 0.047, 0.06), 0.5),
        )
    if job.get("graph"):
        stage.chart(job["graph"], job["fps"])
    if place["time"] == "day":
        sun = lamp(
            "sun",
            "SUN",
            {"street": 2.0, "city": 3.2, "map": 2.6, **places.OUTDOORS}.get(
                place["kind"], 0.6
            ),
            0.05,
            warm,
        )
        sun.rotation_euler = (0.75, 0.25, 0.5)
        if sort in weather.GREY:  # behind the clouds
            sun.data.energy *= 0.3
            sun.data.angle = 0.6
    if place.get("deep"):  # the same light on the first row and the last
        aim(
            lamp("over_all", "SUN", 2.6, 0.35, (1, 0.97, 0.92)), (-6, -9, 14), (0, 4, 0)
        )
    dim = 0.55 if place["time"] == "day" else 1.0
    key = lamp("key", "AREA", 260 * dim, 2.2, warm)
    rim = lamp("rim", "AREA", 300 * dim, 1.6, cool)
    if place["kind"] in ("city", "map"):
        key.visible_glossy = rim.visible_glossy = False  # no lamp in the water
        if shot["camera"] == "above":  # nor a bright spot on a map seen from far away
            key.data.energy *= 0.3
            rim.data.energy *= 0.3
    if ride or place["kind"] in BUILT or sort:
        key.visible_glossy = rim.visible_glossy = False  # no lamp in the road
    tall = job["full"][1] > job["full"][0]  # a small picture of it is rounded
    if job.get("graph"):
        shot = {**shot, "at": charts.room(tall)[0]}
    mine = shot.get("pov")
    sold = pov_blend.stall(mine, shot["at"], 0.6) if mine else set()
    drawn, built = job.get("look"), set(bpy.data.objects)
    Stickman.cartoon = job.get("face") and ("simple" if isinstance(job["face"], list) else "cartoon")  # fmt: skip
    Stickman.inked = bool(drawn)
    Stickman.style = (job.get("style") or ["round"])[0]
    Actor.aside = 0.4 if drawn == "2d" else (0.5 if shot.get("friend") else 0.26) if Stickman.style == "chibi" else 0.0  # fmt: skip
    Actor.watched = bool(mine)
    big = Stickman.style == "chibi"
    who = cast(job)
    if (
        shot.get("film", {}).get("special") == "forced"
    ):  # one near, one far, side by side
        who["me"].at, who["friend"].at = (-0.42, -0.75), (0.5, 1.75)
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    cam.data.clip_end = 3000
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    eyes = None
    if mine:
        body = job["character"].get("body", "adult")
        high = 1.36 * (chibi.SIZES[body][1] / 0.78 if big else bodies.size_of(job["character"])[1])  # fmt: skip
        eyes = pov_blend.View(mine, job["character"], job.get("pov_pictures", {}), high, job["frames"] / job["fps"], len(who))  # fmt: skip
        cam.data.clip_start = 0.02
    level = None  # how high the face is that the eyes rest on
    focus = empty("focus")
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus

    frames, fps = job["frames"], job["fps"]
    sc.frame_start, sc.frame_end = 1, frames
    middle = shot["at"] - moves.travelled(shot["do"], frames / fps) / 2
    dark = TIMES[place["time"]][4] > 0
    if ride:
        middle = shot["at"] - rides.moved(ride, frames / fps) / 2
        under = vehicles.Vehicle(ride["kind"], ride["color"], False, dark)
        seen = rides.view(ride, shot["camera"], job["size"])
    for k, x in enumerate(job.get("traffic", [])):
        other = vehicles.Vehicle(x["kind"], x["color"], True, dark, f"other{k}")
        other.drive(shot["at"] + x["at"], x["speed"], frames, fps)
    dry = set(bpy.data.objects)
    if sort:
        bad_weather(sort, place, shot, who, ride, middle, frames, fps)
    built |= set(bpy.data.objects) - dry  # rain has no lines
    if job.get("effects"):
        wanted = (
            sorted(x - 1 for x in job["only"])
            if job.get("only") and not shot.get("film")
            else range(frames)
        )
        drawn_effects.build(job["effects"], shot["at"], wanted, fps, not drawn)
    tags = {k: stage.Tag(file) for k, file in job.get("tag_pictures", {}).items() if k in who}  # fmt: skip
    tops = {}
    lines = []
    herd = Pets(shot["pets"], who, moves.travelled(shot["do"], frames / fps), frames / fps) if shot.get("pets") else None  # fmt: skip
    cuts = shot.get("cuts") or [[0, "me"]]
    hip, half, on = None, None, None
    goes = moves.travelled(shot["do"], frames / fps)
    above = (
        overview(crowd, shot, goes, job["size"])
        if shot["camera"] == "crowd"
        else people.seen_from(wide_view(shot, place), job["size"], TILT[place["kind"]])
        if shot["camera"] in HIGH
        else people.seen_from(charts.view(tall), job["size"], 0.07)
        if shot["camera"] == "chart"
        else None
    )
    crowded = Crowd(crowd, shot["at"], frames, fps) if crowd else None
    # who drives cannot turn a sign to the camera: it stays where it is in 3d
    aslant = ride and any(one.reads for one in who.values())
    for name, one in who.items():
        one.said = shot.get("said", {}).get(name, ())
    shooting = None
    if shot.get("film"):
        shooting = film_blend.Shoot(job, who, shot, middle, fps, bool(goes or ride), touch)  # fmt: skip
        if place["kind"] == "street":  # between it and its other side
            built.add(cube((0, -23, -0.066), (90, 40, 0.1), material("front", (0.045, 0.047, 0.06), 0.5)))  # fmt: skip
        built |= shooting.turned_place(built)
        shooting.clear(built)
        built |= shooting.in_front(cam)
        place = {**place, "round": True}
    for i in range(frames):
        t = i / fps
        for one in who.values():
            one.move(t, middle)
        if row := bodies.now(shot.get("touch", []), t):
            touch(who, row, t)
        for one in who.values():
            one.place(who, t)
        gone = moves.travelled(shot["do"], t)
        ends = herd.put(t, middle, gone, pace(shot["do"], t)) if herd else []  # fmt: skip
        for row in job.get("effects", []):  # what burns beside them is seen too
            if seen_at := effects.seen_at(row):
                sides = [shot["at"] + x for x in (*seen_at, -0.68, 0.68)]
                if goes:  # who walks away from it leaves it behind, little by little
                    here = who["me"].seen[0]
                    far = min(abs(shot["at"] + x - here) for x in seen_at)
                    sides = [here + (x - here) * effects.near(far) for x in sides]
                ends = [*ends, *sides]
        if herd:
            herd.key(i + 1)
        if ride:
            come = rides.moved(ride, t)
            under.put(middle + come, rides.LANE, rides.shake(ride, t), come)
            under.key(i + 1)
        if crowded:
            crowded.key(i)
        cut = next(c for c in reversed(cuts) if c[0] <= t + 1e-9)
        shown = list(who.values()) if cut[1] == "both" or eyes else [who[cut[1]]]
        cx, cy, low = (sum(o.seen[k] for o in shown) / len(shown) if shown else (shot["at"], 0.6, moves.HIP)[k] for k in range(3))  # fmt: skip
        wide = max(abs(o.seen[0] - cx) + 0.45 + 0.35 * o.p["side"] for o in shown) if shown else 0.5  # fmt: skip
        alone = cut[1] != "both" and ("friend" in who or shot["camera"] == "close")
        if ends and not alone:  # the animals too
            left, right = min(cx - wide, *ends), max(cx + wide, *ends)
            cx, wide = (left + right) / 2, (right - left) / 2
        slow = 1 if cut is not on else min(1, 5 / fps)
        hip = low if slow == 1 else hip + (low - hip) * slow
        half = wide if slow == 1 else half + (wide - half) * slow
        on, kind = cut, shot["camera"]
        high = kind in ("crowd", *HIGH) and cut[1] in (
            "both",
            "me" if "friend" not in who else "both",
        )
        if "friend" in who and not high:
            kind = "close" if cut[1] != "both" else "wide" if kind == "wide" else "two"
        if ends and (kind == "front" or (kind == "side" and herd)):
            kind = "two"
        if shooting:
            c = shooting.shown_at(t)
            at, to, lens, stop = tuple(c["at"]), tuple(c["to"]), c["lens"], 8
        elif eyes:
            ahead = eyes.high + pov.UNDER  # nobody there: straight on
            now = sum(o.man.face()[2] for o in shown) / len(shown) if shown else ahead
            level = now if level is None else level + (now - level) * min(1, 3 / fps)
            at, to = (tuple(x) for x in eyes.put(t, (shot["at"], 0.6, level)))
            lens, stop = pov.LENS if tall else pov.LENS * 1.2, 11
        elif kind == "fly":
            at, to, lens, stop = down(above, view("two" if "friend" in who else "front", cx, cy, hip, 0, tall, half), t * fps / frames)  # fmt: skip
        elif kind == "above":
            at, to = above
            at, lens, stop = around(at, to, 0.16 * (t * fps / frames - 0.5)), 35, 16
        elif kind == "chart":
            at, to = above
            near = 1.05 - 0.05 * moves.ease(t * fps / frames)
            at, lens, stop = [b + (a - b) * near for a, b in zip(at, to)], 35, 16
        elif kind == "crowd":
            at, to = above
            near = 1.06 - 0.06 * moves.ease(t * fps / frames)
            at, lens, stop = [b + (a - b) * near for a, b in zip(at, to)], 35, 16
        elif ride and kind != "close":
            push = 1.04 - 0.08 * moves.ease(t * fps / frames)
            base = V((middle + come, rides.LANE, 0))
            at, to, lens = seen
            at = tuple(base + V(to) + (V(at) - V(to)) * push)
            to, stop = tuple(base + V(to)), 5.6
        else:
            since = 0 if drawn == "2d" else t - cut[0]  # a drawing does not come nearer
            at, to, lens, stop = view(kind, cx, cy, hip, since, tall, half)
            if who["me"].man.big and kind == "close":  # the head is higher and wider
                at, to, lens = (*at[:2], at[2] + 0.2), (*to[:2], to[2] + 0.17), lens * 0.9  # fmt: skip
            elif (
                who["me"].man.big and kind in ("front", "two") and not shot.get("half")
            ):
                # two heads side by side need the whole width of a tall picture
                if tall and "friend" in who:  # also at the end of the slow move in
                    most = max(o.man.size[2] for o in who.values())
                    slim = job["full"][0] / job["full"][1] * 16 / 9
                    lens *= 0.9 * min(1.0, 1.3 / most) ** 2 * min(1.0, slim)
                elif tall and not (
                    goes and job.get("effects")
                ):  # room to walk away from it
                    lens *= 1.12
            if (
                tall
                and kind == "close"
                and "friend" not in who
                and who["me"].man.fingers
            ):
                lens *= 0.72  # the hand is what it is about
            if shot.get("half"):  # half as wide a picture
                lens *= (0.7 if kind == "close" and job["size"][0] < job["size"][1] / 2 else 0.9) if who["me"].man.big else 0.95  # fmt: skip
                # what burns beside them is in it too
                if job.get("effects") and ends and kind == "two" and tall:
                    slim = job["size"][0] / job["size"][1] * 16 / 9
                    lens *= min(1.0, slim * max(4.0, half * 4.1) / (half * 4.1))
            if ends and kind == "wide":  # an animal far away is seen too
                lens *= min(1, (1.7 if tall else 4.0) / (half + 0.15))
        if not eyes and not high and cut[1] == "friend" and who["friend"].flip < 0:
            # who looks left is seen from the other side
            at = (2 * cx - at[0], *at[1:])
        if (
            shot.get("zoom") is not None and t > shot["zoom"] >= cut[0]
        ):  # until the next cut
            k = moves.ease((t - shot["zoom"]) / 0.16)
            face = who[shot.get("zoom_on", "me")].man.face()
            to = moves.mix(list(to), list(face), 0.85 * k)
            lens *= 1 + (0.35 if kind == "close" else 0.8) * k * (0.6 if big else 1)  # fmt: skip
        if (
            shot.get("lift")
            and not (eyes or shooting)
            and kind not in ("above", "crowd")
        ):
            up = 0.35 if kind == "close" else 0.5
            if who["me"].man.big:
                up *= 0.8
            if shot["lift"] == 2:  # a headline and a number
                up *= 1.5
            at, to = ((*x[:2], x[2] + up) for x in (at, to))
        if drawn == "2d" and not (high or aslant or eyes or shooting):
            at = flat.straight(at, to)
        lines.append((i + 1, film_blend.lines(c, job["size"]) if shooting else flat.wide(at, to, lens)))  # fmt: skip
        aim(cam, at, to)
        focus.location = to
        if eyes:
            eyes.key(i + 1)
        for one in who.values():
            one.meets(who, t, at, high)
            one.man.key(i + 1)
            one.fx.put(one.p, t, cam)
            one.fx.key(i + 1)
        for name, tag in tags.items():
            if name not in tops:  # now that the face has its shape
                tops[name] = who[name].man.top()
            one, across = who[name], math.dist(at, to) * 36 / lens
            room = min(0.95 if len(who) > 1 else 1.4, 0.92 * across * job["size"][0] / max(job["size"]))  # fmt: skip
            # a headline and a number take the top of a tall picture
            free = 0.46 if tall and shot.get("lift") == 2 else 0.96
            tag.put(one.man.face(), one.man.size[2], cam, across, room, tops[name], 18 / lens * job["size"][1] / max(job["size"]), free)  # fmt: skip
            tag.key(i + 1)
        cam.data.lens, cam.data.dof.aperture_fstop = lens, stop
        # not so close to the hands of who looks that they turn white
        aim(key, (cx + 2.2, cy - 4.2, 3.6) if eyes else (cx + 1.5, cy - 2.7, 2.9), (cx, cy, 1.1))  # fmt: skip
        aim(rim, (cx - 2.0, cy + 1.8, 2.8), (cx, cy, 1.2))
        for o in (cam, focus, key, rim):
            o.keyframe_insert("location", frame=i + 1)
            o.keyframe_insert("rotation_euler", frame=i + 1)
        cam.data.keyframe_insert("lens", frame=i + 1)
        cam.data.dof.keyframe_insert("aperture_fstop", frame=i + 1)
    tones = shooting.light(key, rim, (cx, cy, 1.1), sc) if shooting else None
    if job.get("blur"):  # what moves fast is smeared, as in a film; a cut is not
        sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, 0.35
        sc.render.motion_blur_position = "START"  # nothing of the picture before a cut
        jumps = [
            math.ceil(at * fps - 1e-6) for at, _who in cuts if at
        ]  # the last picture before it
        for o in (cam, cam.data, focus, key, rim):
            stage.held(o, jumps)
    everyone = set(bpy.data.objects) - built
    if drawn:
        flat.apply(
            drawn,
            place,
            set(bpy.data.objects) - built,
            lines,
            sc,
            big,
            bool(job.get("soft")),
            [(eyes.parts, 0.0062), (sold, 0.007)] if eyes else (),
            tones,
        )
        if sort == "storm":
            flat.lightning(weather.flashes(frames / fps), sc, fps)
    if job.get("blur"):  # the steps of a smear are seen with few samples
        sc.cycles.samples = max(sc.cycles.samples, 32)
    if job.get("hdr"):
        import prod_stickman_hdr_blend

        prod_stickman_hdr_blend.apply(sc)
    if job.get("blend"):
        if shooting:
            shooting.baked(sc)
            shooting.for_hand(cam)
        bpy.ops.wm.save_as_mainfile(filepath=job["blend"], compress=True)
    if shooting:
        seen, done = shooting.shoot(sc, cam, everyone, lambda: heads(who, sc))
        print("RESULT " + json.dumps({"frames": done, "device": sc.cycles.device, "seen": seen}), flush=True)  # fmt: skip
        return
    done, seen = [], []
    for n in job.get("only") or range(1, frames + 1):
        sc.render.filepath = os.path.join(job["out"], f"{n:04d}.png")
        sc.frame_set(n)
        if (
            job.get("only") or (n - 1) % max(1, fps // 3) == 0
        ):  # three times a second is enough to check
            seen.append([n, heads(who, sc)])
        bpy.ops.render.render(write_still=True)
        done.append(n)
    print("RESULT " + json.dumps({"frames": len(done), "device": sc.cycles.device, "seen": seen}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main(
        json.loads(pathlib.Path(sys.argv[sys.argv.index("--") + 1]).read_text("utf-8"))
    )
