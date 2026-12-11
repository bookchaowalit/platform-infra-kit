"""Blender script for prod rig: a rigged .glb in, a moving model and a video out.

  blender -b --factory-startup -P prod_rig_blend.py -- <rigged.glb> <out-stem> <move> <seconds> <strength> <size> <bones 0|1> <front +Y|-Y> [face]

<move> is idle, wiggle, hop, walk or run. idle, wiggle and hop are made from the
bones themselves, so they work on any skeleton (animal, toy, plant, object):
bones further from the root swing more, each a little later than its parent.
walk and run need legs (prod_rig_gait.py finds them; exit 3 when there are
none). <front> is the file's own front in Blender (prod_rig.py reads it from
the file); [face] (front, back, left, right) turns it when the guess is wrong.
The camera starts on the side the model faces (walk and run: its right side).
Every clip loops.
Writes <out-stem>.glb (the rig and the motion; game engines, three.js, Quick
Look), <out-stem>.fbx (Blender, Unity, Unreal), frames <out-stem>_frames/
(the motion, turning slowly; prod_rig.py makes the .mp4; drawn with real light
in Cycles on the GPU when PROD_RIG_LIGHT=real) and, with bones 1,
<out-stem>_bones.png (the skeleton over the model).
"""

import math
import os
import sys

import bpy
from mathutils import Euler, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prod_rig_gait as gait  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1 :]
src, stem, move = argv[0], argv[1], argv[2]
seconds, strength, size = float(argv[3]), float(argv[4]), int(argv[5])
show_bones = argv[6] == "1"
front = Vector((0, 1 if argv[7] == "+Y" else -1, 0))
trimesh_file = argv[7] == "+Y"  # prod_rig.py: +Y means the file came from trimesh
face = argv[8] if len(argv) > 8 else ""
FPS = 24

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
scene = bpy.context.scene
arms = [o for o in scene.objects if o.type == "ARMATURE"]
meshes = [o for o in scene.objects if o.type == "MESH"]
if not arms or not meshes:
    sys.exit(f"no skeleton or no mesh in {src}")
arm = arms[0]
# keep the meshes the bones move (the glTF importer adds an Icosphere bone shape)
skinned = [m for m in meshes if m.find_armature() == arm or m.parent == arm]
for m in meshes:
    if m not in skinned:
        bpy.data.objects.remove(m, do_unlink=True)
meshes = skinned
if not meshes:
    sys.exit(f"no mesh moved by the skeleton in {src}")


def bounds():
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


# fit the model in a 1 m box standing on the floor: everything under one empty
fit = bpy.data.objects.new("fit", None)
scene.collection.objects.link(fit)
for o in list(scene.objects):
    if o.parent is None and o != fit:
        mw = o.matrix_world.copy()
        o.parent = fit
        o.matrix_world = mw
bpy.context.view_layer.update()
lo, hi = bounds()
s = 1.0 / max(hi - lo)
fit.scale = (s, s, s)
bpy.context.view_layer.update()
lo, hi = bounds()
fit.location = -Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
bpy.context.view_layer.update()
lo, hi = bounds()
height = hi.z - lo.z

bones = arm.pose.bones
depth = {}
for b in bones:
    d, p = 0, b.parent
    while p:
        d, p = d + 1, p.parent
    depth[b.name] = d
deepest = max(depth.values()) or 1

frames = max(24, round(seconds * FPS))
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, frames


def skin_thickness():
    """bones -> how thick the body is around the last two bones of the chain
    (median distance of the corners they move from the bones): a head is thick,
    a tail's end thin, whichever stands higher or moves more of the mesh."""
    from mathutils.geometry import intersect_point_line

    corners = []
    for m in meshes:
        names = {g.index: g.name for g in m.vertex_groups}
        for v in m.data.vertices:
            moved = {names.get(g.group) for g in v.groups if g.weight > 0.3}
            if moved:
                corners.append((m.matrix_world @ v.co, moved))

    def thickness(chain):
        end = chain[-2:]
        ends = {b.name for b in end}
        segs = [
            (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local)
            for b in end
        ]
        ds = []
        for co, moved in corners:
            if moved & ends:
                best = None
                for h, t in segs:
                    _, f = intersect_point_line(co, h, t)
                    q = h + (t - h) * min(max(f, 0.0), 1.0)
                    d = (co - q).length
                    best = d if best is None else min(best, d)
                ds.append(best)
        ds.sort()
        return ds[len(ds) // 2] if ds else 0.0

    return thickness


body = None
if move in gait.GAITS:
    try:
        body = gait.setup(arm, lo.z, height, move, front, face, skin_thickness())
    except gait.NoLegs as e:
        print(f"NOLEGS {e}")
        sys.exit(3)
    print("body", gait.describe(body))
    # whole steps only, so the clip loops
    cycles = max(1, round(seconds * gait.GAITS[move]["rate"]))
else:
    cycles = {"idle": 1, "wiggle": 2, "hop": 2}[move]
    amp = {"idle": 6.0, "wiggle": 16.0, "hop": 8.0}[move] * strength

arm.animation_data_create()
action = bpy.data.actions.new(f"{move}")
arm.animation_data.action = action
for b in bones:
    b.rotation_mode = "QUATERNION" if body else "XYZ"


def up_in(pb, metres):
    """A world-space lift of the whole model, as a root bone location."""
    m = (arm.matrix_world @ pb.bone.matrix_local).to_3x3()
    return m.inverted() @ Vector((0, 0, metres))


STEP = 2  # a key every 2 frames, smooth enough and small files
for f in range(1, frames + 1, STEP):
    t = (f - 1) / frames  # 0..1, the clip loops
    if body:
        for b in bones:
            b.rotation_quaternion = Quaternion()
            b.location = Vector((0, 0, 0))
        lift = gait.pose(arm, body, move, t, cycles, strength, height)
        for b in bones:
            if b.parent is None:
                b.location = up_in(b, lift)
                b.keyframe_insert("location", frame=f)
            b.keyframe_insert("rotation_quaternion", frame=f)
        continue
    for b in bones:
        d = depth[b.name] / deepest  # 0 at the root, 1 at the tips
        if b.parent is None:
            b.rotation_euler = Euler((0, 0, 0))
            b.location = Vector((0, 0, 0))
            if move == "hop":
                lift = max(0.0, math.sin(2 * math.pi * cycles * t))
                b.location = up_in(b, 0.12 * strength * lift)
            elif move == "idle":
                b.location = up_in(b, 0.008 * math.sin(2 * math.pi * t))
            b.keyframe_insert("location", frame=f)
            b.keyframe_insert("rotation_euler", frame=f)
            continue
        a = math.radians(amp * (0.25 + 0.75 * d))
        lag = 2 * math.pi * (0.18 * depth[b.name])
        w = 2 * math.pi * cycles * t
        b.rotation_euler = Euler(
            (
                a * math.sin(w - lag),
                0.0,
                a * 0.6 * math.sin(w - lag + math.pi / 3),
            )
        )
        b.keyframe_insert("rotation_euler", frame=f)
# the last key equals the first, so the loop has no jump
scene.frame_set(1)

stem_name = stem.rsplit("/", 1)[-1]
action.name = stem_name  # <name>_<move>

# exports
for o in scene.objects:
    o.select_set(o in meshes or o == arm or o == fit)
bpy.ops.export_scene.fbx(
    filepath=stem + ".fbx",
    use_selection=True,
    bake_anim=True,
    add_leaf_bones=False,
    path_mode="COPY",
    embed_textures=True,
)
bpy.ops.export_scene.gltf(
    filepath=stem + ".glb",
    export_format="GLB",
    export_animations=True,
    export_animation_mode="ACTIONS",
    export_force_sampling=True,
    export_frame_range=True,
)

# preview video: Workbench, studio light, grey floor, slow half turn
scene.render.engine = "BLENDER_WORKBENCH"
sh = scene.display.shading
sh.light = "STUDIO"
uv = any(m.data.uv_layers for m in meshes)
sh.color_type = "TEXTURE" if uv else "VERTEX"
if not uv and not any(m.data.color_attributes for m in meshes):
    sh.color_type = "MATERIAL"
sh.show_shadows = False  # 25x slower on the CPU renderer
sh.show_cavity = True
sh.background_type = "VIEWPORT"
sh.background_color = (0.16, 0.16, 0.17)
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x = scene.render.resolution_y = size

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
floor = bpy.context.active_object
floor.data.materials.append(bpy.data.materials.new("floor"))
floor.data.materials[0].diffuse_color = (0.32, 0.32, 0.34, 1)

mid = Vector((0, 0, height * 0.5))
pivot = bpy.data.objects.new("pivot", None)
scene.collection.objects.link(pivot)
pivot.location = mid
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.lens = 50
scene.collection.objects.link(cam)
cam.parent = pivot
dist = 1.9  # the model fills about two thirds of the frame
cam.location = Vector((0, -dist, 0.35 * dist))
cam.rotation_euler = Euler((math.radians(71), 0, 0))
scene.camera = cam
# a slow turn of 70 degrees around the model's front; walking from its side
look = gait.facing(front, face) if face else front
base = math.degrees(math.atan2(look.x, -look.y))
start, end = base - 35, base + 35
if body:  # from the right side round to three-quarter front
    right = body["side"]
    start = math.degrees(math.atan2(right.x, -right.y))
    end = start + 60
pivot.rotation_euler = Euler((0, 0, math.radians(start)))
pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = Euler((0, 0, math.radians(end)))
pivot.keyframe_insert("rotation_euler", frame=frames)


KEY = float(os.environ.get("PROD_RIG_KEY", "100"))  # key light, watts at 1 m


def real_light():
    """Cycles on the GPU: a soft key light, a fill, a rim from behind, real
    shadows on the floor; the lights turn with the camera. False when Cycles
    finds no GPU (the Workbench look stays)."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            break
    else:
        return False
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    cy.device = "GPU"
    cy.samples = 24
    cy.adaptive_threshold = 0.03
    cy.use_adaptive_sampling = True
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    cy.denoising_use_gpu = True
    cy.max_bounces = 4
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"  # cartoon colours as drawn
    world = bpy.data.worlds.new("world")
    world.color = (0.16, 0.16, 0.17)
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (
        0.05,
        0.055,
        0.065,
        1,
    )
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    scene.world = world
    # the model's own colours: a picture texture stays as imported; vertex
    # colours (no texture) get a material that reads them
    for m in meshes:
        if not m.data.color_attributes:
            continue
        mats = [s.material for s in m.material_slots if s.material]
        if any(
            n.type == "TEX_IMAGE"
            for mt in mats
            if mt.node_tree
            for n in mt.node_tree.nodes
        ):
            continue
        mt = bpy.data.materials.new("colours")
        mt.use_nodes = True
        nodes = mt.node_tree.nodes
        bsdf = nodes["Principled BSDF"]
        attr = nodes.new("ShaderNodeVertexColor")
        attr.layer_name = m.data.color_attributes[0].name
        colour = attr.outputs["Color"]
        if trimesh_file:
            # trimesh (prod model3d) writes the picture's sRGB bytes as glTF
            # vertex colours, which Blender reads as linear: undo that
            gamma = nodes.new("ShaderNodeGamma")
            gamma.inputs["Gamma"].default_value = 2.2
            mt.node_tree.links.new(colour, gamma.inputs["Color"])
            colour = gamma.outputs["Color"]
        mt.node_tree.links.new(colour, bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.6
        m.data.materials.clear()
        m.data.materials.append(mt)
    fm = bpy.data.materials.new("floor_real")
    fm.use_nodes = True
    fb = fm.node_tree.nodes["Principled BSDF"]
    fb.inputs["Base Color"].default_value = (0.10, 0.10, 0.11, 1)
    fb.inputs["Roughness"].default_value = 0.8
    floor.data.materials.clear()
    floor.data.materials.append(fm)
    span = max(height, 0.5)
    for name, energy, size_, at in (
        ("key", KEY, 1.5, (-1.4, -1.6, 1.8)),
        ("fill", KEY * 0.3, 2.5, (1.8, -1.2, 0.8)),
        ("rim", KEY * 0.8, 1.0, (0.6, 2.0, 1.6)),
    ):
        lt = bpy.data.lights.new(name, "AREA")
        lt.energy = energy * span * span
        lt.size = size_ * span
        ob = bpy.data.objects.new(name, lt)
        scene.collection.objects.link(ob)
        ob.parent = pivot
        ob.visible_camera = False  # light the model, never show the lamp
        ob.location = Vector(at) * span
        aim = ob.constraints.new("TRACK_TO")
        aim.target = pivot
        aim.track_axis = "TRACK_NEGATIVE_Z"
        aim.up_axis = "UP_Y"
    return True


light = os.environ.get("PROD_RIG_LIGHT", "studio")
if light == "real" and not real_light():
    print("light: no GPU for Cycles, kept the studio look")

scene.render.image_settings.file_format = "PNG"
scene.render.filepath = stem + "_frames/"
bpy.ops.render.render(animation=True)
print("bones", len(bones), "frames", frames)
if not show_bones:
    sys.exit(0)

# skeleton picture: each bone drawn as an orange stick, on its own
scene.frame_set(1)
pivot.animation_data_clear()
pivot.rotation_euler = Euler((0, 0, math.radians(start)))
mat = bpy.data.materials.new("bone")
mat.diffuse_color = (1.0, 0.45, 0.1, 1)
r = 0.006 * max(1.0, height)
for pb in arm.pose.bones:
    head = arm.matrix_world @ pb.head
    tail = arm.matrix_world @ pb.tail
    vec = tail - head
    if vec.length < 1e-6:
        continue
    bpy.ops.mesh.primitive_cylinder_add(
        radius=r, depth=vec.length, location=(head + tail) / 2, vertices=8
    )
    c = bpy.context.active_object
    c.rotation_mode = "QUATERNION"
    c.rotation_quaternion = vec.to_track_quat("Z", "Y")
    c.data.materials.append(mat)
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=2 * r, location=head, segments=8, ring_count=6
    )
    bpy.context.active_object.data.materials.append(mat)
scene.render.engine = "BLENDER_WORKBENCH"
scene.view_settings.view_transform = "Standard"
sh.color_type = "MATERIAL"
for o in [*meshes, floor]:
    o.hide_render = True
scene.render.film_transparent = True  # prod_rig.py lays the bones over frame 1
scene.render.filepath = stem + "_bones.png"
bpy.ops.render.render(write_still=True)
