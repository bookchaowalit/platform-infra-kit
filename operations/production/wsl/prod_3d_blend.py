"""Blender script for prod_3d.py: one job, given as JSON after `--`.

  blender -b --factory-startup -P prod_3d_blend.py -- '<json>'

The JSON has "op" and the job's own keys; "in" is the model, "out" the path stem to write.
Ops: info, optimize, lod, uv, retopo, material, render, physics, convert, pbr.
The last line printed is RESULT {json} with what was made.
"""

import json
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

job = json.loads(sys.argv[sys.argv.index("--") + 1])
result = {"made": []}


def done(**kw):
    result.update(kw)
    print("RESULT " + json.dumps(result), flush=True)


# ---------- models in and out ----------


def load(path, bake=True, fps=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if fps:  # keys in seconds land on this rate's frames
        bpy.context.scene.render.fps = fps
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=path)
    elif ext in (".usd", ".usda", ".usdc", ".usdz"):
        bpy.ops.wm.usd_import(filepath=path)
    else:
        sys.exit(f"cannot read {ext} models")
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        sys.exit(f"no mesh in {os.path.basename(path)}")
    if not bake:
        return meshes
    # parents and scales baked in: a file in centimetres under a 0.01 node would otherwise
    # be 100 times larger inside its own object than it looks (and a voxel remesh would explode)
    select(meshes)
    bpy.ops.object.make_single_user(
        object=True, obdata=True
    )  # a mesh shared by two nodes
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return meshes


def select(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def faces(objs):
    return sum(len(o.data.polygons) for o in objs)


def tris(objs):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def save(path, objs=None, draco=False):
    """Writes path by its extension; objs: only those (default: every object)."""
    if objs is not None:
        select(objs)
    sel = objs is not None
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB" if ext == ".glb" else "GLTF_SEPARATE",
                                  use_selection=sel, export_draco_mesh_compression_enable=draco,
                                  export_yup=True)  # fmt: skip
    elif ext == ".fbx":
        bpy.ops.export_scene.fbx(filepath=path, use_selection=sel, path_mode="COPY", embed_textures=True,
                                 axis_forward="-Z", axis_up="Y")  # fmt: skip
    elif ext == ".obj":
        for img in bpy.data.images:  # an OBJ points at its textures as files beside it
            if img.packed_file is not None or not img.filepath:
                img.filepath_raw = os.path.join(
                    os.path.dirname(path),
                    f"{os.path.splitext(os.path.basename(path))[0]}_{img.name}.png",
                )
                img.file_format = "PNG"
                img.save()
                result["made"].append(os.path.basename(img.filepath_raw))
        bpy.ops.wm.obj_export(
            filepath=path, export_selected_objects=sel, path_mode="COPY"
        )
    elif ext == ".stl":
        bpy.ops.wm.stl_export(filepath=path, export_selected_objects=sel)
    elif ext == ".ply":
        bpy.ops.wm.ply_export(filepath=path, export_selected_objects=sel)
    elif ext in (".usdz", ".usd", ".usdc"):
        bpy.ops.wm.usd_export(filepath=path, selected_objects_only=sel)
    else:
        sys.exit(f"cannot write {ext}")
    result["made"].append(os.path.basename(path))


def apply_modifier(obj, mod):
    select([obj])
    bpy.ops.object.modifier_apply(modifier=mod.name)


def decimate(objs, ratio):
    for o in objs:
        m = o.modifiers.new("dec", "DECIMATE")
        m.ratio = max(0.001, min(1.0, ratio))
        m.use_collapse_triangulate = True
        apply_modifier(o, m)


def shrink_textures(most):
    for img in bpy.data.images:
        w, h = img.size
        if max(w, h) > most > 0:
            s = most / max(w, h)
            img.scale(max(1, round(w * s)), max(1, round(h * s)))
            img.pack()


# ---------- ops ----------


def op_info():
    objs = load(job["in"])
    lo, hi = bounds(objs)
    has_uv = all(o.data.uv_layers for o in objs)
    imgs = [{"name": i.name, "size": list(i.size)} for i in bpy.data.images]
    done(meshes=len(objs), faces=faces(objs), tris=tris(objs), size=list(hi - lo), uv=has_uv,
         materials=len({m.name for o in objs for m in o.data.materials if m}), images=imgs)  # fmt: skip


def op_optimize():
    objs = load(job["in"])
    before = tris(objs)
    for o in (
        objs
    ):  # weld duplicate vertices first: decimation then holds the surface together
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=job.get("merge", 0.0001))
        bm.to_mesh(o.data)
        bm.free()
    target = job.get("target") or 0
    ratio = job.get("ratio") or (
        min(1.0, target / max(1, tris(objs))) if target else 0.5
    )
    if ratio < 1:
        decimate(objs, ratio)
    shrink_textures(job.get("texmax", 0))
    save(job["out"] + ".glb", objs, draco=job.get("draco", False))
    done(before=before, after=tris(objs))


def op_lod():
    objs = load(job["in"])
    base = tris(objs)
    levels = job.get("levels", [1.0, 0.5, 0.25, 0.1])
    counts = []
    src_objs = list(objs)
    all_levels = []
    for i, r in enumerate(levels):
        copies = []
        for o in src_objs:
            c = o.copy()
            c.data = o.data.copy()
            c.name = f"{o.name}_LOD{i}"  # Unity and Unreal read the _LOD<n> ending
            bpy.context.scene.collection.objects.link(c)
            copies.append(c)
        if r < 1:
            decimate(copies, r)
        counts.append(tris(copies))
        save(f"{job['out']}_LOD{i}.glb", copies)
        all_levels.append(copies)
    for o in src_objs:
        bpy.data.objects.remove(o, do_unlink=True)
    save(job["out"] + "_lods.glb", [c for lv in all_levels for c in lv])
    if job.get("fbx"):
        save(job["out"] + "_lods.fbx", [c for lv in all_levels for c in lv])
    done(base=base, counts=counts)


def op_uv():
    objs = load(job["in"])
    method = job.get("method", "smart")
    base = "lightmap" if method == "lightmap" else "prod_uv"
    used = {lay.name for o in objs for lay in o.data.uv_layers}
    uvname, k = base, 2
    while uvname in used:
        uvname, k = f"{base}_{k}", k + 1
    kept = []
    for o in objs:
        had = len(o.data.uv_layers) > 0
        layer = o.data.uv_layers.new(name=uvname)
        o.data.uv_layers.active = layer  # unwrapped and drawn
        if not had:
            layer.active_render = True  # the only UVs: the model uses them
        else:
            kept.append(o.name)
        if method == "lightmap":
            continue  # packed below, every object into one map
        select([o])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        if method == "cube":
            bpy.ops.uv.cube_project(cube_size=1.0)
        else:
            bpy.ops.uv.smart_project(
                angle_limit=math.radians(job.get("angle", 66)), island_margin=0.02
            )
        bpy.ops.object.mode_set(mode="OBJECT")
    select(objs)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    if (
        method == "lightmap"
    ):  # one map for the whole scene: no two faces on the same spot
        bpy.ops.uv.lightmap_pack(PREF_CONTEXT="ALL_FACES", PREF_MARGIN_DIV=0.2)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    polys = []
    for o in objs:
        uvl = o.data.uv_layers.active
        for poly in o.data.polygons:
            polys.append([list(uvl.data[li].uv) for li in poly.loop_indices])
            if len(polys) > 300000:
                break
    with open(job["out"] + "_uv.json", "w") as fh:
        json.dump(polys, fh)
    save(job["out"] + ".glb", objs)  # the model with its own materials and the new UVs
    if job.get("checker"):  # a copy with a checker texture, to see stretching
        img = bpy.data.images.new("checker", 1024, 1024)
        img.generated_type = "COLOR_GRID"
        img.pack()
        mat = bpy.data.materials.new("checker")
        mat.use_nodes = True
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = img
        uvmap = mat.node_tree.nodes.new("ShaderNodeUVMap")
        uvmap.uv_map = uvname
        mat.node_tree.links.new(
            uvmap.outputs["UV"], tex.inputs["Vector"]
        )  # the checker shows the new UVs
        mat.node_tree.links.new(
            tex.outputs["Color"],
            mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"],
        )
        for o in objs:
            o.data.materials.clear()
            o.data.materials.append(mat)
        save(job["out"] + "_checker.glb", objs)
    done(faces=faces(objs), kept=kept, uv=uvname)


def op_retopo():
    objs = load(job["in"])
    select(objs)
    if len(objs) > 1:
        bpy.ops.object.join()
    src = bpy.context.view_layer.objects.active
    src.name = "original"
    new = src.copy()
    new.data = src.data.copy()
    new.name = "retopo"
    bpy.context.scene.collection.objects.link(new)
    select([new])
    lo, hi = bounds([new])
    span = max(hi - lo)
    # the voxel remesher (OpenVDB) closes holes and writes even quads; its face count goes with
    # 1 / voxel size squared, so one trial sets the size for the asked number of faces
    # (Blender's QuadriFlow runs as a job that never finishes without the window)
    target = int(job.get("target", 4000))
    original = new.data.copy()
    new.data.remesh_voxel_size = span / 160
    bpy.ops.object.voxel_remesh()
    trial = len(new.data.polygons)
    new.data = original
    new.data.remesh_voxel_size = span / 160 * math.sqrt(max(1, trial) / max(50, target))
    bpy.ops.object.voxel_remesh()
    how = f"even quads (voxel {new.data.remesh_voxel_size:.4g})"
    new.data.materials.clear()
    if job.get("bake", True) and src.data.uv_layers and src.data.materials:
        select([new])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.01)
        bpy.ops.object.mode_set(mode="OBJECT")
        size = int(job.get("texture", 1024))
        img = bpy.data.images.new("baked", size, size)
        mat = bpy.data.materials.new("retopo")
        mat.use_nodes = True
        node = mat.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = img
        mat.node_tree.links.new(
            node.outputs["Color"],
            mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"],
        )
        mat.node_tree.nodes.active = node
        new.data.materials.append(mat)
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 4
        scene.cycles.device = "CPU"
        select([src, new])
        bpy.context.view_layer.objects.active = new
        scene.render.bake.use_selected_to_active = True
        scene.render.bake.cage_extrusion = span * 0.02
        scene.render.bake.use_pass_direct = False
        scene.render.bake.use_pass_indirect = False
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                            cage_extrusion=span * 0.02, margin=8)  # fmt: skip
        img.pack()
        how += ", colour baked"
    save(job["out"] + ".glb", [new])
    save(
        job["out"] + ".obj", [new]
    )  # glTF holds triangles only: OBJ and FBX keep the quads
    save(job["out"] + ".fbx", [new])
    done(before=len(src.data.polygons), after=len(new.data.polygons), how=how)


PRESETS = {  # base colour (or None: keep), metallic, roughness, transmission, coat
    "gold": ((1.0, 0.766, 0.336), 1.0, 0.25, 0.0, 0.0),
    "silver": ((0.972, 0.960, 0.915), 1.0, 0.2, 0.0, 0.0),
    "chrome": ((0.55, 0.556, 0.554), 1.0, 0.05, 0.0, 0.0),
    "copper": ((0.955, 0.638, 0.538), 1.0, 0.3, 0.0, 0.0),
    "plastic": (None, 0.0, 0.35, 0.0, 0.0),
    "matte": (None, 0.0, 0.85, 0.0, 0.0),
    "ceramic": (None, 0.0, 0.2, 0.0, 0.6),
    "rubber": (None, 0.0, 0.95, 0.0, 0.0),
    "glass": ((0.95, 0.97, 1.0), 0.0, 0.02, 1.0, 0.0),
    "clay": ((0.82, 0.80, 0.77), 0.0, 0.9, 0.0, 0.0),
}


def srgb_to_linear(c):
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


def op_material():
    objs = load(job["in"])
    colour, metal, rough, trans, coat = PRESETS[job["preset"]]
    if job.get("color"):
        colour = srgb_to_linear(tuple(v / 255 for v in job["color"]))
    for o in objs:
        mats = [m for m in o.data.materials if m] or [None]
        for k, m in enumerate(mats):
            if m is None:
                m = bpy.data.materials.new("prod")
                m.use_nodes = True
                o.data.materials.append(m)
            m.use_nodes = True
            bsdf = next(
                (n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None
            )
            if bsdf is None:
                bsdf = m.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
            if colour is not None:
                for link in list(bsdf.inputs["Base Color"].links):
                    m.node_tree.links.remove(
                        link
                    )  # a preset colour replaces the texture
                bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
            for socket in (
                "Metallic",
                "Roughness",
                "Transmission Weight",
                "Coat Weight",
            ):
                for link in list(bsdf.inputs[socket].links):
                    m.node_tree.links.remove(
                        link
                    )  # the preset's value, not the old map's
            bsdf.inputs["Metallic"].default_value = metal
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Transmission Weight"].default_value = trans
            bsdf.inputs["Coat Weight"].default_value = coat
            if trans > 0:
                bsdf.inputs["IOR"].default_value = 1.45
    save(job["out"] + ".glb", objs)
    done(preset=job["preset"])


# ---------- rendering ----------


def normalise(objs):
    """Every mesh under one empty, the whole centred on the floor at the origin, 1 unit across."""
    lo, hi = bounds(objs)
    span = max(hi - lo) or 1.0
    pivot = bpy.data.objects.new("pivot", None)
    bpy.context.scene.collection.objects.link(pivot)
    centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    for o in objs:
        o.parent = pivot
        o.matrix_parent_inverse = Matrix.Translation(-centre)
    pivot.scale = (1 / span,) * 3
    return pivot, (hi.z - lo.z) / span


def cyclorama(colour, width=8.0, radius=1.2, wall=4.0):
    """A floor that curves up into a wall behind the model: no horizon line. The camera looks
    along +y, so the floor runs from the front (-y) to the curve, then up at +y."""
    prof = [(-6.0, 0.0), (0.0, 0.0)]
    prof += [
        (radius * math.sin(a), radius - radius * math.cos(a))
        for a in [k * math.pi / 24 for k in range(1, 13)]
    ]
    prof += [(radius, wall)]
    bm = bmesh.new()
    rows = [[bm.verts.new((x, y, z)) for y, z in prof] for x in (-width / 2, width / 2)]
    for k in range(len(prof) - 1):
        bm.faces.new((rows[0][k], rows[1][k], rows[1][k + 1], rows[0][k + 1]))
    me = bpy.data.meshes.new("cyc")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("cyclorama", me)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (0, 1.0, 0)
    for poly in me.polygons:
        poly.use_smooth = True
    mat = bpy.data.materials.new("backdrop")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (
        *srgb_to_linear(tuple(v / 255 for v in colour)),
        1.0,
    )
    b.inputs["Roughness"].default_value = 0.9
    me.materials.append(mat)
    return obj


def area(name, loc, power, size, colour=(1, 1, 1), target=(0, 0, 0.35)):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = power
    light.size = size
    light.color = colour
    obj = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    d = Vector(target) - Vector(loc)
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return obj


LIGHTS = {
    "studio": [
        ("key", (1.6, -1.6, 1.8), 220, 1.2),
        ("fill", (-1.8, -1.2, 1.0), 70, 1.5),
        ("rim", (0.0, 1.8, 1.6), 160, 0.8),
    ],
    "soft": [
        ("key", (1.2, -2.0, 2.2), 260, 3.0),
        ("fill", (-2.0, -1.0, 1.2), 120, 3.0),
    ],
    "dramatic": [
        ("key", (2.0, -0.5, 1.5), 300, 0.4),
        ("rim", (-1.2, 1.8, 1.4), 260, 0.4),
    ],
    "top": [("key", (0.0, 0.0, 2.6), 380, 1.6), ("fill", (0.0, -2.4, 0.6), 50, 2.0)],
}


def use_gpu(scene):
    """Cycles on the GPU when there is one."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    scene.cycles.device = "CPU"
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            break


def setup_render(objs, look, bg, w, h, samples):
    scene = bpy.context.scene
    pivot, height = normalise(objs)
    scene.render.engine = "CYCLES"
    use_gpu(scene)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.film_transparent = bg is None
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.25
    if look == "neon":
        area("pink", (1.6, -1.2, 1.2), 260, 0.6, (1.0, 0.2, 0.6))
        area("cyan", (-1.6, -1.2, 1.2), 260, 0.6, (0.1, 0.7, 1.0))
        area("rim", (0.0, 1.8, 1.6), 120, 0.6)
    elif look == "outdoor":
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy = 4.0
        s = bpy.data.objects.new("sun", sun)
        scene.collection.objects.link(s)
        s.rotation_euler = (math.radians(50), 0, math.radians(35))
        world.node_tree.nodes["Background"].inputs["Color"].default_value = (
            0.55,
            0.7,
            1.0,
            1,
        )
        world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    else:
        for name, loc, power, size in LIGHTS.get(look, LIGHTS["studio"]):
            area(name, loc, power, size)
    if bg is not None:
        cyclorama(bg)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 70
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return pivot, height, cam


def aim(cam, angle, elevation, height, aspect, objs=None, zoom=1.0, spin=False):
    """Places the camera so every corner of the models' boxes (as they stand now; spin: at
    any turn, for a turntable) is inside the frame with a margin; zoom < 1 moves in closer."""
    bpy.context.view_layer.update()
    if objs:
        pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    else:
        pts = [
            Vector((x, y, z))
            for x in (-0.5, 0.5)
            for y in (-0.5, 0.5)
            for z in (0, height)
        ]
    if spin:
        pts = [Vector((math.hypot(p.x, p.y) * math.cos(t), math.hypot(p.x, p.y) * math.sin(t), p.z))
               for p in pts for t in [k * math.pi / 12 for k in range(24)]]  # fmt: skip
    half = cam.data.sensor_width / 2 / cam.data.lens  # the sensor fits the longer side
    tan_w = (half if aspect >= 1 else half * aspect) * 0.88  # a margin round the model
    tan_h = (half / aspect if aspect >= 1 else half) * 0.88
    a, e = math.radians(angle), math.radians(elevation)
    back = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    target = Vector((0, 0, height / 2))
    quat = (-back).to_track_quat("-Z", "Y")
    right, up = quat @ Vector((1, 0, 0)), quat @ Vector((0, 1, 0))
    dist = 0.5
    for p in pts:
        rel = p - target
        z = rel.dot(back)
        dist = max(dist, z + abs(rel.dot(right)) / tan_w, z + abs(rel.dot(up)) / tan_h)
    cam.location = target + back * dist * zoom
    cam.rotation_euler = quat.to_euler()


def op_render():
    objs = load(job["in"])
    brought = {
        light.name for light in bpy.data.lights
    }  # the model's own lights stay as they are
    w, h = job.get("size", [1080, 1080])
    bg = job.get("bg")
    pivot, height, cam = setup_render(
        objs,
        job.get("light", "studio"),
        tuple(bg) if bg else None,
        w,
        h,
        job.get("samples", 64),
    )
    scene = bpy.context.scene
    if (
        job.get("colour") == "true"
    ):  # AgX turns a strong red to pink; this keeps the model's own colours
        scene.view_settings.view_transform = "Standard"
        for light in bpy.data.lights:  # they are set for AgX, too strong without it; exposure would dim unlit colours too
            if light.name not in brought:
                light.energy *= 0.28
        sky = scene.world.node_tree.nodes["Background"].inputs["Strength"]
        sky.default_value *= 0.28
    for view in job.get(
        "views", [["front", 0, 12], ["three-quarter", 35, 18], ["side", 90, 10]]
    ):
        name, angle, elev = view[:3]
        zoom = (
            view[3] if len(view) > 3 else 1.0
        )  # a close-up: nearer than the whole model
        pivot.rotation_euler = (
            0,
            0,
            -math.radians(angle),
        )  # the model turns; camera and backdrop stay
        aim(cam, 0, elev, height, w / h, objs, zoom)
        scene.render.filepath = f"{job['out']}_{name}.png"
        bpy.ops.render.render(write_still=True)
        result["made"].append(os.path.basename(scene.render.filepath))
    frames = int(job.get("turntable", 0))
    if frames:
        pivot.rotation_euler = (0, 0, 0)
        aim(cam, 25, 15, height, w / h, objs, spin=True)
        scene.cycles.samples = max(16, job.get("samples", 64) // 3)
        os.makedirs(job["out"] + "_frames", exist_ok=True)
        bpy.context.preferences.edit.keyframe_new_interpolation_type = (
            "LINEAR"  # an even turn
        )
        pivot.rotation_euler = (0, 0, 0)
        pivot.keyframe_insert("rotation_euler", index=2, frame=1)
        pivot.rotation_euler = (0, 0, 2 * math.pi * frames / (frames + 1))
        pivot.keyframe_insert("rotation_euler", index=2, frame=frames)
        scene.frame_start, scene.frame_end = 1, frames
        scene.render.use_persistent_data = True
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = os.path.join(job["out"] + "_frames", "")
        bpy.ops.render.render(animation=True)
    done(device=scene.cycles.device)


def op_physics():
    objs = load(job["in"])
    select(objs)
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    lo, hi = bounds([obj])
    span = max(hi - lo) or 1.0
    s = 0.35 / span
    obj.scale = tuple(v * s for v in obj.scale)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    lo, hi = bounds([obj])
    obj.location -= Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    bpy.ops.object.transform_apply(location=True)
    scene = bpy.context.scene
    w, h = job.get("size", [1080, 1920])
    # the scene: a floor, copies of the model dropped from above with a little spin
    bpy.ops.mesh.primitive_plane_add(size=20)
    floor = bpy.context.active_object
    bpy.ops.rigidbody.object_add()
    floor.rigid_body.type = "PASSIVE"
    floor.rigid_body.friction = 0.8
    floor.rigid_body.restitution = 1.0  # the pieces' BOUNCE alone sets the bounce
    rng = random.Random(job.get("seed", 1))
    count = int(job.get("count", 6))
    pieces = []
    for i in range(count):
        c = obj.copy()
        c.data = obj.data
        scene.collection.objects.link(c)
        c.location = (
            rng.uniform(-0.35, 0.35),
            rng.uniform(-0.35, 0.35),
            0.6 + i * 0.35,
        )
        c.rotation_euler = (
            rng.uniform(0, 6.3),
            rng.uniform(0, 6.3),
            rng.uniform(0, 6.3),
        )
        select([c])
        bpy.ops.rigidbody.object_add()
        c.rigid_body.collision_shape = "CONVEX_HULL"
        c.rigid_body.restitution = job.get("bounce", 0.35)
        c.rigid_body.friction = 0.6
        pieces.append(c)
    bpy.data.objects.remove(obj, do_unlink=True)
    seconds = float(job.get("seconds", 4))
    fps = 30
    scene.frame_start, scene.frame_end = 1, int(seconds * fps)
    scene.rigidbody_world.point_cache.frame_end = scene.frame_end
    # light and camera without normalising (the scene is already in metres)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = job.get("samples", 32)
    scene.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            break
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    floor_rgb = srgb_to_linear(
        tuple(v / 255 for v in job.get("floor", (235, 235, 238)))
    )
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        *floor_rgb,
        1,
    )  # no dark sky over the floor
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    for name, loc, power, size in LIGHTS["soft"]:
        area(name, loc, power, size, target=(0, 0, 0.2))
    mat = bpy.data.materials.new("floor")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        *srgb_to_linear(tuple(v / 255 for v in job.get("floor", (235, 235, 238)))),
        1,
    )
    floor.data.materials.append(mat)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 40
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.location = (0.0, -2.6, 1.2)
    cam.rotation_euler = (
        (Vector((0, 0, 0.25)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    )
    os.makedirs(job["out"] + "_frames", exist_ok=True)
    scene.frame_set(scene.frame_start)
    bpy.ops.ptcache.bake_all(
        bake=True
    )  # the fall worked out first; the render reads it
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = os.path.join(job["out"] + "_frames", "")
    bpy.ops.render.render(animation=True)
    done(pieces=count, frames=scene.frame_end, device=scene.cycles.device)


def op_convert():
    objs = load(job["in"], bake=False)  # bones and animation kept as they are
    for ext in job["to"]:
        save(f"{job['out']}.{ext}")  # every object: armatures and empties too
    done(faces=faces(objs))


def op_pbr():
    """A sphere and a cube with the PBR maps on, rendered, to check the material."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    maps = job["maps"]
    mat = bpy.data.materials.new("pbr")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]

    def tex(path, colour):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(path)
        if not colour:
            n.image.colorspace_settings.name = "Non-Color"
        return n

    nt.links.new(tex(maps["albedo"], True).outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(
        tex(maps["roughness"], False).outputs["Color"], bsdf.inputs["Roughness"]
    )
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tex(maps["normal"], False).outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=96, ring_count=48, radius=0.45, location=(-0.55, 0, 0.45)
    )
    bpy.ops.object.shade_smooth()
    bpy.context.active_object.data.materials.append(mat)
    bpy.ops.mesh.primitive_cube_add(size=0.75, location=(0.55, 0, 0.375))
    bpy.context.active_object.data.materials.append(mat)
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    scene = bpy.context.scene
    _pivot, height, cam = setup_render(
        objs, "studio", (40, 40, 44), 1600, 900, job.get("samples", 64)
    )
    cam.data.lens = 50
    aim(cam, 20, 18, height, 16 / 9, objs)
    scene.render.filepath = job["out"] + "_preview.png"
    bpy.ops.render.render(write_still=True)
    result["made"].append(os.path.basename(scene.render.filepath))
    done()


if job["op"].startswith("scene_"):  # prod_scene.py's parts and shots
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if job["op"].startswith("scene_unreal"):
        import prod_unreal_blend  # noqa: F401 - runs the job
    else:
        import prod_scene_blend  # noqa: F401 - runs the job
elif job["op"].startswith(("face_", "sculpt_")):  # prod_facerig.py, prod_sculpt.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if job["op"].startswith("face_"):
        import prod_facerig_blend  # noqa: F401 - runs the job
    else:
        import prod_sculpt_blend  # noqa: F401 - runs the job
else:
    {"info": op_info, "optimize": op_optimize, "lod": op_lod, "uv": op_uv, "retopo": op_retopo,
 "material": op_material, "render": op_render, "physics": op_physics, "convert": op_convert,
 "pbr": op_pbr}[job["op"]]()  # fmt: skip
