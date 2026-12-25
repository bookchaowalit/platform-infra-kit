"""Blender script for prod model3d: one .glb in, a turntable and files out.

  blender -b --factory-startup -P prod_model3d_blend.py -- <in.glb> <out-stem> <frames> <size>

  blender ... -- lighter <in.npz> (<out.npz> <faces>)...   (a mesh at its face budget)

Writes <out-stem>_frames/ (one turn; frames 0: none), <out-stem>_view0-3.png (front,
3/4, side and back), <out-stem>.usdz (opens in Quick Look on a Mac or iPhone) and
<out-stem>.stl (for a 3D printer, in millimetres, longest side 100 mm). The model is
centred, and put on a floor. PROD_MODEL3D_LIGHT=real (prod_model3d.py sets it
from LIGHT): real light and shadows, Cycles on the GPU (prod_blend_light.py);
studio, or no GPU: Workbench, quick.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prod_blend_light as blend_light  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1 :]


def lighter(src, jobs):
    """Edge collapse: small and flat faces go first, the form stays."""
    import numpy as np

    d = np.load(src)
    verts, faces = d["verts"], d["faces"]
    me = bpy.data.meshes.new("m")
    me.from_pydata(verts.tolist(), [], faces.tolist())
    me.validate()
    ob = bpy.data.objects.new("m", me)
    bpy.context.scene.collection.objects.link(ob)
    mod = ob.modifiers.new("lighter", "DECIMATE")
    mod.use_collapse_triangulate = True
    for dst, budget in jobs:
        mod.ratio = min(1.0, budget / len(faces))
        ob.update_tag()
        shown = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        got = shown.to_mesh()
        v = np.empty(len(got.vertices) * 3, np.float64)
        got.vertices.foreach_get("co", v)
        got.calc_loop_triangles()
        f = np.empty(len(got.loop_triangles) * 3, np.int32)
        got.loop_triangles.foreach_get("vertices", f)
        np.savez(dst, verts=v.reshape(-1, 3), faces=f.reshape(-1, 3))
        shown.to_mesh_clear()


if argv[0] == "lighter":
    lighter(argv[1], [(a, int(b)) for a, b in zip(argv[2::2], argv[3::2], strict=True)])
    sys.exit(0)
src, stem, frames, size = argv[0], argv[1], int(argv[2]), int(argv[3])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not objs:
    sys.exit(f"no mesh in {src}")
obj = objs[0]
bpy.context.view_layer.objects.active = obj
for o in bpy.context.scene.objects:
    o.select_set(o == obj)
obj.parent = None
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def bounds(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


# prod_model3d_run.py already turned the model glTF-upright: it stands on Z here
lo, hi = bounds(obj)
height = hi.z - lo.z
scale = 1.0 / max(hi - lo)
obj.scale = (scale, scale, scale)
bpy.ops.object.transform_apply(scale=True)
lo, hi = bounds(obj)
obj.location -= Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
bpy.ops.object.transform_apply(location=True)
lo, hi = bounds(obj)

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
shading = scene.display.shading
shading.light = "STUDIO"
shading.color_type = "TEXTURE" if obj.data.uv_layers else "VERTEX"
shading.show_shadows = True
shading.show_cavity = True
shading.cavity_type = "WORLD"
shading.background_type = "VIEWPORT"
shading.background_color = (0.16, 0.16, 0.17)
scene.render.resolution_x = scene.render.resolution_y = size
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
scene.view_settings.exposure = 0.4  # the baked colours already hold shading

bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
floor = bpy.context.active_object
floor.data.materials.append(bpy.data.materials.new("floor"))
floor.data.materials[0].diffuse_color = (0.32, 0.32, 0.34, 1)

# camera on a turning empty, aimed at the middle of the model
mid = Vector((0, 0, (hi.z - lo.z) / 2))
pivot = bpy.data.objects.new("pivot", None)
scene.collection.objects.link(pivot)
pivot.location = mid
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 50
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
cam.parent = pivot
dist = 2.6
cam.location = (0, -dist, dist * 0.35)
track = cam.constraints.new("TRACK_TO")
track.target = pivot
track.track_axis = "TRACK_NEGATIVE_Z"
track.up_axis = "UP_Y"
scene.camera = cam

if os.environ.get("PROD_MODEL3D_LIGHT", "studio") == "real":
    if blend_light.real_light(
        scene, [obj], floor, pivot, 1.0, blend_light.from_trimesh(src)
    ):
        scene.view_settings.exposure = 0.0
    else:
        print("light: no GPU for Cycles, kept the studio look")

# preview: front (the side the picture showed: glTF -Z, Blender +Y, so the
# camera starts opposite), three-quarter, side, back
FRONT = 180
views = []
for i, angle in enumerate((FRONT, FRONT + 45, FRONT + 90, FRONT + 180)):
    pivot.rotation_euler = (0, 0, math.radians(angle))
    scene.render.filepath = f"{stem}_view{i}.png"
    bpy.ops.render.render(write_still=True)
    views.append(scene.render.filepath)

# turntable
scene.frame_start, scene.frame_end = 1, max(frames, 1)
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
pivot.rotation_euler = (0, 0, math.radians(FRONT))
pivot.keyframe_insert("rotation_euler", index=2, frame=1)
pivot.rotation_euler = (0, 0, math.radians(FRONT + 360 * frames / (frames + 1)))
pivot.keyframe_insert("rotation_euler", index=2, frame=max(frames, 1))
scene.render.fps = 30
scene.render.filepath = f"{stem}_frames/"
scene.render.image_settings.file_format = "PNG"
if frames:
    bpy.ops.render.render(animation=True)

# files for other programs: only the model, not the floor or camera
for o in scene.objects:
    o.select_set(o == obj)
bpy.context.view_layer.objects.active = obj
bpy.ops.wm.usd_export(filepath=f"{stem}.usdz", selected_objects_only=True)
obj.scale = (100, 100, 100)  # STL units are read as millimetres: longest side 100 mm
bpy.ops.wm.stl_export(filepath=f"{stem}.stl", export_selected_objects=True)
print(f"BLEND done: {len(obj.data.polygons)} faces, height ratio {height:.3f}")
