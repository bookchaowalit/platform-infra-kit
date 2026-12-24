"""The parts of a scene for Unreal Engine, in Blender (prod_scene.py's UNREAL=1): each asset as an
FBX in centimetres (its skeleton and movement with it) or, where points move by themselves, as an
Alembic cache; and where lights, cameras and assets are on every frame. prod_unreal_import.py
reads all this inside Unreal."""

import math
import os

import __main__ as b
import bpy
import numpy as np
from mathutils import Matrix, Vector

job = b.job


def flip(v, scale=100.0):
    """Blender's place in Unreal's: centimetres, y the other way."""
    return [round(v[0] * scale, 4), round(-v[1] * scale, 4), round(v[2] * scale, 4)]


def meshes(objs):
    return [
        o
        for o in objs
        if o.type in ("MESH", "CURVE", "SURFACE", "FONT", "META") and not o.hide_render
    ]


def points(o):
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    out = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", out)
    ev.to_mesh_clear()
    return out, np.array(o.matrix_world)


def rig_of(o):
    """The skeleton that moves an object: by its weights, or a bone it hangs on."""
    for m in o.modifiers:
        if m.type == "ARMATURE" and m.object and m.show_render:
            return m.object
    return o.parent if o.parent and o.parent_type == "BONE" else None


def as_rendered():
    """What this file shows here is from now on what a render of it shows."""
    for o in bpy.data.objects:
        if o.type != "ARMATURE":  # (a skeleton moves its mesh, shown or not)
            o.hide_viewport = o.hide_render
        o.show_instancer_for_viewport = o.show_instancer_for_render
        if o.instance_collection:
            for c in (o.instance_collection, *o.instance_collection.children_recursive):
                c.hide_viewport = c.hide_render
        for m in o.modifiers:
            m.show_viewport = m.show_render
            if m.type in ("SUBSURF", "MULTIRES"):
                m.levels = m.render_levels


def own_mesh(o, now):
    """A copy of an object's mesh as it is now, with the materials the object itself was given."""
    ev = o.evaluated_get(now)  # (without the depsgraph the new mesh turns up empty)
    me = bpy.data.meshes.new_from_object(
        ev, preserve_all_data_layers=True, depsgraph=now
    )
    for i, s in enumerate(o.material_slots):
        if s.link == "OBJECT" and i < len(me.materials):
            me.materials[i] = s.material
    return me


def realize(frames):
    """What is shown again and again as meshes of its own: (the copies collections show, those a
    mesh shows, the names of those meshes, all materials of the
    copies, whether an Alembic file alone can hold them)."""
    import prod_sim_blend as sim

    scene, seen, moves = bpy.context.scene, {}, {}
    for f in range(1, frames + 1):
        scene.frame_set(f)
        for inst in bpy.context.evaluated_depsgraph_get().object_instances:
            o, by = inst.object, inst.parent
            if not inst.is_instance or o.type != "MESH" or not len(o.data.polygons):
                continue
            if o.hide_render or by.hide_render:
                continue
            k = (by.name, tuple(inst.persistent_id), o.name)
            mirrored = inst.matrix_world.determinant() < 0
            seen.setdefault(k, (o.original, by.type == "MESH", mirrored))
            now = sim.points_of(o.data, inst.matrix_world)
            rows = moves.setdefault(k, [])
            same = (
                rows
                and len(rows[0]) == len(now)
                and np.allclose(rows[0], now, rtol=0, atol=1e-6)
            )
            rows.append(rows[0] if same else now)  # the first again, not a copy
    scene.frame_set(1)
    ours, theirs, hosts, looks, cache = [], [], set(), {}, False
    for k, rows in moves.items():
        source, of_mesh, mirrored = seen[k]
        looks.update(dict.fromkeys(s.material for s in source.material_slots))
        of_mesh = of_mesh and bpy.data.objects[k[0]].instance_type == "NONE"
        if of_mesh:
            hosts.add(k[0])
        me = own_mesh(source, bpy.context.evaluated_depsgraph_get())
        if len(rows) != frames or any(len(r) != len(me.vertices) for r in rows):
            if not of_mesh:
                raise SystemExit(
                    f"{k[0]}: its copies come and go: make them real in Blender"
                )
            cache = True
            continue
        if mirrored:
            me.flip_normals()
        new = bpy.data.objects.new(f"{k[2]}_copy", me)
        scene.collection.objects.link(new)
        if all(r is rows[0] for r in rows):
            rows = rows[:1]
        sim.play(new, np.stack(rows))
        (theirs if of_mesh else ours).append(new)
    return ours, theirs, hosts, looks, cache


def solid(o):
    """What a mesh shows on its points, part of the mesh: an Alembic file takes only one of them."""
    g = bpy.data.node_groups.new("solid", "GeometryNodeTree")
    for way in ("INPUT", "OUTPUT"):
        g.interface.new_socket("Geometry", in_out=way, socket_type="NodeSocketGeometry")
    first, real, last = (
        g.nodes.new(n)
        for n in ("NodeGroupInput", "GeometryNodeRealizeInstances", "NodeGroupOutput")
    )
    g.links.new(first.outputs[0], real.inputs[0])
    g.links.new(real.outputs[0], last.inputs[0])
    o.modifiers.new("solid", "NODES").node_group = g


def moves_alone(objs, frames):
    """Whether something moves that no skeleton moves."""
    loose = [o for o in objs if not rig_of(o)]
    seen = {}
    for f in range(1, frames + 1) if loose else ():
        bpy.context.scene.frame_set(f)
        for o in loose:
            now = points(o)
            was = seen.setdefault(o.name, now)
            if len(now[0]) != len(was[0]) or not all(
                np.allclose(x, y, atol=1e-5) for x, y in zip(now, was)
            ):
                return True
    return any(
        o.data.shape_keys and o.data.shape_keys.animation_data
        for o in objs
        if o.type == "MESH"
    )


def material(m, folder, k):
    """What Unreal needs to make one like it: colour, roughness, metal, the picture of the colour."""
    out = {
        "name": m.name if m else "none",
        "color": [0.8, 0.8, 0.8],
        "roughness": 0.5,
        "metallic": 0.0,
    }
    n = (
        next((x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED"), None)
        if m and m.node_tree
        else None
    )
    if n:
        out["color"] = [round(v, 5) for v in n.inputs["Base Color"].default_value[:3]]
        out["roughness"] = round(n.inputs["Roughness"].default_value, 4)
        out["metallic"] = round(n.inputs["Metallic"].default_value, 4)
        links = n.inputs["Base Color"].links
        im = (
            links[0].from_node.image
            if links and links[0].from_node.type == "TEX_IMAGE"
            else None
        )
        if im and im.size[0]:
            name = f"{job['asset']}-{k}.png"  # two models may both have an Image_0
            path = os.path.join(folder, "textures", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            copy = im.copy()
            copy.filepath_raw, copy.file_format = path, "PNG"
            copy.save()
            out["texture"] = f"textures/{name}"
    return out


def as_cache(objs, place, path, frames):
    root = bpy.data.objects.new("root", None)
    bpy.context.scene.collection.objects.link(root)
    root.matrix_world = place
    for o in bpy.data.objects:
        if o != root and not o.parent and o.name in bpy.context.scene.objects:
            o.parent = root
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.wm.alembic_export(filepath=path, start=1, end=frames, selected=True, flatten=True, global_scale=100.0,
                              uvs=True, normals=True, face_sets=True, triangulate=True, export_hair=False, export_particles=False,
                              evaluation_mode="RENDER", as_background_job=False)  # fmt: skip


def plain(o, place):
    """A mesh of its own as it stands on frame 1, in centimetres."""
    me = own_mesh(o, bpy.context.evaluated_depsgraph_get())
    me.transform(place @ o.matrix_world)
    if (place @ o.matrix_world).determinant() < 0:
        me.flip_normals()
    new = bpy.data.objects.new(f"{o.name}_cm", me)
    bpy.context.scene.collection.objects.link(new)
    return new


STILL = "prod_root"


def ground(body):
    """One bone under all others that never moves (Unreal takes a skeleton with one root)."""
    bpy.ops.object.mode_set(mode="EDIT")
    bones = body.data.edit_bones
    tops = [x for x in bones if not x.parent]
    still = bones.new(STILL)
    still.head, still.tail = (0, 0, 0), (0, 0, 10)
    for x in tops:
        x.parent, x.use_connect = still, False
    bpy.ops.object.mode_set(mode="OBJECT")


def as_fbx(objs, place, path, frames):
    """The model in centimetres, nothing scaled: Unreal keeps a bone's scale of 100 for ever."""
    scene = bpy.context.scene
    place = Matrix.Scale(100, 4) @ place
    # a still: the model in its pose, which Unreal has no use for bones to hold
    rigs = {rig_of(o) for o in objs} - {None} if frames > 1 else set()
    if len(rigs) > 1:
        return False
    rig = next(iter(rigs), None)
    new, poses = [], []
    if rig:
        for f in range(1, frames + 1):
            scene.frame_set(f)
            poses.append(
                {p.name: place @ rig.matrix_world @ p.matrix for p in rig.pose.bones}
            )
        scene.frame_set(1)
        rig.data.pose_position = "REST"
        bpy.context.view_layer.update()
    for o in objs:
        n = plain(o, place)
        if (
            rig
            and o.parent_type == "BONE"
            and not any(m.type == "ARMATURE" for m in o.modifiers)
        ):
            n.vertex_groups.clear()
            n.vertex_groups.new(name=o.parent_bone).add(
                range(len(n.data.vertices)), 1.0, "REPLACE"
            )
        elif rig and rig_of(o):
            if (
                not n.vertex_groups
            ):  # the weights came with the mesh, their names did not
                for g in o.vertex_groups:
                    n.vertex_groups.new(name=g.name)
        elif rig:  # what stands beside the skeleton hangs on a bone that stands too
            n.vertex_groups.clear()
            n.vertex_groups.new(name=STILL).add(
                range(len(n.data.vertices)), 1.0, "REPLACE"
            )
        new.append(n)
    if rig:
        data = rig.data.copy()
        data.pose_position = "POSE"
        turned = place @ rig.matrix_world
        for x in [x for x in bpy.data.objects if x.name == "Armature"]:
            x.name = "was"
        body = bpy.data.objects.new(
            "Armature", data
        )  # the name Unreal leaves out of the skeleton
        scene.collection.objects.link(body)
        body.matrix_world = turned
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if (
            any(not rig_of(o) for o in objs)
            or sum(not x.parent for x in data.bones) > 1
        ):
            ground(body)
        keys(body, poses, turned.to_scale())
        for n in new:
            n.parent = body
            n.modifiers.new("rig", "ARMATURE").object = body
        new.append(body)
    bpy.ops.object.select_all(action="DESELECT")
    for n in new:
        n.select_set(True)
    scene.unit_settings.system, scene.unit_settings.scale_length = "METRIC", 0.01
    scene.frame_start, scene.frame_end = 1, max(1, frames)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"}, path_mode="COPY",
                             embed_textures=True, add_leaf_bones=False, mesh_smooth_type="FACE", use_tspace=False,
                             bake_anim=bool(rig) and frames > 1, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0.0)  # fmt: skip
    return "skeletal" if rig else "static"


def keys(body, poses, size):
    """The same poses on the skeleton in centimetres, a key on every frame."""
    small = Matrix.Diagonal((1 / size[0], 1 / size[1], 1 / size[2], 1))
    held = {}
    for f, pose in enumerate(poses, 1):
        there = {
            x.name: pose[x.name] @ small if x.name in pose else x.matrix_local
            for x in body.data.bones
        }
        for x in body.data.bones:
            now = there[x.name]
            rest = x.matrix_local
            if x.parent:
                now = there[x.parent.name].inverted() @ now
                rest = x.parent.matrix_local.inverted() @ rest
            at, q, big = (rest.inverted() @ now).decompose()
            p = body.pose.bones[x.name]
            p.rotation_mode = "QUATERNION"
            if x.name in held:
                q.make_compatible(held[x.name])
            held[x.name] = q
            p.location, p.rotation_quaternion, p.scale = at, q, big
            for path in ("location", "rotation_quaternion", "scale"):
                p.keyframe_insert(path, frame=f)


def op_unreal_asset():
    """assets/<name>.blend as <name>.fbx or <name>.abc."""
    name, frames = job["asset"], job["frames"]
    bpy.ops.wm.open_mainfile(filepath=job["file"], load_ui=False)
    scene = bpy.context.scene
    as_rendered()
    scene.frame_set(1)
    root = next(iter(bpy.data.collections[name].objects))
    place = Matrix.LocRotScale(root.location, None, root.scale)
    objs = meshes(bpy.data.collections[f"{name}_parts"].objects)
    ours, theirs, hosts, shown, cache = realize(frames)
    old = {o for o in bpy.data.objects if o.instance_type in ("VERTS", "FACES")}
    objs = [o for o in objs if o.parent not in old] + ours  # (it is only the pattern)
    for o in old:
        o.instance_type = "NONE"  # their copies are meshes now
    if not objs:
        raise SystemExit(f"{name}: there is no mesh to give to Unreal")
    slots = {}
    for o in objs + theirs:
        for m in [s.material for s in o.material_slots] or [None]:
            slots.setdefault(m.name if m else "none", m)
    for m in shown:
        slots.setdefault(m.name if m else "none", m)
    looks = [material(m, job["out"], k) for k, m in enumerate(slots.values())]
    base = os.path.join(job["out"], name)
    for ext in (".fbx", ".abc"):
        if os.path.lexists(base + ext):
            os.unlink(base + ext)
    kind = False
    if not cache and not moves_alone(objs + theirs, frames):
        scene.frame_set(1)
        kind = as_fbx(objs + theirs, place, base + ".fbx", frames)
    if not kind:
        scene.frame_set(1)
        for o in theirs:
            bpy.data.objects.remove(o)
        for o in objs:
            if o.name in hosts:
                solid(o)
        # an Alembic file keeps the faces of a material by its name, in an order of its own
        for k, m in enumerate(slots.values()):
            looks[k]["slot"] = f"slot{k}"
            if m:
                m.name = f"slot{k}"
        as_cache(objs, place, base + ".abc", frames)
        kind = "cache"
    b.done(kind=kind, materials=looks, frames=frames)


def aim(m):
    """[roll, pitch, yaw] in Unreal of a camera or lamp that looks along its -z."""
    way = m.to_3x3() @ Vector((0, 0, -1))
    up = m.to_3x3() @ Vector((0, 1, 0))
    x, y, z = way.normalized()[0], -way.normalized()[1], way.normalized()[2]
    pitch, yaw = math.asin(max(-1, min(1, z))), math.atan2(y, x)
    if (
        math.hypot(x, y) < 1e-6
    ):  # straight down: the top of the picture says how it is turned
        s = -1 if z > 0 else 1
        yaw = math.atan2(-up[1] * s, up[0] * s)
    return [0.0, round(math.degrees(pitch), 4), round(math.degrees(yaw), 4)]


def steady(rows):
    """Angles that go on past 180 and do not jump back."""
    a = np.degrees(np.unwrap(np.radians(np.array(rows)), axis=0))
    return [[round(float(v), 4) for v in r] for r in a]


def op_unreal_set():
    """Where everything is: lights as they stand, assets and the camera on every frame."""
    lights, shots = {}, {}
    for name, path in job["lights"].items():
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        lights[name] = [
            {
                "name": o.name, "at": flip(o.matrix_world.translation), "turn": aim(o.matrix_world),
                "sun": o.data.type == "SUN", "power": o.data.energy, "size": getattr(o.data, "size", 0) * 100,
                "color": [round(v, 5) for v in o.data.color],
            }
            for o in bpy.data.objects if o.type == "LIGHT"
        ]  # fmt: skip
    for name, shot in job["shots"].items():
        bpy.ops.wm.open_mainfile(filepath=shot["file"], load_ui=False)
        scene = bpy.context.scene
        cam = scene.camera
        rows = {
            n: {"asset": a, "at": [], "turn": [], "scale": 1.0}
            for n, a in shot["use"].items()
        }
        camera = {"at": [], "turn": [], "lens": cam.data.lens}
        stands = {o.get("use", o.name): o for o in scene.objects}
        for f in range(1, shot["frames"] + 1):
            scene.frame_set(f)
            for n, r in rows.items():
                m = stands[n].matrix_world
                r["at"].append(flip(m.translation))
                r["turn"].append([0.0, 0.0, -math.degrees(m.to_euler().z)])
                r["scale"] = round(m.to_scale()[0], 6)
            camera["at"].append(flip(cam.matrix_world.translation))
            camera["turn"].append(aim(cam.matrix_world))
        for r in (*rows.values(), camera):
            r["turn"] = steady(r["turn"])
            for k in ("at", "turn"):  # what stands still once
                if all(v == r[k][0] for v in r[k]):
                    r[k] = r[k][:1]
        shots[name] = {
            "frames": shot["frames"],
            "lights": shot["lights"],
            "use": rows,
            "camera": camera,
        }
    b.done(lights=lights, shots=shots)


{"scene_unreal_asset": op_unreal_asset, "scene_unreal_set": op_unreal_set}[job["op"]]()
