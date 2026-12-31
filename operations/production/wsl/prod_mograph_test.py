"""Tests for prod_mograph.py: python3 -m unittest prod_mograph_test

The script, the counting and the easing need only the standard library."""

import os
import pathlib
import sys
import unittest
from itertools import pairwise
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


def flat(text):
    """A made-up font: every letter half a size wide, 0.8 up and 0.2 down."""
    return 0.5 * len(text), -0.8, 0.2


class ColourTest(unittest.TestCase):
    ACCENTS = ((255, 200, 61), (31, 69, 168), (243, 198, 211), (127, 162, 255),
               (228, 0, 43), (0, 160, 90), (128, 128, 128), (255, 255, 255), (0, 0, 0))  # fmt: skip

    def test_contrast(self):
        self.assertAlmostEqual(m.contrast((0, 0, 0), (255, 255, 255)), 21)
        self.assertAlmostEqual(m.contrast((9, 9, 9), (9, 9, 9)), 1)

    def test_every_field_takes_a_readable_ink(self):
        for accent in self.ACCENTS:
            pal = m.palette(accent)
            for field in ("accent", "dark", "light"):
                ink = m.ink_on(pal[field], pal["dark"], pal["light"])
                self.assertGreaterEqual(m.contrast(ink, pal[field]), m.READABLE, (accent, field))  # fmt: skip

    def test_accent_text_is_readable_or_left_out(self):
        for accent in self.ACCENTS:
            for ground in ((20, 20, 22), (250, 248, 240), accent):
                c = m.stand_out(accent, [ground])
                if c:
                    self.assertGreaterEqual(m.contrast(c, ground), m.READABLE)

    def test_gradient_keeps_one_ink_readable(self):
        for accent in self.ACCENTS:
            stops, pal = m.gradient_stops(accent), m.palette(accent)
            ink = m.ink_on(stops, pal["dark"], pal["light"])
            self.assertGreaterEqual(m.worst(ink, stops), m.READABLE, accent)

    def test_a_logo_never_stands_on_the_field_it_cannot_be_seen_on(self):
        for accent in self.ACCENTS:
            for light in (True, False):
                hidden = "light" if light else "dark"
                for before in ("title", "words", "number", "price", "lower", "cta"):
                    scenes = [
                        {"kind": before, "parts": ["390"]},
                        {"kind": "logo", "parts": []},
                    ]
                    got = m.plan(scenes, m.palette(accent), logo_light=light)[-1][0]
                    self.assertNotEqual(got, hidden, (accent, light, before))

    def test_the_field_changes_with_every_scene(self):
        kinds = ["title", "title", "words", "number", "number", "price", "lower", "cta", "logo"]  # fmt: skip
        scenes = [{"kind": k, "parts": ["390", "590"]} for k in kinds]
        for accent in self.ACCENTS[:6]:
            for logo in (None, True, False):
                fields = m.plan(scenes, m.palette(accent), logo)
                for (_a, end), (start, _b) in pairwise(fields):
                    self.assertNotEqual(end, start)


class TypeTest(unittest.TestCase):
    def test_lines_fill_the_box_and_stay_in_it(self):
        units = [("กล้วย", False), ("น้ำว้า", False), ("อบกรอบ", False), ("จาก", False), ("สวน", False)]  # fmt: skip
        rows = m.set_lines(units, flat, 900, 1200)
        self.assertEqual("".join(t for t, _s in rows), "กล้วยน้ำว้าอบกรอบจากสวน")
        wide = max(s * flat(t)[0] for t, s in rows)
        self.assertLessEqual(wide, 900.01)
        self.assertGreater(wide, 0.8 * 900)
        rows = m.set_lines(units, flat, 900, 150)  # a low box: smaller, not over it
        _bases, high = m.stack([(s, *flat(t)[1:]) for t, s in rows])
        self.assertLessEqual(high, 150.5)

    def test_breaks_come_at_the_writers_spaces(self):
        units = [("ไม่", False), ("ใส่", False), ("น้ำตาล", False), ("ไม่", True), ("ทอด", False)]  # fmt: skip
        rows = m.set_lines(units, flat, 400, 900, most=2)
        self.assertEqual([t for t, _s in rows], ["ไม่ใส่น้ำตาล", "ไม่ทอด"])
        self.assertGreater(m.break_cost("จาก", "สวน", False), m.break_cost("กรอบ", "จาก", False))  # fmt: skip

    def test_marks_and_tails_never_touch(self):
        rows = [(100, -1.3, 0.35), (100, -1.3, 0.35), (60, -1.3, 0.35)]
        bases, high = m.stack(rows)
        for i in range(1, 3):
            foot = bases[i - 1] + rows[i - 1][2] * rows[i - 1][0]
            head = bases[i] + rows[i][1] * rows[i][0]
            self.assertGreater(head, foot)
        self.assertAlmostEqual(high, bases[-1] + 0.35 * 60)

    def test_safe_box(self):
        left, top, right, bottom = m.safe_box(1080, 1920)
        self.assertGreater(top, 0.1 * 1920)  # clear of the app's own buttons
        self.assertLess(bottom, 0.85 * 1920)
        self.assertGreater(right - left, 0.8 * 1080)

    def test_a_count_keeps_the_layout_it_ends_with(self):
        class One:  # one line of text as large as its size says
            w, h, base, img = 10, 10, 8, None

        look, sizes = m.Look.__new__(m.Look), []
        look.draw_line = lambda t, size, _fill: sizes.append((t, size)) or One()
        with (
            mock.patch.dict(sys.modules, {"PIL": mock.MagicMock()}),
            mock.patch.object(m, "Sprite"),
        ):
            look.figure("มากกว่า 57", 100, (0, 0, 0), like="มากกว่า 1,200")
            self.assertEqual([t for t, _s in sizes], ["57", "มากกว่า"])
            self.assertLess(sizes[1][1], 100)
            sizes.clear()
            look.figure("มากกว่า 57", 100, (0, 0, 0))
        self.assertEqual(sizes, [("มากกว่า 57", 100)])

    def test_monogram(self):
        self.assertEqual(m.monogram("คุณเอมอร ใจดี"), "อ")
        self.assertEqual(m.monogram("Dr. Somchai"), "S")
        self.assertEqual(m.monogram("Mrs Ellen"), "E")
        self.assertEqual(m.monogram("Drew"), "D")
        self.assertEqual(m.monogram("Mrinal"), "M")
        self.assertEqual(m.monogram("99"), "")


class CalmTest(unittest.TestCase):
    def test_the_calm_part_of_a_picture(self):
        busy = [255 * (x % 2) for x in range(20)]
        flat_row = [128] * 20
        low = [flat_row] * 40 + [busy] * 60
        self.assertEqual(m.calm_place([low]), "top")
        self.assertEqual(m.calm_place([low[::-1]]), "bottom")


if __name__ == "__main__":
    unittest.main()
