"""Places to be afraid in, for prod ai stickman: a wood at night, the yard of a house that nobody lives in, and a
room inside it (a part of prod_stickman_blend.py, which runs inside Blender). No blood and nothing written.

What stands far away is paler and bluer: that is the mist. All trees of one row are one mesh."""

import itertools
import math

import bpy
from mathutils import Vector as V
from prod_stickman_places import hall, hills, is_dark, sheet
from prod_stickman_stage import (
    Thing, ball, between, cone, cube, linear, material, put, rod, shape,
)  # fmt: skip

PALE = {"night": (0.2, 0.27, 0.42), "dusk": (0.5, 0.3, 0.34), "day": (0.6, 0.66, 0.7)}  # what the mist looks like  # fmt: skip


def misty(col, place, k):
    """A colour k (0 to 1) of the way into the mist."""
    return tuple(a + (b - a) * k for a, b in zip(col, PALE[place["time"]]))


class Limbs:
    """Bent, tapering branches, all in one mesh."""

    def __init__(self):
        self.points, self.faces = [], []

    def add(self, spots, thick, sides=6):
        """spots: the way of a branch; thick: how thick it is at each of them."""
        last = None
        for k, (p, r) in enumerate(zip(spots, thick)):
            way = (spots[min(k + 1, len(spots) - 1)] - spots[max(k - 1, 0)]).normalized()  # fmt: skip
            a = way.cross(V((0, 1, 0)))
            a = a.normalized() if a.length > 0.05 else V((1, 0, 0))
            b = way.cross(a)
            n = len(self.points)
            for j in range(sides):
                t = j * math.tau / sides
                self.points.append(tuple(p + (a * math.cos(t) + b * math.sin(t)) * r))
            if last is not None:
                for j in range(sides):
                    i = (j + 1) % sides
                    self.faces.append((last + j, last + i, n + i, n + j))
            last = n

    def branch(self, at, way, long, r, rnd, more):
        """One that bends on its way and has others of its kind."""
        spots, thick = [at], [r]
        steps = 5
        for k in range(steps):
            way = (way + V((rnd.uniform(-0.42, 0.42), rnd.uniform(-0.25, 0.25), rnd.uniform(-0.2, 0.26)))).normalized()  # fmt: skip
            at = at + way * long / steps
            spots.append(at)
            thick.append(r * (1 - 0.86 * (k + 1) / steps))
            if more and k:
                side = rnd.choice((-1, 1))
                out = (way * 0.55 + V((side * rnd.uniform(0.6, 1.0), rnd.uniform(-0.4, 0.4), rnd.uniform(0.0, 0.5)))).normalized()  # fmt: skip
                self.branch(at, out, long * rnd.uniform(0.42, 0.62), thick[-1] * 0.72, rnd, more - 1)  # fmt: skip
        self.add(spots, thick)

    def tree(self, x, y, tall, rnd, more=2):
        """A bare one: roots, a bent trunk, branches like fingers."""
        r = 0.055 * tall
        at, way = V((x, y, -0.1)), V((rnd.uniform(-0.12, 0.12), 0, 1))
        for k in range(5):  # roots
            t = k * math.tau / 5 + rnd.uniform(-0.3, 0.3)
            d = V((math.cos(t), math.sin(t), 0))
            self.add([at + V((0, 0, 0.45 * r / 0.2)), at + d * r * 1.7 + V((0, 0, 0.16)), at + d * r * 3.4], [r * 0.7, r * 0.42, 0.01])  # fmt: skip
        spots, thick = [at], [r * 1.25]
        steps = 7
        for k in range(steps):
            way = (way + V((rnd.uniform(-0.24, 0.24), rnd.uniform(-0.1, 0.1), 0.25))).normalized()  # fmt: skip
            at = at + way * tall * 0.62 / steps
            spots.append(at)
            thick.append(r * (1 - 0.62 * (k + 1) / steps))
            if k >= 3:
                side = 1 if k % 2 else -1
                out = V((side * rnd.uniform(0.7, 1.0), rnd.uniform(-0.3, 0.3), rnd.uniform(0.15, 0.7))).normalized()  # fmt: skip
                self.branch(at, out, tall * rnd.uniform(0.28, 0.42), thick[-1] * 0.62, rnd, more)  # fmt: skip
        self.add(spots, thick, 8)
        for side in (-1, 1):
            self.branch(at, V((side * 0.5, 0, 0.9)).normalized(), tall * 0.34, thick[-1] * 0.8, rnd, more)  # fmt: skip

    def made(self, name, m):
        return sheet(name, self.points, self.faces, [m], [0] * len(self.faces))


def moon(place, x, y, z, r):
    """A full one, with a ring of light round it."""
    if place["time"] == "day":
        return
    col = (0.95, 0.93, 0.8) if place["time"] == "night" else (1.0, 0.74, 0.5)
    for k, (size, clear) in enumerate(((1.75, 0.07), (1.4, 0.1), (1.16, 0.16))):
        o = ball(1, seen_through(f"moon_ring{k}", col, clear, 1.0), (x, y + 1 + k, z))
        o.scale = (r * size, 0.05, r * size)
    ball(1, material("moon", col, 0.9, 1.0), (x, y, z)).scale = (r, 0.05, r)
    spot = material("moon_spot", tuple(0.86 * v for v in col), 0.9, 1.0)
    for dx, dz, s in ((-0.32, 0.25, 0.22), (0.24, -0.1, 0.3), (-0.12, -0.45, 0.16), (0.42, 0.42, 0.12)):  # fmt: skip
        ball(1, spot, (x + dx * r, y - 0.3, z + dz * r)).scale = (s * r, 0.05, s * r)


def seen_through(name, col, clear, glow=0.0):
    m = material(name, col, 0.9, glow)
    m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = clear
    return m


def mist(place, rnd, rows):
    """Flat banks of it. rows: [(how far back, how high, how clear)]."""
    for k, (y, high, clear) in enumerate(rows):
        m = seen_through(f"mist{k}", PALE[place["time"]], clear, 0.55)
        for i in range(-7, 8):
            x = i * (3.4 + 0.28 * y) + rnd.uniform(-1, 1)
            o = ball(1, m, (x, y, high * 0.25))
            o.scale = ((3.2 + 0.3 * y) * rnd.uniform(0.8, 1.2), 0.04, high * rnd.uniform(0.7, 1.15))  # fmt: skip
            o.visible_shadow = False


def eyes(place, spots):
    """Two and two, between the trees; only when it is dark."""
    if not is_dark(place):
        return
    lit = material("glow_watching", (1.0, 0.82, 0.3), 0.4, 1.4)
    for x, y, z, s in spots:
        for side in (-1, 1):
            o = ball(1, lit, (x + side * 0.1 * s, y, z))
            o.scale = (0.045 * s, 0.02, 0.03 * s)
            o.rotation_euler = (0, side * 0.35, 0)


def tufts(rnd, m, y0, y1, n, wide=40, tall=0.4):
    """Dry grass, blade by blade, in one mesh."""
    points, faces = [], []
    for _ in range(n):
        x, y = rnd.uniform(-wide, wide), rnd.uniform(y0, y1)
        for _k in range(6):
            a, h = rnd.uniform(-0.35, 0.35), tall * rnd.uniform(0.5, 1.1)
            x1 = x + rnd.uniform(-0.12, 0.12)
            i = len(points)
            points += [(x1 - 0.018, y, 0), (x1 + 0.018, y, 0), (x1 + a * h, y - 0.02, h)]  # fmt: skip
            faces.append((i, i + 1, i + 2))
    sheet("tufts", points, faces, [m], [0] * len(faces))


def forest(place, rnd):
    """A path between bare trees that reach for it, mist, and the moon behind them."""
    dark = is_dark(place)
    soil, way = material("soil", (0.05, 0.06, 0.045), 0.95), material("path", (0.13, 0.11, 0.1), 0.95)  # fmt: skip
    cube((0, 30, -0.06), (300, 190, 0.1), soil)
    cube((0, 0.3, -0.05), (300, 3.0, 0.1), way)
    stones = material("stones", (0.17, 0.18, 0.2), 0.9)
    for _ in range(90):
        o = ball(1, stones, (rnd.uniform(-38, 38), rnd.choice((-1.35, 2.0)) + rnd.uniform(-0.2, 0.2), 0.02))  # fmt: skip
        o.scale = (rnd.uniform(0.06, 0.2), 0.12, rnd.uniform(0.04, 0.11))
    bark = (0.022, 0.018, 0.024)
    rows = (  # how far back, metres between two, how tall, how far in the mist, branches on branches
        (3.5, 4.6, 5.6, 0.0, 2), (7.5, 3.9, 7.4, 0.2, 2), (13, 4.4, 10.0, 0.42, 1), (22, 5.2, 14.0, 0.62, 1), (36, 6.4, 19.0, 0.8, 1),
    )  # fmt: skip
    for k, (y, apart, tall, pale, more) in enumerate(rows):
        limbs = Limbs()
        n = int((26 + 0.8 * y) / apart)
        for i in range(-n, n + 1):
            x = (i + 0.5 * (k % 2)) * apart + rnd.uniform(-0.9, 0.9)
            if k == 0 and abs(x) < 1.7:  # nobody stands in front of a trunk
                x += math.copysign(1.5, x)
            limbs.tree(x, y + rnd.uniform(-0.6, 0.9), tall * rnd.uniform(0.8, 1.15), rnd, more)  # fmt: skip
            if (
                k == 0
            ):  # each by itself: a camera behind them takes away the one it looks through
                limbs.made("tree", material("bark0", misty(bark, place, pale), 0.95))
                limbs = Limbs()
        if limbs.faces:
            limbs.made(f"trees{k}", material(f"bark{k}", misty(bark, place, pale), 0.95))  # fmt: skip
    tufts(rnd, material("straw", (0.09, 0.1, 0.07), 0.95), 2.3, 6.5, 260)
    tufts(rnd, material("straw_near", (0.05, 0.055, 0.045), 0.95), -2.6, -1.7, 90)
    mist(place, rnd, ((5.6, 0.8, 0.12), (10.5, 1.5, 0.16), (17, 2.6, 0.2), (29, 4.4, 0.24)))  # fmt: skip
    moon(place, 3.4, 90, 27, 6.2)
    eyes(place, ((-2.9, 6.6, 1.15, 1.0), (3.6, 8.9, 2.5, 1.2), (-11, 6.8, 0.7, 0.9), (12.4, 6.7, 1.5, 1.0), (-5.2, 12.2, 3.5, 1.4), (21, 7, 1, 1)))  # fmt: skip
    hills(120, misty((0.03, 0.05, 0.08), place, 0.75) if dark else (0.4, 0.46, 0.46), rnd, 14)  # fmt: skip


def at_second(o, place, t, shown):
    """It is there from that second on (shown), or only until then."""
    frame = 1 + round(t * place["fps"])
    if frame <= 1:
        o.hide_render = not shown
        return
    o.hide_render = shown
    o.keyframe_insert("hide_render", frame=1)
    o.hide_render = not shown
    o.keyframe_insert("hide_render", frame=frame)


def rules(at, flat, place, key):
    """The sheet of rules, on the door or flat on a table. place[key]: true, or a second of the shot."""
    x, y, z = at
    page, red = material("rules_page", (0.72, 0.72, 0.68), 0.9, 0.06), material("rules_head", (0.12, 0.012, 0.015), 0.9)  # fmt: skip
    ink = material("rules_ink", (0.05, 0.05, 0.07), 0.9)
    parts = []

    def bit(dx, up, w, h, m, k):  # k: how many layers it lies above the page
        if flat:
            parts.append(cube((x + dx, y + up, z + 0.004 * k), (w, h, 0.004), m))
        else:
            parts.append(cube((x + dx, y - 0.004 * k, z + up), (w, 0.004, h), m))

    bit(0, 0, 0.36, 0.5, page, 0)
    bit(0, 0.215, 0.36, 0.07, red, 1)
    for k in range(7):
        bit(-0.02 * (k % 3), 0.13 - 0.05 * k, 0.28 - 0.04 * (k % 3), 0.016, ink, 1)
    if place[key] is not True:
        for o in parts:
            at_second(o, place, place[key], key == "table")
    return parts


def boards(x, y, z, w, h, m, rnd, n=3):
    """Nailed over an opening, none of them level."""
    for k in range(n):
        o = cube((x + rnd.uniform(-0.04, 0.04), y - 0.02 * k, z + h * ((k + 0.5) / n - 0.5) * 0.8), (w * 1.22, 0.05, 0.17), m, 0.01)  # fmt: skip
        o.rotation_euler.y = rnd.uniform(-0.3, 0.3)


def web(x, y, z, r, side, m):
    """A cobweb in a corner: its threads go down and to the side (1: right, -1: left)."""
    corner, ends = V((x, y, z)), []
    for k in range(5):
        a = math.pi / 2 * k / 4
        ends.append(V((side * math.cos(a), 0, -math.sin(a))) * r * (1 - 0.14 * (k % 2)))
        between(rod(0.006, m), corner, corner + ends[-1])
    for share in (0.35, 0.6, 0.85):
        for a, b in itertools.pairwise(ends):
            mid = (a + b) * share * 0.46  # each thread hangs a little to the corner
            between(rod(0.005, m), corner + a * share, corner + mid)
            between(rod(0.005, m), corner + mid, corner + b * share)


def ruin_yard(place, rnd):
    """In front of a house that nobody lives in: boards over the windows, a light in one of them."""
    dark = is_dark(place)
    cube((0, 30, -0.06), (300, 190, 0.1), material("soil", (0.07, 0.075, 0.055) if dark else (0.2, 0.25, 0.1), 0.95))  # fmt: skip
    cube(
        (0, 0.2, -0.05),
        (300, 3.0, 0.1),
        material("path", (0.15, 0.13, 0.12) if dark else (0.42, 0.33, 0.23), 0.95),
    )
    slab = material("slab", (0.2, 0.2, 0.21) if dark else (0.5, 0.48, 0.43), 0.9)
    for k in range(5):  # to the door
        cube((0.3 * math.sin(k * 2.0), 2.3 + k * 1.0, 0.0), (0.95, 0.62, 0.06), slab, 0.02).rotation_euler.z = 0.18 * math.sin(k * 3.1)  # fmt: skip
    wood = [material(f"plank{k}", misty(c, place, 0.12), 0.9) for k, c in enumerate(((0.12, 0.105, 0.11), (0.095, 0.085, 0.095), (0.145, 0.125, 0.12)))]  # fmt: skip
    trim, black = material("trim", (0.23, 0.21, 0.2), 0.9), material("black", (0.006, 0.006, 0.01), 0.9)  # fmt: skip
    tile, lit = material("tiles", misty((0.05, 0.045, 0.06), place, 0.12), 0.9), material("lit", (1.0, 0.55, 0.16), 0.5, 1.5 if dark else 0.2)  # fmt: skip
    y, wide, floor = 8.2, 7.6, 2.75
    for step in range(2):  # the walls, plank by plank, some of them gone
        w = wide - 0.5 * step
        cube((0, y + 1.6, 0.4 + floor * (step + 0.5)), (w - 0.1, 3.0, floor), black)
        n = 13
        for k in range(n):
            if step and k == 7:
                continue
            o = cube((rnd.uniform(-0.05, 0.05), y, 0.4 + floor * step + (k + 0.5) * floor / n), (w, 0.08, floor / n - 0.02), wood[rnd.randrange(3)], 0.008)  # fmt: skip
            o.rotation_euler.y = rnd.uniform(-0.007, 0.007)
        for side in (-1, 1):
            cube((side * w / 2, y - 0.04, 0.4 + floor * (step + 0.5)), (0.2, 0.2, floor + 0.05), trim, 0.01)  # fmt: skip
    top = 0.4 + 2 * floor
    rise = 2.7
    for k in range(9):  # the gable, narrower and narrower
        z = top + (k + 0.5) * rise / 9
        cube((0, y, z), ((wide - 0.5) * (1 - (k + 0.5) / 9) + 0.2, 0.08, rise / 9 - 0.02), wood[k % 3], 0.008)  # fmt: skip
    slope = math.atan2(rise, wide / 2 - 0.25)
    for side in (-1, 1):
        for k in range(7):  # the edge of the roof, broken in places
            a = (k + 0.5) / 7
            if side == 1 and k == 4:
                continue
            o = cube((side * (wide / 2 + 0.25) * (1 - a), y + 0.7, top + (rise + 0.15) * a), (0.68, 2.2, 0.16), tile, 0.02)  # fmt: skip
            o.rotation_euler.y = side * slope + rnd.uniform(-0.05, 0.05)
    cube((1.75, y + 1.2, top + 2.1), (0.62, 0.6, 2.2), slab, 0.03).rotation_euler.y = 0.07  # fmt: skip
    for x, z, sort in ((-2.35, 1.95, "boards"), (2.35, 1.95, "boards"), (-1.9, 4.75, "lit"), (1.9, 4.75, "broken"), (0, 6.75, "small")):  # fmt: skip
        w, h = (0.62, 0.8) if sort == "small" else (1.0, 1.35)
        cube((x, y - 0.05, z), (w + 0.2, 0.08, h + 0.2), trim, 0.01)
        cube((x, y - 0.09, z), (w, 0.06, h), lit if sort == "lit" and dark else black)
        cube((x, y - 0.13, z), (0.06, 0.05, h), trim)
        cube((x, y - 0.13, z), (w, 0.05, 0.06), trim)
        if sort == "boards":
            boards(x, y - 0.17, z, w, h, wood[2], rnd)
        if (
            sort == "lit" and dark and place.get("watcher", True)
        ):  # somebody stands there
            ball(1, black, (x + 0.2, y - 0.125, z - 0.02)).scale = (0.15, 0.012, 0.18)
            ball(1, black, (x + 0.2, y - 0.125, z - 0.52)).scale = (0.26, 0.012, 0.4)
        if sort == "broken":
            o = cube((x + 0.72, y - 0.13, z - 0.1), (0.42, 0.05, 1.3), wood[0], 0.01)
            o.rotation_euler.y = 0.2  # a shutter on its last hinge
    cube((0, y - 0.05, 1.45), (1.25, 0.1, 2.15), trim, 0.01)
    cube((0, y - 0.09, 1.42), (1.0, 0.08, 2.0), black)
    leaf = cube((-0.62, y - 0.42, 1.4), (0.07, 0.75, 1.95), wood[2], 0.01)
    leaf.rotation_euler.z = -0.25  # the door stands open
    cube((0, y - 0.9, 0.2), (4.6, 1.7, 0.36), wood[1], 0.02)  # the porch
    cube((0, y - 1.9, 0.09), (1.7, 0.4, 0.18), wood[2], 0.02)
    for x in (-2.15, 2.15):
        between(rod(0.075, trim), V((x, y - 1.6, 0.3)), V((x + 0.06, y - 1.6, 2.85)))
    cube((0, y - 0.95, 2.95), (5.0, 1.8, 0.12), tile, 0.02).rotation_euler = (0.16, 0.035, 0)  # fmt: skip
    web(-2.1, y - 1.6, 2.8, 0.75, 1, material("web", (0.42, 0.45, 0.5), 0.8))
    picket = material("picket", (0.16, 0.15, 0.155), 0.9)
    for k in range(-90, 91):  # a fence with gaps, and open before the door
        x = k * 0.42
        if abs(x) < 0.95 or rnd.random() < 0.13:
            continue
        h = rnd.uniform(0.75, 1.0)
        o = cube((x, 3.0, h / 2), (0.13, 0.04, h), picket, 0.01)
        o.rotation_euler.y = rnd.uniform(-0.16, 0.16)
        tip = put(shape("cone", picket, (0.092, 0.0, 0.14)), (x + h / 2 * math.sin(o.rotation_euler.y), 3.0, h + 0.05))  # fmt: skip
        tip.scale.y = 0.3
    for side in (-1, 1):
        cube((side * 20, 3.05, 0.55), (38, 0.05, 0.08), picket)
        between(rod(0.09, picket), V((side * 0.98, 3.0, 0)), V((side * 1.05, 3.0, 1.5)))
    bark = (0.022, 0.018, 0.024)
    for k, (y1, tall, pale, spots) in enumerate(((5.0, 6.6, 0.03, (-5.4, 5.6, -13, 12, -21, 20, 29, -30)), (13.5, 11.0, 0.35, (-7.5, 8.5, -13, 14, -19, 20, -26, 27, 34, -35)), (24, 15.0, 0.62, range(-48, 49, 6)))):  # fmt: skip
        limbs = Limbs()
        for x in spots:
            limbs.tree(x + rnd.uniform(-0.4, 0.4), y1 + rnd.uniform(-0.4, 0.4), tall * rnd.uniform(0.85, 1.1), rnd, 2 if k < 2 else 1)  # fmt: skip
            if k == 0:
                limbs.made("tree", material("bark0", misty(bark, place, pale), 0.95))
                limbs = Limbs()
        if limbs.faces:
            limbs.made(f"trees{k}", material(f"bark{k}", misty(bark, place, pale), 0.95))  # fmt: skip
    tufts(rnd, material("straw", (0.11, 0.115, 0.08), 0.95), 3.2, 7.0, 330, 34, 0.5)
    tufts(rnd, material("straw_near", (0.06, 0.065, 0.05), 0.95), -2.6, -1.6, 90)
    if place.get("shoes"):
        before_the_eyes(place["shoes"], dark, place.get("feet"))
    on_the_step(place, rnd)
    grave = material("grave", (0.2, 0.21, 0.23), 0.9)
    for x in (
        -3.4,
        -4.7,
        3.7,
        10.5,
        15,
        -16,
        -10,
    ):  # stones in the grass, nothing on them
        o = cube((x, 4.3, 0.34), (0.5, 0.14, 0.72), grave, 0.06)
        o.rotation_euler.y = rnd.uniform(-0.16, 0.16)
    mist(place, rnd, ((4.7, 0.5, 0.12), (6.4, 0.75, 0.12), (12, 2.0, 0.18), (21, 3.6, 0.22)))  # fmt: skip
    moon(place, -9.5, 90, 33, 6.0)


def ruin(place, rnd):
    """A room of that house: paper comes off the wall, moonlight falls through a window with boards on it."""
    dark = is_dark(place)
    hall((0.17, 0.19, 0.17), (0.09, 0.07, 0.06), 16.0)
    cube(
        (0, -24, -0.05), (60, 39, 0.1), material("floor_near", (0.09, 0.07, 0.06), 0.5)
    )  # seen from far away
    stripe = material("stripe", (0.135, 0.155, 0.145), 0.95)
    lath, under = material("lath", (0.16, 0.115, 0.08), 0.95), material("under", (0.055, 0.045, 0.045), 0.95)  # fmt: skip
    wood, pale = [material(f"wood{k}", c, 0.85) for k, c in enumerate(((0.085, 0.05, 0.035), (0.115, 0.07, 0.045), (0.06, 0.038, 0.03)))], material("dust_sheet", (0.4, 0.41, 0.43), 0.95)  # fmt: skip
    black = material("black", (0.005, 0.005, 0.008), 0.95)
    sky = material("moonlit", (0.5, 0.64, 0.95) if place["time"] != "dusk" else (1.0, 0.55, 0.32), 0.5, 1.1)  # fmt: skip
    if place.get("sky") == "dark":
        sky = material("dark_sky", (0.045, 0.075, 0.19), 0.5, 0.9)
    thread, brass = material("web", (0.36, 0.39, 0.43), 0.9), material("brass", (0.35, 0.24, 0.09), 0.5)  # fmt: skip
    for k in range(-40, 41):
        cube((k * 0.62, 3.488, 8.5), (0.24, 0.02, 14.8), stripe)
    cube((0, 3.45, 1.12), (60, 0.06, 0.09), wood[1], 0.01)
    for k in range(-52, 53):  # panels below, some of them gone
        if rnd.random() < 0.88:
            cube((k * 0.5, 3.46, 0.6), (0.46, 0.05, 0.98), wood[k % 2], 0.01).rotation_euler.y = rnd.uniform(-0.012, 0.012)  # fmt: skip
    for k in range(-14, 15):  # the floor: boards, and black where one is missing
        for j in range(6):
            gone = rnd.random() < 0.06 and abs(j - 2) > 1
            cube((k * 2.05 + 0.9 * (j % 2), -1.9 + j * 0.9, 0.003), (2.0, 0.86, 0.012), black if gone else wood[rnd.choice((0, 2, 2))])  # fmt: skip
    ray = seen_through("moon_ray", (0.62, 0.74, 1.0), 0.11 if dark else 0.06, 0.8)
    patch = seen_through("moon_patch", (0.62, 0.74, 1.0), 0.3 if dark else 0.15, 0.8)
    for i, x0 in enumerate((0, -9.4, 9.4, -18.8, 18.8)):
        x = x0 + 1.55  # the window, with the sky in it
        cube((x, 3.44, 3.0), (1.75, 0.1, 2.5), wood[1], 0.02)
        cube((x, 3.4, 3.0), (1.5, 0.08, 2.25), sky)
        for dx, dz, w, h in ((0, 0, 0.07, 2.25), (0, 0.35, 1.5, 0.07), (0, -0.5, 1.5, 0.07)):  # fmt: skip
            cube((x + dx, 3.35, 3.0 + dz), (w, 0.06, h), wood[0])
        boards(x, 3.3, 3.0, 1.5, 2.3, wood[1], rnd, 3)
        limbs = Limbs()  # a branch outside
        limbs.branch(V((x + 0.8, 3.355, 2.2)), V((-0.7, 0, 0.8)), 1.5, 0.045, rnd, 1)
        o = limbs.made(f"branch{i}", black)
        o.scale.y, o.location.y = 0.01, 3.32
        for dx in (-1.05, 1.02):  # curtains in rags
            points, faces = [], []
            n = 7
            for k in range(n + 1):
                a = dx + (k / n - 0.5) * 0.62
                y = 3.22 + 0.05 * math.sin(k * 2.2)
                points += [(x + a, y, 4.45), (x + a * 1.04, y - 0.02, 1.5 + 0.75 * rnd.random())]  # fmt: skip
            faces = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(n)]
            sheet(f"rag{i}", points, faces, [material("rag", (0.16, 0.06, 0.07), 0.95)], [0] * n)  # fmt: skip
        between(rod(0.03, brass), V((x - 1.45, 3.2, 4.46)), V((x + 1.42, 3.2, 4.38)))
        low = [(x - 2.9, 0.4, 0.02), (x - 1.0, 0.4, 0.02), (x - 0.7, 1.9, 0.02), (x - 2.4, 1.9, 0.02)]  # fmt: skip
        high = [(x - 0.7, 3.25, 1.9), (x + 0.7, 3.25, 1.9), (x + 0.7, 3.25, 4.1), (x - 0.7, 3.25, 4.1)]  # fmt: skip
        sheet(f"patch{i}", low, [(0, 1, 2, 3)], [patch], [0])
        sheet(f"ray{i}", low + high, [(0, 1, 5, 4), (3, 2, 6, 7)], [ray], [0, 0])
        for dx, dz, w, h in ((-1.45, 3.6, 0.85, 1.1), (-3.0, 2.2, 0.55, 0.8), (3.3, 4.6, 0.9, 0.7), (-4.1, 4.9, 1.1, 0.8)):  # fmt: skip
            hole(x + dx, dz, w, h, lath, under, material("paper", (0.24, 0.26, 0.23), 0.95), rnd)  # fmt: skip
        door = x0 - 2.35  # it stands ajar, and behind it is nothing
        cube((door, 3.44, 1.3), (1.3, 0.1, 2.6), wood[1], 0.02)
        cube((door, 3.4, 1.25), (1.05, 0.08, 2.4), black)
        lit = place.get("lit") or ()
        near = lamplit() if "door" in lit else wood
        if place.get("door") == "shut":
            closed(door, place.get("under"), near, brass, place)
        else:
            o = cube((door - 0.38, 3.12, 1.24), (0.07, 0.72, 2.36), wood[0], 0.02)
            o.rotation_euler.z = -0.42
            ball(0.045, brass, (door - 0.18, 2.84, 1.2))
            if dark:
                eyes(place, ((door + 0.12, 3.34, 1.62, 0.8),))
        if place.get("keys"):
            hooks(door + 1.0, 1.66, place["keys"], wood, "keys" in lit)
        face(x0 - 0.35, 2.55, 0.1 * (-1) ** i, wood[1], brass, black)
        clock(x0 + 3.55, lamplit() if "clock" in lit else wood, brass, black, "clock" in lit)  # fmt: skip
        if i == 0:
            for name in lit:
                lamplight(name, door, x0)
        chair(x0 - 4.35, 2.2, pale)
        web(x0 - 4.68, 3.38, 6.3, 1.2, 1, thread)
        web(x + 0.95, 3.18, 4.5, 0.6, 1, thread)
        web(door - 0.65, 3.36, 2.6, 0.5, -1, thread)
        lamp_on_a_wire(x0 + 0.4, 1.6, thread, black, dark)
    for _ in range(40):  # plaster and splinters
        o = cube((rnd.uniform(-26, 26), rnd.uniform(2.3, 3.1), 0.04), (rnd.uniform(0.08, 0.3), rnd.uniform(0.05, 0.16), 0.05), rnd.choice((*wood, pale)), 0.01)  # fmt: skip
        o.rotation_euler.z = rnd.uniform(0, 3)
    if place.get("bed"):
        bed(1.75, 1.75, place["bed"], wood, pale, rnd)
    if place.get("table") is not None:
        bedside(0.3, 1.9, place, lamplit() if "table" in (place.get("lit") or ()) else wood, brass)  # fmt: skip


def lamplit():
    """The wood of the room where lamp light falls on it."""
    return [material(f"lit_wood{k}", c, 0.85) for k, c in enumerate(((0.25, 0.135, 0.075), (0.36, 0.205, 0.115), (0.19, 0.105, 0.06)))]  # fmt: skip


def lamplight(name, door, x0):
    """A soft pool of lamp light on the wall behind what a viewer has to look at."""
    x, z, wide, high, strong = {"door": (door, 1.45, 1.5, 1.9, 0.3), "keys": (door + 1.0, 1.55, 0.8, 0.8, 0.24), "clock": (x0 + 3.55, 1.9, 1.4, 1.7, 0.34), "table": (x0 + 0.3, 0.95, 1.3, 1.1, 0.34)}[name]  # fmt: skip
    points, faces, clear = pool_of_light(x, z, 0, wide, high / wide, strong)
    pools = [seen_through(f"lit_{name}{k}", (1.0, 0.72, 0.42), c, 0.5) for k, c in enumerate(clear)]  # fmt: skip
    depth = 3.41 if name == "keys" else 3.385  # behind the board that the keys hang on
    points = [(a, depth, b) for a, b, _c in points]
    o = sheet(f"lit_{name}", points, faces, pools, [i // POOL_SIDES for i in range(len(faces))])  # fmt: skip
    o.visible_shadow = False  # or the wall behind it is darker than the wall beside it


def bedside(x, y, place, wood, brass):
    """A small table by the head of the bed, and that sheet on it."""
    cube((x, y, 0.58), (0.62, 0.56, 0.05), wood[1], 0.012)
    cube((x, y + 0.02, 0.45), (0.52, 0.46, 0.2), wood[0], 0.01)
    ball(0.025, brass, (x, y - 0.23, 0.45))
    for dx in (-0.25, 0.25):
        for dy in (-0.2, 0.2):
            cube((x + dx, y + dy, 0.28), (0.05, 0.05, 0.56), wood[1])
    if place["table"] != "empty":
        rules((x, y, 0.609), True, place, "table")


KNOCKS = (0.01, 0.37, 0.76)  # seconds: as the sound knock in prod_stickman_sounds.py


def shaken(parts, place):
    """The door jumps in its frame each time that somebody knocks, and comes to rest."""
    fps = place["fps"]
    for o in parts:
        for axis in (0, 1):
            o.delta_location[axis] = 0.0
        o.keyframe_insert("delta_location", frame=1)
        for n, at in enumerate(KNOCKS):
            first = 1 + round((place["knocked"] + at) * fps)
            for k, much in enumerate((0.0, 1.0, -0.7, 0.35, 0.0)):
                hard = 0.016 * (1, 0.9, 1.3)[n]
                o.delta_location = (hard * much, -0.03 * abs(much), 0)
                o.keyframe_insert("delta_location", frame=max(1, first + k - 1))


PEEP = 1.39  # metres: the height of the lens in the door


def closed(x, under, wood, brass, place):
    """The door shut. under: light comes through below it; feet: somebody stands in that light."""
    low = 0.09 if under in ("light", "feet") else 0.02
    before = set(bpy.data.objects)
    cube((x, 3.35, (2.44 + low) / 2), (1.04, 0.07, 2.44 - low), wood[0], 0.01)
    for z, h in ((1.78, 0.95), (0.68, 0.8)):  # a frame of mouldings round two panels
        for dz in (-h / 2, h / 2):
            cube((x, 3.305, z + dz), (0.72, 0.03, 0.045), wood[1], 0.01)
        for dx in (-0.36, 0.36):
            cube((x + dx, 3.305, z), (0.045, 0.03, h + 0.045), wood[1], 0.01)
    cube((x + 0.44, 3.305, 1.2), (0.075, 0.02, 0.24), brass, 0.01)
    ball(0.03, brass, (x + 0.44, 3.27, 1.23))
    handle(x + 0.44, 1.23, brass, place)
    if place.get("peephole"):
        ring = ball(1, brass, (x, 3.31, PEEP))
        ring.scale = (0.05, 0.02, 0.05)
        glass = ball(1, material("peephole", (1.0, 0.78, 0.45), 0.2, 0.9), (x, 3.295, PEEP))  # fmt: skip
        glass.scale = (0.026, 0.012, 0.026)
    if place.get("note") is not None:
        tape = material("tape", (0.5, 0.45, 0.3), 0.8)
        rules((x, 3.3, 1.86), False, place, "note")
        for dx in (-0.15, 0.15):  # it stays on the door when the sheet is gone
            cube((x + dx, 3.286, 2.1), (0.09, 0.004, 0.04), tape).rotation_euler.y = 0.5 * dx / 0.15  # fmt: skip
    if place.get("knocked") is not None:
        shaken(set(bpy.data.objects) - before, place)
    if low < 0.05:
        return
    lit = material("under_door", (1.0, 0.8, 0.5), 0.5, 2.2)
    spill = seen_through("under_door_floor", (1.0, 0.72, 0.4), 0.34, 0.5)
    parts = ((-0.52, 0.52),) if under == "light" else ((-0.52, -0.25), (-0.09, 0.09), (0.25, 0.52))  # fmt: skip
    for k, (a, b) in enumerate(parts):
        cube((x + (a + b) / 2, 3.352, low / 2), (b - a, 0.02, low), lit)
        points = [(x + a, 3.34, 0.022), (x + b, 3.34, 0.022), (x + b * 1.3, 2.55, 0.022), (x + a * 1.3, 2.55, 0.022)]  # fmt: skip
        sheet(f"under_door{k}", points, [(3, 2, 1, 0)], [spill], [0])


def handle(x, z, brass, place):
    """What one presses down to open; knob: turn: somebody does, twice, slowly."""
    long = 0.2
    o = cube((x, 3.235, z), (long, 0.03, 0.035), brass, 0.012)

    def turned(a):
        o.location = (x - long * 0.42 * math.cos(a), 3.235, z - long * 0.42 * math.sin(a))  # fmt: skip
        o.rotation_euler.y = -a

    turned(0.0)
    if place.get("knob") != "turn":
        return
    seconds = place["frames"] / place["fps"]
    for share, a in ((0.08, 0.0), (0.3, 0.75), (0.42, 0.75), (0.5, 0.0), (0.58, 0.0), (0.75, 0.95), (0.88, 0.95), (0.95, 0.0)):  # fmt: skip
        turned(a)
        for k in ("location", "rotation_euler"):
            o.keyframe_insert(k, frame=1 + share * seconds * place["fps"])


def bed(x, y, kind, wood, pale, rnd):
    """A low bed under the window; kind paper: a sheet that was thrown away lies on the pillow."""
    cube((x, y, 0.17), (2.15, 1.2, 0.24), wood[1], 0.02)
    cube((x - 1.08, y, 0.42), (0.07, 1.22, 0.84), wood[0], 0.02)
    cloth = material("bed_sheet", (0.3, 0.32, 0.36), 0.95)
    cube((x, y, 0.36), (2.06, 1.12, 0.2), cloth, 0.06)
    cube((x + 0.42, y - 0.02, 0.44), (1.2, 1.2, 0.09), material("blanket", (0.1, 0.07, 0.085), 0.95), 0.04)  # fmt: skip
    cube((x - 0.68, y, 0.51), (0.5, 0.86, 0.16), pale, 0.075).rotation_euler.y = 0.06
    if kind != "paper":
        return
    n, m = 7, 9
    points = [(x - 0.69 + (i / n - 0.5) * 0.36 + rnd.uniform(-0.008, 0.008), y - 0.02 + (j / m - 0.5) * 0.48, 0.615 + rnd.uniform(0, 0.03)) for j in range(m + 1) for i in range(n + 1)]  # fmt: skip
    faces = [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(m) for i in range(n)]  # fmt: skip
    old, red = material("old_paper", (0.72, 0.68, 0.58), 0.9, 0.05), material("red_strip", (0.24, 0.012, 0.015), 0.9)  # fmt: skip
    sheet("thrown_away", points, faces, [old, red], [int(j == m - 1) for j in range(m) for _ in range(n)])  # fmt: skip


def shoe(x, y, turn, leather, sole, black, lace=None):
    """One shoe, its toe to the door. lace: seen from above, so with laces and an edge of its sole all round."""
    parts = [
        cube((0, 0, 0.018), (0.12, 0.33, 0.036), sole, 0.016),
        ball(1, leather, (0, 0.07, 0.055)),
        ball(1, leather, (0, -0.085, 0.08)),
        ball(1, black, (0, -0.085, 0.142)),
    ]
    for o, size in zip(parts[1:], ((0.06, 0.105, 0.058), (0.056, 0.082, 0.078), (0.036, 0.055, 0.02)), strict=True):  # fmt: skip
        o.scale = size
    if lace:
        parts[0].scale = (1.12, 1.06, 1.0)
        for k in range(4):
            tie = cube((0, 0.0 + 0.032 * k, 0.118 - 0.005 * k), (0.066 - 0.006 * k, 0.011, 0.012), lace, 0.004)  # fmt: skip
            parts.append(tie)
    for o in parts:
        dx, dy = o.location.x, o.location.y
        o.location.x = x + dx * math.cos(turn) - dy * math.sin(turn)
        o.location.y = y + dx * math.sin(turn) + dy * math.cos(turn)
        o.location.z += 0.045  # on the mat
        o.rotation_euler.z = turn


POOL_RINGS, POOL_SIDES = 36, 64


def pool_of_light(x, y, z, wide, flat, strong=0.22):
    """Lamp light on a floor: (points, faces ring by ring from the middle, how strong each ring is).
    The rings lie beside each other, not on top of each other, so that no edge can be seen."""
    points, faces, clear = [], [], []
    for k in range(POOL_RINGS + 1):
        r = max(0.001, wide * k / POOL_RINGS)
        points += [(x + r * math.cos(a * math.tau / POOL_SIDES), y + flat * r * math.sin(a * math.tau / POOL_SIDES), z) for a in range(POOL_SIDES)]  # fmt: skip
    for k in range(POOL_RINGS):
        t = 1 - (k + 0.5) / POOL_RINGS
        clear.append(strong * t * t * (3 - 2 * t))
        for a in range(POOL_SIDES):
            p, q = k * POOL_SIDES + a, k * POOL_SIDES + (a + 1) % POOL_SIDES
            faces.append((p, p + POOL_SIDES, q + POOL_SIDES, q))
    return points, faces, clear


def red_pair(x, y, turn, lean=0.0, only=None):
    """The red shoes of the one who lives there. only: -1 or 1: the left or the right one."""
    leather, sole = material("leather", (0.42, 0.045, 0.035), 0.45), material("sole", (0.62, 0.57, 0.48), 0.8)  # fmt: skip
    black, lace = material("black", (0.006, 0.006, 0.01), 0.9), material("lace", (0.62, 0.57, 0.48), 0.8)  # fmt: skip
    for side in (only,) if only else (-1, 1):
        shoe(x + side * 0.085, y + side * lean, turn - side * 0.05, leather, sole, black, lace)  # fmt: skip


PAIRS = 0.42  # metres from one pair to the next


def foot(x, y, skin, cloth, how):
    """One bare foot, its toes away from the eyes. how: bare (flat), fit (in a shoe), tight (its heel stays
    out), crushed (it stands on the heel of the shoe)."""
    lift, heel = {
        "bare": (0.05, 0.0),
        "fit": (0.1, 0.0),
        "tight": (0.13, 0.2),
        "crushed": (0.1, 0.06),
    }[how]
    back = y - {"bare": 0.1, "fit": 0.1, "tight": 0.27, "crushed": 0.19}[how]
    ankle = V((x, back, lift + heel + 0.1))
    if how != "fit":
        toe = V((x, y + (0.1 if how == "bare" else -0.04), lift + 0.01))
        mid = (ankle + toe) / 2
        o = ball(1, skin, (mid.x, mid.y, mid.z - 0.03))
        o.scale = (0.052, (ankle - toe).length / 2 + 0.05, 0.042)
        o.rotation_euler.x = -math.atan2(ankle.z - toe.z - 0.09, toe.y - ankle.y)
        ball(0.05, skin, (x, back - 0.02, lift + heel + 0.02))
        if how == "bare":
            for k in range(5):
                ball(0.019 - 0.002 * k, skin, (x + (0.034 - 0.017 * k) * (1 if x < 0 else -1), y + 0.14 - 0.011 * k, lift))  # fmt: skip
    lean, up = {
        "bare": (0.75, 0.62),
        "fit": (0.72, 0.5),
        "tight": (0.62, 0.42),
        "crushed": (0.68, 0.46),
    }[how]
    knee = V(
        (x * 1.1, back - lean, lift + heel + up)
    )  # towards the eyes, so that it does not cover the shoe
    between(rod(0.04, skin), ankle - V((0, 0, 0.05)), ankle.lerp(knee, 0.5))
    between(rod(0.068, cloth), ankle.lerp(knee, 0.28 if how == "tight" else 0.13), knee)


def steps_in(pairs, how, skin, y=0.1):
    """The feet of who looks: beside the shoes, or stepping into a pair of them."""
    skin, cloth = material("bare_skin", linear(skin), 0.6), material("trousers", (0.045, 0.055, 0.09), 0.9)  # fmt: skip
    if how == "bare":
        for side in (-1, 1):
            foot(side * 0.1, y - 0.42, skin, cloth, "bare")
        return
    x = PAIRS * (pairs - 1) / 2 * (-1 if how == "tight" else 1)
    foot(x + 0.085, y, skin, cloth, how)
    if how == "fit":
        foot(x - 0.085, y, skin, cloth, how)
    else:  # the other foot waits on the floor
        foot(x - 0.17, y - 0.42, skin, cloth, "bare")


def before_the_eyes(n, dark, feet=None, y=0.1):
    """The mat outside the door that somebody looks out of, with n pairs of shoes, their toes to the door, or away
    from it when somebody steps into them."""
    cube((0, y, 0.016), (3.2, 1.7, 0.03), material("step", (0.13, 0.125, 0.13) if dark else (0.46, 0.43, 0.38), 0.9), 0.02)  # fmt: skip
    cube((0, y, 0.04), (1.15, 0.56, 0.03), material("mat", (0.16, 0.1, 0.06) if dark else (0.3, 0.19, 0.1), 0.98), 0.012)  # fmt: skip
    if dark:
        points, faces, clear = pool_of_light(0, y, 0.057, 1.3, 0.6, 0.62)
        pools = [seen_through(f"step_pool{k}", (1.0, 0.68, 0.36), c, 0.5) for k, c in enumerate(clear)]  # fmt: skip
        sheet("step_pool", points, faces, pools, [i // POOL_SIDES for i in range(len(faces))])  # fmt: skip
    away = feet in ("tight", "fit")
    for i in range(n):
        x, turn = PAIRS * (i - (n - 1) / 2), (0.0, -0.05, 0.08)[i]
        red_pair(x, y, (0.0 if away else math.pi) + turn, 0.015 * i)


BIN = (0.86, 1.0)  # where the dustbin stands, beside the step
STAR = [(r * math.sin(k * math.pi / 5), r * math.cos(k * math.pi / 5)) for k, r in enumerate((1.0, 0.42) * 5)]  # fmt: skip


def dustbin(place, rnd):
    """Of old tin. bin: shut, open (empty, its lid on the ground) or the second at which the lid shuts on the shoes."""
    (x, y), lid = BIN, place["bin"]
    tin, rim = material("bin", (0.2, 0.25, 0.25), 0.5), material("bin_rim", (0.33, 0.38, 0.37), 0.45)  # fmt: skip
    inside = material("bin_inside", (0.1, 0.12, 0.12), 0.8)
    n, low, high, tall = 28, 0.2, 0.25, 0.62
    rings = [(low, 0.03), (high, tall), (high - 0.012, tall), (low - 0.012, 0.06)]
    points = [(x + r * math.cos(k * math.tau / n), y + r * math.sin(k * math.tau / n), z) for r, z in rings for k in range(n)]  # fmt: skip
    faces = [(a * n + k, a * n + (k + 1) % n, (a + 1) * n + (k + 1) % n, (a + 1) * n + k) for a in range(3) for k in range(n)]  # fmt: skip
    which = [0] * n + [1] * n + [2] * n
    faces.append(tuple(3 * n + k for k in range(n)))
    sheet("dustbin", points, faces, [tin, rim, inside], [*which, 1])
    for z in (0.2, 0.42):
        r = (
            low + (high - low) * z / tall + 0.006
        )  # open, or nobody could look into the bin
        points = [(x + r * math.cos(k * math.tau / n), y + r * math.sin(k * math.tau / n), z + up) for up in (0.0, 0.025) for k in range(n)]  # fmt: skip
        sheet("bin_hoop", points, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], [rim], [0] * n)  # fmt: skip
    top = [cone(high + 0.025, high + 0.01, 0.035, (0, 0, 0), rim), cone(high, 0.07, 0.05, (0, 0, 0.04), tin), cube((0, 0, 0.085), (0.13, 0.03, 0.03), rim, 0.01)]  # fmt: skip
    lid_ = Thing("bin_lid", top)
    off = ((x - 0.36, y - 0.16, 0.24), (1.25, 0.0, -0.5))  # it leans against the bin
    on = ((x, y, tall + 0.02), (0.0, 0.0, 0.3))
    lid_.show(True, *(on if lid == "shut" else off))
    if isinstance(lid, str):
        return
    fps, before = place["fps"], set(bpy.data.objects)
    red_pair(0.0, 0.0, 0.4)
    pair = Thing("thrown_shoes", list(set(bpy.data.objects) - before))
    for t, z in (
        (0.0, -3.0),
        (lid - 2.0 - 1 / fps, -3.0),
        (lid - 2.0, 0.8),
        (lid - 1.7, 0.26),
    ):  # under the ground until then
        pair.show(True, (x, y, z), (0.0, 0.0, 0.0), 0.78)
        pair.key(1 + round(t * fps))
    above = ((x - 0.16, y - 0.1, tall + 0.34), (0.5, 0.0, 0.0))
    for t, (at, turn) in ((0.0, off), (lid - 0.7, off), (lid - 0.25, above), (lid, on)):
        lid_.show(True, at, turn)
        lid_.key(1 + round(t * fps))


def sole_print(x, y, turn, mud, gap, rnd, size=1.0):
    """A muddy print of one shoe, its toe along turn, with a star left out of its heel."""
    outline = [(0.05 * math.sin(a) * (1.0 + 0.12 * math.cos(a)), 0.095 * math.cos(a)) for a in (k * math.tau / 22 for k in range(22))]  # fmt: skip
    heel = [(0.048 * math.sin(a), 0.056 * math.cos(a) * (1.0 if math.cos(a) < 0 else 0.8)) for a in (k * math.tau / 18 for k in range(18))]  # fmt: skip
    parts = [(outline, 0.07, 0.0, mud), (heel, -0.1, 0.0, mud), ([(0.03 * a, 0.03 * b) for a, b in STAR], -0.103, 0.002, gap)]  # fmt: skip
    parts += [([(-0.034, d), (0.034, d + 0.006), (0.034, d + 0.016), (-0.034, d + 0.01)], 0.07, 0.002, gap) for d in (-0.05, -0.01, 0.03)]  # fmt: skip
    for k, (shape_, up, z, m) in enumerate(parts):
        points = []
        for a, b in shape_:
            a, b = a * size, (b + up) * size
            points.append((x + a * math.cos(turn) - b * math.sin(turn), y + a * math.sin(turn) + b * math.cos(turn), 0.036 + z))  # fmt: skip
        sheet(f"print{k}", points, [tuple(range(len(points)))[::-1]], [m], [0])
    for _ in range(4):  # drops beside it
        o = ball(
            1, mud, (x + rnd.uniform(-0.1, 0.1), y + rnd.uniform(-0.2, 0.2), 0.034)
        )
        o.scale = (rnd.uniform(0.006, 0.013), rnd.uniform(0.006, 0.013), 0.003)


def on_the_step(place, rnd):
    """What is there only when a story asks for it, so that the rest of the yard stays as it was."""
    if place.get("feet"):
        steps_in(place.get("shoes", 0), place["feet"], place["skin"])
    if place.get("bin") is not None:
        dustbin(place, rnd)
    if place.get("prints"):
        mud, gap = material("mud", (0.2, 0.1, 0.045), 0.95), material("mud_gap", (0.5, 0.46, 0.4), 0.95)  # fmt: skip
        for k in range(11):
            side = 1 if k % 2 else -1
            sole_print(side * 0.1 + 0.02 * math.sin(k), 0.62 + 0.5 * k, 0.04 * side, mud, gap, rnd)  # fmt: skip


def doorstep(place, rnd):
    """Outside, before the shut door of that house: a lamp that is nearly out, a mat, and pairs of shoes."""
    dark = is_dark(place)
    hall((0.05, 0.05, 0.055), (0.07, 0.06, 0.06), 16.0)
    wood = [material(f"wood{k}", c, 0.88) for k, c in enumerate(((0.085, 0.05, 0.035), (0.13, 0.085, 0.06), (0.06, 0.038, 0.03)))]  # fmt: skip
    plank = [material(f"siding{k}", c, 0.92) for k, c in enumerate(((0.12, 0.13, 0.135), (0.1, 0.11, 0.12), (0.14, 0.145, 0.145)))]  # fmt: skip
    black = material("black", (0.005, 0.005, 0.008), 0.95)
    thread, brass = material("web", (0.36, 0.39, 0.43), 0.9), material("brass", (0.35, 0.24, 0.09), 0.5)  # fmt: skip
    for k in range(54):  # the wall, board over board
        o = cube((rnd.uniform(-0.2, 0.2), 3.45, 0.16 + k * 0.29), (60, 0.05, 0.275), plank[rnd.randrange(3)], 0.01)  # fmt: skip
        o.rotation_euler.x = 0.09
    for j in range(9):  # the boards of the porch
        cube((rnd.uniform(-0.3, 0.3), -2.0 + j * 0.62, 0.004), (60, 0.59, 0.03), wood[(2, 0, 2)[j % 3]], 0.008)  # fmt: skip
    cube((0, 3.42, 1.3), (1.34, 0.12, 2.6), wood[1], 0.02)
    cube((0, 3.385, 1.24), (1.08, 0.08, 2.44), black)
    closed(0, "none", wood, brass, place)
    for side in (-1, 1):  # what was a window
        x = side * 2.35
        cube((x, 3.38, 1.9), (1.25, 0.1, 1.65), wood[1], 0.02)
        cube((x, 3.34, 1.9), (1.05, 0.08, 1.45), black)
        boards(x, 3.28, 1.9, 1.05, 1.45, wood[0], rnd, 3)
    between(rod(0.018, brass), V((0, 3.4, 3.12)), V((0, 3.05, 3.2)))
    cone(0.17, 0.05, 0.15, (0, 3.05, 3.14), black)
    ball(0.06, material("porch_bulb", (1.0, 0.62, 0.25), 0.4, 3.0 if dark else 0.2), (0, 3.05, 3.05))  # fmt: skip
    if dark:  # its light on the mat
        points, faces, clear = pool_of_light(0, 2.45, 0.049, 1.4, 0.6)
        pools = [seen_through(f"porch_pool{k}", (1.0, 0.68, 0.36), c, 0.5) for k, c in enumerate(clear)]  # fmt: skip
        sheet(
            "porch_pool",
            points,
            faces,
            pools,
            [i // POOL_SIDES for i in range(len(faces))],
        )
    cube((0, 3.43, 0.1), (60, 0.09, 0.21), wood[0], 0.01)  # the lowest board
    cube((0, 2.72, 0.032), (1.15, 0.56, 0.03), material("mat", (0.16, 0.1, 0.06), 0.98), 0.012)  # fmt: skip
    web(-0.62, 3.34, 2.72, 0.5, 1, thread)
    leather, sole = material("leather", (0.2, 0.085, 0.045), 0.45), material("sole", (0.42, 0.38, 0.32), 0.8)  # fmt: skip
    n = place.get("shoes", 1)
    for i in range(n):  # all of them are the same shoes
        x, turn = 0.42 * (i - (n - 1) / 2), (0.0, -0.05, 0.08)[i]
        for side in (-1, 1):
            shoe(x + side * 0.075, 2.7 + 0.015 * side * i, turn - side * 0.05, leather, sole, black)  # fmt: skip
    for _ in range(26):  # leaves that nobody sweeps away
        o = cube((rnd.choice((-1, 1)) * rnd.uniform(0.8, 6), rnd.uniform(0.8, 3.0), 0.03), (0.1, 0.06, 0.008), rnd.choice((wood[1], plank[0])))  # fmt: skip
        o.rotation_euler.z = rnd.uniform(0, 3)


def hooks(x, z, n, wood, lit=False):
    """Keys on a board, each on its own hook: the first one shines, the others are old."""
    cube((x, 3.42, z), (0.1 + 0.19 * n, 0.04, 0.1), wood[1], 0.01)
    iron = material("hook", (0.05, 0.05, 0.055), 0.4)
    shine = ((1.0, 0.78, 0.24), (0.66, 0.6, 0.52)) if lit else ((0.85, 0.6, 0.16), (0.36, 0.3, 0.24))  # fmt: skip
    for i in range(n):
        m = material(f"key{min(i, 1)}", shine[min(i, 1)], 0.35)  # fmt: skip
        k, lean = x + 0.19 * (i - (n - 1) / 2), 0.09 * (-1) ** i
        between(rod(0.01, iron), V((k, 3.42, z)), V((k, 3.33, z + 0.015)))

        def at(dx, down, k=k, lean=lean):  # it hangs from the hook, a little askew
            return V((k + dx * math.cos(lean) + down * math.sin(lean), 3.345, z + 0.01 - down * math.cos(lean) + dx * math.sin(lean)))  # fmt: skip

        ring = [at(0.052 * math.sin(a * math.tau / 12), 0.052 - 0.052 * math.cos(a * math.tau / 12)) for a in range(13)]  # fmt: skip
        for a, b in itertools.pairwise(ring):
            between(rod(0.013, m), a, b)
        between(rod(0.013, m), at(0, 0.1), at(0, 0.31))
        for down in (0.25, 0.3):
            between(rod(0.012, m), at(0, down), at(0.055, down))


def hole(x, z, w, h, lath, under, paper, rnd):
    """Where the plaster fell off: laths behind it, and the paper hangs down over its edge."""
    n = 9
    edge = [(x + w / 2 * math.cos(k * math.tau / n) * rnd.uniform(0.7, 1.1), 3.462, z + h / 2 * math.sin(k * math.tau / n) * rnd.uniform(0.7, 1.1)) for k in range(n)]  # fmt: skip
    sheet("hole", edge, [tuple(range(n))[::-1]], [under], [0])
    for k in range(4):
        dz = (k + 0.5) / 4 - 0.5
        long = w * 0.72 * math.sqrt(max(0.1, 1 - (2 * dz) ** 2))
        cube((x, 3.45, z + dz * h * 0.85), (long, 0.02, h * 0.1), lath)
    a, b = x - w * 0.42, x + w * 0.1
    points = [(a, 3.44, z + h * 0.42), (b, 3.44, z + h * 0.5), (b + 0.05, 3.36, z + h * 0.1), (a + 0.12, 3.3, z - h * 0.02), (a + 0.02, 3.34, z + h * 0.08)]  # fmt: skip
    sheet("paper", points, [(0, 4, 3, 2, 1)], [paper], [0])


def face(x, z, lean, wood, brass, black):
    """A portrait that hangs askew. Nobody can be made out on it, only that they look at you."""
    parts = [cube((0, 3.44, 0), (0.86, 0.07, 1.1), brass, 0.02), cube((0, 3.41, 0), (0.7, 0.05, 0.94), wood, 0.01)]  # fmt: skip
    for size, dz in (((0.17, 0.012, 0.22), 0.1), ((0.29, 0.012, 0.22), -0.3)):
        o = ball(1, black, (0, 3.383, dz))
        o.scale = size
        parts.append(o)
    pale = material("portrait_eyes", (0.5, 0.5, 0.45), 0.8)
    for side in (-1, 1):
        o = ball(1, pale, (side * 0.065, 3.37, 0.13))
        o.scale = (0.026, 0.008, 0.018)
        parts.append(o)
    for o in parts:
        dx, dz = o.location.x, o.location.z
        o.location.x = x + dx * math.cos(lean) + dz * math.sin(lean)
        o.location.z = z + dz * math.cos(lean) - dx * math.sin(lean)
        o.rotation_euler.y = lean


def clock(x, wood, brass, black, lit=False):
    """A tall one that stopped."""
    cube((x, 3.2, 0.2), (0.66, 0.42, 0.4), wood[1], 0.02)
    cube((x, 3.22, 1.15), (0.48, 0.34, 1.6), wood[0], 0.02)
    cube((x, 3.04, 1.15), (0.28, 0.03, 1.2), black)
    cube((x, 3.2, 2.25), (0.64, 0.42, 0.66), wood[1], 0.02)
    cone(0.42, 0.05, 0.3, (x, 3.2, 2.72), wood[0]).scale.y = 0.5
    o = ball(1, material("dial", (0.85, 0.78, 0.6) if lit else (0.45, 0.43, 0.36), 0.8), (x, 2.985, 2.25))  # fmt: skip
    o.scale = (0.24, 0.012, 0.24)
    for a, long in ((0.05, 0.19), (-1.5, 0.12)):  # three in the morning
        tip = V((x - long * math.sin(a), 2.965, 2.25 + long * math.cos(a)))
        between(rod(0.012, black), V((x, 2.965, 2.25)), tip)
    between(rod(0.012, brass), V((x, 3.02, 1.7)), V((x + 0.05, 3.02, 0.95)))
    ball(1, brass, (x + 0.05, 3.015, 0.9)).scale = (0.09, 0.02, 0.09)


def chair(x, y, pale):
    """An armchair under a sheet: it looks as if somebody sat in it."""
    for at, size in (((0, 0, 0.42), (0.62, 0.55, 0.42)), ((0, 0.32, 0.95), (0.5, 0.24, 0.72)), ((-0.48, 0, 0.5), (0.2, 0.5, 0.46)), ((0.48, 0, 0.5), (0.2, 0.5, 0.46)), ((0, 0.18, 1.5), (0.23, 0.22, 0.25))):  # fmt: skip
        o = ball(1, pale, (x + at[0], y + at[1], at[2]))
        o.scale = size
    for k in range(11):  # its hem
        cone(0.12, 0.05, 0.36, (x + (k / 10 - 0.5) * 1.3, y - 0.42 + 0.35 * abs(k / 5 - 1) ** 2, 0.18), pale)  # fmt: skip


def lamp_on_a_wire(x, y, wire, black, dark):
    between(rod(0.012, black), V((x, y, 16.0)), V((x + 0.1, y, 4.15)))
    cone(0.34, 0.06, 0.26, (x + 0.1, y, 4.05), black)
    bulb = material("dying_bulb", (0.95, 0.6, 0.22), 0.4, 1.0 if dark else 0.1)
    ball(0.075, bulb, (x + 0.1, y, 3.88))


PLACES = {f.__name__: f for f in (forest, ruin_yard, ruin, doorstep)}
