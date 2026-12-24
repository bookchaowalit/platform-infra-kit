"""The Blender side of prod_scene.py; prod_3d_blend.py runs it for an op named scene_*.

asset   a model or a shape in a .blend of its own: one collection named like the asset, standing
        on the floor at the origin, that shows the parts as they came
lights  a light set-up in a .blend of its own
shot    a .blend that links those (relative paths), with the camera; rendered, and written as USD
"""

import math
import os

import __main__ as b  # prod_3d_blend.py, the script Blender runs
import bpy
from mathutils import Matrix, Vector

job = b.job


def linear(rgb):
    return b.srgb_to_linear(tuple(v / 255 for v in rgb))


def fresh(path):
    """The way to a new file: what is there can be a link to an earlier version's file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.lexists(path):
        os.unlink(path)
    return path


def save_blend(path):
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=fresh(path), compress=True)


def make_way():
    """No collection keeps a name an asset may want."""
    for i, c in enumerate(list(bpy.data.collections)):
        c.name = f"~{i}~{c.name}"[:60]


def collect(name, objs):
    """The objects in a new collection of that name, in the scene. They stay in the collections
    they were in: an instance somewhere may show one of those."""
    coll = bpy.data.collections.new(name)
    if coll.name != name:
        raise SystemExit(f"the collection could not be called {name}")
    bpy.context.scene.collection.children.link(coll)
    for o in objs:
        coll.objects.link(o)
        if o.name in bpy.context.scene.collection.objects:
            bpy.context.scene.collection.objects.unlink(o)
    return coll


def world_box():
    """The box round everything the scene shows (bones, modifiers and instances included)."""
    bpy.context.view_layer.update()
    pts = []
    for inst in bpy.context.evaluated_depsgraph_get().object_instances:
        by = inst.parent if inst.is_instance else None
        if inst.object.hide_render or (by and by.hide_render):
            continue
        if inst.object.type == "MESH":
            pts += [inst.matrix_world @ Vector(c) for c in inst.object.bound_box]
    if not pts:
        return None
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return lo, hi


def moves():
    """The frames the model moves over: its keys, and where NLA strips play them."""
    ends = [f for a in bpy.data.actions for f in a.frame_range]
    for o in bpy.data.objects:
        for t in o.animation_data.nla_tracks if o.animation_data else ():
            if not t.mute:
                ends += [f for s in t.strips for f in (s.frame_start, s.frame_end)]
    return (math.floor(min(ends)), math.ceil(max(ends))) if ends else (1, 1)


def moving_box(scene):
    """The box round the model over its own animation."""
    first, last = moves()
    boxes = []
    for f in range(first, last + 1, max(1, (last - first) // 1000)):
        scene.frame_set(f)
        boxes.append(world_box())  # None: it blinks, and is hidden on this frame
    scene.frame_set(1)
    boxes = [x for x in boxes if x]
    if not boxes:
        return None
    lo = [min(b[0][i] for b in boxes) for i in range(3)]
    hi = [max(b[1][i] for b in boxes) for i in range(3)]
    return lo, hi


def retime(start, ratio):
    """The model's keys so that its frame `start` is frame 1, at the scene's own rate."""
    if start == 1 and abs(ratio - 1) < 1e-6:
        return
    for o in bpy.data.objects:
        d = o.animation_data
        if d and any(not t.mute and t.strips for t in d.nla_tracks):
            raise SystemExit(
                f"{o.name} moves by NLA strips: bake them to keys, start at frame 1 "
                f"and use fps: {job['fps']}"
            )
    for action in bpy.data.actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for k in curve.keyframe_points:
                            for p in (k.handle_left, k.co, k.handle_right):
                                p.x = 1 + (p.x - start) * ratio
                        curve.update()


def shown_objects():
    """The scene's objects a render of the file would show, by their collections."""
    found = []

    def look(layer):
        if layer.exclude or layer.collection.hide_render:
            return
        found.extend(o for o in layer.collection.objects if o not in found)
        for child in layer.children:
            look(child)

    look(bpy.context.view_layer.layer_collection)
    return found


def name_apart():
    """Materials and pictures named by asset: a USD export takes two of one name for the same."""
    own = f"{job['asset']}-"
    for m in bpy.data.materials:
        if not m.name.startswith(own):
            m.name = own + m.name
    for i, im in enumerate(bpy.data.images):
        if im.packed_file and im.source == "FILE":
            ext = os.path.splitext(im.filepath_raw or im.name)[1] or ".png"
            im.name = f"{job['asset']}-{i}{ext}"
            im.filepath_raw = f"//{im.name}"


def shape(kind, size):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if kind == "floor":
        bpy.ops.mesh.primitive_plane_add(size=size)
    elif kind == "cube":
        bpy.ops.mesh.primitive_cube_add(size=size, location=(0, 0, size / 2))
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=64, ring_count=32, radius=size / 2, location=(0, 0, size / 2)
        )
        bpy.ops.object.shade_smooth()


def paint(objs, rgb):
    for o in objs:
        if o.type != "MESH":
            continue
        if not o.data.materials:
            o.data.materials.append(bpy.data.materials.new("surface"))
        for k, m in enumerate(o.data.materials):
            if m is None:
                m = o.data.materials[k] = bpy.data.materials.new("surface")
            m.use_nodes = True
            nt = m.node_tree
            n = next((x for x in nt.nodes if x.type == "BSDF_PRINCIPLED"), None)
            if n is None:
                n = nt.nodes.new("ShaderNodeBsdfPrincipled")
                end = next((x for x in nt.nodes if x.type == "OUTPUT_MATERIAL"), None)
                end = end or nt.nodes.new("ShaderNodeOutputMaterial")
                nt.links.new(n.outputs[0], end.inputs["Surface"])
            for link in list(n.inputs["Base Color"].links):
                nt.links.remove(link)
            n.inputs["Base Color"].default_value = (*linear(rgb), 1.0)


def open_model():
    """The model's objects in a scene of their own, its movement starting at frame 1."""
    if job["file"].lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=job["file"], load_ui=False, use_scripts=False)
        start = bpy.context.scene.frame_start
    else:
        b.load(job["file"], bake=False, fps=job["fps"])
        first = min((a.frame_range[0] for a in bpy.data.actions), default=1)
        start = 0 if first < 1 else 1  # importers put second 0 on frame 0 or 1
    scene = bpy.context.scene
    if "motion" not in job:  # (else its own movement is taken off)
        # (the FBX importer sets the scene to the file's own rate)
        retime(start, job["fps"] * scene.render.fps_base / scene.render.fps)
    scene.render.fps_base = 1
    # pushed back after an edit, the file starts where its keys now do
    scene.frame_start, scene.frame_end = 1, max(1, moves()[1])
    for s in list(bpy.data.scenes):
        if s != scene:
            bpy.data.scenes.remove(s)
    for o in list(scene.objects):
        if o.type in ("CAMERA", "LIGHT"):  # the scene has its own
            bpy.data.objects.remove(o)


def op_asset():
    """<name> holds one empty that shows <name>_parts at its size, its foot at the origin; the
    parts themselves are in the file's scene as they came, to edit."""
    name = job["asset"]
    if job.get("shape") == "cloth":
        return op_cloth()
    if "shape" in job:
        shape(job["shape"], job["size"])
    else:
        open_model()
    scene = bpy.context.scene
    scene.render.fps = job["fps"]
    scene.frame_set(1)
    make_way()
    for c in list(bpy.data.collections):
        c.use_fake_user = False
    objs = shown_objects()
    if "color" in job:
        paint(bpy.data.objects, job["color"])
    if "motion" in job:
        import prod_act_blend as act

        actor = act.at_rest(
            objs
        )  # its size is that of the model standing, not of a pose
    parts = collect(f"{name}_parts", objs)
    # each part is in the scene once, by <name>_parts; what a render hides is not measured
    for c in list(scene.collection.children):
        if c != parts:
            c.use_fake_user = True
            scene.collection.children.unlink(c)
    found = world_box() or moving_box(scene)
    if not found:
        raise SystemExit("there is no mesh in the model")
    lo, hi = found
    size = job.get("scale", 1.0)
    if "height" in job:
        if hi[2] - lo[2] <= 1e-9:
            raise SystemExit("a flat model has no height: use scale")
        size = job["height"] / (hi[2] - lo[2])
    elif "fit" in job:
        size = job["fit"] / max(1e-9, *(h - n for n, h in zip(lo, hi)))
    foot = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))
    if "motion" in job:
        act.move(actor, job["motion"], job["frames"], job["fps"])
        scene.frame_end = job["frames"]
    if "cloth" in job or "hair" in job:
        import prod_sim_blend as sim

        place = sim.Place(
            Matrix.Translation(-foot * size) @ Matrix.Scale(size, 4), job.get("carry")
        )
        if "cloth" in job:
            objs = sim.wear(objs, job["cloth"], place, job["frames"], job["fps"])
        if "hair" in job:
            rgba = (*linear(job["hair"]["color"]), 1.0)
            rig = actor if "motion" in job else None
            sim.grow_hair(
                name,
                objs,
                job["hair"],
                place,
                job["frames"],
                job["fps"],
                rgba,
                rig,
            )
        place.close()
        for o in list(scene.collection.objects):  # the new ones, among the parts
            scene.collection.objects.unlink(o)
            if o.name not in parts.objects:
                parts.objects.link(o)
        scene.frame_end = max(scene.frame_end, job["frames"])
    show(name, parts, size, foot)


def show(name, parts, size, foot):
    """<name>: one empty that shows the parts at their size; the file saved, its box told."""
    lo, hi = moving_box(bpy.context.scene)
    root = bpy.data.objects.new(f"{name}_root", None)
    root.instance_type, root.instance_collection = "COLLECTION", parts
    root.scale, root.location = (size,) * 3, -foot * size
    shown = bpy.data.collections.new(name)
    if shown.name != name:
        raise SystemExit(f"the collection could not be called {name}")
    shown.objects.link(root)
    shown.use_fake_user = (
        True  # not in the file's own scene: the parts would show twice
    )
    bpy.ops.file.pack_all()
    name_apart()
    save_blend(job["out"])
    b.done(
        box={
            "lo": [(v - f) * size for v, f in zip(lo, foot)],
            "hi": [(v - f) * size for v, f in zip(hi, foot)],
        }
    )


def op_cloth():
    """A cloth of its own, where it is: a flag's pole and a curtain's middle at the origin, one that
    falls over an asset at that asset's place."""
    import prod_sim_blend as sim

    bpy.ops.wm.read_factory_settings(use_empty=True)
    name, scene = job["asset"], bpy.context.scene
    scene.render.fps = job["fps"]
    other = (sim.np.zeros((1, 0, 3)), sim.np.zeros((0, 3), int))
    if "over" in job:
        with bpy.data.libraries.load(job["over_file"], link=True) as (_have, want):
            want.collections = [job["over"]]
        o = bpy.data.objects.new("over", None)
        o.instance_type, o.instance_collection = "COLLECTION", want.collections[0]
        scene.collection.objects.link(o)
        other = sim.over_time(job["frames"], lambda: sim.body(sim.Place(Matrix())))
        bpy.data.objects.remove(o)
        bpy.data.libraries.remove(bpy.data.libraries[0])
    place = sim.Place(Matrix(), job.get("carry"))
    way = place.way if (place.way or {}).get("over") else None
    o = sim.make_sheet(name, job, other, job["frames"], job["fps"], place, way)
    place.close()
    paint([o], job.get("color", [200, 200, 200]))
    parts = collect(f"{name}_parts", [o])
    scene.frame_end = job["frames"]
    show(name, parts, 1.0, Vector())


DIM = {
    "soft": 0.28,
    "studio": 0.12,
    "dramatic": 0.12,
    "top": 0.17,
    "neon": 0.15,
    "outdoor": 0.65,
}


def op_lights():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # the presets were set for AgX, which holds back what plain colours would burn out
    power = job["power"] * DIM.get(job.get("preset"), 1.0)
    if "lamps" in job:
        for i, x in enumerate(job["lamps"], 1):
            b.area(
                f"lamp{i}",
                x["at"],
                x["power"] * power,
                x["size"],
                linear(x["color"]),
                x["look"],
            )
    elif job["preset"] == "outdoor":
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy = 4.0 * power
        o = bpy.data.objects.new("sun", sun)
        bpy.context.scene.collection.objects.link(o)
        o.rotation_euler = (math.radians(50), 0, math.radians(35))
    else:
        s = job["scale"]  # the presets are for a model 1 unit across
        if job["preset"] == "neon":
            rows = [
                ("pink", (1.6, -1.2, 1.2), 260, 0.6, (1.0, 0.2, 0.6)),
                ("cyan", (-1.6, -1.2, 1.2), 260, 0.6, (0.1, 0.7, 1.0)),
                ("rim", (0.0, 1.8, 1.6), 120, 0.6, (1, 1, 1)),
            ]
        else:
            rows = [(*r, (1, 1, 1)) for r in b.LIGHTS[job["preset"]]]
        for name, at, p, size, rgb in rows:
            at = [v * s for v in at]
            b.area(name, at, p * power * s * s, size * s, rgb, (0, 0, 0.35 * s))
        # a big lamp close to the floor would light it in a hard-edged patch
        bpy.context.view_layer.update()
        for o in bpy.context.scene.objects:
            half = o.data.size / 2
            low = min(
                (o.matrix_world @ Vector((x, y, 0))).z
                for x in (-half, half)
                for y in (-half, half)
            )
            o.location.z += max(0.0, 0.4 * s - low)
    collect(job["lights"], list(bpy.context.scene.objects))
    save_blend(job["out"])
    b.done()


linked = {}


def link(folder, name, as_name):
    path = os.path.join(job["out"], folder, f"{name}.blend")
    if path not in linked:
        with bpy.data.libraries.load(path, link=True, relative=True) as (_have, want):
            want.collections = [name]
        linked[path] = want.collections[0]
    o = bpy.data.objects.new(as_name, None)
    o.instance_type = "COLLECTION"
    o.instance_collection = linked[path]
    bpy.context.scene.collection.objects.link(o)
    return o


def world(rgb, ambient):
    """The background as the camera sees it, its light on the scene by `ambient`."""
    w = bpy.data.worlds.new("world")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        bg = nt.nodes.new("ShaderNodeBackground")
        end = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs[0], end.inputs["Surface"])
    bg.inputs["Color"].default_value = (*linear(rgb), 1)
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMapRange")
    mix.inputs["To Min"].default_value = ambient
    mix.inputs["To Max"].default_value = 1.0
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs["Value"])
    nt.links.new(mix.outputs["Result"], bg.inputs["Strength"])


def gpu(scene):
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
            return


def place_parts(frames):
    from prod_sim_blend import go

    link("lights", job["lights"], f"lights_{job['lights']}")
    for as_name, u in job["use"].items():
        o = link("assets", u["asset"], as_name)
        o["use"] = as_name  # Blender adds .001 to a name that is taken
        o.location, o.scale = u["at"], (u["scale"],) * 3
        o.rotation_euler = (0, 0, math.radians(u["turn"]))
        if frames > 1 and ("to" in u or "turn_to" in u):
            go(
                o,
                (1, u["at"], u["turn"]),
                (frames, u.get("to", u["at"]), u.get("turn_to", u["turn"])),
            )


def place_camera(scene, frames):
    c = job["camera"]
    data = bpy.data.cameras.new("camera")
    data.lens, data.clip_start, data.clip_end = c["lens"], 0.01, 1e6
    cam = bpy.data.objects.new("camera", data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.rotation_mode = "QUATERNION"
    a, look = Vector(c["at"]), Vector(c["look"])
    cam.location, cam.rotation_quaternion = a, (look - a).to_track_quat("-Z", "Y")
    if frames == 1 or not ("to" in c or "look_to" in c):
        return
    a2, look2 = Vector(c.get("to", c["at"])), Vector(c.get("look_to", c["look"]))
    last = cam.rotation_quaternion.copy()
    for f in range(
        1, frames + 1
    ):  # aimed on every frame, so it keeps looking at the point
        t = (f - 1) / (frames - 1)
        t = t * t * (3 - 2 * t)  # starts and stops softly
        at = a.lerp(a2, t)
        q = (look.lerp(look2, t) - at).to_track_quat("-Z", "Y")
        q.make_compatible(last)
        last = q.copy()
        cam.location, cam.rotation_quaternion = at, q
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)


PASSES = (
    "z", "vector", "normal", "position", "diffuse_direct", "diffuse_indirect", "diffuse_color",
    "glossy_direct", "glossy_indirect", "glossy_color", "emit", "environment", "ambient_occlusion",
    "cryptomatte_object", "cryptomatte_material", "cryptomatte_asset",
)  # fmt: skip


def write_usd(name, frames):
    path = fresh(os.path.join(job["out"], "usd", name, f"{name}.usdc"))
    # a folder a shot: two models can both call a texture Image_0
    # cloth and hair play their keys by time, which USD has no word for: points on every frame
    bpy.ops.wm.usd_export(
        filepath=path, export_animation=frames > 1, export_shapekeys=not job["points"]
    )
    files = []
    folder = os.path.join(job["out"], "usd", name)
    for d, _dirs, names in os.walk(folder):
        files += [os.path.relpath(os.path.join(d, n), job["out"]) for n in names]
    return files


def op_shot():
    out, name, frames = job["out"], job["shot"], job["frames"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    path = fresh(os.path.join(out, "shots", f"{name}.blend"))
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(
        filepath=path
    )  # relative links need the file to have a place
    scene.render.fps = job["fps"]
    scene.frame_start, scene.frame_end = 1, frames
    place_parts(frames)
    place_camera(scene, frames)
    scene.frame_set(1)
    world(job["background"], job["ambient"])
    scene.render.engine = "CYCLES"
    gpu(scene)
    scene.cycles.samples = job["samples"]
    scene.cycles.use_denoising = True
    scene.cycles.denoising_use_gpu = scene.cycles.device == "GPU"
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = job["size"]
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX" if job["tone"] == "film" else "Standard"
    if job["passes"] != "0":
        for p in PASSES:
            setattr(scene.view_layers[0], f"use_pass_{p}", True)
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    files = [f"shots/{name}.blend"]
    if job["usd"]:
        files += write_usd(name, frames)
    im = scene.render.image_settings
    want = {"0": [], "still": [(frames + 1) // 2], "all": range(1, frames + 1)}[
        job["passes"]
    ]
    for f in range(1, frames + 1):
        scene.frame_set(f)
        if f in want:
            exr = f"exr/{name}.exr" if len(want) == 1 else f"exr/{name}/{f:04d}.exr"
            im.media_type = "MULTI_LAYER_IMAGE"
            im.file_format = "OPEN_EXR_MULTILAYER"
            im.color_depth, im.exr_codec = "16", "ZIP"  # depth and mattes stay 32-bit
            scene.render.filepath = fresh(os.path.join(out, exr))
            files.append(exr)
        bpy.ops.render.render(write_still=f in want)
        im.media_type = "IMAGE"
        im.file_format, im.color_mode, im.color_depth = "PNG", "RGB", "8"
        png = os.path.join(job["png"], f"{f:04d}.png")
        bpy.data.images["Render Result"].save_render(png, scene=scene)
    b.done(files=sorted(set(files)), device=scene.cycles.device)


{"scene_asset": op_asset, "scene_lights": op_lights, "scene_shot": op_shot}[job["op"]]()
