"""Tests for prod_act.py: python3 -m unittest prod_act_test

Tracks, moods, captured faces and motion as numbers; and (where numpy, OpenCV and Pillow are
installed) a drawing that bends and changes its face, alone and in a shot."""

import contextlib
import csv
import io
import math
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_act as act
import prod_anime as pa

try:
    import cv2  # noqa: F401
    import numpy as np
    import scipy  # noqa: F401
    import yaml  # noqa: F401
    from PIL import Image

    PIX = True
except ImportError:
    PIX = False

FACE = {"eyes": [[70, 70, 30, 16], [130, 70, 30, 16]], "brows": [[130, 45, 34], [70, 45, 34]],
        "mouth": [100, 120, 40], "skin": "#f0d0c0"}  # fmt: skip
JOINTS = {"arm": {"at": [100, 100], "to": [180, 100], "width": 24},
          "hand": {"at": [150, 100], "to": [180, 100], "width": 24, "of": "arm"}}  # fmt: skip
BVH = """HIERARCHY
ROOT Hips
{
 OFFSET 0 0 0
 CHANNELS 3 Zrotation Xrotation Yrotation
 JOINT LeftArm
 {
  OFFSET 0 10 0
  CHANNELS 3 Zrotation Xrotation Yrotation
  End Site
  {
   OFFSET 10 0 0
  }
 }
}
MOTION
Frames: 2
Frame Time: 0.5
0 0 0 0 0 0
0 0 0 -90 0 0
"""


class NumbersTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)

    def fails(self, words, call, *args):
        with (
            contextlib.redirect_stderr(io.StringIO()) as err,
            self.assertRaises(SystemExit) as e,
        ):
            call(*args)
        self.assertIn(words, f"{e.exception} {err.getvalue()}")

    def test_a_track(self):
        tr = act.track("1:0 2:10 3:10", "x", -90, 90)
        self.assertEqual(
            [act.value(tr, s) for s in (0, 1, 1.5, 2, 2.5, 9)], [0, 0, 5, 10, 10, 10]
        )
        self.assertEqual(act.value(act.track(7, "x", 0, 9), 3), 7)
        self.assertEqual(
            act.value(act.track("0:0,10 2:20,30", "x", 0, 99, 2), 1), [10, 20]
        )
        for bad in (
            "5",
            "1:2 1:3",
            "2:0 1:0",
            "0:x",
            "0:200",
            "0:1,2",
            "",
            True,
            "nan:1",
            "0:nan",
        ):
            with self.subTest(bad):
                self.fails("x", act.track, bad, "x", -90, 90)

    def test_mistakes_in_joints_and_faces(self):
        ok = {"at": [0, 0], "to": [9, 0]}
        for words, j in (
            ("to missing", {"a": {"at": [0, 0]}}),
            ("same place", {"a": {"at": [1, 1], "to": [1, 1]}}),
            ("another joint", {"a": {**ok, "of": "b"}}),
            ("circle", {"a": {**ok, "of": "b"}, "b": {**ok, "of": "a"}}),
            ("three or more", {"a": {**ok, "area": [[0, 0], [1, 1]]}}),
            ("three or more", {"a": {**ok, "fill": "yes"}}),
            ("true or false", {"a": {**ok, "under": 1}}),
        ):
            with self.subTest(words):
                self.fails(words, act.read_joints, j, "joints")
        for words, f in (("where eyes or mouth", {}), ("one or two", {"eyes": [[1, 1, 1, 1]] * 3}),
                         ("[x, y, width]", {"mouth": [1, 2]})):  # fmt: skip
            with self.subTest(words):
                self.fails(words, act.read_face, f, "face")
        self.assertEqual(
            act.read_face(FACE, "f")["brows"][0][0], 70
        )  # the left one first

    def test_a_mood_comes_and_goes(self):
        moods = act.read_moods("0:calm 1:joy", "m")
        still, on = act.mood_at(moods, 0.9, 0.5, 1), act.mood_at(moods, 2, 0.5, 1)
        self.assertEqual(still, act.usual())
        self.assertEqual((on["smile"], on["brow_l"], on["brow_r"]), (1, 0.4, 0.4))
        self.assertEqual(act.mood_at(moods, 1.25, 0.5, 1)["smile"], 0.5)
        self.assertEqual(act.mood_at(moods, 2, 0.5, 0.5)["smile"], 0.5)
        smug = act.mood_at([[0, "smug"]], 0, 0, 1)
        self.assertNotEqual(smug["brow_l"], smug["brow_r"])
        for name, m in act.MOODS.items():
            for k, v in m.items():
                self.assertTrue(
                    act.limits(k)[0] <= v <= act.limits(k)[1], f"{name}.{k}"
                )

    def test_the_named_factor_wins_over_the_mood_the_capture_and_the_voice(self):
        cel = {"face": act.read_face(FACE, "f")}
        doing = act.read_acting(
            {"face": {"mood": "joy", "blush": 0, "brow_l": -1}}, "u", cel, self.dir
        )
        u = {"act": doing, "hold": 1}
        rows = [(0.0, {"smile": -1.0, "blush": 1.0})], False
        x = act.plan(u, {}, rows, {}, 24, 2, [(0.5, 0.1), (0, 0)], [0, 1])
        a, b = x[0]["face"], x[1]["face"]
        self.assertEqual(
            (a["smile"], a["blush"], a["mouth"], a["brow_l"], a["brow_r"]),
            (-1, 0, 0.5, -1, 0.4),
        )
        self.assertEqual((a["eyes_l"], b["eyes_l"], b["eyes_r"]), (0.8, 0, 0))
        doing["face"]["eyes_l"] = [[0, 1]]  # a wink: one eye does not blink along
        b = act.plan(u, {}, None, {}, 24, 2, None, [0, 1])[1]["face"]
        self.assertEqual((b["eyes_l"], b["eyes_r"]), (1, 0))

    def test_a_captured_face(self):
        x = act.from_arkit(
            {
                "eyeBlinkLeft": 1,
                "jawOpen": 0.5,
                "mouthSmileLeft": 0.5,
                "mouthSmileRight": 0.5,
            }
        )
        self.assertEqual(
            (x["eyes_r"], x["eyes_l"]), (0, 1)
        )  # their left is on the right of the picture
        self.assertGreater(x["mouth"], 0.5)
        self.assertGreater(x["smile"], 0.5)
        f = self.dir / "a_face.csv"
        f.write_text("time,jawOpen,eyeBlinkLeft\n0,0,0\n1,0.5,1\n")
        rows, ours = act.read_table(f)
        self.assertFalse(ours)
        self.assertAlmostEqual(act.in_table(rows, 0.5)["mouth"], 0.35)
        for text in (
            "time,foo\n0,1\n",
            "time,jawOpen\n0,x\n",
            "time,jawOpen\n1,0\n0,0\n",
            "",
        ):
            f.write_text(text)
            with self.subTest(text):
                self.fails("a_face.csv", act.read_table, f)

    def test_what_was_done_can_be_pushed_back(self):
        cel = {"face": act.read_face(FACE, "f"), "joints": act.read_joints(JOINTS, "j")}
        use = {"face": {"mood": "0:sad 0.1:smug"}, "bend": {"arm": "0:0 0.4:60"}}
        blink = [0, 0, 0.3, 1, 0.3, 0, 0, 0, 0, 0, 0, 0]
        u = {"act": act.read_acting(use, "u", cel, self.dir), "hold": 2}
        done = act.plan(u, JOINTS, None, {}, 24, 12, None, blink)
        act.write_plan(self.dir / "hero.csv", done, 24)
        # the shot as it was, and the table: nothing is done twice, and frame 3 is not skipped
        u["act"] = act.read_acting({**use, "acting": "hero.csv"}, "u", cel, self.dir)
        again = act.plan(u, JOINTS, act.read_table(self.dir / "hero.csv"), {}, 24, 12)
        for a, b in zip(done, again):
            for part in ("face", "bend"):
                for k in a[part]:
                    self.assertAlmostEqual(a[part][k], b[part][k], 1)
        self.assertEqual(again[3]["face"]["eyes_l"], 0)
        (self.dir / "hero.csv").write_text("time,eyes,eyes_r,bend arm\n0,0,1,33\n")
        x = act.plan(u, JOINTS, act.read_table(self.dir / "hero.csv"), {}, 24, 1)[0]
        self.assertEqual(
            (x["face"]["eyes_l"], x["face"]["eyes_r"], x["bend"]["arm"]), (0, 1, 33)
        )
        only = act.read_acting(
            {"acting": "hero.csv"}, "u", {"joints": cel["joints"]}, self.dir
        )
        x = act.plan(
            {"act": only, "hold": 1},
            JOINTS,
            act.read_table(self.dir / "hero.csv"),
            {},
            24,
            1,
        )[0]
        self.assertEqual(x, {"bend": {"arm": 33}})

    @unittest.skipUnless(PIX, "numpy, OpenCV or Pillow is not installed")
    def test_a_joint_follows_its_bone(self):
        (self.dir / "d.bvh").write_text(BVH)
        # drawn hanging down; the bone points along the picture, then (a quarter turn) down
        joints = act.read_joints(
            {"arm": {"at": [0, 0], "to": [0, 50], "bone": "LeftArm"}}, "j"
        )
        turns = act.bone_turns(self.dir / "d.bvh", joints, 0, 2, 2)["arm"]
        self.assertAlmostEqual(abs(turns[0] - turns[1]), 90, 3)
        self.assertAlmostEqual(math.sin(math.radians(turns[1])), 0, 3)
        joints["arm"]["bone"] = "Tail"
        self.fails(
            "no bone 'Tail'", act.bone_turns, self.dir / "d.bvh", joints, 0, 2, 2
        )


@unittest.skipUnless(PIX, "numpy, OpenCV or Pillow is not installed")
class DrawingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = pathlib.Path(tmp.name, "acme")
        self.out = pathlib.Path(tmp.name, "out")
        self.src.mkdir()
        self.out.mkdir()
        self.arm = np.zeros((200, 200, 4), np.float32)
        self.arm[60:140, 40:100] = (0, 0, 1, 1)  # a body
        self.arm[92:108, 100:180] = (1, 0, 0, 1)  # an arm held out
        self.face = np.zeros((200, 200, 4), np.float32)
        self.face[:] = (0xF0 / 255, 0xD0 / 255, 0xC0 / 255, 1)
        for x in (70, 130):
            self.face[62:78, x - 15 : x + 15] = (1, 1, 1, 1)
            self.face[64:77, x - 5 : x + 5] = (0.1, 0.1, 0.4, 1)
            self.face[43:47, x - 17 : x + 17] = (0.2, 0.1, 0.1, 1)
        self.face[119:121, 80:120] = (0.4, 0.1, 0.1, 1)
        for name, p in (("arm", self.arm), ("face", self.face)):
            Image.fromarray((p * 255).round().astype(np.uint8)).save(
                self.src / f"{name}.png"
            )

    def red(self, pic):
        return (pic[..., 0] > 0.5) & (pic[..., 2] < 0.3) & (pic[..., 3] > 0.5)

    def test_an_arm_goes_down_and_the_rest_stays(self):
        cut = act.Bender(self.arm, act.read_joints(JOINTS, "j"), 1.0)
        rest, pad = cut.draw({"arm": 0})
        self.assertLess(
            np.abs(rest[pad:-pad, pad:-pad] - self.arm).max(), 0.02
        )  # the cut does not show
        done, pad = cut.draw({"arm": 90})
        ys, xs = np.nonzero(self.red(done[pad:, pad:]))
        self.assertGreater(ys.max(), 170)
        self.assertLess(xs.max(), 125)
        self.assertAlmostEqual(
            self.red(done).sum(), self.red(self.arm).sum(), delta=260
        )
        blue = done[pad : pad + 200, pad : pad + 80]
        np.testing.assert_allclose(blue, self.arm[:, :80], atol=0.01)

    def test_another_face_is_cut_the_same_way(self):
        cut = act.Bender(self.arm, act.read_joints(JOINTS, "j"), 1.0)
        green = self.arm.copy()
        green[70:80, 50:60] = (0, 1, 0, 1)
        done, pad = cut.draw({"arm": 90}, green)
        self.assertEqual(done[pad + 75, pad + 55].tolist(), [0, 1, 0, 1])
        self.assertEqual(
            cut.draw({"arm": 90})[0][pad + 75, pad + 55].tolist(), [0, 0, 1, 1]
        )

    def test_a_hand_is_carried_by_its_arm(self):
        joints = act.read_joints(JOINTS, "j")
        cut = act.Bender(self.arm, joints, 1.0)
        done, pad = cut.draw({"arm": 90, "hand": -90})
        ys, xs = np.nonzero(self.red(done[pad:, pad:]))
        self.assertGreater(xs[ys > 130].max(), 120)  # down, then out again
        m = act.carried(joints, "hand", {"arm": 90, "hand": -90}, 1, (180, 100))
        np.testing.assert_allclose(m @ [180, 100, 1], [130, 150, 1], atol=1e-6)

    def test_what_is_fixed_to_a_soft_joint_stays_on_the_drawing(self):
        j = act.read_joints(
            {"arm": {"at": [100, 100], "to": [140, 100], "width": 40, "soft": 2}}, "j"
        )
        pic = self.arm.copy()
        pic[97:103, 147:153] = (0, 1, 0, 1)
        done, pad = act.Bender(pic, j, 1.0).draw({"arm": 60})
        ys, xs = np.nonzero((done[..., 1] > 0.6) & (done[..., 0] < 0.4))
        want = act.carried(j, "arm", {"arm": 60}, 1, (149.5, 99.5)) @ [149.5, 99.5, 1]
        self.assertLess(math.dist((xs.mean() - pad, ys.mean() - pad), want[:2]), 1.5)

    def test_what_an_arm_hid_is_painted_in(self):
        pic = np.zeros((200, 200, 4), np.float32)
        pic[40:180, 40:140] = (0, 0, 1, 1)
        pic[92:108, 80:180] = (1, 0, 0, 1)  # across the body
        j = {
            "arm": {
                "at": [90, 100],
                "to": [180, 100],
                "width": 20,
                "fill": [[40, 40], [140, 40], [140, 180], [40, 180]],
            }
        }
        for fill, there in ((True, True), (False, False)):
            if not fill:
                del j["arm"]["fill"]
            done, pad = act.Bender(pic, act.read_joints(j, "j"), 1.0).draw({"arm": 60})
            self.assertEqual(done[pad + 100, pad + 130, 3] > 0.9, there)
        self.assertFalse(there)

    def test_a_joint_where_nothing_is_drawn(self):
        j = act.read_joints({"arm": {"at": [10, 10], "to": [30, 10], "width": 8}}, "j")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            act.Bender(self.arm, j, 1.0)

    def drawn(self, **x):
        x = act.split_sides({k: v for k, v in x.items()})
        return act.draw_face(self.face, act.read_face(FACE, "f"), act.usual() | x, 1.0)

    def test_each_factor_changes_its_own_place(self):
        self.assertIs(self.drawn(), self.face)
        for name, value, rows in (
            ("mouth", 0.8, (90, 170)), ("smile", 1, (90, 150)), ("smile", -1, (90, 150)),
            ("eyes", 0, (40, 100)), ("eyes", 0.5, (40, 100)), ("look_x", 1, (50, 90)), ("look_y", -1, (50, 90)),
            ("brow", 1, (10, 70)), ("brow_tilt", 1, (10, 70)), ("tears", 1, (70, 140)), ("blush", 1, (60, 130)),
            ("sweat", 1, (40, 90)),
        ):  # fmt: skip
            with self.subTest(name, value=value):
                moved = np.abs(self.drawn(**{name: value}) - self.face).max(-1)
                ys = np.nonzero((moved > 0.05).any(1))[0]
                self.assertTrue(len(ys))
                self.assertTrue(
                    rows[0] <= ys.min() and ys.max() <= rows[1], (ys.min(), ys.max())
                )

    def test_one_eye_shuts(self):
        done = self.drawn(eyes_l=0)
        np.testing.assert_allclose(
            done[55:90, 112:148], self.face[55:90, 112:148], atol=0.01
        )
        dark = (done[60:80, 55:85, 0] < 0.2) & (done[60:80, 55:85, 2] > 0.3)
        self.assertFalse(dark.any())  # no iris left to see

    def test_a_face_and_a_body_in_a_shot(self):
        (self.src / "anime.yaml").write_text("""
size: 320x180
cels:
  face: {file: face.png, height: 100, face: {eyes: [[70, 70, 30, 16], [130, 70, 30, 16]], mouth: [100, 120, 40]}}
  body: {file: arm.png, height: 100, joints: {arm: {at: [100, 100], to: [180, 100], width: 24}}}
  dot: {shape: mouth, width: 10}
shots:
  c01:
    seconds: 0.5
    use:
      body: {at: [80, 90], bend: {arm: "0:0 0.4:90"}}
      dot: {with: body, joint: arm, at: [118, 90]}
      face: {at: [240, 90], face: {mood: "0:calm 0.1:joy"}, blink: true, keys: {opacity: "0:1 0.4:0.5"}}
""")
        with contextlib.redirect_stdout(io.StringIO()):
            pa.anime(self.src, self.out)
        self.assertTrue((self.out / "cels/face/moods.jpg").is_file())
        with open(self.out / "acting/c01/body.csv") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(
            (rows[0]["bend arm"], rows[-1]["bend arm"], len(rows)), ("0.0", "90.0", 12)
        )
        spec = pa.read_anime((self.src / "anime.yaml").read_text(), self.src)
        pa.hear(spec, self.src, self.out)
        shot = pa.Shot(spec["shots"]["c01"], spec, self.out, 12)
        ends = [np.nonzero(shot.layer("dot", f)["dot"][..., 3] > 0.3) for f in (0, 11)]
        first, last = ([float(v.mean()) for v in e] for e in ends)
        self.assertAlmostEqual(
            first[1] - last[1], 38, delta=3
        )  # it went round with the arm
        self.assertAlmostEqual(last[0] - first[0], 38, delta=3)

    def test_talk_with_drawings_goes_on_while_the_joints_bend(self):
        spec = pa.read_anime(
            """
size: 320x180
cels: {body: {files: [arm.png, face.png], joints: {arm: {at: [100, 100], to: [180, 100], width: 24}}}}
effects: {rain: {kind: rain}}
shots:
  c01:
    seconds: 4
    camera: {at: [160, 90], to: [200, 90]}
    use: {body: {bend: {arm: 9}, blink: true, wave: 5}, rain: {keys: {opacity: "0:1 1:0"}}}
""",
            self.src,
        )
        spec = pa.hear(spec, self.src, self.out) or spec
        u = dict(spec["shots"]["c01"]["use"])["body"]
        self.assertEqual(
            {pa.drawing(u["sheet"], f) for f in range(96)}, {0, 1, 2}
        )  # shown while it blinks
        self.assertNotIn("face", u["plan"][0])
        for name, c in spec["cels"].items():
            pa.make_cel(name, c, self.src, self.out)
        shot = pa.Shot(spec["shots"]["c01"], spec, self.out, 96)
        np.testing.assert_allclose(shot.layer("rain", 3)["rain"], shot.parts["rain"].draw(3)
                                   * pa.between(dict(shot.shot["use"])["rain"], "opacity", 0, 3 / 24), atol=0.01)  # fmt: skip

    def test_the_wind_moves_a_bent_arm_whole(self):
        cut = act.Bender(self.arm, act.read_joints(JOINTS, "j"), 1.0)
        done, pad = cut.draw({"arm": 90})
        u = {"wave": 30, "wave_from": "top"}
        blown = pa.waved(done, u, 0.4, 1, pad)
        self.assertAlmostEqual(self.red(blown).sum(), self.red(done).sum(), delta=90)
        # the body is blown as the same rows of the drawing are
        plain = pa.waved(self.arm, u, 0.4, 1)[65:88]
        np.testing.assert_allclose(
            blown[pad + 65 : pad + 88, pad:-pad][:, :80], plain[:, :80], atol=0.02
        )

    def test_mistakes_in_a_shot_are_named(self):
        for use, words in (
            ("{bend: {leg: 3}}", "no joint 'leg'"),
            ("{face: {mood: joy}}", "does not say where its face is"),
            ("{motion: a.bvh}", "which bone"),
            ("{keys: {turn: 3}, turn_to: 5}", "or keys, not both"),
            ("{keys: {blur: 3}}", "blur"),
            ("{joint: arm}", "give with too"),
        ):
            text = ("cels: {body: {file: arm.png, joints: {arm: {at: [100, 100], to: [180, 100]}}}}\n"
                    f"shots: {{c01: {{use: {{body: {use}}}}}}}\n")  # fmt: skip
            with self.subTest(use), contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as e:
                    pa.read_anime(text, self.src)
                self.assertIn(words, f"{e.exception} {err.getvalue()}")


if __name__ == "__main__":
    unittest.main()
