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
import prod_stickman_city as city  # noqa: E402
import prod_stickman_clothes as clothes  # noqa: E402
import prod_stickman_chart as charts  # noqa: E402
import prod_stickman_crowd as people  # noqa: E402
import prod_stickman_map as atlas  # noqa: E402
import prod_stickman_moves as moves  # noqa: E402
import prod_stickman_places as places  # noqa: E402
import prod_stickman_ride as rides  # noqa: E402
import prod_stickman_stage as stage  # noqa: E402
import prod_stickman_vehicles as vehicles  # noqa: E402
from prod_stickman_stage import (  # noqa: E402
    TIMES, UP, aim, ball, between, cube, empty, lamp, linear, material, rod,
)  # fmt: skip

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
    def __init__(self, look, acts, picture=None, lit=True):
        skin = material("skin", linear(look["skin"]), 0.45)
        ink = material("ink", (0.01, 0.01, 0.012), 0.3)
        scarf = look.get("scarf") or [0, 0, 0]
        cloth = material("scarf", linear(scarf), 0.8)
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
        stage.worn(look.get("wear"), linear(scarf), self.head)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.1, minor_radius=0.05)
        self.scarf = bpy.context.object
        self.scarf.name = "scarf"
        self.scarf.data.materials.append(cloth)
        bpy.ops.object.shade_smooth()
        self.tail = cube((0, 0, 0), (0.035, 0.11, 0.4), cloth, 0.015, "scarf_tail")
        self.scarf.hide_render = self.tail.hide_render = not look.get("scarf")
        self.clothes = (
            clothes.Clothes(look["clothes"], self.head) if look.get("clothes") else None
        )
        if self.clothes and not self.clothes.bare_feet:
            for o in self.feet:
                o.hide_render = True
        kinds = {a["hold"] for a in acts} - {"none"}
        self.things = {k: stage.sign(picture) if k == "sign" else stage.THINGS[k]() for k in sorted(kinds)}  # fmt: skip
        seats = {moves.SEATS[a["move"]] for a in acts if a["move"] in moves.SEATS}
        self.seats = {k: stage.SEATS[k]() for k in sorted(seats)}
        self.glow = (
            lamp("phone_light", "POINT", 0, 0.1, (0.55, 0.8, 1))
            if lit
            else empty("no_light")
        )
        self.moving = [*self.rods.values(), *self.joints.values(), *self.hands, *self.feet, self.head, *self.eyes,
                       *self.brows, self.mouth, self.scarf, self.tail, self.glow]  # fmt: skip
        if self.clothes:
            self.moving += self.clothes.moving

    def put(self, p, x, y, yaw, flip=1):
        """flip -1: the mirror image, so that the right hand is on the camera's side for who looks left."""
        f = V((math.cos(yaw), math.sin(yaw), 0))
        s = V((-f.y, f.x, 0)) * flip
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
        e, bones = p["elbow"], {"torso": (h, c)}
        for i, (side, lr) in enumerate(((1, "l"), (-1, "r"))):
            hip = h + s * side * 0.05
            leg = world(p["feet"][i]) - hip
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
            shoulder = c + s * side * 0.05
            elbow, hand = ik(shoulder, world(p["hands"][i]), 0.31, 0.31, -f * (1 - e) - UP * (0.4 + e) + s * side * (0.5 - 0.2 * e))  # fmt: skip
            between(self.rods[f"upper_arm_{lr}"], shoulder, elbow)
            between(self.rods[f"forearm_{lr}"], elbow, hand)
            bones[f"upper_arm_{lr}"], bones[f"forearm_{lr}"] = (
                (shoulder, elbow),
                (elbow, hand),
            )
            self.joints[f"elbow_{lr}"].location = elbow
            self.hands[i].location = hand
        self.head.location = n + spine * 0.24
        self.head.rotation_euler = (p["tilt"] * flip, p["nod"], yaw + p["turn"] * flip)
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
        if self.clothes:
            feet = {lr: o.location for lr, o in zip("lr", self.feet)}
            self.clothes.put(bones, feet, spine, f, p["stretch"], yaw)
        left, right = self.hands[0].location, self.hands[1].location
        for kind, thing in self.things.items():
            on = p["hold"] == kind
            thing.show(on, *stage.carried(kind, right, left, f, p["tip"], yaw))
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

    def __init__(self, look, part, picture, at, ahead, opened, flip=1, ride=None):
        self.ride = ride  # (what it is in or on, who of the two this is)
        self.acts, self.lips = part["do"], part.get("lips")
        self.man = Stickman(look, self.acts, picture)
        self.fx = stage.Fx({a.get("fx", "none") for a in self.acts}, self.man.head)
        self.at, self.ahead, self.opened, self.flip = at, ahead, opened, flip
        self.walks = any(a["move"] in moves.SPEED for a in self.acts)
        if self.lips:
            self.acts = [{**a, "voiced": True} for a in self.acts]
            self.fps = part["fps"]

    def move(self, t, middle):
        p = self.p = moves.pose(self.acts, t)
        if self.lips:
            p["mouth"] = moves.spoken(p["mouth"], self.lips[round(t * self.fps)])
        if self.ride:
            p = self.p = rides.seated(p, self.acts, *self.ride, t)
            p["hip"] += rides.shake(self.ride[0], t)
            p["go"] = rides.moved(self.ride[0], t)
        if self.walks or self.ride:
            p["turn"] -= 0.35 if self.walks else 0.55  # the face a little to the camera
        x, y = middle + self.at[0] + p["go"], 0.6 + self.at[1]
        # who lies down is turned along the street
        yaw = self.ahead + self.opened * (1 - p["side"])
        self.man.put(p, x, y, yaw, self.flip)
        # the camera does not hop with a jump
        low = p["hip"] if self.ride else min(p["hip"], moves.HIP) - p["aim"][1]
        self.seen = (
            x + p["aim"][0] * math.cos(yaw),
            y + p["aim"][0] * math.sin(yaw),
            low,
        )


def cast(job):
    """{me, friend}: one alone looks to the camera, two look at each other or walk side by side."""
    shot, picture = job["shot"], job.get("sign_picture")
    me = {"do": shot["do"], "lips": shot.get("lips"), "fps": job["fps"]}
    if ride := job.get("ride"):

        def rider(who, look, part):
            seat = rides.seat_of(ride, who)
            at = (seat["x"], rides.LANE + seat["y"] - 0.6)
            return Actor(look, part, picture, at, 0.0, 0.0, ride=(ride, who))

        out = {"me": rider("me", job["character"], me)}
        if shot.get("friend"):
            out["friend"] = rider("friend", job["friend"], {**shot["friend"], "fps": job["fps"]})  # fmt: skip
        return out
    goes = moves.travelled(shot["do"], job["frames"] / job["fps"]) > 0
    if not shot.get("friend"):
        return {"me": Actor(job["character"], me, picture, (0, 0), 0.0, 0.0 if goes else FACING[shot["camera"]])}  # fmt: skip
    friend = {**shot["friend"], "fps": job["fps"]}
    if goes:
        return {"me": Actor(job["character"], me, picture, (-0.4, 0), 0.0, 0.0),
                "friend": Actor(job["friend"], friend, picture, (0.4, 0.4), 0.0, 0.0)}  # fmt: skip
    # a bed, a desk or who falls needs room between them
    far = (
        0.5
        + sum(
            max(ROOM.get(a[k], 0) for a in x["do"] for k in ("move", "hold"))
            for x in (me, friend)
        )
        / 2
    )
    return {"me": Actor(job["character"], me, picture, (-far, 0), 0.0, -0.75),
            "friend": Actor(job["friend"], friend, picture, (far, 0), math.pi, 0.75, -1)}  # fmt: skip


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
            man.put(moves.pose(b["do"], b["phase"] + i / self.fps), 0, 0, 0)
            man.key(i + 1)


def paint(materials, at, col, fps):
    """Turns all of a body, but not its eyes and mouth, into one colour in a third of a second."""
    for m in materials:
        if m is None or m.name.startswith("ink"):
            continue
        slot = m.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
        if at > 0:
            slot.keyframe_insert("default_value", frame=1 + at * fps)
        slot.default_value = (*linear(col), 1)
        slot.keyframe_insert(
            "default_value", frame=1 + (at + 0.3 if at > 0 else 0) * fps
        )


def overview(crowd, shot, goes, size):
    """The camera that sees all of a crowd, or the middle of a street of people, and the character
    from where it starts to where it ends (goes: metres)."""
    room = 2.4 if shot.get("friend") else 1.0  # also for who lies down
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
    if place["kind"] in places.OUTDOORS and place["time"] == "day":
        back.inputs[0].default_value = (*places.SKY, 1)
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
    if place["kind"] == "train":
        place = {**place, "frames": job["frames"], "fps": job["fps"], "open": shot["camera"] == "crowd"}  # fmt: skip
    {**stage.PLACES, **places.PLACES}[place["kind"]](place, random.Random(place["seed"]))  # fmt: skip
    ride = job.get("ride")
    if ((crowd and shot["camera"] == "crowd") or ride) and place["kind"] not in (
        "studio",
        *places.PLACES,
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
    if ride or place["kind"] in places.PLACES:
        key.visible_glossy = rim.visible_glossy = False  # no lamp in the road
    tall = job["size"][1] > job["size"][0]
    if job.get("graph"):
        shot = {**shot, "at": charts.room(tall)[0]}
    who = cast(job)
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    cam.data.clip_end = 3000
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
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
    for i in range(frames):
        t = i / fps
        for one in who.values():
            one.move(t, middle)
            one.man.key(i + 1)
        if ride:
            come = rides.moved(ride, t)
            under.put(middle + come, rides.LANE, rides.shake(ride, t), come)
            under.key(i + 1)
        if crowded:
            crowded.key(i)
        cut = next(c for c in reversed(cuts) if c[0] <= t + 1e-9)
        shown = list(who.values()) if cut[1] == "both" else [who[cut[1]]]
        cx, cy, low = (sum(o.seen[k] for o in shown) / len(shown) for k in range(3))
        wide = max(abs(o.seen[0] - cx) + 0.45 + 0.35 * o.p["side"] for o in shown)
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
        if kind == "fly":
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
            at, to, lens, stop = view(kind, cx, cy, hip, t - cut[0], tall, half)
        if not high and cut[1] == "friend" and who["friend"].flip < 0:
            # who looks left is seen from the other side
            at = (2 * cx - at[0], *at[1:])
        if (
            shot.get("zoom") is not None and t > shot["zoom"] >= cut[0]
        ):  # until the next cut
            k = moves.ease((t - shot["zoom"]) / 0.16)
            face = who[shot.get("zoom_on", "me")].man.head.location
            to = moves.mix(list(to), list(face), 0.85 * k)
            lens *= 1 + (0.35 if kind == "close" else 0.8) * k
        if shot.get("lift") and kind not in ("above", "crowd"):
            up = 0.35 if kind == "close" else 0.5
            at, to = ((*x[:2], x[2] + up) for x in (at, to))
        aim(cam, at, to)
        focus.location = to
        for one in who.values():
            one.fx.put(one.p, t, cam)
            one.fx.key(i + 1)
        cam.data.lens, cam.data.dof.aperture_fstop = lens, stop
        aim(key, (cx + 1.5, cy - 2.7, 2.9), (cx, cy, 1.1))
        aim(rim, (cx - 2.0, cy + 1.8, 2.8), (cx, cy, 1.2))
        for o in (cam, focus, key, rim):
            o.keyframe_insert("location", frame=i + 1)
            o.keyframe_insert("rotation_euler", frame=i + 1)
        cam.data.keyframe_insert("lens", frame=i + 1)
        cam.data.dof.keyframe_insert("aperture_fstop", frame=i + 1)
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
