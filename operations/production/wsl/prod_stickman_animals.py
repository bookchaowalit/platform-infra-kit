"""The shapes of the animals of prod ai stickman (a part of prod_stickman_blend.py, which runs inside
Blender); how they move is in prod_stickman_pet.py."""

import math

import prod_stickman_pet as pet
from mathutils import Euler
from mathutils import Vector as V
from prod_stickman_stage import (
    UP, ball, between, cone, empty, linear, material, rod, shape,
)  # fmt: skip


def egg(m, loc, size, parent, turn=(0, 0, 0)):
    o = ball(1, m, loc)
    o.scale, o.rotation_euler, o.parent = size, turn, parent
    return o


def spike(low, high, tall, loc, m, parent, turn=(0, 0, 0)):
    o = cone(low, high, tall, loc, m)
    o.rotation_euler, o.parent = turn, parent
    return o


class Animal:
    def __init__(self, kind, color, n):
        k = pet.KINDS[kind]
        self.kind, self.k = kind, k
        col = linear(color)
        self.fur = fur = material(f"fur{n}", col, 0.75)
        pale = material(f"pale{n}", [c + (1 - c) * 0.6 for c in col], 0.75)
        dark = material(f"dark{n}", [c * 0.35 for c in col], 0.7)
        ink = material("ink", (0.01, 0.01, 0.012), 0.25)
        pink = material(f"pink{n}", (0.85, 0.32, 0.32), 0.6)
        long, wide, high = k["body"]
        r = k["head"]
        self.trunk, self.head = empty(f"{kind}{n}"), empty(f"{kind}{n}_head")
        egg(fur, (0, 0, 0), (long, wide, high), self.trunk)
        egg(fur, (long * 0.5, 0, high * 0.12), (long * 0.52, wide * 1.02, high * 1.02), self.trunk)  # fmt: skip
        head = self.head
        egg(fur, (0, 0, 0), (r, r * 0.98, r * 0.95), head)
        eye, apart, up = r * 0.15, 0.42, 0.2
        self.ears, self.tail, self.trunk_parts, self.mouth = [], [], [], None
        if kind in ("dog", "cat", "rabbit"):
            snout = {"dog": 0.62, "cat": 0.34, "rabbit": 0.34}[kind]
            egg(pale, (r * 0.78, 0, -r * 0.28), (r * snout, r * 0.42, r * 0.34), head)
            egg(ink if kind == "dog" else pink, (r * (0.78 + snout * 0.95), 0, -r * 0.12), (r * 0.13, r * 0.17, r * 0.12), head)  # fmt: skip
            self.mouth = egg(pink, (r * (0.72 + snout * 0.6), 0, -r * 0.5), (r * 0.2, r * 0.2, r * 0.1), head)  # fmt: skip
            egg(pale, (long * 0.62, 0, -high * 0.35), (long * 0.36, wide * 0.72, high * 0.7), self.trunk)  # fmt: skip
        if kind == "dog":
            for s in (1, -1):
                self.ears.append(egg(dark, (-r * 0.1, s * r * 0.92, r * 0.12), (r * 0.34, r * 0.14, r * 0.62), head, (s * 0.35, 0, 0)))  # fmt: skip
        elif kind == "cat":
            for s in (1, -1):
                self.ears.append(spike(r * 0.36, 0.004, r * 0.68, (0, s * r * 0.55, r * 0.98), fur, head, (-s * 0.3, 0, 0)))  # fmt: skip
                spike(r * 0.22, 0.003, r * 0.45, (r * 0.13, s * r * 0.54, r * 0.95), pink, head, (-s * 0.3, 0, 0))  # fmt: skip
                for z in (-0.28, -0.4):
                    hair = rod(r * 0.018, pale)
                    between(hair, V((r * 0.95, s * r * 0.25, r * z)), V((r * 0.9, s * r * 1.05, r * (z * 1.4 + 0.1))))  # fmt: skip
                    hair.parent = head
            for x in (-0.35, 0.0, 0.35):  # stripes
                egg(dark, (long * x, 0, high * 0.3), (long * 0.06, wide * 1.0, high * 0.76), self.trunk)  # fmt: skip
        elif kind == "rabbit":
            for s in (1, -1):
                self.ears.append(egg(fur, (-r * 0.2, s * r * 0.42, r * 1.75), (r * 0.2, r * 0.26, r * 0.95), head, (-s * 0.14, -0.12, 0)))  # fmt: skip
                egg(pink, (-r * 0.05, s * r * 0.42, r * 1.72), (r * 0.1, r * 0.15, r * 0.75), head, (-s * 0.14, -0.12, 0))  # fmt: skip
            egg(pale, (-long, 0, high * 0.2), (0.055, 0.055, 0.055), self.trunk)
        elif kind == "buffalo":
            egg(dark, (r * 0.85, 0, -r * 0.35), (r * 0.6, r * 0.62, r * 0.5), head)
            self.mouth = egg(pink, (r * 1.1, 0, -r * 0.78), (r * 0.25, r * 0.35, r * 0.1), head)  # fmt: skip
            horn = material("horn", (0.16, 0.14, 0.13), 0.35)
            for s in (1, -1):
                egg(ink, (r * 1.4, s * r * 0.25, -r * 0.25), (r * 0.07, r * 0.1, r * 0.08), head)  # fmt: skip
                self.ears.append(egg(fur, (-r * 0.1, s * r * 1.25, r * 0.12), (r * 0.18, r * 0.42, r * 0.24), head))  # fmt: skip
                a = V((-r * 0.1, s * r * 0.6, r * 0.7))
                for j, (x, y, z) in enumerate(((-0.25, 1.35, 0.95), (-0.5, 1.75, 1.45), (-0.62, 1.7, 2.0))):  # fmt: skip
                    b = V((r * x, s * r * y, r * z))
                    part, joint = rod(r * (0.2 - 0.05 * j), horn), ball(r * (0.18 - 0.05 * j), horn, b)  # fmt: skip
                    between(part, a, b)
                    part.parent = joint.parent = head
                    a = b
        elif kind == "elephant":
            for s in (1, -1):
                self.ears.append(egg(fur, (-r * 0.35, s * r * 1.12, r * 0.05), (r * 0.12, r * 0.62, r * 0.78), head, (0, 0, s * 0.5)))  # fmt: skip
                egg(pink, (-r * 0.24, s * r * 1.14, r * 0.05), (r * 0.08, r * 0.45, r * 0.6), head, (0, 0, s * 0.5))  # fmt: skip
                tusk = spike(r * 0.09, r * 0.03, r * 0.5, (r * 0.92, s * r * 0.4, -r * 0.5), material("tusk", (0.9, 0.87, 0.76), 0.35), head)  # fmt: skip
                tusk.rotation_euler = (0, 1.9, 0)
            self.trunk_parts = [ball(r * (0.3 - 0.028 * j), fur) for j in range(7)]
            for o in self.trunk_parts:
                o.parent = head
        else:  # a chicken
            red, beak = material("comb", (0.75, 0.03, 0.03), 0.6), material("beak", (0.95, 0.5, 0.05), 0.5)  # fmt: skip
            egg(fur, (0.02, 0, -r * 1.25), (r * 0.72, r * 0.7, r * 1.4), head)
            for x, z in ((0.45, 0.95), (0.0, 1.15), (-0.45, 0.95)):
                egg(red, (r * x, 0, r * z), (r * 0.3, r * 0.12, r * 0.34), head)
            egg(red, (r * 0.95, 0, -r * 0.75), (r * 0.14, r * 0.16, r * 0.34), head)
            spike(r * 0.32, 0.004, r * 0.7, (r * 1.2, 0, -r * 0.08), beak, head, (0, math.pi / 2, 0))  # fmt: skip
            self.mouth = spike(r * 0.22, 0.004, r * 0.5, (r * 1.05, 0, -r * 0.26), beak, head, (0, math.pi / 2, 0))  # fmt: skip
            for s in (1, -1):
                self.ears.append(egg(pale, (-0.01, s * wide * 0.95, 0.01), (long * 0.62, wide * 0.2, high * 0.55), self.trunk))  # fmt: skip
            for j in range(4):  # the feathers of the tail
                egg(dark if j % 2 else fur, (-long * (0.95 + 0.07 * j), (j - 1.5) * 0.025, high * (0.55 + 0.16 * j)), (0.12, 0.022, 0.045), self.trunk, (0, 0.75, 0))  # fmt: skip
            eye, apart, up = r * 0.2, 0.66, 0.22
        self.eyes = []
        for s in (1, -1):
            x = r * math.sqrt(max(0.05, 0.92 - apart**2 - up**2))
            self.eyes.append(egg(ink, (x, s * r * apart, r * up), (eye * 0.7, eye, eye * 1.25), head))  # fmt: skip
        self.eye = eye
        thick = k["thick"]
        skin = beak if kind == "chicken" else fur
        count = 2 if kind == "chicken" else 4
        self.legs = [rod(thick, skin) for _ in range(count)]
        self.tops = [ball(thick * 1.03, skin) for _ in range(count)]
        self.paws = [ball(1, skin if kind == "chicken" else dark if kind in ("buffalo", "elephant") else pale) for _ in range(count)]  # fmt: skip
        self.neck = rod(r * 0.62 if kind != "chicken" else r * 0.7, fur)
        if kind not in ("rabbit", "chicken"):
            size = {"dog": 0.028, "cat": 0.022, "buffalo": 0.022, "elephant": 0.022}[kind]  # fmt: skip
            self.tail = [ball(size, fur) for _ in range(9)]
            if kind in ("buffalo", "elephant"):
                self.tail[-1].data = shape("ball", dark, (size * 2.1,) * 3)
        self.moving = [self.trunk, self.head, self.neck, *self.legs, *self.tops, *self.paws, *self.tail, *self.trunk_parts,
                       *self.eyes, *self.ears, *([self.mouth] if self.mouth else [])]  # fmt: skip
        self.rest = [(o, o.rotation_euler.copy()) for o in self.ears]

    def put(self, p, x, y, yaw):
        k, r = self.k, self.k["head"]
        f = V((math.cos(yaw), math.sin(yaw), 0))
        s = V((-f.y, f.x, 0))
        base = V((x, y, 0))

        def world(q):
            return base + f * q[0] + s * q[1] + UP * q[2]

        self.trunk.location = world((0, 0, p["up"]))
        self.trunk.rotation_euler = (0, -p["pitch"], yaw)
        at = self.head.location = world(p["head"])
        self.head.rotation_euler = (0, p["nod"], yaw + p["turn"])
        chest = world((p["hips"][0][0] if len(p["hips"]) > 2 else 0.05, 0, p["up"] + k["body"][2] * 0.1))  # fmt: skip
        between(self.neck, chest, at)
        thick = k["thick"]
        for leg, top, paw, hip, foot in zip(self.legs, self.tops, self.paws, p["hips"], p["feet"]):  # fmt: skip
            a, b = world(hip), world((foot[0], foot[1], foot[2] + thick * 0.8))
            between(leg, a, b)
            top.location, paw.location = a, b + f * thick * 0.5
            paw.scale = (thick * 1.55, thick * 1.2, thick * 0.8) if self.kind != "chicken" else (0.045, 0.035, 0.012)  # fmt: skip
            paw.rotation_euler.z = yaw
        for o in self.eyes:
            o.scale.z = self.eye * 1.25 * max(0.12, 1 - p["lid"])
        for (o, turn), side in zip(self.rest, (1, -1)):
            o.rotation_euler = Euler((turn.x + side * p["flap"], turn.y, turn.z + (side * 2 * p["flap"] if self.kind == "elephant" else 0)))  # fmt: skip
        if self.mouth:
            self.mouth.scale.z = (0.1 + 0.32 * p["mouth"]) * r if self.kind != "chicken" else 1  # fmt: skip
            if self.kind == "chicken":
                self.mouth.rotation_euler.y = math.pi / 2 + 0.5 * p["mouth"]
        root = p["tail"]
        for i, o in enumerate(self.tail):
            q = i / (len(self.tail) - 1)
            long, rise = {"dog": (0.2, 0.17), "cat": (0.17, 0.3)}.get(self.kind, (0.1, -0.34))  # fmt: skip
            low = 0.1 if p["up"] < k["leg"] and rise > 0 else 1.0  # flat on the ground
            at = (root[0] - long * math.sin(q * 1.4), 0.14 * p["wag"] * q**1.5, max(0.03, root[2] + rise * q**1.3 * low))  # fmt: skip
            o.location = world(at)
        for i, o in enumerate(self.trunk_parts):
            q = i / 6
            curl = 0.4 + 1.4 * p["mouth"]  # it goes up when it calls
            o.location = (r * (0.95 + 0.55 * q * curl), 0.06 * p["wag"] * q, r * (-0.25 - 1.35 * q + 1.7 * q * q * curl))  # fmt: skip

    def key(self, frame):
        for o in self.moving:
            for path in ("location", "rotation_quaternion" if o.rotation_mode == "QUATERNION" else "rotation_euler", "scale"):  # fmt: skip
                o.keyframe_insert(path, frame=frame)
