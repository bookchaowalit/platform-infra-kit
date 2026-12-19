"""Tests for prod_menu.py: python3 -m unittest prod_menu_test

Reading menu.txt and splitting sections into columns need only the standard library."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_menu as mn  # noqa: E402

MENU = """# ร้านบ้านสวน
## เปิดทุกวัน
section ของทานเล่น
- ปีกไก่ทอด | 89 | กรอบ ★
- เฟรนช์ฟรายส์ | 59
section เครื่องดื่ม
- ชาไทย | 45-55
note: ราคารวม VAT
note: สั่งกลับบ้านได้
"""


class ParseTest(unittest.TestCase):
    def test_sections_dishes_and_notes(self):
        title, sub, sections, notes = mn.parse(MENU)
        self.assertEqual((title, sub), ("ร้านบ้านสวน", "เปิดทุกวัน"))
        self.assertEqual([s["name"] for s in sections], ["ของทานเล่น", "เครื่องดื่ม"])
        self.assertEqual(
            sections[0]["items"][0],
            {"name": "ปีกไก่ทอด", "price": "89", "desc": "กรอบ", "star": True},
        )
        self.assertEqual(sections[0]["items"][1]["price"], "59")
        self.assertEqual(sections[1]["items"][0]["price"], "45-55")
        self.assertEqual(notes, ["ราคารวม VAT", "สั่งกลับบ้านได้"])

    def test_dishes_before_any_section(self):
        _t, _s, sections, _n = mn.parse("# ร้าน\n- ข้าว | 40\n")
        self.assertEqual(sections[0]["name"], "")

    def test_bad_menus_stop(self):
        for bad in (
            "- ข้าว | 40",
            "# ร้าน",
            "# ร้าน\nsection ว่าง\n- ข้าว | 1\nsection เปล่า",
            "# ร้าน\nข้าว 40",
        ):
            with self.assertRaises(SystemExit, msg=bad):
                mn.parse(bad)


class BalanceTest(unittest.TestCase):
    def test_two_columns_of_about_equal_height(self):
        cols = mn.balance([300, 300, 300, 300], 2, 1000)
        self.assertEqual(cols, [[0, 1], [2, 3]])

    def test_every_column_used_when_there_are_enough_sections(self):
        cols = mn.balance([100, 500, 200], 2, 1000)
        self.assertEqual(len(cols), 2)
        self.assertTrue(all(cols))

    def test_too_tall_does_not_fit(self):
        self.assertIsNone(mn.balance([600, 600, 600], 2, 1000))
        self.assertEqual(mn.balance([400], 2, 1000), [[0]])


if __name__ == "__main__":
    unittest.main()
