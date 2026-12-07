"""Dusk Sculpture: iridescent glass ring, gold core and floating light orbs over still water.
Usage: blender -b --factory-startup -P dusk_sculpture.py -- <out_dir> [preview]
"""

import math
import os
import random
import sys

import bpy  # provided by Blender

args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
preview = "preview" in args
out_dir = [a for a in args if a != "preview"][-1] if args else "/tmp"
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- GPU ----------
prefs = bpy.context.preferences.addons["cycles"].preferences
# OptiX when its libraries are set up (wsl/optix-setup), else CUDA.
for backend in ("OPTIX", "CUDA"):
    prefs.compute_device_type = backend
    prefs.refresh_devices()
    if any(d.type == backend for d in prefs.devices):
        break
for d in prefs.devices:
    d.use = d.type == backend
print("GPU_BACKEND", backend)
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = 64 if preview else 384
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 16
scene.cycles.transmission_bounces = 16
scene.cycles.glossy_bounces = 8
scene.render.resolution_x, scene.render.resolution_y = (
    (960, 540) if preview else (1920, 1080)
)
scene.render.resolution_percentage = 100
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
except TypeError as e:  # enum value not offered by this Blender version
    print("look skipped", e)


def set_in(node, names, value):
    for n in names if isinstance(names, (list, tuple)) else [names]:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return True
    print("input missing", names)
    return False


def principled(
    name,
    color,
    metallic=0.0,
    rough=0.5,
    transmission=0.0,
    ior=1.45,
    emission=None,
    strength=0.0,
    coat=0.0,
    thin_film=0.0,
):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    set_in(b, "Base Color", (*color, 1))
    set_in(b, "Metallic", metallic)
    set_in(b, "Roughness", rough)
    set_in(b, ["Transmission Weight", "Transmission"], transmission)
    set_in(b, "IOR", ior)
    if coat:
        set_in(b, ["Coat Weight", "Clearcoat"], coat)
    if thin_film:
        set_in(b, "Thin Film Thickness", thin_film)
        set_in(b, "Thin Film IOR", 1.6)
    if emission:
        set_in(b, ["Emission Color", "Emission"], (*emission, 1))
        set_in(b, "Emission Strength", strength)
    return m, b


# ---------- World: dusk gradient ----------
world = bpy.data.worlds.new("Dusk")
scene.world = world
world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links
bg = wn["Background"]
tc = wn.new("ShaderNodeTexCoord")
sep = wn.new("ShaderNodeSeparateXYZ")
mr = wn.new("ShaderNodeMapRange")
mr.inputs["From Min"].default_value = -0.05
mr.inputs["From Max"].default_value = 0.55
ramp = wn.new("ShaderNodeValToRGB")
cr = ramp.color_ramp
cr.elements[0].position, cr.elements[0].color = 0.0, (1.0, 0.42, 0.12, 1)
cr.elements[1].position, cr.elements[1].color = 1.0, (0.012, 0.02, 0.07, 1)
e = cr.elements.new(0.22)
e.color = (0.75, 0.16, 0.32, 1)
e = cr.elements.new(0.5)
e.color = (0.12, 0.06, 0.25, 1)
wl.new(tc.outputs["Generated"], sep.inputs[0])
wl.new(sep.outputs["Z"], mr.inputs["Value"])
wl.new(mr.outputs["Result"], ramp.inputs["Fac"])
wl.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.2

# ---------- Water ----------
bpy.ops.mesh.primitive_plane_add(size=200)
water = bpy.context.object
wm, wb = principled("Water", (0.01, 0.015, 0.03), rough=0.03, coat=0.0)
nt = wm.node_tree
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 3.0
set_in(noise, "Detail", 4.0)
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.04
nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], wb.inputs["Normal"])
water.data.materials.append(wm)

# ---------- Glass ring ----------
bpy.ops.mesh.primitive_torus_add(
    major_radius=1.55,
    minor_radius=0.32,
    major_segments=96,
    minor_segments=32,
    location=(0, 0, 1.95),
    rotation=(math.radians(90), 0, math.radians(18)),
)
ring = bpy.context.object
ring.modifiers.new("sub", "SUBSURF").levels = 1
bpy.ops.object.shade_smooth()
gm, _ = principled(
    "IridescentGlass",
    (0.95, 0.97, 1.0),
    rough=0.02,
    transmission=1.0,
    ior=1.5,
    thin_film=520.0,
)
ring.data.materials.append(gm)

# ---------- Gold core ----------
bpy.ops.mesh.primitive_uv_sphere_add(
    radius=0.62, segments=96, ring_count=48, location=(0, 0, 1.95)
)
core = bpy.context.object
bpy.ops.object.shade_smooth()
au, _ = principled("Gold", (1.0, 0.71, 0.33), metallic=1.0, rough=0.12)
core.data.materials.append(au)

# ---------- Plinth ----------
bpy.ops.mesh.primitive_cylinder_add(
    radius=0.9, depth=0.25, vertices=96, location=(0, 0, 0.125)
)
plinth = bpy.context.object
bev = plinth.modifiers.new("bev", "BEVEL")
bev.width = 0.03
bev.segments = 4
bpy.ops.object.shade_smooth()
stone, _ = principled("BlackStone", (0.02, 0.02, 0.025), rough=0.25, coat=1.0)
plinth.data.materials.append(stone)

# ---------- Floating orbs on a spiral ----------
orb_colors = [(1.0, 0.35, 0.05), (1.0, 0.12, 0.3), (0.2, 0.4, 1.0), (1.0, 0.7, 0.2)]
for i in range(26):
    t = i / 26
    ang = t * math.tau * 2.2 + 0.6
    r = 2.3 + 1.4 * t
    z = 0.35 + 3.2 * t + random.uniform(-0.15, 0.15)
    size = random.uniform(0.035, 0.09)
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=size,
        segments=24,
        ring_count=12,
        location=(r * math.cos(ang), r * math.sin(ang), z),
    )
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    c = orb_colors[i % len(orb_colors)]
    om, _ = principled(f"Orb{i}", c, emission=c, strength=random.uniform(1.2, 2.5))
    o.data.materials.append(om)


# ---------- Lights ----------
def area(name, loc, energy, color, size):
    bpy.ops.object.light_add(type="AREA", location=loc)
    light = bpy.context.object
    light.name = name
    light.data.energy, light.data.color, light.data.size = energy, color, size
    c = light.constraints.new("TRACK_TO")
    c.target = core
    c.track_axis, c.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
    return light


# The water does not receive these lights (light linking), so their mirror
# images do not show as bright patches on it; the glass still catches them.
no_water = bpy.data.collections.new("LitExceptWater")
no_water.objects.link(water)
no_water.collection_objects[0].light_linking.link_state = "EXCLUDE"
for light in (
    area("RimWarm", (-3.5, 5.5, 3.2), 2200, (1.0, 0.55, 0.3), 4),
    area("FillCool", (5.0, -3.0, 4.5), 500, (0.45, 0.55, 1.0), 6),
    area("Key", (-2.5, -4.5, 5.5), 700, (1.0, 0.9, 0.85), 2),
):
    light.light_linking.receiver_collection = no_water

# ---------- Camera ----------
bpy.ops.object.empty_add(location=(0, 0, 1.85))
aim = bpy.context.object
bpy.ops.object.camera_add(location=(3.2, -13.5, 1.05))
cam = bpy.context.object
scene.camera = cam
cam.data.lens = 55
c = cam.constraints.new("TRACK_TO")
c.target = aim
c.track_axis, c.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
cam.data.dof.use_dof = True
cam.data.dof.focus_object = core
cam.data.dof.aperture_fstop = 4.0

os.makedirs(out_dir, exist_ok=True)
scene.render.filepath = os.path.join(
    out_dir, "dusk_sculpture_preview.png" if preview else "dusk_sculpture.png"
)
bpy.ops.render.render(write_still=True)
print("RENDER_DONE", scene.render.filepath)
