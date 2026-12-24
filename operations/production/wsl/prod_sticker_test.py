"""Tests for prod_sticker.py: python3 -m unittest prod_sticker_test

The captions and the LINE sizes need only the standard library."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_sticker as st  # noqa: E402


class CaptionTest(unittest.TestCase):
    def test_lines(self):
        got = st.captions(
            "# a set\n01.png: สวัสดี\n02.png : ขอบคุณนะ \n", {"01.png", "02.png"}
        )
        self.assertEqual(got, {"01.png": "สวัสดี", "02.png": "ขอบคุณนะ"})

    def test_bad_lines_stop(self):
        for bad in ("01.png สวัสดี", "01.png:", "09.png: hi"):
            with self.assertRaises(SystemExit, msg=bad):
                st.captions(bad, {"01.png"})


class SizeTest(unittest.TestCase):
    def test_line_size_is_even_within_370x320_with_a_margin(self):
        for w, h in ((900, 900), (900, 400), (301, 777), (50, 40), (2000, 10)):
            W, H, (aw, ah) = st.fit_line(w, h)
            self.assertLessEqual(W, 370)
            self.assertLessEqual(H, 320)
            self.assertEqual((W % 2, H % 2), (0, 0), (w, h))
            self.assertLessEqual(aw + 2 * st.MARGIN, W + 1)
            self.assertLessEqual(ah + 2 * st.MARGIN, H + 1)

    def test_small_art_is_not_blown_up(self):
        self.assertEqual(st.fit_line(50, 40)[2], (50, 40))


if __name__ == "__main__":
    unittest.main()
