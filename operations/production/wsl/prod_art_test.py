"""Tests for prod_art.py."""

import pathlib
import tempfile
import unittest

import prod_art as pa


class Rooms(unittest.TestCase):
    def test_parse(self):
        meta, rooms = pa.parse_rooms(
            "title: บ้าน\nscale: 1:100\nห้องนอน | 20,30 | 12 ตร.ม.\nครัว | 70.5, 80\n"
        )
        self.assertEqual(meta["title"], "บ้าน")
        self.assertEqual(rooms[0]["at"], (20.0, 30.0))
        self.assertEqual(rooms[1]["area"], "")

    def test_bad_lines(self):
        with self.assertRaises(SystemExit):
            pa.parse_rooms("ห้องนอน 20,30\n")
        with self.assertRaises(SystemExit):
            pa.parse_rooms("ห้องนอน | 120,30\n")

    def test_room_colours(self):
        self.assertEqual(pa.room_colour("ห้องนอนใหญ่", 0), pa.room_colour("Bedroom 2", 5))
        self.assertNotEqual(pa.room_colour("ครัว", 0), pa.room_colour("ห้องน้ำ", 0))

    def test_floorplan_fills_each_room(self):
        from PIL import Image, ImageDraw

        with tempfile.TemporaryDirectory() as tmp:
            root, out = pathlib.Path(tmp) / "p", pathlib.Path(tmp) / "o"
            root.mkdir()
            out.mkdir()
            im = Image.new("L", (800, 500), 255)
            d = ImageDraw.Draw(im)
            d.rectangle((50, 50, 750, 450), outline=0, width=8)
            d.line((400, 50, 400, 450), fill=0, width=8)
            d.rectangle((396, 200, 404, 224), fill=255)  # a doorway
            im.save(root / "plan.png")
            (root / "rooms.txt").write_text(
                "A | 25,50 | 10\nB | 75,50 | 12\n", encoding="utf-8"
            )
            pa.floorplan(root, out)
            self.assertTrue((out / "floorplan.png").is_file())
            self.assertEqual(len((out / "rooms.csv").read_text().splitlines()), 3)
            (root / "rooms.txt").write_text("A | 25,50\nB | 30,50\n", encoding="utf-8")
            with self.assertRaises(SystemExit):  # two names in one room
                pa.floorplan(root, out)


class Pages(unittest.TestCase):
    def test_pages_and_layouts(self):
        pics = {"1.png", "2.png", "3.png"}
        title, pages = pa.parse_pages(
            "# T\npage: 1 2\n1.png\nsay: hi\n2.png\n3.png\n", pics, "s.txt"
        )
        self.assertEqual(title, "T")
        self.assertEqual(pages[0][0], [1, 2])
        self.assertEqual(len(pages[0][1]), 3)

    def test_layout_must_match(self):
        with self.assertRaises(SystemExit):
            pa.parse_pages("page: 2 2\n1.png\n2.png\n", {"1.png", "2.png"}, "s.txt")


class CutOut(unittest.TestCase):
    def test_plain_backdrop_goes(self):
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (100, 100), (240, 240, 240))
        ImageDraw.Draw(im).ellipse((30, 30, 70, 70), fill=(200, 30, 30))
        a = pa.cut_out(im).getchannel("A")
        self.assertEqual(a.getpixel((2, 2)), 0)
        self.assertEqual(a.getpixel((50, 50)), 255)


if __name__ == "__main__":
    unittest.main()
