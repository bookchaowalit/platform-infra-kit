"""The body of prod ai stickman made of boxes, like a figure in a block game (style: block; a part of
prod_stickman_blend.py, which runs inside Blender). It is a design of our own: no parts, marks or faces
of a game. It moves on the same bones as the round one; its clothes are the colours of its boxes, with a
few parts on them. x is forward, y left, z up."""

import bmesh
import bpy
import prod_stickman_clothes as clothes
from mathutils import Matrix
from prod_stickman_stage import ball, cube, empty, linear, material, put

SHOULDER, HIP = 0.232, 0.084  # how far aside an arm and a leg begin
FRONT = 0.212  # where the face is
DEEP, WIDE = 0.19, 0.34  # the chest
ARM, LEG = 0.122, 0.152
GLASSES = (0.092, 0.036, 0.094, 0.262)  # aside, up, radius, ahead
ON_FACE = ("glasses", "sunglasses", "mustache", "blush")
BARE = {"tshirt": 0.7, "polo": 0.7, "dress": 0.55, "vest": 1.02}  # sleeves that end above the elbow  # fmt: skip


def turned(o, a, b, aside):
    """A box from a to b whose y stays with the side of the body, so that it does not spin."""
    up = (b - a).normalized()
    y = aside - up * aside.dot(up)
    y = y.normalized() if y.length > 0.05 else up.orthogonal().normalized()
    o.location = (a + b) / 2
    o.rotation_quaternion = Matrix((y.cross(up), y, up)).transposed().to_quaternion()
    o.scale.z = max((b - a).length, 1e-4)


def box(wide, deep, m, bevel=0.012):
    o = cube((0, 0, 0), (deep, wide, 1), m, bevel)
    o.rotation_mode = "QUATERNION"
    return o


def bell(low, high, m):
    """A skirt: a box that is wider at the hem (z -0.5) than at the waist."""
    me = bpy.data.meshes.new("bell")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        w, d = low if v.co.z < 0 else high
        v.co.x, v.co.y = v.co.x * d, v.co.y * w
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    o = put(me)
    o.rotation_mode = "QUATERNION"
    return o


class Block:
    def __init__(self, look, skin, head, eyes):
        worn = look.get("clothes") or {}
        self.parts, self.knots, self.hems = [], [], []
        self.waist = empty("waist")
        self.waist.rotation_mode = "QUATERNION"
        kinds = {k: worn[k]["kind"] for k in ("top", "bottom", "shoes") if k in worn}
        cloth = {k: material(worn[k]["kind"], linear(worn[k]["color"]), 0.7) for k in kinds}  # fmt: skip
        self.top(kinds.get("top"), cloth.get("top", skin), skin, worn)
        self.legs(kinds, cloth, skin)
        shoe = cloth.get("shoes", skin)
        self.feet = [cube((0, 0, 0), (0.235, 0.158, 0.1), shoe, 0.018, f"foot_{s}") for s in "lr"]  # fmt: skip
        if "hair" in worn:
            hats = {x["kind"] for x in worn.get("wear", [])}
            hair(worn["hair"]["kind"], material("hair", linear(worn["hair"]["color"]), 0.6), head, hats)  # fmt: skip
        self.hats(worn, look, head, "hair" in worn, eyes)
        self.moving = [self.waist, *self.feet, *(o for o, *_ in (*self.parts, *self.knots))]  # fmt: skip
        self.moving += [o for o, _long in self.hems]

    def around(self, bone, a, b, size, m, bevel=0.012):
        """A box along a bone of both sides, from share a to share b of it."""
        for lr in "lr":
            self.parts.append((box(size, size, m, bevel), f"{bone}_{lr}", a, b))

    def knot(self, bone, r, m):
        """Fills the corner between two boxes at the end of a bone."""
        for lr in "lr":
            self.knots.append((ball(r, m), f"{bone}_{lr}"))

    def on(self, *parts):
        for o in parts:
            o.parent = self.waist

    def top(self, kind, m, skin, worn):
        white = material("white", (0.85, 0.86, 0.88), 0.8)
        self.on(cube((0, 0, 0.255), (DEEP, WIDE, 0.57), m, 0.016, "chest"))
        self.on(cube((0, 0, 0.57), (0.11, 0.13, 0.22), skin, 0.01, "neck"))
        sleeve = white if kind == "vest" else m
        short = BARE.get(kind, 1.02) if kind else 0
        long = kind and kind not in BARE
        self.around("upper_arm", -0.24, 1.02, ARM, sleeve if long else skin)
        self.knot("upper_arm", ARM * 0.5, sleeve if long else skin)
        if short and not long:
            self.around("upper_arm", -0.25, short, ARM + 0.01, sleeve)
        self.around("forearm", -0.02, 0.86, ARM, sleeve if long else skin)
        self.around("forearm", 0.84, 1.2, ARM + 0.004, skin, 0.022)
        x = DEEP / 2
        dark = material("trim", clothes.darker(linear(worn["top"]["color"])) if kind else (0, 0, 0), 0.8)  # fmt: skip
        if kind in ("suit", "coat"):
            inner = white if kind == "suit" else dark
            self.on(cube((x, 0, 0.38), (0.012, 0.1, 0.3), inner, 0.003))
            for side in (1, -1):
                self.on(cube((x + 0.004, side * 0.066, 0.38), (0.016, 0.036, 0.3), dark if kind == "suit" else m, 0.004))  # fmt: skip
        if kind in ("shirt", "polo"):
            self.on(cube((x, 0, 0.43 if kind == "polo" else 0.26), (0.008, 0.03, 0.17 if kind == "polo" else 0.5), dark, 0.002))  # fmt: skip
        if kind == "hoodie":
            self.on(cube((x, 0, 0.12), (0.02, 0.22, 0.12), dark, 0.008))
            self.on(cube((-x, 0, 0.47), (0.09, 0.27, 0.14), m, 0.02))
        if kind == "vest":
            shine = material("shine", (0.85, 0.88, 0.7), 0.3, 0.25)
            self.on(cube((0, 0, 0.16), (DEEP + 0.012, WIDE + 0.012, 0.04), shine, 0.003))  # fmt: skip
            for side in (1, -1):
                self.on(cube((0, side * 0.1, 0.26), (DEEP + 0.012, 0.035, 0.57), shine, 0.003))  # fmt: skip
        if kind in ("dress", "coat"):
            over = (
                worn.get("bottom", {}).get("kind") == "skirt"
            )  # a short coat, that ends over it
            long, wide = (0.42, 0.5) if kind == "dress" else (0.15, 0.43) if over else (0.28, 0.42)  # fmt: skip
            self.skirt(m, long, wide, 0.012)
        for one in worn.get("extra", []):
            self.wear_on(one["kind"], linear(one["color"]), x + (0.012 if kind in ("suit", "coat", "hoodie") else 0))  # fmt: skip

    def wear_on(self, kind, col, x):
        m = material(kind, col, 0.6)
        if kind == "tie":
            self.on(cube((x + 0.004, 0, 0.49), (0.02, 0.05, 0.045), m, 0.005), cube((x, 0, 0.33), (0.014, 0.06, 0.29), m, 0.004))  # fmt: skip
        elif kind == "bowtie":
            self.on(*(cube((x, s * 0.045, 0.49), (0.022, 0.06, 0.06), m, 0.006) for s in (1, -1)))  # fmt: skip
            self.on(cube((x + 0.004, 0, 0.49), (0.024, 0.03, 0.035), m, 0.004))
        elif kind == "belt":
            self.on(cube((0, 0, 0.0), (DEEP + 0.014, WIDE + 0.014, 0.05), m, 0.004))
            self.on(cube((DEEP / 2 + 0.006, 0, 0.0), (0.012, 0.06, 0.05), material("buckle", (0.75, 0.62, 0.3), 0.25), 0.003))  # fmt: skip
        elif kind == "apron":
            self.on(cube((x + 0.004, 0, 0.2), (0.014, 0.26, 0.42), m, 0.004))
            self.on(cube((0, 0, 0.12), (DEEP + 0.012, WIDE + 0.012, 0.03), m, 0.003))
        elif kind == "badge":
            self.on(cube((x + 0.004, 0.09, 0.38), (0.014, 0.08, 0.06), material("card", (0.93, 0.94, 0.96), 0.6), 0.003),
                    cube((x + 0.007, 0.09, 0.4), (0.014, 0.08, 0.02), m, 0.003))  # fmt: skip
        elif kind == "stethoscope":
            for s in (1, -1):
                self.on(cube((x + 0.004, s * 0.07, 0.43), (0.014, 0.018, 0.22), m, 0.003))  # fmt: skip
            self.on(cube((x + 0.004, 0, 0.325), (0.014, 0.158, 0.018), m, 0.003),
                    cube((x + 0.004, 0, 0.27), (0.014, 0.018, 0.1), m, 0.003),
                    cube((x + 0.008, 0, 0.215), (0.02, 0.05, 0.05), material("chest_piece", (0.72, 0.75, 0.8), 0.3), 0.004))  # fmt: skip
        else:  # a backpack
            dark = material("straps", clothes.darker(col, 0.55), 0.7)
            self.on(cube((-0.18, 0, 0.27), (0.17, 0.29, 0.4), m, 0.02), cube((-0.275, 0, 0.19), (0.04, 0.2, 0.17), dark, 0.01))  # fmt: skip
            for side in (1, -1):
                self.on(cube((0, side * 0.115, 0.33), (DEEP + 0.014, 0.04, 0.44), dark, 0.004))  # fmt: skip

    def skirt(self, m, long, wide, over=0.0):
        """over: how much wider it is, to lie over another one."""
        self.hems.append((bell((wide, 0.32 + over), (WIDE + 0.008 + over, DEEP + 0.008 + over), m), long))  # fmt: skip

    def legs(self, kinds, cloth, skin):
        kind, m = kinds.get("bottom"), cloth.get("bottom", skin)
        if kind is None and kinds.get("top") == "dress":
            m = cloth["top"]
        if kind == "skirt":
            self.skirt(m, 0.3, 0.44)
        whole = m if kind in ("trousers", "jeans") else skin
        self.on(cube((0, 0, -0.02), (DEEP - 0.004, WIDE - 0.004, 0.1), m, 0.01, "hips"))
        self.around("thigh", -0.02, 1.02, LEG, whole)
        self.knot("thigh", LEG * 0.5, whole)
        self.around("shin", -0.02, 0.98, LEG, whole)
        if kind == "shorts":
            self.around("thigh", -0.02, 0.8, LEG + 0.012, m)
        if kinds.get("shoes") == "boots":
            self.around("shin", 0.55, 0.98, LEG + 0.014, cloth["shoes"])

    def hats(self, worn, look, head, haired, eyes):
        rows = worn.get("wear", [])
        if look.get("wear"):
            rows = [{"kind": look["wear"], "color": look.get("scarf") or [0, 0, 0]}]
        for x in rows:
            kind, col = x["kind"], linear(x["color"])
            if kind in HATS:
                place = head
                if kind == "crown" and not haired:  # it stands on the head itself
                    place = empty("crown")
                    place.parent, place.location.z = head, -0.034
                HATS[kind](material(kind, col, 0.7), col, place)
            elif kind in ON_FACE:
                place = empty(
                    "on_face"
                )  # what lies on a ball goes back to the flat face
                back = {"mustache": -0.045, "blush": -0.018, "sunglasses": -0.015}
                place.parent, place.location.x = head, back.get(kind, 0.0)
                clothes.hat(kind, col, place, haired, eyes)
            else:  # what was made for a ball is widened for a box
                over = empty("hats")
                over.parent, over.scale = head, (1.06, 1.12, 1.1)
                clothes.hat(kind, col, over, haired, eyes)

    def put(self, bones, feet, spine, f, stretch, yaw):
        """bones: {name: (from, to)}; feet: where the two are."""
        hips = bones["torso"][0]
        left = spine.cross(f).normalized()
        ahead = left.cross(spine).normalized()
        self.waist.location, self.waist.scale = hips, (1, 1, stretch)
        self.waist.rotation_quaternion = Matrix((ahead, left, spine)).transposed().to_quaternion()  # fmt: skip
        for o, name, a, b in self.parts:
            x, y = bones[name]
            turned(o, x + (y - x) * a, x + (y - x) * b, left)
        for o, name in self.knots:
            o.location = bones[name][1]
        for o, at in zip(self.feet, feet):
            o.location, o.rotation_euler.z = at, yaw
        for o, long in self.hems:
            knees = [bones[f"thigh_{lr}"][1] for lr in "lr"]
            down = ((knees[0] + knees[1]) / 2 - hips).normalized()
            turned(o, hips + down * long, hips - down * 0.02, left)
            # all as wide as the widest needs, so that a coat stays over its skirt
            most = max(x for _o, x in self.hems)
            apart = abs((knees[0] - knees[1]).dot(ahead)) * most / 0.43
            o.scale.x = max(1.0, (apart + 1.5 * LEG) / 0.32)


def pieces(head, rows):
    """[(where, size, material)] on the head."""
    for at, size, m in rows:
        cube(at, size, m, 0.012, "hat").parent = head


def cap(m, col, head):
    pieces(head, [((-0.012, 0, 0.25), (0.47, 0.51, 0.13), m), ((0.3, 0, 0.2), (0.2, 0.4, 0.024), material("brim", clothes.darker(col, 0.8), 0.7))])  # fmt: skip


def beanie(m, col, head):
    pieces(head, [((-0.012, 0, 0.27), (0.46, 0.5, 0.16), m), ((-0.012, 0, 0.218), (0.486, 0.526, 0.07), material("fold", clothes.darker(col, 0.75), 0.9)),
                  ((-0.012, 0, 0.385), (0.09, 0.09, 0.08), material("pompom", (0.85, 0.84, 0.8), 1.0))])  # fmt: skip


def helmet(m, _col, head):
    dark, stripe = material("rim", (0.03, 0.03, 0.035), 0.5), material("stripe", (0.9, 0.9, 0.9), 0.4)  # fmt: skip
    sides = [((-0.09, side * 0.262, 0.05), (0.31, 0.04, 0.32), m) for side in (1, -1)]
    pieces(head, [((-0.012, 0, 0.27), (0.49, 0.56, 0.15), m), ((-0.25, 0, 0.08), (0.07, 0.56, 0.4), m), *sides,
                  ((0.28, 0, 0.215), (0.13, 0.48, 0.024), dark), ((-0.02, 0, 0.285), (0.51, 0.09, 0.13), stripe)])  # fmt: skip


def chef(m, _col, head):
    pieces(head, [((-0.012, 0, 0.27), (0.46, 0.5, 0.15), m), ((-0.012, 0, 0.42), (0.54, 0.58, 0.18), m)])  # fmt: skip


def crown(m, _col, head):
    m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.8
    x, y, rows = 0.17, 0.19, []
    for side in (1, -1):
        rows += [((side * x, 0, 0.285), (0.03, 2 * y + 0.03, 0.07), m), ((0, side * y, 0.285), (2 * x, 0.03, 0.07), m)]  # fmt: skip
        rows += [((side * x, k * y, 0.34), (0.03, 0.06, 0.08), m) for k in (-0.94, 0, 0.94)]  # fmt: skip
        rows.append(((0, side * y, 0.34), (0.06, 0.03, 0.08), m))
    pieces(head, rows)


HATS = {"cap": cap, "beanie": beanie, "helmet": helmet, "chef": chef, "crown": crown}


def hair(kind, m, head, hats):
    """Slabs around the box of the head, above the brows."""
    under = bool(hats & {"cap", "beanie", "helmet", "chef"})
    out = [((-0.2, 0, 0.05 if under else 0.07), (0.08, 0.496, 0.26 if under else 0.3))]
    if not under:
        out.append(((-0.012, 0, 0.222), (0.456, 0.496, 0.07)))
    for side in (1, -1):
        out.append(((-0.09, side * 0.236, 0.1), (0.26, 0.03, 0.24)))
    if kind in ("long", "bob"):
        low = -0.4 if kind == "long" else -0.2
        out.append(((-0.215, 0, (low + 0.2) / 2), (0.11, 0.5, 0.2 - low)))
        for side in (1, -1):
            out.append(((-0.08, side * 0.243, (low + 0.3) / 2), (0.27, 0.05, 0.1 - low)))  # fmt: skip
    if kind == "ponytail":
        out += [((-0.29, 0, 0.12), (0.12, 0.12, 0.1)), ((-0.33, 0, -0.06), (0.11, 0.15, 0.32))]  # fmt: skip
    if not under and "crown" not in hats:
        if kind == "bun":
            out.append(((-0.09, 0, 0.32), (0.18, 0.18, 0.14)))
        if kind == "spiky":
            out += [((-0.16 + 0.11 * i, -0.18 + 0.12 * k, 0.27 + 0.03 * ((i + k) % 2)), (0.08, 0.08, 0.1)) for i in range(4) for k in range(4)]  # fmt: skip
        if kind == "curly":
            out += [((-0.17 + 0.115 * i, -0.2 + 0.1 * k, 0.262 + 0.02 * ((i * 2 + k) % 3)), (0.12, 0.105, 0.09)) for i in range(4) for k in range(5)]  # fmt: skip
        if kind in ("short", "ponytail", "bob", "long"):  # a fringe, parted at a side
            out.append(((0.2, 0.08, 0.224), (0.06, 0.32, 0.075)))
    for at, size in out:
        cube(at, size, m, 0.012, "hair").parent = head
