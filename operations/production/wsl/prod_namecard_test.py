"""Tests for prod_namecard.py: python3 -m unittest prod_namecard_test

Reading namecard.txt and the sizes need only the standard library."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_namecard as nc  # noqa: E402


class ParseTest(unittest.TestCase):
    def test_people_and_shared_front(self):
        people = nc.parse(
            "company: ร้านลมเย็น\ntagline: กาแฟคั่วเอง\nname: สมชาย\nphone: 081\n---\nname: สมหญิง\nline: @lomyen\n---\n"
        )
        self.assertEqual(len(people), 2)
        self.assertEqual(
            people[1]["company"], "ร้านลมเย็น"
        )  # carried from the first card
        self.assertEqual(people[1]["tagline"], "กาแฟคั่วเอง")
        self.assertEqual(people[1]["line"], "@lomyen")
        self.assertNotIn("phone", people[1])

    def test_bad_cards_stop(self):
        for bad in ("name: a\nfax: 02", "role: boss", "name a", ""):
            with self.assertRaises(SystemExit, msg=bad):
                nc.parse(bad)


class SizeTest(unittest.TestCase):
    def test_a_thai_card_with_bleed_at_300_dpi(self):
        w, h = nc.CARD_MM["card"]
        self.assertEqual(
            (nc.mm(w + 2 * nc.BLEED_MM), nc.mm(h + 2 * nc.BLEED_MM)), (1134, 720)
        )
        self.assertEqual(nc.pt(12), 50)

    def test_ink_on_colours(self):
        self.assertEqual(nc.ink_on((31, 78, 121)), (255, 255, 255))
        self.assertEqual(nc.ink_on((250, 230, 120)), (24, 24, 26))


if __name__ == "__main__":
    unittest.main()
