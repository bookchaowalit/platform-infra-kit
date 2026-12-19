"""Tests for prod_infographic.py: python3 -m unittest prod_infographic_test

Reading the outline needs only the standard library."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_infographic as ig  # noqa: E402

OUTLINE = """# 5 เรื่องที่ควรรู้
## ร้านลมเย็น
stat 80% | ลูกค้ากลับมา
stat 2 แก้ว | ต่อวัน
step ตื่นนอน | ดื่มน้ำ
step สาย ๆ
bar ยอดขาย | ม.ค. 1,200 | ก.พ. 1500.5
check ไม่ดื่มหลังบ่าย 3
check ดื่มน้ำตาม
text ข้อความหนึ่งย่อหน้า
source: ข้อมูลสมมติ
"""


class OutlineTest(unittest.TestCase):
    def test_blocks_in_order_and_grouped(self):
        title, sub, blocks, source = ig.parse(OUTLINE)
        self.assertEqual((title, sub, source), ("5 เรื่องที่ควรรู้", "ร้านลมเย็น", "ข้อมูลสมมติ"))
        self.assertEqual(
            [b["kind"] for b in blocks], ["stat", "step", "bar", "check", "text"]
        )
        self.assertEqual(len(blocks[0]["items"]), 2)  # the stats sit side by side
        self.assertEqual(blocks[1]["items"][1], {"head": "สาย ๆ", "body": ""})
        self.assertEqual(
            blocks[2]["items"][0]["pairs"],
            [("ม.ค.", 1200.0, "1,200"), ("ก.พ.", 1500.5, "1500.5")],
        )

    def test_bad_outlines_stop(self):
        for bad in (
            "stat 1 | a",  # no title
            "# t",  # nothing under it
            "# t\nchart a | b 1",  # an unknown kind
            "# t\nstat 80%",  # a stat without its label
            "# t\nbar sales | jan lots",  # a bar without a number
            "# t\nbar sales | jan -10",  # a negative bar
            "# t\nstat 1 | a\nstat 2 | b\nstat 3 | c\nstat 4 | d",  # four side by side
        ):
            with self.assertRaises(SystemExit, msg=bad):
                ig.parse(bad)

    def test_only_files_that_start_with_a_title(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "facts.txt").write_text("\n# Coffee\nstat 1 | a\n", encoding="utf-8")
            (d / "order.txt").write_text("b.mp4\na.mp4\n", encoding="utf-8")
            (d / "mograph.txt").write_text("# no\n", encoding="utf-8")
            self.assertEqual(
                [p.name for p in sorted(d.glob("*.txt")) if ig.is_outline(p)],
                ["facts.txt"],
            )

    def test_numbers_with_commas(self):
        self.assertEqual(ig.number("1,234.5"), 1234.5)
        self.assertIsNone(ig.number("lots"))


if __name__ == "__main__":
    unittest.main()
