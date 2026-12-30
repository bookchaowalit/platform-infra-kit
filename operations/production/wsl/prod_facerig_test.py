"""The numbers behind prod ai facerig and prod ai sculpt; no Blender is needed."""

import pathlib
import tempfile
import unittest

import numpy as np
import prod_facerig as rig
import prod_facerig_shapes as fs
import prod_sculpt as sculpt
import prod_sculpt_grain as grains

FACE = {"eyes": [[0.3, 0.7, 0.42, 0.62], [0.58, 0.7, 0.7, 0.62]], "mouth": [[0.4, 0.4], [0.5, 0.39], [0.6, 0.4]], "chin": [0.5, 0.25]}  # v goes up  # fmt: skip


class Shapes(unittest.TestCase):
    def setUp(self):
        self.face = fs.by_hand(FACE)
        u, v = np.meshgrid(np.linspace(0.2, 0.8, 61), np.linspace(0.2, 0.85, 66))
        self.p = np.column_stack([u.ravel(), v.ravel()])
        self.side = np.where(self.p[:, 1] < 0.4, -1, 1)
        self.made = fs.shapes(self.face, self.p, self.side)

    def test_the_names_are_those_of_arkit(self):
        self.assertGreaterEqual(len(self.made), 38)
        for n in ("jawOpen", "eyeBlinkLeft", "eyeBlinkRight", "mouthSmileLeft", "browInnerUp"):  # fmt: skip
            self.assertIn(n, self.made)
        for n in {k for m in fs.MOUTHS.values() for k in m}:
            self.assertIn(n, self.made, "a mouth of speech")

    def test_the_jaw_takes_the_lower_lip_and_not_the_upper(self):
        k = fs.jaw(self.face, self.p, self.side)
        self.assertEqual(k[self.side > 0].max(), 0)
        self.assertGreater(k[self.side < 0].max(), 0.9)

    def test_a_blink_stays_with_its_eye(self):
        move = np.linalg.norm(np.asarray(self.made["eyeBlinkLeft"]), axis=1)
        self.assertGreater(move.max(), 0)
        self.assertLess(move[self.p[:, 0] < 0.45].max(), 1e-6)

    def test_speech_opens_the_mouth_and_closes_it_again(self):
        rows = fs.spoken([(1, 6), (2, 8), (1, 10)], 24, 24)
        opened = [r["jawOpen"] for r in rows]
        self.assertEqual(len(rows), 24)
        self.assertGreater(max(opened), 0.3)
        self.assertLess(opened[-1], 0.05)
        self.assertTrue(all(0 <= x <= 1 for r in rows for x in r.values()))

    def test_the_reel_ends_at_rest(self):
        self.assertLess(max(fs.reel(24)[-1].values(), default=0), 0.01)


class Files(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp, "face.yaml")
            f.write_text(text, encoding="utf-8")
            return rig.read_hand(f)

    def test_places_by_hand(self):
        good = "eyes: [[0.3, 0.3, 0.4, 0.4], [0.6, 0.3, 0.7, 0.4]]\nmouth: [[0.4, 0.6], [0.6, 0.6]]\nchin: [0.5, 0.75]\n"  # fmt: skip
        self.assertEqual(self.read(good)["chin"], [0.5, 0.75])
        for a, b in (("0.75", "0.5"), ("[0.6, 0.6]]", "[0.4, 0.6]]"), ("[0.3, 0.3, 0.4, 0.4], ", ""), ("chin", "chins")):  # fmt: skip
            with self.assertRaises(SystemExit, msg=b):
                self.read(good.replace(a, b))

    def test_a_plan_to_sculpt(self):
        plan = sculpt.read_plan("surface: {kind: bark, amount: 0.4}\nstrokes:\n  - {do: dent, at: [0.5, 0.5]}\n  - {do: ridge, along: [[0.1, 0.1], [0.2, 0.3]], mirror: true}\n")  # fmt: skip
        self.assertEqual(plan["surface"][0]["kind"], "bark")
        self.assertEqual(len(plan["strokes"][1]["path"]), 2)
        for bad in ("surface: {kind: lava}", "strokes: [{do: dent}]", "strokes: [{do: dent, at: [2, 0]}]", "strokes: [{do: dent, at: [0, 0], mirror: 1}]", "x: 1"):  # fmt: skip
            with self.assertRaises(SystemExit, msg=bad):
                sculpt.read_plan(bad)

    def test_every_grain_is_there_and_not_flat(self):
        p = np.random.default_rng(1).random((4000, 3))
        n = np.tile([0.0, 0.0, 1.0], (4000, 1))
        for kind in sculpt.KINDS:
            g = grains.grain(kind, p, n)
            self.assertEqual(g.shape, (4000,), kind)
            self.assertGreater(g.std(), 0.02, kind)
            self.assertLess(np.abs(g).max(), 2.5, kind)


if __name__ == "__main__":
    unittest.main()
