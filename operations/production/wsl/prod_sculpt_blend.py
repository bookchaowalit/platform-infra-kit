"""The Blender side of prod_sculpt.py (prod_3d_blend.py runs it): the guide pictures, the fine model with its strokes and grain,
and the light one with the detail baked into a normal map."""

import math
from itertools import pairwise

import __main__ as b  # prod_3d_blend.py, the script Blender runs
import bpy
import numpy as np
import prod_facerig_views as pv
import prod_sculpt_grain as sg
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def square_of(objs, view):
    """The square (u, v, side) a guide picture shows."""
    r = pv.sides(view)[0]
    lo, hi = b.bounds(objs)
    us = [Vector((x, y, 0)).dot(r) for x in (lo.x, hi.x) for y in (lo.y, hi.y)]
    side = 1.08 * max(hi - lo)
    return (min(us) + max(us)) / 2, (lo.z + hi.z) / 2, side


def op_guide():
    objs = b.load(b.job["in"])
    sc = bpy.context.scene
    b.use_gpu(sc)
    pv.even_light(sc)
    for view in b.job["views"]:
        pv.look(sc, pv.sides(view), square_of(objs, view), b.job["size"], f"{b.job['out']}_{view}.png")  # fmt: skip
    b.done()


class Skin:
    """The points of the fine model and the ways between them."""

    def __init__(self, me):
        n = len(me.vertices)
        self.p = np.empty(3 * n, np.float32)
        me.vertices.foreach_get("co", self.p)
        self.p = self.p.reshape(-1, 3).astype(float)
        me.calc_loop_triangles()
        t = np.empty(3 * len(me.loop_triangles), np.int32)
        me.loop_triangles.foreach_get("vertices", t)
        self.tris = t.reshape(-1, 3)
        e = np.empty(2 * len(me.edges), np.int32)
        me.edges.foreach_get("vertices", e)
        self.edges = e.reshape(-1, 2)

    def normals(self):
        a, b_, c = (self.p[self.tris[:, i]] for i in range(3))
        f = np.cross(b_ - a, c - a)
        n = np.column_stack([sum(np.bincount(self.tris[:, i], f[:, k], len(self.p)) for i in range(3)) for k in range(3)])  # fmt: skip
        return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]

    def even(self, rounds):
        """Every point where the middle of its neighbours is, again and again."""
        p, (a, c) = self.p.copy(), self.edges.T
        many = np.maximum(np.bincount(a, minlength=len(p)) + np.bincount(c, minlength=len(p)), 1)  # fmt: skip
        for _ in range(rounds):
            mid = np.column_stack([np.bincount(a, p[c, k], len(p)) + np.bincount(c, p[a, k], len(p)) for k in range(3)])  # fmt: skip
            p = mid / many[:, None]
        return p


def on_skin(tree, objs_square, view, path):
    """The points of a path of the picture on the skin, and which way it looks there; those beside it are left out."""
    r, up, back = pv.sides(view)
    u, v, side = objs_square
    if len(path) > 1:
        path = [((1 - t) * a[0] + t * c[0], (1 - t) * a[1] + t * c[1]) for a, c in pairwise(path) for t in np.linspace(0, 1, 24, endpoint=False)] + [path[-1]]  # fmt: skip
    pts, looks = [], []
    for x, y in path:
        start = r * (u + (x - 0.5) * side) + up * (v + (0.5 - y) * side)
        hit, n, _i, _d = tree.ray_cast(start - back * 10 * side, back)
        if hit:
            pts.append(hit[:])
            looks.append((n if n.dot(back) < 0 else -n)[:])
    return np.array(pts), np.array(looks)


def near(p, normal, pts, looks, size):
    """(how strong the brush is at each point, 0 to 1; the way to its line; how far that is). Not on the far side of a thin part."""
    lo, hi = pts.min(0) - size, pts.max(0) + size
    on = np.flatnonzero(np.all((p > lo) & (p < hi), axis=1))
    k, way, far = np.zeros(len(p)), np.zeros_like(p), np.full(len(p), np.inf)
    if not len(on):
        return k, way, far
    best, which = np.full(len(on), np.inf), np.zeros(len(on), int)
    for i, c in enumerate(pts):
        d = np.linalg.norm(p[on] - c, axis=1)
        which, best = np.where(d < best, i, which), np.minimum(d, best)
    same = np.clip(np.einsum("ij,ij->i", normal[on], looks[which]) * 3 + 0.6, 0, 1)
    t = np.clip(1 - best / size, 0, 1)
    k[on], way[on], far[on] = t * t * (3 - 2 * t) * same, pts[which] - p[on], best
    return k, way, far


def stroke(skin, row, pts, looks, span):
    """One brush over the skin."""
    if not row["amount"]:
        return
    size, amount = row["size"], row["amount"]
    normal = skin.normals()
    k, way, far = near(skin.p, normal, pts, looks, size)
    do = row["do"]
    if do in ("inflate", "dent"):
        skin.p += (
            normal * (k * amount * size * (0.6 if do == "inflate" else -0.6))[:, None]
        )
    elif do == "ridge":
        skin.p += normal * (k * amount * size * 0.7)[:, None]
    elif do == "crease":  # a sharp line, its two sides a little full and drawn to it
        sharp = np.exp(-far / (0.28 * size)) * (k > 0)
        skin.p += normal * ((0.22 * k - 0.95 * sharp * k**0.3) * amount * size)[:, None] + way * (0.35 * amount * k)[:, None]  # fmt: skip
    elif do == "smooth":
        skin.p += (skin.even(round(4 + 40 * amount)) - skin.p) * np.minimum(1, 2 * k)[:, None]  # fmt: skip
    elif do == "flatten":
        mid, look = pts.mean(0), looks.mean(0) / max(np.linalg.norm(looks.mean(0)), 1e-9)  # fmt: skip
        skin.p -= look * ((skin.p - mid) @ look * k * min(1, 1.6 * amount))[:, None]
    elif do == "pull":
        skin.p += looks.mean(0) * (k**1.5 * amount * size * 2)[:, None]


def op_work():
    job = b.job
    objs = b.load(job["in"])
    b.select(objs)
    if len(objs) > 1:
        bpy.ops.object.join()
    light = bpy.context.view_layer.objects.active
    if light.data.shape_keys:
        light.shape_key_clear()
    light.modifiers.clear()
    before = len(light.data.polygons)
    squares = {v: square_of([light], v) for v in pv.VIEWS}
    lo, hi = b.bounds([light])
    span = max(hi - lo)
    if not light.data.uv_layers:
        b.select([light])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.005)
        bpy.ops.object.mode_set(mode="OBJECT")
    if not light.data.materials:
        m = bpy.data.materials.new("clay")
        m.use_nodes = True
        light.data.materials.append(m)
    fine = light.copy()
    fine.data = light.data.copy()
    bpy.context.scene.collection.objects.link(fine)
    fine.name = "sculpt"
    b.select([fine])
    if "custom_normal" in fine.data.attributes:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5 * span)
    bpy.ops.object.mode_set(mode="OBJECT")
    # each step makes three or four faces of every corner; the last one is left out when it would be far too many
    while (more := sum(len(f.vertices) for f in fine.data.polygons)) <= 1.4 * job["faces"]:  # fmt: skip
        m = fine.modifiers.new("finer", "SUBSURF")
        m.subdivision_type, m.levels, m.boundary_smooth = "SIMPLE", 1, "PRESERVE_CORNERS"  # fmt: skip
        b.apply_modifier(fine, m)
        if len(fine.data.polygons) != more:
            break
    skin = Skin(fine.data)
    if len(skin.p) > 1.5 * before:  # the flat faces it was cut from go round
        near_ = np.clip(1.0 * np.linalg.norm(skin.even(6) - skin.p, axis=1) / (0.004 * span), 0, 1)  # fmt: skip
        skin.p += (skin.even(6) - skin.p) * (1 - near_)[:, None]
    begun = skin.p.copy()
    three = [tuple(map(int, t)) for t in skin.tris]

    def of_skin():
        return BVHTree.FromPolygons([tuple(x) for x in skin.p], three), skin.p.copy()

    tree, then = of_skin()
    offset = np.array(fine.matrix_world.translation)
    tree_at = Vector(offset)

    def reach(view, path, size):
        """on_skin, on the skin as it is now."""
        nonlocal tree, then
        if np.abs(skin.p - then).max() > 0.01 * size:
            tree, then = of_skin()
        return hit(view, path)

    def hit(view, path):
        u, v, side = squares[view]
        r, up, _back = pv.sides(view)
        return on_skin(tree, (u - tree_at.dot(r), v - tree_at.dot(up), side), view, path)  # fmt: skip

    missed = []
    side = squares["front"][2]
    other = {"front": "front", "back": "back", "left": "right", "right": "left"}
    for i, row in enumerate(job["plan"]["strokes"]):
        row = {**row, "size": row["size"] * side}
        ways = [(row["view"], row["path"])]
        if row["mirror"]:
            ways.append((other[row["view"]], [[1 - x, y] for x, y in row["path"]]))
        for pts, looks in [reach(view, path, row["size"]) for view, path in ways]:
            if len(pts):
                stroke(skin, row, pts, looks, span)
            else:
                missed.append(f"strokes[{i}]")
    left = follow(light, begun, skin, three, span)
    for i, row in enumerate(job["plan"]["surface"]):
        normal = skin.normals()
        k = 1.0
        if row["where"]:
            pts, looks = reach(row["where"]["view"], row["where"]["path"], row["where"]["size"] * side)  # fmt: skip
            if not len(pts):
                missed.append(f"surface[{i}]")
                continue
            k = np.minimum(1, 2 * near(skin.p, normal, pts, looks, row["where"]["size"] * side)[0])  # fmt: skip
        out = sg.grain(row["kind"], (skin.p + offset) / span / row["size"], normal)
        deep = sg.DEEP[row["kind"]] * span * min(2.5, row["size"]) * 2 * row["amount"]
        skin.p += normal * (np.clip(out, -1.5, 1.5) * deep * k)[:, None]
    fine.data.vertices.foreach_set("co", skin.p.astype(np.float32).ravel())
    fine.data.update()
    b.select([fine])
    bpy.ops.object.shade_smooth()
    b.save(job["out"] + "_sculpt.glb", [fine])
    b.save(job["out"] + "_sculpt.stl", [fine])
    bake(light, fine, job["texture"], span, left)
    b.save(job["out"] + "_game.glb", [light])
    moved = float(np.linalg.norm(skin.p - begun, axis=1).max() / span)
    b.done(before=before, after=len(fine.data.polygons), light=len(light.data.polygons), deep=moved, missed=missed)  # fmt: skip


def follow(light, begun, skin, three, span):
    """The light one takes the large forms of the strokes, with more faces when it has too few for them; returns
    how far the fine one is from it at most after that."""
    by = skin.p - begun
    on = np.flatnonzero(np.linalg.norm(by, axis=1) > 1e-6 * span)
    if not len(on):
        return 0.0
    old = BVHTree.FromPolygons([tuple(x) for x in begun], three)
    while True:
        me = light.data
        was = [v.co.copy() for v in me.vertices]
        for v in me.vertices:
            at, _n, i, _d = old.find_nearest(v.co)
            if i is not None:
                corners = skin.tris[i]
                k = 1 / (np.linalg.norm(begun[corners] - np.array(at), axis=1) + 1e-9)
                v.co += Vector((by[corners] * k[:, None]).sum(0) / k.sum())
        me.update()
        me.calc_loop_triangles()
        now = BVHTree.FromPolygons([v.co[:] for v in me.vertices], [t.vertices[:] for t in me.loop_triangles])  # fmt: skip
        left = max(now.find_nearest(Vector(skin.p[i]))[3] for i in on[:: max(1, len(on) // 20000)])  # fmt: skip
        if left < 0.02 * span or 4 * len(me.polygons) > 30000:
            return left
        for v, co in zip(me.vertices, was):
            v.co = co
        m = light.modifiers.new("more", "SUBSURF")
        m.subdivision_type, m.levels, m.boundary_smooth = "SIMPLE", 1, "PRESERVE_CORNERS"  # fmt: skip
        b.apply_modifier(light, m)


def bake(light, fine, size, span, left):
    """The detail of the fine one as a normal map on the light one."""
    img = bpy.data.images.new("detail", size, size, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    light.data.uv_layers[0].active_render = True
    for i, m in enumerate(light.data.materials):
        m = (
            m.copy() if m else bpy.data.materials.new("plain")
        )  # the fine one keeps its own
        light.data.materials[i] = m
        m.use_nodes = True
        t = m.node_tree
        node = t.nodes.new("ShaderNodeTexImage")
        node.image = img
        t.nodes.active = node
    b.select([light])
    bpy.ops.object.shade_smooth()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    b.use_gpu(sc)
    sc.cycles.samples = 4
    b.select([fine, light])
    bpy.context.view_layer.objects.active = light
    bpy.ops.object.bake(type="NORMAL", use_selected_to_active=True, cage_extrusion=0.03 * span + 1.05 * left, max_ray_distance=0.08 * span + 2.1 * left, margin=12)  # fmt: skip
    img.pack()
    for m in light.data.materials:
        t = m.node_tree
        for bsdf in [n for n in t.nodes if n.type == "BSDF_PRINCIPLED"]:
            turn = t.nodes.new("ShaderNodeNormalMap")
            t.links.new(t.nodes.active.outputs["Color"], turn.inputs["Color"])
            t.links.new(turn.outputs["Normal"], bsdf.inputs["Normal"])


{"sculpt_guide": op_guide, "sculpt_work": op_work}[b.job["op"]]()
