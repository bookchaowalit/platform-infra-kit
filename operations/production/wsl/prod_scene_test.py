"""Tests for prod_scene.py: python3 -m unittest prod_scene_test

Reading scene.yaml, what is made again after a change, and the camera that frames everything.
Blender and ffmpeg are replaced here; real scenes are made by the self-test."""

import contextlib
import io
import json
import math
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_scene as ps  # noqa: E402

try:
    import yaml  # noqa: F401

    HAVE = True
except ImportError:
    HAVE = False

SCENE = """
size: 640x360
assets:
  hero: {file: hero.glb, height: 1.8}
  floor: {shape: floor}
lights:
  day: {preset: soft}
  night: {lamps: [{at: [1, -2, 3]}]}
shots:
  s01: {lights: day, use: {hero: {}, floor: {}}}
  s02: {lights: night, seconds: 1, use: {floor: {}}}
"""
BOX = {"lo": [-0.5, -0.5, 0], "hi": [0.5, 0.5, 1.8]}


@unittest.skipUnless(HAVE, "PyYAML is not installed")
class SceneTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = pathlib.Path(tmp.name, "acme")
        self.src.mkdir()
        self.jobs = pathlib.Path(tmp.name, "renders/acme/scene")
        (self.src / "hero.glb").write_text("a model")
        self.write(SCENE)

    def write(self, text):
        (self.src / "scene.yaml").write_text(text)

    def run_job(self, version, **env):
        """The parts made by this run."""
        made = []

        def blender(job):
            made.append(job["name"])
            out = pathlib.Path(job["out"])
            if job["op"] != "shot":
                out.write_text(json.dumps(job))
                return {"box": BOX}
            files = [f"shots/{job['shot']}.blend"]
            (out / files[0]).write_text("shot")
            pathlib.Path(job["png"], "0001.png").write_text(f"picture {version}")
            return {"files": files, "device": "GPU"}

        def ffmpeg(*args):
            pathlib.Path(args[-1]).write_text("video")

        with (
            mock.patch.object(ps, "blender", blender),
            mock.patch.object(ps, "ffmpeg", ffmpeg),
            mock.patch.object(ps, "BLENDER", pathlib.Path(__file__)),
            mock.patch.dict(os.environ, env),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            ps.scene(self.src, self.jobs / version)
        return made

    def fails(self, text, words):
        with (
            self.assertRaises(SystemExit) as e,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            ps.read_scene(text, self.src)
        self.assertIn(words, f"{e.exception} {err.getvalue()}")

    def test_only_what_a_change_touches_is_made_again(self):
        self.assertEqual(len(self.run_job("v001")), 6)
        self.assertEqual(self.run_job("v002"), [])
        reg = json.loads((self.jobs / "v002/scene.json").read_text())["parts"]
        self.assertEqual(reg["assets/hero"]["used_by"], ["s01"])
        self.assertEqual(reg["assets/floor"]["used_by"], ["s01", "s02"])
        self.assertEqual(reg["shots/s01"]["from"], "v001")
        self.assertEqual((self.jobs / "v002/s01.png").read_text(), "picture v001")
        (self.src / "hero.glb").write_text("another model")
        self.assertEqual(self.run_job("v003"), ["assets/hero", "shots/s01"])
        self.write(SCENE.replace("[1, -2, 3]", "[1, -2, 4]"))
        self.assertEqual(self.run_job("v004"), ["lights/night", "shots/s02"])

    def test_going_back_takes_the_older_version(self):
        self.run_job("v001")
        self.write(SCENE.replace("1.8", "1.5"))
        self.run_job("v002")
        self.write(SCENE)
        self.assertEqual(self.run_job("v003"), [])

    def test_a_part_changed_by_hand_or_gone_is_not_taken(self):
        self.run_job("v001")
        (self.jobs / "v001/s01.png").write_text("retouched v001")  # the same length
        (self.jobs / "v001/lights/day.blend").unlink()
        self.assertEqual(self.run_job("v002"), ["lights/day", "shots/s01"])
        self.assertEqual((self.jobs / "v001/s01.png").read_text(), "retouched v001")

    def test_a_kept_part_is_a_copy(self):
        self.run_job("v001")
        self.run_job("v002")
        with open(self.jobs / "v002/s01.png", "a") as f:
            f.write(" retouched")
        self.assertEqual((self.jobs / "v001/s01.png").read_text(), "picture v001")

    def test_a_texture_beside_an_obj_counts(self):
        (self.src / "hero.obj").write_text("mtllib hero.mtl")
        (self.src / "hero.mtl").write_text("map_Kd \u00c9corce.png")
        (self.src / "\u00c9corce.png").write_text("red")
        (self.src / "other.png").write_text("not the hero's")
        self.write(SCENE.replace("hero.glb", "hero.obj"))
        self.run_job("v001")
        (self.src / "other.png").write_text("changed")
        self.assertEqual(self.run_job("v002"), [])
        (self.src / "\u00c9corce.png").write_text("blue")
        self.assertEqual(self.run_job("v003"), ["assets/hero", "shots/s01"])

    def test_force_and_other_settings_make_it_again(self):
        self.run_job("v001")
        self.assertEqual(len(self.run_job("v002", FORCE="1")), 6)
        self.assertEqual(self.run_job("v003", SAMPLES="8"), ["shots/s01", "shots/s02"])

    def test_models_alone_get_a_scene(self):
        (self.src / "scene.yaml").unlink()
        (self.src / "Hero 2.glb").write_text("b")
        (self.src / "floor.obj").write_text("c")
        spec = ps.read_scene(ps.first_scene(self.src), self.src)
        self.assertEqual(sorted(spec["assets"]), ["floor", "floor-2", "hero", "hero-2"])
        self.assertEqual(len(spec["shots"]["s01"]["use"]), 4)

    def test_mistakes_are_named(self):
        self.fails(SCENE.replace("hero.glb", "nobody.glb"), "nobody.glb is not in")
        self.fails(SCENE.replace("hero.glb", "../x.glb"), "name of a pushed model")
        self.fails(SCENE.replace("lights: day", "lights: noon"), "no lights 'noon'")
        self.fails(SCENE.replace("{hero: {},", "{hreo: {},"), "no asset 'hreo'")
        self.fails(SCENE.replace("preset: soft", "preset: warm"), "preset: studio")
        self.fails(SCENE.replace("seconds: 1", "second: 1"), "no setting 'second'")
        self.fails(SCENE.replace("640x360", "641x360"), "even numbers")
        self.fails(SCENE.replace("height: 1.8", "height: yes"), "a number")
        self.fails("assets: [1]", "name: value")
        self.fails("a: [", "cannot be read")
        self.fails(SCENE.replace("s02:", "s01:"), "s01 is there twice")
        self.fails(SCENE.replace("lights: day", "lights: [day]"), "no lights")
        self.fails(SCENE.replace("hero: {}", "hero: {asset: [hero]}"), "no asset")

    def test_mistakes_in_cloth_and_hair_are_named(self):
        def bad(asset, words):
            self.write(SCENE.replace("{file: hero.glb, height: 1.8}", asset))
            with (
                self.assertRaises(SystemExit) as e,
                contextlib.redirect_stderr(io.StringIO()) as err,
            ):
                ps.read_scene((self.src / "scene.yaml").read_text(), self.src)
            self.assertIn(words, f"{e.exception} {err.getvalue()}")

        bad("{shape: cloth, hang: nail}", "left, top, corners, flat")
        bad("{shape: cloth, hang: flat}", "needs over")
        bad("{shape: cloth, over: hero}", "not itself a cloth")
        bad("{shape: cloth, over: table}", "another asset")
        bad("{shape: cloth, size: [10, 0.1]}", "20 times")
        bad("{shape: cloth, wind: [90, 0, 0]}", "at most 40")
        bad("{shape: cloth, height: 2}", "no setting 'height'")
        bad("{shape: cube, cloth: {part: x}}", "cloth is for a model")
        bad("{file: hero.glb, cloth: {}}", "part")
        bad("{file: hero.glb, hair: {bare: top}}", "front, back")
        bad("{file: hero.glb, hair: {part: 3}}", "the name of an object")
        bad("{shape: floor, hair: {}}", "a floor has no hair")

    def test_cloth_lasts_as_long_as_its_longest_shot(self):
        text = SCENE.replace("height: 1.8}", "height: 1.8, hair: {length: 0.1}}")
        self.write(text)
        self.run_job("v001")
        self.assertEqual(self.run_job("v002"), [])
        # s02 does not have the hero: its length is nothing to the hair
        self.write(text.replace("seconds: 1,", "seconds: 2,"))
        self.assertEqual(self.run_job("v003"), ["shots/s02"])
        self.write(text.replace("s01: {lights: day,", "s01: {lights: day, seconds: 1,"))
        self.assertEqual(self.run_job("v004"), ["assets/hero", "shots/s01"])

    def test_cloth_and_hair_go_with_the_way_through_a_shot(self):
        def shot(seconds, **use):
            use = {"asset": "flag", "at": [0, 0, 0], "turn": 0, "scale": 1, **use}
            return {"seconds": seconds, "lights": "day", "use": {"flag": use}}

        def ways(flag, **shots):
            spec = {"fps": 24, "assets": {"flag": flag}, "shots": shots}
            ps.carry(spec)
            made = {n: a.get("carry") for n, a in spec["assets"].items()}
            return made, [s["use"]["flag"]["asset"] for s in shots.values()]

        flag = {"shape": "cloth", "hang": "left"}
        go = {"to": [0, 2, 0]}
        way = {"by": [0, 2, 0], "turn": 0, "frames": 48}
        self.assertEqual(ways(flag, a=shot(2, **go)), ({"flag": way}, ["flag"]))
        # at rest in one shot: that one keeps the name; the same way twice is one asset
        turned = {"at": [1, 0, 0], "to": [-3, 0, 0], "turn": 90, "scale": 2}
        self.assertEqual(
            ways(flag, a=shot(2), b=shot(2, **go), c=shot(2, **turned)),
            ({"flag": None, "flag_b": way}, ["flag", "flag_b", "flag_b"]),
        )
        self.assertEqual(ways(flag, a=shot(0, **go))[0], {"flag": None})  # a picture
        # what it hangs over goes the same way, or stays behind
        over = {**flag, "over": "table"}
        for to, scale, same in (
            ([0, 2, 0], 1, True),
            ([0, 1, 0], 1, False),
            ([0, 4, 0], 2, False),
        ):
            s = shot(2, **go)
            s["use"]["table"] = {
                **s["use"]["flag"],
                "asset": "table",
                "to": to,
                "scale": scale,
            }
            spec = {"fps": 24, "assets": {"flag": over, "table": {}}, "shots": {"a": s}}
            ps.carry(spec)
            self.assertEqual(spec["assets"]["flag"]["carry"], {**way, "over": same})
        for still in ({**flag, "hang": "flat"}, {"file": "a.glb"}):
            self.assertEqual(ways(still, a=shot(2, **go))[0], {"flag": None})

    def test_a_cloth_over_an_asset_is_made_after_it_and_again_with_it(self):
        text = SCENE.replace(
            "  floor: {shape: floor}", "  floor: {shape: floor}\n  box: {shape: cube}"
        ).replace("  hero: {file", "  sheet: {shape: cloth, over: box}\n  hero: {file")
        text = text.replace("use: {floor: {}}", "use: {floor: {}, sheet: {}}")
        self.write(text)
        made = self.run_job("v001")
        self.assertLess(made.index("assets/box"), made.index("assets/sheet"))
        self.write(text.replace("box: {shape: cube}", "box: {shape: cube, size: 2}"))
        self.assertEqual(
            self.run_job("v002"), ["assets/box", "assets/sheet", "shots/s02"]
        )

    def test_the_camera_has_every_model_in_the_frame(self):
        spec = ps.read_scene(SCENE, self.src)
        shot = spec["shots"]["s01"]
        shot["use"]["hero"].update(at=[3, 1, 0], to=[-3, 0, 0])
        boxes = {"hero": {**BOX, "floor": False},
                 "floor": {"lo": [-50, -50, 0], "hi": [50, 50, 0], "floor": True}}  # fmt: skip
        for size in ([1920, 1080], [1080, 1920]):
            cam = ps.frame_all(shot, boxes, size)
            ahead = [b - a for a, b in zip(cam["at"], cam["look"])]
            n = math.hypot(*ahead)
            ahead = [v / n for v in ahead]
            side = [ahead[1], -ahead[0], 0]
            k = math.hypot(*side)
            side = [v / k for v in side]
            wide = 18 / cam["lens"] * min(1, size[0] / size[1])
            for x in (3.5, -3.5):
                to = [p - q for p, q in zip((x, 0, 0.9), cam["at"])]
                depth = sum(p * q for p, q in zip(to, ahead))
                self.assertGreater(depth, 0)
                off = abs(sum(p * q for p, q in zip(to, side))) / depth
                self.assertLess(off, wide)


MOVE = """HIERARCHY
ROOT Hips
{
OFFSET 0 0 0
CHANNELS 3 Zrotation Xrotation Yrotation
End Site
{
OFFSET 0 10 0
}
}
MOTION
Frames: 1
Frame Time: 0.04
0 0 0
"""


class MotionTest(unittest.TestCase):
    TEXT = """
assets: {hero: {file: hero.glb, height: 1.8, motion: MOTION}}
shots:
  s01: {seconds: 2, use: {hero: {}}}
"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = pathlib.Path(tmp.name)
        (self.src / "hero.glb").write_text("model")
        (self.src / "a.bvh").write_text(MOVE)
        (self.src / "bad.bvh").write_text("HIERARCHY")

    def read(self, motion):
        return ps.read_scene(self.TEXT.replace("MOTION", motion), self.src)

    def test_a_motion_is_read_and_part_of_the_key(self):
        spec = self.read("a.bvh")
        self.assertEqual(
            spec["assets"]["hero"]["motion"], {"file": "a.bvh", "start": 0, "speed": 1}
        )
        self.assertEqual(
            self.read("{file: a.bvh, start: 2}")["assets"]["hero"]["motion"]["start"], 2
        )
        one = ps.keys_of(spec, self.src, "0", False)
        (self.src / "a.bvh").write_text(
            MOVE.replace('0 0 0\n"', "0 0 5").replace("Time: 0.04", "Time: 0.05")
        )
        two = ps.keys_of(spec, self.src, "0", False)
        self.assertNotEqual(one["assets/hero"], two["assets/hero"])
        self.assertNotEqual(one["shots/s01"], two["shots/s01"])

    def test_a_shot_made_before_parts_had_names_is_made_again(self):
        def shot(alias):
            text = self.TEXT.replace("MOTION", "a.bvh")
            spec = ps.read_scene(
                text.replace("use: {hero: {}}", f"use: {{{alias}: {{asset: hero}}}}"),
                self.src,
            )
            asked = []
            with mock.patch.object(
                ps, "key", side_effect=lambda *a: asked.append(a) or "k"
            ):
                ps.keys_of(spec, self.src, "0", False)
            return next(a for a in asked if a[0] == "shot")

        self.assertEqual(shot("lights_default")[-1], "named")
        self.assertNotEqual(shot("hero")[-1], "named")

    def test_projects_have_folders_of_their_own_in_unreal(self):
        self.assertEqual(ps.unreal_name("acme_2"), "acme_2")
        names = {ps.unreal_name(n) for n in ("a-b", "a_b", "a.b", "A_b", "งาน", "ฉาก")}
        self.assertEqual(len(names), 6)
        for n in names:
            self.assertRegex(n, r"^[a-z0-9_]+$")

    def test_a_wrong_motion_is_named(self):
        for motion, word in (("b.bvh", "not in the project"), ("bad.bvh", "cannot be read"), ("hero.glb", "pushed .bvh"),
                             ("{file: a.bvh, speed: 0}", "speed"), ("../a.bvh", "pushed .bvh")):  # fmt: skip
            with self.assertRaises(SystemExit) as e:
                self.read(motion)
            self.assertIn(word, str(e.exception))


if __name__ == "__main__":
    unittest.main()
