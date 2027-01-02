"""The bus stop of prod ai stickman: a shelter by a dark road, a woman who waits there, and the last bus, which
nobody drives (a part of prod_stickman_blend.py, which runs inside Blender). Nothing written but the timetable.

All of it is built as somebody in the shelter sees it who looks at the road: x to the right, y over the road. The
bus comes from the right and has its door at x 0. view: bench looks along the bench (to the right), away after the
bus (to the left): then everything is turned round the eyes. A drawn look keeps one colour of each material for a
whole shot, so what the light of the bus falls on is there twice, and one takes the place of the other."""

import math
import random

import bpy
from mathutils import Vector as V
from prod_stickman_dread import (
    POOL_SIDES, Limbs, at_second, foot, misty, pool_of_light, red_pair, seen_through, sole_print,
)  # fmt: skip
from prod_stickman_places import is_dark, sheet
from prod_stickman_stage import (
    Thing, ball, between, cone, cube, empty, linear, material, rod,
)  # fmt: skip

EYES = (0.0, -1.12)  # where camera: pov stands without near:
TURN = {"road": 0.0, "bench": math.pi / 2, "away": -math.pi / 2}
ROOF = (-2.5, 3.5, -2.25, 1.0)  # of the shelter: from x to x, from y to y
BUS = (-3.0, 5.6, 2.0, 4.2)  # the same of the bus that stands there
STEPS = (
    (2.0, 0.28),
    (2.36, 0.54),
    (2.72, 0.8),
)  # where each step of the bus begins, and how high it is
WAITS = (2.3, -1.66)  # the end of the bench


def canonical(place, x, y):
    """A spot of the built scene as the one who looks at the road would say it."""
    a = -TURN[place.get("view", "road")]
    dx, dy = x - EYES[0], y - EYES[1]
    return EYES[0] + dx * math.cos(a) - dy * math.sin(a), EYES[1] + dx * math.sin(a) + dy * math.cos(a)  # fmt: skip


def dry(place):
    """dry(x, y, more): no rain falls there, and no puddle as wide as more lies there."""
    boxes = [ROOF]
    if place.get("bus", "none") not in ("none", "coming", "leaves"):
        boxes.append(BUS)

    def under(x, y, more=0.0):
        x, y = canonical(place, x, y)
        return any(a - more < x < b + more and c - more < y < d + more for a, b, c, d in boxes)  # fmt: skip

    return under


def pool(name, x, y, z, wide, flat, strong, col):
    points, faces, clear = pool_of_light(x, y, z, wide, flat, strong)
    mats = [seen_through(f"{name}{k}", col, c, 0.5) for k, c in enumerate(clear)]
    o = sheet(name, points, faces, mats, [i // POOL_SIDES for i in range(len(faces))])
    o.visible_shadow = False
    return o


def road(place, rnd):
    """A wet road, and on both sides of it houses in which everybody sleeps."""
    dark = is_dark(place)
    tar, walk = material("tar", (0.07, 0.08, 0.1) if dark else (0.3, 0.3, 0.32), 0.4), material("pavement", (0.2, 0.2, 0.21) if dark else (0.5, 0.48, 0.44), 0.9)  # fmt: skip
    white, kerb = material("lane", (0.42, 0.42, 0.4), 0.9), material("kerb", (0.3, 0.3, 0.3), 0.9)  # fmt: skip
    cube((0, 5.0, -0.05), (240, 7.0, 0.1), tar)
    cube((0, -4.2, -0.05), (240, 11.4, 0.1), walk)
    cube((0, 11.0, -0.05), (240, 5.0, 0.1), walk)
    cube((0, 1.5, 0.02), (240, 0.16, 0.06), kerb)
    cube((0, 8.5, 0.02), (240, 0.16, 0.06), kerb)
    for k in range(-30, 31):
        cube((k * 3.6, 5.0, 0.002), (1.7, 0.12, 0.004), white)
    black = material("black", (0.012, 0.014, 0.022), 0.9)
    for side, y in ((1, 11.5), (-1, -6.0)):
        x = -70.0
        while x < 70:
            w, h = rnd.uniform(4.2, 6.5), rnd.uniform(3.6, 7.4)
            pale = min(0.6, abs(x) / 90)
            wall = material("sleeping_house", misty((0.075, 0.08, 0.105), place, pale), 0.95)  # fmt: skip
            cube((x + w / 2, y + side * 1.5, h / 2), (w - 0.06, 3.0, h), wall)
            cube((x + w / 2, y - side * 0.1, 1.25), (w * 0.74, 0.14, 2.3), material("shutter", misty((0.11, 0.12, 0.14), place, pale), 0.9))  # fmt: skip
            for k in range(2):
                if h > 5:
                    cube((x + w * (0.3 + 0.4 * k), y - side * 0.05, 4.1), (0.9, 0.14, 1.1), black)  # fmt: skip
            x += w
    wire = material("wire", (0.01, 0.01, 0.014), 0.8)
    for k in range(-5, 6):
        x = k * 13.0 + 7.0
        for y in (9.4, -3.6):
            between(rod(0.11, wire), V((x, y, 0)), V((x, y, 6.6)))
            cube((x, y, 6.1), (0.1, 1.5, 0.1), wire)
            for d in (-0.6, 0.6):
                between(rod(0.014, wire), V((x, y + d, 6.15)), V((x + 13, y + d, 6.15)))
    if dark:
        bulb = material("lit_street", (1.0, 0.72, 0.38), 0.4, 1.0)
        for x in (20.0, -19.0):  # two lamps, and the dark between them
            between(rod(0.06, wire), V((x, 9.2, 0)), V((x, 9.2, 5.0)))
            between(rod(0.05, wire), V((x, 9.2, 5.0)), V((x, 7.9, 5.2)))
            ball(1, bulb, (x, 7.9, 5.12)).scale = (0.25, 0.3, 0.09)
            pool("street_pool", x, 7.4, 0.012, 3.0, 0.5, 0.4, (1.0, 0.7, 0.36))


def timetable(place):
    """A post beside the bench; its board looks along the pavement, at who sits there."""
    steel = material("post", (0.34, 0.36, 0.4), 0.5)
    x, y = 1.9, -0.12
    between(rod(0.035, steel), V((x + 0.05, y, 0)), V((x + 0.05, y, 2.5)))
    cube((x + 0.03, y, 1.62), (0.03, 0.66, 0.92), steel, 0.01)
    ball(1, material("stop_disc", (0.16, 0.25, 0.5), 0.6, 0.25), (x + 0.03, y, 2.42)).scale = (0.02, 0.26, 0.26)  # fmt: skip
    if not place.get("sign_picture"):
        return
    a, b, face = 0.3, 0.42, x + 0.008
    points = [(face, y + a, 1.62 - b), (face, y - a, 1.62 - b), (face, y - a, 1.62 + b), (face, y + a, 1.62 + b)]  # fmt: skip
    m = material("pov_words_sign", (1, 1, 1), 0.8, 0.3)
    image = m.node_tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(place["sign_picture"])
    image.image.pack()
    shader, links = m.node_tree.nodes["Principled BSDF"], m.node_tree.links
    for slot in ("Base Color", "Emission Color"):
        links.new(image.outputs["Color"], shader.inputs[slot])
    o = sheet("timetable", points, [(0, 1, 2, 3)], [m], [0])
    uv = o.data.uv_layers.new()
    for k, at in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[k].uv = at


def shelter(place):
    """A tin roof, a wall behind, a bench and one cold tube."""
    dark = is_dark(place)
    x0, x1, y0, y1 = ROOF
    tin, steel = material("roof_tin", (0.13, 0.18, 0.21), 0.6), material("post", (0.27, 0.29, 0.33), 0.5)  # fmt: skip
    wall, plank = material("shelter_wall", (0.2, 0.25, 0.26), 0.9), material("bench", (0.34, 0.2, 0.12), 0.85)  # fmt: skip
    middle, wide = (x0 + x1) / 2, x1 - x0
    cube((middle, (y0 + y1) / 2, 0.001), (wide, y1 - y0, 0.012), material("dry_floor", (0.33, 0.32, 0.3), 0.95))  # fmt: skip
    cube((middle, (y0 + y1) / 2, 2.62), (wide + 0.2, y1 - y0 + 0.2, 0.07), tin, 0.01)
    for k in range(14):  # its waves
        cube((x0 + (k + 0.5) * wide / 14, (y0 + y1) / 2, 2.57), (0.07, y1 - y0, 0.05), steel)  # fmt: skip
    for x in (x0 + 0.1, x1 - 0.1):
        for y in (y0 + 0.06, y1 - 0.1):
            between(rod(0.04, steel), V((x, y, 0)), V((x, y, 2.6)))
    for k in range(6):
        cube((middle, y0 + 0.04, 0.3 + k * 0.33), (wide, 0.05, 0.3), wall, 0.008)
    for k in range(3):  # the bench
        cube((1.6, -1.86 + 0.15 * k, 0.45), (2.3, 0.13, 0.05), plank, 0.01)
    for x in (0.65, 1.6, 2.55):
        cube((x, -1.71, 0.22), (0.07, 0.36, 0.43), steel, 0.01)
    between(rod(0.035, material("lit_tube", (0.85, 0.95, 1.0), 0.3, 1.0 if dark else 0.2)), V((1.1, -0.9, 2.5)), V((2.3, -0.9, 2.5)))  # fmt: skip
    if dark:
        pool("tube_pool", 1.6, -0.9, 0.012, 1.9, 0.62, 0.35, (0.7, 0.85, 0.95))


def puddle():
    """Only under her: the water runs off her, everything else beneath the roof is dry."""
    x, y, n = WAITS[0], WAITS[1] + 0.3, 48
    for name, col, size, z in (("her_puddle_edge", (0.42, 0.6, 0.68), 1.06, 0.009), ("her_puddle", (0.13, 0.22, 0.3), 1.0, 0.0125)):  # fmt: skip
        points = []
        for k in range(n):
            a = k * math.tau / n
            r = (1 + 0.13 * math.sin(3 * a + 0.6) + 0.09 * math.sin(5 * a)) * size
            points.append((x + 0.6 * r * math.cos(a), y + 0.52 * r * math.sin(a), z))
        sheet(name, points, [tuple(range(n))], [material(name, col, 0.1)], [0])
    shine = material("ink_shine", (0.62, 0.78, 0.86), 0.1)
    for dx, dy, a in ((-0.33, 0.1, 0.13), (-0.26, 0.19, 0.07), (0.3, -0.12, 0.1)):
        cone(1, 1, 0.002, (x + dx, y + dy, 0.015), shine).scale = (a * 0.35, a, 1)


def drops(place):
    """They fall from her hair and her hem, one after another."""
    m, fps, frames = material("her_drop", (0.6, 0.78, 0.9), 0.1, 0.5), place["fps"], place["frames"]  # fmt: skip
    for k, (dx, dy, high, every) in enumerate(((-0.14, 0.2, 0.72, 0.9), (0.1, 0.34, 0.4, 0.7), (-0.05, 0.42, 0.42, 1.1), (0.17, 0.05, 0.72, 1.3))):  # fmt: skip
        o = ball(1, m, (WAITS[0] + dx, WAITS[1] + dy, high))
        o.scale = (0.009, 0.009, 0.022)
        for i in range(frames):
            t = (i / fps + 0.31 * k) % every
            o.location.z = max(0.015, high - 4.9 * t * t)
            o.keyframe_insert("location", frame=i + 1)


class Woman:
    """Long wet hair, a pale dress. Her feet are at 0, she looks along -y. lit: light falls on her, else she is hardly
    more than a shape; wide: her eyes are torn open."""

    def __init__(self, lit, sits=False, wide=False):
        tone = "lit" if lit else "dim"
        skin = material(f"woman_skin_{tone}", (0.78, 0.8, 0.76) if lit else (0.19, 0.23, 0.3), 0.7, 0.55 if lit else 0.0)  # fmt: skip
        dress = material(f"woman_dress_{tone}", (0.56, 0.62, 0.66) if lit else (0.085, 0.11, 0.165), 0.9, 0.4 if lit else 0.0)  # fmt: skip
        hair = material(f"woman_hair_{tone}", (0.018, 0.018, 0.028), 0.3)
        before = set(bpy.data.objects)
        self.top, self.arm = empty("woman"), None
        drop = 0.2 if sits else 0.0
        head = V((0, 0, 1.42 - drop))
        ball(1, skin, head).scale = (0.15, 0.155, 0.185)
        between(rod(0.045, skin), V((0, 0, 1.12 - drop)), head)
        if sits:
            cone(0.17, 0.12, 0.5, (0, 0.02, 0.73), dress)
            ball(1, dress, (0, -0.2, 0.51)).scale = (0.2, 0.28, 0.1)
            cone(0.2, 0.17, 0.2, (0, -0.39, 0.4), dress)
            for s in (-1, 1):
                between(rod(0.036, skin), V((s * 0.075, -0.4, 0.34)), V((s * 0.07, -0.4, 0.05)))  # fmt: skip
                ball(1, skin, (s * 0.07, -0.45, 0.03)).scale = (0.042, 0.095, 0.03)
                between(rod(0.032, skin), V((s * 0.15, 0, 0.94)), V((s * 0.18, -0.08, 0.68)))  # fmt: skip
                between(rod(0.028, skin), V((s * 0.18, -0.08, 0.68)), V((s * 0.06, -0.32, 0.61)))  # fmt: skip
                ball(0.036, skin, (s * 0.055, -0.34, 0.61))
        else:
            cone(0.25, 0.12, 0.78, (0, 0.01, 0.77), dress)
            for s in (-1, 1):
                between(rod(0.036, skin), V((s * 0.085, 0, 0.42)), V((s * 0.085, 0, 0.05)))  # fmt: skip
                ball(1, skin, (s * 0.085, -0.05, 0.03)).scale = (0.042, 0.095, 0.03)
            between(rod(0.032, skin), V((0.14, 0, 1.12)), V((0.2, 0, 0.64)))
            ball(0.036, skin, (0.2, 0, 0.62))
        ball(1, dress, (0, 0.01, 1.12 - drop)).scale = (0.155, 0.095, 0.07)
        cap = ball(1, hair, head + V((0, 0.035, 0.03)))
        cap.scale = (0.172, 0.165, 0.188)
        strands = Limbs()
        rnd = random.Random(8)
        for k in range(30):  # it hangs on all sides but before her face
            a = math.radians(-118 + 236 * k / 29)  # 0: behind
            side, back = math.sin(a), math.cos(a)
            low = 0.72 + rnd.uniform(-0.06, 0.06) - drop * 0.6
            r = 0.165
            way = [V((r * side * f, 0.02 + r * back * f, z)) for f, z in ((0.55, 1.58 - drop), (1.02, 1.46 - drop), (1.06, 1.3 - drop), (1.02, 1.1 - drop), (1.0, low))]  # fmt: skip
            strands.add(way, [0.022, 0.026, 0.026, 0.022, 0.006])
        strands.made("woman_hair", hair)
        self.face(head, lit, wide)
        self.parts = [o for o in set(bpy.data.objects) - before if o is not self.top]
        if not sits:
            self.reach(skin)
        for o in self.parts:
            if o.parent is None:
                o.parent = self.top

    def face(self, head, lit, wide):
        ink, white = material("ink_woman", (0.01, 0.01, 0.015), 0.5), material("glint_woman", (0.95, 0.95, 0.9), 0.4, 0.9)  # fmt: skip
        self.mouth = None
        if not lit:
            return
        big = 0.033 if wide else 0.025
        socket = material("woman_socket", (0.62, 0.64, 0.66), 0.9, 0.45)
        for s in (-1, 1):
            turn = s * 0.38
            at = head + V((0.156 * math.sin(turn), -0.158 * math.cos(turn), 0.012))
            hollow = ball(1, socket, at + V((0, 0.007, -0.008)))  # she has not slept
            hollow.scale, hollow.rotation_euler.z = (0.043, 0.011, 0.045), turn
            o = ball(1, white, at)
            o.scale, o.rotation_euler.z = (big, 0.012, big * (1.25 if wide else 0.75)), turn  # fmt: skip
            rim = ball(1, ink, at + V((0, 0.003, 0)))
            rim.scale, rim.rotation_euler.z = (big + 0.0035, 0.011, big * (1.25 if wide else 0.75) + 0.0035), turn  # fmt: skip
            dot = ball(1, ink, at + V((0.008 * math.sin(turn), -0.009, 0)))
            dot.scale, dot.rotation_euler.z = (0.011 if wide else 0.015, 0.007, 0.011 if wide else 0.015), turn  # fmt: skip
            a, b = (head + V((x * s, -0.148, z)) for x, z in ((0.03, 0.105 if wide else 0.062), (0.095, 0.08 if wide else 0.06)))  # fmt: skip
            between(rod(0.0035, ink), a, b)
        self.mouth = ball(1, ink, head + V((0, -0.153, -0.083)))
        self.mouth.scale = (0.024, 0.008, 0.008)

    def reach(self, skin):
        """Her right arm, on a hinge in the shoulder."""
        self.arm = empty("woman_arm")
        self.arm.parent, self.arm.location = self.top, (-0.14, 0, 1.12)
        for o, a, b in ((rod(0.032, skin), (0, 0, 0), (-0.02, 0.0, -0.28)), (rod(0.028, skin), (-0.02, 0.0, -0.28), (0.0, -0.05, -0.52))):  # fmt: skip
            between(o, V(a), V(b))
            o.parent = self.arm
            self.parts.append(o)
        palm = ball(1, skin, (0.0, -0.055, -0.55))
        palm.scale = (0.036, 0.022, 0.042)
        palm.parent = self.arm
        self.parts.append(palm)
        for k in range(4):
            o = rod(0.0095, skin)
            x = (k - 1.5) * 0.019
            between(o, V((x, -0.055, -0.58)), V((x * 1.5, -0.075, -0.665)))
            o.parent = self.arm
            self.parts.append(o)

    def hold_out(self, hand, fps):
        """hand: True: the arm is held out, a number: from that second on it sinks; None: it hangs."""
        # a little to the side: an arm that points at the eyes cannot be seen
        out, down, aside = -1.12, -0.1, 0.62
        if not isinstance(hand, float | int) or isinstance(hand, bool):
            self.arm.rotation_euler = (
                out if hand else down,
                aside if hand else 0.06,
                0,
            )
            return
        for k in range(13):
            share = k / 12
            k2 = share * share * (3 - 2 * share)
            self.arm.rotation_euler = (out + (down - out) * k2, aside + (0.06 - aside) * k2, 0)  # fmt: skip
            self.arm.keyframe_insert("rotation_euler", frame=1 + (hand + 1.3 * share) * fps)  # fmt: skip

    def speak(self, until, frames, fps):
        if not self.mouth:
            return
        for i in range(frames):
            t = i / fps
            k = abs(math.sin(t * 9.5)) * (0.6 + 0.4 * math.sin(t * 3.1)) if 0.1 < t < until else 0.0  # fmt: skip
            self.mouth.scale.z = 0.008 + 0.021 * k
            self.mouth.keyframe_insert("scale", frame=i + 1)


class Night:
    """The last bus. It is built where it stands with its door before the shelter; self.top moves all of it."""

    def __init__(self, place):
        before = set(bpy.data.objects)
        self.place, self.top, self.leaves = place, empty("night_bus"), []
        self.coat, self.cream = material("bus_coat", (0.34, 0.055, 0.045), 0.5), material("bus_cream", (0.5, 0.46, 0.36), 0.5)  # fmt: skip
        self.black = material("bus_black", (0.012, 0.013, 0.02), 0.6)
        self.body()
        self.inside()
        self.ends()
        self.door()
        if place["bus"] in ("coming", "stops"):  # its lamps on the wet road
            pool("lamps_pool", BUS[0] - 3.4, 3.1, 0.016, 3.6, 0.4, 0.5, (1.0, 0.94, 0.72))  # fmt: skip
        for o in set(bpy.data.objects) - before - {self.top}:
            if o.parent is None:
                o.parent = self.top

    def body(self):
        x0, x1, y0, y1 = BUS
        near, far = y0 + 0.03, y1 - 0.03
        for a, b in ((x0, -0.6), (0.6, x1)):  # beside the door
            cube(((a + b) / 2, near, 0.86), (b - a, 0.06, 1.16), self.coat, 0.01)
            cube(((a + b) / 2, near - 0.035, 1.24), (b - a, 0.02, 0.12), self.cream)
        cube(((x0 + x1) / 2, near, 2.84), (x1 - x0, 0.06, 0.48), self.cream, 0.01)
        cube(((x0 + x1) / 2, far, 0.86), (x1 - x0, 0.06, 1.16), self.coat)
        cube(((x0 + x1) / 2, (y0 + y1) / 2, 3.1), (x1 - x0, y1 - y0, 0.08), self.cream, 0.02)  # fmt: skip
        for x in (x0 + 0.05, -0.63, 0.63, 1.85, 3.07, 4.3, x1 - 0.05):
            cube((x, near, 2.0), (0.1, 0.07, 1.3), self.coat, 0.01)
        tyre, hub = material("bus_tyre", (0.01, 0.01, 0.012), 0.9), material("bus_hub", (0.3, 0.31, 0.34), 0.5)  # fmt: skip
        for x in (-1.9, 4.1):
            for y in (y0 + 0.02, y1 - 0.02):
                for r, m, wide in ((0.46, tyre, 0.24), (0.2, hub, 0.27)):
                    cone(r, r, wide, (x, y, 0.46), m).rotation_euler.x = math.pi / 2

    def inside(self):
        """Lamps that hum over empty seats; nobody at the wheel."""
        x0, x1, y0, y1 = BUS
        glow = material("lit_cabin", (0.5, 0.47, 0.27), 0.8, 0.85)
        lower, floor = material("lit_cabin_low", (0.3, 0.3, 0.19), 0.9, 0.8), material("lit_floor", (0.24, 0.22, 0.16), 0.9, 0.7)  # fmt: skip
        seat, steel = material("lit_seat", (0.17, 0.05, 0.05), 0.8, 0.7), material("lit_steel", (0.62, 0.6, 0.45), 0.4, 0.8)  # fmt: skip
        middle, wide = (x0 + x1) / 2, x1 - x0 - 0.14
        cube((middle, y1 - 0.1, 2.3), (wide, 0.03, 1.5), glow)
        cube((middle, y1 - 0.12, 1.15), (wide, 0.03, 0.8), lower)
        cube((middle, (y0 + y1) / 2, 3.02), (wide, y1 - y0 - 0.12, 0.03), glow)
        cube((middle, 3.45, 0.76), (wide, 1.46, 0.08), floor)
        for x in (x0 + 0.1, x1 - 0.1):
            cube((x, (y0 + y1) / 2, 1.9), (0.04, y1 - y0 - 0.14, 2.3), lower)
        night = material("cabin_window", (0.03, 0.045, 0.08), 0.3)
        for k in range(7):
            cube((-2.85 + k * 1.25, y1 - 0.13, 2.1), (0.95, 0.03, 0.85), night)
        cube((middle, 3.2, 2.98), (wide * 0.9, 0.12, 0.04), material("lit_lamp", (1.0, 0.97, 0.72), 0.3, 1.0))  # fmt: skip
        for x in (1.25, 2.3, 3.35, 4.4):
            for y in (2.55, 3.7):
                cube((x, y, 1.2), (0.46, 0.62, 0.1), seat, 0.02)
                cube((x + 0.24, y, 1.56), (0.09, 0.62, 0.72), seat, 0.02)
        for x in (-0.7, 0.75):
            between(rod(0.022, steel), V((x, 2.76, 0.8)), V((x, 2.76, 3.0)))
        # the place of the driver
        cube((-1.85, 3.3, 1.4), (0.5, 0.56, 0.12), seat, 0.02)
        cube((-1.6, 3.3, 1.85), (0.12, 0.56, 0.86), seat, 0.03)
        cube((-1.6, 3.3, 2.36), (0.1, 0.3, 0.18), seat, 0.03)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.25, minor_radius=0.024, location=(-2.3, 3.3, 1.8), rotation=(0, 0.95, 0))  # fmt: skip
        bpy.context.object.data.materials.append(self.black)
        between(rod(0.03, self.black), V((-2.3, 3.3, 1.8)), V((-2.75, 3.3, 1.25)))
        cube((-2.78, 3.1, 1.25), (0.2, 1.9, 0.5), self.black, 0.03)
        tread, edge = material("lit_tread", (0.42, 0.42, 0.37), 0.8, 0.75), material("lit_edge", (0.68, 0.55, 0.16), 0.8, 0.8)  # fmt: skip
        riser = material("lit_riser", (0.2, 0.2, 0.17), 0.8, 0.6)
        for (y, z), deep in zip(STEPS, (0.36, 0.36, 0.5)):
            cube((0, y + deep / 2, z - 0.02), (1.14, deep, 0.04), tread)
            cube((0, y + 0.02, z + 0.002), (1.14, 0.045, 0.006), edge)
            cube((0, y + 0.01, z - 0.15), (1.14, 0.02, 0.24), riser)
        for x in (-0.58, 0.58):
            cube((x, 2.4, 0.95), (0.03, 0.72, 1.5), lower)

    def ends(self):
        x0, x1, y0, y1 = BUS
        middle, wide = (y0 + y1) / 2, y1 - y0
        for x, out in ((x0, -1), (x1, 1)):
            cube((x, middle, 0.86), (0.08, wide, 1.16), self.coat, 0.02)
            cube((x, middle, 2.84), (0.08, wide, 0.48), self.cream, 0.02)
            for y in (y0 + 0.06, y1 - 0.06):
                cube((x, y, 2.0), (0.09, 0.12, 1.3), self.coat, 0.01)
            cube((x + out * 0.05, middle, 0.42), (0.1, wide, 0.16), self.black, 0.02)
        pane = material("lit_pane", (0.42, 0.4, 0.24), 0.5, 0.75)
        cube((x1, middle, 2.0), (0.03, wide - 0.2, 1.2), pane)
        cube((x0, middle, 2.02), (0.03, wide - 0.2, 1.16), material("windscreen", (0.1, 0.12, 0.13), 0.3, 0.3))  # fmt: skip
        cube((x0 - 0.05, middle, 2.86), (0.03, 1.2, 0.26), material("lit_board", (0.75, 0.42, 0.08), 0.5, 0.8))  # fmt: skip
        for y in (y0 + 0.36, y1 - 0.36):
            self.lamp("head", x0 - 0.06, y, 0.86, 0.17, (1.0, 0.95, 0.76), 0.62, -1)
            self.lamp("tail", x1 + 0.06, y, 0.98, 0.12, (1.0, 0.06, 0.03), 0.52, 1)

    def lamp(self, name, x, y, z, r, col, halo, out):
        ball(1, material(f"glow_{name}", col, 0.3, 1.0), (x, y, z)).scale = (0.03, r, r)
        for k, (more, clear) in enumerate(((1.0, 0.13), (0.68, 0.18), (0.42, 0.28))):
            o = ball(1, seen_through(f"glow_{name}_ring{k}", col, clear, 1.0), (x + out * (0.08 + 0.02 * k), y, z))  # fmt: skip
            o.scale = (0.004, halo * more, halo * more)

    def door(self):
        pane, rubber = material("door_pane", (0.05, 0.07, 0.1), 0.3), material("door_rubber", (0.02, 0.02, 0.025), 0.9)  # fmt: skip
        for side in (-1, 1):
            parts = [
                cube((0, 0, 1.4), (0.58, 0.04, 2.36), self.coat, 0.01), cube((0, -0.025, 1.75), (0.42, 0.01, 1.3), pane, 0.01),
                cube((0, -0.025, 0.66), (0.42, 0.01, 0.56), self.cream, 0.01), cube((-side * 0.285, -0.022, 1.4), (0.03, 0.03, 2.36), rubber),
            ]  # fmt: skip
            self.leaves.append((side, Thing("bus_door", parts)))

    def open(self, k, frame=None):
        """k: 0 shut, 1 wide open: the leaves slide along the side of the bus."""
        for side, leaf in self.leaves:
            leaf.top.location = (side * (0.292 + 0.575 * k), BUS[2] - 0.045, 0.0)
            if frame is not None:
                leaf.top.keyframe_insert("location", frame=frame)

    def go(self):
        """What bus: says: where it is in each frame, and how far its door is open."""
        how, fps, frames = self.place["bus"], self.place["fps"], self.place["frames"]
        end = max(frames / fps, 0.1)

        def soft(k):
            k = min(1.0, max(0.0, k))
            return k * k * (3 - 2 * k)

        if how == "open":
            return self.open(1.0)
        for i in range(frames):
            t, wide = i / fps, 0.0
            if how == "coming":
                x = 34 - 28.5 * (t / end) ** 0.8
            elif how == "stops":
                left = max(0.0, 1 - t / 1.5)
                x, wide = 4.6 * left * left, soft((t - 1.65) / 0.6)
            elif how == "leaves":
                x = -7.5 - 27 * (t / end) ** 1.5
            else:  # the second at which its door is shut
                x, wide = 0.0, 1 - soft((t - how + 0.55) / 0.55)
            self.top.location.x = x
            self.top.keyframe_insert("location", frame=i + 1)
            self.open(wide, i + 1)
        return None


def prints(rnd):
    """Muddy soles with a star in the heel: one on each step, and they only go up."""
    mud, gap = material("mud", (0.17, 0.08, 0.03), 0.95), material("mud_gap", (0.44, 0.43, 0.36), 0.95, 0.5)  # fmt: skip
    for (y, z), x in zip(STEPS, (-0.28, -0.08, -0.3)):
        before = set(bpy.data.objects)
        sole_print(x, y + 0.2, 0.06 * (-1 if x < -0.2 else 1), mud, gap, rnd, 0.98)
        for o in set(bpy.data.objects) - before:  # sole_print() lies on a slab
            o.location.z += z - 0.03


def feet(place):
    """The feet of who looks, in red shoes that are too small: he walks on their heels. step: from that second the right
    one goes to the road by itself, and is pulled back."""
    skin, cloth = material("bare_skin", linear(place["skin"]), 0.6), material("trousers", (0.045, 0.055, 0.09), 0.9)  # fmt: skip
    y, fps = -0.62, place["fps"]
    for side in (-1, 1):
        before = set(bpy.data.objects)
        red_pair(0.0, y, 0.0, only=side)
        foot(side * 0.085, y, skin, cloth, "crushed")
        leg = Thing("leg", [o for o in set(bpy.data.objects) - before])
        leg.show(True, (side * 0.03, 0, -0.045))
        t0 = place.get("step")
        if side < 0 or t0 is None:
            continue
        for dt, far, up in ((0, 0, 0), (0.22, 0.16, 0.08), (0.45, 0.36, 0.0), (1.15, 0.4, 0.0), (1.3, 0.3, 0.05), (1.5, -0.04, 0.0)):  # fmt: skip
            leg.top.location = (side * 0.03, far, up - 0.045)
            leg.top.keyframe_insert("location", frame=1 + (t0 + dt) * fps)


def her(place):
    """The woman: on the bench, or on the steps of the bus, in its shadow until its light falls on her."""
    where, fps, frames = place["woman"], place["fps"], place["frames"]
    if where == "gone":
        puddle()
        return
    if where == "bench":
        one = Woman(True, sits=True)
        one.top.location, one.top.rotation_euler.z = (*WAITS, 0), math.pi
        one.speak(place.get("says", 0), frames, fps)
        puddle()
        drops(place)
        return
    lit = place.get("lit")
    shown = [(False, None)] if lit is None else [(True, None)] if lit is True else [(False, lit), (True, lit)]  # fmt: skip
    for light, t in shown:
        one = Woman(light, wide=light)
        y, z = STEPS[1]
        one.top.location = (0.24, y + 0.19, z)
        one.top.scale = (1.06,) * 3
        one.hold_out(place.get("hand"), fps)
        one.speak(place.get("says", 0), frames, fps)
        if t is not None:
            for o in one.parts:
                at_second(o, place, t, light)


def bus_stop(place, rnd):
    before = set(bpy.data.objects)
    road(place, rnd)
    shelter(place)
    timetable(place)
    if place.get("bus", "none") != "none":
        Night(place).go()
        if place.get("prints"):
            top = next(o for o in bpy.data.objects if o.name.startswith("night_bus"))
            mine = set(bpy.data.objects)
            prints(rnd)
            for o in set(bpy.data.objects) - mine:
                o.parent = top
        lit = place.get("lit")
        if lit is not None:  # the light out of its door comes to the shelter
            o = pool("bus_pool", 0, 0.5, 0.014, 1.0, 1.6, 0.62, (1.0, 0.9, 0.55))
            if lit is not True:
                at_second(o, place, lit, True)
    if place.get("woman", "none") != "none":
        her(place)
    root = empty("stop")
    for o in set(bpy.data.objects) - before - {root}:
        if o.parent is None:
            o.parent = root
    a = TURN[place.get("view", "road")]
    x, y = EYES
    root.rotation_euler.z = a
    root.location = (x - x * math.cos(a) + y * math.sin(a), y - x * math.sin(a) - y * math.cos(a), 0)  # fmt: skip
    if place.get("feet"):  # they turn with the eyes
        feet(place)


PLACES = {"bus_stop": bus_stop}
