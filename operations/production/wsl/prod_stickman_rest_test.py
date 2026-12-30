"""What prod ai stickman got last: HDR and cinema pictures, drawings made by hand, one recording cut into its
lines, a first look at the acting, and the kit to open a channel. No Blender and no model is needed."""

import datetime
import importlib.util
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from typing import ClassVar
from unittest import mock

import numpy as np
import prod_channel as channel
import prod_drawn as byhand
import prod_stickman as sm
import prod_stickman_cards as cards
import prod_stickman_cinema as cinema
import prod_stickman_takes as takes
import prod_stickman_watch as watch
from PIL import Image

HERE = pathlib.Path(".")
CV = importlib.util.find_spec("cv2") is not None


def story(shot, src=HERE, top=""):
    return sm.read_story(f"{top}\nshots:\n  s1: {{seconds: 3, {shot}}}\n", pathlib.Path(src))  # fmt: skip


class Bright(unittest.TestCase):
    def test_only_the_colours_of_a_caption_change(self):
        got = cinema.words(r"Style: Big,&H00FFFFFF" + "\n" + r"Dialogue: 0,,{\1c&HFFFFFF&}Use &HFFFFFF")  # fmt: skip
        self.assertEqual(got.count("&HFFFFFF"), 1)
        self.assertTrue(got.endswith("Use &HFFFFFF"))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not here")
    def test_a_change_through_white_is_no_brighter_than_white(self):
        graph = cards.joined([(0, "none"), (1, "white")], 24, "yuv420p10le")
        gray = ["-f", "lavfi", "-i", "color=gray:s=64x64:r=24:d=1"]
        r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", *gray, *gray, "-filter_complex_threads", "4", "-filter_complex", graph, "-map", "[clip]", "-f", "rawvideo", "-"],
                           capture_output=True, check=True)  # fmt: skip
        y = np.frombuffer(r.stdout, np.uint16).reshape(-1, 64 * 96)[:, :4096]
        self.assertEqual(len(y), 48)
        self.assertLess(y.max(), 580)
        self.assertGreater(y.mean(1).max(), y[0].mean() + 20)
        self.assertAlmostEqual(y[-1].mean(), y[0].mean(), delta=2)

    def test_the_curve_is_that_of_the_standard(self):
        self.assertAlmostEqual(cinema.pq(10000), 1, 6)
        self.assertAlmostEqual(cinema.pq(100), 0.508, 3)
        self.assertAlmostEqual(cinema.pq(203), 0.581, 3)

    def test_a_drawing_and_a_caption_get_the_same_colour(self):
        for c in ((255, 255, 255), (242, 124, 30), (0, 0, 0)):
            one = np.array(cinema.bright(c)) * 257
            for a, b in zip(one, cinema.brights(np.array([[c]], float))[0, 0]):
                self.assertLess(abs(a - b), 300)

    def test_white_of_a_cinema_is_even(self):
        x, y, z = cinema.xyz((1, 1, 1))
        for v in (x, y, z):
            self.assertTrue(0.7 < v <= 1, (x, y, z))


class Drawn(unittest.TestCase):
    def test_a_sheet_that_is_not_there_keeps_its_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = pathlib.Path(tmp, "a"), pathlib.Path(tmp, "b")
            a.mkdir()
            b.mkdir()
            (a / "x.png").write_bytes(b"")
            (b / "wave_9.jpg").write_bytes(b"mine")
            (b / "wave_099.png").write_bytes(b"mine")
            made = [(n, a / "x.png", Image.new("RGBA", (64, 64), (n, 0, 0, 255))) for n in (1, 3)]  # fmt: skip
            with mock.patch.object(byhand, "read", return_value=(made, [])), mock.patch("subprocess.run"), mock.patch.dict("os.environ", {"NAME": "wave"}):  # fmt: skip
                byhand.drawn(a, b)
                with self.assertRaises(SystemExit):
                    byhand.drawn(a, a)
            red = [Image.open(b / f"wave_{i:03d}.png").getpixel((0, 0))[0] for i in (1, 2, 3)]  # fmt: skip
            self.assertEqual(red, [1, 1, 3])
            for n in ("wave_9.jpg", "wave_099.png"):
                self.assertEqual((b / n).read_bytes(), b"mine")
            with mock.patch.object(byhand, "read", return_value=(made[:1], [])), mock.patch("subprocess.run"), mock.patch.dict("os.environ", {"NAME": "wave"}):  # fmt: skip
                byhand.drawn(a, b)
            self.assertEqual(sorted(f.name for f in b.glob("*.png")), ["wave_001.png", "wave_099.png"])  # fmt: skip

    def test_guides_of_a_shot_that_has_its_drawings(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGBA", (9, 16)).save(pathlib.Path(tmp, "star_001.png"))
            s = story("do: wave, drawn: {files: star, over: false}", tmp)
            with mock.patch.object(sm, "blender", return_value=[]) as made, mock.patch.object(byhand, "sheets"):  # fmt: skip
                sm.guides(s, "s1", pathlib.Path(tmp))
            self.assertIn("place", made.call_args[0][0])
            self.assertGreater(len(made.call_args[0][0]["only"]), 10)

    ROW: ClassVar = {"at": 0.5, "hold": 2, "loop": False}

    def test_which_drawing_is_seen(self):
        seen = [byhand.which(f, 10, self.ROW, 3) for f in range(1, 14)]
        self.assertEqual(seen, [None] * 5 + [0, 0, 1, 1, 2, 2, 2, 2])
        again = {**self.ROW, "loop": True}
        self.assertEqual(byhand.which(12, 10, again, 3), 0)
        self.assertIsNone(byhand.which(12, 10, again, 0))

    def test_the_story_finds_them_and_only_they_change_the_shot(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = sm.picture_of(story("do: wave", tmp), "s1")
            empty = sm.picture_of(story("do: wave, drawn: star", tmp), "s1")
            self.assertEqual(plain, empty)  # the guides are of the shot as it is
            for i in (1, 2, 10):
                Image.new("RGBA", (9, 16), (i, 0, 0, 255)).save(pathlib.Path(tmp, f"star_{i:03d}.png"))  # fmt: skip
            Image.new("RGBA", (9, 16)).save(pathlib.Path(tmp, "stars_001.png"))
            s = story("do: wave, drawn: star", tmp)
            self.assertEqual(len(s["shots"]["s1"]["drawn"]["found"]), 3)
            self.assertNotEqual(plain, sm.picture_of(s, "s1"))
            alone = story("do: wave, drawn: {files: star, over: false}", tmp)
            other = story("do: run, drawn: {files: star, over: false}", tmp)
            self.assertEqual(sm.picture_of(alone, "s1"), sm.picture_of(other, "s1"))

    def test_wrong_names_are_told(self):
        for bad in ("s1", "../x", "{files: a, hold: 0}", "{files: a, over: 1}", "{hold: 2}"):  # fmt: skip
            with self.assertRaises(SystemExit, msg=bad):
                story(f"do: stand, drawn: {bad}")

    @unittest.skipUnless(CV, "OpenCV is not here")
    def test_a_photo_of_a_sheet_comes_back_straight(self):
        import cv2

        size = (540, 960)
        page = np.full((byhand.PAGE[1], byhand.PAGE[0], 3), 255, np.uint8)
        box = byhand.box_of(size, byhand.PAGE)
        m = byhand.MARK
        for i, (x, y) in enumerate(byhand.corners_of(box)):
            page[y : y + m, x : x + m] = byhand.mark(i)[..., None]
        x, y = (byhand.PAGE[0] - m) // 2, box[3] + round(0.06 * byhand.DPI)
        page[y : y + m, x : x + m] = byhand.mark(byhand.FIRST + 7)[..., None]
        page[box[1] : box[3], box[0] : box[2]] = (255, 236, 219)  # the pale guide
        middle = ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
        cv2.circle(page, middle, 200, (20, 20, 20), 9, cv2.LINE_AA)
        h, w = page.shape[:2]
        turn = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
                                           np.float32([[90, 40], [w, 120], [w * 0.95, h], [30, h * 0.96]]))  # fmt: skip
        photo = cv2.warpPerspective(page, turn, (w + 60, h + 60), borderValue=(60, 80, 90))  # fmt: skip
        photo = (photo * np.linspace(0.6, 1, w + 60)[None, :, None]).astype(np.uint8)
        got, number = byhand.straight(photo, size)
        self.assertEqual(number, 7)
        out = byhand.cut_out(got)
        self.assertEqual(out[480, 270].tolist(), [255, 255, 255, 255])  # inside
        self.assertLess(
            out[30:200, 30:500, 3].max(), 40
        )  # the guide and the paper are gone
        ys, xs = np.nonzero(out[..., 3] > 128)
        self.assertLess(abs(xs.mean() - 270), 3)
        self.assertLess(abs(ys.mean() - 480), 3)


class Takes(unittest.TestCase):
    def test_the_same_words_of_two_go_in_the_order_of_the_story(self):
        got = takes.matched(["ขอบคุณครับ", "ไปกันเถอะ", "ขอบคุณครับ"], [(0, "ขอบคุณครับ"), (0, "ไปกันเถอะ"), (0, "ขอบคุณครับ")])  # fmt: skip
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 0, 1: 1, 2: 2})
        two = [
            "thank you very much",
            "the bus is waiting outside",
            "thank you very much",
        ]
        got = takes.matched(two, [(0, two[i]) for i in (0, 1, 2, 2)])
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 0, 1: 1, 2: 3})
        four = ["thank you very much", "thank you very much", "the bus is waiting outside", "thank you very much"]  # fmt: skip
        got = takes.matched(four, [(0, four[i]) for i in (0, 1, 2, 3, 3)])
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 0, 1: 1, 2: 2, 3: 4})
        alike = [f"please meet me at the old station at {x}" for x in ("five", "nine", "five")]  # fmt: skip
        got = takes.matched(alike, [(0, alike[0]), (0, alike[2])])
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 0, 2: 1})
        # one of another is read again at the end
        got = takes.matched(four, [(0, four[i]) for i in (0, 1, 2, 3, 2)])
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 0, 1: 1, 2: 4, 3: 3})
        doors = ["please open the front door", "please open the back door"]
        got = takes.matched(doors, [(0, "please open the door"), (0, doors[1])])
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 0, 1: 1})
        can = [f"i know you {x} make it to the station before the last train leaves" for x in ("can", "can't")]  # fmt: skip
        got = takes.matched(can, [(0, can[0]), (0, can[0])])
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 1})
        lamp = ["turn the kitchen light on", "turn the kitchen light off"]
        self.assertEqual(takes.of_another(1, lamp, "turn the kitchen lights on"), lamp[0])  # fmt: skip
        self.assertEqual(takes.of_another(0, lamp, "turn the kitchen lights on"), "")
        turned = ["one is for the road", "all of us went home", "nobody saw the dog"]
        got = takes.matched(turned, [(0, turned[2]), (0, turned[0]), (0, turned[1])])
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 1, 1: 2, 2: 0})
        near = ["we are going home", "we are going home", "we are going homes"]
        got = takes.matched(near, [(0, "we are going hom"), (0, "we are going hom"), (0, near[2])])  # fmt: skip
        self.assertEqual({i: x[0] for i, x in got.items()}, {0: 0, 1: 1, 2: 2})

    def test_a_line_read_in_its_time_still_fits(self):
        for asked, long in ((1, 1.0), (1.2, 1.0), (2, 1.0), (None, 1.0)):
            total = long + sum(takes.room(asked, long))
            self.assertLessEqual(total, asked or 9)
        self.assertEqual(takes.room(None, 1), (0.15, 0.2))

    def test_nothing_is_cut_to_another_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = {"shots": {"a": {"voice": "../x.wav", "say": "ไปกันเถอะ"}}}
            made, _words = takes.cut(data, tmp, pathlib.Path(tmp, "takes"))
            self.assertEqual(made, {})

    LINES: ClassVar = ["เป้าหมายปีใหม่ของต้น", "ลืมแปรงฟันไปวันหนึ่ง เธอเลิกแปรงเลยไหม", "วันต่อมาก็แปรงต่อ"]  # fmt: skip

    def test_pieces_between_the_silences(self):
        level = np.full(500, -60.0)
        level[50:100] = level[120:150] = level[300:360] = -20  # a short breath inside the first  # fmt: skip
        level[430:434] = -20  # a click
        got = takes.pieces(level)
        self.assertEqual(len(got), 2)
        self.assertAlmostEqual(got[0][0], 1.0, 2)
        self.assertAlmostEqual(got[0][1], 3.0, 2)
        self.assertEqual(takes.pieces(np.full(100, -70.0)), [])

    def test_the_last_reading_of_a_line_in_any_order(self):
        said = [(0, "วันต่อมาก็แปรงต่อ"), (0, "ลืมแปรงฟันไป"), (0, "เอาใหม่นะ"), (0, "ลืมแปรงฟันไปวันหนึ่ง"), (0, "เธอเลิกแปรงเลยไหม"), (1, "วันต่อมาก็แปรงต่อ")]  # fmt: skip
        got = takes.matched(self.LINES, said)
        self.assertNotIn(0, got)
        self.assertEqual(got[1][:2], (3, 4))
        self.assertEqual(got[2][:2], (5, 5))

    def test_one_piece_is_not_two_lines(self):
        got = takes.matched(["ไปกันเถอะ", "ไปกันเถอะ"], [(0, "ไปกันเถอะ")])
        self.assertEqual(len(got), 1)

    def test_what_is_wrong_with_a_recording(self):
        t = np.arange(16000 * 3) / 16000
        x = 0.3 * np.sin(t * 900) * (t > 1.5)
        level = 20 * np.log10(np.sqrt((x.reshape(-1, takes.STEP) ** 2).mean(1)) + 1e-6)
        self.assertEqual(takes.trouble(x, level, 1.6, 2.9), [])
        self.assertIn("เสียงแตก", takes.trouble(np.clip(x * 9, -1, 1), level, 1.6, 2.9)[0])  # fmt: skip

    def test_a_long_file_is_known_by_its_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in ("take.m4a", "Take-2.wav", "a1.wav", "take.txt"):
                pathlib.Path(tmp, n).write_bytes(b"")
            self.assertEqual([f.name for f in takes.files(tmp)], ["Take-2.wav", "take.m4a"])  # fmt: skip


class Watch(unittest.TestCase):
    def test_a_silent_shot_after_the_last_words_is_time_to_laugh(self):
        text = "shots:\n  a: {seconds: 2, talk: [{who: me, text: 'one', at: 0.1, seconds: 0.5}, {who: friend, text: 'two', at: 1.2, seconds: 0.7}]}\n"
        self.assertTrue(any("ตัดใน" in x for x in self.told(text)))
        self.assertFalse(any("ตัดใน" in x for x in self.told(text + "  b: {seconds: 2, do: shock}\n")))  # fmt: skip

    def told(self, text):
        spec = sm.read_story(text, HERE)
        begin, total = sm.starts(spec)
        return [str(w) for _n, w in watch.timing(spec, begin, total)]

    def test_long_stretches_and_a_hasty_end(self):
        got = self.told("shots:\n  a: {seconds: 9, do: stand}\n  b:\n    seconds: 4.4\n    talk:\n"
                        "      - {who: me, text: 'one two', at: 0.2, seconds: 2}\n      - {who: friend, text: 'three four', at: 2.2, seconds: 2}\n")  # fmt: skip
        self.assertTrue(any("ไม่มีอะไรใหม่" in x for x in got), got)
        self.assertTrue(any("คำแรกมาที่วินาที" in x for x in got), got)
        self.assertTrue(any("เว้นก่อนประโยคสุดท้าย" in x for x in got), got)
        self.assertTrue(any("ตัดใน" in x for x in got), got)

    def test_a_face_that_reads_as_another_feeling(self):
        usual = watch.USUAL
        odds = {m: usual[m] - 3 for m in (*watch.ALWAYS, "scared")}
        self.assertEqual(watch.read_as({**odds, "sad": usual["sad"] + 5}, "happy"), ("sad", True))  # fmt: skip
        self.assertEqual(watch.read_as({**odds, "shocked": usual["shocked"] + 5}, "scared"), ("shocked", False))  # fmt: skip
        self.assertEqual(set(usual), set(watch.colours.FEEL))

    def test_a_face_cut_by_the_edge_is_not_judged(self):
        im = Image.new("RGB", (400, 800))
        self.assertIsNone(watch.face(im, [-0.3, 0.1, 0.2, 0.3]))
        self.assertIsNotNone(watch.face(im, [0.3, 0.1, 0.7, 0.3]))

    def test_the_sheet_says_who_judges(self):
        text = watch.in_words([], [], {"turn": -1, "understood": "x"}, [], "จบ")
        self.assertIn("คนเป็นผู้ตัดสิน", text)
        self.assertIn("เดาได้", text)


class Channel(unittest.TestCase):
    def test_the_name_of_a_picture_and_where_to_sign_in(self):
        c = channel.read(self.TEXT.replace("series: kan", "picture: 'face  a.png'") + "platforms: [instagram, facebook, youtube]\n")  # fmt: skip
        self.assertEqual(c["picture"], "face  a.png")
        text = channel.steps(c)
        self.assertEqual(text.count("prod post auth meta"), 1)
        self.assertIn("prod post auth youtube", text)

    TEXT = "name: ช่อง\nabout: เล่าเรื่อง\nseries: kan\nhandles: ['@Kan.Story', 'a b']\nstart: 2027-01-05\nevery: 3\nfirst: [หนึ่ง, สอง]\nai_voice: true\n"  # fmt: skip

    def test_texts_are_counted(self):
        c = channel.read(self.TEXT)
        words, wrong = channel.texts(c)
        self.assertEqual(wrong, [])
        self.assertIn("@kan.story", words)
        self.assertNotIn("@a b", words)
        c = channel.read(self.TEXT.replace("เล่าเรื่อง", "ก" * 90))
        self.assertEqual([x.split(":")[0] for x in channel.texts(c)[1]], ["TikTok"])

    def test_steps_leave_the_accounts_to_the_owner(self):
        c = channel.read(self.TEXT)
        self.assertEqual(c["start"], datetime.date(2027, 1, 5))
        text = channel.steps(c)
        self.assertIn("ไม่สมัครบัญชี", text)
        self.assertIn("2027-01-08 19:00  สอง", text)
        self.assertIn("เสียงอัดจริง", text)

    def test_wrong_lines_are_told(self):
        for bad in ("name: x", self.TEXT + "picture: a.png\n", self.TEXT.replace("kan\n", "kan\ncolor: green\n"), self.TEXT.replace("2027-01-05", "soon"), self.TEXT + "platforms: [x]\n"):  # fmt: skip
            with self.assertRaises(SystemExit, msg=bad):
                channel.read(bad)

    def test_the_name_and_the_faces_are_where_every_screen_shows_them(self):
        one = Image.new("RGBA", (300, 700), (255, 0, 0, 255))
        label = Image.new("RGBA", (500, 100), (255, 255, 255, 255))
        c = {**channel.read(self.TEXT), "tagline": ""}
        with mock.patch("prod_stickman_cards.text_picture", return_value=label):
            im = channel.wide([one, one], c, lambda s: Image.new("RGB", s), channel.BANNER, channel.SEEN)  # fmt: skip
        red = np.asarray(im)[720, :, 0] > 0
        left, right = (2560 - channel.SEEN[0]) // 2, (2560 + channel.SEEN[0]) // 2
        self.assertTrue(red.any())
        self.assertFalse(red[: left - 1].any() or red[right + 1 :].any())


if __name__ == "__main__":
    unittest.main()
