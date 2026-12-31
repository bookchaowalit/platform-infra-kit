"""The shapes of the beings of prod ai stickman (a part of prod_stickman_blend.py, which runs inside Blender): heads,
ears, horns, muzzles, tails, wings, marks and all they stand on. What each kind has and how it moves is in
prod_stickman_being.py. On the head x is forward, y its left; the head is a ball of SKULL before its shape."""

import math
from itertools import pairwise

import bmesh
import prod_stickman_being as being
import prod_stickman_face as faces
import prod_stickman_feel as feel
import prod_stickman_scary as scary
from mathutils import Quaternion
from mathutils import Vector as V
from prod_stickman_stage import UP, ball, between, cone, cube, empty, linear, material, put, rod, shape  # fmt: skip

R = faces.SKULL
TURNED = {"lizard": 1, "dragon": 1}


def stuff(name, col, kind):
    rough = {"metal": 0.28, "glass": 0.12, "jelly": 0.15, "scales": 0.35, "stone": 0.95, "cloth": 0.95, "fur": 0.9, "wood": 0.6}.get(kind, 0.5)  # fmt: skip
    m = material(name, col, rough, 0.55 if kind == "glow" else 0.0)
    b = m.node_tree.nodes["Principled BSDF"]
    if kind == "metal":
        b.inputs["Metallic"].default_value = 0.55
    if kind == "jelly":
        b.inputs["Alpha"].default_value = 0.86
    return m


def egg(m, loc, size, parent, turn=(0, 0, 0), name=None):
    o = ball(1, m, loc, name)
    o.scale, o.rotation_euler, o.parent = size, turn, parent
    return o


def spike(low, high, tall, loc, m, parent, turn=(0, 0, 0), flat=1.0, name=None):
    """Its middle is at loc."""
    o = cone(low, high, tall, loc, m)
    o.rotation_euler, o.parent, o.scale = turn, parent, (flat, 1, 1)
    if name:
        o.name = name
    return o


def bent(m, points, sizes, parent, name=None):
    """A horn or a whisker through points, thinner to its end."""
    for i, (a, b) in enumerate(pairwise(points)):
        a, b = V(a), V(b)
        thin = sizes[i + 1] if i + 1 < len(sizes) else sizes[-1]
        part = put(shape("cone", m, (sizes[i], thin, 1)))
        part.rotation_mode = "QUATERNION"
        between(part, a, b)
        part.parent = parent
        if name:
            part.name = name
        end = ball(sizes[i + 1] if i + 1 < len(sizes) else sizes[-1], m, b)
        end.parent = parent
        if name:
            end.name = name


def head_mesh(name, m, kind, muzzle="none", over=1.0):
    def build(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=40, radius=1)
        for v in bm.verts:
            n = v.co.normalized()
            v.co = n * R * over * (being.surface(kind, muzzle, n) if muzzle != "none" else being.out_to(kind, *n))  # fmt: skip

    return faces.mesh_of(name, m, build)


def mouth_ground(b):
    """What a mouth lies on: the head with its muzzle."""
    return head_mesh("mouth_ground", material("mouth_ground", (1, 1, 1)), b["head"], b["muzzle"])  # fmt: skip


def flat_shape(name, m, points, thick):
    """A plate in the plane across (y) and up (z)."""

    def build(bm):
        sides = [[bm.verts.new((x, *p)) for p in points] for x in (-thick / 2, thick / 2)]  # fmt: skip
        bm.faces.new(sides[0][::-1])
        bm.faces.new(sides[1])
        n = len(points)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((sides[0][i], sides[0][j], sides[1][j], sides[1][i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    o = put(faces.mesh_of(name, m, build), name=name)
    for f in o.data.polygons:
        f.use_smooth = False
    return o


class Being(scary.Scary):
    """The parts of one body beside those of a person. man: the Stickman; it has its head and its skin."""

    def __init__(self, man, b, skin, inked):
        self.b, self.man, self.head, self.inked = b, man, man.head, inked
        kind = b["stuff"]
        self.skin = skin
        self.second = stuff("second", linear(b["second"]), kind)
        self.dark = stuff("dark", linear(b["dark"]), kind if kind != "glow" else "skin")
        self.ink = material("ink", (0.01, 0.01, 0.012), 0.3)
        # what is painted on has no line of its own
        self.mark = material("blush_mark", linear(b["dark"]), 0.8)
        self.white = material("tooth", (0.95, 0.94, 0.9), 0.3)
        self.moving, self.jaw = [], None
        self.now = None
        if b["head"] != "ball":
            man.skull.data = head_mesh("skull", skin, b["head"])
        for part in ("ears", "horns", "muzzle", "marks"):
            if b[part] not in ("none", "human"):
                getattr(self, f"{part}_{b[part]}")()
        for x in b["extra"]:
            getattr(self, f"with_{x}")()
        if sum(k * c for k, c in zip((0.21, 0.72, 0.07), linear(b["color"]))) < 0.13 and "pale_face" not in b["extra"] and "eyes" not in b:  # fmt: skip
            self.with_pale_face()  # dark eyes on a dark face would not be seen
        self.under()
        self.tail, self.tail_end = [], None
        if b["tail"] != "none":
            self.make_tail(b["tail"])
        self.wings = []
        if b["wings"] != "none":
            self.make_wings(b["wings"])

    # ---------- on the head ----------

    def at(self, y, z, over=0.0):
        """A spot of the face at (left, up), shares of the radius of the head."""
        return V((being.ahead(self.b["head"], y, z) * R * (1 + over), y * R, z * R))

    def both(self):
        return ((1, "l"), (-1, "r"))

    def top(self, y=0.0):
        """How high the head is above y, a share of its radius."""
        n = V((0, y, 1)).normalized()
        return being.out_to(self.b["head"], *n) * n.z

    def pointed(self, tall, wide, lean, inner=None, tip=None):
        z = self.top(0.55)
        for s, _lr in self.both():
            spike(R * wide, R * 0.05, R * tall, (-0.02, s * R * 0.58, R * (z + tall * 0.3)), self.skin, self.head, (-s * lean, 0, 0), 0.5)  # fmt: skip
            spike(R * wide * 0.62, R * 0.03, R * tall * 0.72, (R * 0.13, s * R * 0.57, R * (z + tall * 0.24)), inner or self.second, self.head, (-s * lean, 0, 0), 0.45)  # fmt: skip
            if tip:
                turn = Quaternion((1, 0, 0), -s * lean)
                at = V((-0.02, s * R * 0.58, R * (z + tall * 0.3))) + turn @ V((0, 0, R * tall * 0.36))  # fmt: skip
                spike(R * wide * 0.33, R * 0.045, R * tall * 0.3, at, tip, self.head, (-s * lean, 0, 0), 0.56)  # fmt: skip

    def ears_cat(self):
        self.pointed(0.78, 0.4, 0.1)

    def ears_fox(self):
        self.pointed(1.0, 0.42, 0.08, tip=self.dark)

    def ears_bat(self):
        self.pointed(1.15, 0.44, 0.42, self.dark)

    def ears_dog(self):
        for s, _lr in self.both():
            egg(self.dark, (-R * 0.05, s * R * 0.94, R * 0.2), (R * 0.3, R * 0.14, R * 0.62), self.head, (s * 0.3, 0, 0))  # fmt: skip

    def ears_rabbit(self):
        for s, _lr in self.both():
            egg(self.skin, (-R * 0.1, s * R * 0.4, R * 1.72), (R * 0.17, R * 0.25, R * 0.9), self.head, (-s * 0.16, -0.1, 0))  # fmt: skip
            egg(self.dark, (R * 0.02, s * R * 0.4, R * 1.72), (R * 0.1, R * 0.14, R * 0.68), self.head, (-s * 0.16, -0.1, 0))  # fmt: skip

    def round_ears(self, size, up, apart):
        for s, _lr in self.both():
            egg(self.skin if self.b["marks"] != "patch" else self.dark, (-R * 0.05, s * R * apart, R * up), (R * size * 0.4, R * size, R * size), self.head)  # fmt: skip
            egg(self.second if self.b["marks"] != "patch" else self.dark, (R * 0.09, s * R * apart, R * up), (R * size * 0.3, R * size * 0.62, R * size * 0.62), self.head)  # fmt: skip

    def ears_bear(self):
        self.round_ears(0.33, 0.86, 0.68)

    def ears_mouse(self):
        self.round_ears(0.52, 0.72, 1.0)

    def ears_elf(self):
        for s, _lr in self.both():
            spike(R * 0.2, R * 0.02, R * 0.85, (-R * 0.1, s * R * 1.22, R * 0.08), self.skin, self.head, (-s * 1.25, 0, 0), 0.5)  # fmt: skip

    def ears_cow(self):
        for s, _lr in self.both():
            egg(self.skin, (-R * 0.1, s * R * 1.2, R * 0.25), (R * 0.16, R * 0.4, R * 0.2), self.head, (-s * 0.25, 0, 0))  # fmt: skip
            egg(self.second, (R * 0.01, s * R * 1.2, R * 0.24), (R * 0.1, R * 0.28, R * 0.12), self.head, (-s * 0.25, 0, 0))  # fmt: skip

    def ears_elephant(self):
        for s, _lr in self.both():
            egg(self.skin, (-R * 0.3, s * R * 1.3, R * 0.05), (R * 0.12, R * 0.7, R * 0.85), self.head, (0, 0, s * 0.35))  # fmt: skip
            egg(self.second, (-R * 0.2, s * R * 1.3, R * 0.05), (R * 0.09, R * 0.5, R * 0.64), self.head, (0, 0, s * 0.35))  # fmt: skip

    def ears_fin(self):
        for s, _lr in self.both():
            for k, (turn, long) in enumerate(((0.5, 0.6), (1.1, 0.72), (1.7, 0.56))):
                way = V((-0.2, s * math.sin(turn), math.cos(turn)))
                egg(self.second if k % 2 else self.dark, V((0, s * R * 0.86, R * 0.02)) + way * R * long * 0.55, (R * 0.07, R * 0.17, R * long * 0.62), self.head, (-s * turn, 0, 0))  # fmt: skip

    def horns_small(self):
        for s, _lr in self.both():
            bent(self.white, [(0, s * R * 0.48, R * 0.85), (-R * 0.05, s * R * 0.62, R * 1.12), (-R * 0.02, s * R * 0.58, R * 1.34)], [R * 0.14, R * 0.1, R * 0.03], self.head)  # fmt: skip

    def horns_ram(self):
        for s, _lr in self.both():
            points = [(-R * 0.12 - R * 0.42 * math.sin(a) * 0.8, s * R * (0.72 + 0.13 * a), R * (0.55 + 0.42 * math.cos(a))) for a in (0, 0.7, 1.4, 2.1, 2.8, 3.5, 4.2)]  # fmt: skip
            bent(self.dark, points, [R * 0.19 * (1 - 0.12 * i) for i in range(7)], self.head)  # fmt: skip

    def horns_bull(self):
        for s, _lr in self.both():
            bent(self.white, [(-R * 0.05, s * R * 0.62, R * 0.72), (-R * 0.1, s * R * 1.15, R * 0.95), (-R * 0.05, s * R * 1.42, R * 1.3), (R * 0.05, s * R * 1.38, R * 1.65)], [R * 0.17, R * 0.14, R * 0.09, R * 0.03], self.head)  # fmt: skip

    def horns_antlers(self):
        for s, _lr in self.both():
            bent(self.dark, [(0, s * R * 0.42, R * 0.88), (-R * 0.1, s * R * 0.7, R * 1.35), (-R * 0.1, s * R * 0.72, R * 1.85)], [R * 0.09, R * 0.07, R * 0.04], self.head)  # fmt: skip
            bent(self.dark, [(-R * 0.1, s * R * 0.7, R * 1.35), (R * 0.05, s * R * 1.1, R * 1.62)], [R * 0.06, R * 0.03], self.head)  # fmt: skip

    def horns_unicorn(self):
        spike(R * 0.17, R * 0.01, R * 0.95, (R * 0.42, 0, R * 1.3), material("glow_horn", linear([255, 214, 120]), 0.3, 0.3), self.head, (0, 0.32, 0))  # fmt: skip

    def horns_dragon(self):
        for s, _lr in self.both():
            bent(self.dark, [(-R * 0.15, s * R * 0.45, R * 0.82), (-R * 0.5, s * R * 0.6, R * 1.2), (-R * 0.95, s * R * 0.55, R * 1.42)], [R * 0.17, R * 0.11, R * 0.03], self.head)  # fmt: skip
        self.spines(self.dark)

    def spines(self, m, tall=0.3):
        for k, a in enumerate((1.35, 1.85, 2.35, 2.85)):
            r = R * being.out_to(self.b["head"], math.cos(a), 0, math.sin(a))
            spike(R * 0.16, R * 0.02, R * tall, (r * 1.08 * math.cos(a), 0, r * 1.08 * math.sin(a)), m, self.head, (0, math.pi / 2 - a, 0), name=f"spine{k}")  # fmt: skip

    def horns_crest(self):
        for a, long in ((1.15, 0.45), (1.6, 0.7), (2.1, 0.6), (2.6, 0.42)):
            way = V((math.cos(a), 0, math.sin(a)))
            egg(self.dark, way * R * (0.92 + long * 0.35), (R * 0.17, R * 0.06, R * long * 0.6), self.head, (0, math.pi / 2 - a - 0.3, 0))  # fmt: skip

    def horns_antennae(self):
        for s, _lr in self.both():
            bent(self.dark, [(R * 0.2, s * R * 0.3, R * 0.9), (R * 0.3, s * R * 0.45, R * 1.35), (R * 0.5, s * R * 0.62, R * 1.62)], [R * 0.045, R * 0.04, R * 0.12], self.head)  # fmt: skip

    def horns_antenna(self):
        z = self.top()
        bent(self.dark, [(0, 0, R * (z - 0.05)), (0, 0, R * (z + 0.42))], [R * 0.05, R * 0.05], self.head)  # fmt: skip
        egg(material("glow_lamp", linear([255, 92, 80]), 0.3, 0.8), (0, 0, R * (z + 0.5)), (R * 0.14,) * 3, self.head)  # fmt: skip

    def horns_sprout(self):
        z = self.top()
        green = self.dark if self.b["dark"][1] > max(self.b["dark"][0], self.b["dark"][2]) else material("leaf", linear([96, 170, 74]), 0.6)  # fmt: skip
        bent(green, [(0, 0, R * (z - 0.1)), (0, 0, R * (z + 0.25))], [R * 0.05, R * 0.04], self.head)  # fmt: skip
        for s, _lr in self.both():
            egg(green, (0, s * R * 0.26, R * (z + 0.36)), (R * 0.12, R * 0.28, R * 0.1), self.head, (s * 0.45, 0, 0))  # fmt: skip

    def horns_comb(self):
        red = material("comb", linear([222, 58, 48]), 0.6)
        for x, z in ((0.4, 0.98), (0.05, 1.12), (-0.3, 0.98)):
            egg(red, (R * x, 0, R * z), (R * 0.22, R * 0.1, R * 0.26), self.head)

    def horns_flower(self):
        self.blossom(V((R * 0.35, R * 0.55, R * 0.85)), 0.3)

    def blossom(self, at, size):
        for k in range(5):
            a = k * 2 * math.pi / 5
            egg(self.dark, at + V((0, math.cos(a), math.sin(a))) * R * size * 0.6, (R * 0.06, R * size * 0.45, R * size * 0.45), self.head)  # fmt: skip
        egg(self.second, at + V((R * 0.05, 0, 0)), (R * 0.07, R * size * 0.3, R * size * 0.3), self.head)  # fmt: skip

    def horns_flame(self):
        hot = material("glow_flame", linear(self.b["second"]), 0.5, 0.9)
        for y, tall in ((-0.4, 0.55), (0.0, 0.9), (0.4, 0.6)):
            spike(R * 0.22, R * 0.02, R * tall, (-R * 0.05, R * y, R * (self.top(y) + tall * 0.3)), hot, self.head, (-y * 0.5, 0, 0))  # fmt: skip

    # the muzzles; the mouth of the face lies on them

    def nose(self, m, z, size, out=0.0):
        way = V((1, 0, z)).normalized()
        r = being.surface(self.b["head"], self.b["muzzle"], way) + out
        return egg(m, way * R * r, (R * size[0], R * size[1], R * size[2]), self.head)

    def soft_muzzle(self):
        (x, z), size = being.muzzle_of(self.b["muzzle"])
        egg(self.second, (R * x, 0, R * z), [R * v for v in size], self.head, name="muzzle")  # fmt: skip

    def muzzle_short(self):
        self.soft_muzzle()
        self.nose(self.dark if self.b["ears"] != "rabbit" else material("nose", linear([240, 130, 140])), -0.17, (0.07, 0.11, 0.075))  # fmt: skip

    def muzzle_long(self):
        self.soft_muzzle()
        self.nose(self.ink, -0.13, (0.1, 0.13, 0.1))

    def muzzle_snout(self):
        self.soft_muzzle()
        for s, _lr in self.both():
            egg(self.dark, (R * 1.22, s * R * 0.2, -R * 0.2), (R * 0.05, R * 0.05, R * 0.04), self.head)  # fmt: skip

    def muzzle_pig(self):
        self.soft_muzzle()
        for s, _lr in self.both():
            egg(self.dark, (R * 1.12, s * R * 0.2, -R * 0.2), (R * 0.05, R * 0.06, R * 0.08), self.head)  # fmt: skip

    def muzzle_nose(self):
        at = self.at(0, -0.24)
        egg(self.skin, at, (R * 0.2, R * 0.17, R * 0.16), self.head)

    def muzzle_beak(self):
        m = self.dark
        at = self.at(0, -0.32)
        spike(R * 0.27, R * 0.02, R * 0.62, at + V((R * 0.2, 0, 0)), m, self.head, (0, math.pi / 2 + 0.12, 0))  # fmt: skip
        self.make_jaw(at + V((-R * 0.02, 0, -R * 0.14)), lambda j: spike(R * 0.18, R * 0.02, R * 0.46, (R * 0.18, 0, 0), m, j, (0, math.pi / 2, 0)))  # fmt: skip

    def muzzle_bill(self):
        m = self.dark
        at = self.at(0, -0.36)
        egg(m, at + V((R * 0.16, 0, 0)), (R * 0.42, R * 0.34, R * 0.09), self.head, (0, -0.1, 0))  # fmt: skip
        self.make_jaw(at + V((0, 0, -R * 0.08)), lambda j: egg(m, (R * 0.14, 0, 0), (R * 0.34, R * 0.28, R * 0.06), j))  # fmt: skip

    def make_jaw(self, at, build):
        self.jaw = empty("jaw")
        self.jaw.parent, self.jaw.location = self.head, at
        build(self.jaw)
        self.moving.append(self.jaw)

    def muzzle_trunk(self):
        self.trunk = [ball(R * (0.25 - 0.022 * j), self.skin, name=f"trunk{j}") for j in range(8)]  # fmt: skip
        for o in self.trunk:
            o.parent = self.head
        self.moving += self.trunk

    def muzzle_grille(self):
        for y in (-0.2, 0.0, 0.2):
            o = cube(self.at(y, -0.78, 0.005), (0.008, R * 0.1, R * 0.05), self.dark, 0.002, "grille")  # fmt: skip
            o.parent = self.head

    # the marks

    def spot(self, m, y, z, size, over=0.004, head=None):
        o = egg(m, self.at(y, z, over), (0.004, R * size[0], R * size[1]), self.head)
        a, b = self.at(y + 0.02, z), self.at(y - 0.02, z)
        c, d = self.at(y, z + 0.02), self.at(y, z - 0.02)
        n = (a - b).cross(c - d).normalized()
        o.rotation_euler = (0, -math.asin(max(-1, min(1, n.z))), math.atan2(n.y, n.x))
        return o

    def marks_stripes(self):
        for y, z, turn in ((0, 0.78, 0), (0.24, 0.72, 0.25), (-0.24, 0.72, -0.25)):
            self.spot(self.mark, y, z, (0.055, 0.17))
        for s, _lr in self.both():
            egg(self.mark, (R * 0.05, s * R * 0.99, -R * 0.3), (R * 0.3, R * 0.02, R * 0.045), self.head)  # fmt: skip

    def marks_spots(self):
        for y, z, r in ((0.5, 0.62, 0.16), (-0.35, 0.78, 0.11), (-0.66, 0.35, 0.1), (0.2, 0.88, 0.08)):  # fmt: skip
            self.spot(self.mark, y, z, (r, r * 0.9))

    def marks_scales(self):
        for j, z in enumerate((0.52, 0.68, 0.82)):
            for k in range(-2 + j // 2, 3 - j // 2):
                self.spot(self.mark, (k + 0.5 * (j % 2)) * 0.2, z, (0.075, 0.045))

    def marks_seams(self):
        """A thin line over the head."""
        for i in range(15):
            a = 0.62 + i * 0.13
            way = V((math.cos(a), 0, math.sin(a)))
            r = R * being.out_to(self.b["head"], *way)
            egg(
                self.dark,
                way * (r + 0.001),
                (0.004, 0.0035, 0.02),
                self.head,
                (0, -a, 0),
            )

    def marks_circuit(self):
        lit = material("glow_line", linear(self.b["dark"]), 0.4, 0.7)
        for s, _lr in self.both():
            self.spot(lit, s * 0.62, 0.42, (0.05, 0.05))
            self.spot(lit, s * 0.62, 0.54, (0.014, 0.12))
            self.spot(lit, s * 0.52, 0.65, (0.1, 0.014))

    def marks_stitches(self):
        for i in range(5):
            y = 0.28 + 0.09 * i
            self.spot(self.ink, y, 0.6 - 0.05 * i, (0.055, 0.012))
            self.spot(self.ink, y, 0.6 - 0.05 * i, (0.012, 0.055))

    def marks_cracks(self):
        for a, b in (((0.3, 0.86), (0.36, 0.7)), ((0.36, 0.7), (0.26, 0.6)), ((0.26, 0.6), (0.34, 0.48)), ((-0.7, 0.2), (-0.62, 0.34))):  # fmt: skip
            o = rod(0.0045, self.ink)
            between(o, self.at(*a, 0.004), self.at(*b, 0.004))
            o.parent = self.head

    def marks_patch(self):
        if self.b["head"] == "triangle":  # seaweed around rice
            self.painted(self.mark, lambda y, z: abs(y) < 0.4 and -0.98 < z < -0.6, (0, -0.8))  # fmt: skip
            return
        for s in (1, -1):
            self.painted(self.mark, lambda y, z, s=s: ((y - 0.34 * s) / 0.24) ** 2 + ((z + 0.17) / 0.31) ** 2 < 1, (0.34 * s, -0.17))  # fmt: skip

    def marks_bones(self):
        for s in (1, -1):
            self.spot(self.ink, s * 0.32, -0.13, (0.2, 0.23), 0.001).scale.x = 0.0025
            self.spot(self.ink, s * 0.035, -0.31, (0.03, 0.055), 0.002)

    # and the rest

    def with_halo(self):
        import bpy

        bpy.ops.mesh.primitive_torus_add(major_radius=R * 0.72, minor_radius=R * 0.06)
        o = bpy.context.object
        o.name = "halo"
        o.data.materials.append(material("glow_halo", linear([255, 214, 90]), 0.3, 1.1))
        bpy.ops.object.shade_smooth()
        o.parent, o.location, o.rotation_euler = self.head, (-R * 0.1, 0, R * 1.5), (0, -0.15, 0)  # fmt: skip

    def fang(self, y, z, tall, up=False):
        way = V((1, y, z)).normalized()
        at = way * R * being.surface(self.b["head"], self.b["muzzle"], way)
        spike(R * 0.055, R * 0.005, R * tall, at + V((R * 0.02, 0, 0)), self.white, self.head, (0 if up else math.pi, 0, 0))  # fmt: skip

    def with_fangs(self):
        for s in (1, -1):
            self.fang(s * 0.17, -0.6, 0.17)

    def with_tusks(self):
        long = self.b["muzzle"] == "trunk"
        for s in (1, -1):
            if long:
                bent(self.white, [(R * 0.8, s * R * 0.4, -R * 0.5), (R * 1.1, s * R * 0.46, -R * 0.75), (R * 1.35, s * R * 0.42, -R * 0.68)], [R * 0.09, R * 0.07, R * 0.03], self.head)  # fmt: skip
            else:
                self.fang(s * 0.3, -0.52, 0.24, True)

    def with_third_eye(self):
        self.spot(self.white, 0, 0.45, (0.15, 0.1))
        self.spot(self.ink, 0, 0.45, (0.065, 0.085), 0.02)

    def with_bolts(self):
        for s, _lr in self.both():
            r = being.out_to(self.b["head"], 0, s, 0)
            spike(R * 0.18, R * 0.18, R * 0.16, (0, s * R * (r + 0.05), -R * 0.05), self.dark, self.head, (math.pi / 2, 0, 0))  # fmt: skip

    def with_visor(self):
        red = material("glow_eye", linear([255, 70, 60]), 0.3, 1.2)
        self.spot(self.dark, -0.32, -0.13, (0.27, 0.27), 0.0)
        self.spot(red, -0.32, -0.13, (0.1, 0.1), 0.04)
        for k in range(4):
            a = 0.5 + k * 0.5
            egg(self.dark, (R * math.cos(a) * 0.98, -R * 0.5, R * math.sin(a) * 0.88), (0.012, 0.012, R * 0.16), self.head, (0, -a, 0))  # fmt: skip

    def with_gills(self):
        for s, _lr in self.both():
            for k in range(3):
                egg(self.dark, (-R * (0.1 + 0.16 * k), s * R * 0.975, -R * 0.2), (R * 0.025, R * 0.03, R * 0.17), self.head)  # fmt: skip

    def with_whiskers(self):
        for s, _lr in self.both():
            for z in (-0.36, -0.48):
                bent(self.ink, [(R * 0.86, s * R * 0.42, R * z), (R * 0.78, s * R * 1.18, R * (z * 1.35 + 0.16))], [0.004, 0.003], self.head)  # fmt: skip

    def with_beard(self):
        for y, z, r in ((0, -1.02, 0.36), (0.36, -0.86, 0.3), (-0.36, -0.86, 0.3), (0.66, -0.6, 0.24), (-0.66, -0.6, 0.24), (0, -1.36, 0.2)):  # fmt: skip
            x = math.sqrt(max(0.05, 1.05 - y * y - min(1.0, z * z) * 0.8))
            egg(self.dark, (R * x * 0.72, R * y, R * z), (R * r * 0.7, R * r, R * r), self.head)  # fmt: skip

    def with_mane(self):
        if self.b["tail"] == "horse" and self.b["under"] == "quad":  # along the neck
            for i in range(7):
                a = 0.9 + i * 0.36
                egg(self.dark, (R * 1.04 * math.cos(a), 0, R * 1.04 * math.sin(a)), (R * 0.22, R * 0.15, R * 0.3), self.head, (0, math.pi / 2 - a, 0))  # fmt: skip
            return
        for i in range(14):
            a = i * 2 * math.pi / 14
            egg(self.dark, (-R * 0.22, R * 1.0 * math.cos(a), R * 1.0 * math.sin(a)), (R * 0.3, R * 0.33, R * 0.33), self.head)  # fmt: skip

    def with_petals(self):
        for i in range(10):
            a = i * 2 * math.pi / 10
            way = V((0, math.cos(a), math.sin(a)))
            egg(self.dark, way * R * 1.28 + V((-R * 0.12, 0, 0)), (R * 0.1, R * 0.44, R * 0.3), self.head, (a, 0, 0))  # fmt: skip

    def with_cap(self):
        def build(bm):
            bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1)
            for v in bm.verts:
                if v.co.z < 0:
                    v.co.z *= 0.22

        o = put(faces.mesh_of("cap", self.dark, build), (0, 0, R * 0.5), "cap")
        o.scale, o.parent = (R * 1.45, R * 1.45, R * 0.95), self.head
        for a, up, r in ((0.2, 0.75, 0.2), (-0.7, 0.55, 0.15), (0.95, 0.45, 0.17), (0.0, 0.3, 0.12), (2.4, 0.6, 0.2), (3.6, 0.5, 0.18)):  # fmt: skip
            flat = math.sqrt(1 - up * up)
            egg(self.white, (R * 1.45 * flat * math.cos(a), R * 1.45 * flat * math.sin(a), R * (0.5 + 0.95 * up)), (R * r, R * r, R * r * 0.7), self.head)  # fmt: skip

    def with_crystal(self):
        lit = material("glow_crystal", linear(self.b["dark"]), 0.2, 0.7)
        spike(R * 0.12, R * 0.01, R * 0.34, self.at(0, 0.62, 0.1), lit, self.head, (0, 0.6, 0))  # fmt: skip

    def with_aura(self):
        m = material("glow_aura", linear(self.b["second"]), 1.0, 0.6)
        m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.16
        o = egg(m, (-R * 0.55, 0, R * 0.1), (R * 0.2, R * 1.75, R * 1.75), self.head, name="aura")  # fmt: skip
        o.visible_shadow = False

    def with_orbit(self):
        self.ring = empty("orbit")
        lit = material("glow_orbit", linear(self.b["dark"]), 0.3, 0.6)
        for k in range(5):
            a = k * 2 * math.pi / 5
            egg(lit, (R * 1.55 * math.cos(a), R * 1.55 * math.sin(a), 0), (R * 0.1,) * 3, self.ring)  # fmt: skip
        self.ring.parent = self.head
        self.moving.append(self.ring)

    def with_strings(self):
        line = material("ink_string", (0.35, 0.33, 0.3), 0.8)
        for y in (0.5, -0.5):
            bent(line, [(0, R * y, R * 0.85), (0, R * y * 0.5, R * 6)], [0.004, 0.004], self.head, "ink_string")  # fmt: skip

    def painted(self, m, inside, middle=(0.0, 0.0), over=1.002):
        """A skin over the part of the head where inside(left, up) is true, seen from its middle; it bends with
        the head."""

        def edge(a):
            """How far the edge is from the middle that way."""
            far = 0.0
            while far < 1.2 and inside(middle[0] + far * math.cos(a), middle[1] + far * math.sin(a)):  # fmt: skip
                far += 0.01
            return far

        def build(bm):
            n, rings = 72, 14
            row = [edge(2 * math.pi * k / n) for k in range(n)]
            # soft corners, and no steps
            row = [(row[k - 1] + 2 * row[k] + row[(k + 1) % n]) / 4 for k in range(n)]
            last = [bm.verts.new(self.at(*middle) * over)] * n
            for ring in range(1, rings + 1):
                now = []
                for k, far in enumerate(row):
                    a, r = 2 * math.pi * k / n, far * ring / rings
                    now.append(bm.verts.new(self.at(middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)) * over))  # fmt: skip
                for k in range(n):
                    j = (k + 1) % n
                    corners = [last[k], now[k], now[j], last[j]]
                    bm.faces.new(corners if ring > 1 else corners[:3])
                last = now

        o = put(faces.mesh_of("painted", m, build), name="painted")
        o.parent = self.head
        return o

    def with_pale_face(self):
        def face(y, z):
            eyes = ((abs(y) - 0.3) / 0.36) ** 2 + ((z + 0.08) / 0.4) ** 2 < 1
            return eyes or (y / 0.52) ** 2 + ((z + 0.42) / 0.36) ** 2 < 1

        self.painted(
            material("blush_face", linear(self.b["second"]), 0.8), face, (0, -0.2)
        )

    # ---------- what it stands on ----------

    def under(self):
        b, s = self.b, being.SHAPE[self.b["under"]]
        self.trunk_at, self.legs, self.balls, self.wheels = None, [], [], []
        kind, (long, wide, high) = b["under"], s["half"]
        if kind == "two" and b["arms"]:
            return
        body = kind in ("quad", "hexa", "octo", "bird", "slime", "wheels") or (kind in ("two", "fish") and not b["arms"])  # fmt: skip
        if body:
            t = self.trunk_at = empty("trunk")
            self.moving.append(t)
            if kind == "wheels":
                self.cart(t, long, wide, high)
            else:
                egg(self.skin, (0, 0, 0), (long, wide, high), t)  # fmt: skip
            if kind == "quad":
                egg(self.skin, (long * 0.5, 0, high * 0.12), (long * 0.5, wide * 1.02, high * 1.0), t)  # fmt: skip
                egg(self.second, (long * 0.58, 0, -high * 0.3), (long * 0.42, wide * 0.78, high * 0.76), t)  # fmt: skip
            if kind in ("bird", "two", "fish"):
                egg(self.second, (long * 0.3, 0, -high * 0.12), (long * 0.76, wide * 0.8, high * 0.84), t)  # fmt: skip
            if kind == "fish":
                for side in (1, -1):
                    egg(self.dark, (long * 0.1, side * wide * 1.2, -high * 0.2), (0.12, 0.09, 0.03), t, (side * 0.5, 0, side * -0.7))  # fmt: skip
                egg(self.dark, (-0.05, 0, high * 1.05), (0.17, 0.02, 0.13), t, (0, -0.4, 0))  # fmt: skip
            if kind in ("hexa", "octo"):
                big = 1.1 if kind == "octo" else 1.0
                egg(self.skin, (-long * 1.5, 0, high * 0.3), (0.34 * big, 0.28 * big, 0.27 * big), t)  # fmt: skip
                self.banded(t, (-long * 1.5, 0, high * 0.3), (0.34 * big, 0.28 * big, 0.27 * big))  # fmt: skip
            elif kind in ("quad", "bird", "fish"):
                self.banded(t, (0, 0, 0), (long, wide, high))
            if (
                b["ears"] == "none" and kind == "quad" and b["marks"] == "scales"
            ):  # a shell
                egg(self.dark, (-0.04, 0, high * 0.45), (long * 0.95, wide * 1.35, high * 0.95), t)  # fmt: skip
            self.neck = rod(0.13 if kind != "slime" else 0.3, self.skin, "being_neck")
            self.moving.append(self.neck)
            self.neck.hide_render = kind == "slime" or (b["arms"] and kind != "wheels")
        for _ in range(s["legs"] if kind != "two" else 0):
            thick = {"quad": 0.075, "bird": 0.028, "many": 0.03}.get(kind, 0.032)
            m = self.dark if kind == "bird" else self.skin if kind == "quad" else self.dark  # fmt: skip
            jointed = kind in ("hexa", "octo")
            row = (rod(thick, m), rod(thick * 0.8, m) if jointed else None, ball(thick * 1.03, m), egg(m if kind != "quad" else self.second, (0, 0, 0), (thick * 1.5, thick * 1.2, thick * 0.8) if kind != "bird" else (0.09, 0.07, 0.022), None), thick)  # fmt: skip
            self.legs.append(row)
            self.moving += [o for o in row[:4] if o]
        rows = being.chain(kind, being.moves.body(), {"head": [0, 0, 1], "bob": 0, "move": 0, "raised": [0, 0]}, 0, 0, b["arms"])  # fmt: skip
        for i, (_x, _y, _z, r) in enumerate(rows):
            if kind == "blocks":
                o = cube((0, 0, 0), (r * 1.9,) * 3, (self.skin, self.second, self.dark)[i % 3], 0.02, f"block{i}")  # fmt: skip
            else:
                m = self.second if (kind == "snake" and i % 4 == 3) or (kind == "many" and i % 2) else self.dark if kind == "plant" else self.skin  # fmt: skip
                if kind == "fish":
                    m = self.second
                o = ball(r, m, name=f"chain{i}")
            self.balls.append(o)
        self.moving += self.balls
        if kind == "plant":
            pot = self.trunk_at = empty("trunk")
            clay = material("pot", linear([190, 104, 66]), 0.8)
            spike(0.19, 0.27, 0.36, (0, 0, 0), clay, pot)
            spike(0.29, 0.29, 0.07, (0, 0, 0.18), clay, pot)
            egg(material("soil", linear([84, 58, 42]), 0.9), (0, 0, 0.19), (0.25, 0.25, 0.05), pot)  # fmt: skip
            self.moving.append(pot)

    def banded(self, t, at, size):
        """The marks of the head, on the body too."""
        kind = self.b["marks"]
        if kind == "stripes":
            for k in (-0.5, 0.0, 0.5):
                wide = math.sqrt(1 - k * k)
                egg(self.mark, (at[0] + k * size[0], at[1], at[2] + 0.004), (size[0] * 0.09, size[1] * wide * 1.02, size[2] * wide * 1.02), t)  # fmt: skip
        elif kind == "spots":
            for x, y, z, r in ((-0.4, 0.7, 0.5, 0.1), (0.2, 0.8, 0.45, 0.08), (-0.1, -0.75, 0.55, 0.11), (0.35, -0.8, 0.3, 0.07), (-0.6, -0.55, 0.45, 0.07), (0.0, 0.1, 0.99, 0.09)):  # fmt: skip
                n = V((x, y, z)).normalized()
                egg(self.mark, [a + v * s * 0.96 for a, v, s in zip(at, n, size)], (r, r, r * 0.6), t, V(n).to_track_quat("Z", "Y").to_euler())  # fmt: skip

    def cart(self, t, long, wide, high):
        cube((0, 0, 0), (long * 2, wide * 2, high * 1.7), self.skin, 0.06).parent = t
        cube((long * 0.98, 0, -0.03), (0.05, wide * 1.7, high * 0.7), self.dark, 0.02).parent = t  # fmt: skip
        lit = material("glow_lights", linear([255, 240, 180]), 0.3, 0.9)
        rubber = material("tyre", (0.02, 0.02, 0.024), 0.8)
        for s in (1, -1):
            egg(lit, (long * 1.02, s * wide * 0.7, 0.05), (0.03, 0.055, 0.055), t)
        for x in (0.62, -0.62):
            for s in (1, -1):
                w = empty("wheel")
                w.parent, w.location = t, (long * x, s * wide * 1.02, -0.22)
                spike(0.17, 0.17, 0.11, (0, 0, 0), rubber, w, (math.pi / 2, 0, 0))
                spike(0.09, 0.09, 0.13, (0, 0, 0), self.second, w, (math.pi / 2, 0, 0))
                cube((0, 0, 0), (0.15, 0.135, 0.03), self.dark).parent = w
                self.wheels.append(w)
        self.moving += self.wheels

    def make_tail(self, kind):
        size = {"cat": (14, 0.047, 0.045), "fox": (8, 0.05, 0.05), "dog": (7, 0.05, 0.03), "lizard": (13, 0.09, 0.032), "dragon": (10, 0.13, 0.03), "devil": (14, 0.046, 0.045), "horse": (7, 0.05, 0.05), "monkey": (16, 0.046, 0.045)}  # fmt: skip
        m = self.dark if kind == "horse" else self.skin
        if kind in ("rabbit", "feathers", "fish"):
            t = empty("tail")
            if kind == "rabbit":
                egg(self.second, (0, 0, 0), (0.09, 0.09, 0.09), t)
            elif kind == "feathers":
                for j in range(5):
                    egg(self.dark if j % 2 else self.skin, (-0.14, (j - 2) * 0.05, 0.05 + 0.01 * abs(j - 2)), (0.2, 0.035, 0.05), t, (0, 0.5, (j - 2) * -0.2))  # fmt: skip
            else:
                for s in (1, -1):
                    egg(self.dark, (-0.13, 0, s * 0.13), (0.2, 0.025, 0.09), t, (0, s * 0.75, 0))  # fmt: skip
            self.tail_end = t
            self.moving.append(t)
            return
        n, a, b = size[kind]
        for i in range(n):
            q = i / (n - 1)
            r = a + (b - a) * q
            if kind == "fox":
                r = 0.04 + 0.1 * math.sin(math.pi * min(1.0, q * 0.95 + 0.05)) ** 0.8
            end = kind == "fox" and q > 0.72
            self.tail.append(ball(r, self.second if end else m, name=f"tail{i}"))
        if kind == "devil":
            self.tail_end = empty("tail_end")
            spike(0.075, 0.004, 0.15, (0, 0, 0.05), self.skin, self.tail_end, flat=0.4)
        if kind == "dragon":
            self.tail_end = empty("tail_end")
            spike(0.1, 0.004, 0.2, (0, 0, 0.05), self.dark, self.tail_end, flat=0.4)
        self.moving += [*self.tail, *([self.tail_end] if self.tail_end else [])]

    def make_wings(self, kind):
        if self.b["under"] in ("bird",) and kind == "feather":
            kind = "folded"
        for s, lr in self.both():
            w = empty(f"wing_{lr}")
            if kind == "feather":
                for j in range(6):
                    a, long = 0.95 - 0.33 * j, 0.62 - 0.07 * j
                    way = V((0, s * math.cos(a), math.sin(a)))
                    egg(self.second if j % 2 else self.white, way * long * 0.55, (0.03, long * 0.55, 0.085), w, (s * a if s > 0 else -a, 0, 0))  # fmt: skip
            elif kind == "folded":
                for j in range(3):
                    egg((self.skin, self.dark, self.skin)[j], (-0.05 * j, s * 0.03 * j, -0.05 * j - 0.04), (0.26 - 0.03 * j, 0.05, 0.16 - 0.02 * j), w)  # fmt: skip
            elif kind == "insect":
                m = material(f"wing_{lr}", linear(self.b["second"]), 0.2)
                m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.7
                for a, long, wide in ((0.6, 0.62, 0.2), (-0.45, 0.42, 0.15)):
                    way = V((0, s * math.cos(a), math.sin(a)))
                    egg(m, way * long * 0.6, (0.012, long * 0.6, wide), w, (s * a, 0, 0))  # fmt: skip
                    egg(self.dark, way * long * 0.85, (0.016, long * 0.18, wide * 0.45), w, (s * a, 0, 0))  # fmt: skip
            elif kind == "energy":
                lit = material(f"glow_wing_{lr}", linear(self.b["second"]), 0.3, 0.8)
                for a, long in ((1.0, 0.75), (0.55, 0.85), (0.1, 0.7), (-0.35, 0.5)):
                    way = V((0, s * math.cos(a), math.sin(a)))
                    egg(lit, way * long * 0.62, (0.012, long * 0.42, 0.035), w, (s * a, 0, 0))  # fmt: skip
            else:  # of a bat
                tips = [(0.0, 0.0), (0.2, 0.42), (0.42, 0.62), (0.95, 0.5), (0.78, 0.2), (0.72, -0.12), (0.52, 0.02), (0.4, -0.26), (0.26, -0.04), (0.1, -0.22)]  # fmt: skip
                o = flat_shape(f"web_{lr}", self.dark, [(s * y, z) for y, z in tips], 0.014)  # fmt: skip
                o.parent = w
                for j in (3, 5, 7):
                    bent(self.skin, [(0, s * 0.42, 0.62), (0, s * tips[j][0], tips[j][1])], [0.018, 0.01], w)  # fmt: skip
                bent(self.skin, [(0, 0, 0), (0, s * 0.42, 0.62)], [0.028, 0.024], w)
            self.wings.append((s, w))
            self.moving.append(w)

    # ---------- every drawing ----------

    def put(self, p, world, f, s, yaw, h, c, spine, flip, go):
        """Everything but the head, which it gives back: where it is, or None when it is on its neck."""
        b, t = self.b, p.get("t", 0.0)
        now = self.now = being.frame(b, p, t, go)
        kind = b["under"]
        body = V(world(now["body"]))
        ahead = Quaternion(UP, yaw) @ Quaternion((0, 1, 0), -now["pitch"])
        if self.trunk_at:
            o = self.trunk_at
            o.location = body if kind != "plant" else V(world((0, 0, 0.2 + now["bob"])))
            o.rotation_mode = "QUATERNION"
            o.rotation_quaternion = ahead if kind != "plant" else Quaternion(UP, yaw)
            if kind == "slime":
                k = 1 + 0.9 * (now["bob"] - 0.05) * now["move"]
                o.scale = (1 / math.sqrt(k), 1 / math.sqrt(k), k)
            for w in self.wheels:
                w.rotation_euler = (0, go / 0.17, 0)
        for (up, low, top, paw, thick), (hip, foot) in zip(self.legs, now["legs"]):
            hip, foot = V(world(hip)), V(world(foot)) + UP * thick * 0.8
            if low:  # the knees of an insect are above its body
                knee = (hip + foot) / 2 + UP * 0.24
                between(up, hip, knee)
                between(low, knee, foot)
                top.location = knee
            else:
                between(up, hip, foot)
                top.location = hip
            paw.location, paw.rotation_euler = foot + f * thick * 0.4, (0, 0, yaw)
        for o, (x, y, z, _r) in zip(self.balls, now["chain"]):
            o.location = world((x, y, z))
            if kind == "blocks":
                o.rotation_euler = (0, 0, yaw + 0.25 * math.sin(t * 0.9 + z * 5))
        head = V(world(now["head"])) if now["head"] else None
        if head is not None and self.trunk_at and kind != "plant":
            base = body + f * (being.SHAPE[kind]["half"][0] * 0.62 if kind == "quad" else 0.0) + UP * 0.06  # fmt: skip
            between(self.neck, base, head)
        if kind == "wheels" and b["arms"]:
            between(self.neck, body, h + UP * 0.02)
        # the tail and the wings grow out of the body, or out of the back of a person
        two = kind == "two" and b["arms"]
        if two or b["arms"] and kind != "quad":
            back, high, side = h - f * 0.07 + UP * 0.02, c + spine * 0.02 - f * 0.1, 0.05  # fmt: skip
        else:
            half = being.SHAPE[kind]["half"]
            back = body + ahead @ V((-half[0] * 0.95, 0, half[2] * 0.25))
            high = body + ahead @ V((0.05 if kind != "bird" else 0.0, 0, half[2] * (0.75 if kind != "bird" else 0.1)))  # fmt: skip
            side = half[1] * (0.6 if kind != "bird" else 0.98)
            if kind in ("hexa", "octo"):
                back = body + ahead @ V((-half[0] * 2.4, 0, 0.08))
        if kind == "fish" and b["arms"]:
            back = V(world(now["chain"][-1][:3]))
        if kind in ("snake", "many", "ghost") and now["chain"]:
            back = V(world(now["chain"][-1][:3]))
        self.put_tail(p, back, f, s, yaw, t, two)
        for sign, o in self.wings:
            sign *= flip
            o.location = high + s * sign * side
            o.rotation_mode = "QUATERNION"
            turn = sign * now["beat"] * (1.0 if b["wings"] != "insect" else 1.4)
            o.rotation_quaternion = Quaternion(UP, yaw) @ Quaternion((0, 0, 1), -sign * (0.5 if flip * sign > 0 or True else 0)) @ Quaternion((1, 0, 0), turn)  # fmt: skip
        if hasattr(self, "ring"):
            self.ring.rotation_euler = (0.35 + 0.1 * math.sin(t), 0.1, t * 1.3)
        if hasattr(self, "trunk"):
            self.put_trunk(p, t)
        return head

    def put_tail(self, p, root, f, s, yaw, t, two):
        kind, n = self.b["tail"], len(self.tail)
        glad = 0.4 + 0.6 * self.now["move"] + 0.5 * max(self.now["raised"])
        wag = math.sin(t * (11 if kind == "dog" else 2.6)) * glad
        long, rise = {"cat": (0.34, 0.42), "fox": (0.42, 0.2), "dog": (0.24, 0.24), "lizard": (0.55, -0.42), "dragon": (0.7, -0.3), "devil": (0.42, 0.12), "horse": (0.2, -0.42), "monkey": (0.4, 0.36)}.get(kind, (0.1, 0))  # fmt: skip
        last = root
        for i, o in enumerate(self.tail):
            q = i / (n - 1)
            curl = 0.16 * math.sin(q * 5) if kind in ("cat", "monkey", "devil") else 0.0
            up = rise * q**1.3 + curl * q
            at = root - f * long * math.sin(q * 1.5) + s * 0.17 * wag * q**1.4 + UP * up
            if kind in ("lizard", "dragon"):
                at.z = max(at.z, 0.05)
            last, before = V(at), last
            last.z = max(0.04, last.z)
            o.location = last
        if self.tail_end:
            o = self.tail_end
            o.location = last
            if self.tail:
                o.rotation_mode = "QUATERNION"
                o.rotation_quaternion = (last - before).to_track_quat("Z", "Y")
            else:
                o.rotation_euler = (0, 0, yaw + 0.3 * wag)

    def put_trunk(self, p, t):
        up = max(self.now["raised"])
        for i, o in enumerate(self.trunk):
            q = i / 7
            curl = 0.35 + 1.5 * up
            o.location = (R * (0.92 + 0.5 * q * curl), 0.05 * math.sin(t * 1.8) * q, R * (-0.25 - 1.3 * q + 1.55 * q * q * curl))  # fmt: skip

    def feel(self, face):
        """The beak goes with the words."""
        if self.jaw:
            gape = dict(zip(feel.NAMES, face))["gape"]
            self.jaw.rotation_euler = (0, 0.08 + 0.62 * max(0.0, min(1.0, gape)), 0)

    def carries(self, head, f, s):
        """Where something is held without hands: at the mouth. (its left, its right)"""
        big = self.man.size[2] / self.man.size[1]
        at = head + f * R * big * 1.0 - UP * R * big * 0.75
        return at + s * 0.05, at - s * 0.05
