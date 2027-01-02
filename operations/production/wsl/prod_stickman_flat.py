"""The drawn looks of prod ai stickman (a part of prod_stickman_blend.py, which runs inside Blender):
the same story and the same movement as in 3D, with other materials and another camera.

2d    flat colours, ink lines, seen straight from the front
2.5d  two tones of each colour, ink lines, and a set with depth that the camera goes through"""

import math

import bpy
from mathutils import Matrix

INK = (0.012, 0.011, 0.018)
# eyes, brows and mouths, light, and what is as thin as a line itself: no line around them
BARE = ("ink", "limb", "glow", "glasses", "sunglasses", "mustache", "blush",
        "glint", "tag", "pov_words", "scope", "pens", "heart", "mouth", "tongue", "tooth", "fx_")  # fmt: skip
SHINING = (
    "glint_thread",
    "glint",
    "glint_eye",
    "glint_ground",
    "glow_eye",
    "eyeball",
)  # what is left of a face in the dark
DARK = (
    "forest",
    "ruin_yard",
    "ruin",
    "doorstep",
    "bus_stop",
)  # places that keep their darkness
MISTS = ("mist", "moon_ray", "moon_patch")  # as light as the set they are in
BOLD = 1.5  # how much thicker the line of the big-headed ones is
SAMPLES = 16  # flat colours need few: only the edges are smoothed
SUN = (-0.42, -0.62, 0.66)  # where the light of the two tones comes from
# what the time of day does to every colour, and to its darker tone
LIGHT = {
    "day": (1.0, 0.98, 0.94),
    "dusk": (1.0, 0.8, 0.72),
    "night": (0.62, 0.68, 0.95),
}
WASH = {"day": (0.72, 0.8, 0.86), "dusk": (0.62, 0.42, 0.42), "night": (0.16, 0.2, 0.38)}  # fmt: skip
SHADE = {"day": (0.62, 0.66, 0.86), "dusk": (0.6, 0.5, 0.7), "night": (0.45, 0.45, 0.72)}  # fmt: skip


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


def paled(nodes, links, color, time, share=0.34):
    """A colour of the set, lighter and greyer: what stands in front of it is seen first."""
    less = nodes.new("ShaderNodeHueSaturation")
    less.inputs["Saturation"].default_value = 0.72
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["Factor"].default_value = share
    if isinstance(color, tuple):
        less.inputs["Color"].default_value = (*color[:3], 1)
    else:
        links.new(color, less.inputs["Color"])
    links.new(less.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = (*WASH[time], 1)
    return mix.outputs["Result"]


def edged(nodes, links, color, lamp):
    """A bright line along the side that a lamp behind them lights."""
    n, dot = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    links.new(n.outputs["Normal"], dot.inputs[0])
    dot.inputs[1].default_value = lamp["behind"]
    edge = nodes.new("ShaderNodeLayerWeight")
    edge.inputs["Blend"].default_value = 0.5
    k = _maths(nodes, links, "MULTIPLY", _maths(nodes, links, "SUBTRACT", edge.outputs["Facing"], 0.62), 9.0)  # fmt: skip
    k = _maths(nodes, links, "MAXIMUM", _maths(nodes, links, "MINIMUM", k, 1.0), 0.0)
    side = _maths(nodes, links, "ADD", _maths(nodes, links, "MULTIPLY", dot.outputs["Value"], 5.0), 0.6)  # fmt: skip
    side = _maths(nodes, links, "MAXIMUM", _maths(nodes, links, "MINIMUM", side, 1.0), 0.0)  # fmt: skip
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(_maths(nodes, links, "MULTIPLY", _maths(nodes, links, "MULTIPLY", k, side), 0.9 * lamp["rim"]), mix.inputs["Factor"])  # fmt: skip
    links.new(color, mix.inputs["A"])
    mix.inputs["B"].default_value = (1.0, 0.97, 0.9, 1)
    return mix.outputs["Result"]


def redraw(m, look, time, near=True, round_=False, soft=False, lamp=None, less=1.0):
    """A material made of light and shine becomes one of flat colour. near: darker where things meet;
    round_: the two tones run into each other; soft: a paler colour, or how much paler (0 to 1).
    lamp: the light of film: (a row of LIGHTS in prod_stickman_film.py, with way and behind).
    less: how light a set is without it."""
    if not m.use_nodes:
        return
    nodes, links = m.node_tree.nodes, m.node_tree.links
    old, end = nodes.get("Principled BSDF"), nodes.get("Material Output")
    if not old or not end:
        return
    color, alpha = _of(old.inputs["Base Color"]), _of(old.inputs["Alpha"])
    glow, power = _of(old.inputs["Emission Color"]), _of(old.inputs["Emission Strength"])  # fmt: skip
    light, shade = LIGHT[time], SHADE[time]
    if less != 1.0 and not lamp:
        light, shade = (tuple(a * less for a in x) for x in (light, shade))
    if lamp and m.name.startswith(MISTS) and isinstance(alpha, float):
        alpha *= lamp["set"]
    if lamp:
        look = "2.5d"  # without a dark side no light is seen
        less = lamp["set"] if near else 1.0
        dim = min(1.2, 0.16 + 1.68 * lamp["fill"])
        light = tuple(a * b * less for a, b in zip(light, lamp["tint"]))
        shade = tuple(a * b * less * dim for a, b in zip(shade, lamp["shade"]))
        if lamp.get("eyes") and m.name.split(".")[0] in SHINING:  # all else is black
            light = shade = (1.0, 1.0, 1.0)
    if soft:
        color = paled(nodes, links, color, time, 0.34 if soft is True else soft)
    if look == "2.5d":
        n = nodes.new("ShaderNodeNewGeometry")
        dot = nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        links.new(n.outputs["Normal"], dot.inputs[0])
        dot.inputs[1].default_value = lamp["way"] if lamp else SUN
        low, steep = (-0.75, 0.95) if round_ else (0.02, 22.0)
        if lamp and not near:
            low, steep = -0.75 + 0.8 * lamp["hard"], 0.95 * 18 ** lamp["hard"]
        lit = _maths(nodes, links, "MULTIPLY", _maths(nodes, links, "SUBTRACT", dot.outputs["Value"], low), steep)  # fmt: skip
        if lamp:
            lit = _maths(nodes, links, "MAXIMUM", lit, 0.0)
        if round_ or lamp:
            lit = _maths(nodes, links, "MINIMUM", lit, 1.0)
        lit = (
            lit
            if not near
            else _maths(nodes, links, "MINIMUM", lit, meeting(nodes, links))
        )
        both = nodes.new("ShaderNodeMix")
        both.data_type = "RGBA"
        links.new(lit, both.inputs["Factor"])
        both.inputs["A"].default_value = (*shade, 1)
        both.inputs["B"].default_value = (*light, 1)
        light = both.outputs["Result"]
    flat = nodes.new("ShaderNodeEmission")
    drawn = _times(nodes, links, color, light)
    if lamp and lamp["rim"] and not near:
        drawn = edged(nodes, links, drawn, lamp)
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


def evened(o):
    """How much thicker the shell of an object has to be for a line as thick as everywhere: a shape that
    was pressed flat is first made of that size."""
    if o.animation_data is None and max(o.scale) - min(o.scale) > 1e-4:
        o.data = o.data.copy()
        o.data.transform(Matrix.Diagonal((*o.scale, 1)))
        o.scale = (1, 1, 1)
        bpy.context.view_layer.update()
    size = o.matrix_world.to_scale()
    return 2 / max(1e-3, size.x + size.y)


def outline(objects, keys, even=False):
    """keys: what widths() gives. even: one bold line around all of it."""
    line, done = ink(), {}
    for o in objects:
        # a finger that comes later is not there yet
        small = max(o.dimensions) < (0.072 if even else 0.09) and not o.name.startswith("pov_finger")  # fmt: skip
        if o.type != "MESH" or not o.data.materials or small:
            continue
        if o.data.materials[0] and o.data.materials[0].name.startswith(BARE):
            continue  # before evened(): an eye that is given its size again must not get it twice
        more = BOLD * evened(o) if even else 1.0
        me = o.data
        if me.name not in done:
            me.materials.append(line)
            done[me.name] = len(me.materials) - 1
        shell = o.modifiers.new("line", "SOLIDIFY")
        shell.offset = 1
        shell.use_flip_normals, shell.use_rim = True, False
        shell.material_offset = done[me.name]
        for frame, metres in keys:
            shell.thickness = metres * more
            if len(keys) > 1:
                shell.keyframe_insert("thickness", frame=frame)


def lightning(flashes, sc, fps):
    """No lamp lights a drawing: the whole picture gets brighter. flashes: [(second, 0 to 1)]."""
    for t, k in flashes:
        sc.view_settings.exposure = 1.3 * k
        sc.keyframe_insert("view_settings.exposure", frame=1 + t * fps)


def apply(look, place, cast, seen, sc, big=False, soft=False, near=(), lamp=None):
    """After all is built and moved: cast is what gets lines, seen the width of them in every frame.
    big: the big-headed ones, with round shadows and a bold line; soft: a set that is paler than they are.
    near: [(what is close to the camera, how thick its lines are)], or anything else with a line of its own."""
    time = place["time"]
    grim = place["kind"] in DARK and time != "day"
    wall = bpy.data.materials.get("wall")
    if place["kind"] == "studio" and place.get(
        "round"
    ):  # film: looks over the backdrop
        wall = bpy.data.materials.get("backdrop")
    if wall and (
        place["kind"] != "studio" or place.get("round")
    ):  # over the walls of a room there is more wall, not the sky
        back = sc.world.node_tree.nodes["Background"]
        col = wall.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value
        back.inputs[0].default_value = (
            *(
                a * b * (lamp["set"] if lamp else 0.62 if grim else 1)
                for a, b in zip(col[:3], LIGHT[time])
            ),
            1,
        )
        back.inputs[1].default_value = 1
    if soft and grim:  # what is to be afraid of there may not fade
        soft = 0.1
    own = {m.name for o in cast if o.type == "MESH" for m in o.data.materials if m}
    tones = (
        "2.5d" if place["kind"] == "city" else look
    )  # without them its houses run into each other
    for m in list(bpy.data.materials):
        mine = m.name in own
        # hands, and a stall in front of the eyes: as clear as who stands there
        rest = not mine and not m.name.startswith(("pov_", "film_"))
        redraw(
            m,
            tones,
            time,
            rest,
            big and mine,
            soft and rest,
            lamp,
            0.62 if grim and rest else 1.0,
        )
    for parts, metres in near:
        outline(parts, [(1, metres)])
        cast = cast - parts
    outline(cast, widths(seen), big)
    sc.cycles.samples = min(sc.cycles.samples, SAMPLES)
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 0
    sc.cycles.transparent_max_bounces = 24
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.camera.data.dof.use_dof = False
