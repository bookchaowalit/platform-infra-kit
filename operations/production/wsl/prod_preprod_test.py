"""Tests for prod_preprod.py: python3 -m unittest prod_preprod_test"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_preprod as pp  # noqa: E402

CSV = """shot,scene,location,seconds,size,angle,move,action,dialogue,text,sound,cast,props
1,1,ร้าน,4,Wide shot,eye,static,หน้าร้านตอนเช้า,,,เพลงเบา,,
2,1,ร้าน,3,close-up,low,pan,บาริสต้ายิ้ม,สวัสดีค่ะ,,,บาริสต้า,แก้วกาแฟ
3,2,ถนน,2.5,ECU,high,handheld,ฟองนม,,ลด 20%,,,นม
4,1,ร้าน,6s,,eye,dolly,ลูกค้าเดินเข้า,,,,ลูกค้า,
"""


class ShotsTest(unittest.TestCase):
    def test_sizes(self):
        for raw, want in (
            ("Wide shot", "wide"),
            ("close-up", "close"),
            ("ECU", "extreme"),
            ("over the shoulder", "ots"),
            ("insert", "insert"),
            ("medium", "medium"),
            ("", "medium"),
            ("full shot", "full"),
        ):
            self.assertEqual(pp.norm_size(raw), want, raw)

    def test_csv(self):
        shots = pp.read_shots_csv(CSV)
        self.assertEqual(
            [s["size"] for s in shots], ["wide", "close", "extreme", "medium"]
        )
        self.assertEqual(shots[3]["seconds"], "6")
        self.assertEqual(shots[2]["move"], "handheld")
        with self.assertRaises(ValueError):
            pp.read_shots_csv("a,b\n1,2\n")

    def test_setups_wide_first_by_place(self):
        plan = pp.setups(pp.read_shots_csv(CSV))
        self.assertEqual([loc for loc, _ in plan], ["ร้าน", "ถนน"])
        sizes = [k[0] for k, _ in plan[0][1]]
        self.assertEqual(sizes, ["wide", "medium", "close"])

    def test_sketches_draw(self):
        for size in pp.SIZES:
            im = pp.sketch(size, "low", 320, 180, "pan")
            self.assertEqual(im.size, (320, 180))

    def test_brief_marks_unknown_tools(self):
        md = pp.brief_md(
            {
                "title": "t",
                "deliverables": [
                    {"item": "a", "tool": "mograph"},
                    {"item": "b", "tool": "hologram"},
                ],
            },
            {"mograph"},
        )
        self.assertIn("`prod ai mograph`", md)
        self.assertIn("hologram (ไม่มีในระบบ", md)


if __name__ == "__main__":
    unittest.main()
