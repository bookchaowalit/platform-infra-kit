"""Tests for prod_publish.py and prod_chart.py (no fonts or pictures needed)."""

import pathlib
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

import prod_chart as pc
import prod_publish as pp


class Markdown(unittest.TestCase):
    def test_meta_and_blocks(self):
        meta, blocks = pp.parse_md(
            "title: Book\nauthor: Me\n\n# One\n\nThe **first** [link](x) para\ncontinues.\n\n"
            "## Head\n- item\n> quote\n![cap](p.png)\n---\n# Two\nend\n"
        )
        self.assertEqual(meta, {"title": "Book", "author": "Me"})
        kinds = [b[0] for b in blocks]
        self.assertEqual(
            kinds, ["h1", "p", "h2", "li", "quote", "pic", "break", "h1", "p"]
        )
        self.assertEqual(blocks[1][1], "The first link para continues.")
        self.assertEqual(blocks[5], ("pic", "p.png", "cap"))

    def test_thai_lines_join_without_space(self):
        _m, blocks = pp.parse_md("สวัสดี\nครับ\n")
        self.assertEqual(blocks[0][1], "สวัสดีครับ")

    def test_chapters(self):
        _m, blocks = pp.parse_md("intro\n\n# A\nx\n# B\ny\n")
        parts = pp.chapters(blocks)
        self.assertEqual([t for t, _b in parts], ["", "A", "B"])

    def test_picture_outside_the_project_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "p"
            root.mkdir()
            self.assertIsNone(pp.picture_path(root, "../../etc/passwd"))


class Epub(unittest.TestCase):
    def test_epub_structure(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            Image.new("RGB", (40, 30), "red").save(root / "p.png")
            meta, blocks = pp.parse_md(
                "title: T & <x>\n# Ch 1\ntext\n![c](p.png)\n# Ch 2\n- a\n- b\n"
            )
            n = pp.write_epub(
                root / "b.epub",
                meta,
                pp.chapters(blocks),
                root,
                Image.new("RGB", (16, 25)),
                (10, 20, 30),
            )
            self.assertEqual(n, 2)
            z = zipfile.ZipFile(root / "b.epub")
            self.assertEqual(z.namelist()[0], "mimetype")
            self.assertEqual(z.getinfo("mimetype").compress_type, zipfile.ZIP_STORED)
            for name in z.namelist():
                if name.endswith((".xhtml", ".opf", ".ncx", ".xml")):
                    ET.fromstring(z.read(name))  # well-formed
            opf = z.read("OEBPS/content.opf").decode()
            self.assertIn("images/img001.jpg", opf)
            self.assertIn('properties="nav"', opf)
            self.assertIn("<ul>", z.read("OEBPS/ch002.xhtml").decode())


class Worksheet(unittest.TestCase):
    def test_parse(self):
        meta, items = pp.parse_worksheet(
            "title: W\nq: a | b\nmc: q | x; *y; z\ntf: s | ผิด\nfill: The [cat] sat.\n"
            "match: a = 1\nmatch: b = 2\nsection: S\nmatch: c = 3\n"
        )
        self.assertEqual(meta["title"], "W")
        kinds = [i["kind"] for i in items]
        self.assertEqual(kinds, ["q", "mc", "tf", "fill", "match", "section", "match"])
        self.assertEqual(items[1]["right"], 1)
        self.assertFalse(items[2]["answer"])
        self.assertEqual(len(items[4]["pairs"]), 2)

    def test_mc_needs_one_right_answer(self):
        with self.assertRaises(SystemExit):
            pp.parse_worksheet("mc: q | a; b\n")

    def test_unknown_line(self):
        with self.assertRaises(SystemExit):
            pp.parse_worksheet("what is this\n")


class Flow(unittest.TestCase):
    def test_nothing_dropped_and_keep_moves_on(self):
        painted = []

        def item(h, keep=False):
            return pp.Item(h, lambda d, x, y, h=h: painted.append((h, y)), keep=keep)

        frames_made = []

        def frames():
            while True:
                frames_made.append(1)
                yield None, 0, 0, 100, 100

        items = [item(60), item(30, keep=True), item(30), item(50)]
        pp.flow(items, frames())
        self.assertEqual(len(painted), 4)
        self.assertEqual(
            painted[1][1], 0
        )  # the kept pair moved to a new frame together
        self.assertEqual(len(frames_made), 3)


class Chart(unittest.TestCase):
    def test_ticks_cover_the_range(self):
        t = pc.nice_ticks(-3, 47)
        self.assertLessEqual(t[0], -3)
        self.assertGreaterEqual(t[-1], 47)
        self.assertIn(0, t)

    def test_tick_labels_one_scale(self):
        self.assertEqual(
            pc.tick_labels([0, 5000, 10000, 15000]), ["0", "5k", "10k", "15k"]
        )
        self.assertEqual(pc.tick_labels([0, 1, 2]), ["0", "1", "2"])

    def test_tiny_and_flat_ranges(self):
        self.assertEqual(pc.tick_labels(pc.nice_ticks(0, 0.001))[1], "0.0002")
        self.assertGreater(len(pc.nice_ticks(0, 1e-12)), 1)

    def test_type_in_capitals(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "d.txt"
            f.write_text("type: LINE\n", encoding="utf-8")
            self.assertEqual(pc.read_options(f)["type"], "line")

    def test_fmt(self):
        self.assertEqual(pc.fmt(24500, "บาท", True), "24.5k บาท")
        self.assertEqual(pc.fmt(12.5, "%"), "12.5%")
        self.assertEqual(pc.fmt(-1200, "$"), "-$1,200")

    def test_pick_type(self):
        self.assertEqual(
            pc.pick_type(["2021", "2022", "2023", "2024"], [("s", [1, 2, 3, 4])]),
            "line",
        )
        self.assertEqual(pc.pick_type(["a", "b", "c"], [("s", [50, 30, 20])]), "pie")
        self.assertEqual(pc.pick_type(["a", "b", "c"], [("s", [5, 3, 2])]), "bar")

    def test_read_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "d.csv"
            f.write_text('k,a,b\nx,"1,200",3%\ny,,4\n', encoding="utf-8")
            labels, series = pc.read_csv(f)
            self.assertEqual(labels, ["x", "y"])
            self.assertEqual(series[0], ("a", [1200.0, None]))
            f.write_text("k,a\nx,abc\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                pc.read_csv(f)

    def test_svg_is_valid(self):
        cv = pc.Canvas.__new__(pc.Canvas)
        cv.w, cv.h, cv.bg, cv.ops = 100, 100, (255, 255, 255), []
        cv.wedge(50, 50, 40, 0, 200, (1, 2, 3), 0.5)
        cv.text(10, 10, "a & <b>", 12, (0, 0, 0))
        ET.fromstring(cv.svg().split("\n", 1)[1])


if __name__ == "__main__":
    unittest.main()
