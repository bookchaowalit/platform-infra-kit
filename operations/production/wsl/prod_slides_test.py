"""Tests for prod_slides.py: python3 -m unittest prod_slides_test

Reading the outline needs only the standard library."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_slides as s  # noqa: E402

OUTLINE = """# แผนการตลาด
## มกราคม 2027
Note: ทักทาย

---
## สิ่งที่เราจะทำ
- ทำคอนเทนต์
* ยิงโฆษณา
1. วัดผล

---
## สินค้าหลัก
- ขายดี
![](serum.png)

---
## 1,200+
ลูกค้า

---
> ดีมาก
คุณเอ

---
## ภาพงาน
![](event.jpg)

---
## ขอบคุณ

---
"""


class OutlineTest(unittest.TestCase):
    def test_kinds_by_what_a_slide_holds(self):
        slides = s.parse(OUTLINE)
        self.assertEqual(
            [x["kind"] for x in slides],
            ["cover", "bullets", "split", "stat", "quote", "picture", "section"],
        )
        self.assertEqual(slides[0]["title"], "แผนการตลาด")
        self.assertEqual(slides[0]["sub"], "มกราคม 2027")
        self.assertEqual(slides[0]["notes"], "ทักทาย")
        self.assertEqual(slides[1]["points"], ["ทำคอนเทนต์", "ยิงโฆษณา", "วัดผล"])
        self.assertEqual(slides[2]["picture"], "serum.png")
        self.assertEqual((slides[4]["title"], slides[4]["sub"]), ("ดีมาก", "คุณเอ"))

    def test_a_number_heading_with_points_is_not_a_stat(self):
        self.assertEqual(s.parse("## 2027\n- one\n")[0]["kind"], "bullets")
        self.assertEqual(s.parse("## ฿99\nต่อเดือน\n")[0]["kind"], "stat")

    def test_two_pictures_or_none_stop(self):
        with self.assertRaises(SystemExit):
            s.parse("## a\n![](a.jpg)\n![](b.jpg)\n")
        with self.assertRaises(SystemExit):
            s.parse("---\n\n---\n")

    def test_cover_crop_keeps_the_middle(self):
        img = type("I", (), {"width": 400, "height": 100})()
        left, top, right, bottom = s.cover_crop(img, 100, 100)
        self.assertAlmostEqual(left, 0.375)
        self.assertAlmostEqual(right, 0.375)
        self.assertEqual((top, bottom), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
