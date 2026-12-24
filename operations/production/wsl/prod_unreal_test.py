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
            {"name": "red", "color": [1, 0, 0], "roughness": 0.5, "metallic": 0},
            {"name": "print", "color": [1, 1, 1], "roughness": 0.5, "metallic": 0, "texture": "textures/a.png"}]},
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


class ImportTest(unittest.TestCase):
    def test_a_scene_is_built(self):
        unreal = mock.MagicMock()
        for name in ("StaticMesh", "SkeletalMesh", "GeometryCache", "AnimSequence"):
            setattr(
                unreal, name, type(name, (), {"set_editor_property": mock.MagicMock()})
            )
        brought = {
            "hero": [unreal.SkeletalMesh, unreal.AnimSequence],
            "cape": [unreal.GeometryCache],
            "floor": [unreal.StaticMesh],
        }
        store = unreal.EditorAssetLibrary
        store.list_assets.side_effect = lambda folder, recursive: [
            (folder.split("/")[-1], i)
            for i in range(len(brought[folder.split("/")[-1]]))
        ]
        store.load_asset.side_effect = lambda p: (
            brought[p[0]][p[1]]() if isinstance(p, tuple) else mock.MagicMock()
        )
        store.does_asset_exist.return_value = False
        channels = [mock.MagicMock() for _ in range(9)]
        seq = unreal.AssetToolsHelpers.get_asset_tools.return_value.create_asset.return_value
        seq.add_possessable.return_value.add_track.return_value.add_section.return_value.get_all_channels.return_value = channels
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.dict(sys.modules, unreal=unreal),
            mock.patch.object(pi, "HERE", d),
        ):
            pathlib.Path(d, "scene.json").write_text(
                json.dumps(SCENE), encoding="utf-8"
            )
            pi.main()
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


if __name__ == "__main__":
    unittest.main()
