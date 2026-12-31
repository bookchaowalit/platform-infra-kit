"""The Blender side of prod ai character: one character built once, then every picture of its sheets and moves,
its model, its rig and its parts.

blender -b --factory-startup -P prod_character_blend.py -- <job.json>   (prod_character_build.py starts it)"""

import json
import math

import pathlib
import sys

import bpy
import numpy as np
from mathutils import Vector as V

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_stickman_blend as people  # noqa: E402
import prod_stickman_body as bodies  # noqa: E402
import prod_stickman_flat as flat  # noqa: E402
import prod_stickman_moves as moves  # noqa: E402
from prod_stickman_stage import aim, lamp  # noqa: E402

YAW = {"front": -math.pi / 2, "three-quarter": -math.pi / 4, "side": 0.0, "back": math.pi / 2, "back-quarter": math.pi / 4}  # fmt: skip


def scene(job):
    lit = 1.0 if job.get("drawn") else 0.62  # what is drawn has its own colours
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU" if people.gpu() else "CPU"
    sc.cycles.samples = job.get("samples", 24)
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.render.use_persistent_data = True
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.world = bpy.data.worlds.new("sky")
    sc.world.use_nodes = True
    back = sc.world.node_tree.nodes["Background"]
    back.inputs[0].default_value, back.inputs[1].default_value = (0.8, 0.86, 1.0, 1), 0.75 * lit  # fmt: skip
    aim(
        lamp("key", "AREA", 260 * lit, 2.2, (1, 0.95, 0.88)),
        (-2.2, -3.2, 3.4),
        (0, 0, 0.9),
    )
    aim(
        lamp("rim", "AREA", 220 * lit, 1.6, (0.85, 0.92, 1)),
        (2.2, 2.4, 2.8),
        (0, 0, 1.1),
    )
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    cam.data.type = "ORTHO"
    bpy.context.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def person(job):
    people.Stickman.style = job.get("style", "chibi")
    people.Stickman.cartoon = {"chibi": "simple", "line": None}.get(people.Stickman.style, "cartoon")  # fmt: skip
    people.Stickman.inked = bool(job.get("drawn"))
    acts = [a for x in job["pictures"] for a in x["do"]] or [{"move": "stand", "hold": "none"}]  # fmt: skip
    return people.Stickman(job["look"], acts, None, lit=False)


def posed(man, x, body="adult"):
    """The pose of one picture: {do, t, view, mood ..}."""
    p = bodies.bent(moves.pose(x["do"], x.get("t", 0.0)), body)
    if x.get("face"):
        p["face"] = x["face"]
    if x.get("lips"):
        import prod_stickman_feel as feel

        p["face"], p["mouth"] = feel.speaking(p["face"], x["lips"]), moves.spoken(p["mouth"], x["lips"])  # fmt: skip
    if "shut" in x:
        p["shut"] = x["shut"]
    p["t"] = x.get("clock", x.get("t", 0.0))
    p["turn"] += x.get("turn", 0.0)
    if x.get("still"):
        p["turn"] = p["tilt"] = 0.0
    man.gaze = tuple(x.get("gaze", (0, 0)))
    man.seen = None
    man.poles = [None, None]
    yaw = YAW[x.get("view", "front")] + p["side"] * (-YAW[x.get("view", "front")])
    man.put(p, 0, 0, yaw, 1)
    return p


def box(objects):
    """((least x, y, z), (most ..)) of what is seen."""
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ V(c) for o in objects if o.type == "MESH" and not o.hide_render and max(o.scale) > 0.002 and not o.name.startswith(("aura", "ink_string", "halo_")) for c in o.bound_box]  # fmt: skip
    return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]  # fmt: skip


def framed(cam, low, high, size, room=1.12):
    """The camera in front, so that all between low and high is in the picture; the scale in metres."""
    w, h = size
    tall = (high[2] - low[2]) * room
    wide = (high[0] - low[0]) * room
    scale = max(tall, wide * h / w) if h >= w else max(wide, tall * w / h)
    cam.data.ortho_scale = scale
    cx, cz = (low[0] + high[0]) / 2, (low[2] + high[2]) / 2
    cam.location, cam.rotation_euler = (cx, -12, cz), (math.pi / 2, 0, 0)
    return scale, (cx, cz)


# ---------- what it seems to be made of ----------


def bumpy(m, scale, much, detail=3.0, rough=0.9, deep=0.02):
    nodes, links = m.node_tree.nodes, m.node_tree.links
    b = nodes["Principled BSDF"]
    where, noise, bump = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeBump")  # fmt: skip
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = scale, detail  # fmt: skip
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = much, deep  # fmt: skip
    links.new(where.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = rough
    return b, noise


def finished(kind, objects):
    """Clay, felt, wood and low poly: done once, on the parts themselves."""
    mats = {m for o in objects if o.type == "MESH" for m in o.data.materials if m}
    for m in mats:
        if m.name.startswith(("glint", "glow", "ink", "rim", "mouth", "tooth", "tongue")):  # fmt: skip
            continue
        if kind == "clay":
            bumpy(m, 5, 0.8, 4.0, 0.6, 0.05)
        elif kind == "felt":
            b, _n = bumpy(m, 45, 1.0, 9.0, 1.0, 0.03)
            b.inputs["Sheen Weight"].default_value = 0.7
        elif kind == "wood":
            b, _n = bumpy(m, 3, 0.12, 6.0, 0.5)
            nodes, links = m.node_tree.nodes, m.node_tree.links
            col = tuple(b.inputs["Base Color"].default_value)
            wave, ramp = nodes.new("ShaderNodeTexWave"), nodes.new("ShaderNodeValToRGB")
            wave.inputs["Scale"].default_value, wave.inputs["Distortion"].default_value = 5, 7  # fmt: skip
            ramp.color_ramp.elements[0].color = (*(0.55 * v for v in col[:3]), 1)
            ramp.color_ramp.elements[1].color = col
            links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
            links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    if kind == "lowpoly":
        for o in objects:
            if o.type != "MESH" or o.name.startswith(FACE) or len(o.data.polygons) < 60:
                continue
            cut = o.modifiers.new("cut", "DECIMATE")
            cut.ratio = min(1.0, 90 / len(o.data.polygons))
            o.data = o.data.copy()
            o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))


LIMB = (
    "torso",
    "neck",
    "upper_arm",
    "forearm",
    "thigh",
    "shin",
    "hip",
    "chest",
    "elbow",
    "knee",
    "ankle",
    "foot",
)
FACE = ("rim_", "eyeball_", "pupil_", "glint_", "heart_", "ink_", "cheek_", "mouth_", "tired_", "blush_ear", "eye_")  # fmt: skip


def seen_parts(objects):
    return [o for o in objects if o.type == "MESH" and not o.hide_render and max(o.matrix_world.to_scale()) > 0.003]  # fmt: skip


def triangles(objects):
    """[(corners in the world, colour)] of all that is seen now."""
    deps, out = bpy.context.evaluated_depsgraph_get(), []
    for o in seen_parts(objects):
        e = o.evaluated_get(deps)
        me = e.to_mesh()
        me.calc_loop_triangles()
        at = [o.matrix_world @ v.co for v in me.vertices]
        cols = [colour_of(m) for m in me.materials] or [(0.8, 0.8, 0.8)]
        for t in me.loop_triangles:
            out.append(([at[i] for i in t.vertices], cols[min(t.material_index, len(cols) - 1)], o.name))  # fmt: skip
        e.to_mesh_clear()
    return out


def colour_of(m):
    if not m or not m.use_nodes or "Principled BSDF" not in m.node_tree.nodes:
        return (0.02, 0.02, 0.02)
    return tuple(m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)[:3]  # fmt: skip


def in_cubes(objects, tall, was):
    """The pose of now as cubes, tall of them high; was: the cubes of the last picture, to take away."""
    if was:
        me = was.data
        bpy.data.objects.remove(was)
        bpy.data.meshes.remove(me)
    tris = triangles(objects)
    pts = np.array([[tuple(p) for p in t] for t, _c, _n in tris])
    palette = sorted({c for _t, c, _n in tris})
    # the face is on top of what it lies on, and clothes are over the body
    rank = np.array([palette.index(c) + (2000 if n.startswith(FACE) else 0 if n.split('.')[0].rstrip('lr').rstrip('_') in LIMB else 1000) for _t, c, n in tris])  # fmt: skip
    low = pts[..., 2].min()
    size = (pts[..., 2].max() - low) / tall
    a, u, v = pts[:, 0], pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0]
    long = np.max([np.linalg.norm(u, axis=1), np.linalg.norm(v, axis=1), np.linalg.norm(u - v, axis=1)], axis=0)  # fmt: skip
    steps = np.maximum(1, np.ceil(long / size * 1.5)).astype(int)
    keys, cols = [], []
    for n in np.unique(steps):
        k = steps == n
        i, j = (x.ravel() for x in np.meshgrid(np.arange(n + 1), np.arange(n + 1)))
        ok = i + j <= n
        i, j = i[ok] / n, j[ok] / n
        p = a[k][:, None] + u[k][:, None] * i[None, :, None] + v[k][:, None] * j[None, :, None]  # fmt: skip
        keys.append(np.floor((p.reshape(-1, 3) - (0, 0, low)) / size).astype(int))
        cols.append(np.repeat(rank[k], len(i)))
    rows = np.column_stack([np.concatenate(keys), np.concatenate(cols)])
    rows, count = np.unique(rows, axis=0, return_counts=True)
    # of each cell the colour with the most points, one of the face before all
    order = np.lexsort((-count, -(rows[:, 3] // 1000), rows[:, 2], rows[:, 1], rows[:, 0]))  # fmt: skip
    rows = rows[order]
    first = np.r_[True, (np.diff(rows[:, :3], axis=0) != 0).any(axis=1)]
    cells = rows[first]
    corner = np.array([[x, y, z] for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]) * size * 0.94  # fmt: skip
    mid = (cells[:, :3] + 0.5) * size + (0, 0, low)
    verts = (mid[:, None] + corner[None]).reshape(-1, 3)
    side = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])  # fmt: skip
    quads = (np.arange(len(cells))[:, None, None] * 8 + side[None]).reshape(-1, 4)
    me = bpy.data.meshes.new("cubes")
    me.from_pydata(verts.tolist(), [], quads.tolist())
    for col in palette:
        name = "cube_" + "_".join(f"{round(x * 255):02x}" for x in col)
        me.materials.append(bpy.data.materials.get(name) or people.material(name, col, 0.6))  # fmt: skip
    me.polygons.foreach_set("material_index", np.repeat(cells[:, 3] % 1000, 6))
    o = bpy.data.objects.new("cubes", me)
    bpy.context.collection.objects.link(o)
    return o


# ---------- the parts, for a rig in two dimensions ----------

PART = {"torso": "body", "neck": "body", "hip": "body", "chest": "body", "scarf": "body", "scarf_tail": "body", "trunk": "body", "being_neck": "body", "waist": "body"}  # fmt: skip


def part_of(o):
    """The name of the body part that an object belongs to."""
    top = o
    while top.parent and top.parent.name not in ("body",):
        top = top.parent
    n = top.name.split(".")[0]
    for a, b in (("elbow_", "forearm_"), ("knee_", "shin_"), ("ankle_", "foot_"), ("shoe_", "foot_")):  # fmt: skip
        n = n.replace(a, b)
    if n.startswith("finger_"):
        return f"hand_{n[7]}"
    if n.startswith("tail"):
        return "tail"
    if n.startswith("chain"):
        return "body_low"
    return PART.get(n, n)


def clothes_part(man):
    """{piece of clothing: the limb that it is on}: the one whose line it lies along."""
    limbs = {}
    for n, o in man.rods.items():
        if n == "neck":
            continue
        a, b = (o.matrix_world @ V((0, 0, k)) for k in (0.5, -0.5))
        limbs["body" if n == "torso" else n] = (a, b)
    for side, o in zip("lr", man.feet):
        c = o.matrix_world.translation
        limbs[f"foot_{side}"] = (c + V((0, -0.04, -0.02)), c + V((0, 0.02, -0.02)))

    def far(c, a, b):
        d = b - a
        k = max(0.0, min(1.0, (c - a).dot(d) / max(d.dot(d), 1e-9)))
        return (c - a - d * k).length

    out = {}
    for o in man.clothes.moving if man.clothes else ():
        if o.type != "MESH" or (o.parent and o.parent.name != "body"):
            continue
        n = o.name.split(".")[0]
        if n.startswith(("waist", "skirt", "collar", "belt", "tie", "coat")):
            out[o] = "body"
            continue
        c = sum((o.matrix_world @ V(v) for v in o.bound_box), V()) / 8
        out[o] = min(limbs, key=lambda k: far(c, *limbs[k]))
    return out


def cut_out(job, man, mine, sc, cam, out):
    """Every part by itself, all in one frame, with the point it turns around."""
    x = {"do": [{"at": 0, "move": "stand", "mood": "calm", "hold": "none", "fx": "none"}], "t": 0.2, "still": True, "shut": 0.0, "view": "front"}  # fmt: skip
    posed(man, x, job["look"].get("body", "adult"))
    low, high = box(mine)
    size = job.get("part_size", [900, 1200])
    sc.render.resolution_x, sc.render.resolution_y = size
    scale, middle = framed(cam, low, high, size)
    own = clothes_part(man)
    sets = {}
    for o in seen_parts(mine):
        top = o
        while top.parent and top.parent.name != "body" and top not in own:
            top = top.parent
        sets.setdefault(own.get(top) or part_of(o), []).append(o)
    pixels = max(size) / scale
    rows = []
    shown = [o for g in sets.values() for o in g]
    for name, group in sorted(sets.items()):
        for o in shown:
            o.hide_render = o not in group
        sc.render.filepath = str(out / f"part_{name}.png")
        bpy.ops.render.render(write_still=True)
        joint = pivot(man, name, group)
        rows.append({"part": name, "file": f"part_{name}.png", "pivot": [round(size[0] / 2 + (joint.x - middle[0]) * pixels, 1), round(size[1] / 2 - (joint.z - middle[1]) * pixels, 1)], "depth": round(-max((o.matrix_world.translation.y for o in group), key=abs), 4)})  # fmt: skip
    for o in shown:
        o.hide_render = False
    parent = {"forearm": "upper_arm", "hand": "forearm", "shin": "thigh", "foot": "shin"}  # fmt: skip
    names = {r["part"] for r in rows}
    for r in rows:
        base, _, side = r["part"].rpartition("_")
        up = f"{parent[base]}_{side}" if base in parent else None
        r["parent"] = up if up in names else ("body" if "body" in names and r["part"] != "body" else None)  # fmt: skip
    return {"size": size, "metres_per_pixel": 1 / pixels, "parts": rows}


def pivot(man, name, group):
    """Where a part turns: the upper end of a limb, the neck for the head."""
    base = name.rpartition("_")[0]
    limb = man.rods.get(name)
    if (
        limb
        and not limb.hide_render
        or base in ("upper_arm", "forearm", "thigh", "shin")
    ):
        o = man.rods.get(name, group[0])
        a, b = (o.matrix_world @ V((0, 0, s)) for s in (0.5, -0.5))
        return a if a.z >= b.z else b
    pts = [o.matrix_world @ V(c) for o in group for c in o.bound_box]
    low, high = [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]  # fmt: skip
    mid = [(a + b) / 2 for a, b in zip(low, high)]
    if name == "head":
        return V((man.head.matrix_world.translation.x, mid[1], man.head.matrix_world.translation.z - 0.2))  # fmt: skip
    if name in ("body", "body_low"):
        return V((mid[0], mid[1], low[2]))
    return V((mid[0], mid[1], high[2]))


def main(job):
    sc, cam = scene(job)
    before = set(bpy.data.objects)
    man = person(job)
    mine = set(bpy.data.objects) - before
    finish = job.get("finish")
    finished(finish, mine)
    out = pathlib.Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    if job.get("drawn"):
        width = job.get("line", 0.011)
        flat.apply(job["drawn"], {"kind": "studio", "time": "day"}, mine, [(1, width)], sc, people.Stickman.style == "chibi")  # fmt: skip
    body = job["look"].get("body", "adult")
    done = []
    frames = {}
    for x in job[
        "pictures"
    ]:  # one frame for all the pictures of a set, so that nothing jumps
        posed(man, x, body)
        low, high = box(mine)
        if x.get("part") == "hand":
            hand = max(
                (o.matrix_world for o in man.hands), key=lambda m: m.translation.z
            )
            c, r = hand.translation, 0.26 * hand.to_scale().x
            c = c + V((0, 0, 0.3 * r))
            low, high = [c[0] - r, 0, c[2] - r], [c[0] + r, 0, c[2] + r]
        if x.get("part") == "head":
            r = 0.27 * man.head.matrix_world.to_scale().x * 1.75
            c = man.head.matrix_world.translation
            low, high = [c[0] - r, 0, c[2] - r], [c[0] + r, 0, c[2] + r]
        g = frames.setdefault(x.get("set", x["name"]), [list(low), list(high)])
        for k in range(3):
            g[0][k], g[1][k] = min(g[0][k], low[k]), max(g[1][k], high[k])
    cubes, shown = None, [o for o in mine if o.type == "MESH" and not o.hide_render]
    for x in job["pictures"]:
        posed(man, x, body)
        bpy.context.view_layer.update()
        size = x.get("size", job.get("size", [768, 768]))
        sc.render.resolution_x, sc.render.resolution_y = size
        scale, middle = framed(cam, *frames[x.get("set", x["name"])], size)
        if finish == "voxel":
            cubes = in_cubes(mine, 60, cubes)
            for o in shown:
                o.hide_render = True
        sc.render.filepath = str(out / f"{x['name']}.png")
        bpy.ops.render.render(write_still=True)
        for o in shown if finish == "voxel" else ():
            o.hide_render = False
        done.append({"name": x["name"], "scale": scale, "middle": middle, "size": size})
    told = {"pictures": done, "device": sc.cycles.device}
    if cubes:
        cubes.hide_render = True
    if job.get("parts"):
        told["parts"] = cut_out(job, man, mine, sc, cam, out)
    if job.get("model"):
        import prod_character_model as model

        told["model"] = model.export(job, man, mine, out, posed)
    print("RESULT " + json.dumps(told), flush=True)


if __name__ == "__main__":
    main(json.loads(pathlib.Path(sys.argv[sys.argv.index("--") + 1]).read_text("utf-8")))  # fmt: skip
