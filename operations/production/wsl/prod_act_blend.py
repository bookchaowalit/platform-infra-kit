"""A motion file on a model's skeleton, in Blender (prod_scene.py's motion:). prod_retarget.py says
how each bone turns; this reads the skeleton and sets the keys."""

import pathlib

import bpy
import numpy as np
import prod_retarget as rt
from mathutils import Matrix, Vector


def at_rest(objs):
    """The model's skeleton, its own movement taken off, standing as it was made."""
    found = [o for o in objs if o.type == "ARMATURE"]
    if not found:
        raise SystemExit("motion: the model has no skeleton (prod ai rig gives it one)")

    def moved(rig):  # how much hangs on it
        return sum(
            any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)
            for o in objs
        )

    rig = max(found, key=lambda o: (moved(o), len(o.data.bones)))
    old = [o.animation_data for o in bpy.data.objects if o.animation_data]
    for d in old:
        d.id_data.animation_data_clear()
    for a in list(bpy.data.actions):
        if not a.users or a.use_fake_user:
            bpy.data.actions.remove(a)
    rig.data.pose_position = "POSE"
    for p in rig.pose.bones:
        p.matrix_basis = Matrix()
        for c in p.constraints:
            c.mute = True
    for o in objs:  # shapes of a face stay as the file has them
        if o.type == "MESH" and o.data.shape_keys and o.data.shape_keys.animation_data:
            o.data.shape_keys.animation_data_clear()
    bpy.context.view_layer.update()
    return rig


def bones_of(rig):
    """The bones at rest in the world, parents first."""
    out, at = [], {}
    for i, x in enumerate(rig.data.bones):  # Blender keeps parents first
        at[x.name] = i
        out.append({"name": x.name, "parent": at[x.parent.name] if x.parent else None,
                    "head": np.array(rig.matrix_world @ x.head_local), "tail": np.array(rig.matrix_world @ x.tail_local)})  # fmt: skip
    return out


def move(rig, motion, frames, fps):
    """Keys on every frame: the turns, and where the hips go."""
    source = rt.read_bvh(
        pathlib.Path(motion["file"]).read_text(encoding="utf-8", errors="replace")
    )
    bones = bones_of(rig)
    times = [motion["start"] + f / fps * motion["speed"] for f in range(frames)]
    if times[0] > (len(source["turns"]) - 1) / source["fps"]:
        raise SystemExit("motion: start is after its end")
    try:
        turns, go, names = rt.retarget(source, bones, times)
    except ValueError as e:
        raise SystemExit(f"motion: {e}") from None
    into = np.array(rig.matrix_world.to_3x3().inverted())
    axes = np.array(rig.matrix_world.to_quaternion().to_matrix())
    hips = next(b for b in rig.data.bones if b.name == names["hips"])
    carrier = hips
    while (
        carrier.use_connect and carrier.parent
    ):  # a connected bone cannot move by itself
        carrier = carrier.parent
    held, turned = {}, keyed(bones, names)
    for i, x in enumerate(rig.data.bones):
        p = rig.pose.bones[x.name]
        p.rotation_mode = "QUATERNION"
        rest = np.array(x.matrix_local.to_3x3())
        up = bones[i]["parent"]
        for f in range(frames):
            world = turns[f, i] if up is None else turns[f, up].T @ turns[f, i]
            q = Matrix(rest.T @ axes.T @ world @ axes @ rest).to_quaternion()
            if f:
                q.make_compatible(held[x.name])
            held[x.name] = q
            p.rotation_quaternion = q
            if i in turned or x == carrier:
                p.keyframe_insert("rotation_quaternion", frame=f + 1)
            if x == carrier:
                p.location = Vector(rest.T @ (into @ go[f]))
                p.keyframe_insert("location", frame=f + 1)
    fingers = sum(r[-1].isdigit() for r in names)
    said = [f"{r}={n}" for r, n in names.items() if not r[-1].isdigit()]
    said += [f"{fingers} finger bones"] * (fingers > 0)
    print("motion:", ", ".join(said), flush=True)


def keyed(bones, names):
    """The bones that turn against their parent."""
    used = set(names.values())
    out = {i for i, b in enumerate(bones) if b["name"] in used}
    for i in list(out):  # and those between two of them (a spine of many bones)
        p = bones[i]["parent"]
        way = []
        while p is not None and p not in out:
            way.append(p)
            p = bones[p]["parent"]
        if p is not None:
            out.update(way)
    return out
