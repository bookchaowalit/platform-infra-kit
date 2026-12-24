"""Builds a prod ai scene in Unreal Engine 5: a level and a sequence for every shot.

In Unreal: turn on the plugins Python Editor Script Plugin, Editor Scripting Utilities and Alembic
Importer (Edit > Plugins), then Tools > Execute Python Script and pick this file. It reads the
files beside it. Run it again after a new version: its assets, levels and sequences are brought up
to date, and what you put in the levels yourself stays.
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CANDELA = 683 / 3.14159  # of a watt, straight ahead of a flat lamp


KINDS = {
    "static": ("SM", "StaticMesh"),
    "skeletal": ("SK", "SkeletalMesh"),
    "cache": ("GC", "GeometryCache"),
}
OURS = "prod"  # the tag of every actor this script puts in a level, and its name in a sequence
BODY = " (cache)"


def main():
    import unreal

    # opening a level closes the one that is open
    if not unreal.EditorLoadingAndSavingUtils.save_dirty_packages_with_dialog(
        True, True
    ):
        raise RuntimeError("prod: stopped, there is unsaved work")

    with open(os.path.join(HERE, "scene.json"), encoding="utf-8") as f:
        data = json.load(f)
    home = f"/Game/{data['project']}"
    made = {}
    for name, a in data["assets"].items():
        made[name] = bring(unreal, name, a, f"{home}/Assets/{name}")
    for name, shot in data["shots"].items():
        build(unreal, data, name, shot, made, home)
    unreal.EditorAssetLibrary.save_directory(home)
    unreal.log(f"prod: {len(made)} assets and {len(data['shots'])} shots are in {home}")


def fetch(unreal, a, folder, name, options, want):
    """One file in, and of what came in now the asset of the class we want (or None): the folder
    may hold others from an earlier version."""
    task = unreal.AssetImportTask()
    task.filename = os.path.join(HERE, a["file"])
    task.destination_path, task.destination_name = folder, name
    task.automated, task.replace_existing, task.save = True, True, True
    task.options = options
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    came = [
        unreal.EditorAssetLibrary.load_asset(p)
        for p in task.get_editor_property("imported_object_paths")
    ]
    return next((x for x in came if isinstance(x, getattr(unreal, want))), None)


def movement(unreal, name, a, folder, mesh):
    """The file's movement, brought in by itself so that it cannot be taken for another."""
    o = unreal.FbxImportUI()
    o.automated_import_should_detect_type = False
    o.import_mesh, o.import_materials, o.import_textures = False, False, False
    o.import_as_skeletal, o.import_animations = True, True
    o.mesh_type_to_import = unreal.FBXImportType.FBXIT_ANIMATION
    o.skeleton = mesh.get_editor_property("skeleton")
    got = fetch(unreal, a, folder, f"A_{name}", o, "AnimSequence")
    if got is None:
        unreal.log_error(f"prod: {a['file']} came in without its movement")
    return got


def bring(unreal, name, a, folder):
    """One file in; {"mesh": what stands in the level, "moves": its animation}."""
    start, want = KINDS[a["kind"]]  # named by kind: an asset cannot change its class
    if a["kind"] == "cache":
        o = unreal.AbcImportSettings()
        o.import_type = unreal.AlembicImportType.GEOMETRY_CACHE
        turn = o.conversion_settings
        turn.preset = unreal.AbcConversionPreset.MAYA
        turn.scale, turn.rotation = unreal.Vector(1, -1, 1), unreal.Vector(90, 0, 0)
        o.conversion_settings = turn
        when = o.sampling_settings
        when.frame_start, when.frame_end = 1, a["frames"]
        o.sampling_settings = when
        one = o.geometry_cache_settings
        one.flatten_tracks = True
        o.geometry_cache_settings = one
    else:
        o = unreal.FbxImportUI()
        bones = a["kind"] == "skeletal"
        o.automated_import_should_detect_type = False
        o.import_mesh, o.import_materials, o.import_textures = True, True, True
        o.import_as_skeletal = bones
        o.import_animations = False
        o.mesh_type_to_import = (
            unreal.FBXImportType.FBXIT_SKELETAL_MESH
            if bones
            else unreal.FBXImportType.FBXIT_STATIC_MESH
        )
        if not bones:
            o.static_mesh_import_data.combine_meshes = True
    mesh = fetch(unreal, a, folder, f"{start}_{name}", o, want)
    out = {"mesh": mesh, "moves": None}
    if mesh is None:
        unreal.log_error(
            f"prod: {a['file']} did not come in (is its importer plugin on?)"
        )
    elif a["kind"] == "skeletal" and a["frames"] > 1:
        out["moves"] = movement(unreal, name, a, folder, mesh)
    elif a["kind"] == "cache":
        dress(unreal, mesh, a, folder)
    return out


def dress(unreal, mesh, a, folder):
    """Our materials on a cache, each on the slot of its name: the file has an order of its own."""
    ours = {
        m["slot"]: paint(unreal, m, i, folder) for i, m in enumerate(a["materials"])
    }
    slots = []
    if hasattr(mesh, "material_slot_names"):
        slots = [str(n) for n in mesh.get_editor_property("material_slot_names")]
    elif len(ours) > 1:  # Unreal 5.2 and before do not tell them
        unreal.log_warning(f"prod: {a['file']}: look whether its materials are right")
    if len(ours) == 1 or not slots:
        found = list(ours.values()) * (max(1, len(slots)) if len(ours) == 1 else 1)
    else:
        there = list(mesh.get_editor_property("materials"))
        there += [None] * (len(slots) - len(there))
        found = [ours.get(n, old) for n, old in zip(slots, there)]
        if not set(slots) & set(ours):
            unreal.log_error(f"prod: {a['file']}: put its materials on by hand")
    mesh.set_editor_property("materials", found)


def paint(unreal, m, i, folder):
    """A plain material, made again each time: an Alembic file has none."""
    tools, edit = (
        unreal.AssetToolsHelpers.get_asset_tools(),
        unreal.MaterialEditingLibrary,
    )
    name = f"M_{i}_" + "".join(c if c.isalnum() else "_" for c in m["name"])
    path = f"{folder}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.EditorAssetLibrary.load_asset(path)
        edit.delete_all_material_expressions(mat)
    else:
        mat = tools.create_asset(
            name, folder, unreal.Material, unreal.MaterialFactoryNew()
        )
    mat.set_editor_property("two_sided", True)
    if "texture" in m:
        task = unreal.AssetImportTask()
        task.filename, task.destination_path = os.path.join(HERE, m["texture"]), folder
        task.automated, task.replace_existing, task.save = True, True, True
        tools.import_asset_tasks([task])
        node = edit.create_material_expression(
            mat, unreal.MaterialExpressionTextureSample, -400, 0
        )
        node.texture = unreal.EditorAssetLibrary.load_asset(
            task.imported_object_paths[0]
        )
        edit.connect_material_property(
            node, "RGB", unreal.MaterialProperty.MP_BASE_COLOR
        )
    else:
        node = edit.create_material_expression(
            mat, unreal.MaterialExpressionConstant3Vector, -400, 0
        )
        node.constant = unreal.LinearColor(*m["color"], 1)
        edit.connect_material_property(node, "", unreal.MaterialProperty.MP_BASE_COLOR)
    for key, where, y in (
        ("roughness", "MP_ROUGHNESS", 200),
        ("metallic", "MP_METALLIC", 300),
    ):
        node = edit.create_material_expression(
            mat, unreal.MaterialExpressionConstant, -400, y
        )
        node.r = m[key]
        edit.connect_material_property(
            node, "", getattr(unreal.MaterialProperty, where)
        )
    edit.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def spot(unreal, v):
    """[roll, pitch, yaw] as Unreal's own."""
    return unreal.Rotator(roll=v[0], pitch=v[1], yaw=v[2])


def sequence(unreal, name, folder):
    """The shot's sequence, without what an earlier run put in it. It is never deleted: what
    refers to it, in the person's own levels too, would lose it."""
    store = unreal.EditorAssetLibrary
    if not store.does_asset_exist(f"{folder}/{name}"):
        return unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, folder, unreal.LevelSequence, unreal.LevelSequenceFactoryNew()
        )
    seq = store.load_asset(f"{folder}/{name}")
    ours = [
        b
        for b in seq.get_bindings()
        if str(b.get_display_name()).startswith(f"{OURS} ")
    ]
    # a component goes before the actor it is part of
    for b in sorted(ours, key=lambda b: not str(b.get_display_name()).endswith(BODY)):
        b.remove()
    find = getattr(seq, "find_tracks_by_type", None) or seq.find_master_tracks_by_type
    drop = getattr(seq, "remove_track", None) or seq.remove_master_track
    for cut in find(unreal.MovieSceneCameraCutTrack):
        drop(cut)
    return seq


def bind(seq, thing, name):
    """The thing in the sequence, named so that the next run knows it as ours."""
    bound = seq.add_possessable(thing)
    bound.set_display_name(f"{OURS} {name}")
    return bound


def build(unreal, data, name, shot, made, home):
    level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    # (EditorAssetLibrary does not take levels: an old one is opened and emptied of our things)
    where = f"{home}/Levels/{name}"
    if level.load_level(where):
        for a in actors.get_all_level_actors():
            if a.actor_has_tag(OURS):
                actors.destroy_actor(a)
    elif not level.new_level(where):
        raise RuntimeError(f"prod: the level {where} could not be made")
    seq = sequence(unreal, name, f"{home}/Sequences")
    n = shot["frames"]
    seq.set_display_rate(unreal.FrameRate(data["fps"], 1))
    seq.set_playback_start(0)
    seq.set_playback_end(n)

    for lamp in data["lights"][shot["lights"]]:
        kind = unreal.DirectionalLight if lamp["sun"] else unreal.RectLight
        a = actors.spawn_actor_from_class(
            kind, unreal.Vector(*lamp["at"]), spot(unreal, lamp["turn"])
        )
        a.set_actor_label(f"light_{lamp['name']}")
        a.set_editor_property("tags", [OURS])
        c = a.light_component
        c.set_mobility(unreal.ComponentMobility.MOVABLE)
        c.set_light_color(unreal.LinearColor(*lamp["color"], 1))
        if not lamp["sun"]:
            c.set_intensity_units(unreal.LightUnits.CANDELAS)
            c.set_source_width(lamp["size"])
            c.set_source_height(lamp["size"])
            c.set_attenuation_radius(10000)
        c.set_intensity(lamp["power"] * (1 if lamp["sun"] else CANDELA))

    for as_name, u in shot["use"].items():
        got = made[u["asset"]]
        if got["mesh"] is None:
            continue
        a = actors.spawn_actor_from_object(
            got["mesh"], unreal.Vector(*u["at"][0]), spot(unreal, u["turn"][0])
        )
        a.set_actor_label(as_name)
        a.set_editor_property("tags", [OURS])
        a.set_actor_scale3d(unreal.Vector(u["scale"], u["scale"], u["scale"]))
        bound = bind(seq, a, as_name)
        travel(unreal, bound, u, n)
        if got["moves"] is not None:
            part = bound.add_track(
                unreal.MovieSceneSkeletalAnimationTrack
            ).add_section()
            part.set_range(0, n)
            how = part.get_editor_property("params")
            how.set_editor_property("animation", got["moves"])
            part.set_editor_property("params", how)
        elif data["assets"][u["asset"]]["kind"] == "cache":
            body = bind(
                seq,
                a.get_component_by_class(unreal.GeometryCacheComponent),
                as_name + BODY,
            )
            part = body.add_track(unreal.MovieSceneGeometryCacheTrack).add_section()
            part.set_range(0, n)
            how = part.get_editor_property("params")
            how.set_editor_property("geometry_cache_asset", got["mesh"])
            part.set_editor_property("params", how)

    c = shot["camera"]
    cam = actors.spawn_actor_from_class(
        unreal.CineCameraActor, unreal.Vector(*c["at"][0]), spot(unreal, c["turn"][0])
    )
    cam.set_actor_label("camera")
    cam.set_editor_property("tags", [OURS])
    lens = cam.get_cine_camera_component()
    back = lens.get_editor_property("filmback")
    w, h = data["size"]
    back.set_editor_property("sensor_width", 36 * min(1, w / h))
    back.set_editor_property("sensor_height", 36 * min(1, h / w))
    lens.set_editor_property("filmback", back)
    lens.set_editor_property("current_focal_length", c["lens"])
    sharp = lens.get_editor_property("focus_settings")
    sharp.set_editor_property("focus_method", unreal.CameraFocusMethod.DISABLE)
    lens.set_editor_property("focus_settings", sharp)
    bound = bind(seq, cam, "camera")
    travel(unreal, bound, {**c, "scale": 1}, n)
    add = getattr(seq, "add_track", None) or seq.add_master_track
    cut = add(unreal.MovieSceneCameraCutTrack).add_section()
    cut.set_range(0, n)
    cut.set_camera_binding_id(seq.get_binding_id(bound))
    unreal.EditorAssetLibrary.save_loaded_asset(seq)
    level.save_current_level()


def travel(unreal, bound, row, frames):
    """Keys for what moves; one key for what stands."""
    part = bound.add_track(unreal.MovieScene3DTransformTrack).add_section()
    part.set_range(0, frames)
    straight = unreal.MovieSceneKeyInterpolation.LINEAR
    lines = part.get_all_channels()  # place, then roll pitch yaw, then scale
    for first, rows in ((0, row["at"]), (3, row["turn"]), (6, [[row["scale"]] * 3])):
        for f, values in enumerate(rows):
            for i, v in enumerate(values):
                lines[first + i].add_key(
                    unreal.FrameNumber(f), v, interpolation=straight
                )


if __name__ == "__main__":
    main()
