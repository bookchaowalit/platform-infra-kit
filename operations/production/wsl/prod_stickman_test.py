"""Tests for prod_stickman.py and prod_stickman_moves.py: python3 prod_stickman_test.py

Reading stickman.yaml, how the body moves, what a change makes again, captions and sound.
Blender and ffmpeg are not started here; the self-test makes a real clip."""

import contextlib
import io
import math
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_stickman as sm  # noqa: E402
import prod_stickman_moves as moves  # noqa: E402

STORY = """
fps: 24
place: {kind: street, time: night}
music: {make: happy ukulele, bpm: 112}
shots:
  s01: {seconds: 2, do: walk, say: "สวัสดี"}
  s02:
    seconds: 3
    do: [{move: stand, hold: phone}, {at: 1, move: shock, hold: phone}]
    say: [{text: "หนึ่ง", to: 1}, {at: 1.5, text: "สอง", color: "#ffd030"}]
"""


def act(move, at=0.0, hold="none"):
    return {"at": at, "move": move, "mood": "calm", "hold": hold}


class MovesTest(unittest.TestCase):
    def test_every_move_keeps_the_feet_on_or_over_the_ground(self):
        for name in moves.MOVES:
            for i in range(120):
                p = moves.pose([act(name)], i / 24)
                for foot in p["feet"]:
                    self.assertGreaterEqual(foot[2], 0.049, name)
                self.assertTrue(0.2 < p["hip"] < 1.2, name)
                self.assertTrue(0.7 < p["stretch"] < 1.3, name)

    def test_a_change_of_move_does_not_jump(self):
        for a in moves.MOVES:
            for b in moves.MOVES:
                acts = [act(a), act(b, 1.0)]
                before, after = moves.pose(acts, 0.9999), moves.pose(acts, 1.0001)
                for k in ("hip", "lean", "nod", "go"):
                    self.assertAlmostEqual(before[k], after[k], 2, f"{a} {b} {k}")
                for k in ("hands", "feet"):
                    self.assertLess(math.dist(before[k][0], after[k][0]), 0.02, f"{a} {b} {k}")  # fmt: skip

    def test_a_change_during_a_change_does_not_jump(self):
        acts = [act("wave"), act("stand", 1.0), act("shock", 1.08)]
        for i in range(47):
            a, b = moves.pose(acts, i / 24), moves.pose(acts, (i + 1) / 24)
            self.assertLess(math.dist(a["hands"][0], b["hands"][0]), 0.45, i)
        a, b = moves.pose(acts, 1.0799), moves.pose(acts, 1.0801)
        self.assertLess(math.dist(a["hands"][0], b["hands"][0]), 0.02)

    def test_only_walking_and_running_travel(self):
        acts = [act("walk"), act("stand", 2.0), act("run", 3.0)]
        self.assertAlmostEqual(moves.travelled(acts, 2.5), 2 * moves.SPEED["walk"])
        far = 2 * moves.SPEED["walk"] + moves.SPEED["run"]
        self.assertAlmostEqual(moves.travelled(acts, 4.0), far)

    def test_a_held_phone_stays_up_through_the_next_move(self):
        acts = [act("stand", hold="phone"), act("shock", 1.0, "phone")]
        for t in (0.8, 1.05, 1.15, 1.3):
            p = moves.pose(acts, t)
            self.assertEqual(p["hold"], "phone")
            self.assertGreater(p["hands"][1][2], 0.9, t)


class StoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = pathlib.Path(tmp.name, "ep1")
        self.src.mkdir()

    def read(self, text=STORY):
        return sm.read_story(text, self.src)

    def fails(self, text, words):
        with self.assertRaises(SystemExit) as e:
            self.read(text)
        self.assertIn(words, str(e.exception))

    def test_reads_moves_moods_and_words(self):
        spec = self.read()
        self.assertEqual(spec["size"], [1080, 1920])
        first, second = spec["shots"]["s01"], spec["shots"]["s02"]
        self.assertEqual(first["do"][0]["mood"], "happy")  # what fits walking
        self.assertEqual(second["do"][1]["mood"], "shocked")
        self.assertEqual(first["say"][0]["to"], 2)
        self.assertEqual(second["say"][1]["color"], [255, 208, 48])

    def test_mistakes_are_named(self):
        shot = "shots: {{s01: {{seconds: 2, {}}}}}".format
        self.fails("shots: {}", "at least one")
        self.fails(shot("do: fly"), "shots.s01.do.move")
        self.fails(shot("mood: bored"), "mood")
        self.fails(shot("camera: top"), "camera")
        self.fails(shot("doo: walk"), "no setting")
        self.fails(shot("do: [{move: stand}, {move: sit}]"), "at:")
        self.fails(shot("do: [{move: stand}, {at: 5, move: sit}]"), "0 to 2")
        self.fails(shot("say: [{text: a, to: 2}, {at: 1, text: b}]"), "not over the next one")  # fmt: skip
        self.fails("shots: {s01: {do: walk}}", "seconds")
        self.fails(shot("voice: ../secret.wav"), "pushed sound file")
        self.fails(shot("voice: gone.wav"), "push it first")
        self.fails("music: {bpm: 90}\n" + shot("do: sit"), "music")
        self.fails("shots: {" + ", ".join(f"s{i}: {{seconds: 50}}" for i in range(4)) + "}", "3 minutes")  # fmt: skip

    def test_nobody_runs_off_the_end_of_the_place(self):
        self.fails(
            "shots: {s01: {seconds: 30, do: run, at: 12}}", "the street ends at 26"
        )
        self.read("shots: {s01: {seconds: 8, do: run}}")

    def test_limits_a_review_found(self):
        self.read("shots: {s01: {seconds: 4, do: run, at: 12, place: {kind: room}}}")
        close = "shots: {s01: {seconds: 2, do: [{move: stand}, {at: 0.05, move: sit}]}}"
        self.fails(close, "0.1 s later")
        (self.src / "v.wav").write_bytes(b"x")
        with mock.patch.object(sm, "length_of", return_value=1.04):
            self.fails("shots: {s01: {seconds: 1, voice: v.wav}}", "longer than")

    def test_frames_cover_all_the_seconds(self):
        self.assertEqual(sm.frames_of({"seconds": 1.12}, 4), 5)
        self.assertEqual(sm.frames_of({"seconds": 2.5}, 24), 60)
        self.assertEqual(sm.looks(2), [0, 1])
        self.assertEqual(sm.looks(60), [9, 30, 50])

    def test_a_voice_sets_the_length(self):
        (self.src / "v.wav").write_bytes(b"x")
        with mock.patch.object(sm, "length_of", return_value=2.4):
            spec = self.read("shots: {s01: {voice: v.wav}}")
            self.assertEqual(spec["shots"]["s01"]["seconds"], 2.7)
            self.fails("shots: {s01: {seconds: 1, voice: v.wav}}", "longer than")

    def changed(self, old, new):
        self.assertIn(old, STORY)
        a, b = sm.keys_of(self.read()), sm.keys_of(self.read(STORY.replace(old, new)))
        return {k for k in b if a.get(k) != b[k]}

    def test_only_what_a_change_touches_is_made_again(self):
        self.assertEqual(self.changed("สวัสดี", "ลาก่อน"), set())
        self.assertEqual(self.changed("bpm: 112", "bpm: 90"), {"music"})
        self.assertEqual(self.changed("do: walk", "do: run"), {"shots/s01"})
        self.assertEqual(self.changed("time: night", "time: day"), {"shots/s01", "shots/s02"})  # fmt: skip

    def test_captions_have_the_time_of_the_whole_clip(self):
        text = sm.captions(self.read(), lambda s, _size, _w: [s])
        rows = [x for x in text.splitlines() if x.startswith("Dialogue")]
        self.assertEqual(len(rows), 3)
        self.assertIn("0:00:03.50,0:00:05.00", rows[2])  # 2 s of s01 before it
        self.assertIn("&H30D0FF&", rows[2])  # blue, green, red
        self.assertTrue(rows[0].endswith("}สวัสดี"))

    def test_words_cannot_carry_caption_commands(self):
        text = sm.captions(self.read(STORY.replace("สวัสดี", "{b1}ก")), lambda s, _size, _w: [s])  # fmt: skip
        self.assertIn("(b1)ก", text)

    def test_a_long_thai_line_breaks_between_words(self):
        try:
            import pythainlp  # noqa: F401
            from PIL import features

            import prod_layout  # noqa: F401
        except ImportError:
            self.skipTest("needs Pillow and pythainlp")
        font = pathlib.Path.home() / ".cache/prod/models/fonts/kanit/Kanit-Bold.ttf"
        if not font.is_file() or not features.check("raqm"):
            self.skipTest("needs the Kanit font and raqm")
        words = "พรุ่งนี้วันหยุดแล้วจะนอนให้เต็มที่ทั้งวันเลย"
        lines = sm.thai_wrap(words, 124, 900)
        self.assertGreater(len(lines), 1)
        self.assertEqual("".join(lines), words)
        self.assertEqual(sm.thai_wrap("วันหยุด", 124, 900), ["วันหยุด"])

    def test_music_goes_down_under_a_voice(self):
        spec = self.read()
        self.assertNotIn("sidechaincompress", sm.sound_graph(spec, "music.wav", -14)[1])
        spec["shots"]["s02"]["voice"] = "v.wav"
        inputs, graph = sm.sound_graph(spec, "music.wav", -14)
        self.assertEqual(inputs, ["v.wav", "music.wav"])
        self.assertIn("adelay=2000", graph)
        self.assertIn("sidechaincompress", graph)
        spec["music"] = None
        self.assertEqual(sm.sound_graph(self.read("shots: {s01: {seconds: 1}}"), None, -14), ([], ""))  # fmt: skip

    def test_a_second_run_renders_only_the_changed_shot(self):
        made = []

        def shot(_spec, name, out):
            made.append(name)
            (out / "shots").mkdir(exist_ok=True)
            (out / f"shots/{name}.mp4").write_text(name)
            return [f"shots/{name}.mp4"], {}

        def music(_spec, _src, out):
            made.append("music")
            (out / "music.wav").write_text("m")
            return ["music.wav"], {}

        job = self.src.parent / "job"
        with (
            mock.patch.object(sm, "make_shot", shot),
            mock.patch.object(sm, "make_music", music),
            mock.patch.object(sm, "finish"),
            mock.patch.object(sm, "thai_wrap", lambda s, _size, _w: [s]),
            mock.patch.object(sm, "BLENDER", self.src),
            mock.patch.dict(sys.modules, {"prod_ai": mock.Mock(env_lufs=lambda: -14)}),
            mock.patch.dict(os.environ, {"PREVIEW": "0", "FORCE": "0", "SAMPLES": "", "QUALITY": ""}),
            contextlib.redirect_stdout(io.StringIO()),
        ):  # fmt: skip
            (self.src / "stickman.yaml").write_text(STORY, encoding="utf-8")
            sm.stickman(self.src, job / "v001")
            self.assertEqual(made, ["music", "s01", "s02"])
            made.clear()
            (self.src / "stickman.yaml").write_text(STORY.replace("do: walk", "do: wave"), encoding="utf-8")  # fmt: skip
            sm.stickman(self.src, job / "v002")
            self.assertEqual(made, ["s01"])
            self.assertEqual((job / "v002/shots/s02.mp4").read_text(), "s02")
        self.assertIn("2 kept", (job / "v002/stickman.txt").read_text())


if __name__ == "__main__":
    unittest.main()
