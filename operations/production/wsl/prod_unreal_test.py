"""Tests for prod_unreal_import.py: python3 -m unittest prod_unreal_test

Unreal is not here: a stand-in for its module notes what the script asks of it."""

import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_unreal_import as pi

SCENE = {
    "project": "acme", "fps": 24, "size": [1080, 1920],
    "assets": {
        "hero": {"file": "hero.fbx", "kind": "skeletal", "frames": 48, "materials": []},
        "cape": {"file": "cape.abc", "kind": "cache", "frames": 48, "materials": [
            {"slot": "slot0", "name": "red", "color": [1, 0, 0], "roughness": 0.5, "metallic": 0},
            {"slot": "slot1", "name": "print", "color": [1, 1, 1], "roughness": 0.5, "metallic": 0, "texture": "textures/a.png"}]},
        "floor": {"file": "floor.fbx", "kind": "static", "frames": 48, "materials": []},
    },
    "lights": {"day": [
        {"name": "key", "at": [1, 2, 3], "turn": [0, -30, 90], "sun": False, "power": 100, "size": 50, "color": [1, 1, 1]},
        {"name": "sun", "at": [0, 0, 0], "turn": [0, -50, 0], "sun": True, "power": 4, "size": 0, "color": [1, 1, 1]}]},
    "shots": {"s01": {"frames": 48, "lights": "day", "camera": {"at": [[0, 600, 160]], "turn": [[0, 0, -90]], "lens": 35},
        "use": {"hero": {"asset": "hero", "at": [[0, 0, 0], [1, 0, 0], [2, 0, 0]], "turn": [[0, 0, 0]], "scale": 1.0},
                "cape": {"asset": "cape", "at": [[0, 0, 0]], "turn": [[0, 0, 0]], "scale": 1.0},
                "floor": {"asset": "floor", "at": [[0, 0, 0]], "turn": [[0, 0, 0]], "scale": 1.0}}}},
}  # fmt: skip


def stand_in(brought, there=(), stale=()):
    """A stand-in for Unreal: brought says what each asset's file holds; there: the levels,
    sequences and materials it has already; stale: classes an asset's folder still holds."""
    unreal = mock.MagicMock()
    for name in ("StaticMesh", "SkeletalMesh", "GeometryCache", "AnimSequence"):
        methods = {
            "set_editor_property": mock.MagicMock(),
            "material_slot_names": (),
            "get_editor_property": lambda self, name: {
                "skeleton": "bones",
                "material_slot_names": ["slot1", "slot0"],
                "materials": ["old", "old"],
            }[name],
        }
        setattr(unreal, name, type(name, (), methods))
    tasks = []

    def new_task():
        task = mock.MagicMock()
        tasks.append(task)

        def paths(_name):
            asset = task.destination_path.split("/")[-1]
            only = (
                task.options.mesh_type_to_import == unreal.FBXImportType.FBXIT_ANIMATION
            )
            return [
                ("new", c)
                for c in brought.get(asset, [])
                if (c == "AnimSequence") == only
            ]

        task.get_editor_property.side_effect = paths
        return task

    unreal.AssetImportTask.side_effect = new_task
    store = unreal.EditorAssetLibrary
    store.list_assets.side_effect = lambda folder, recursive: [
        ("old", c) for c in stale
    ]
    store.load_asset.side_effect = lambda p: (
        getattr(unreal, p[1])() if isinstance(p, tuple) else mock.MagicMock()
    )
    store.does_asset_exist.side_effect = lambda p: p in there
    unreal.get_editor_subsystem.return_value.load_level.side_effect = lambda p: (
        p in there
    )
    return unreal, tasks


def run(unreal, scene=SCENE):
    with (
        tempfile.TemporaryDirectory() as d,
        mock.patch.dict(sys.modules, unreal=unreal),
        mock.patch.object(pi, "HERE", d),
    ):
        pathlib.Path(d, "scene.json").write_text(json.dumps(scene), encoding="utf-8")
        pi.main()


BROUGHT = {
    "hero": ["SkeletalMesh", "AnimSequence"],
    "cape": ["GeometryCache"],
    "floor": ["StaticMesh"],
}


class ImportTest(unittest.TestCase):
    def test_a_scene_is_built(self):
        unreal, _tasks = stand_in(BROUGHT)
        channels = [mock.MagicMock() for _ in range(9)]
        seq = unreal.AssetToolsHelpers.get_asset_tools.return_value.create_asset.return_value
        seq.add_possessable.return_value.add_track.return_value.add_section.return_value.get_all_channels.return_value = channels
        run(unreal)
        unreal.log_error.assert_not_called()
        actors = unreal.get_editor_subsystem.return_value
        self.assertEqual(actors.spawn_actor_from_object.call_count, 3)
        self.assertEqual(
            actors.spawn_actor_from_class.call_count, 3
        )  # two lights and the camera
        kinds = [
            c.args[0] for c in seq.add_possessable.return_value.add_track.call_args_list
        ]
        self.assertIn(unreal.MovieSceneSkeletalAnimationTrack, kinds)
        self.assertIn(unreal.MovieSceneGeometryCacheTrack, kinds)
        # hero: three keys; cape, floor and the camera: one each
        self.assertEqual(channels[0].add_key.call_count, 6)
        self.assertEqual(
            [c.args[1] for c in channels[0].add_key.call_args_list][:3], [0, 1, 2]
        )
        seq.set_playback_end.assert_called_with(48)
        actors.new_level.assert_called_once_with("/Game/acme/Levels/s01")

    def tracks(self, unreal):
        seq = unreal.AssetToolsHelpers.get_asset_tools.return_value.create_asset.return_value
        return [
            c.args[0] for c in seq.add_possessable.return_value.add_track.call_args_list
        ]

    def test_an_old_movement_is_not_taken_for_a_new_cache(self):
        unreal, _tasks = stand_in(
            {**BROUGHT, "hero": ["GeometryCache"]},
            stale=["SkeletalMesh", "AnimSequence"],
        )
        scene = json.loads(json.dumps(SCENE))
        scene["assets"]["hero"]["kind"] = "cache"
        run(unreal, scene)
        self.assertNotIn(unreal.MovieSceneSkeletalAnimationTrack, self.tracks(unreal))
        self.assertEqual(
            self.tracks(unreal).count(unreal.MovieSceneGeometryCacheTrack), 2
        )

    def test_a_file_that_did_not_come_in_is_told(self):
        unreal, _tasks = stand_in({**BROUGHT, "floor": []}, stale=["StaticMesh"])
        run(unreal)
        self.assertIn("floor.fbx", unreal.log_error.call_args.args[0])
        spawned = unreal.get_editor_subsystem.return_value.spawn_actor_from_object
        self.assertEqual(spawned.call_count, 2)

    def test_another_movement_is_not_taken_when_the_new_one_is_missing(self):
        unreal, _tasks = stand_in(
            {**BROUGHT, "hero": ["SkeletalMesh"]}, stale=["AnimSequence"]
        )
        run(unreal)
        self.assertIn("without its movement", unreal.log_error.call_args.args[0])
        self.assertNotIn(unreal.MovieSceneSkeletalAnimationTrack, self.tracks(unreal))

    def test_materials_go_on_the_slot_of_their_name(self):
        unreal, _tasks = stand_in(BROUGHT)
        with mock.patch.object(
            pi, "paint", side_effect=lambda _u, m, _i, _f: m["name"]
        ):
            run(unreal)
        unreal.GeometryCache.set_editor_property.assert_called_once_with(
            "materials", ["print", "red"]
        )

    def test_an_unreal_that_does_not_tell_slot_names(self):
        unreal, _tasks = stand_in(BROUGHT)

        del unreal.GeometryCache.material_slot_names
        with mock.patch.object(
            pi, "paint", side_effect=lambda _u, m, _i, _f: m["name"]
        ):
            run(unreal)
        unreal.GeometryCache.set_editor_property.assert_called_once_with(
            "materials", ["red", "print"]
        )
        unreal.log_warning.assert_called_once()

    def test_a_second_run_updates_what_is_ours(self):
        level = "/Game/acme/Levels/s01"
        sequence = "/Game/acme/Sequences/s01"
        paint = "/Game/acme/Assets/cape/M_0_red"
        unreal, tasks = stand_in(BROUGHT, there=(level, sequence, paint))
        editor = unreal.get_editor_subsystem.return_value
        ours, theirs = mock.MagicMock(), mock.MagicMock()
        ours.actor_has_tag.return_value = True
        theirs.actor_has_tag.return_value = False
        editor.get_all_level_actors.return_value = [ours, theirs]
        seq = mock.MagicMock()
        gone = []

        def binding(name):
            b = mock.MagicMock()
            b.get_display_name.return_value = name
            b.remove.side_effect = lambda: gone.append(name)
            return b

        seq.get_bindings.return_value = [
            binding(n) for n in ("prod cape", "my light", "prod cape (cache)")
        ]
        seq.find_tracks_by_type.return_value = ["cut"]
        load = unreal.EditorAssetLibrary.load_asset.side_effect
        unreal.EditorAssetLibrary.load_asset.side_effect = lambda p: (
            seq if p == sequence else load(p)
        )
        run(unreal)
        self.assertEqual(gone, ["prod cape (cache)", "prod cape"])
        seq.remove_track.assert_called_once_with("cut")
        seq.set_playback_end.assert_called_once_with(48)
        editor.new_level.assert_not_called()
        editor.destroy_actor.assert_called_once_with(ours)
        unreal.EditorAssetLibrary.delete_asset.assert_not_called()
        unreal.MaterialEditingLibrary.delete_all_material_expressions.assert_called_once()
        self.assertTrue(all(t.replace_existing is True for t in tasks))

    def test_it_stops_without_a_level(self):
        unreal, _tasks = stand_in(BROUGHT)
        unreal.get_editor_subsystem.return_value.new_level.return_value = False
        with self.assertRaises(RuntimeError):
            run(unreal)
        unreal.get_editor_subsystem.return_value.spawn_actor_from_class.assert_not_called()


if __name__ == "__main__":
    unittest.main()
