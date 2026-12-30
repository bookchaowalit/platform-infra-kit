"""The drawn looks of prod ai stickman (a part of prod_stickman_blend.py, which runs inside Blender):
the same story and the same movement as in 3D, with other materials and another camera.

2d    flat colours, ink lines, seen straight from the front, and drawn twelve times a second
2.5d  two tones of each colour, ink lines, and a set with depth that the camera goes through"""

import math

import bpy

INK = (0.012, 0.011, 0.018)
# eyes, brows and mouths, light, and what is as thin as a line itself: no line around them
BARE = ("ink", "limb", "glow", "glasses", "sunglasses", "mustache", "blush",
        "glint", "heart", "mouth", "tongue", "tooth")  # fmt: skip
DRAWN = 12  # drawings a second in 2d
SAMPLES = 16  # flat colours need few: only the edges are smoothed
SUN = (-0.42, -0.62, 0.66)  # where the light of the two tones comes from
# what the time of day does to every colour, and to its darker tone
LIGHT = {
    "day": (1.0, 0.98, 0.94),
    "dusk": (1.0, 0.8, 0.72),
    "night": (0.62, 0.68, 0.95),
}
SHADE = {"day": (0.62, 0.66, 0.86), "dusk": (0.6, 0.5, 0.7), "night": (0.45, 0.45, 0.72)}  # fmt: skip


def begins(times, fps):
    """The first pictures (from 0) at which what begins at these seconds is seen."""
    return sorted({math.ceil(t * fps - 1e-6) for t in times})


def drawn(i, look, fps, new=()):
    """The picture (from 0) whose drawing is seen at picture i: in 2d a drawing stays until the next
    twelfth of a second, or until something begins (new: the pictures where it does)."""
    if look != "2d" or fps <= DRAWN:
        return i
    first = math.ceil(i * DRAWN // fps * fps / DRAWN - 1e-9)
    return max([first, *(n for n in new if n <= i)])


def straight(at, to):
    """The camera of 2d: from the front, as high and as far away as it was."""
    far = math.hypot(at[0] - to[0], at[1] - to[1])
    return (to[0], to[1] - far, at[2])


def wide(at, to, lens):
    """How thick a line is: the same share of the picture near and far, a little thicker far away."""
    seen = math.dist(at, to) * 36 / lens
    return 0.0068 * seen**0.75


def widths(seen, slack=0.05):
    """[(frame, metres)] to key from [(frame, metres)] of every frame: one that hardly changes is
    left out, and before a change the old one is keyed again, so that no line grows on its way."""
    out = []
    for frame, metres in seen:
        if out and abs(metres / out[-1][1] - 1) <= slack:
            continue
        if out and out[-1][0] < frame - 1:
            out.append((frame - 1, out[-1][1]))
        out.append((frame, metres))
    return out


def _maths(nodes, links, kind, a, b=0.0):
    n = nodes.new("ShaderNodeMath")
    n.operation = kind
    for slot, v in zip(n.inputs, (a, b)):
        if isinstance(v, int | float):
            slot.default_value = v
        else:
            links.new(v, slot)
    return n.outputs[0]


def _times(nodes, links, a, b):
    """A colour times a colour."""
    n = nodes.new("ShaderNodeMix")
    n.data_type, n.blend_type = "RGBA", "MULTIPLY"
    n.inputs["Factor"].default_value = 1
    for name, v in (("A", a), ("B", b)):
        if isinstance(v, tuple):
            n.inputs[name].default_value = (*v[:3], 1)
        else:
            links.new(v, n.inputs[name])
    return n.outputs["Result"]


def _of(slot):
    """What a setting of the old shader was: a link or its value."""
    if slot.is_linked:
        return slot.links[0].from_socket
    v = slot.default_value
    return tuple(v) if hasattr(v, "__len__") else float(v)


def meeting(nodes, links):
    """0 on the ground close to what stands on it, else 1: its shadow."""
    n = nodes.new("ShaderNodeAmbientOcclusion")
    n.samples = 8
    n.inputs["Distance"].default_value = 0.3
    return _maths(nodes, links, "MULTIPLY", _maths(nodes, links, "SUBTRACT", n.outputs["AO"], 0.55), 9.0)  # fmt: skip


def redraw(m, look, time, near=True):
    """A material made of light and shine becomes one of flat colour. near: darker where things meet."""
    if not m.use_nodes:
        return
    nodes, links = m.node_tree.nodes, m.node_tree.links
    old, end = nodes.get("Principled BSDF"), nodes.get("Material Output")
    if not old or not end:
        return
    color, alpha = _of(old.inputs["Base Color"]), _of(old.inputs["Alpha"])
    glow, power = _of(old.inputs["Emission Color"]), _of(old.inputs["Emission Strength"])  # fmt: skip
    light = LIGHT[time]
    if look == "2.5d":
        n = nodes.new("ShaderNodeNewGeometry")
        dot = nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        links.new(n.outputs["Normal"], dot.inputs[0])
        dot.inputs[1].default_value = SUN
        lit = _maths(nodes, links, "MULTIPLY", _maths(nodes, links, "SUBTRACT", dot.outputs["Value"], 0.02), 22.0)  # fmt: skip
        lit = (
            lit
            if not near
            else _maths(nodes, links, "MINIMUM", lit, meeting(nodes, links))
        )
        both = nodes.new("ShaderNodeMix")
        both.data_type = "RGBA"
        links.new(lit, both.inputs["Factor"])
        both.inputs["A"].default_value = (*SHADE[time], 1)
        both.inputs["B"].default_value = (*light, 1)
        light = both.outputs["Result"]
    flat = nodes.new("ShaderNodeEmission")
    drawn = _times(nodes, links, color, light)
    if (
        not isinstance(power, float) or power > 0
    ):  # what gives light keeps its own colour
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        if isinstance(power, float):
            mix.inputs["Factor"].default_value = min(1.0, power)
        else:
            links.new(power, mix.inputs["Factor"])
        links.new(drawn, mix.inputs["A"])
        if isinstance(glow, tuple):
            mix.inputs["B"].default_value = glow
        else:
            links.new(glow, mix.inputs["B"])
        drawn = mix.outputs["Result"]
    links.new(drawn, flat.inputs["Color"])
    result = flat.outputs[0]
    if not isinstance(alpha, float) or alpha < 1:
        clear, mix = nodes.new("ShaderNodeBsdfTransparent"), nodes.new("ShaderNodeMixShader")  # fmt: skip
        if isinstance(alpha, float):
            mix.inputs[0].default_value = alpha
        else:
            links.new(alpha, mix.inputs[0])
        links.new(clear.outputs[0], mix.inputs[1])
        links.new(result, mix.inputs[2])
        result = mix.outputs[0]
    links.new(result, end.inputs["Surface"])


def ink():
    """Seen only from behind: of a shell around a shape that leaves the line around it."""
    m = bpy.data.materials.new("line")
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    nodes.clear()
    end, line = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeEmission")
    clear, mix = nodes.new("ShaderNodeBsdfTransparent"), nodes.new("ShaderNodeMixShader")  # fmt: skip
    side = nodes.new("ShaderNodeNewGeometry")
    line.inputs["Color"].default_value = (*INK, 1)
    links.new(side.outputs["Backfacing"], mix.inputs[0])
    links.new(line.outputs[0], mix.inputs[1])
    links.new(clear.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], end.inputs["Surface"])
    return m


def outline(objects, keys):
    """keys: what widths() gives."""
    line, done = ink(), {}
    for o in objects:
        if o.type != "MESH" or not o.data.materials or max(o.dimensions) < 0.09:
            continue
        me = o.data
        if me.materials[0] and me.materials[0].name.startswith(BARE):
            continue
        if me.name not in done:
            me.materials.append(line)
            done[me.name] = len(me.materials) - 1
        shell = o.modifiers.new("line", "SOLIDIFY")
        shell.offset = 1
        shell.use_flip_normals, shell.use_rim = True, False
        shell.material_offset = done[me.name]
        for frame, metres in keys:
            shell.thickness = metres
            if len(keys) > 1:
                shell.keyframe_insert("thickness", frame=frame)


def lightning(flashes, sc, fps):
    """No lamp lights a drawing: the whole picture gets brighter. flashes: [(second, 0 to 1)]."""
    for t, k in flashes:
        sc.view_settings.exposure = 1.3 * k
        sc.keyframe_insert("view_settings.exposure", frame=1 + t * fps)


def apply(look, place, cast, seen, sc):
    """After all is built and moved: cast is what gets lines, seen the width of them in every frame."""
    time = place["time"]
    wall = bpy.data.materials.get("wall")
    if (
        wall and place["kind"] != "studio"
    ):  # over the walls of a room there is more wall, not the sky
        back = sc.world.node_tree.nodes["Background"]
        col = wall.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value
        back.inputs[0].default_value = (
            *(a * b for a, b in zip(col[:3], LIGHT[time])),
            1,
        )
        back.inputs[1].default_value = 1
    own = {m.name for o in cast if o.type == "MESH" for m in o.data.materials if m}
    tones = (
        "2.5d" if place["kind"] == "city" else look
    )  # without them its houses run into each other
    for m in list(bpy.data.materials):
        redraw(m, tones, time, m.name not in own)
    outline(cast, widths(seen))
    sc.cycles.samples = min(sc.cycles.samples, SAMPLES)
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 0
    sc.cycles.transparent_max_bounces = 24
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.camera.data.dof.use_dof = False
