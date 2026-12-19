"""Tests for prod_webtoon.py: python3 -m unittest prod_webtoon_test

Reading the script and placing the bubbles need only the standard library."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_webtoon as w  # noqa: E402

PICTURES = {"01.png", "02.jpg"}
SCRIPT = """# ตอนที่ 1 · วันแรก
01.png
box: เช้าวันจันทร์
say tl: มีใครอยู่ไหม
think: แปลกจัง
---
02.jpg
sfx: ปัง!
shout b: ว้าว!
"""


class ScriptTest(unittest.TestCase):
    def test_panels_and_their_lines(self):
        title, panels = w.parse(SCRIPT, PICTURES)
        self.assertEqual(title, "ตอนที่ 1 · วันแรก")
        self.assertEqual([p["file"] for p in panels], ["01.png", "02.jpg"])
        self.assertEqual([p["scene"] for p in panels], [False, True])
        first = panels[0]["lines"]
        self.assertEqual(
            [(x["kind"], x["at"]) for x in first],
            [("box", "tl"), ("say", "tl"), ("think", "t")],
        )
        self.assertEqual(
            panels[1]["lines"][0], {"kind": "sfx", "at": "c", "text": "ปัง!"}
        )

    def test_bad_lines_stop(self):
        for bad in (
            "say: before a panel",
            "01.png\nyell: hi",
            "01.png\nsay zz: hi",
            "01.png\n03.png",
        ):
            with self.assertRaises(SystemExit, msg=bad):
                w.parse(bad, PICTURES)

    def test_a_script_names_a_picture(self):
        self.assertTrue(w.is_script(SCRIPT, PICTURES))
        self.assertFalse(w.is_script("notes about the shoot", PICTURES))


class PlaceTest(unittest.TestCase):
    def test_a_bubble_moves_clear_of_one_before(self):
        placed = [(10, 10, 300, 110)]
        _x0, y0, _x1, y1 = w.clear_of((20, 40, 280, 140), placed, 1000)
        self.assertGreaterEqual(y0, 110)
        self.assertEqual(y1 - y0, 100)

    def test_no_room_below_goes_above(self):
        placed = [(10, 850, 300, 980)]
        _x0, _y0, _x1, y1 = w.clear_of((20, 860, 280, 960), placed, 1000)
        self.assertLessEqual(y1, 850)

    def test_three_at_the_bottom_never_cover_each_other(self):
        placed = []
        for _ in range(3):
            rect = w.clear_of((100, 800, 400, 900), placed, 1000)
            for r in placed:
                self.assertFalse(rect[1] < r[3] and r[1] < rect[3], (rect, placed))
            placed.append(rect)

    def test_a_short_panel_puts_them_side_by_side(self):
        placed = [w.clear_of((600, 300, 1000, 600), [], 900, 1600)]
        second = w.clear_of((600, 300, 1000, 600), placed, 900, 1600)
        first = placed[0]
        self.assertTrue(second[0] >= first[2] or second[2] <= first[0], (first, second))

    def test_a_tail_points_where_asked(self):
        tip = w.tail_points(100, 100, 50, 30, 100, 300, 8)[2]
        self.assertAlmostEqual(tip[0], 100)
        self.assertGreater(tip[1], 130)


if __name__ == "__main__":
    unittest.main()
