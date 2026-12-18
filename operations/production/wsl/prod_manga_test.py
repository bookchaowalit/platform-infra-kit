"""Tests for prod_manga.py without the GPU: reading the model's answers,
manga.txt, wiping and setting the Thai.

python3 -m unittest prod_manga_test"""

import pathlib
import sys
import tempfile
import unittest
import zipfile

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
import prod_manga as pm  # noqa: E402


class ParseTest(unittest.TestCase):
    def test_boxes_from_the_0_1000_grid(self):
        a = '```json\n[{"bbox_2d": [100, 200, 300, 400], "text": "おはよう\\n先生", "kind": "bubble"}]\n```'
        self.assertEqual(pm.parse_read(a, 1000, 2000), [(100, 400, 300, 800, "おはよう 先生")])

    def test_sfx_left_out_unless_asked(self):
        a = '[{"bbox_2d": [0,0,500,500], "text": "ドン", "kind": "sfx"}]'
        self.assertEqual(pm.parse_read(a, 100, 100), [])
        self.assertEqual(len(pm.parse_read(a, 100, 100, sfx=True)), 1)

    def test_cut_off_answer_keeps_whole_items(self):
        a = '[{"bbox_2d": [10, 10, 50, 50], "text": "a", "kind": "bubble"}, {"bbox_2d": [60, 6'
        self.assertEqual(pm.parse_read(a, 1000, 1000), [(10, 10, 50, 50, "a")])

    def test_rubbish(self):
        self.assertEqual(pm.parse_read("no text here", 10, 10), [])
        self.assertEqual(pm.parse_read('[{"bbox_2d": [1,2], "text": "x"}]', 10, 10), [])

    def test_numbered(self):
        self.assertEqual(pm.parse_numbered('{"1": " สวัสดี ", "3": "x", "2": ""}', 2), {1: "สวัสดี"})


class TxtTest(unittest.TestCase):
    def test_round_trip_and_pipes(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "manga.txt"
            pm.write_txt(p, [("001.jpg", (1, 2, 3, 4), "a | b", "ก | ข"), ("002.jpg", (5, 6, 7, 8), "c", "")])
            got = pm.read_txt(p)
            self.assertEqual(got["001.jpg"], [(1, 2, 3, 4, "a ｜ b", "ก ｜ ข")])
            self.assertEqual(got["002.jpg"], [(5, 6, 7, 8, "c", "")])


class SetTest(unittest.TestCase):
    def test_wrap_keeps_thai_marks_whole(self):
        words = pm.re.findall(r".[ัิ-ฺ็-๎]*", "ที่นี่")
        self.assertEqual("".join(words), "ที่นี่")
        self.assertTrue(all(not ("ั" <= w[0] <= "๎" and w[0] not in "เแโใไๆ") for w in words))

    def test_printable(self):
        self.assertEqual(pm.printable("มาสายแล้ว… ต้องรีบ！ 先生"), "มาสายแล้ว... ต้องรีบ!")

    def test_bubble_wipe_keeps_outline_and_art(self):
        import numpy as np
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (400, 300), (120, 140, 160))
        d = ImageDraw.Draw(img)
        d.ellipse((20, 20, 380, 280), fill="white", outline="black", width=4)
        d.rectangle((180, 120, 220, 180), fill="black")
        a = np.array(img)
        kind = pm.wipe(a, (20, 20, 380, 280))[0]
        self.assertEqual(kind, "bubble")
        self.assertTrue((a[130:170, 190:210] > 240).all())  # letters gone
        self.assertEqual(tuple(a[25, 25]), (120, 140, 160))  # art in the corner kept
        self.assertTrue((a[150, 18:26] < 60).any())  # outline kept

    def test_page_through(self):
        import numpy as np
        from PIL import Image, ImageDraw

        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            img = Image.new("RGB", (600, 800), (120, 140, 160))
            draw = ImageDraw.Draw(img)
            draw.ellipse((100, 100, 500, 400), fill="white", outline="black", width=4)
            draw.rectangle((280, 180, 320, 320), fill="black")  # "letters"
            img.save(d / "001.png")
            font = pm.font_file(d)
            pm.render(d / "001.png", [(270, 170, 330, 330, "x", "สวัสดีครับ คุณครู")], d / "001_th.png", font, 14)
            out = np.array(Image.open(d / "001_th.png"))
            self.assertEqual(out.shape, (800, 600, 3))
            self.assertTrue((out[150:350, 150:450] < 60).any())  # Thai was set
            self.assertTrue((out[200:300, 295:305] > 200).mean() > 0.3)  # old block mostly gone
            files = pm.pages(d, d)
            self.assertEqual([f.name for f in files], ["001.png"])  # _th output not read back
            cbz = pm.write_cbz(d, [d / "001_th.png"], "t")
            self.assertEqual(zipfile.ZipFile(cbz).namelist(), ["0001.png"])
            pm.write_reader(d, [d / "001_th.png"], "t")
            self.assertIn('src="001_th.png"', (d / "reader.html").read_text())


if __name__ == "__main__":
    unittest.main()
