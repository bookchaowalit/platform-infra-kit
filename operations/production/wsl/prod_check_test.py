"""Tests for prod_check.py: python3 -m unittest prod_check_test"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_check as pc  # noqa: E402

try:
    import numpy as np

    HAVE_NP = True
except ImportError:
    HAVE_NP = False


class AbTest(unittest.TestCase):
    def test_lines(self):
        rows = pc.parse_ab("version,shown,acted\nA 1200 36\nB,1180,51\n")
        self.assertEqual(rows, [("A", 1200, 36), ("B", 1180, 51)])
        for bad in ("A 10 20\nB 5 1", "A 10\nB 5 1", "A 10 1"):
            with self.assertRaises(ValueError):
                pc.parse_ab(bad)

    def test_z_test(self):
        _z, p = pc.two_proportions(
            200, 1000, 100, 1000
        )  # 20% vs 10%: clearly different
        self.assertLess(p, 0.001)
        _z, p = pc.two_proportions(51, 1180, 36, 1200)  # 4.3% vs 3.0%: not yet
        self.assertGreater(p, 0.05)
        self.assertAlmostEqual(pc.two_proportions(5, 100, 5, 100)[1], 1.0)

    def test_small_samples_use_fisher(self):
        self.assertAlmostEqual(
            pc.p_value(1, 1, 0, 10), 1 / 11, places=4
        )  # not significant
        self.assertLess(pc.p_value(200, 1000, 100, 1000), 0.001)  # large: the z-test

    def test_sample_size(self):
        n = pc.needed(0.10, 0.12)  # textbook: about 3,800 a group
        self.assertTrue(3700 < n < 3900, n)
        self.assertIsNone(pc.needed(0.1, 0.1))


@unittest.skipUnless(HAVE_NP, "numpy is not installed")
class ColourTest(unittest.TestCase):
    def test_off_brand(self):
        red = np.tile(np.uint8([[200, 40, 40]]), (100, 1))
        blue = np.tile(np.uint8([[30, 60, 200]]), (100, 1))
        grey = np.tile(np.uint8([[128, 128, 128]]), (100, 1))
        self.assertEqual(pc.off_brand(red, [(205, 45, 38)]), 0.0)
        self.assertEqual(pc.off_brand(blue, [(205, 45, 38)]), 1.0)
        self.assertEqual(pc.off_brand(grey, [(205, 45, 38)]), 0.0)  # greys are neutral

    def test_colourblind_red_green(self):
        px = np.uint8([[[220, 30, 30], [30, 160, 30]]])
        d = pc.simulate(px.reshape(-1, 3), "deuteranopia").astype(int)
        before = np.abs(px[0, 0].astype(int) - px[0, 1].astype(int)).sum()
        after = np.abs(d[0] - d[1]).sum()
        self.assertLess(after, before)  # red and green move closer

    def test_flashes(self):
        fast = [0.1, 0.9] * 30  # 30 fps: 15 flashes a second
        self.assertGreater(pc.flashes(fast, 30), 3)
        slow = [0.1] * 15 + [0.9] * 15 + [0.1] * 15
        self.assertLessEqual(pc.flashes(slow, 30), 1)
        self.assertEqual(pc.flashes([0.5] * 60, 30), 0)

    def test_half_screen_flashing_counts(self):
        f = np.zeros((60, 36, 64), np.float32)
        f[0::2, :, :32] = 0.9  # the left half lights while the right is dark,
        f[1::2, :, 32:] = 0.9  # then the other way: the whole frame's mean never moves
        self.assertGreater(max(pc.flashes(r, 30) for r in pc.regions(f)), 3)
        self.assertEqual(pc.flashes(f.mean(axis=(1, 2)), 30), 0)

    def test_needed_never_divides_by_zero(self):
        self.assertIsNone(pc.needed(0.0033, 0.0))  # both clamp to 0.5%

    def test_ssim(self):
        a = (np.random.default_rng(0).random((64, 64)) * 255).astype(np.uint8)
        self.assertAlmostEqual(pc.ssim(a, a), 1.0, places=6)
        self.assertLess(pc.ssim(a, 255 - a), 0.5)


if __name__ == "__main__":
    unittest.main()
