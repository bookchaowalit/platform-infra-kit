"""Tests for prod_keyframe.py and prod_puppet.py: python3 -m unittest prod_anim_test"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_keyframe as kf  # noqa: E402
import prod_puppet as pp  # noqa: E402

SCRIPT = """size 1000x500 fps 25 length 2 bg #101010
layer logo = logo.png
layer t1 = text "สวัสดี ครับ" size=80 color=#ffffff bold
0   logo x=50% y=40% scale=0 opacity=0
1   logo scale=1 opacity=1 ease=out
0.5 t1 y=80%
1.5 t1 y=60% ease=linear
"""


class ParseTest(unittest.TestCase):
    def test_script(self):
        doc = kf.parse(SCRIPT)
        self.assertEqual(
            (doc["size"], doc["fps"], doc["length"]), ((1000, 500), 25, 2.0)
        )
        self.assertEqual(doc["layers"]["t1"]["text"], "สวัสดี ครับ")
        self.assertEqual(doc["order"], ["logo", "t1"])

    def test_values_hold_and_ease(self):
        tr = kf.tracks(kf.parse(SCRIPT))
        self.assertEqual(kf.value_at(tr["logo"]["x"], 0.5), 500)  # 50% of 1000, held
        self.assertEqual(kf.value_at(tr["logo"]["scale"], 2.0), 1.0)
        self.assertAlmostEqual(kf.value_at(tr["t1"]["y"], 1.0), 350)  # half way, linear
        self.assertGreater(
            kf.value_at(tr["logo"]["scale"], 0.5), 0.5
        )  # ease out is ahead

    def test_mistakes(self):
        for bad in (
            "layer a = x.png\n0 b x=1",
            "layer a = x.png\n0 a size=3",
            "layer a = x.png\n0 a ease=wobble",
            "size 10x10",
            'layer a = text "open',
            "layer a = x.png\nlayer a = y.png",
            "",
        ):
            with self.assertRaises(ValueError):
                kf.parse(bad)

    def test_eases_end_where_they_should(self):
        for e in kf.EASES:
            self.assertAlmostEqual(kf.ease(e, 0), 0, places=6)
            self.assertAlmostEqual(kf.ease(e, 1), 1, places=6)
        self.assertGreater(
            max(kf.ease("back", p / 100) for p in range(100)), 1.0
        )  # overshoots

    def test_logo_scripts_parse(self):
        for st in kf.STYLES:
            doc = kf.parse(
                kf.logo_script(
                    st, 1920, 1080, "logo.png", "สโลแกน", "#000000", 1.5, True
                )
            )
            self.assertIn("logo", doc["layers"])

    def test_explainer(self):
        s = kf.parse_explainer("4 | ปัญหา | a.png | หนึ่ง | สอง\nทางออก\n")
        self.assertEqual(s[0], (4.0, "ปัญหา", "a.png", ["หนึ่ง", "สอง"]))
        self.assertEqual(s[1], (None, "ทางออก", "", []))
        with self.assertRaises(ValueError):
            kf.parse_explainer("90 | too long")


class PuppetTest(unittest.TestCase):
    def test_rig(self):
        rig = pp.parse_rig("head pivot=540,700 parent=body\n", {"head", "body"})
        self.assertEqual(rig["head"], {"pivot": (540.0, 700.0), "parent": "body"})
        for bad in ("hat pivot=1,2", "head pivot=1", "head parent=hat", "head size=2"):
            with self.assertRaises(ValueError):
                pp.parse_rig(bad, {"head", "body"})

    def test_pivots(self):
        body = (400, 600, 700, 1400)
        self.assertEqual(pp.guess_pivot("body", body, None), (550, 1400))
        x, _y = pp.guess_pivot("arm_r", (700, 650, 900, 900), body)
        self.assertEqual(x, 700)  # the shoulder end, toward the body

    def test_matrix_keeps_the_pivot(self):
        m = pp.matrix(100, 50, 0, 0, 37, 1.2, 0.8)
        x = m[0][0] * 100 + m[0][1] * 50 + m[0][2]
        y = m[1][0] * 100 + m[1][1] * 50 + m[1][2]
        self.assertAlmostEqual(x, 100)
        self.assertAlmostEqual(y, 50)
        inv = pp.inverse(m)
        self.assertAlmostEqual(inv[0] * x + inv[1] * y + inv[2], 100)


if __name__ == "__main__":
    unittest.main()
