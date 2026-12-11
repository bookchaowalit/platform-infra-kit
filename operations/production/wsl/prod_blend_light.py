"""Real light for the prod Blender scripts (prod_rig_blend.py,
prod_model3d_blend.py): Cycles on the GPU with three soft lights that turn with
the camera, and the model's own colours kept.

PROD_BLEND_KEY sets the key light (watts at 1 m, default 100).
"""

import os

import bpy
from mathutils import Vector

KEY = float(os.environ.get("PROD_BLEND_KEY", "100"))


def from_trimesh(path):
    """True when the glTF file was written by trimesh (prod model3d's files):
    its vertex colours are then sRGB bytes."""
    with open(path, "rb") as f:
        return b"mikedh/trimesh" in f.read(4096)


def real_light(scene, meshes, floor, pivot, span, srgb_vertex, key=None):
    """Cycles on the GPU: a soft key light, a fill, a rim from behind, real
    shadows on the floor; the lights turn with the camera. False when Cycles
    finds no GPU (the Workbench look stays). span: the model's size, which
    places the lights; srgb_vertex: the file's vertex colours are sRGB bytes
    (trimesh writes them so, prod model3d's files)."""
    key = KEY if key is None else key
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
        if srgb_vertex:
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
    for name, energy, size_, at in (
        ("key", key, 1.5, (-1.4, -1.6, 1.8)),
        ("fill", key * 0.3, 2.5, (1.8, -1.2, 0.8)),
        ("rim", key * 0.8, 1.0, (0.6, 2.0, 1.6)),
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
