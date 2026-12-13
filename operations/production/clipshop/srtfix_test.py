"""Tests for srtfix.py: Whisper's times kept, the script's spelling used."""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

HEARD = """1
00:00:04,980 --> 00:00:05,510
เหนอะนะ

2
00:00:07,580 --> 00:00:09,220
ผิวดูชุ่มชื้นทัมที วันนี้

3
00:00:09,220 --> 00:00:10,200
ซื้อ 1 แถม 1 กด

4
00:00:10,200 --> 00:00:11,100
ตระกร้าด้านล่างได้
"""

SCRIPT = "เหนอะหนะ\nผิวดูชุ่มชื้นขึ้นทันที วันนี้ซื้อหนึ่งแถมหนึ่ง กดตะกร้าด้านล่างได้\n"


def run(heard, script):
    with tempfile.TemporaryDirectory() as d:
        h, s = os.path.join(d, "h.srt"), os.path.join(d, "s.txt")
        with open(h, "w", encoding="utf-8") as f:
            f.write(heard)
        with open(s, "w", encoding="utf-8") as f:
            f.write(script)
        return subprocess.run(
            [sys.executable, os.path.join(HERE, "srtfix.py"), h, s],
            check=True,
            capture_output=True,
            text=True,
        ).stdout


class SrtFix(unittest.TestCase):
    def test_spelling_from_script_times_kept(self):
        out = run(HEARD, SCRIPT)
        blocks = [b.splitlines() for b in out.strip().split("\n\n")]
        self.assertEqual(
            [b[1] for b in blocks],
            [
                "00:00:04,980 --> 00:00:05,510",
                "00:00:07,580 --> 00:00:09,220",
                "00:00:09,220 --> 00:00:10,200",
                "00:00:10,200 --> 00:00:11,100",
            ],
        )
        text = [b[2] for b in blocks]
        self.assertEqual(text[0], "เหนอะหนะ")
        self.assertIn("ขึ้นทันที", text[1])
        self.assertIn("ตะกร้า", "".join(text))
        self.assertNotIn("ตระกร้า", "".join(text))
        # every letter of the script is shown once, in order
        self.assertEqual("".join(text), "".join(SCRIPT.split()))

    def test_same_text_unchanged(self):
        heard = "1\n00:00:00,000 --> 00:00:01,000\nสวัสดีค่ะ\n"
        self.assertIn("สวัสดีค่ะ", run(heard, "สวัสดีค่ะ"))


if __name__ == "__main__":
    unittest.main()
