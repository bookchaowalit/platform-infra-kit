"""What makes a character of prod ai stickman frightening (a part of prod_stickman_blend.py, which runs inside
Blender): other eyes and another mouth on the simple face, and what hangs, sits or runs over a face. What there is and
how big it is, is in prod_stickman_being.py. The head looks along x, its left is y."""

import itertools
import math

import bmesh
import prod_stickman_being as beings
import prod_stickman_face as faces
from mathutils import Vector as V
from prod_stickman_stage import ball, between, linear, material, put, rod, shape

R = faces.SKULL
NONE = (0.001,) * 3


class Eyes:
    """The eyes of being: {eyes: ..}, in the place of the two dark dots. face: the simple Face that has made its own."""

    def __init__(self, face, b):
        self.b, self.row = b, beings.EYES[b["eyes"]]
        lit = b.get("eye_color")
        ground, dot = self.row.get("ground"), self.row.get("dot_color")
        if lit and self.row.get("tints") == "ground":
            ground = lit
        elif lit:
            dot = lit
        # these names have no line around them, and keep their colour in the dark
        self.ground = material("glint_ground", linear(ground), 0.4, self.row.get("shines", 0.0)) if ground else None  # fmt: skip
        self.dot = material("glow_eye", linear(dot), 0.3, 1.2) if dot else None
        self.thread = []
        for side, _at, own, _shine, _love, _arch, _lid, _brow, _cheek, _rim, back in face.eyes:  # fmt: skip
            for o, m in ((back, self.ground), (own, self.dot)):
                if m:
                    o.data = o.data.copy()
                    o.data.materials[0] = m
            if b["eyes"] == "button":  # sewn on with a cross
                pale = material("glint_thread", linear([226, 220, 205]), 0.8)
                for turn in (0.78, -0.78):
                    o = put(shape("cube", pale, (0.006, 0.036, 0.007)))
                    o.parent, o.location = back.parent, back.location * 1.03
                    o.rotation_euler = (turn + 0.12 * side, *back.rotation_euler[1:])
                    self.thread.append(o)

    def put(self, face, x, shut):
        row = self.row
        closed = shut > 0.72 and row.get("shuts", True)
        wide, high = row.get("size", (0.0, 0.0))
        open_ = max(0.3, min(1.12, x["open"] / 0.8) * (1 - 0.35 * x["low"]))
        if row.get("shuts", True):
            open_ *= 1 - 0.9 * shut
        else:
            open_ = 1.0
        for _side, _at, own, shine, love, arch, lid, brow, _cheek, rim, back in face.eyes:  # fmt: skip
            for o in (*shine, love, lid):
                o.scale = NONE
            seen = not closed and wide > 0
            rim.scale = (0.004, wide + 0.0075, high * open_ + 0.0075) if seen else NONE
            back.scale = (0.004, wide, high * open_) if seen else NONE
            dot = row.get("dot")
            own.location.z = 0.0
            own.scale = (0.006, dot[0], min(dot[1], high * open_ * 0.92)) if seen and dot else NONE  # fmt: skip
            if not closed:
                arch.scale = NONE
            if not row.get("brow", True):
                brow.scale = NONE


class Maw:
    """The mouth of being: {maw: ..}: numbers for the layers of the mouth, and teeth or stitches on it."""

    def __init__(self, b, skull, head):
        self.kind, self.over = b["maw"], None
        if self.kind in ("ripped", "jagged"):
            m = material("tooth", (0.93, 0.9, 0.8), 0.35)
            self.over = faces.Layer("mouth_fangs", m, skull, 0.0105, self.fangs)
        elif self.kind in ("stitched", "sewn_smile"):
            m = material("ink_thread", (0.02, 0.012, 0.014), 0.8)
            self.over = faces.Layer("mouth_thread", m, skull, 0.0105, self.thread)
        if self.over:
            self.over.o.parent, self.over.o.location.z = head, -0.122

    @staticmethod
    def fangs(bm):
        """Pointed teeth from above and from below: (across, the way down, a bit of width)."""
        n = 11
        for row, (rise, begin) in enumerate(((0.66, 0.0), (0.5, 0.5))):
            for k in range(n - row):
                a = -1 + 2 * (k + begin) / n
                b = a + 2 / n
                gum, tip = (0.0, rise) if row == 0 else (1.0, 1 - rise)
                points = [(a, gum), (b, gum), ((a + b) / 2, tip)]
                bm.faces.new([bm.verts.new((*p, 0)) for p in (points if row else points[::-1])])  # fmt: skip

    @staticmethod
    def thread(bm):
        """Short lines across a mouth that is shut."""
        for k in range(8):
            u = -0.9 + 1.8 * k / 7
            rows = [[bm.verts.new((u, i / 5, d)) for d in (-0.0034, 0.0034)] for i in range(6)]  # fmt: skip
            for p, q in itertools.pairwise(rows):
                bm.faces.new((p[0], q[0], q[1], p[1]))

    def feel(self, x):
        """What the face feels, as such a mouth shows it."""
        x = dict(x)
        if self.kind == "ripped":  # from cheek to cheek, whatever it feels
            x |= {"wide": 2.05 + 0.1 * x["wide"], "curve": 1.75, "gape": 0.3 + 0.55 * x["gape"], "teeth": 0.0, "tongue": 0.0, "skew": 0.0}  # fmt: skip
        elif self.kind == "jagged":
            x |= {"wide": 1.45 * x["wide"], "gape": 0.26 + 0.6 * x["gape"], "teeth": 0.0, "tongue": 0.0}  # fmt: skip
        elif self.kind == "grin":
            x |= {"wide": 1.9, "curve": 1.7, "gape": 0.5 * x["gape"] * (x["gape"] > 0.35), "teeth": 0.0, "skew": 0.0}  # fmt: skip
        elif self.kind == "stitched":
            x |= {"wide": 1.15 + 0.3 * x["wide"], "curve": 0.35 * x["curve"], "gape": 0.0}  # fmt: skip
        elif self.kind == "sewn_smile":
            x |= {"wide": 1.9, "curve": 1.6, "gape": 0.0, "skew": 0.0}
        return x

    def put(self, shapes):
        """shapes: what prod_stickman_feel.mouth() gives."""
        w, c, s, top, low = shapes["hole"]
        if self.kind in ("stitched", "sewn_smile"):
            top, low = 0.017, -0.017
        if self.over:
            for key, v in zip(self.over.keys, (w, c, s, top, low)):
                key.value = v


# ---------- over the face and on the body: methods of Being ----------


def beam(*a, **more):
    import prod_stickman_chibi as chibi

    return chibi.beam(*a, **more)


class Scary:
    """What Being can have more of."""

    def on_face(self, y, z, over=0.0):
        """As at(), but away from the middle of the head on every side."""
        p = self.at(y, z)
        return p + p.normalized() * R * over

    def with_veil(self):
        """Long wet hair over the face; one eye looks out of it."""
        hair = self.man.hair_color
        m = material("hair_veil", linear(hair if hair else self.b["dark"]), 0.35)
        cap = put(
            shape("ball", m, (R * 1.07,) * 3), (-0.022, 0, 0.012), "hair_veil_cap"
        )
        cap.parent = self.head
        n, r = 40, R * 1.1
        for i in range(n):
            turn = -math.pi + 2 * math.pi * i / n
            short = 0.03 < turn < 0.63  # here it looks out
            wave = 0.02 * math.sin(i * 2.4)
            points = [V((r * math.cos(up) * math.cos(turn), r * math.cos(up) * math.sin(turn), r * math.sin(up))) for up in (1.25, 0.95, 0.65, 0.4, 0.2)]  # fmt: skip
            if not short:
                flat = (math.cos(turn), math.sin(turn))
                low = -0.5 - 0.12 * abs(math.sin(i * 1.7))
                points += [V((r * k * flat[0], r * k * flat[1] + wave * q, z)) for q, (k, z) in enumerate(((1.0, -0.02), (0.97, -0.16), (0.9, -0.3), (0.84, -0.42), (0.78, low)))]  # fmt: skip
            o = beam(f"hair_veil{i}", m, points, 0.034 if not short else 0.027, 0.12)
            o.parent = self.head

    def with_hood(self):
        """A deep hood that ends in a point behind."""
        m = material("hood", linear(self.b["dark"]), 0.9)
        rows, around, begin = 16, 48, 0.94

        def build(bm):
            last = None
            for i in range(rows + 1):
                far = begin + (math.pi - begin) * i / rows
                now = []
                for k in range(around):
                    a = 2 * math.pi * k / around
                    way = V((math.cos(far), math.sin(far) * math.cos(a), math.sin(far) * math.sin(a)))  # fmt: skip
                    r = R * (1.2 + 0.1 * (i == 0))
                    if way.z < 0:  # wide where it lies on the shoulders
                        r *= 1 + 0.3 * -way.z
                    if way.z > 0:
                        r *= 1 + 0.5 * max(0.0, -way.x) ** 3 * way.z + 0.1 * way.z**3
                    now.append(bm.verts.new(way * r))
                if last:
                    for k in range(around):
                        j = (k + 1) % around
                        bm.faces.new((last[k], last[j], now[j], now[k]))
                last = now
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

        o = put(faces.mesh_of("hood", m, build), name="hood")
        o.parent = self.head
        thick = o.modifiers.new("thick", "SOLIDIFY")
        thick.thickness, thick.offset = 0.02, -1

    def with_mask(self):
        """A smooth pale mask that smiles with its eyes shut, cracked on one side."""
        m = material("mask", linear(self.b["second"]), 0.35)
        o = self.painted(m, lambda y, z: (y / 0.8) ** 2 + ((z + 0.05) / 0.9) ** 2 < 1, (0, -0.05), 1.075)  # fmt: skip
        thick = o.modifiers.new("thick", "SOLIDIFY")
        thick.thickness, thick.offset = 0.016, -1
        red = material("ink_red", linear([158, 26, 32]), 0.5)
        over = 0.082

        def line(name, m, spots, r, thin=0.35):
            beam(name, m, [self.on_face(y, z, over) for y, z in spots], r, thin).parent = self.head  # fmt: skip

        for s in (1, -1):  # eyes like two thin moons
            line("ink_mask_eye", self.ink, [(s * (0.33 + 0.19 * t), -0.1 + 0.13 * (1 - t * t)) for t in (-1, -0.7, -0.35, 0, 0.35, 0.7, 1)], 0.025, 0.05)  # fmt: skip
        line("ink_mask_mouth", self.ink, [(0.5 * t, -0.66 + 0.3 * t * t) for t in (-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1)], 0.014, 0.05)  # fmt: skip
        for low, high in (
            (-0.52, -0.22),
            (0.14, 0.62),
        ):  # a stroke of paint through one eye
            line("ink_mask_red", red, [(0.33, low + (high - low) * k / 6) for k in range(7)], 0.013, 0.05)  # fmt: skip
        for spots in ([(-0.2, 0.8), (-0.28, 0.6), (-0.2, 0.46), (-0.31, 0.28)], [(-0.28, 0.6), (-0.42, 0.52)]):  # fmt: skip
            line("ink_crack", self.ink, spots, 0.0045)

    def with_scars(self):
        m = material("ink_scar", linear([112, 30, 38]), 0.7)

        def cut(a, b, ticks):
            line = rod(0.0062, m, "ink_scar")
            between(line, self.on_face(*a, 0.006), self.on_face(*b, 0.006))
            line.parent = self.head
            for k in range(ticks):
                q = (k + 0.7) / (ticks + 0.4)
                y, z = a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q
                n = math.hypot(b[0] - a[0], b[1] - a[1])
                dy, dz = -(b[1] - a[1]) / n * 0.065, (b[0] - a[0]) / n * 0.065
                o = rod(0.0042, m, "ink_scar")
                between(o, self.on_face(y - dy, z - dz, 0.007), self.on_face(y + dy, z + dz, 0.007))  # fmt: skip
                o.parent = self.head

        cut((-0.5, 0.42), (-0.56, 0.16), 2)  # above and below its right eye
        cut((-0.52, -0.36), (-0.4, -0.62), 2)

    def with_black_tears(self):
        m = material("ink_tears", (0.012, 0.01, 0.014), 0.25)
        for s in (1, -1):
            for y, low, r in ((0.31, -0.86, 0.0115), (0.41, -0.6, 0.008)):
                spots = [(s * (y + 0.018 * math.sin(k * 1.9 + s)), -0.3 + (low + 0.3) * k / 8) for k in range(9)]  # fmt: skip
                beam("ink_tears", m, [self.on_face(*p, 0.003) for p in spots], r, 0.3).parent = self.head  # fmt: skip

    def with_claws(self):
        if not self.b["arms"]:
            return
        m = material("claw", linear(self.b["dark"]), 0.35)
        self.claws = []
        for i in (0, 1):
            for j in range(4):
                o = put(shape("cone", m, (0.021, 0.002, 1)), name=f"claw_{'lr'[i]}{j}")
                o.rotation_mode = "QUATERNION"
                self.claws.append((i, j, o))
                self.moving.append(o)

    def put_claws(self, f, thin):
        for i, j, o in getattr(self, "claws", ()):
            hand = self.man.hands[i].location
            way = (hand - self.man.joints[f"elbow_{'lr'[i]}"].location).normalized()
            aside = way.cross(f)
            aside = aside.normalized() if aside.length > 0.1 else V((0, 0, 1))
            base = hand + way * 0.035 * thin + aside * (j - 1.5) * 0.034 * thin
            tip = base + (way + aside * (j - 1.5) * 0.12 + f * 0.25).normalized() * (0.2 - 0.02 * abs(j - 1.5))  # fmt: skip
            between(o, base, tip)


__all__ = ["Eyes", "Maw", "Scary", "ball"]
