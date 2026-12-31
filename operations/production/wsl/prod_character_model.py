"""The model of a character for games and other programs: one mesh with a skeleton, its moves, its faces as blend
shapes and one small texture (a part of prod_character_blend.py, which runs inside Blender).

Every part of the body has its own bone, named as the part is, so that beings with any number of legs come out as
they are drawn. The parts are stiff: that is how they are drawn too."""

import json
import math

import bpy
import numpy as np
from mathutils import Matrix

FPS = 30
LEAST = 0.02  # a part that is smaller than this is not there


def face_objects(man):
    """What the mood changes: it becomes one mesh with blend shapes."""
    if man.drawn:
        out = [o for o in man.drawn.moving if o.type == "MESH"]
        out += [layer.o for layer in getattr(man.drawn, "mouth", {}).values() if hasattr(layer, "o")]  # fmt: skip
    else:  # dots
        out = [*getattr(man, "eyes", []), *getattr(man, "brows", []), *([man.mouth] if hasattr(man, "mouth") else [])]  # fmt: skip
    if man.being and man.being.jaw:  # it talks with a beak
        out += [o for o in man.being.jaw.children_recursive if o.type == "MESH"]
    return [o for o in dict.fromkeys(out) if not o.hide_render]


def geometry(o, deps, back):
    """(points, faces, material of each face) as it is now, seen from back."""
    e = o.evaluated_get(deps)
    me = e.to_mesh()
    m = back @ o.matrix_world
    pts = [m @ v.co for v in me.vertices]
    fs = [tuple(p.vertices) for p in me.polygons]
    if m.determinant() < 0:
        fs = [f[::-1] for f in fs]
    mats = [me.materials[p.material_index] if me.materials else None for p in me.polygons]  # fmt: skip
    e.to_mesh_clear()
    return pts, fs, mats


class Colours:
    """All the colours of it as squares of one picture; each face of the model lies on the square of its own."""

    def __init__(self, colour_of):
        self.of, self.rows = colour_of, {}

    def index(self, m):
        name = m.name.split(".")[0] if m else "none"
        b = m.node_tree.nodes.get("Principled BSDF") if m and m.use_nodes else None
        col = self.of(m)
        key = (tuple(round(v, 4) for v in col), round(b.inputs["Roughness"].default_value, 2) if b else 0.8, round(b.inputs["Metallic"].default_value, 2) if b else 0.0)  # fmt: skip
        row = self.rows.setdefault(key, {"i": len(self.rows), "names": set(), "glow": bool(b and b.inputs["Emission Strength"].default_value > 0)})  # fmt: skip
        row["names"].add(name)
        return row["i"]

    def across(self):
        return max(2, math.ceil(math.sqrt(len(self.rows))))

    def spot(self, i):
        n = self.across()
        return ((i % n + 0.5) / n, 1 - (i // n + 0.5) / n)

    def pictures(self, out, slug):
        n, cell = self.across(), 16
        base, rough = np.zeros((n * cell, n * cell, 4), "float32"), np.zeros((n * cell, n * cell, 4), "float32")  # fmt: skip
        base[..., 3] = rough[..., 3] = 1
        table = []
        for (col, r, metal), row in self.rows.items():
            y, x = divmod(row["i"], n)
            y = n - 1 - y  # Blender counts from below
            a = np.array(col)
            shown = np.where(a <= 0.0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - 0.055)  # fmt: skip
            base[y * cell : (y + 1) * cell, x * cell : (x + 1) * cell, :3] = shown
            rough[y * cell : (y + 1) * cell, x * cell : (x + 1) * cell, :3] = (0, r, metal)  # fmt: skip
            table.append({"name": min(row["names"]), "parts": sorted(row["names"]), "color": "#" + "".join(f"{round(float(v) * 255):02x}" for v in np.clip(shown, 0, 1)), "roughness": r, "metallic": metal, "glows": row["glow"], "square": [row["i"] % n, row["i"] // n]})  # fmt: skip
        images = []
        for name, px, data in (("color", base, False), ("orm", rough, True)):
            im = bpy.data.images.new(f"{slug}_{name}", n * cell, n * cell, is_data=data)
            im.pixels.foreach_set(px.ravel())
            im.filepath_raw, im.file_format = str(out / f"texture_{name}.png"), "PNG"
            im.save()
            im.pack()
            images.append(im)
        return images, {"across": n, "square": cell, "materials": table}


def skin_of(images):
    m = bpy.data.materials.new("character")
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    b = nodes["Principled BSDF"]
    color, orm, split = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeSeparateColor")  # fmt: skip
    color.image, orm.image = images
    color.interpolation = orm.interpolation = "Closest"
    links.new(color.outputs["Color"], b.inputs["Base Color"])
    links.new(orm.outputs["Color"], split.inputs["Color"])
    links.new(split.outputs["Green"], b.inputs["Roughness"])
    links.new(split.outputs["Blue"], b.inputs["Metallic"])
    return m


def mesh_from(name, rows, colours):
    """rows: [(points, faces, materials, bone)] as one object with a group for each bone."""
    pts, fs, cols, groups = [], [], [], []
    for p, f, m, bone in rows:
        n = len(pts)
        pts += p
        fs += [tuple(i + n for i in x) for x in f]
        cols += [colours.index(x) for x in m]
        groups.append((bone, range(n, n + len(p))))
    me = bpy.data.meshes.new(name)
    me.from_pydata(pts, [], fs)
    me.polygons.foreach_set("use_smooth", [True] * len(fs))
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    for bone, index in groups:
        g = o.vertex_groups.get(bone) or o.vertex_groups.new(name=bone)
        g.add(list(index), 1.0, "REPLACE")
    return o, cols


def on_squares(o, cols, colours, m):
    """All of a face lies on the middle of the square of its colour, so that points are shared."""
    uv = o.data.uv_layers.new(name="UVMap")
    for p, i in zip(o.data.polygons, cols):
        for loop in p.loop_indices:
            uv.data[loop].uv = colours.spot(i)
    o.data.materials.append(m)


def holder(o, bones):
    """The bone that carries an object."""
    while o and o not in bones:
        o = o.parent
    return o


def export(job, man, mine, out, posed):
    from prod_character_blend import colour_of

    slug, body = job["slug"], job["look"].get("body", "adult")
    faces = set(face_objects(man))
    root = man.root
    parts = [o for o in mine if o.type == "MESH" and not o.hide_render and o not in faces and not o.name.startswith(("line_head", "ink_ring", "aura"))]  # fmt: skip
    carriers = [o for o in man.moving if o is not root and o not in faces and not o.name.startswith(("eye_", "phone_light", "no_light"))]  # fmt: skip
    layer = bpy.context.view_layer
    rest_x = {"do": [{"at": 0, "move": "stand", "mood": "calm", "hold": "none", "fx": "none"}], "t": 0.2, "still": True, "shut": 0.0, "view": "front"}  # fmt: skip

    # a frame for every part in which it is there
    clips = job["clips"]
    poses = [("rest", 0, rest_x)]
    for c in clips:
        n = max(2, round(c["long"] * FPS))
        poses += [(c["name"], i, {"do": c["do"], "t": i / FPS + (0 if c["loop"] else 1e-3), "still": False, "view": "front"}) for i in range(n + 1)]  # fmt: skip

    def snapshot(x):
        posed(man, x, body)
        layer.update()
        return {o: o.matrix_world.copy() for o in carriers}

    shots = [(name, i, snapshot(x)) for name, i, x in poses]
    rest = {}
    for o in carriers:
        for k, (_n, _i, at) in enumerate(shots):
            if min(abs(v) for v in at[o].to_scale()) > LEAST * (0.05 if o.type == "EMPTY" else 1) and at[o].determinant() != 0:  # fmt: skip
                rest[o] = (k, at[o])
                break
    # the mesh of each part, from the frame in which it is first there
    colours, rows, used = Colours(colour_of), [], set()
    by_shot = {}
    for o in parts:
        h = holder(o, rest)
        if h:
            by_shot.setdefault(rest[h][0], []).append((o, h))
    for k, group in sorted(by_shot.items()):
        posed(man, poses[k][2], body)
        layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        for o, h in group:
            if min(abs(v) for v in o.matrix_world.to_scale()) < 1e-3:
                continue
            for mod in o.modifiers:
                if mod.type == "SOLIDIFY":  # the drawn line is no part of a model
                    mod.show_viewport = False
            most = 1400 if o is man.skull else 420
            if len(o.data.polygons) > most:  # a game has no use for more
                o.modifiers.new("fewer", "DECIMATE").ratio = most / len(o.data.polygons)
            deps = bpy.context.evaluated_depsgraph_get()
            rows.append((*geometry(o, deps, Matrix()), h.name))
            used.add(h)
    model, cols = mesh_from(f"{slug}_body", rows, colours)

    # the face: calm first, then every mood and every mouth as a difference
    posed(man, rest_x, body)
    layer.update()
    head = man.head
    face = None
    shapes = {}
    if faces:
        order = sorted(faces, key=lambda o: o.name)

        still = head.matrix_world.copy()

        def now():
            """The face as if the head had not moved."""
            layer.update()
            back = still @ head.matrix_world.inverted()
            deps = bpy.context.evaluated_depsgraph_get()
            return [geometry(o, deps, back) for o in order]

        calm = now()
        face, face_cols = mesh_from(f"{slug}_face", [(*g, head.name) for g in calm], colours)  # fmt: skip
        used.add(head)
        base = [p for g in calm for p in g[0]]
        face.shape_key_add(name="Basis")
        for name, more in job["faces"].items():
            posed(man, {**rest_x, **more}, body)
            got = now()
            pts = [p for g in got for p in g[0]]
            if len(pts) != len(base):
                raise SystemExit(f"the face of {name} has other points")
            key = face.shape_key_add(name=name)
            for i, p in enumerate(pts):
                key.data[i].co = p
            shapes[name] = round(max((p - q).length for p, q in zip(pts, base)), 4)
        posed(man, rest_x, body)
        layer.update()
    images, table = colours.pictures(out, slug)
    skin = skin_of(images)
    on_squares(model, cols, colours, skin)
    if face:
        on_squares(face, face_cols, colours, skin)

    # the skeleton: a bone lies where its part is, turned as the part is
    arm = bpy.data.armatures.new(f"{slug}_rig")
    rig = bpy.data.objects.new(f"{slug}_rig", arm)
    bpy.context.collection.objects.link(rig)
    layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    ground = arm.edit_bones.new("root")
    ground.head, ground.tail = (0, 0, 0), (0, 0, 0.2)
    lay = {}
    for o in sorted(used, key=lambda o: o.name):
        loc, turn, _s = rest[o][1].decompose()
        b = arm.edit_bones.new(o.name)
        b.head, b.tail = (0, 0, 0), (0, 0.1, 0)
        lay[o] = Matrix.Translation(loc) @ turn.to_matrix().to_4x4()
        b.matrix = lay[o]
        b.parent = ground
    bpy.ops.object.mode_set(mode="OBJECT")
    lay = {o: arm.bones[o.name].matrix_local.copy() for o in used}
    for o in (model, face):
        if o:
            o.parent = rig
            o.modifiers.new("rig", "ARMATURE").object = rig
    rig.animation_data_create()
    back = {o: rest[o][1].inverted() for o in used}
    for b in rig.pose.bones:
        b.rotation_mode = "QUATERNION"
    said = []
    for c in clips:
        action = bpy.data.actions.new(c["name"])
        rig.animation_data.action = action
        last = {}
        for name, i, at in shots:
            if name != c["name"]:
                continue
            for o in used:
                b = rig.pose.bones[o.name]
                m = at[o] @ back[o] @ lay[o]
                if min(abs(v) for v in at[o].to_scale()) < 1e-3:  # not there now
                    m = Matrix.Translation(at[o].translation) @ Matrix.Scale(1e-3, 4)
                loc, turn, size = (lay[o].inverted() @ m).decompose()
                if o in last and last[o].dot(turn) < 0:
                    turn.negate()
                last[o] = turn.copy()
                b.location, b.rotation_quaternion, b.scale = loc, turn, size
                for path in ("location", "rotation_quaternion", "scale"):
                    b.keyframe_insert(path, frame=i)
        track = rig.animation_data.nla_tracks.new()
        track.name = c["name"]
        track.strips.new(c["name"], 0, action)
        track.mute = True
        said.append({"name": c["name"], "seconds": c["long"], "loops": c["loop"], "frames": sum(n == c["name"] for n, _i, _a in shots)})  # fmt: skip
    rig.animation_data.action = None
    for b in rig.pose.bones:
        b.location, b.rotation_quaternion, b.scale = (0, 0, 0), (1, 0, 0, 0), (1, 1, 1)

    bpy.context.scene.render.fps = FPS
    bpy.ops.object.select_all(action="DESELECT")
    for o in (rig, model, face):
        if o:
            o.select_set(True)
    layer.objects.active = rig
    file = out / f"{slug}.glb"
    bpy.ops.export_scene.gltf(filepath=str(file), export_format="GLB", use_selection=True, export_animations=True, export_animation_mode="NLA_TRACKS", export_morph=True, export_morph_normal=False, export_try_sparse_sk=True, export_skins=True, export_yup=True, export_apply=False)  # fmt: skip
    counts = [len(o.data.polygons) for o in (model, face) if o]
    bones = [{"bone": b.name, "parent": b.parent.name if b.parent else None, "at": [round(v, 4) for v in b.head_local]} for b in arm.bones]  # fmt: skip
    info = {"file": file.name, "faces": sum(counts), "bones": bones, "clips": said, "blend_shapes": shapes, "texture": table, "units": "metres, Y is up in the GLB", "skinning": "one stiff bone for each part"}  # fmt: skip
    (out / "rig.json").write_text(json.dumps({"character": slug, "bones": bones, "clips": said, "blend_shapes": sorted(shapes)}, indent=1), "utf-8")  # fmt: skip
    return info
