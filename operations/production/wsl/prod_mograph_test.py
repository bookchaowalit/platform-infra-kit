"""Tests for prod_mograph.py: python3 -m unittest prod_mograph_test

The script, the counting and the easing need only the standard library."""

import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_mograph as m  # noqa: E402


class ScriptTest(unittest.TestCase):
    def test_lines(self):
        scenes = m.parse(
            "# an ad\n"
            "3    title  ลดราคาใหญ่ | ทุกชิ้น\n"
            "words สด ใหม่ ทุกวัน\n"
            "2.5 price 390.- | 590.- @bottom\n"
            "logo\n"
        )
        self.assertEqual(
            [s["kind"] for s in scenes], ["title", "words", "price", "logo"]
        )
        self.assertEqual(scenes[0]["parts"], ["ลดราคาใหญ่", "ทุกชิ้น"])
        self.assertEqual(scenes[0]["length"], 3.0)
        self.assertEqual(scenes[1]["length"], 2.25)  # 0.9 + 0.45 a word
        self.assertEqual(scenes[2]["at"], "bottom")
        self.assertEqual(scenes[3]["parts"], [])
        self.assertEqual(scenes[3]["length"], m.LENGTH["logo"])

    def test_bad_lines_stop(self):
        for bad in ("3 wobble hi", "3 title", "99 title too long"):
            with self.assertRaises(SystemExit, msg=bad):
                m.parse(bad)

    def test_scenes_from_settings(self):
        env = {"TITLE": "Sale|ทุกชิ้น", "PRICE": "390|590", "CTA": "สั่งเลย"}
        with mock.patch.dict(os.environ, env, clear=False):
            scenes = m.from_env(have_logo=True)
            self.assertEqual(
                [s["kind"] for s in scenes], ["title", "price", "cta", "logo"]
            )
            self.assertEqual(
                [s["kind"] for s in m.from_env(have_logo=False)],
                ["title", "price", "cta"],
            )
        with mock.patch.dict(os.environ, {"TITLE": "", "PRICE": "", "CTA": ""}):
            self.assertEqual(
                m.from_env(have_logo=True), []
            )  # a logo alone is not an ad


class PlaceTest(unittest.TestCase):
    def test_centre_by_place(self):
        look = mock.Mock(H=1000)
        self.assertEqual(m.centre_y({"at": "top"}, look), 270)
        self.assertEqual(m.centre_y({"at": ""}, look), 500)
        self.assertEqual(m.centre_y({"at": "bottom"}, look), 700)


class CountTest(unittest.TestCase):
    def test_counting_keeps_the_shape(self):
        self.assertEqual(m.show_count(m.count_parts("50%"), 1), "50%")
        self.assertEqual(m.show_count(m.count_parts("1,200+"), 0.5), "600+")
        self.assertEqual(m.show_count(m.count_parts("1,200+"), 1), "1,200+")
        self.assertEqual(m.show_count(m.count_parts("฿99.50"), 1), "฿99.50")
        self.assertIsNone(m.count_parts("ฟรี"))

    def test_easing_ends(self):
        for f in (m.out_cubic, m.in_cubic, m.in_out):
            self.assertEqual(f(0), 0)
            self.assertAlmostEqual(f(1), 1)
        self.assertAlmostEqual(m.spring(3), 1, places=3)
        self.assertGreater(
            max(m.spring(t / 100) for t in range(100)), 1
        )  # it overshoots

    def test_ink_on_a_colour(self):
        self.assertEqual(m.ink_on((255, 200, 61)), (20, 20, 22))
        self.assertEqual(m.ink_on((40, 40, 120)), (255, 255, 255))


if __name__ == "__main__":
    unittest.main()
