"""Tests for prod_photo.py: python3 -m unittest prod_photo_test

Sorting a shoot needs only the standard library."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_photo as ph  # noqa: E402


def row(name, sharp, mean=128, h=0):
    return {"name": name, "sharp": sharp, "mean": mean, "hash": h}


class CullTest(unittest.TestCase):
    def test_duplicates_keep_the_sharpest(self):
        rows = [
            row("a", 120, h=0b1010),
            row("b", 300, h=0b1011),
            row("c", 200, h=0b11111111 << 40),
        ]
        v = ph.sort_shots(rows, blur=100, same=6, dark=25, bright=235)
        self.assertEqual(v, {"a": "duplicates", "b": "keep", "c": "keep"})

    def test_a_blurred_copy_is_blurred(self):
        rows = [row("sharp", 300, h=1), row("soft", 20, h=1)]
        self.assertEqual(
            ph.sort_shots(rows, 100, 6, 25, 235), {"sharp": "keep", "soft": "blurred"}
        )

    def test_dark_bright_and_blurred(self):
        rows = [
            row("d", 300, 10, h=1),
            row("b", 300, 250, h=1 << 30),
            row("s", 30, h=1 << 60),
        ]
        self.assertEqual(
            ph.sort_shots(rows, 100, 0, 25, 235),
            {"d": "dark", "b": "bright", "s": "blurred"},
        )

    def test_runs_are_measured_from_their_first_shot(self):
        # a~b (2 bits), b~c (2 bits), a and c 4 bits apart: with SAME=3, c starts a new run
        rows = [
            row("a", 300, h=0b0000),
            row("b", 200, h=0b0011),
            row("c", 250, h=0b1111),
        ]
        self.assertEqual(
            ph.sort_shots(rows, 100, 3, 25, 235),
            {"a": "keep", "b": "duplicates", "c": "keep"},
        )

    def test_the_kept_one_is_well_exposed(self):
        rows = [row("over", 400, 250, h=1), row("fine", 300, 130, h=1)]
        self.assertEqual(
            ph.sort_shots(rows, 100, 6, 25, 235), {"over": "duplicates", "fine": "keep"}
        )

    def test_a_run_holds_only_shots_near_each_other(self):
        # b and c are each near a, but far from each other: c starts a new run
        rows = [
            row("a", 100, h=0b111000),
            row("b", 300, h=0b111111),
            row("c", 200, h=0b000000),
        ]
        self.assertEqual(
            ph.sort_shots(rows, 50, 3, 25, 235),
            {"a": "duplicates", "b": "keep", "c": "keep"},
        )

    def test_hamming(self):
        self.assertEqual(ph.hamming(0b1011, 0b0001), 2)


class NamesTest(unittest.TestCase):
    def test_out_stems_never_clash(self):
        files = [pathlib.Path(n) for n in ("a.jpg", "a.tif", "a_jpg.jpg", "b.png")]
        names = ph.out_stems(files)
        self.assertEqual(len(set(names)), 4)
        self.assertEqual(names[3], "b")


try:
    import cv2  # noqa: F401

    HAVE_CV2 = True
except ImportError:
    HAVE_CV2 = False


@unittest.skipUnless(HAVE_CV2, "OpenCV is not installed")
class CropTest(unittest.TestCase):
    def test_a_deep_corner_on_one_side_keeps_the_rest(self):
        import numpy as np

        img = np.full((100, 400, 3), 200, np.uint8)
        img[:, :10] = 0  # a black strip down the left side
        img[:60, 10:30] = 0  # and a deep corner at the top left
        out = ph.inner_crop(img)
        self.assertFalse((out == 0).all(axis=2).any())
        self.assertEqual(out.shape[0], 100)
        self.assertGreaterEqual(out.shape[1], 370)


if __name__ == "__main__":
    unittest.main()
