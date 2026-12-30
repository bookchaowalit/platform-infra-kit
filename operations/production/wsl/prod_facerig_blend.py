"""The Blender side of prod_facerig.py: looks at the face of a model, cuts its mouth open, gives it a mouth inside
and teeth, and writes the shapes of prod_facerig_shapes.py as shape keys (prod_3d_blend.py runs it)."""

import json
import math
import os
import pathlib
from itertools import pairwise

import __main__ as b  # prod_3d_blend.py, the script Blender runs
import bmesh
import bpy
import numpy as np
import prod_facerig_shapes as fs
from prod_facerig_views import even_light, look, sides
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def op_look():
    """Pictures to find the face in: the whole, and nearer and nearer to the top; or one square given."""
    objs = b.load(b.job["in"])
    sc = bpy.context.scene
    b.use_gpu(sc)
    even_light(sc)
    axes = sides(b.job["view"])
    lo, hi = b.bounds(objs)
    box = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]  # fmt: skip
    us = [p.dot(axes[0]) for p in box]
    mid, wide, tall = (min(us) + max(us)) / 2, max(us) - min(us), hi.z - lo.z
    squares = b.job.get("squares") or [
        [mid, (lo.z + hi.z) / 2, 1.08 * max(wide, tall)],
        *([mid, hi.z - 0.46 * tall * k, tall * k] for k in (0.5, 0.33, 0.22, 0.15)),
    ]
    for i, s in enumerate(squares):
        look(sc, axes, s, b.job["size"], f"{b.job['out']}_{i}.png")
    b.done(squares=squares)


def finer(bm, near, longest):
    """The faces near a place cut until no edge there is longer than longest."""
    for _ in range(7):
        edges = [e for e in bm.edges if e.calc_length() > longest and near((e.verts[0].co + e.verts[1].co) / 2)]  # fmt: skip
        if not edges or len(bm.verts) > 900_000:
            return
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])


def cut(bm, place, face, ok):
    """Cuts the skin along the line of the lips. Returns ({corner that is below: ...} as sets of verts above
    and below, the edges round the opening)."""
    middle, half, line = fs.mouth_of(face)
    ends = np.linspace(middle - 0.97 * half, middle + 0.97 * half, 13)
    pts = [(float(x), float(line(x))) for x in ends]
    r, up, back = place["axes"]
    slack = 0.02 * half
    for (a, av), (c, cv) in pairwise(pts):

        def spans(f, a=a, c=c, av=av, cv=cv):
            us = [v.co.dot(r) for v in f.verts]
            vs = [v.co.z for v in f.verts]
            return min(us) <= c + slack and max(us) >= a - slack and min(vs) <= max(av, cv) + slack and max(vs) >= min(av, cv) - slack  # fmt: skip

        hit = [f for f in bm.faces if spans(f) and ok(f.calc_center_median())]
        geom = list({x for f in hit for x in (*f.verts, *f.edges, f)})
        along = (r * (c - a) + up * (cv - av)).normalized()
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=r * a + up * av, plane_no=along.cross(back), dist=1e-4 * half)  # fmt: skip

    def on(v):
        u = v.co.dot(r)
        return pts[0][0] - slack <= u <= pts[-1][0] + slack and abs(v.co.z - np.interp(u, *zip(*pts))) < 0.012 * half and ok(v.co)  # fmt: skip

    seam = [e for e in bm.edges if on(e.verts[0]) and on(e.verts[1]) and len(e.link_faces) == 2
            and abs((e.verts[0].co - e.verts[1].co).dot(r)) > 1e-7
            and (e.link_faces[0].calc_center_median().z - e.link_faces[1].calc_center_median().z) != 0]  # fmt: skip

    def above(f):
        c = f.calc_center_median()
        return c.z > line(c.dot(r))

    seam = [e for e in seam if above(e.link_faces[0]) != above(e.link_faces[1])]
    if len(seam) < 4:
        return None
    bmesh.ops.split_edges(bm, edges=seam)
    bm.edges.ensure_lookup_table()
    # both sides of the cut are now edges with one face
    rim = [e for e in bm.edges if len(e.link_faces) == 1 and on(e.verts[0]) and on(e.verts[1])]  # fmt: skip
    return rim, above


def plain(name, color, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes["Principled BSDF"]
    n.inputs["Base Color"].default_value = (*color, 1)
    n.inputs["Roughness"].default_value = rough
    return m


def inside(bm, face, place, rim, slots):
    """The room behind the lips. Returns {vert: (the vert of the lip it goes with, how much of the way)}."""
    middle, half, line = fs.mouth_of(face)
    r, up, back = place["axes"]
    goes = {}
    last = {v: v for e in rim for v in e.verts}
    lower = {v for e in rim for f in e.link_faces if not place["above"](f) for v in e.verts}  # fmt: skip
    upper = {v for e in rim for f in e.link_faces if place["above"](f) for v in e.verts}
    edges = [(e.verts[0], e.verts[1]) for e in rim]
    rows = ((0.10, 0.02, 1.0), (0.35, 0.22, 0.95), (0.8, 0.3, 0.7), (1.15, 0.1, 0.4))
    for deep, open_, share in rows:
        new = {}
        for v in last:
            u = (v.co.dot(r) - middle) / half
            side = 0 if v in lower and v in upper else 1 if v in upper else -1
            bow = math.sqrt(max(0.0, 1 - u * u))
            at = v.co + back * deep * half * (0.35 + 0.65 * bow) + up * side * open_ * half * bow - r * u * half * 0.06  # fmt: skip
            n = bm.verts.new(at, v)  # with the bones of the lip it goes with
            new[v] = n
            goes[n] = (v, share)
        for a, c in edges:
            f = bm.faces.new((last[a], last[c], new[c], new[a]))
            f.material_index, f.smooth = slots["mouth"], True
        last = new
    # closed at the back
    mid = bm.verts.new(sum((v.co for v in last.values()), Vector()) / len(last))
    goes[mid] = (min(lower, key=lambda v: abs(v.co.dot(r) - middle)), 0.35)
    for a, c in edges:
        f = bm.faces.new((last[a], last[c], mid))
        f.material_index, f.smooth = slots["mouth"], True
    rows = 13
    drop = fs.drop(face)
    top = min(upper, key=lambda v: abs(v.co.dot(r) - middle))
    low = min(lower, key=lambda v: abs(v.co.dot(r) - middle))

    def grid(across, tall, at, mat, whose, share):
        g = [[bm.verts.new(at(i / (across - 1) * 2 - 1, k / (tall - 1)), whose) for i in range(across)] for k in range(tall)]  # fmt: skip
        for n in (n for row in g for n in row):
            goes[n] = (whose, share)
        for k in range(tall - 1):
            for i in range(across - 1):
                f = bm.faces.new((g[k][i], g[k][i + 1], g[k + 1][i + 1], g[k + 1][i]))
                f.material_index, f.smooth = mat, True

    front = place["depth"]

    def tooth(x, k):
        u = middle + 0.8 * half * x
        w = front(u, float(line(u))) + (0.16 + 0.35 * x * x) * half
        return (
            r * u
            + up * (float(line(u)) - 0.17 * drop * (1 - x**4) + k * 0.3 * half)
            + back * w
        )

    grid(rows, 4, tooth, slots["teeth"], top, 0.0)

    def tongue(x, k):
        a = math.pi * k
        w = (
            front(middle, float(line(middle)))
            + (0.62 - 0.36 * math.sin(a) ** 0.5) * half
        )
        return r * (middle + 0.46 * half * x) + up * (float(line(middle)) - (0.24 - 0.13 * math.cos(a) * math.sqrt(max(0, 1 - 0.8 * x * x))) * half) + back * (w + 0.2 * x * x * half)  # fmt: skip

    grid(11, 7, tongue, slots["tongue"], low, 0.8)
    return goes


def lash(bm, eye, place, long, slot, skin):
    """The line of a shut eye: behind the skin until the lids meet. Returns [(vert, its way out)]."""
    r, up, back = place["axes"]
    pts, thick = fs.shut_line(eye)
    whose = min(skin, key=lambda v: (v.co.dot(r) - pts[7, 0]) ** 2 + (v.co.z - pts[7, 1]) ** 2 + (v.co.dot(back) - place["depth"](*pts[7])) ** 2)  # fmt: skip
    rows, out = [], []
    for (u, v), h in zip(pts, thick):
        near = min(place["depth"](u, v + k * h) for k in (-1, 0, 1)) - 0.03 * long
        pair = []
        for k in (-0.5, 0.5):
            n = bm.verts.new(
                r * u + up * (v + k * h) + back * (near + 0.3 * long), whose
            )
            out.append((n, (-back * 0.3 * long)[:]))
            pair.append(n)
        rows.append(pair)
    for a, c in pairwise(rows):
        f = bm.faces.new((a[0], c[0], c[1], a[1]))
        f.material_index, f.smooth = slot, True
    return out


def op_build():
    job = b.job
    objs = b.load(job["in"], bake=not job.get("bones"))
    sc = bpy.context.scene
    r, up, back = axes = sides(job["view"])
    face = (
        fs.with_lids(fs.of_points(job["points"]), job.get("lids"))
        if job.get("points")
        else fs.by_hand(job["hand"])
    )
    middle, half, line = fs.mouth_of(face)
    at = Vector(r * middle + up * float(line(middle)))
    # the mesh that has the face takes the rest of the head with it
    b.select(objs)
    if len(objs) > 1:
        bpy.context.view_layer.objects.active = max(objs, key=lambda o: len(o.data.polygons))  # fmt: skip
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    if o.data.shape_keys:
        o.shape_key_clear()
    if not o.data.materials:  # or the first of these would be its skin
        o.data.materials.append(plain("skin", (0.8, 0.8, 0.8), 0.6))
    slots = {}
    for name, color, rough in (("mouth", (0.05, 0.004, 0.007), 0.9), ("teeth", (0.86, 0.84, 0.78), 0.25), ("tongue", (0.55, 0.1, 0.1), 0.45), ("lashes", (0.025, 0.015, 0.012), 0.8)):  # fmt: skip
        o.data.materials.append(plain(f"face_{name}", color, rough))
        slots[name] = len(o.data.materials) - 1
    bpy.ops.object.mode_set(mode="OBJECT")
    if "custom_normal" in o.data.attributes:
        b.select([o])
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    world = o.matrix_world.copy()
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.transform(world)
    wide = face["wide"]
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5 * wide)
    tree = BVHTree.FromBMesh(bm)
    lo, hi = b.bounds([o])
    start = min(Vector((x, y, z)).dot(back) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)) - wide  # fmt: skip

    def depth(u, v, other=None):
        hit = tree.ray_cast(r * u + up * v + back * start, back)[0]
        return hit.dot(back) if hit else other if other is not None else at.dot(back)

    nearest = depth(middle, float(line(middle)))

    def seen(c, slack=0.12):
        """On the skin one sees from the front, not on the back of the head."""
        return c.dot(back) - depth(c.dot(r), c.z, 1e9) < slack * wide

    eyes = list(face["eyes"].values())
    long = min(np.ptp(e["upper"][:, 0]) for e in eyes)

    def by(points, grow):
        lo, hi = points.min(0) - grow, points.max(0) + grow
        return lambda c: lo[0] < c.dot(r) < hi[0] and lo[1] < c.z < hi[1] and seen(c)

    for e in eyes:
        finer(
            bm,
            by(np.vstack([e["upper"], e["lower"], e["brow"]]), 0.25 * long),
            long / 26,
        )
    finer(bm, by(face["mouth"], 0.45 * half), half / 16)
    finer(bm, by(np.vstack([face["mouth"], [face["chin"]]]), 0.8 * half), half / 6)
    if len(bm.verts) > 900_000:
        raise SystemExit("the model has too many faces: run prod ai optimize3d first")
    place = {"axes": axes, "depth": depth}
    did = cut(bm, place, face, lambda c: seen(c, 0.2))
    goes = {}
    bm.verts.index_update()
    skin = list(bm.verts)
    side = np.zeros(len(skin))
    if did:
        rim, place["above"] = did
        for e in rim:
            for v in e.verts:
                side[v.index] += 1 if place["above"](e.link_faces[0]) else -1
        # the two ends belong to both lips
        ends = {v.index for e in rim for v in e.verts if side[v.index] == 0}
        goes = inside(bm, face, place, rim, slots)
    lashes = {f"eyeBlink{word}": lash(bm, eye, place, long, slots["lashes"], skin) for word, eye in face["eyes"].items()}  # fmt: skip
    p = np.array([(v.co.dot(r), v.co.z, v.co.dot(back)) for v in skin])
    lines = np.interp(p[:, 0], *face["mouth"].T)
    side = np.where(side != 0, np.sign(side), np.where(p[:, 1] >= lines, 1, -1))
    if did:
        side[list(ends)] = 1  # they stay where they are
    moves = fs.shapes(face, p[:, :2], side)
    shown = np.array([1 - fs.soft((w - depth(u, v, 1e9)) / (0.25 * wide) - 0.2) for u, v, w in p])  # fmt: skip
    before = 1 - fs.soft((p[:, 2] - nearest - 0.55 * wide) / (0.9 * wide))
    bm.verts.index_update()
    index = {v: v.index for v in bm.verts}
    count = len(index)
    rest = np.array([v.co[:] for v in bm.verts])
    bm.transform(world.inverted())
    bm.to_mesh(o.data)
    bm.free()
    b.select([o])
    bpy.ops.object.shade_smooth()
    o.shape_key_add(name="Basis", from_mix=False)
    axes3 = np.array([r[:], up[:], (-back)[:]])
    turn = np.array(world.inverted().to_3x3())
    made = []
    hidden = {name: [(index[n], way) for n, way in x] for name, x in lashes.items()}
    pairs = [(index[n], index[v], k) for n, (v, k) in goes.items()]
    for name, d in moves.items():
        if name == "jawOpen" and not did:
            continue
        whole = name.startswith(
            "jaw"
        )  # turns with the bone: the skin does not slide on it
        d = d * (before if whole else shown)[:, None]
        if not np.abs(d).max() > 1e-6 * wide:
            continue
        if not whole:  # over the skin: as deep as it is where the point comes to
            for i in np.flatnonzero(np.hypot(d[:, 0], d[:, 1]) > 1e-4 * wide):
                u, v, w = p[i]
                old, new = depth(u, v, w), depth(u + d[i, 0], v + d[i, 1], w)
                most = min(
                    0.2 * wide, 1.5 * float(np.hypot(d[i, 0], d[i, 1]))
                )  # past an edge it does not jump
                d[i, 2] += np.clip(old - new, -most, most)
            if "eyeBlink" in name or "Squint" in name:
                d[:, 2] += 0.012 * long * (np.abs(d[:, 1]) > 1e-3 * long)
        full = np.zeros((count, 3))
        full[: len(d)] = d @ axes3
        for n, v, k in pairs:
            # within the mouth only the way up and down is shared by halves
            full[n] = full[v] * k
        for n, way in hidden.get(name, ()):
            full[n] = way
        key = o.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", ((rest + full - np.array(world.translation)) @ turn.T).astype(np.float32).ravel())  # fmt: skip
        key.value = 0
        made.append(name)
    o["face_view"] = job["view"]
    sc["face_square"] = [middle, float((face["chin"][1] + max(e["brow"][:, 1].max() for e in face["eyes"].values())) / 2), 3.1 * wide]  # fmt: skip
    bpy.ops.wm.save_as_mainfile(filepath=job["out"] + ".blend", compress=True)
    b.save(job["out"] + ".glb")
    b.done(shapes=made, mouth=bool(did), points=count)


def op_show():
    """Pictures of single shapes, or the frames of a clip with the values keyed (and the .glb and .fbx of it)."""
    job = b.job
    bpy.ops.wm.open_mainfile(filepath=job["in"])
    sc = bpy.context.scene
    b.use_gpu(sc)
    o = next(x for x in sc.objects if x.type == "MESH" and x.data.shape_keys)
    keys = o.data.shape_keys.key_blocks
    axes = r, up, back = sides(o["face_view"])
    u, v, side = sc["face_square"]
    rows = json.loads(pathlib.Path(job["values"]).read_text(encoding="utf-8"))
    if job.get("clip"):
        sc.render.fps = job["fps"]
        sc.frame_start, sc.frame_end = 1, len(rows)
        for name in {n for row in rows for n in row}:
            if name in keys:
                for f, row in enumerate(rows, 1):
                    keys[name].value = row.get(name, 0)
                    keys[name].keyframe_insert("value", frame=f)
        bpy.ops.wm.save_as_mainfile(filepath=job["clip"] + ".blend", compress=True)
        b.save(job["clip"] + ".glb")
    sc.render.engine = "CYCLES"
    sc.cycles.samples, sc.cycles.use_denoising = job["samples"], True
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = "AgX"
    world = sc.world or bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.62, 0.68, 0.76, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    aim = r * u + up * v + back * o_depth(o, axes, u, v)
    for x, z, power, wide in ((-1.6, 1.3, 90, 1.2), (1.8, 0.4, 35, 1.6)):
        lamp = bpy.data.objects.new("key", bpy.data.lights.new("key", "AREA"))
        lamp.data.energy, lamp.data.size = power * side * side, wide * side
        sc.collection.objects.link(lamp)
        lamp.location = aim + r * x * side + up * z * side - back * 1.8 * side
        lamp.rotation_euler = (aim - lamp.location).to_track_quat("-Z", "Y").to_euler()
    cam = bpy.data.cameras.new("cam")
    cam.lens, cam.clip_start, cam.clip_end = 70, side / 100, 50 * side
    c = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(c)
    sc.camera = c
    sc.render.resolution_x, sc.render.resolution_y = job["size"]
    tall = job["size"][1] / max(job["size"])
    os.makedirs(job["out"], exist_ok=True)
    for f, row in enumerate(rows, 1):
        if job.get("clip"):
            sc.frame_set(f)
        else:
            for k in keys[1:]:
                k.value = row.get(k.name, 0)
        turn = job["turn"] + job.get("sway", 0) * math.sin(f / 31)
        far = side * 70 / 36 * 0.95 / tall
        a = math.radians(turn)
        c.location = aim + r * math.sin(a) * far - back * math.cos(a) * far + up * 0.05 * side  # fmt: skip
        c.rotation_euler = (aim - c.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(job["out"], f"{f:04d}.png")
        bpy.ops.render.render(write_still=True)
    b.done(frames=len(rows))


def o_depth(o, axes, u, v):
    """How deep the skin is at the middle of the picture."""
    r, _up, back = axes
    pts = [o.matrix_world @ x.co for x in o.data.vertices]
    near = [p.dot(back) for p in pts if abs(p.dot(r) - u) < 0.1 and abs(p.z - v) < 0.1]
    return min(near or [p.dot(back) for p in pts])


{"face_look": op_look, "face_build": op_build, "face_show": op_show}[b.job["op"]]()
