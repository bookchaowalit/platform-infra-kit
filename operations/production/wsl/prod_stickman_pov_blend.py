"""What camera: pov of prod ai stickman needs in Blender (a part of prod_stickman_blend.py): the two hands of
who looks, what they hold with its words, and a stall (a counter and a shelf full of things). The hands hang on
one empty that goes with the camera; prod_stickman_pov.py says where they are."""

import itertools
import math
import random

import bpy
import prod_stickman_pov as pov
import prod_stickman_stage as stage
import prod_stickman_things as things
from mathutils import Vector as V
from prod_stickman_dread import red_pair
from prod_stickman_fingers import capsule
from prod_stickman_stage import (
    UP, Thing, ball, between, cone, cube, linear, material, put, rod,
)  # fmt: skip

SLEEVES = ("hoodie", "suit", "coat", "shirt")  # these reach the hand
THICK = 0.027  # a finger


class Hand:
    """The right hand (side 1), or the left one as its mirror image (-1)."""

    def __init__(self, side, skin, sleeve):
        self.side = side
        self.arm = rod(0.046, skin, f"pov_arm{side}")
        self.cuff = rod(0.066, sleeve, f"pov_cuff{side}") if sleeve else None
        self.palm = ball(0.072, skin, name=f"pov_palm{side}")
        self.palm.rotation_mode = "QUATERNION"
        finger = capsule(skin, THICK)
        self.fingers = [put(finger, name=f"pov_finger{side}{k}") for k in range(5)]
        for o in self.fingers:
            o.rotation_mode = "QUATERNION"
        self.parts = [x for x in (self.arm, self.cuff, self.palm, *self.fingers) if x]

    def put(self, place, way, shape):
        at, d = V(place), V(way).normalized()
        inner = V(pov.across(d, self.side, shape[6]))  # the thumb is there
        elbow = V((at.x - 0.42, at.y - 0.26 * self.side, at.z - 0.8))
        between(self.arm, elbow, at)
        if self.cuff:
            between(self.cuff, elbow, elbow.lerp(at, 0.76))
        self.palm.location = at
        self.palm.rotation_quaternion = d.to_track_quat("Z", "Y")
        edge = shape[5]
        # the fingers are beside each other, or behind each other in a hand seen from its edge
        row = inner.lerp(V((-1, 0, 0)), edge)
        self.palm.scale = (1 - 0.45 * edge, 1, 1.08)
        for k, (o, seen) in enumerate(zip(self.fingers, shape)):
            if k == 0:  # over the front of what is held, nearer to the eyes
                go = (inner * (1 - edge) + d * (0.3 + edge) + V((-0.15, 0, 0))).normalized()  # fmt: skip
                start = at + V((-0.075, 0, 0)) + inner * 0.02 * (1 - edge)
            else:
                go = (d + row * (2.3 - k) * 0.2 * (1 - 0.7 * edge)).normalized()
                start = at + d * 0.045 + row * (2.5 - k) * 0.034
            o.location = start
            o.rotation_quaternion = go.to_track_quat("Z", "Y")
            thick = max(1e-4, min(1.0, 3 * seen))
            long = seen * (1.0, 1.1, 1.2, 1.1, 0.9)[k]
            o.scale = (thick, thick, max(1e-4, long))

    def key(self, frame):
        for o in self.parts:
            o.keyframe_insert("location", frame=frame)
            o.keyframe_insert("rotation_quaternion", frame=frame)
            o.keyframe_insert("scale", frame=frame)


def printed(kind, picture):
    """A sheet, a ticket or a phone; its face looks back to the eyes."""
    wide, high, _size = pov.PRINTED[kind]
    dark = kind == "phone"
    edge, thick = (0.018, 0.022) if dark else (0.0, 0.006)
    body = material("pov_case", (0.02, 0.02, 0.03) if dark else (0.92, 0.91, 0.87), 0.4)
    back = cube((0, 0, 0), (thick, wide + edge, high + edge), body, 0.008 if dark else 0.0)  # fmt: skip
    me = bpy.data.meshes.new("pov_face")
    a, b, x = wide / 2, high / 2, -thick / 2 - 0.002
    me.from_pydata([(x, a, -b), (x, -a, -b), (x, -a, b), (x, a, b)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for k, at in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[k].uv = at
    m = material("pov_words", (1, 1, 1), 0.8)
    shader, links = m.node_tree.nodes["Principled BSDF"], m.node_tree.links
    image = m.node_tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(picture)
    image.image.pack()  # the saved .blend keeps it
    links.new(image.outputs["Color"], shader.inputs["Base Color"])
    links.new(image.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 0.9 if dark else 0.25
    me.materials.append(m)
    return Thing(f"pov_{kind}", [back, put(me)])


def bowl():
    """Of food: something fine in strips with red chillies on it."""
    clay = material("pov_bowl", (0.93, 0.93, 0.9), 0.4)
    band = material("pov_band", (0.1, 0.25, 0.6), 0.5)
    strips = material("pov_strips", (0.72, 0.78, 0.36), 0.7)
    out = [cone(0.07, 0.15, 0.1, (0, 0, 0), clay), cone(0.143, 0.151, 0.014, (0, 0, 0.045), band)]  # fmt: skip
    heap = ball(0.135, strips, (0, 0, 0.045))
    heap.scale = (1, 1, 0.42)
    out.append(heap)
    rnd = random.Random(4)
    red, nut = material("pov_chilli", (0.85, 0.04, 0.03), 0.4), material("pov_nut", (0.8, 0.6, 0.35), 0.7)  # fmt: skip
    for n in range(26):
        a, r = rnd.uniform(0, 2 * math.pi), 0.115 * math.sqrt(rnd.random())
        at = V((r * math.cos(a), r * math.sin(a), 0.045 + 0.057 * math.sqrt(1 - (r / 0.135) ** 2)))  # fmt: skip
        way = V((math.cos(a * 3), math.sin(a * 3), 0.12)) * 0.026
        if n < 14:
            strip = rod(0.0045, strips)
            between(strip, at - way * 1.6, at + way * 1.6)
            out.append(strip)
        elif n < 22:
            chilli = rod(0.0085, red)
            between(chilli, at - way, at + way)
            out.append(chilli)
        else:
            out.append(ball(0.012, nut, at))
    return Thing("pov_food", out)


def shoes():
    """The pair from before the door, held side by side and seen from the side."""
    before = set(bpy.data.objects)
    red_pair(0.0, 0.0, 0.0)
    out = list(set(bpy.data.objects) - before)
    for o in out:  # shoe() stands them on a mat
        o.location.z -= 0.12
    return Thing("pov_shoes", out)


def bolt():
    """A new bolt for a door, still on the card it is sold on."""
    steel, dark = material("pov_steel", (0.6, 0.65, 0.72), 0.35), material("pov_screw", (0.1, 0.11, 0.13), 0.5)  # fmt: skip
    card, band = material("pov_card", (0.93, 0.9, 0.8), 0.8), material("pov_card_band", (0.72, 0.1, 0.08), 0.8)  # fmt: skip
    out = [cube((0.03, 0, -0.17), (0.008, 0.26, 0.5), card, 0.003), cube((0.024, 0, 0.045), (0.006, 0.26, 0.07), band)]  # fmt: skip
    out += [cube((0.014, 0, -0.24), (0.012, 0.12, 0.28), steel, 0.004), cube((0.014, 0, -0.045), (0.012, 0.12, 0.06), steel, 0.004)]  # fmt: skip
    for a, b, r in (((-0.01, 0, -0.35), (-0.01, 0, -0.03), 0.021), ((-0.01, 0, -0.25), (-0.045, 0.055, -0.25), 0.014)):  # fmt: skip
        o = rod(r, steel)
        between(o, V(a), V(b))
        out.append(o)
    out.append(ball(0.024, steel, (-0.048, 0.06, -0.25)))
    out += [cube((-0.004, 0, z), (0.06, 0.075, 0.03), dark, 0.006) for z in (-0.33, -0.17, -0.045)]  # fmt: skip
    for o in out:  # the hand has its lower edge
        o.location.z += 0.24
    return Thing("pov_bolt", out)


class View:
    """The eyes: where the camera is, and an empty at the same place that the hands are on."""

    def __init__(self, data, look, pictures, high, seconds, people):
        """pictures: {row of hands: the picture of its words}; high: metres from the ground to the eyes."""
        self.data, self.seconds, self.high, self.people = data, seconds, high, people
        before = set(bpy.data.objects)
        self.rig = stage.empty("pov")
        skin = material("pov_skin", linear(look["skin"]), 0.45)
        top = (look.get("clothes") or {}).get("top")
        sleeve = None
        if top and top["kind"] in SLEEVES:
            sleeve = material("pov_sleeve", linear(top["color"]), 0.8)
        self.hands = {"right": Hand(1, skin, sleeve), "left": Hand(-1, skin, sleeve)}
        made = {
            **stage.THINGS,
            **things.THINGS,
            "bowl": bowl,
            "shoes": shoes,
            "bolt": bolt,
        }
        self.things, self.of = {}, {}
        for n, r in enumerate(data["hands"]):
            kind, picture = r["hold"], pictures.get(str(n))
            if kind == "none":
                continue
            self.of[n] = of = (kind, picture)
            if of not in self.things:
                self.things[of] = printed(kind, picture) if picture else made[kind]()
        self.parts = set(bpy.data.objects) - before
        for o in self.parts - {self.rig}:
            if o.parent is None:
                o.parent = self.rig

    def put(self, t, face):
        """face: where the head is of who stands in front. Returns (the camera, what it looks at)."""
        turn, up, far, bob = pov.eyes(self.data, t, self.seconds, self.people)
        near = pov.nearer(self.data, t)
        at = V(
            (face[0], face[1] - far + near, self.high + bob - self.data.get("low", 0.0))
        )
        up += math.atan2(face[2] - pov.UNDER - self.high, far)
        yaw = math.pi / 2 + turn
        ahead = V((math.cos(yaw) * math.cos(up), math.sin(yaw) * math.cos(up), math.sin(up)))  # fmt: skip
        # the hands go up and down less than the head
        self.rig.location = at - UP * bob * 0.6
        self.rig.rotation_euler = (0, -up, yaw)
        p = pov.pose(self.data["hands"], t)
        for name, hand in self.hands.items():
            hand.put(*p[name])
        on = self.of[p["row"]] if p["thing"] else None
        for of, thing in self.things.items():
            flat = of[0] in pov.PRINTED
            if of == on:
                turned = (0.03, p["tip"] - (0.1 if flat else 0.0), 0.0)
                thing.show(True, p["at"], turned, 1.0 if flat else pov.THINGS[of[0]][2])
            else:
                thing.show(False, (0.5, 0, -2))
        return at, at + ahead * far

    def key(self, frame):
        for k in ("location", "rotation_euler"):
            self.rig.keyframe_insert(k, frame=frame)
        for x in (*self.hands.values(), *self.things.values()):
            x.key(frame)


# ---------- a stall ----------

SIZE = 1.35  # of the things in a stall
BRIGHT = ((226, 60, 45), (245, 165, 40), (70, 150, 80), (50, 110, 190), (240, 215, 90), (150, 80, 150))  # fmt: skip


class Goods:
    """Things to sell, each about as wide as a hand; k says which colour one has."""

    def __init__(self):
        self.bright = [material(f"pov_goods{k}", linear(c), 0.55) for k, c in enumerate(BRIGHT)]  # fmt: skip
        self.cream = material("pov_cream", (0.9, 0.85, 0.72), 0.7)
        self.gold = material("pov_gold", (0.85, 0.55, 0.1), 0.35)
        self.white = material("pov_white", (0.92, 0.92, 0.9), 0.5)
        self.brown = material("pov_brown", (0.36, 0.18, 0.07), 0.7)
        self.fire = material("pov_flame", (1.0, 0.62, 0.15), 0.5, 3.0)
        self.leaf = material("pov_leaf", (0.1, 0.36, 0.1), 0.7)

    def one(self, kind, at, k):
        before = set(bpy.data.objects)
        getattr(self, kind)(V((0, 0, 0)), self.bright[k % len(self.bright)])
        for o in set(bpy.data.objects) - before:
            o.location = V(at) + o.location * SIZE
            o.scale = V(o.scale) * SIZE

    def fruit(self, at, m):
        for p in ((-0.05, 0, 0.05), (0.05, 0, 0.05), (0, -0.045, 0.052), (0, -0.01, 0.125)):  # fmt: skip
            ball(0.052, m, at + V(p))
        ball(0.02, self.leaf, at + V((0, -0.02, 0.182))).scale = (1.4, 0.7, 0.5)

    def bottle(self, at, m):
        cone(0.045, 0.045, 0.17, at + UP * 0.085, m)
        cone(0.045, 0.018, 0.05, at + UP * 0.195, m)
        cone(0.02, 0.02, 0.05, at + UP * 0.24, self.white)
        cone(0.0465, 0.0465, 0.07, at + UP * 0.085, self.cream)

    def jar(self, at, m):
        cone(0.06, 0.06, 0.13, at + UP * 0.065, m)
        cone(0.063, 0.063, 0.03, at + UP * 0.145, self.gold)
        cone(0.0615, 0.0615, 0.055, at + UP * 0.065, self.cream)

    def box(self, at, m):
        cube(at + UP * 0.085, (0.15, 0.1, 0.17), m, 0.006)
        cube(at + V((0, -0.052, 0.09)), (0.09, 0.004, 0.07), self.cream)

    def bowl(self, at, m):
        cone(0.045, 0.085, 0.075, at + UP * 0.04, m)
        ball(0.076, self.cream, at + UP * 0.075).scale = (1, 1, 0.5)
        ball(0.018, self.leaf, at + V((0.02, -0.03, 0.112)))

    def candle(self, at, _m):
        for dx in (-0.045, 0.0, 0.045):
            cone(0.014, 0.014, 0.15, at + V((dx, 0, 0.075)), self.gold)
            ball(0.012, self.fire, at + V((dx, 0, 0.17))).scale = (0.8, 0.8, 1.6)

    def garland(self, at, m):
        """White flowers on a ring with a red end, as is given at a Thai temple."""
        for k in range(12):
            a = k * math.pi / 6
            ball(0.022, self.white, at + V((0.058 * math.sin(a), 0, 0.135 + 0.058 * math.cos(a))))  # fmt: skip
        ball(0.024, m, at + UP * 0.055)
        cone(0.026, 0.008, 0.05, at + UP * 0.02, m)

    def basket(self, at, m):
        cone(0.065, 0.085, 0.09, at + UP * 0.045, self.brown)
        for dx, dy in itertools.product((-0.035, 0.035), (-0.03, 0.03)):
            ball(0.04, m, at + V((dx, dy, 0.1)))


def stall(data, x, y):
    """The counter in front of who stands at x, y, and the shelf behind. Returns its parts."""
    counter, shelf = data.get("counter"), data.get("shelf")
    if not counter and not shelf:
        return set()
    before = set(bpy.data.objects)
    goods = Goods()
    wood = material("pov_wood", (0.55, 0.34, 0.17), 0.6)
    white = material("pov_cloth", (0.93, 0.92, 0.88), 0.8)
    if counter:
        cloth = [white, material("pov_stripe", linear(counter["color"]), 0.8)]
        cube((x, y - 0.6, 0.83), (3.4, 0.46, 0.05), wood, 0.008)
        for n in range(-10, 11):
            cube((x + n * 0.16, y - 0.8, 0.4), (0.16, 0.02, 0.8), cloth[n % 2])
        kinds = counter["goods"]
        for n, dx in enumerate((-0.42, 0.42, -0.62, 0.62, -0.84, 0.84, -1.06, 1.06) if kinds else ()):  # fmt: skip
            # a pair of each; with many kinds each has one place
            kind = kinds[n % len(kinds)] if len(kinds) > 4 else kinds[n // 2 % len(kinds)]  # fmt: skip
            goods.one(kind, (x + dx, y - 0.55, 0.855), n // 2)
    if shelf:
        cloth, kinds = [white, material("pov_back", linear(shelf["color"]), 0.85)], shelf["goods"]  # fmt: skip
        for n in range(-9, 10):  # striped cloth behind, and a roof of it
            cube((x + n * 0.19, y + 1.12, 1.5), (0.19, 0.03, 3.0), cloth[n % 2])
            roof = cube((x + n * 0.19, y + 0.62, 2.78), (0.19, 1.3, 0.03), cloth[n % 2])
            roof.rotation_euler.x = 0.3
        for row in range(6):
            z, deep = 0.62 + row * 0.33, y + 0.72 + row * 0.055
            cube((x, deep + 0.06, z - 0.015), (3.3, 0.24, 0.03), wood)
            for n in range(-6, 7):
                kind = kinds[(row + n // 3) % len(kinds)]
                goods.one(kind, (x + n * 0.235 + 0.07 * (row % 2), deep + 0.02, z), (n * 5 + row * 3) % 7)  # fmt: skip
        for n in range(-4, 5):
            ball(0.045, goods.fire, (x + n * 0.4, y + 0.1, 2.5 - 0.05 * (n % 2)))
    return set(bpy.data.objects) - before
