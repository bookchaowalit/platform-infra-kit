"""Pictures of a model without perspective, for prod_facerig_blend.py and prod_sculpt_blend.py: what is where on them can be
found on the model again."""

import __main__ as b  # prod_3d_blend.py, the script Blender runs
import bpy
from mathutils import Matrix, Vector

VIEWS = {  # which side of the model the face is on: (right, back)
    "front": ((1, 0, 0), (0, 1, 0)),
    "back": ((-1, 0, 0), (0, -1, 0)),
    "left": ((0, -1, 0), (1, 0, 0)),
    "right": ((0, 1, 0), (-1, 0, 0)),
}


def sides(view):
    r, back = (Vector(x) for x in VIEWS[view])
    return r, Vector((0, 0, 1)), back


def even_light(sc):
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 12
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("even")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.9, 0.9, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.0


def look(sc, axes, square, size, dest):
    """A picture without perspective of the square (u, v, side)."""
    r, up, back = axes
    u, v, side = square
    lo, hi = b.bounds([o for o in sc.objects if o.type == "MESH"])
    deep = (hi - lo).length
    cam = bpy.data.cameras.new("look")
    cam.type, cam.ortho_scale, cam.clip_end = "ORTHO", side, 10 * deep
    cam.clip_start = deep / 1000
    o = bpy.data.objects.new("look", cam)
    sc.collection.objects.link(o)
    mid = (lo + hi) / 2
    o.location = r * u + up * v + back * (mid.dot(back) - 2 * deep)
    o.rotation_euler = (
        Matrix((r, up, -back)).transposed().to_euler()
    )  # its right, its up, behind it
    sc.camera = o
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.render.filepath = dest
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(o)
