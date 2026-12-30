"""Tests for prod_design.py and prod_assets.py: python3 -m unittest prod_design_test

Text files, colours, box geometry and the dieline need only the standard library;
pictures need Pillow, numpy and OpenCV."""

import pathlib
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_assets as pa  # noqa: E402
import prod_design as pd  # noqa: E402
import prod_layout as pl  # noqa: E402

try:
    import cv2  # noqa: F401
    import numpy as np
    from PIL import Image

    HAVE = True
except ImportError:
    HAVE = False


class ColourTest(unittest.TestCase):
    def test_cmyk_and_hex(self):
        self.assertEqual(pd.cmyk_of((255, 255, 255)), (0, 0, 0, 0))
        self.assertEqual(pd.cmyk_of((0, 0, 0)), (0, 0, 0, 100))
        self.assertEqual(pd.cmyk_of((255, 0, 0)), (0, 100, 100, 0))
        self.assertEqual(pd.hex_of((31, 78, 121)), "#1F4E79")

    def test_contrast(self):
        self.assertAlmostEqual(pd.contrast((0, 0, 0), (255, 255, 255)), 21.0, places=1)
        self.assertEqual(pd.ink_on((250, 230, 60)), (20, 20, 24))  # dark text on yellow
        self.assertEqual(pd.ink_on((20, 40, 110)), (255, 255, 255))

    def test_related_colours_differ(self):
        sec, acc = pd.related((31, 78, 121))
        self.assertNotEqual(sec, acc)
        self.assertNotEqual(acc, (31, 78, 121))


class CatalogTest(unittest.TestCase):
    def test_lines(self):
        title, sub, info, sections = pd.parse_catalog(
            "# แคตตาล็อก\nsub: ฤดูร้อน\ninfo: LINE @shop\n## เสื้อ\n- เสื้อยืด | 390.- | ผ้าฝ้าย | a.jpg | T-01\n- หมวก | 250.-\n"
        )
        self.assertEqual((title, sub, info), ("แคตตาล็อก", "ฤดูร้อน", "LINE @shop"))
        self.assertEqual(sections[0][0], "เสื้อ")
        self.assertEqual(sections[0][1][0]["sku"], "T-01")
        self.assertEqual(sections[0][1][1]["image"], "")

    def test_mistakes(self):
        for bad in ("# title only", "just words", "- | 3"):
            with self.assertRaises(ValueError):
                pd.parse_catalog(bad)


class BrochureTest(unittest.TestCase):
    def test_panels(self):
        p = pd.parse_brochure(
            "# ปก\nsub: รอง\nimage: c.jpg\n---\n## ข้างใน\n- ข้อหนึ่ง\nข้อความ\n"
        )
        self.assertEqual(len(p), 6)
        self.assertEqual(
            (p[0]["title"], p[0]["sub"], p[0]["image"]), ("ปก", "รอง", "c.jpg")
        )
        self.assertEqual(p[1]["body"], ["- ข้อหนึ่ง", "ข้อความ"])
        with self.assertRaises(ValueError):
            pd.parse_brochure("\n---\n".join(f"# {i}" for i in range(7)))


class BoxTest(unittest.TestCase):
    def test_panels(self):
        p, (w, h) = pa.box_panels(60, 40, 120)
        self.assertAlmostEqual(w, 15 + 60 + 40 + 60 + 40)
        self.assertEqual(p["front"][2:], (60, 120))
        self.assertAlmostEqual(
            p["top"][1] + p["top"][3], p["front"][1]
        )  # the lid sits on the front
        self.assertAlmostEqual(p["bottom"][0], p["back"][0])
        self.assertAlmostEqual(h, p["bottom_tuck"][1] + p["bottom_tuck"][3])

    def test_the_glue_flap_folds(self):
        p, size = pa.box_panels(60, 40, 120)
        x = p["front"][0]
        svg = pa.dieline_svg(p, size)
        self.assertIn(
            f'x1="{x}" y1="{p["front"][1]}" x2="{x}" y2="{p["front"][1] + 120}" stroke="#1f5fd6"',
            svg,
        )

    def test_dieline_folds_and_cuts(self):
        p, size = pa.box_panels(60, 40, 120)
        svg = pa.dieline_svg(p, size)
        folds = svg.count('stroke="#1f5fd6"')
        cuts = svg.count('stroke="#e02424"')
        self.assertGreaterEqual(folds, 10)  # body joins, lids, tucks and dust flaps
        self.assertGreater(cuts, folds)
        self.assertIn('width="221.00mm"', svg)


class SizesTest(unittest.TestCase):
    def test_signs_fit_the_layout_tool(self):
        for name, (w, h, dpi) in pa.SIGNS.items():
            self.assertLessEqual(max(pd.mm(w, dpi), pd.mm(h, dpi)), 8000, name)

    def test_type_scale(self):
        self.assertEqual(pa.type_scale(16, 1.25, 3), [13, 16, 20, 25])


@unittest.skipUnless(HAVE, "Pillow, numpy and OpenCV are not installed")
class PictureTest(unittest.TestCase):
    def test_icon_is_square_and_centred(self):
        logo = Image.new("RGBA", (400, 100), (200, 30, 30, 255))
        icon = pa.square_icon(logo, 64, (255, 255, 255), 0.1)
        self.assertEqual(icon.size, (64, 64))
        a = np.asarray(icon)
        self.assertTrue((a[0, 0, :3] == 255).all() and a[32, 32, 0] == 200)

    def test_seamless_photo_joins(self):
        rng = np.random.default_rng(0)
        x = np.cumsum(rng.standard_normal((200, 300)), axis=1)
        img = Image.fromarray(
            np.uint8(np.clip((x - x.min()) / np.ptp(x) * 255, 0, 255))
        ).convert("RGB")
        tile = np.asarray(pa.make_seamless(img)).astype(int)
        across = np.abs(tile[:, 0] - tile[:, -1]).mean()  # the edge where tiles meet
        inside = np.abs(tile[:, 1:] - tile[:, :-1]).mean()  # a typical step inside
        self.assertLess(across, inside * 3)

    def test_contactsheet_puts_a_cutout_on_white(self):
        import os
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            src, out = pathlib.Path(tmp, "boat"), pathlib.Path(tmp, "out")
            src.mkdir()
            out.mkdir()
            Image.new("RGBA", (300, 200), (0, 0, 0, 0)).save(src / "a.png")
            with (
                mock.patch.object(pa, "Type") as words,
                mock.patch.dict(os.environ, {"TITLE": ""}),
            ):
                pa.contactsheet(src, out)
            self.assertIn("boat", words().block.call_args_list[0].args[3])
            with Image.open(out / "contactsheet_01.jpg") as page:
                self.assertEqual(page.convert("L").getextrema(), (255, 255))

    def test_scratches_found_edges_kept(self):
        import cv2

        g = np.full((400, 400), 120, np.uint8)
        g[:, 200:] = 60  # a real edge in the picture
        cv2.line(g, (20, 40), (380, 60), 250, 1)  # a thin scratch
        m = pa.scratches(cv2, np, g, 0.6)
        self.assertGreater(m[50, 200], 0)
        self.assertEqual(m[300, 200], 0)


class WholePictureTest(unittest.TestCase):
    def test_the_whole_picture_sits_in_the_middle(self):
        self.assertEqual(
            pl.whole_box((100, 50, 900, 650), (300, 400)), (275, 50, 725, 650)
        )  # tall: full height
        self.assertEqual(
            pl.whole_box((100, 50, 900, 650), (400, 100)), (100, 250, 900, 450)
        )  # wide: full width


@unittest.skipUnless(HAVE, "Pillow, numpy or OpenCV is not installed")
class ArtworkTest(unittest.TestCase):
    def test_white_paper_under_a_see_through_artwork(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "a.png"
            Image.new("RGB", (40, 60)).save(f, transparency=(0, 0, 0))
            img, cut = pl.load(f, whole=True)
            self.assertEqual(
                (img.size, img.getpixel((5, 5)), cut),
                ((40, 60), (255, 255, 255), False),
            )

    def test_the_see_through_colour_at_every_depth(self):
        def part(name, body):
            crc = zlib.crc32(name + body)
            return struct.pack(">I", len(body)) + name + body + struct.pack(">I", crc)

        def png(
            depth, kind, key, row
        ):  # two pixels: the see-through one, then a near one
            head = struct.pack(">IIBBBBB", 2, 1, depth, kind, 0, 0, 0)
            return (
                b"\x89PNG\r\n\x1a\n"
                + part(b"IHDR", head)
                + part(b"tRNS", struct.pack(f">{len(key)}H", *key))
                + part(b"IDAT", zlib.compress(b"\0" + row))
                + part(b"IEND", b"")
            )

        deep = struct.pack(">6H", 60000, 0, 0, 60001, 0, 0)
        cases = (
            (png(4, 0, (7,), b"\x70"), (0, 0, 0)),
            (png(16, 0, (30000,), struct.pack(">2H", 30000, 30001)), (117,) * 3),
            (png(16, 2, (60000, 0, 0), deep), (234, 0, 0)),
            (png(8, 2, (0, 0, 0), b"\0\0\0\0\1\0"), (0, 1, 0)),
        )
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "k.png"
            for body, near in cases:
                f.write_bytes(body)
                img, _ = pl.load(f, whole=True)
                self.assertEqual(img.getpixel((0, 0)), (255, 255, 255))
                self.assertEqual(img.getpixel((1, 0)), near)
            turn = Image.Exif()
            turn[0x0112] = 6
            body = png(8, 2, (0, 0, 0), b"\0\0\0\0\1\0")
            cut = len(body) - 12  # after the pixels, before the end
            f.write_bytes(body[:cut] + part(b"eXIf", turn.tobytes()[6:]) + body[cut:])
            self.assertEqual(pl.load(f, whole=True)[0].size, (1, 2))

    def test_other_kinds_open_as_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, kind in (("a.png", "uint16"), ("b.tif", "uint16")):
                f = pathlib.Path(tmp) / name
                Image.fromarray(np.full((9, 9), 200, kind)).save(f)
                self.assertEqual(
                    pl.load(f, whole=True)[0].tobytes(), pl.load(f)[0].tobytes()
                )


if __name__ == "__main__":
    unittest.main()
