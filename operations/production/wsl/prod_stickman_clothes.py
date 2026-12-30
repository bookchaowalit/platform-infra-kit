"""The clothes of prod ai stickman: tops, trousers, skirts, shoes, hair, hats and what goes with them
(a part of prod_stickman_blend.py, which runs inside Blender). prod_stickman_looks.py has the names.

What bends follows the bones of the body (sleeves, legs); the rest hangs on an empty at the hips that
is turned with the back (x forward, y left, z up the back), at each foot, or on the head."""

import math
from itertools import pairwise

import bpy
from mathutils import Matrix
from mathutils import Vector as V
from prod_stickman_chibi import beam, on_skull
from prod_stickman_stage import (
    ball,
    between,
    cube,
    empty,
    linear,
    material,
    put,
    rod,
    shape,
    worn,
)

SLEEVE = {
    "tshirt": 0.62,
    "polo": 0.62,
    "dress": 0.5,
    "scrubs": 0.66,
    "vest": 1.0,
}  # of the upper arm; else to the hand


def darker(col, k=0.6):
    return [x * k for x in col]


def ring(major, minor, m, loc=(0, 0, 0), turn=(0, 0, 0), size=(1, 1, 1)):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major, minor_radius=minor, location=loc, rotation=turn
    )
    o = bpy.context.object
    o.scale = size
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    return o


def egg(m, loc, size, name=None):
    o = ball(1, m, loc, name)
    o.scale = size
    return o


def tube(low, high, m):
    """A piece of cloth around a bone: low and high are the radii at its two ends."""
    o = put(shape("cone", m, (low, high, 1)))
    o.rotation_mode = "QUATERNION"
    return o


class Clothes:
    def __init__(self, look, head, eyes=None, own=None):
        self.waist = empty("waist")  # turned with the back
        self.waist.rotation_mode = "QUATERNION"
        self.soles = {lr: empty(f"shoe_{lr}") for lr in "lr"}
        self.tubes, self.knots, self.hems, self.flap = [], [], [], None
        for k in ("bottom", "top", "shoes"):
            if k in look:
                more = (
                    {"under": look.get("bottom", {}).get("kind")} if k == "top" else {}
                )
                getattr(self, k)(look[k]["kind"], linear(look[k]["color"]), **more)
        for x in look.get("extra", []):
            self.add_on(x["kind"], linear(x["color"]), look.get("top", {}).get("kind"))
        if "hair" in look:
            hair(
                look["hair"]["kind"],
                linear(look["hair"]["color"]),
                head,
                {x["kind"] for x in look.get("wear", [])},
                bool(eyes),
                own,
            )
        for x in look.get("wear", []):
            hat(x["kind"], linear(x["color"]), head, "hair" in look, eyes)
        self.bare_feet = "shoes" not in look
        self.moving = [
            self.waist,
            *self.soles.values(),
            *(o for o, *_ in (*self.tubes, *self.knots)),
        ]
        self.moving += [o for o, _long in self.hems] + (
            [self.flap] if self.flap else []
        )

    def on(self, *parts):
        """Fixed to the body: it leans with it."""
        for o in parts:
            o.parent = self.waist

    def around(self, bone, low, high, m, a=0.0, b=1.0):
        """Cloth around a bone of both sides, from share a to share b of it."""
        for lr in "lr":
            self.tubes.append((tube(low, high, m), f"{bone}_{lr}", a, b))

    def knot(self, joint, r, m):
        for lr in "lr":
            self.knots.append((ball(r, m), f"{joint}_{lr}"))

    # ---------- the parts ----------

    def trunk(self, m, low=0.1, high=0.112, bottom=-0.04):
        """The body of a top, from the hips to the shoulders."""
        o = put(
            shape("cone", m, (low, high, 0.44 - bottom)), (0, 0, (0.44 + bottom) / 2)
        )
        o.scale = (0.8, 1.0, 1)
        self.on(o, egg(m, (0, 0, 0.44), (0.09, 0.112, 0.055)))

    def sleeves(self, kind, m, wide=0.0):
        part = SLEEVE.get(kind)
        self.knot("shoulder", 0.074 + wide, m)
        if part:
            self.around("upper_arm", 0.073 + wide, 0.08 + wide, m, 0, part)
        else:
            self.around("upper_arm", 0.073 + wide, 0.068 + wide, m)
            self.knot("elbow", 0.068 + wide, m)
            self.around("forearm", 0.068 + wide, 0.072 + wide, m, 0, 0.8)

    def top(self, kind, col, under=None):
        m = material(kind, col, 0.85)
        dark, white = (
            material(f"{kind}_dark", darker(col), 0.8),
            material("white", (0.85, 0.86, 0.88), 0.8),
        )
        long = {"suit": -0.12, "coat": -0.1, "hoodie": -0.05}.get(kind, -0.04)
        wide = {"hoodie": 0.012, "coat": 0.006, "suit": 0.006}.get(kind, 0.0)
        self.trunk(m, 0.106 + wide, 0.112 + wide, long)
        self.sleeves(kind, white if kind == "vest" else m, wide)
        front = 0.09 + 0.8 * wide
        if kind in ("shirt", "polo", "coat", "suit"):
            for side in (1, -1):
                flap = cube(
                    (0.055, side * 0.043, 0.487),
                    (0.075, 0.06, 0.014),
                    white if kind == "suit" else m,
                    0.005,
                )
                flap.rotation_euler = (side * 0.5, 0.75, side * -0.35)
                self.on(flap)
        if kind in ("shirt", "polo"):
            self.on(
                *(
                    ball(0.0085, dark, (front, 0, z))
                    for z in (
                        (0.4, 0.33) if kind == "polo" else (0.4, 0.32, 0.24, 0.16, 0.08)
                    )
                )
            )
        if kind in ("suit", "coat"):
            inner = material(
                "inner",
                (0.85, 0.86, 0.88) if kind == "suit" else (0.12, 0.3, 0.4),
                0.85,
            )
            deep = 0.2 if kind == "suit" else 0.16
            self.on(
                egg(
                    inner,
                    (front - 0.027, 0, 0.44 - deep / 2 + 0.02),
                    (0.03, 0.045, deep / 2 + 0.02),
                )
            )
            for side in (1, -1):
                lapel = cube(
                    (front + 0.002, side * 0.045, 0.36),
                    (0.012, 0.035, 0.18),
                    dark if kind == "suit" else m,
                    0.005,
                )
                lapel.rotation_euler = (side * -0.2, -0.04, side * 0.35)
                self.on(lapel)
            self.on(*(ball(0.01, dark, (front + 0.002, 0.0, z)) for z in (0.2, 0.11)))
            self.on(
                cube(
                    (front - 0.012, 0.068, 0.3),
                    (0.012, 0.05, 0.008),
                    dark if kind == "suit" else m,
                    0.002,
                )
            )
        if kind == "scrubs":  # a deep collar and a pocket on the chest
            for side in (1, -1):
                edge = cube((front - 0.004, side * 0.026, 0.42), (0.02, 0.016, 0.12), dark, 0.004)  # fmt: skip
                edge.rotation_euler.x = side * -0.42
                self.on(edge)
            self.on(cube((front - 0.006, -0.055, 0.28), (0.016, 0.055, 0.06), dark, 0.004))  # fmt: skip
        if kind == "coat":
            for side in (1, -1):  # its pockets, and pens in the one on the chest
                self.on(cube((front - 0.004, side * 0.066, 0.06), (0.016, 0.062, 0.075), m, 0.005))  # fmt: skip
            self.on(cube((front - 0.012, -0.066, 0.28), (0.016, 0.05, 0.055), m, 0.004))
            for y, ink in ((-0.058, (0.05, 0.15, 0.6)), (-0.074, (0.7, 0.05, 0.05))):
                self.on(cube((front - 0.008, y, 0.32), (0.01, 0.009, 0.045), material("pens", ink, 0.4), 0.002))  # fmt: skip
        if kind == "coat":
            if under == "skirt":  # a short one, that ends over the skirt
                self.skirt(m, 0.118, 0.17, 0.15)
            else:
                self.skirt(m, 0.115, 0.15, 0.3)
        if kind == "hoodie":
            self.on(
                ring(0.102, 0.03, dark, (0, 0, -0.035), (0, 0, 0), (0.95, 1.06, 1.0))
            )
            self.on(
                ring(0.09, 0.035, m, (-0.03, 0, 0.475), (0, -0.35, 0), (1.0, 1.05, 1))
            )
            self.on(egg(m, (-0.1, 0, 0.42), (0.055, 0.1, 0.09)))
            self.on(cube((front, 0, 0.09), (0.02, 0.13, 0.09), dark, 0.012))
            for side in (1, -1):
                string = rod(0.005, white)
                between(
                    string,
                    V((front + 0.004, side * 0.03, 0.45)),
                    V((front + 0.008, side * 0.035, 0.34)),
                )
                self.on(string)
        if kind == "vest":
            shine = material("shine", (0.85, 0.88, 0.7), 0.3, 0.25)
            self.on(
                ring(0.11, 0.012, shine, (0, 0, 0.13), (0, 0, 0), (0.83, 1.01, 1.4))
            )
            self.on(
                *(
                    cube(
                        (front - 0.004, side * 0.06, 0.3),
                        (0.014, 0.022, 0.28),
                        shine,
                        0.003,
                    )
                    for side in (1, -1)
                )
            )
        if kind == "dress":
            self.skirt(m, 0.106, 0.21, 0.44)
            self.on(
                ring(0.104, 0.012, dark, (0, 0, 0.05), (0, 0, 0), (0.83, 1.01, 1.4))
            )

    def skirt(self, m, low, high, long):
        self.hems.append((tube(high, low, m), long))  # from the hem up to the waist

    def bottom(self, kind, col):
        m = material(kind, col, 0.85)
        self.on(egg(m, (0, 0, -0.005), (0.092, 0.112, 0.085)))
        if kind == "skirt":
            self.skirt(m, 0.1, 0.19, 0.27)
            return
        if kind == "shorts":
            self.around("thigh", 0.076, 0.09, m, 0, 0.72)
            return
        self.around("thigh", 0.078, 0.07, m)
        self.knot("knee", 0.07, m)
        self.around("shin", 0.07, 0.074, m, 0, 0.86)
        if kind == "jeans":
            light = material("turned_up", [min(1, x * 1.9 + 0.05) for x in col], 0.9)
            self.around("shin", 0.079, 0.079, light, 0.8, 0.88)

    def shoes(self, kind, col):
        m = material(kind, col, 0.3 if kind == "leather" else 0.6)
        sole = material(
            "sole",
            {"sneakers": (0.8, 0.8, 0.8), "boots": (0.05, 0.03, 0.02)}.get(
                kind, darker(col, 0.4)
            ),
            0.7,
        )
        for top in self.soles.values():
            parts = [
                egg(m, (0.01, 0, 0.005), (0.128, 0.08, 0.062)),
                egg(sole, (0.01, 0, -0.03), (0.136, 0.087, 0.022)),
            ]
            if kind == "sneakers":
                line = material(
                    "laces",
                    (0.12, 0.12, 0.14) if sum(col) > 1.2 else (0.85, 0.85, 0.85),
                    0.7,
                )
                for x in (0.03, 0.055):
                    parts.append(
                        cube(
                            (x, 0, 0.066 - 0.35 * (x - 0.02)),
                            (0.01, 0.07, 0.01),
                            line,
                            0.003,
                        )
                    )
            if kind == "slippers":
                parts.append(
                    ball(
                        0.03,
                        material("fluff", (0.9, 0.86, 0.84), 1.0),
                        (0.07, 0, 0.058),
                    )
                )
            for o in parts:
                o.parent = top
        if kind == "boots":
            self.around("shin", 0.077, 0.076, m, 0.58, 0.98)
            self.around(
                "shin",
                0.084,
                0.084,
                material("cuff", darker(col, 0.7), 0.7),
                0.56,
                0.62,
            )
        else:
            self.around(
                "shin",
                0.058,
                0.06,
                material("sock", (0.75, 0.75, 0.75), 0.9),
                0.84,
                1.0,
            )

    def add_on(self, kind, col, top):
        m = material(kind, col, 0.6)
        front = {"suit": 0.1, "coat": 0.1, "hoodie": 0.106}.get(top, 0.092)
        if kind == "tie":
            knot = cube((front - 0.004, 0, 0.445), (0.03, 0.036, 0.035), m, 0.008)
            blade = cube((front + 0.005, 0, 0.31), (0.012, 0.042, 0.25), m, 0.005)
            tip = cube((front + 0.005, 0, 0.185), (0.0115, 0.03, 0.03), m, 0.004)
            tip.rotation_euler.x = math.pi / 4
            self.on(knot, blade, tip)
        elif kind == "bowtie":
            for side in (1, -1):
                loop = put(
                    shape("cone", m, (0.04, 0.01, 0.06)),
                    (front + 0.006, side * 0.036, 0.445),
                )
                loop.rotation_euler.x, loop.scale = side * math.pi / 2, (0.5, 1, 1)
                self.on(loop)
            self.on(ball(0.016, m, (front + 0.008, 0, 0.445)))
        elif kind == "belt":
            self.on(ring(0.108, 0.013, m, (0, 0, 0.0), (0, 0, 0), (0.84, 1.01, 1.3)))
            self.on(
                cube(
                    (0.1, 0, 0.0),
                    (0.012, 0.04, 0.032),
                    material("buckle", (0.75, 0.62, 0.3), 0.25),
                    0.004,
                )
            )
        elif kind == "apron":
            self.on(cube((front + 0.006, 0, 0.28), (0.012, 0.13, 0.2), m, 0.004))
            self.on(ring(0.108, 0.009, m, (0, 0, 0.16), (0, 0, 0), (0.88, 1.05, 1.3)))
            self.on(cube((front + 0.01, 0, 0.09), (0.014, 0.2, 0.2), m, 0.005))
            self.flap = cube((0, 0, 0), (0.014, 0.24, 0.3), m, 0.005)
            self.flap.rotation_mode = "QUATERNION"
        elif kind == "badge":
            card = material("card", (0.93, 0.94, 0.96), 0.6)
            self.on(cube((front + 0.006, 0.064, 0.29), (0.01, 0.066, 0.05), card, 0.003),
                    cube((front + 0.009, 0.064, 0.306), (0.01, 0.066, 0.018), m, 0.003),
                    cube((front + 0.009, 0.064, 0.279), (0.009, 0.04, 0.007), material("pens", (0.15, 0.16, 0.2), 0.8)))  # fmt: skip
        elif kind == "stethoscope":
            pipe = material("scope", col, 0.5)
            half = [(-0.07, 0.03, 0.5), (-0.02, 0.1, 0.505), (0.06, 0.1, 0.47), (front + 0.01, 0.066, 0.4), (front + 0.014, 0.045, 0.31), (front + 0.014, 0.016, 0.255), (front + 0.014, 0, 0.245)]  # fmt: skip
            path = [*half, *((x, -y, z) for x, y, z in half[-2::-1])]
            self.on(beam("scope", pipe, path, 0.0085, 0.9),
                    beam("scope", pipe, [(front + 0.014, 0, 0.25), (front + 0.018, 0.004, 0.2), (front + 0.018, 0, 0.16)], 0.0085, 0.9),
                    egg(material("chest_piece", (0.72, 0.75, 0.8), 0.3), (front + 0.02, 0, 0.14), (0.012, 0.027, 0.027)))  # fmt: skip
        else:  # a backpack
            dark = material("straps", darker(col, 0.55), 0.7)
            self.on(
                cube((-0.17, 0, 0.27), (0.15, 0.25, 0.33), m, 0.045),
                cube((-0.25, 0, 0.2), (0.05, 0.18, 0.15), dark, 0.02),
            )
            for side in (1, -1):
                for a, b in (
                    ((front - 0.005, 0.07, 0.4), (front - 0.005, 0.08, 0.2)),
                    ((front - 0.005, 0.07, 0.4), (-0.1, 0.065, 0.5)),
                    ((front - 0.005, 0.08, 0.2), (-0.1, 0.1, 0.13)),
                ):
                    strap = rod(0.013, dark)
                    between(
                        strap,
                        V((a[0], side * a[1], a[2])),
                        V((b[0], side * b[1], b[2])),
                    )
                    self.on(strap)

    # ---------- each frame ----------

    def put(self, bones, feet, spine, f, stretch, yaw):
        """bones: {name: (from, to)}; feet: {l, r: where}."""
        hips, _chest = bones["torso"]
        left = spine.cross(f).normalized()
        ahead = left.cross(spine).normalized()
        self.waist.location = hips
        self.waist.rotation_quaternion = (
            Matrix((ahead, left, spine)).transposed().to_quaternion()
        )
        self.waist.scale = (1, 1, stretch)
        for o, name, a, b in self.tubes:
            x, y = bones[name]
            between(o, x.lerp(y, a), x.lerp(y, b))
        for o, joint in self.knots:
            name, lr = joint.rsplit("_", 1)
            bone, end = {
                "shoulder": ("upper_arm", 0),
                "elbow": ("upper_arm", 1),
                "knee": ("thigh", 1),
            }[name]
            o.location = bones[f"{bone}_{lr}"][end]
        for lr, o in self.soles.items():
            o.location, o.rotation_euler.z = feet[lr], yaw
        # along the thighs, so that it lies on the lap of who sits; wide enough for a stride
        knees = [bones[f"thigh_{lr}"][1] for lr in "lr"]
        down = ((knees[0] + knees[1]) / 2 - hips).normalized()
        apart = (knees[0] - knees[1]).length / 2
        longest = max((long for _hem, long in self.hems), default=0)
        wide = max(1.0, (0.09 + apart * longest / 0.43) / 0.17)
        for hem, long in self.hems:
            between(hem, hips + down * long, hips - down * 0.01)
            hem.scale = (wide, wide, hem.scale[2])
        if self.flap:  # over the thigh that is in front
            lead = max(
                ((k - hips).normalized() for k in knees), key=lambda d: d.dot(ahead)
            )
            out = left.cross(-lead).normalized()
            self.flap.location = hips + lead * 0.13 + out * 0.105
            self.flap.rotation_quaternion = (
                Matrix((out, left, -lead)).transposed().to_quaternion()
            )


# ---------- on the head: x is where the face looks, the skull is a ball of 0.27 ----------


def hair(kind, col, head, worn_too, high=False, own=None):
    """high: it leaves room for the brows of the cartoon face. own: what makes the
    hair on the skull of a body that has its own."""
    m = material("hair", col, 0.55)
    hat_on = bool(worn_too & {"cap", "beanie", "helmet", "chef"})
    out = []
    if own:
        out += own(kind, col, m, hat_on)
    if kind == "curly" and not hat_on:
        for i in range(90):  # evenly over the ball, but not on the face
            z = 1 - 2 * (i + 0.5) / 90
            a, r = i * 2.39996, math.sqrt(1 - z * z)
            x, y = r * math.cos(a), r * math.sin(a)
            if x < 0.62 * (z + (0.12 if high else 0.35)) - 0.05 or z > 0.86:
                out.append(ball(0.062, m, (0.262 * x, 0.262 * y, 0.262 * z + 0.012)))
    elif not own:
        out.append(
            egg(
                m,
                (-0.049, 0, 0.014) if high else (-0.036, 0, 0.034),
                (0.283, 0.284, 0.283),
                "hair",
            )
        )
    if kind in ("long", "bob"):
        low = -0.2 if kind == "long" else -0.09
        if own:  # behind the shoulders, not over the chest
            size = (0.13, 0.25, 0.27) if kind == "long" else (0.17, 0.262, 0.2)
            out.append(egg(m, (-0.15 if kind == "long" else -0.1, 0, low + 0.03), size))
        else:
            out.append(egg(m, (-0.1, 0, low), (0.19, 0.27, 0.3 if kind == "long" else 0.2)))  # fmt: skip
    if kind == "ponytail":
        tail = egg(m, (-0.36, 0, -0.04), (0.075, 0.085, 0.21))
        tail.rotation_euler.y = 0.35
        out += [
            tail,
            ring(
                0.045,
                0.02,
                material("band", (0.7, 0.1, 0.15), 0.6),
                (-0.31, 0, 0.13),
                (0, -1.0, 0),
            ),
        ]
    if kind == "bun" and not hat_on:
        out.append(ball(0.115, m, (-0.12, 0, 0.325)))
    if kind == "spiky" and not hat_on:
        for i in range(34):
            z = 1 - 0.95 * (i + 0.5) / 34
            a, r = i * 2.39996, math.sqrt(1 - z * z)
            d = V((r * math.cos(a) - 0.25, r * math.sin(a), z)).normalized()
            if d.x > 0.62 * d.z:
                continue
            spike = put(
                shape("cone", m, (0.07, 0.004, 0.17)), V((-0.05, 0, 0.03)) + d * 0.32
            )
            spike.rotation_mode = "QUATERNION"
            spike.rotation_quaternion = (d + V((0.25, 0, 0.25))).to_track_quat("Z", "Y")
            out.append(spike)
    if (
        kind in ("short", "ponytail", "bob", "long") and not hat_on and not own
    ):  # a fringe, parted at a side
        for y, wide, turn in ((0.075, 0.15, -0.42), (-0.12, 0.1, 0.62)):
            lock = egg(
                m, (0.1, y, 0.25) if high else (0.15, y, 0.215), (0.09, wide, 0.05)
            )
            lock.rotation_euler = (turn, 0.55, 0)
            out.append(lock)
    for o in out:
        o.parent = head


def hat(kind, col, head, haired, eyes=None):
    if kind in ("cap", "bow", "glasses"):
        top = empty(f"wears_{kind}")
        worn(kind, col, top, *([eyes] if eyes else []))
    else:
        top = empty(f"wears_{kind}")
        m, out = material(kind, col, 0.8 if kind in ("beanie", "chef") else 0.35), []
        if kind == "beanie":
            out = [egg(m, (-0.045, 0, 0.13), (0.258, 0.264, 0.205)), ring(0.243, 0.032, material("fold", darker(col, 0.75), 0.9), (-0.03, 0, 0.14), (0, -0.2, 0), (1, 1.03, 1.3)),
                   ball(0.06, material("pompom", (0.85, 0.84, 0.8), 1.0), (-0.07, 0, 0.35))]  # fmt: skip
        elif kind == "helmet":  # open at the face, with a peak
            dark = material("rim", (0.03, 0.03, 0.035), 0.5)
            shell = egg(m, (-0.075, 0, 0.085), (0.295, 0.302, 0.265))
            shell.rotation_euler.y = -0.12
            if (
                eyes and eyes[1] < 0
            ):  # over the simple face: of the shell itself, at its edge
                peak = egg(m, (0.165, 0, 0.155), (0.15, 0.2, 0.018))
                peak.rotation_euler.y = 0.16
            else:
                peak = egg(dark, (0.165, 0, 0.2), (0.14, 0.19, 0.016))
                peak.rotation_euler.y = 0.12
            stripe = egg(
                material("stripe", (0.9, 0.9, 0.9), 0.4),
                (-0.075, 0, 0.09),
                (0.298, 0.045, 0.268),
            )
            stripe.rotation_euler.y = -0.12
            out = [shell, peak, stripe]
        elif kind == "chef":
            band = put(shape("cone", m, (0.215, 0.225, 0.17)), (-0.03, 0, 0.255))
            out = [band] + [
                ball(0.12, m, (-0.03 + 0.15 * math.cos(a), 0.15 * math.sin(a), 0.385))
                for a in (k * math.pi / 3 for k in range(6))
            ]
            out.append(ball(0.17, m, (-0.03, 0, 0.4)))
        elif kind == "crown":
            m = material("gold", col, 0.2)
            m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.9
            out = [ring(0.165, 0.022, m, (-0.02, 0, 0.235), (0, 0, 0), (1, 1, 1.6))]
            for k in range(7):
                a = k * 2 * math.pi / 7
                x, y = -0.02 + 0.165 * math.cos(a), 0.165 * math.sin(a)
                out += [
                    put(shape("cone", m, (0.045, 0.004, 0.12)), (x, y, 0.31)),
                    ball(0.018, m, (x, y, 0.375)),
                ]
        elif kind == "mustache":
            for side in (1, -1):
                low = eyes[1] - 0.012 if eyes and eyes[1] < 0 else 0.0
                tip = egg(m, (0.262 + 0.2 * low, side * 0.042, -0.042 + low), (0.018, 0.05, 0.017))  # fmt: skip
                tip.rotation_euler.x = side * -0.3
                out.append(tip)
        elif kind == "blush":
            out = [
                egg(m, (0.232, side * 0.135, -0.045), (0.012, 0.036, 0.022))
                for side in (1, -1)
            ]
            for side, o in zip((1, -1), out, strict=True):
                o.rotation_euler.z = side * 0.52
        elif kind == "tired":  # dark rings under the eyes
            y, z = (0.092, -0.052) if eyes else (0.085, -0.04)
            m = material("blush_tired", col, 0.8)
            for side in (1, -1):
                out.append(egg(m, (0, 0, 0), (0.006, 0.042, 0.02)))
                on_skull(out[-1], side * y, z, 0.004)
        elif kind == "sunglasses":
            low = eyes[1] - 0.035 if eyes and eyes[1] < 0 else 0.0
            for side in (1, -1):
                if eyes and eyes[1] < 0:  # the small eyes of the simple face are lower
                    lens = egg(m, (0.262, side * 0.088, eyes[1] + 0.002), (0.03, 0.078, 0.062))  # fmt: skip
                    lens.rotation_euler.z = side * 0.3
                elif eyes:  # around the eyes of the cartoon face
                    lens = egg(m, (0.285, side * 0.1, 0.043), (0.03, 0.108, 0.098))
                    lens.rotation_euler.z = side * 0.34
                else:
                    lens = egg(m, (0.268, side * 0.088, 0.03), (0.016, 0.08, 0.062))
                out.append(lens)
                arm = rod(0.01, m)
                between(
                    arm,
                    V((0.255, side * 0.16, 0.045 + low)),
                    V((0.0, side * 0.278, 0.05 + low)),
                )
                out.append(arm)
            out.append(cube((0.275, 0, 0.05 + low), (0.014, 0.05, 0.018), m, 0.004))
        else:  # headphones
            out = []  # a band over the top, from ear to ear
            arc = [
                V((0, 0.3 * math.cos(a), 0.3 * math.sin(a)))
                for a in (k * math.pi / 14 for k in range(15))
            ]
            for a, b in pairwise(arc):
                part = rod(0.02, m)
                between(part, a, b)
                out += [part, ball(0.02, m, b)]
            pad = material("pad", darker(col, 0.5), 0.9)
            for side in (1, -1):
                out += [
                    egg(m, (0, side * 0.3, 0), (0.085, 0.035, 0.095)),
                    egg(pad, (0, side * 0.275, 0), (0.09, 0.03, 0.1)),
                ]
        for o in out:
            o.parent = top
    top.parent = head
    if eyes and kind == "beanie":  # its fold leaves the brows free
        top.rotation_euler.y -= 0.17
    if haired and kind in ("cap", "beanie", "helmet", "chef", "crown", "bow"):
        top.scale = (1.07, 1.07, 1.07)
