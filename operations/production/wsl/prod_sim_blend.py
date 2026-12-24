"""Cloth and hair for prod_scene_blend.py, worked out once and kept in the asset's own .blend.

Everything is worked out at its real size in metres in a scene made for it, frame by frame, and
kept as shape keys (one a frame, played by the key block's time): no cache beside the file, and
the same motion in every shot, in USD and in Blender on any machine.
"""

import math

import bpy
import numpy as np
import prod_sim as sim
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def points_of(mesh, matrix=None):
    flat = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", flat)
    pts = flat.reshape(-1, 3)
    if matrix is not None:
        m = np.array(matrix)
        pts = pts @ m[:3, :3].T + m[:3, 3]
    return pts


def triangles(mesh, faces=None):
    """The mesh in triangles; faces: only those of these faces."""
    mesh.calc_loop_triangles()
    flat = np.empty(len(mesh.loop_triangles) * 3, np.int64)
    mesh.loop_triangles.foreach_get("vertices", flat)
    if faces is None:
        return flat.reshape(-1, 3)
    of = np.empty(len(mesh.loop_triangles), np.int64)
    mesh.loop_triangles.foreach_get("polygon_index", of)
    return flat.reshape(-1, 3)[np.isin(of, faces)]


def go(o, *stops):
    """Keys on where an object is and how it is turned: (frame, place, degrees) each."""
    for frame, at, turn in stops:
        o.location, o.rotation_euler = at, (0, 0, math.radians(turn))
        o.keyframe_insert("location", frame=frame)
        o.keyframe_insert("rotation_euler", frame=frame)


def along(o, way, start=1):
    """The object goes the way a shot takes the asset, from where it starts."""
    end = start + way["frames"] - 1
    go(o, (start, (0, 0, 0), 0), (end, way["by"], way["turn"]))


class Place:
    """How the parts stand in metres on the scene's frame: where the asset puts them, and on the
    way a shot takes the asset (carry), from where it starts."""

    def __init__(self, base, way=None):
        self.base, self.way, self.root = base, way, None
        if way:
            self.root = bpy.data.objects.new("carry", None)
            bpy.context.scene.collection.objects.link(self.root)
            along(self.root, way)

    def now(self):
        if not self.root:
            return self.base
        bpy.context.view_layer.update()
        return self.root.matrix_world @ self.base

    def frames(self, count):
        """now() on every frame; one when it stays."""
        if not self.root:
            return [self.base]
        scene, got = bpy.context.scene, []
        for f in range(1, count + 1):
            scene.frame_set(f)
            got.append(self.now().copy())
        scene.frame_set(1)
        return got

    def close(self):
        if self.root:
            act = self.root.animation_data.action
            bpy.data.objects.remove(self.root)
            bpy.data.actions.remove(act)
            self.root = None


def body(place, skip=()):
    """What the scene shows on this frame as one body: (points in metres, triangles)."""
    bpy.context.view_layer.update()
    pts, tris, n = [], [], 0
    place = place.now()
    for inst in bpy.context.evaluated_depsgraph_get().object_instances:
        o = inst.object
        by = inst.parent if inst.is_instance else None
        if o.type != "MESH" or o.hide_render or (by and by.hide_render):
            continue
        if o.original in skip or not len(o.data.polygons):
            continue
        p = points_of(o.data, place @ inst.matrix_world)
        t = triangles(o.data) + n
        pts.append(p)
        tris.append(t)
        n += len(p)
    if not pts:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    return np.concatenate(pts), np.concatenate(tris)


def over_time(frames, look):
    """look() on every frame, once only when nothing changes."""
    scene = bpy.context.scene
    scene.frame_set(1)
    first, faces = look()
    got = [
        first
    ]  # a frame like the first is the first again, not a copy: models are large
    for f in range(2, frames + 1):
        scene.frame_set(f)
        now = look()[0]
        if len(now) != len(first):
            raise SystemExit(
                "the model's points change in number as it moves: cloth and hair need the same ones"
            )
        got.append(first if np.allclose(now, first, rtol=0, atol=1e-6) else now)
    scene.frame_set(1)
    if all(x is first for x in got):
        got = got[:1]
    return np.stack(got), faces


def play(obj, frames, start=1):
    """obj's mesh as `frames` ([frame, point, xyz], in its own space) from frame `start` on."""
    me = obj.data
    me.vertices.foreach_set("co", frames[0].ravel().astype(np.float32))
    if len(frames) == 1:
        me.update()
        return
    for i, co in enumerate(frames):
        k = obj.shape_key_add(name=f"{i + 1:04d}", from_mix=False)
        k.data.foreach_set("co", co.ravel().astype(np.float32))
        k.interpolation = "KEY_LINEAR"
    keys = me.shape_keys
    keys.use_relative = False
    for i in (0, len(frames) - 1):
        keys.eval_time = keys.key_blocks[i].frame
        keys.keyframe_insert("eval_time", frame=start + i)
    for layer in keys.animation_data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for c in bag.fcurves:
                    for k in c.keyframe_points:
                        k.interpolation = "LINEAR"
    me.update()


def new_object(name, pts, faces, scene):
    me = bpy.data.meshes.new(name)
    me.from_pydata(pts.tolist(), [], [list(f) for f in faces])
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return o


def drape(cloth, faces, pins, other, spec, frames, fps, way=None):
    """The cloth's points on every frame, in metres. cloth: where its pinned points are, frame by
    frame (one frame: they stay); other: (points by frame, triangles) of the body it lies on, which
    goes along `way`."""
    keep, made = bpy.context.window.scene, []
    scene = bpy.data.scenes.new("sim")
    bpy.context.window.scene = scene
    try:
        scene.render.fps, scene.render.fps_base = fps, 1
        settle = round(spec["settle"] * fps)
        last = settle + frames
        scene.frame_start, scene.frame_end = 1, last
        o = new_object("cloth", cloth[0], faces, scene)
        made.append(o)
        play(o, cloth, settle + 1)
        mod = o.modifiers.new("cloth", "CLOTH")
        c, hit = mod.settings, mod.collision_settings
        mod.point_cache.frame_start, mod.point_cache.frame_end = 1, last
        c.quality = 8
        c.mass = 0.15
        c.tension_stiffness = c.compression_stiffness = 15 + 60 * spec["stiff"]
        c.shear_stiffness = 5 + 40 * spec["stiff"]
        c.bending_stiffness = 0.02 + 20 * spec["stiff"] ** 2
        c.air_damping = 1.0
        if len(pins):
            g = o.vertex_groups.new(name="pin")
            g.add([int(i) for i in pins], 1.0, "ADD")
            c.vertex_group_mass, c.pin_stiffness = "pin", 1.0
        gap = 0.004 * max(1e-3, *np.ptp(cloth[0], axis=0))
        hit.use_self_collision, hit.self_distance_min = True, gap
        hit.distance_min, hit.collision_quality = gap, 4
        pts, tris = other
        if len(tris):
            b = new_object("body", pts[0], tris, scene)
            made.append(b)
            play(b, pts, settle + 1)
            if way:
                along(b, way, settle + 1)
            b.modifiers.new("hit", "COLLISION")
            b.collision.thickness_outer, b.collision.cloth_friction = gap, 12
        wind = Vector(spec["wind"])
        if wind.length:
            bpy.ops.object.effector_add(type="WIND")
            f = bpy.context.object
            made.append(f)
            f.rotation_euler = wind.to_track_quat("Z", "Y").to_euler()
            f.field.strength = wind.length * 500
            f.field.noise, f.field.flow = wind.length * 150, 0.3
            f.field.seed = 7
        out = []
        for k in range(1, last + 1):
            scene.frame_set(k)
            if k > settle:
                e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
                out.append(points_of(e.data))
        out = np.stack(out)
    finally:
        bpy.context.window.scene = keep
        for x in made:
            bpy.data.objects.remove(x)
        bpy.data.scenes.remove(scene)
    middle = cloth.mean(1, keepdims=True)
    middle = middle[np.minimum(np.arange(len(out)), len(middle) - 1)]
    if not np.isfinite(out).all() or np.abs(out - middle).max() > 1000:
        raise SystemExit("the cloth flew apart: a lower wind, or a higher stiff")
    return out


def sheet(name, spec):
    """A cloth of its own: a grid, hung by an edge or lying flat over something."""
    w, h = spec["size"]
    cell = max(w, h) / 48
    nx, ny = max(4, round(w / cell)), max(4, round(h / cell))
    u, v = np.meshgrid(np.linspace(0, 1, nx + 1), np.linspace(0, 1, ny + 1))
    u, v = u.ravel(), v.ravel()
    hang = spec["hang"]
    if hang == "flat":
        pts = np.stack([(u - 0.5) * w, (v - 0.5) * h, 0 * u], 1)
        pins = np.zeros(0, int)
    else:
        # a little fuller than its width, or it would hang like a board
        full = (
            0.02 * w * np.sin(u * 7 * math.pi)
            if hang == "top"
            else 0.01 * w * np.sin(u * 5)
        )
        pts = np.stack([(u - 0.5) * w if hang == "top" else u * w, full, v * h], 1)
        edge = {"top": v > 1 - 1e-6, "left": u < 1e-6,
                "corners": (v > 1 - 1e-6) & ((u < 1e-6) | (u > 1 - 1e-6))}[hang]  # fmt: skip
        if hang == "corners":
            pts[:, 0] = (u - 0.5) * w
        pins = np.nonzero(edge)[0]
    i = np.arange(ny * (nx + 1)).reshape(ny, nx + 1)[:, :-1].ravel()
    faces = np.stack([i, i + 1, i + nx + 2, i + nx + 1], 1)
    o = new_object(name, pts, faces, bpy.context.scene)
    uv = o.data.uv_layers.new(name="UVMap")
    loops = np.empty(len(o.data.loops), np.int64)
    o.data.loops.foreach_get("vertex_index", loops)
    uv.data.foreach_set(
        "uv", np.stack([u[loops], v[loops]], 1).ravel().astype(np.float32)
    )
    o.data.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    thick = o.modifiers.new("thickness", "SOLIDIFY")
    thick.thickness, thick.offset = 0.002, 0
    return o, pts, faces, pins


def finish(obj, frames, place):
    """frames in metres, put into obj's own space and played."""
    back = [np.array(m.inverted()) for m in place.frames(len(frames))]
    back = np.stack(back * (1 if len(back) == len(frames) else len(frames)))
    play(obj, frames @ back[:, :3, :3].transpose(0, 2, 1) + back[:, None, :3, 3])


def make_sheet(name, spec, other, frames, fps, place, way=None):
    """The cloth asset, worked out. other: the body it falls over, or none."""
    o, pts, faces, pins = sheet(name, spec)
    if spec["hang"] == "flat" and len(other[1]):
        top = other[0][0][:, 2].max()
        middle = (other[0][0].min(0) + other[0][0].max(0)) / 2
        pts = pts + [middle[0], middle[1], top + 0.02 * max(spec["size"])]
    ways = np.stack([np.array(m) for m in place.frames(frames)])
    pts = pts @ ways[:, :3, :3].transpose(0, 2, 1) + ways[:, None, :3, 3]
    finish(o, drape(pts, faces, pins, other, spec, frames, fps, way), place)
    return o


def part_named(name, objs):
    """The mesh object called so, or the faces of the material called so: (object, faces or None)."""
    low = name.lower()
    meshes = [o for o in objs if o.type == "MESH"]
    for o in meshes:
        if low in (o.name.lower(), o.data.name.lower()):
            return o, None
    for o in meshes:
        for i, m in enumerate(o.data.materials):
            if m and m.name.lower() == low:
                some = [p.index for p in o.data.polygons if p.material_index == i]
                if some:
                    return o, some
    there = sorted(
        {o.name for o in meshes}
        | {m.name for o in meshes for m in o.data.materials if m}
    )
    raise SystemExit(f"no part {name!r} in the model; it has: {', '.join(there)}")


def wear(objs, spec, place, frames, fps):
    """A part of the model made of cloth: its upper edge goes with the model, the rest hangs."""
    o, some = part_named(spec["part"], objs)
    if some is not None:
        # a body of one mesh: the part becomes an object of its own
        for x in (*o.data.vertices, *o.data.edges, *o.data.polygons):
            x.select = False
        for i in some:
            o.data.polygons[i].select = True
        bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
        before = set(bpy.data.objects)
        for x in bpy.context.view_layer.objects:
            x.select_set(x == o)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.mode_set(mode="OBJECT")
        o = next(iter(set(bpy.data.objects) - before))
        objs.append(o)
    # a file's corners that share a place are one point of the cloth
    for x in bpy.context.view_layer.objects:
        x.select_set(x == o)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    size = max(o.dimensions) or 1
    bpy.ops.mesh.remove_doubles(threshold=size * 1e-5)
    bpy.ops.object.mode_set(mode="OBJECT")

    def look():
        e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return points_of(e.data, place.now() @ e.matrix_world), None

    worn, _none = over_time(frames, look)
    if worn.shape[1] != len(o.data.vertices):
        raise SystemExit(f"{o.name}: its modifiers add points: apply them first")
    # the rest of the model as it stands: it goes the way as one piece
    still = Place(place.base)
    other = over_time(frames, lambda: body(still, {o}))
    z = worn[0][:, 2]
    top, tall = z.max(), z.max() - z.min()
    pins = np.nonzero(z >= top - spec["pin"] * tall)[0]
    tris = triangles(o.data)
    if not len(tris):
        raise SystemExit(f"{o.name} has no faces")
    if len(z) > 20000:
        raise SystemExit(
            f"{o.name} has {len(z)} points: at most 20000 for cloth (prod ai optimize3d)"
        )
    out = drape(worn, tris, pins, other, spec, frames, fps, place.way)
    # the motion is in the points now: the bones must not move them a second time
    if o.data.shape_keys:
        o.shape_key_clear()
    o.modifiers.clear()
    o.constraints.clear()
    o.parent = None
    o.matrix_world = Matrix()
    o.animation_data_clear()
    finish(o, out, place)
    return objs


def hair_nodes(o, thick, material):
    """Strands of edges shown as thin tapering tubes: a node set-up, so the thickness stays a setting."""
    tree = bpy.data.node_groups.new(f"{o.name} strands", "GeometryNodeTree")
    tree.interface.new_socket(
        "Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"
    )
    tree.interface.new_socket(
        "Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"
    )
    n, wire = tree.nodes, tree.links.new
    start, end = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    curve, tube = n.new("GeometryNodeMeshToCurve"), n.new("GeometryNodeCurveToMesh")
    ring = n.new("GeometryNodeCurvePrimitiveCircle")
    ring.inputs["Resolution"].default_value = 3
    ring.inputs["Radius"].default_value = 1.0
    along, taper = n.new("GeometryNodeSplineParameter"), n.new("ShaderNodeMapRange")
    taper.inputs["To Min"].default_value, taper.inputs["To Max"].default_value = (
        thick / 2,
        thick / 10,
    )
    paint = n.new("GeometryNodeSetMaterial")
    paint.inputs["Material"].default_value = material
    wire(start.outputs[0], curve.inputs["Mesh"])
    wire(along.outputs["Factor"], taper.inputs["Value"])
    wire(curve.outputs["Curve"], tube.inputs["Curve"])
    wire(ring.outputs["Curve"], tube.inputs["Profile Curve"])
    wire(taper.outputs["Result"], tube.inputs["Scale"])
    wire(tube.outputs["Mesh"], paint.inputs["Geometry"])
    wire(paint.outputs["Geometry"], end.inputs[0])
    o.modifiers.new("strands", "NODES").node_group = tree


def grow_hair(name, objs, spec, place, frames, fps, rgba, rig=None):
    """Hair on the model, as an object of its own called <name>_hair. rig: a skeleton whose rest is
    the model standing; a pose with a hand over the head would grow hair on the hand."""
    # the model as it stands; the way a shot takes it is one turn and one place a frame
    still = Place(place.base)
    if "part" in spec:
        o, some = part_named(spec["part"], objs)

        def skin():
            e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            return points_of(e.data, still.now() @ e.matrix_world), triangles(e.data)

        look = skin
        pts, tris = over_time(frames, look)
        if some is not None:
            if pts.shape[1] != len(o.data.vertices):
                raise SystemExit(
                    f"{o.name}: its modifiers add points: apply them first"
                )
            tris = triangles(o.data, some)
    else:

        def look():
            return body(still)

        pts, tris = over_time(frames, look)
    whole, wtris = over_time(frames, lambda: body(still))
    first = stands = pts[0]
    if rig:
        rig.data.pose_position = "REST"
        stands, _same = look()
        rig.data.pose_position = "POSE"

    def out_of(p):
        a, b, c = (p[tris[:, i]] for i in range(3))
        return sim.unit(np.cross(b - a, c - a))

    normals = out_of(first)
    low, high = stands[:, 2].min(), stands[:, 2].max()
    line = low + spec["above"] * (high - low)
    bare = {"front": (0, -1), "back": (0, 1), "left": (1, 0), "right": (-1, 0)}.get(
        spec["bare"]
    )

    def wanted(middle, n):
        ok = (middle[:, 2] >= line) & (n[:, 2] > -0.5)
        if bare:  # a face: that side stays free, but for the top of it
            side = n[:, 0] * bare[0] + n[:, 1] * bare[1]
            ok &= ~((side > 0.25) & (middle[:, 2] < line + 0.72 * (high - line)))
        return ok

    got = sim.scatter(stands, tris, out_of(stands), spec["count"], 11, wanted)
    if got is None:
        raise SystemExit("no skin for the hair: a lower above, or another part")
    tri, weights = got
    places = [sim.frames_at(p, tris, tri, weights) for p in pts]
    places += places[-1:] * (frames - len(places))
    ways = [np.eye(4)] * frames
    if place.way:
        back = np.array(place.base.inverted())
        ways = [np.array(m) @ back for m in place.frames(frames)]
        places = [
            (at @ m[:3, :3].T + m[:3, 3], turn @ m[:3, :3].T)
            for (at, turn), m in zip(places, ways)
        ]
    rest = sim.grow(normals[tri], spec["lift"], spec["curl"], 8, spec["length"], 5)
    trees = [BVHTree.FromPolygons(p.tolist(), wtris.tolist()) for p in whole]
    gap = 0.004

    def push(points, f):
        tree = trees[min(f, len(trees) - 1)]
        turn, off = ways[f][:3, :3], ways[f][:3, 3]
        points = (points - off) @ turn  # to the model as it stands
        near, out = tree.find_nearest, points.copy()
        for i, p in enumerate(points.tolist()):
            at, n, _face, d = near(p, spec["length"])
            if (
                at is not None
                and (Vector(p) - at).dot(n) < gap
                and d < spec["length"] * 0.6
            ):
                out[i] = at + n * gap
        return out @ turn.T + off

    strands = sim.simulate(rest, np.stack([x[0] for x in places]), np.stack([x[1] for x in places]), fps,
                           spec["stiff"], spec["wind"], push, round(spec["settle"] * fps))  # fmt: skip
    f, s, k = strands.shape[:3]
    i = np.arange(s * k).reshape(s, k)
    edges = np.stack([i[:, :-1].ravel(), i[:, 1:].ravel()], 1)
    me = bpy.data.meshes.new(f"{name}_hair")
    me.from_pydata(strands[0].reshape(-1, 3).tolist(), edges.tolist(), [])
    o = bpy.data.objects.new(f"{name}_hair", me)
    bpy.context.scene.collection.objects.link(o)
    m = bpy.data.materials.new("hair")
    m.use_nodes = True
    shader = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = rgba
    shader.inputs["Roughness"].default_value = 0.45
    size = place.base.to_scale()[0]
    hair_nodes(o, spec["thick"] / size, m)
    me.materials.append(m)
    finish(o, strands.reshape(f, s * k, 3), place)
    return o
