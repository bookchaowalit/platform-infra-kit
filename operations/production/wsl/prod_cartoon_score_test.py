"""Tests for prod_cartoon_score.py: no GPU, no models, no media tools.

python3 operations/production/wsl/prod_cartoon_score_test.py
"""

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_cartoon_score as cs  # noqa: E402
import prod_hub  # noqa: E402
import prod_score as ps  # noqa: E402

HEAD = """[Script Info]
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Style: Big,Kanit,{size},&H00FFFFFF,&H00101010,&H80000000,1,1,9.1,3.1,2,77,77,300

[Events]
"""
HIGH = r"{\an8\pos(540,250)\1c&HFFFFFF&\fad(60,100)}"


def ass(*rows, size=124):
    return HEAD.format(size=size) + "".join(f"Dialogue: 0,{a},{b},Big,{t}\n" for a, b, t in rows)  # fmt: skip


class OnlyTheClip(unittest.TestCase):
    def files(self, *names):
        return [(pathlib.Path(n), ps.kind_of(pathlib.Path(n))) for n in names]

    def test_the_parts_of_the_clip_do_not_count(self):
        files = self.files("effects.wav", "music.wav", "x_master.mov", "x_stickman.mp4")
        got, left = cs.only_clip("stickman", files)
        self.assertEqual([f.name for f, _k in got], ["x_stickman.mp4"])
        self.assertEqual(len(left), 3)

    def test_a_draft_counts_when_there_is_no_full_clip(self):
        got, _ = cs.only_clip("stickman", self.files("music.wav", "x_animatic.mp4"))
        self.assertEqual([f.name for f, _k in got], ["x_animatic.mp4"])

    def test_no_clip_no_score(self):
        files = self.files("a1.wav", "colors.jpg")
        self.assertEqual(cs.only_clip("stickman", files)[0], [])

    def test_other_tools_keep_everything(self):
        files = self.files("a.wav", "b.mp4")
        self.assertEqual(cs.only_clip("dub", files), (files, []))

    def test_the_hand_over_does_not_ask_for_a_score_of_the_parts(self):
        row = {"file": "x.mp4", "kind": "video", "parts": {"tech": 5, "clear": 4}}
        score = {"score": 80, "left_out": ["music.wav"], "files": [row]}
        now = {"x.mp4": False, "music.wav": True}
        self.assertEqual(prod_hub.quality_level(score, False, now)[0][0], "L2")
        score["left_out"] = []
        self.assertEqual(prod_hub.quality_level(score, False, now)[0][0], "L1")


class Captions(unittest.TestCase):
    def one(self, words, until="0:00:04.00", **more):
        return cs.text_part(ass(("0:00:00.00", until, words), **more))

    def test_marks_and_spaces_are_not_letters(self):
        self.assertEqual(cs.letters("กี่ คน"), 3)

    def test_high_and_slow_is_best(self):
        self.assertEqual(self.one(HIGH + "มีกฎอยู่สิบข้อ")[:2], (5.0, []))

    def test_low_ones_lie_under_the_buttons_of_the_apps(self):
        got, notes, more = self.one(r"{\1c&HFFFFFF&}มีกฎ")
        self.assertEqual((got, more["under_buttons"]), (3.0, 1.0))
        self.assertIn("แอป", notes[0])

    def test_too_fast_and_too_small(self):
        got, notes, _ = self.one(HIGH + "ก" * 40, "0:00:01.00")
        self.assertEqual(got, 0.0)
        self.assertIn("ไม่ทัน", notes[0])
        self.assertIn("เล็ก", self.one(HIGH + "กฎ", size=30)[1][0])

    def test_numbers_that_run_are_not_read(self):
        self.assertIsNone(self.one(r"{\pos(540,134)\fs270}1,234", "0:00:00.05")[0])

    def test_no_captions(self):
        self.assertIsNone(cs.text_part("")[0])


class Parts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.job = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pictures_against_the_words(self):
        self.assertEqual(cs.measured(self.job, [], "passed")[0], {"seen": 5.0})
        for n in (1, 3, 12):
            bad, notes, _ = cs.measured(self.job, [], n)
            rest = {"tech": 5, "clear": 5, "light": 5, "text": 5}
            self.assertLess(ps.overall({**rest, **bad}), 70)
            self.assertIn(f"{n} จุด", notes[0])
        unknown, notes, _ = cs.measured(self.job, [], None)
        self.assertEqual(unknown, {})  # not known is not good: it is said
        self.assertIn("SEEN=1", notes[0])

    def test_not_looked_at_is_not_ready_to_post(self):
        self.assertEqual(cs.held(98, None), 74)
        self.assertEqual(cs.held(60, None), 60)
        self.assertEqual(cs.held(98, "passed"), 98)
        self.assertIsNone(cs.held(None, None))

    def test_a_story_that_cannot_be_read_was_not_looked_at(self):
        self.assertIsNone(cs.seen_state(self.job, {"PROJECT": "nothing"}))

    def test_what_the_look_said_of_this_very_story(self):
        try:
            import yaml  # noqa: F401 - the story is read with it
        except ImportError:
            self.skipTest("needs PyYAML")
        import prod_scene
        import prod_stickman_seen as seeing

        text = "shots:\n  s01: {say: hello, see: none}\n"
        (self.job / "stickman.yaml").write_text(text, encoding="utf-8")
        state = self.job / "state"
        state.mkdir()
        note = {"mark": seeing.mark(prod_scene.load_yaml(text, "stickman.yaml"))}
        note |= {"passed": True, "found": [], "error": ""}

        def now(**change):
            (state / "abc.json").write_text(json.dumps({**note, **change}))
            return cs.how(self.job, {"PROJECT": "abc"}, None)[1]

        with mock.patch.object(seeing, "STATE", state):
            self.assertEqual(now(), "passed")
            bad = [["s01", "x", True], ["s01", "y", True], ["", "z", False]]
            self.assertEqual(now(passed=False, found=bad), 2)
            self.assertIsNone(now(error="no answer"))
            self.assertIsNone(now(mark="another story"))
            # the project went on with another story: this clip keeps what was known
            (state / "abc.json").write_text(json.dumps({**note, "mark": "newer"}))
            was = cs.how(self.job, {"PROJECT": "abc"}, None)
            was[1] = "passed"
            self.assertEqual(cs.how(self.job, {"PROJECT": "abc"}, was), was)
            (self.job / "stickman.yaml").write_text(text + "# new", encoding="utf-8")
            self.assertIsNone(cs.how(self.job, {"PROJECT": "abc"}, was)[1])

    def test_an_old_score_learns_which_files_are_parts(self):
        clip, music = self.job / "x_photostory.mp4", self.job / "music.wav"
        clip.write_text("x")
        music.write_text("x")
        (self.job / "_job.env").write_text("setting=TOOL=photostory\n")
        rows = [{"file": n, "score": s, "parts": {}, "notes": []} for n, s in (("music.wav", 90), ("x_photostory.mp4", 60))]  # fmt: skip
        root = self.job.resolve()
        prints = ps.fingerprint([(root / r["file"], "") for r in rows])
        old = {"version": ps.VERSION, "ai": True, "job": "x", "score": 75, "files": rows, "fingerprint": prints}  # fmt: skip
        (self.job / "_score.json").write_text(json.dumps(old))
        with mock.patch.object(ps, "STORE", self.job / "store"), contextlib.redirect_stdout(io.StringIO()):  # fmt: skip
            ps.score_job(self.job)
        got = ps.last_score(self.job)
        self.assertEqual((got["score"], got["left_out"]), (60, ["music.wav"]))

    def test_dark_shots_are_named(self):
        pics = [("s01", None, 80), ("s02", None, 12)]
        parts, notes, _ = cs.measured(self.job, pics, "passed")
        self.assertEqual(parts["light"], 2.5)
        self.assertIn("s02", notes[0])
        self.assertNotIn("s01", notes[0])

    def test_unclear_shots_are_named(self):
        class Looker:
            def log_odds(self, img, _question):
                return img

        got, notes, _ = cs.clear(Looker(), [("s01", 3, 0), ("s02", -2, 0)], "?")
        self.assertEqual(got, 2.5)
        self.assertTrue(notes[0].endswith("s02"))

    def test_moments_without_a_story(self):
        got = [t for _n, t in cs.moments({}, 20)]
        self.assertEqual(len(got), 5)
        self.assertTrue(all(0 < t < 20 for t in got))

    def test_light_without_the_captions(self):
        try:
            import cv2  # noqa: F401 - spread needs it
            from PIL import Image
        except ImportError:
            self.skipTest("needs Pillow, NumPy and OpenCV")
        img = Image.new("RGB", (100, 200), (30, 30, 34))
        img.paste((255, 255, 255), (0, 20, 100, 60))  # the words
        self.assertGreater(cs.spread(img), 60)
        self.assertLess(cs.spread(img, [(0.1, 0.3)]), 2)

    def test_a_new_look_at_the_pictures_scores_again(self):
        prev = {"version": ps.VERSION, "ai": True, "fingerprint": [1]}
        prev["cartoon"] = [1, None]
        kept = ps.still_true(prev, [1], True, False, False, [1, None])
        self.assertIs(kept, prev)
        self.assertIsNone(ps.still_true(prev, [1], True, False, False, [1, "passed"]))


if __name__ == "__main__":
    unittest.main()
