"""Tests for prod_photostory.py: python3 prod_photostory_test.py

Reading photostory.yaml, what a change makes again, which take is used, captions and the ffmpeg
graph. No model and no ffmpeg is started here; the self-test makes a real clip."""

import contextlib
import io
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_photostory as ph  # noqa: E402
import prod_stickman as sm  # noqa: E402

STORY = """
style: documentary
shots:
  s01: {seconds: 4, picture: a player on a muddy pitch, say: "สวัสดี"}
  s02: {seconds: 3, file: boots.jpg, move: left}
  s03: {seconds: 4, picture: a roaring crowd, say: [{text: "หนึ่ง", to: 1}, {at: 1.5, text: "สอง", color: "#ffd030"}]}
"""


class PhotostoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = pathlib.Path(tmp.name, "ep1")
        self.src.mkdir()
        (self.src / "boots.jpg").write_bytes(b"boots")

    def read(self, text=STORY):
        return ph.read_story(text, self.src)

    def fails(self, text, words):
        with self.assertRaises(SystemExit) as e:
            self.read(text)
        self.assertIn(words, str(e.exception))

    def test_a_style_fills_in_the_rest(self):
        spec = self.read()
        self.assertEqual((spec["size"], spec["fps"], spec["bw"]), ([1080, 1920], 30, True))  # fmt: skip
        self.assertIn("documentary", spec["music"]["make"])
        self.assertEqual(spec["shots"]["s01"]["move"], "push")
        dark = self.read(STORY.replace("documentary", "mystery"))
        self.assertFalse(dark["bw"])
        self.assertIn("horror", dark["music"]["make"])
        self.assertIsNone(self.read("music: none\n" + STORY)["music"])

    def test_a_colour_look_is_not_made_grey(self):
        spec = self.read("look: 1970s colour film photograph\n" + STORY)
        self.assertFalse(spec["bw"])
        self.assertNotIn("color", ph.negative(spec).split(", "))
        self.assertIn("color", ph.negative(self.read()).split(", "))
        self.assertTrue(self.read("look: a colour plate\nbw: true\n" + STORY)["bw"])

    def test_mistakes_are_named(self):
        shot = "style: mystery\nshots: {{s01: {{seconds: 2, {}}}}}".format
        self.fails(STORY.replace("documentary", "comedy"), "style: documentary, mystery")  # fmt: skip
        self.fails("shots: {}", "style")
        self.fails("style: mystery\nshots: {}", "at least one")
        self.fails(shot("say: a"), "picture: what to draw")
        self.fails(shot("picture: a, file: boots.jpg"), "picture: what to draw")
        self.fails(shot("file: gone.jpg"), "push it first")
        self.fails(shot("file: ../boots.jpg"), "pushed picture")
        self.fails(shot("file: boots.jpg, pick: 1"), "only for a picture that is drawn")
        self.fails(shot("picture: a, pick: 3"), "pick")
        self.fails(shot("picture: a, takes: 1.5"), "whole number")
        self.fails(shot("picture: a, move: spin"), "move")
        self.fails(shot("picture: a, colour: red"), "no setting")
        self.fails("style: mystery\nshots: {../x: {seconds: 2, picture: a}}", "letters, digits")  # fmt: skip
        many = ", ".join(f"s{i}: {{seconds: 25, picture: a}}" for i in range(8))
        self.fails(f"style: mystery\nshots: {{{many}}}", "3 minutes")

    def test_limits_a_review_found(self):
        self.fails("fps: 1\n" + STORY, "fps")
        self.fails("size: 4096x64\n" + STORY, "three times")
        grade = ph.picture_graph(self.read("bw: true\n" + STORY.replace("documentary", "mystery")))  # fmt: skip
        self.assertLess(grade.index("colorbalance"), grade.index("hue=s=0"))
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("needs Pillow")
        with self.assertRaises(SystemExit) as e:
            ph.check_files(self.read(), self.src)
        self.assertIn("boots.jpg is not a picture", str(e.exception))

    def changed(self, old, new):
        self.assertIn(old, STORY)
        a, b = ph.keys_of(self.read()), ph.keys_of(self.read(STORY.replace(old, new)))
        return {k for k in b if a.get(k) != b[k]}

    def test_only_what_a_change_touches_is_made_again(self):
        self.assertEqual(self.changed("สวัสดี", "ลาก่อน"), set())
        self.assertEqual(self.changed("a roaring crowd", "rain"), {"pictures/s03_1", "pictures/s03_2"})  # fmt: skip
        self.assertEqual(self.changed("a roaring crowd,", "a roaring crowd, takes: 3,"), {"pictures/s03_3"})  # fmt: skip
        self.assertEqual(self.changed("a roaring crowd,", "a roaring crowd, pick: 2,"), set())  # fmt: skip
        self.assertEqual(self.changed("  s01:", "  s00: {seconds: 1, file: boots.jpg}\n  s01:"), set())  # fmt: skip
        self.assertEqual(self.changed("style: documentary", "style: documentary\nmusic: {make: a flute}"), {"music"})  # fmt: skip

    def test_a_shot_is_made_again_for_its_picture_move_and_length(self):
        def key(text=STORY, picture="p"):
            return ph.shot_key(self.read(text), "s02", picture)

        self.assertEqual(key(), key(STORY.replace("สวัสดี", "ลาก่อน")))
        for other in (key(picture="q"), key(STORY.replace("left", "right")), key(STORY.replace("seconds: 3", "seconds: 3.5"))):  # fmt: skip
            self.assertNotEqual(key(), other)

    def test_the_best_take_is_used_unless_one_is_picked(self):
        parts = {"pictures/s01_1": {"mark": 3.1}, "pictures/s01_2": {"mark": 3.9}}
        self.assertEqual(ph.chosen(self.read(), "s01", parts), 2)
        parts["pictures/s01_1"]["mark"] = 3.9
        self.assertEqual(ph.chosen(self.read(), "s01", parts), 1)
        self.assertEqual(ph.chosen(self.read(), "s01", {k: {} for k in parts}), 1)
        picked = self.read(STORY.replace("muddy pitch,", "muddy pitch, pick: 2,"))
        self.assertEqual(ph.chosen(picked, "s01", parts), 2)

    def test_the_drawn_shape_is_near_the_clips(self):
        self.assertEqual(ph.drawn_size([1080, 1920]), (768, 1344))
        self.assertEqual(ph.drawn_size([1920, 1080]), (1344, 768))
        self.assertEqual(ph.drawn_size([1080, 1080]), (1024, 1024))

    def test_captions_have_the_time_of_the_whole_clip(self):
        text = ph.captions(self.read("label: ภาพ{จำลอง}\n" + STORY), lambda s, _z, _w: [s])  # fmt: skip
        rows = [x for x in text.splitlines() if x.startswith("Dialogue")]
        self.assertEqual(len(rows), 4)
        self.assertIn("0:00:00.00,0:00:11.00,Label,ภาพ(จำลอง)", rows[0])
        self.assertIn("0:00:08.50,0:00:11.00", rows[3])
        self.assertIn("&H30D0FF&", rows[3])

    def test_shots_fade_without_moving_the_words(self):
        graph = ph.picture_graph(self.read())
        self.assertIn("[s0][s1]xfade=fade:duration=0.4000:offset=4.0000[x1]", graph)
        self.assertIn("[x1][s2]xfade=fade:duration=0.4000:offset=7.0000[x2]", graph)
        self.assertIn("hue=s=0", graph)
        cuts = ph.picture_graph(self.read("fade: 0\n" + STORY))
        self.assertNotIn("xfade", cuts)
        self.assertIn("[s0][s1][s2]concat=n=3", cuts)
        self.assertIn("trim=end_frame=120", cuts)
        one = ph.picture_graph(self.read("style: mystery\nshots: {a: {seconds: 2, file: boots.jpg}}"))  # fmt: skip
        self.assertIn("[s0]setsar=1", one)
        self.assertNotIn("hue=s=0", one)

    def test_a_second_run_draws_and_moves_only_what_changed(self):
        drawn, moved = [], []

        def draw(_self, name, take, out):
            drawn.append(f"{name}_{take}")
            (out / "pictures").mkdir(exist_ok=True)
            (out / f"pictures/{name}_{take}.png").write_bytes(f"{name}{take}".encode())
            return [f"pictures/{name}_{take}.png"], {"english": "x"}

        def shot(_spec, name, _picture, out):
            moved.append(name)
            (out / "shots").mkdir(exist_ok=True)
            (out / f"shots/{name}.mp4").write_bytes(name.encode())
            return [f"shots/{name}.mp4"], {}

        def judge(job, _spec, _out):
            for p, v in job.parts.items():
                v.setdefault("mark", 2 if p.endswith("_2") else 1)

        def run(version, text, **env):
            drawn.clear()
            moved.clear()
            (self.src / "photostory.yaml").write_text(text, encoding="utf-8")
            out = self.src.parent / version
            with contextlib.ExitStack() as s:
                for name, fake in (("make_shot", shot), ("judge", judge), ("check_files", mock.Mock()), ("sheet", mock.Mock()), ("finish", mock.Mock())):  # fmt: skip
                    s.enter_context(mock.patch.object(ph, name, fake))
                s.enter_context(mock.patch.object(ph.Painter, "draw", draw))
                s.enter_context(mock.patch.object(sm, "thai_wrap", lambda t, _s, _w: [t]))  # fmt: skip
                s.enter_context(mock.patch.dict(os.environ, env))
                s.enter_context(contextlib.redirect_stdout(io.StringIO()))
                ph.photostory(self.src, out)
            return out

        story = "music: none\n" + STORY
        run("v001", story, PREVIEW="1")
        self.assertEqual((drawn, moved), (["s01_1", "s01_2", "s03_1", "s03_2"], []))
        out = run("v002", story)
        self.assertEqual((drawn, moved), ([], ["s01", "s02", "s03"]))
        self.assertIn("not real photographs: s01: s01_2.png", (out / "photostory.txt").read_text(encoding="utf-8"))  # fmt: skip
        self.assertIn("  s03: x", (out / "photostory.txt").read_text(encoding="utf-8"))  # fmt: skip
        run("v003", story.replace("สวัสดี", "ลาก่อน"))
        self.assertEqual((drawn, moved), ([], []))
        run("v004", story.replace("muddy pitch,", "muddy pitch, pick: 1,"))
        self.assertEqual((drawn, moved), ([], ["s01"]))


if __name__ == "__main__":
    unittest.main()
