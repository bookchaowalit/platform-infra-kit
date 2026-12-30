"""The colours of a shot for bright screens (a part of prod_stickman_blend.py, which runs inside Blender)."""

import math

import bpy

UP = math.log2(2.03)  # the white of a drawing is 100 nits in Blender, 203 in the clip
SHINES = {
    "fire": 3.0,
    "magic": 3.0,
    "explosion": 4.0,
    "fireworks": 4.2,
    "sparks": 4.5,
}  # times white


def curves(thing):
    """The keyed values of the scene, in the old and in the layered way of Blender."""
    action = thing.animation_data.action if thing.animation_data else None
    if not action:
        return []
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    return [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]  # fmt: skip


def apply(sc):
    """After the look is made: the same light, on a screen that can show more of it."""
    drawing = sc.view_settings.view_transform == "Standard"
    sc.display_settings.display_device = "Rec.2100-PQ"
    sc.view_settings.view_transform = "Standard" if drawing else "AgX - HDR 1000 nits"
    sc.view_settings.look = "None"
    if drawing:
        sc.view_settings.exposure += UP
        for c in curves(sc):  # lightning
            if c.data_path == "view_settings.exposure":
                for k in c.keyframe_points:
                    k.co.y = min(k.co.y + UP, UP + 1.0)
    for m in bpy.data.materials:
        kind = next((k for k in SHINES if m.name.startswith(f"fx_{k}")), None)
        if not kind or not m.node_tree:
            continue
        for n in m.node_tree.nodes:
            slot = n.inputs.get("Strength" if n.type == "EMISSION" else "Emission Strength")  # fmt: skip
            if slot and not slot.is_linked:
                slot.default_value *= SHINES[kind]
    s = sc.render.image_settings
    s.file_format, s.color_mode, s.color_depth = "PNG", "RGB", "16"
