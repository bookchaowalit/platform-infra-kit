"""Tests for prod_vfx.py and prod_credits.py: python3 -m unittest prod_vfx_test

Scene lists, layer files, filter graphs and the credits script need only the standard
library; the screen colour test needs numpy."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_credits as cr  # noqa: E402
import prod_vfx as vfx  # noqa: E402

try:
    import numpy as np

    HAVE_NP = True
except ImportError:
    HAVE_NP = False


class ScenesTest(unittest.TestCase):
    def test_cuts_become_scenes(self):
        self.assertEqual(
            vfx.scene_list([2.0, 5.0], 8.0, 1.0), [(0.0, 2.0), (2.0, 5.0), (5.0, 8.0)]
        )

    def test_a_flash_joins_the_scene_before(self):
        self.assertEqual(
            vfx.scene_list([2.0, 2.3, 5.0], 8.0, 1.0),
            [(0.0, 2.0), (2.0, 5.0), (5.0, 8.0)],
        )

    def test_a_short_last_scene_joins_the_one_before(self):
        self.assertEqual(vfx.scene_list([2.0, 7.6], 8.0, 1.0), [(0.0, 2.0), (2.0, 8.0)])

    def test_no_cut_is_one_scene(self):
        self.assertEqual(vfx.scene_list([], 4.0, 1.0), [(0.0, 4.0)])

    def test_stamp(self):
        self.assertEqual(vfx.stamp(65.5), "1:05.500")
        self.assertEqual(vfx.stamp(3725.25), "1:02:05.250")


@unittest.skipUnless(HAVE_NP, "numpy is not installed")
class ScreenTest(unittest.TestCase):
    def test_green(self):
        edge = np.tile(np.uint8([[40, 200, 60]]), (100, 1))  # BGR
        self.assertEqual(vfx.screen_colour(edge), ("#3cc828", "green"))

    def test_blue(self):
        edge = np.tile(np.uint8([[210, 80, 30]]), (100, 1))
        self.assertEqual(vfx.screen_colour(edge)[1], "blue")

    def test_a_grey_wall_is_no_screen(self):
        edge = np.tile(np.uint8([[120, 130, 125]]), (100, 1))
        self.assertIsNone(vfx.screen_colour(edge))


class TrackTest(unittest.TestCase):
    def test_smooth(self):
        self.assertEqual(vfx.smooth([0, 3, 0, 3], 1), [1.5, 1.0, 2.0, 1.5])
        self.assertEqual(vfx.smooth([1, 2], 0), [1, 2])

    def test_pose(self):
        cx, cy, w, a = vfx.pose([(0, 0), (4, 0), (4, 2), (0, 2)])
        self.assertEqual((cx, cy, w, a), (2, 1, 4, 0))


D = {
    "pos": "center",
    "scale": "0.3",
    "when": "",
    "opacity": "1",
    "blend": "normal",
    "fade": "0.3",
    "margin": "4",
}


class LayersTest(unittest.TestCase):
    def test_lines(self):
        layers = vfx.parse_layers(
            "# bottom first\nlogo.png | pos=top-right | scale=0.15\n\nleak.mp4 | pos=fill | blend=screen | when=1-3\n",
            D,
            10.0,
        )
        self.assertEqual([x["file"] for x in layers], ["logo.png", "leak.mp4"])
        self.assertEqual(
            (layers[0]["pos"], layers[0]["scale"], layers[0]["end"]),
            ("top-right", 0.15, 10.0),
        )
        self.assertEqual(
            (layers[1]["start"], layers[1]["end"], layers[1]["blend"]),
            (1.0, 3.0, "screen"),
        )

    def test_when_is_cut_to_the_video(self):
        (layer,) = vfx.parse_layers("a.png | when=8-20", D, 10.0)
        self.assertEqual(layer["end"], 10.0)

    def test_mistakes_name_the_line(self):
        for bad in (
            "a.png | size=2",
            "a.png | blend=glow",
            "a.png | pos=200,3",
            "a.png | when=5-2",
            "a.png | when=12-14",
            "a.png | scale=3",
        ):
            with self.assertRaisesRegex(ValueError, "line 1"):
                vfx.parse_layers(bad, D, 10.0)

    def test_fade_fits_the_time(self):
        (layer,) = vfx.parse_layers("a.png | when=1-2 | fade=3", D, 10.0)
        self.assertEqual(layer["fade"], 0.5)

    def test_graph(self):
        layers = vfx.parse_layers(
            "logo.png | pos=top-right\nleak.mp4 | pos=fill | blend=screen | opacity=0.5",
            D,
            10.0,
        )
        g = vfx.layer_graph(layers, ["picture", "video"], 1920, 1080, 30)
        self.assertIn("overlay=x=W-w-43:y=43", g)
        self.assertIn("blend=all_mode=screen:all_opacity=0.5", g)
        self.assertIn("color=c=black:s=1920x1080", g)
        self.assertIn("[2:v]setpts=PTS-STARTPTS+0.000/TB", g)
        self.assertTrue(
            g.endswith("[v2]scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p[v]")
        )


class RestoreTest(unittest.TestCase):
    def test_interlaced(self):
        text = "Multi frame detection: TFF:          310 BFF:            0 Progressive:           20 Undetermined: 3"
        self.assertEqual(vfx.interlaced(text), (True, "tff"))
        text = "Multi frame detection: TFF: 2 BFF: 0 Progressive: 380 Undetermined: 9"
        self.assertEqual(vfx.interlaced(text), (False, None))
        self.assertEqual(vfx.interlaced("nothing"), (False, None))
        # sharp test patterns confuse it: both orders and progressive about even
        text = "Multi frame detection: TFF: 38 BFF: 41 Progressive: 41 Undetermined: 0"
        self.assertEqual(vfx.interlaced(text), (False, None))

    def test_chain(self):
        c = vfx.restore_chain(True, "bff", 4, True, False, 0.7, 0)
        self.assertEqual(c.split(",")[0], "bwdif=mode=send_frame:parity=bff:deint=all")
        self.assertNotIn("deband", c)
        self.assertNotIn("unsharp", c)
        self.assertTrue(c.endswith("scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p"))


class CreditsTest(unittest.TestCase):
    def test_lines(self):
        rows = cr.parse(
            "# เรื่อง\n\n\n## ทีมงาน\nกำกับ | บุ๊ค\nขอบคุณ\nlogo: logo.png\n\nend: ขอบคุณที่รับชม\n\n"
        )
        self.assertEqual(
            [r[0] for r in rows],
            ["title", "gap", "section", "pair", "line", "logo", "gap", "end"],
        )
        self.assertEqual(rows[3], ("pair", "กำกับ", "บุ๊ค"))

    def test_mistakes(self):
        for bad in ("", "\n\n", "กำกับ | ", "end: a\nmore"):
            with self.assertRaises(ValueError):
                cr.parse(bad)

    def test_whole_pixels_a_frame(self):
        step, secs = cr.frames_per_step(3000, 20, 30)
        self.assertEqual(step, 5)
        self.assertAlmostEqual(secs, 20.0)
        step, secs = cr.frames_per_step(
            1380, 40, 30
        )  # 1.15 px a frame: kept, not rounded to 1 or 2
        self.assertAlmostEqual(secs, 40.0)
        self.assertAlmostEqual(
            cr.frames_per_step(3280, 20, 30)[1], 20.0
        )  # 5.47 px: not rounded
        step, secs = cr.frames_per_step(1200, 60, 30)  # slower than a pixel a frame
        self.assertAlmostEqual(step, 1200 / 1800)
        self.assertAlmostEqual(secs, 60.0)


if __name__ == "__main__":
    unittest.main()
