"""Tests for prod_stickman.py and prod_stickman_moves.py: python3 prod_stickman_test.py

Reading stickman.yaml, how the body moves, what a change makes again, captions and sound.
Blender and ffmpeg are not started here; the self-test makes a real clip."""

import contextlib
import importlib
import io
import itertools
import json
import math
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_stickman as sm  # noqa: E402
import prod_stickman_body as bodies  # noqa: E402
import prod_stickman_cards as cards  # noqa: E402
import prod_stickman_chart as charts  # noqa: E402
import prod_stickman_city as city  # noqa: E402
import prod_stickman_crowd as people  # noqa: E402
import prod_stickman_feel as feel  # noqa: E402
import prod_stickman_looks as wardrobe  # noqa: E402
import prod_stickman_manner as manner  # noqa: E402
import prod_stickman_map as atlas  # noqa: E402
import prod_stickman_moves as moves  # noqa: E402
import prod_stickman_pet as pets  # noqa: E402
import prod_stickman_ride as rides  # noqa: E402
import prod_stickman_sounds as effects  # noqa: E402
import prod_stickman_talk as talk  # noqa: E402
import prod_stickman_voice as voices  # noqa: E402
import prod_stickman_words as writing  # noqa: E402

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
                self.assertTrue(0.12 < p["hip"] < 1.2, name)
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

    def test_the_eyes_blink_and_shut_in_sleep(self):
        lids = [moves.pose([act("stand")], i / 24)["lid"] for i in range(24 * 12)]
        blinks = sum(a < 0.5 <= b for a, b in itertools.pairwise(lids))
        self.assertTrue(3 <= blinks <= 6, blinks)
        self.assertLess(sum(x > 0.1 for x in lids), 24 * 12 * 0.08)
        self.assertEqual(moves.pose([act("sleep")], 1.5)["lid"], 1)

    def test_a_thing_is_there_when_the_hand_has_it(self):
        acts = [act("stand"), act("take", 1.0, "bag"), act("walk", 2.0, "bag")]
        held = [moves.pose(acts, t)["hold"] for t in (0.5, 1.2, 1.6, 2.5)]
        self.assertEqual(held, ["none", "none", "bag", "bag"])
        twice = [act("take", 0, "money"), act("take", 0.2, "money")]
        self.assertEqual([moves.pose(twice, t)["hold"] for t in (0.3, 0.7)], ["none", "money"])  # fmt: skip

    def test_furniture_comes_with_the_move(self):
        self.assertEqual(moves.pose([act("type")], 0.0)["grown"], 1.0)
        acts = [act("stand"), act("sleep", 1.0)]
        self.assertEqual(moves.pose(acts, 0.9)["seat"], "none")
        self.assertEqual(moves.pose(acts, 1.0)["seat"], "bed")
        self.assertLess(moves.pose(acts, 1.0)["grown"], 0.1)
        self.assertEqual(moves.pose(acts, 1.5)["grown"], 1.0)
        up = [act("sleep"), act("stand", 1.0)]
        self.assertEqual(
            (moves.pose(up, 1.05)["seat"], moves.pose(up, 1.05)["grown"]), ("bed", 1)
        )
        self.assertEqual(moves.pose(up, 1.5)["seat"], "none")
        self.assertEqual(moves.pose([*up, act("think", 1.12)], 1.14)["seat"], "bed")

    def test_two_hands_carry_a_box(self):
        left, right = moves.pose([act("walk", 0, "box")], 1.0)["hands"]
        self.assertAlmostEqual(left[1], -right[1], 5)
        self.assertAlmostEqual(left[2], right[2], 5)
        for hold, half in moves.BOTH.items():
            for move in set(moves.MOVES) - set(moves.BUSY):
                for t in (0.8, 1.3, 2.0):
                    left, right = moves.pose([act(move, 0, hold)], t)["hands"]
                    self.assertAlmostEqual(
                        math.dist(left, right), 2 * half, 5, f"{move} {hold}"
                    )

    def test_the_mouth_opens_with_the_sound_and_rests_in_its_mood(self):
        shapes = [(0, 0)] * 24 + [(0.9, 0.1)] * 6 + [(0, 0)] * 2 + [(0.3, -0.9)] * 6 + [(0, 0)] * 24  # fmt: skip
        track = moves.lip_track(shapes, 24)
        self.assertEqual(len(track), len(shapes))
        happy = moves.MOODS["happy"][3]
        self.assertEqual(moves.spoken(happy, track[0]), happy)  # long before a word
        self.assertEqual(moves.spoken(happy, track[-1]), happy)
        a, shut, u = (moves.spoken(happy, track[i]) for i in (26, 30, 35))
        self.assertGreater(a[1], 1.1)
        self.assertLess(
            shut[1], 0.6 * a[1]
        )  # lips meet between two words, no smile in between
        self.assertLess(u[0], 0.8 * a[0])  # an u is narrow
        for x, y in itertools.pairwise(moves.spoken(happy, m) for m in track):
            self.assertLess(abs(x[1] - y[1]), 0.65)
        self.assertEqual(moves.lip_track([(0, 0)] * 3, 24), [[0, 0, 0]] * 3)

    def test_a_voice_takes_the_mouth_of_talking_over(self):
        silent = [{**act("talk"), "voiced": True}]
        self.assertEqual(len({tuple(moves.pose(silent, i / 24)["mouth"]) for i in range(48)}), 1)  # fmt: skip
        self.assertGreater(len({tuple(moves.pose([act("talk")], i / 24)["mouth"]) for i in range(48)}), 9)  # fmt: skip


class Story(unittest.TestCase):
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


class StoryTest(Story):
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
        self.fails(shot("mood: hungry"), "mood")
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

    @mock.patch.object(sm, "length_of", return_value=1.0)
    def test_things_signs_and_sounds_are_read(self, _long):
        (self.src / "own.wav").write_bytes(b"x")
        s = self.read("""
sounds: off
shots:
  s01: {seconds: 2, do: drink, zoom: 1, sound: [{at: 1, play: cash}, own.wav]}
  s02: {seconds: 2, do: cry, hold: sign, sign: "ลดราคา"}
  s03: {seconds: 2, do: [stand, {at: 1, move: sleep}]}
""")
        one, two, three = s["shots"].values()
        self.assertEqual(
            (s["sounds"], one["do"][0]["hold"], one["zoom"]), ("off", "cup", 1)
        )
        self.assertEqual([x[:2] for x in one["sound"]], [[1, "cash"], [0, "own.wav"]])
        self.assertEqual((two["sign"], two["do"][0]["fx"]), ("ลดราคา", "tears"))
        self.assertEqual([a["fx"] for a in three["do"]], ["none", "zzz"])
        for text, why in (("hold: sign", "sign"), ("sign: hey", "nobody holds"), ("sound: bang", "play"),
                          ("sound: no.wav", "push it"), ("zoom: 9", "zoom"), ("fx: fire", "fx")):  # fmt: skip
            self.fails(f"shots: {{s01: {{seconds: 2, {text}}}}}", why)
        self.fails("shots: {s01: {seconds: 2, do: type, hold: box}}", "needs the hands")
        self.fails("shots: {s01: {seconds: 1, zoom: 0.99}}", "zoom")
        self.fails("shots: {s01: {seconds: 2, do: drink, hold: [cup]}}", "hold")
        near = self.read("shots: {s01: {seconds: 0.7, zoom: 0.5}}")
        self.assertEqual(near["shots"]["s01"]["zoom"], 0.5)

    def test_the_words_of_a_sign_fit_or_are_refused(self):
        try:
            import PIL  # noqa: F401
            import prod_layout  # noqa: F401
            import pythainlp  # noqa: F401
        except ImportError:
            self.skipTest("needs Pillow and pythainlp")
        small, big = sm.set_sign("ลดราคา 50% วันนี้เท่านั้น")[0], sm.set_sign("ลด!")[0]
        self.assertLess(small, big)
        for text in ("|", "W" * 60):
            with (
                self.assertRaises(SystemExit),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                sm.set_sign(text)

    def test_sounds_do_not_render_a_picture_again(self):
        a = self.read("shots: {s01: {seconds: 2, do: walk}}")
        b = self.read("sounds: off\nshots: {s01: {seconds: 2, do: walk, sound: ding}}")
        self.assertEqual(sm.keys_of(a), sm.keys_of(b))
        c = self.read("shots: {s01: {seconds: 2, do: walk, zoom: 1}}")
        self.assertNotEqual(sm.keys_of(a), sm.keys_of(c))

    def test_the_moves_have_their_sounds(self):
        s = self.read(
            "shots: {s01: {seconds: 3, do: [walk, {at: 1.5, move: fall}], zoom: 2}}"
        )
        names = [n for _t, n, _db in effects.cues(s["shots"]["s01"])]
        self.assertEqual(
            (names.count("step"), names.count("thud"), names.count("whoosh")), (3, 1, 2)
        )
        cut = {"seconds": 2, "do": [act("fall"), act("stand", 0.1)]}
        self.assertEqual([n for _t, n, _db in effects.cues(cut)], ["whoosh"])
        for move in moves.MOVES:
            for t, n, _db in effects.cues({"seconds": 4, "do": [act(move)]}):
                self.assertTrue(0 <= t < 4 and n in effects.NAMES, move)

    def test_lips_need_a_voice(self):
        (self.src / "v.wav").write_bytes(b"x")
        with mock.patch.object(sm, "length_of", return_value=1.0):
            spec = self.read("shots: {s01: {voice: v.wav}, s02: {seconds: 1}}")
            self.assertEqual([s["lips"] for s in spec["shots"].values()], ["words", "off"])  # fmt: skip
            self.fails("shots: {s01: {voice: v.wav, lips: sing}}", "lips")
            quiet = self.read("shots: {s01: {voice: v.wav, lips: off}}")
            self.assertEqual(quiet["shots"]["s01"]["lips"], "off")
        self.fails("shots: {s01: {seconds: 1, lips: loud}}", "follows a voice")
        self.fails("language: fr\nshots: {s01: {seconds: 1}}", "language")

    def test_only_a_shot_whose_mouth_changed_is_rendered_again(self):
        spec = self.read()
        before = sm.keys_of(spec)
        spec["shots"]["s01"]["mouth"] = [[0.5, 0, 1]]
        after = sm.keys_of(spec)
        self.assertEqual({k for k in after if after[k] != before[k]}, {"shots/s01"})
        self.assertNotIn("lips", sm.picture_of(spec, "s02")["shot"])

    def test_the_mouth_says_what_is_in_the_pushed_words(self):
        try:
            import numpy as np
            import prod_act  # noqa: F401
            import prod_anime
            import prod_captions  # noqa: F401
        except ImportError:
            self.skipTest("needs numpy and what prod ai anime needs")
        (self.src / "v.wav").write_bytes(b"x")
        (self.src / "v.srt").write_text("1\n00:00:00,500 --> 00:00:01,000\nมา\n", encoding="utf-8")  # fmt: skip
        story = "fps: 24\nshots: {{s01: {{seconds: 2, voice: v.wav, lips: {}}}, s02: {{seconds: 1}}}}"
        loud = np.array([1.0 if 12 <= i < 24 else 0.0 for i in range(48)])
        for how in ("words", "loud"):
            with (
                mock.patch.object(sm, "length_of", return_value=1.5),
                mock.patch.object(prod_anime, "loudness", return_value=loud),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                spec = self.read(story.format(how))
                sm.hear(spec, self.src, self.src)
            mouth = spec["shots"]["s01"]["mouth"]
            self.assertEqual(len(mouth), 48)
            self.assertEqual((mouth[2], mouth[-2]), ([0, 0, 0], [0, 0, 0]))
            self.assertGreater(mouth[20][0], 0.8, how)
            self.assertNotIn("mouth", spec["shots"]["s02"])
        self.assertIn("มา", (self.src / "words/v.srt").read_text(encoding="utf-8"))
        # a word of a tenth of a second opens the mouth too, and is given back under its own name
        (self.src / "v.srt").rename(self.src / "v.th.srt")
        (self.src / "v.th.srt").write_text("1\n00:00:00,500 --> 00:00:00,620\nผม\n", encoding="utf-8")  # fmt: skip
        import prod_lips

        with (
            mock.patch.object(sm, "length_of", return_value=1.5),
            mock.patch.object(prod_anime, "loudness", return_value=np.array([1.0 if 12 <= i < 15 else 0.0 for i in range(48)])),
            contextlib.redirect_stdout(io.StringIO()) as told,
        ):  # fmt: skip
            spec = self.read(story.format("words"))
            sm.hear(spec, self.src, self.src)
            self.assertGreater(max(m[0] for m in spec["shots"]["s01"]["mouth"]), 0.2)
            self.assertTrue((self.src / "words/v.th.srt").is_file())
            (self.src / "v.th.srt").unlink()
            (self.src / "old.wav").write_bytes(b"y")

            def listen(paths, _lang):
                if any(p.name == "v.wav" for p in paths):
                    raise RuntimeError("out of memory")
                return {p: ([(0.0, 1.0, "มา")], "th") for p in paths}

            both = self.read("shots: {s01: {voice: v.wav}, s02: {voice: old.wav}}")
            with mock.patch.object(prod_lips, "listen", listen):
                said = sm.words_in(both, self.src, self.src)
            self.assertEqual(
                list(said), ["old.wav"]
            )  # what was heard before is not lost
            with mock.patch.object(prod_lips, "listen", side_effect=RuntimeError("out of memory")):  # fmt: skip
                sm.hear(spec, self.src, self.src)
            self.assertGreater(max(m[0] for m in spec["shots"]["s01"]["mouth"]), 0.2)
        self.assertIn("out of memory", told.getvalue())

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

    def test_effects_lie_over_what_there_is(self):
        spec = {
            "fps": 24,
            "music": {"level": 0},
            "shots": {"a": {"seconds": 2, "voice": None}},
        }
        inputs, graph = sm.sound_graph(spec, None, None, "fx.wav")
        self.assertEqual(inputs, ["fx.wav"])
        self.assertIn("[fx]aresample", graph)
        inputs, graph = sm.sound_graph(spec, "m.wav", -14, "fx.wav")
        self.assertEqual(inputs, ["m.wav", "fx.wav"])
        self.assertIn("[all][fx]amix=2:normalize=0,alimiter", graph)

    def test_every_effect_is_a_sound_and_is_put_at_its_second(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("needs numpy")
        import wave

        for name in effects.NAMES:
            x = effects.made(name)
            self.assertTrue(
                np.isfinite(x).all() and 0.49 < np.abs(x).max() <= 0.5, name
            )
            self.assertLess(abs(x[-1]), 0.01, name)
        with tempfile.TemporaryDirectory() as tmp:
            dest = pathlib.Path(tmp, "e.wav")
            effects.mix([(1.0, "ding", 0), (1.98, "sad", 0)], 2.0, None, dest)
            with wave.open(str(dest)) as w:
                x = np.frombuffer(w.readframes(w.getnframes()), "<i2")
        self.assertEqual(len(x), 2 * effects.RATE)
        self.assertEqual(np.abs(x[: effects.RATE]).max(), 0)
        self.assertGreater(np.abs(x[effects.RATE :]).max(), 9000)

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

    # prod_stickman_seen_test.py has the gate
    @mock.patch.dict(os.environ, {"UNSEEN": "1"})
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


class ClothesTest(Story):
    """What the two wear: outfits, single pieces, another color, other clothes in a shot."""

    def look(self, text):
        return self.read(f"character: {{{text}}}\nshots: {{s01: {{seconds: 2}}}}")[
            "character"
        ]

    def test_every_outfit_can_be_read(self):
        for name in sm.wardrobe.OUTFITS:
            look = self.look(f"outfit: {name}")
            self.assertIn("top", look["clothes"], name)
            self.assertIsNone(look["scarf"], name)

    def test_a_piece_goes_before_the_outfit(self):
        c = self.look(
            "outfit: office, top: {kind: polo, color: '#102030'}, extra: none"
        )["clothes"]
        self.assertEqual("polo", c["top"]["kind"])
        self.assertEqual("trousers", c["bottom"]["kind"])
        self.assertNotIn("extra", c)

    def test_one_without_clothes_is_as_before(self):
        self.assertEqual({"skin", "scarf"}, set(self.look("pitch: 2")))
        self.assertEqual("cap", self.look("wear: cap")["wear"])

    def test_the_scarf_goes_when_there_is_a_top(self):
        self.assertIsNotNone(self.look("hair: short")["scarf"])
        self.assertIsNone(self.look("top: polo")["scarf"])
        self.assertIsNotNone(self.look("top: polo, scarf: '#ff0000'")["scarf"])
        look = self.look(
            "wear: cap, scarf: none"
        )  # not the color of a scarf that is not there
        self.assertIsNone(look["scarf"])
        self.assertEqual("cap", look["clothes"]["wear"][0]["kind"])

    def test_a_shot_changes_the_clothes_and_keeps_the_hair(self):
        spec = self.read(
            "character: {hair: bun, outfit: office}\nfriend: {outfit: chef}\n"
            "shots: {s01: {seconds: 2}, s02: {seconds: 2, outfit: pajamas, friend: {outfit: {top: polo}}}}"
        )
        self.assertEqual({}, spec["shots"]["s01"]["looks"])
        looks = spec["shots"]["s02"]["looks"]
        self.assertEqual("bun", looks["character"]["clothes"]["hair"]["kind"])
        self.assertEqual("slippers", looks["character"]["clothes"]["shoes"]["kind"])
        self.assertEqual(["top"], list(looks["friend"]["clothes"]))

    def test_mistakes_are_named(self):
        for text, words in (
            ("outfit: pirate", "outfit"),
            ("top: skirt", "top"),
            ("shoes: {kind: boots, colour: red}", "shoes"),
            ("top: {kind: polo, color: nope}", "polo"),
            ("wear: [cap, crown]", "on top of the head"),
            ("extra: [tie, tie]", "twice"),
            ("outfit: [office]", "outfit"),
            ("top: {kind: [polo]}", "top"),
        ):
            with self.subTest(text):
                self.fails(
                    f"character: {{{text}}}\nshots: {{s01: {{seconds: 2}}}}", words
                )


class TalkTest(Story):
    """Two characters: who says what and when, who listens, whom the camera shows."""

    LINES = """
shots:
  s01:
    talk:
      - {who: me, text: "ยืมเงินหน่อยสิ", mood: happy}
      - {who: friend, voice: b.wav, text: "อีกแล้วเหรอ", mood: angry, do: point}
      - {who: me, text: "ครั้งสุดท้ายแล้ว"}
"""

    def lines(self, rows, more=""):
        return self.read(f"shots: {{s01: {{talk: [{rows}]{more}}}}}")["shots"]["s01"]

    def wrong(self, rows, words, more=""):
        self.fails(f"shots: {{s01: {{talk: [{rows}]{more}}}}}", words)

    @mock.patch.object(sm, "length_of", return_value=2.0)
    def test_lines_follow_each_other_and_set_the_length(self, _long):
        (self.src / "b.wav").touch()
        s = self.read(self.LINES)["shots"]["s01"]
        a, b, c = s["lines"]
        self.assertEqual(a["at"], talk.FIRST)
        self.assertAlmostEqual(b["at"], a["end"] + talk.GAP)
        self.assertAlmostEqual(b["end"] - b["at"], 2.0)
        self.assertAlmostEqual(s["seconds"], c["end"] + talk.LAST, 2)
        self.assertEqual(s["cuts"], [[0, "both"], [round(b["at"] - 0.1, 3), "friend"], [round(c["at"] - 0.1, 3), "me"]])  # fmt: skip
        self.assertEqual([x["move"] for x in s["do"]], ["listen", "talk", "listen", "talk", "listen"])  # fmt: skip
        self.assertEqual([(x["move"], x["mood"]) for x in s["friend"]], [("listen", "calm"), ("point", "angry"), ("listen", "angry")])  # fmt: skip
        self.assertNotEqual(s["say"][0]["color"], s["say"][1]["color"])
        for x, y in itertools.pairwise(s["say"]):
            self.assertLessEqual(x["to"], y["at"])
        self.assertEqual(sm.voices_of(s), [(b["at"], "b.wav", "friend")])
        spec = self.read("friend: {pitch: 12}" + self.LINES)
        self.assertIn(f"asetrate=96000,aresample=48000,atempo=0.500000,adelay={round(b['at'] * 1000)}", sm.sound_graph(spec, None, None)[1])  # fmt: skip
        self.assertNotIn(
            "asetrate", sm.sound_graph(self.read(self.LINES), None, None)[1]
        )
        self.assertEqual(sm.keys_of(spec), sm.keys_of(self.read(self.LINES)))
        self.fails("friend: {pitch: 13}" + self.LINES, "pitch")

    def test_two_can_speak_over_each_other_but_not_one_over_oneself(self):
        a = "{who: me, text: hello there, seconds: 2}"
        s = self.lines(a + ", {who: friend, at: 1, text: stop}")
        self.assertLess(s["lines"][1]["at"], s["lines"][0]["end"])
        self.assertEqual(s["say"][0]["to"], 1)
        self.wrong(a + ", {who: me, at: 1, text: stop}", "still saying")
        self.wrong(a + ", {who: friend, at: 0.4, text: stop}", "0.3 s")

    def test_a_style_brings_what_is_usual_for_it(self):
        shot = "shots: {a: {seconds: 2, do: stand, friend: stand}}\n"
        usual, line, block = (
            self.read(x + shot) for x in ("", "style: line\n", "style: block\n")
        )
        self.assertNotIn("style", sm.picture_of(usual, "a"))
        self.assertEqual(sm.picture_of(line, "a")["style"][0], "line")
        self.assertEqual((line["face"], line["shots"]["a"]["look"]), ("dots", "2d"))
        self.assertEqual(line["shots"]["a"]["place"]["kind"], "studio")
        self.assertIsNone(line["character"]["scarf"])
        named = self.read("style: line\nplace: {kind: studio}\n" + shot)
        self.assertEqual(named["shots"]["a"]["place"], line["shots"]["a"]["place"])
        own = "shots:\n  a: {seconds: 2, do: stand, place: {kind: studio}}"
        own = self.read("style: line\nplace: {kind: park}\n" + own)
        self.assertEqual(own["shots"]["a"]["place"]["color"], line["shots"]["a"]["place"]["color"])  # fmt: skip
        self.assertEqual(own["shots"]["a"]["place"]["time"], "day")
        self.assertEqual(block["character"]["clothes"]["top"]["kind"], "tshirt")
        self.assertEqual(
            (block["face"], block["shots"]["a"]["look"]), ("cartoon", None)
        )
        own = self.read(
            "style: line\nlook: 3d\nface: cartoon\nplace: {kind: park}\n" + shot
        )
        self.assertEqual((own["face"], own["shots"]["a"]["look"]), ("cartoon", None))
        self.assertEqual(own["shots"]["a"]["place"]["kind"], "park")
        dressed = self.read("style: block\ncharacter: {top: suit}\n" + shot)
        self.assertEqual(set(dressed["character"]["clothes"]), {"top"})
        with self.assertRaises(SystemExit):
            self.read("style: clay\n" + shot)

    def test_the_cartoon_face_is_usual_and_dots_keep_their_key(self):
        shot = "shots: {s: {seconds: 1, do: stand, gaze: up}}"
        spec, dots = self.read(shot), self.read("face: dots\n" + shot)
        self.assertEqual(sm.picture_of(spec, "s")["face"], 1)
        self.assertNotIn("face", sm.picture_of(dots, "s"))
        self.assertEqual(spec["shots"]["s"]["do"][0]["gaze"], "up")
        self.assertNotIn("gaze", self.read("shots: {s: {seconds: 1}}")["shots"]["s"]["do"][0])  # fmt: skip
        self.fails("face: anime\n" + shot, "face")
        self.fails("shots: {s: {seconds: 1, gaze: moon}}", "gaze")
        s = self.read(
            "shots: {s: {talk: [{who: me, text: hi, mood: shy, gaze: friend}]}}"
        )
        self.assertIn("friend", [a.get("gaze") for a in s["shots"]["s"]["do"]])

    def test_mistakes_in_two_are_named(self):
        me = "{who: me, text: a}"
        self.wrong("{text: a}", "who")
        self.wrong("{who: me}", "text, voice or both")
        self.wrong(me, "leave voice and say out", ", say: hi")
        self.wrong(me, "talk end after", ", seconds: 0.6")
        self.wrong("{who: me, text: a, mood: sad}", "cannot have", ", do: wave")
        self.fails("shots: {s01: {seconds: 2, do: walk, friend: stand}}", "together")
        self.fails("shots: {s01: {seconds: 2, do: type, friend: sleep}}", "only one")
        self.fails("shots: {s01: {seconds: 2, camera: talk}}", "needs talk")
        self.fails("friend: {wear: hat}\nshots: {s01: {seconds: 2}}", "wear")

    def test_the_camera_can_be_told_whom_to_show(self):
        rows = "{who: me, text: a}, {who: friend, text: b, camera: me}, {who: friend, text: c, camera: both}"
        self.assertEqual([x[1] for x in self.lines(rows)["cuts"]], ["both", "me", "both"])  # fmt: skip
        rows = "{who: friend, text: a}, {who: me, text: b}"
        self.assertEqual([x[1] for x in self.lines(rows, ", camera: close")["cuts"]], ["friend", "me"])  # fmt: skip
        self.assertEqual(self.lines(rows, ", camera: wide")["cuts"], [[0, "both"]])
        rows = "{who: me, text: a, camera: me}, {who: friend, text: b}"
        self.assertEqual([x[1] for x in self.lines(rows, ", camera: wide")["cuts"]], ["me", "both"])  # fmt: skip

    def test_who_still_speaks_is_the_speaker(self):
        a, b = {"who": "me", "at": 0, "end": 3}, {"who": "friend", "at": 1, "end": 1.3}
        self.assertEqual([talk.speaker_at([a, b], t) for t in (0.5, 1.1, 1.5, 4)], ["me", "friend", "me", "me"])  # fmt: skip
        self.lines("{who: me, text: a, at: 1.1}, {who: friend, text: b, at: 1.4}")

    def test_each_mouth_moves_in_its_own_lines_only(self):
        spec = self.read("shots: {s01: {talk: [{who: me, text: hello}, {who: friend, text: hi}]}, s02: {seconds: 1, friend: wave}}")  # fmt: skip
        with mock.patch.object(sm, "words_in", return_value={}):
            sm.hear(spec, self.src, self.src)
        s, fps = spec["shots"]["s01"], spec["fps"]
        self.assertEqual(len(s["mouth"]), sm.frames_of(s, fps))
        for x, own, other in zip(s["lines"], ("mouth", "friend_mouth"), ("friend_mouth", "mouth")):  # fmt: skip
            mid = round((x["at"] + x["end"]) / 2 * fps)
            self.assertEqual(s[own][mid][2], 1)
            self.assertEqual(s[other][mid][0], 0)
        self.assertNotIn("mouth", spec["shots"]["s02"])

    def test_the_picture_knows_the_second_one_only_when_there(self):
        spec = self.read("friend: {wear: bow}\nshots: {s01: {seconds: 2}, s02: {seconds: 2, friend: wave, zoom: 1}}")  # fmt: skip
        one, two = (sm.picture_of(spec, n) for n in ("s01", "s02"))
        self.assertNotIn("friend", one)
        self.assertFalse({"friend", "cuts", "zoom_on"} & set(one["shot"]))
        self.assertEqual((two["friend"]["wear"], two["shot"]["zoom_on"]), ("bow", "me"))
        rows = "{who: me, text: a}, {who: friend, text: b, camera: both, seconds: 2}"
        said = self.read(f"shots: {{s01: {{zoom: 2, talk: [{rows}]}}}}")
        self.assertEqual(sm.picture_of(said, "s01")["shot"]["zoom_on"], "friend")

    def test_both_are_heard(self):
        spec = self.read("shots: {s01: {seconds: 2, do: shock, friend: fall}}")
        with mock.patch.object(effects, "mix") as mix:
            sm.make_effects(spec, self.src, self.src)
        self.assertTrue({"boing", "thud"} <= {r[1] for r in mix.call_args[0][0]})


class CrowdTest(unittest.TestCase):
    STUDIO = "place: {kind: studio}, "

    def shot(self, crowd, more=""):
        story = f"shots:\n  s01: {{seconds: 3, {more}crowd: {crowd}}}\n"
        return sm.read_story(story, pathlib.Path("."))

    def crowd(self, crowd, more=""):
        return self.shot(crowd, more)["shots"]["s01"]["crowd"]

    def refused(self, crowd, more=""):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.shot(crowd, more)

    def test_everyone_asked_for_is_there_and_is_a_copy_of_a_body(self):
        for kind, n in (("street", 60), ("queue", 24), ("around", 20), ("grid", 300)):
            more = self.STUDIO if kind == "grid" else ""
            c = self.crowd(f"{{count: {n}, as: {kind}}}", more)
            self.assertEqual(len(c["people"]), n, kind)
            self.assertLessEqual(len(c["bodies"]), people.BODIES + 3)
            self.assertEqual(
                {p[0] for p in c["people"]} - set(range(len(c["bodies"]))), set()
            )

    def test_nobody_stands_in_another(self):
        for kind, n in (("queue", 24), ("around", 20), ("grid", 100)):
            c = self.crowd(
                f"{{count: {n}, as: {kind}}}", self.STUDIO if kind == "grid" else ""
            )
            spots = [(0, people.LEAD), *((x, y) for _b, x, y, *_ in c["people"])]
            for a, b in itertools.combinations(spots, 2):
                self.assertGreater(math.dist(a, b), 0.5, kind)

    def test_who_walks_past_does_not_walk_through_another(self):
        c = self.crowd(80, "camera: crowd, ")
        for a, b in itertools.combinations(c["people"], 2):
            for t in (0, 1.5, 3) if a[6] == b[6] and abs(a[2] - b[2]) < 0.3 else ():
                self.assertGreater(abs(a[1] + a[6] * t - b[1] - b[6] * t), 0.4)
        self.assertEqual({p[6] for p in c["people"]}, {-1.38, 1.38})

    def test_a_group_has_as_many_as_asked_from_the_front_row_on(self):
        c = self.crowd(
            '{count: 100, as: grid, rest: "#999999", groups: [{count: 22, at: 1, color: "#ff0000", do: wave}, {count: 8}]}',
            self.STUDIO,
        )
        red = [p for p in c["people"] if c["bodies"][p[0]]["paint"] == [1, [255, 0, 0]]]
        self.assertEqual(len(red), 22)
        self.assertEqual(red, c["people"][:22])
        self.assertLessEqual(
            max(p[2] for p in red), min(p[2] for p in c["people"][22:])
        )
        for p in red:  # it begins to wave when the group turns red
            b = c["bodies"][p[0]]
            self.assertEqual(b["do"][1]["move"], "wave")
            self.assertTrue(1 <= b["do"][1]["at"] - b["phase"] <= 1.26)
        self.assertEqual(
            sum(c["bodies"][p[0]]["paint"][1] == [153] * 3 for p in c["people"]), 70
        )

    def test_the_same_story_makes_the_same_crowd_and_no_crowd_keeps_the_key(self):
        self.assertEqual(sm.keys_of(self.shot(40)), sm.keys_of(self.shot(40)))
        self.assertNotEqual(
            sm.keys_of(self.shot(40)), sm.keys_of(self.shot("{count: 40, seed: 6}"))
        )
        plain = sm.read_story("shots: {s01: {seconds: 3}}", pathlib.Path("."))
        self.assertNotIn("crowd", sm.picture_of(plain, "s01"))

    def test_the_camera_from_above_sees_all_of_them(self):
        points = [(x, y, z) for x in (-5, 5) for y in (0, 12) for z in (0, 1.8)]
        for size in ((1080, 1920), (1920, 1080)):
            at, to = people.seen_from(points, size)
            far = math.dist(at, to)
            ahead = [(b - a) / far for a, b in zip(at, to)]
            up = (0, -ahead[2], ahead[1])
            for p in points:
                d = [a - b for a, b in zip(p, at)]
                deep = sum(a * b for a, b in zip(d, ahead))
                high = sum(a * b for a, b in zip(d, up))
                self.assertLessEqual(
                    abs(d[0]) / deep, 18 / 35 * min(1, size[0] / size[1])
                )
                self.assertLessEqual(
                    abs(high) / deep, 18 / 35 * min(1, size[1] / size[0])
                )

    def test_who_eats_has_a_burger(self):
        for more in ("", ", hold: burger"):
            c = self.crowd("{count: 5, as: around, do: eat" + more + "}")
            self.assertEqual({b["do"][0]["hold"] for b in c["bodies"]}, {"burger"})
        c = self.crowd("{count: 5, as: around}")
        self.assertEqual({b["do"][0]["hold"] for b in c["bodies"]}, {"none"})

    def test_groups_keep_the_moves_and_begin_in_the_shot(self):
        c = self.crowd(
            "{count: 2, as: around, do: [stand, wave], groups: [{count: 1}, {count: 1}]}"
        )
        self.assertEqual({b["do"][0]["move"] for b in c["bodies"]}, {"stand", "wave"})
        c = self.crowd(
            "{count: 9, as: around, groups: [{count: 9, at: 2.85, do: wave}]}"
        )
        for b in c["bodies"]:
            self.assertAlmostEqual(b["do"][1]["at"] - b["phase"], 2.85, 2)
        rows = ", ".join(["{count: 3}"] * 8)
        c = self.crowd(f"{{count: 300, as: grid, groups: [{rows}]}}", self.STUDIO)
        self.assertLessEqual(len(c["bodies"]), 40)

    def test_nobody_walks_in_front_of_a_face(self):
        for camera, front in (("both", True), ("me", False)):
            c = self.crowd(
                40, f"camera: crowd, talk: [{{who: me, text: a, camera: {camera}}}], "
            )
            self.assertEqual(any(p[2] < people.LEAD - 0.5 for p in c["people"]), front)

    def test_what_a_crowd_cannot_do_is_refused(self):
        for bad in ("0", "301", "{as: queue}", "{count: 25, as: queue}", "{count: 9, as: grid}", "{count: 9, do: sleep}", "{count: 9, do: [walk, run]}", "{count: 9, do: stand}",
                    "{count: 9, as: around, do: walk}", "{count: 9, as: around, do: []}", "{count: 9, hold: sign}", "{count: 9, outfit: pirate}",
                    "{count: 9, groups: [{count: 10}]}", "{count: 9, groups: [{count: 2, do: wave}]}", '{count: 9, rest: "#999999"}',
                    "{count: 9, as: around, hold: box, do: eat}"):  # fmt: skip
            self.refused(bad)
        self.refused("{count: 4, as: queue}", "do: walk, ")
        self.refused("{count: 4, as: around}", "do: walk, ")
        self.refused("{count: 41, as: grid, columns: 1}", self.STUDIO)
        self.refused("{count: 20, groups: [" + "{count: 1}, " * 9 + "]}")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            sm.read_story(
                "shots: {s01: {seconds: 3, camera: crowd}}", pathlib.Path(".")
            )


class CityAndMapTest(unittest.TestCase):
    CITY, MAP = "place: {kind: city}, ", "place: {kind: map}, "

    def shot(self, more):
        story = f"shots:\n  s01: {{seconds: 3, {more}}}\n"
        return sm.read_story(story, pathlib.Path("."))

    def refused(self, *stories):
        for more in stories:
            with (
                self.subTest(more),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                self.shot(more)

    def map_of(self, spec, of="thailand"):
        s = self.shot(f"place: {{kind: map, of: {of}}}, map: {spec}")["shots"]["s01"]
        return sm.map_of(s["map"], of)

    def test_no_house_stands_in_the_street_the_river_or_another_house(self):
        made = city.made(5, 4)
        self.assertGreater(len(made["houses"]), 600)
        low, top = city.RIVER
        near = [h for h in made["houses"] if abs(h[0]) < 8]
        for x, y, w, d, h, _c in near:
            self.assertTrue(y - d / 2 >= city.NEAR or y + d / 2 <= low, (x, y))
            self.assertLess(abs((x + city.STEP / 2) % city.STEP - city.STEP / 2) + w / 2, city.BLOCK / 2 + 0.01)  # fmt: skip
            self.assertGreater(h, 0.5)
        for a, b in itertools.combinations(near, 2):
            apart = [abs(a[k] - b[k]) - (a[k + 2] + b[k + 2]) / 2 for k in (0, 1)]
            self.assertGreater(max(apart), 0.05)
        self.assertLess(top, people.LEAD)

    def test_cars_stay_on_the_streets_for_the_whole_shot(self):
        made = city.made(5, 6)
        end = city.NEAR + city.BACK * city.STEP
        for x, y, way, fast, _c in made["cars"]:
            if abs(way) == 2:  # not into the river, where there is no bridge
                last = y + (fast if way > 0 else -fast) * 6
                over = round(x / city.STEP - 0.5) in city.bridges()
                self.assertGreater(min(y, last), city.rows()[-1] if over else city.NEAR)
                self.assertLess(max(y, last), end)

    def test_a_share_of_the_houses_turns(self):
        s = self.shot(self.CITY + 'city: {rest: "#999999", groups: [{share: 20, at: 1, color: "#ff0000"}]}')  # fmt: skip
        spec, houses = s["shots"]["s01"]["city"], city.made(5, 3)["houses"]
        paint = city.painted(houses, spec["groups"], spec["rest"], 5)
        self.assertAlmostEqual(paint.count([1, [255, 0, 0]]) / len(houses), 0.2, 2)
        self.assertEqual(paint.count(None), 0)

    def test_every_province_is_found_by_its_names_and_is_where_it_belongs(self):
        self.assertEqual(len(atlas.borders()["thailand"]), 77)
        for name, code in (("กรุงเทพ", "TH-10"), ("กทม.", "TH-10"), ("โคราช", "TH-30"), ("phuket", "TH-83"), ("ชัยภูมิ", "TH-36"), ("บึงกาฬ", "TH-38"), ("TH-50", "TH-50")):  # fmt: skip
            self.assertEqual(atlas.find("thailand", name), code)
        for name, code in (("ไทย", "TH"), ("Japan", "JP"), ("ลาว", "LA"), ("USA", "US")):  # fmt: skip
            self.assertEqual(atlas.find("world", name), code)
        self.assertIsNone(atlas.find("thailand", "Atlantis"))
        for code, at in {"TH-10": (100.5, 13.75), "TH-38": (103.65, 18.36), "TH-50": (98.98, 18.79), "TH-83": (98.39, 7.88)}.items():  # fmt: skip
            self.assertTrue(any(atlas.inside(at, part[0]) for part in atlas.borders()["thailand"][code]["parts"]))  # fmt: skip

    def test_no_name_belongs_to_two_areas(self):
        for of in atlas.OF:
            seen = {}
            for code, a in atlas.borders()[of].items():
                for n in {atlas.plain(n) for n in a["names"]}:
                    self.assertEqual(seen.setdefault(n, code), code, n)

    def test_the_character_stands_in_its_area(self):
        for of, name in (("thailand", "เชียงใหม่"), ("thailand", "ภูเก็ต"), ("world", "ญี่ปุ่น"), ("world", "Chile")):  # fmt: skip
            made, code = self.map_of(f"{{stand: {name}}}", of), atlas.find(of, name)
            area = next(a for a in made["areas"] if a["code"] == code)
            self.assertTrue(any(atlas.inside((0, people.LEAD), part[0]) for part in area["parts"]), name)  # fmt: skip

    def test_an_area_rises_turns_and_has_people(self):
        made = self.map_of('{rest: "#999999", areas: [{name: ภูเก็ต, at: 1, up: 2, label: "ก"}, {name: ตาก, color: none, people: 9}]}')  # fmt: skip
        by = {a["code"]: a for a in made["areas"]}
        self.assertEqual((by["TH-83"]["up"], by["TH-83"]["paint"]), ([1, 2], [1, [226, 59, 59]]))  # fmt: skip
        self.assertEqual((by["TH-63"]["paint"], by["TH-50"]["paint"][1]), (None, [153] * 3))  # fmt: skip
        self.assertEqual((made["labels"][0]["z"], len(made["crowd"]["people"])), (2, 9))
        self.assertIn("clothes", made["crowd"]["bodies"][0]["look"])

    def test_people_stand_inside_their_area_and_do_not_wait_for_it(self):
        made = self.map_of(
            "{areas: [{name: ภูเก็ต, up: 2, people: 1}, {name: เชียงใหม่, people: 12}]}"
        )
        rings = {a["code"]: a["parts"] for a in made["areas"]}
        for k, p in enumerate(made["crowd"]["people"]):
            ring = rings["TH-83" if k < 1 else "TH-50"]
            self.assertTrue(any(atlas.inside(p[1:3], part[0]) for part in ring), p)
        self.assertEqual(
            next(a["up"] for a in made["areas"] if a["code"] == "TH-83"), [-1, 2]
        )

    def test_names_labels_and_late_colours_are_read(self):
        s = self.shot('place: {kind: map, of: world}, map: {stand: NO, areas: [{name: ลาว, at: 2.5}, {name: Chad, label: "a\\nb"}]}')  # fmt: skip
        m = s["shots"]["s01"]["map"]
        self.assertEqual((m["stand"], m["areas"][1]["label"]), ("NO", "a b"))
        self.shot(self.MAP + "friend: {do: wave}, map: {stand: โคราช}")
        for more in (self.CITY + "city: {groups: [{share: 5, at: 0.3}]}", self.MAP + "map: {areas: [{name: ตาก, at: 0.3}]}"):  # fmt: skip
            sm.read_story(
                f"shots:\n  s01: {{seconds: 0.7, {more}}}\n", pathlib.Path(".")
            )
        s = self.shot("place: {kind: map, of: world}, map: {areas: [NO]}")
        self.assertEqual(s["shots"]["s01"]["map"]["areas"][0]["code"], "NO")

    def test_the_world_is_whole(self):
        for a in atlas.laid("world").values():
            for part in a["parts"]:
                wide = max(p[0] for p in part[0]) - min(p[0] for p in part[0])
                self.assertLess(wide, 22)  # nothing is drawn right across the map

    def test_old_stories_keep_their_key(self):
        p = sm.picture_of(self.shot(""), "s01")
        self.assertFalse({"city", "map"} & set(p))
        self.assertEqual(set(p["place"]), {"kind", "time", "seed"})
        keys = [sm.keys_of(self.shot(self.MAP + m)) for m in ("", "map: {stand: ตาก}")]
        self.assertNotEqual(*keys)

    def test_what_cannot_be_is_refused(self):
        self.refused(
            "camera: above", "camera: fly", "map: {}", "city: {groups: [{share: 5}]}",
            self.CITY + "city: {groups: [{share: 5, at: 3}]}", self.MAP + "map: {areas: [{name: ภูเก็ต, people: 40}]}",
            "place: {kind: map, of: world}, friend: {do: wave}, map: {stand: Japan}",
            self.CITY + "crowd: 5", self.MAP + "crowd: 5", self.CITY + "city: {}",
            self.CITY + "city: {groups: [{share: 60}, {share: 50}]}",
            self.MAP + "map: {areas: [{name: Atlantis}]}", self.MAP + "map: {stand: Japan}",
            self.MAP + "map: {areas: [{name: ตาก}, {name: Tak}]}", self.MAP + "map: {areas: [{name: กทม, up: 2}]}",
            self.MAP + "map: {areas: [{name: ตาก, up: 9}]}", self.MAP + "map: {areas: [{name: ตาก, at: 1, up: 1, people: 3}]}",
            self.MAP + 'map: {rest: "#999999"}', self.MAP + "at: 1",
        )  # fmt: skip


class ChartTest(unittest.TestCase):
    DATA = "data: [{label: ก, value: 40}, {label: ข, value: 10}, {label: ค, value: 50}]"

    def shot(self, more, seconds=4):
        story = f"shots:\n  s01: {{seconds: {seconds}, {more}}}\n"
        return sm.read_story(story, pathlib.Path("."))

    def chart(self, more, seconds=4):
        return self.shot(f"place: {{kind: studio}}, chart: {{{more}}}", seconds)

    def made(self, more, tall=True):
        return charts.made(self.chart(more)["shots"]["s01"]["chart"], 4, tall)

    def refused(self, read, *stories):
        for more in stories:
            with (
                self.subTest(more),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                read(more)

    def test_a_bar_is_as_high_as_its_value_and_ends_on_the_exact_number(self):
        for tall in (True, False):
            made = self.made(self.DATA, tall)
            high = [b["keys"][-1][1] for b in made["bars"]]
            self.assertAlmostEqual(high[0] / high[2], 40 / 50, 3)
            self.assertAlmostEqual(high[1] / high[2], 10 / 50, 3)
            last = [
                w["text"]
                for w in made["words"]
                if w["to"] is None and w["on"] == "back"
            ]
            self.assertEqual(last, ["40", "10", "50"])
            for b in made["bars"]:
                self.assertLess(b["keys"][-1][0], 4)
                up = [k for _t, k in b["keys"]]
                self.assertEqual(up, sorted(up))

    def test_one_number_at_a_time_stands_over_a_bar(self):
        words = [w for w in self.made(self.DATA)["words"] if w["on"] == "back"]
        for x in {w["x"] for w in words}:
            row = [w for w in words if w["x"] == x]
            for a, b in itertools.pairwise(row):
                self.assertEqual(a["to"], b["at"])

    def test_a_line_starts_at_zero_unless_told(self):
        rows = "data: [{value: 100}, {value: 50}]"
        base = charts.FOOT + 0.12
        for more, share in ((rows, 0.5), (rows + ", least: 40", 1 / 6)):
            (_, top), (_, low) = self.made("kind: line, " + more)["line"]["points"]
            self.assertAlmostEqual((low - base) / (top - base), share, 3)

    def test_a_long_line_tells_the_first_highest_and_last_value(self):
        data = ", ".join(f"{{label: '{2558 + i}', value: {v}}}" for i, v in enumerate([5, 7, 9, 8, 6, 4, 3]))  # fmt: skip
        words = self.made(f"kind: line, data: [{data}]")["words"]
        self.assertEqual(
            [w["text"] for w in words if w["on"] == "back"], ["5", "3", "9"]
        )
        self.assertIn("2564", [w["text"] for w in words if w["on"] == "foot"])

    def test_the_slices_of_a_pie_make_a_whole(self):
        made = self.made("kind: pie, " + self.DATA)

        def area(ring):
            return abs(sum(a * d - b * c for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]))) / 2  # fmt: skip

        r = math.hypot(*made["slices"][0]["ring"][1])
        sizes = [area(s["ring"]) / (math.pi * r * r) for s in made["slices"]]
        self.assertAlmostEqual(sizes[1], 0.1, 2)
        self.assertAlmostEqual(sum(sizes), 1, 2)
        self.assertTrue({"40%", "10%", "50%"} <= {w["text"] for w in made["words"]})

    def test_all_of_a_chart_is_in_the_picture(self):
        for tall in (True, False):
            xs, _ys, zs = zip(*charts.view(tall))
            for kind in charts.KINDS:
                for w in self.made(f"title: ชื่อ, kind: {kind}, " + self.DATA, tall)["words"]:  # fmt: skip
                    self.assertTrue(min(xs) < w["x"] < max(xs) and min(zs) < w["z"] < max(zs), w)  # fmt: skip

    def test_words_that_do_not_fit_are_refused(self):
        w = charts.word("ก" * 60, 0, 1, 0.2, 0.5, rows=1)
        self.refused(sm.set_words, w)
        em, rows = sm.set_words(charts.word("736,352", 0, 1, 0.28, 0.9, rows=1))
        self.assertTrue(0.085 < em <= 0.28 and rows == ["736,352"])

    def test_the_camera_and_the_sounds_come_with_a_chart(self):
        s = self.chart(self.DATA)["shots"]["s01"]
        self.assertEqual(s["camera"], "chart")
        self.assertEqual([c[1] for c in charts.cues(s["chart"], 4)], ["pop"] * 3)

    def test_only_a_chart_changes_the_key_of_a_shot(self):
        plain = sm.picture_of(self.shot("do: point"), "s01")
        self.assertNotIn("chart", plain)
        self.assertNotIn("lift", plain["shot"])
        a = sm.picture_of(self.chart(self.DATA), "s01")
        b = sm.picture_of(self.chart(self.DATA.replace("50", "51")), "s01")
        self.assertNotEqual(a, b)

    def test_a_number_runs_to_its_exact_end_in_the_captions(self):
        spec = self.shot("number: {to: 1234567, before: '+', after: บาท}")
        lines = [x for x in sm.captions(spec, lambda t, _w: [t]).splitlines() if x.startswith("Dialogue: 1")]  # fmt: skip
        self.assertIn("+1,234,567", lines[-1])
        self.assertIn("บาท", lines[-1])
        self.assertIn("0:00:03.98", lines[-1])
        for a, b in itertools.pairwise(lines):
            self.assertEqual(a.split(",")[2], b.split(",")[1])
        down = charts.count(700, 400.5, 0, 1, 1)
        self.assertEqual((down[0][3], down[-1][3]), ("700.0", "400.5"))

    def test_changing_a_number_makes_no_picture_again(self):
        a, b = (sm.picture_of(self.shot(f"number: {n}"), "s01") for n in (5, 900))
        self.assertEqual(a, b)

    def test_a_camera_from_above_needs_no_room_for_a_number(self):
        a, b = (sm.picture_of(self.shot("place: {kind: city}, camera: above" + n), "s01") for n in ("", ", number: 5"))  # fmt: skip
        self.assertEqual(a, b)

    def test_all_stands_still_before_the_cut(self):
        for kind in charts.KINDS:
            chart = self.chart(f"kind: {kind}, data: [2, 3]", 1.2)["shots"]["s01"][
                "chart"
            ]
            made = charts.made(chart, 1.2, True)
            ends = [w["at"] for w in made["words"]]
            ends += [
                k[-1][0] for k in (x["keys"] for x in made["bars"] + made["slices"])
            ]
            self.assertLessEqual(max(ends), 1.2 - charts.HOLD + 1e-6, kind)
            if made["line"]:  # its last ball takes 0.7 s
                self.assertLessEqual(
                    made["line"]["keys"][-1][0] + 0.7, 1.2 - charts.HOLD + 1e-6
                )

    def test_a_number_is_one_line_in_the_picture_and_leaves_with_its_shot(self):
        spec = sm.read_story('size: 1920x1080\nshots:\n  s01: {seconds: 0.666, number: {to: 25, before: "A\\nB", after: "WORLDWIDE REVENUE IN MILLIONS OF DOLLARS"}}\n  s02: {seconds: 1}\n', pathlib.Path("."))  # fmt: skip
        lines = sm.captions(spec, lambda t, _w: [t]).splitlines()
        lines = lines[lines.index("[Events]") + 2 :]
        self.assertTrue(all(x.startswith("Dialogue: ") for x in lines))
        self.assertIn("A B25", lines[-1])
        self.assertIn(",0:00:00.65,", lines[-1])  # frames at 0.625 and 0.667
        size = int(lines[-1].rsplit("\\fs", 1)[1].split("\\")[0])
        self.assertLess(size * 0.45 * 40, 1920 * 0.36)

    def test_words_of_a_line_and_a_pie_have_room(self):
        data = "most: 10000000, data: [404000, 410000, 405000, 400000, 395000, 390000]"
        words = [w["text"] for w in self.made("kind: line, " + data)["words"]]
        self.assertEqual(words, ["404,000", "390,000"])
        edge = max(x for x, _y, _z in charts.view(True))
        for w in self.made("kind: pie, data: [21, 8, 71]")["words"]:
            self.assertLessEqual(w["x"] + w["wide"] / 2, edge + 1e-6)

    def test_a_small_value_is_higher_than_none(self):
        none, small, _ = self.made("data: [0, 1, 10000]")["bars"]
        self.assertLess(none["keys"][-1][1], small["keys"][-1][1])

    def test_what_does_not_go_together_is_refused(self):
        ok = f"chart: {{{self.DATA}}}"
        self.refused(
            self.shot,
            f"place: {{kind: street}}, {ok}",
            f"place: {{kind: studio}}, camera: close, {ok}",
            "place: {kind: studio}, camera: chart",
            f"place: {{kind: studio}}, do: walk, {ok}",
            f"place: {{kind: studio}}, crowd: 5, {ok}",
            f"place: {{kind: studio}}, number: 5, {ok}",
            f"place: {{kind: studio}}, friend: null, {ok}",
            "number: {to: many}",
            "number: {to: 5, at: 9}",
            "number: {to: 5, seconds: 9}",
        )
        self.refused(
            self.chart,
            "data: []",
            "data: [{value: -1}]",
            "data: [{value: 0}]",
            "data: [1, 2, 3, 4, 5, 6, 7]",
            "kind: line, data: [1]",
            "kind: line, least: 2, data: [1, 5]",
            "kind: line, data: [{value: 1, at: 1}, {value: 2}]",
            "most: 1, data: [1, 5]",
            "least: 1, data: [1, 5]",
            "kind: pie, unit: บาท, data: [1, 5]",
            "kind: pie, data: [96, 2, 2]",
            "data: [{value: 1, at: 3.5}]",
            "data: [0.001, 5]",
            "kind: pie, data: [1000, 1]",
            "kind: pie, data: [0.39, 77.61]",
            'title: "|", data: [1]',
        )
        self.refused(lambda more: self.chart(more, 1.1), self.DATA)


class RideTest(unittest.TestCase):
    def shot(self, more, seconds=4):
        story = (
            f"place: {{kind: road}}\nshots:\n  s01: {{seconds: {seconds}, {more}}}\n"
        )
        return sm.read_story(story, pathlib.Path("."))

    def test_every_vehicle_is_read_and_has_its_own_picture(self):
        keys = set()
        for kind in rides.KINDS:
            spec = self.shot(f"ride: {kind}")
            self.assertEqual(
                spec["shots"]["s01"]["ride"]["speed"], rides.KINDS[kind]["speed"]
            )
            keys.add(json.dumps(sm.picture_of(spec, "s01"), sort_keys=True))
        self.assertEqual(len(keys), len(rides.KINDS))

    def test_a_shot_without_a_ride_keeps_its_picture(self):
        made = sm.picture_of(self.shot("do: wave"), "s01")
        self.assertFalse({"ride", "traffic"} & set(made))

    def test_it_sets_off_and_stops_without_a_jump(self):
        ride = {"speed": 6, "start": 0.5, "stop": 3.5}
        way = [rides.moved(ride, t / 50) for t in range(250)]
        steps = [b - a for a, b in itertools.pairwise(way)]
        self.assertEqual(way[25], 0)
        self.assertAlmostEqual(way[-1], way[175], 6)
        self.assertGreaterEqual(min(steps), -1e-9)
        self.assertLessEqual(max(steps), 6 / 50 + 1e-9)
        for a, b in itertools.pairwise(steps):
            self.assertLess(abs(a - b), 6 / rides.RAMP / 50 / 50 + 1e-6)

    def test_who_drives_keeps_a_hand_on_the_wheel(self):
        ride = {"kind": "car", "speed": 7}
        act = {"at": 0, "move": "wave", "mood": "happy", "hold": "none"}
        p = rides.seated(moves.pose([act], 1.0), [act], ride, "me", 1.0)
        rest = rides.KINDS["car"]["seats"][0]
        self.assertEqual(p["hands"][1], rest["hands"][1])
        self.assertGreater(p["hands"][0][2], rest["hands"][0][2])
        self.assertEqual(p["feet"], rest["feet"])

    def test_who_drives_never_lets_go_with_both_hands(self):
        seat = rides.KINDS["car"]["seats"][0]
        for move, hold in itertools.product(rides.MOVES, moves.HOLDS):
            if move != "eat" and hold not in moves.BOTH:
                self.assertIn(
                    0.0, rides.free({"move": move, "hold": hold}, seat, False)
                )

    def test_the_feet_go_round_with_the_pedals(self):
        ride, act = {"kind": "bicycle", "speed": 3.5}, {"at": 0, "move": "stand", "mood": "calm", "hold": "none"}  # fmt: skip
        seat = rides.KINDS["bicycle"]["seats"][0]
        for t in (0.0, 0.7, 1.9):
            p = rides.seated(moves.pose([act], t), [act], ride, "me", t)
            for foot in p["feet"]:
                far = math.hypot(foot[0] + seat["x"] - rides.PEDAL[0], foot[2] - 0.06 - rides.PEDAL[1])  # fmt: skip
                self.assertAlmostEqual(far, rides.PEDAL[2], 6)
                self.assertLess(math.dist((0, seat["hip"]), (foot[0], foot[2])), 0.86)

    def test_a_seat_is_within_reach(self):
        for kind, v in rides.KINDS.items():
            for s in v["seats"]:
                with self.subTest(kind):
                    self.assertLess(math.dist((0, s["hip"]), (s["feet"][0][0], s["feet"][0][2])), 0.87)  # fmt: skip
                    self.assertLess(s["hip"] + 1.15, v["size"][2] + 0.4)

    def test_the_driver_can_be_the_friend(self):
        ride = self.shot("ride: {kind: motorbike, driver: friend}, friend: stand")["shots"]["s01"]["ride"]  # fmt: skip
        self.assertTrue(rides.seat_of(ride, "friend")["drives"])
        self.assertFalse(rides.seat_of(ride, "me")["drives"])

    def test_it_may_set_off_and_not_stop_or_stop_only(self):
        for more, key in (("start: 1", "start"), ("stop: 3", "stop")):
            ride = self.shot(f"ride: {{kind: car, {more}}}")["shots"]["s01"]["ride"]
            self.assertIn(key, ride)

    def test_two_that_meet_between_two_checks_are_refused(self):
        rows = [{"kind": "car", "at": -12.2, "speed": 20}, {"kind": "car", "at": 12.2, "speed": -20}]  # fmt: skip
        self.assertEqual(rides.meet(rows, 0.59), (0, 1))
        self.assertIsNone(rides.meet(rows, 0.4))

    def test_a_crowd_fits_in_every_place(self):
        for kind in set(sm.PLACES) - {"city", "map"}:
            for way in ("street", "around", "queue"):
                with self.subTest((kind, way)):
                    s = self.shot(f"place: {{kind: {kind}}}, crowd: {{count: 3, as: {way}}}")  # fmt: skip
                    self.assertTrue(s["shots"]["s01"]["crowd"])

    def test_a_motor_ends_with_the_ride_and_the_waves_with_the_shot(self):
        story = "shots: {a: {seconds: 0.8, place: {kind: beach}}, b: {seconds: 4, ride: {kind: car, stop: 3}, place: {kind: road}}}"  # fmt: skip
        spec = sm.read_story(story, pathlib.Path("."))
        with mock.patch.object(effects, "mix") as mix:
            sm.make_effects(spec, pathlib.Path("."), pathlib.Path("."))
        rows, second = mix.call_args.args[0], sm.starts(spec)[0]["b"]
        for _at, name, _db, *until in rows:
            if name == "waves":
                self.assertLessEqual(until[0], second)
            if name == "engine":
                self.assertAlmostEqual(until[0], second + 3)

    def test_a_helmet_leaves_the_glasses_on(self):
        story = "character: {wear: glasses}\nshots: {a: {seconds: 2, place: {kind: road}, ride: motorbike}}"  # fmt: skip
        look = sm.picture_of(sm.read_story(story, pathlib.Path(".")), "a")["character"]
        self.assertEqual({x["kind"] for x in look["clothes"]["wear"]}, {"glasses", "helmet"})  # fmt: skip

    def test_a_motorbike_brings_helmets(self):
        def hats(more):
            made = sm.picture_of(self.shot(f"ride: {more}, friend: stand"), "s01")
            return ["helmet" in str(made[k]) for k in ("character", "friend")]

        self.assertEqual(hats("motorbike"), [True, True])
        self.assertEqual(hats("{kind: motorbike, helmet: false}"), [False, False])
        self.assertEqual(hats("car"), [False, False])

    def test_all_of_a_vehicle_is_in_the_picture(self):
        for kind, v in rides.KINDS.items():
            for camera in ("front", "side", "wide"):
                for size in ((1080, 1920), (1920, 1080)):
                    at, to, lens = rides.view({"kind": kind}, camera, size)
                    d = [b - a for a, b in zip(at, to)]
                    n = math.hypot(*d)
                    f = [x / n for x in d]
                    flat = math.hypot(f[0], f[1])
                    r = [f[1] / flat, -f[0] / flat, 0]
                    u = [r[1] * f[2], -r[0] * f[2], r[0] * f[1] - r[1] * f[0]]
                    long, wide, high = v["size"]
                    for x, y, z in itertools.product((-long / 2, long / 2), (-wide / 2, wide / 2), (0, high)):  # fmt: skip
                        q = [x - at[0], y - at[1], z - at[2]]
                        deep, side, up = (
                            sum(a * b for a, b in zip(q, k)) for k in (f, r, u)
                        )
                        for off, px in ((side, size[0]), (up, size[1])):
                            seen = abs(off / deep) * lens / 36 * max(size) / px
                            with self.subTest((kind, camera, size)):
                                self.assertLess(seen, 0.5)

    def test_the_two_lanes_leave_room(self):
        width = max(v["size"][1] for v in rides.KINDS.values())
        self.assertGreaterEqual(rides.FAR_LANE - rides.LANE, width)

    def test_it_sounds_only_while_it_goes(self):
        self.assertEqual(rides.cues({"kind": "car", "speed": 0}, 4), [])
        rows = rides.cues({"kind": "car", "speed": 7, "start": 1, "stop": 3}, 4)
        self.assertTrue(all(1 <= t < 3 for t, _n, _db in rows))
        self.assertEqual(rows[-1][1], "brake")
        self.assertEqual({n for _t, n, _db in rides.cues({"kind": "bicycle", "speed": 3}, 4)}, {"bell"})  # fmt: skip
        self.assertTrue(
            all(n in effects.NAMES for n, _db, _s in effects.AROUND.values())
        )

    def test_every_place_is_built_and_has_an_end(self):
        self.assertEqual(set(sm.PLACES), set(sm.REACH))
        stage = "".join((sm.HERE / f"prod_stickman_{n}.py").read_text(encoding="utf-8") for n in ("places", "rooms", "dread", "stop"))  # fmt: skip
        old = {"street", "room", "office", "cafe", "studio", "city", "map"}
        for kind in set(sm.PLACES) - old:
            self.assertIn(f"def {kind}(place, rnd):", stage)

    def test_words_high_in_the_picture(self):
        spec = self.shot('say: [{text: "low", to: 1}, {text: "high", at: 1, where: top}]')  # fmt: skip
        low, high = sm.captions(spec, lambda x, *_: [x]).split("Dialogue: ")[1:3]
        self.assertNotIn("an8", low)
        self.assertIn("an8", high)
        with self.assertRaises(SystemExit):
            self.shot('say: [{text: "x", where: left}]')

    def test_the_door_of_the_ruin(self):
        def place(more):
            return self.shot(f"place: {{kind: {more}}}")["shots"]["s01"]["place"]

        usual, shut = place("ruin"), place("ruin, door: shut, keys: 2")
        self.assertEqual((usual["door"], usual["under"], usual["keys"]), ("ajar", "none", 0))  # fmt: skip
        self.assertEqual((shut["door"], shut["under"], shut["keys"]), ("shut", "none", 2))  # fmt: skip
        self.assertEqual(place("ruin, under: feet")["door"], "shut")
        self.assertNotIn("door", place("room"))
        self.assertEqual(place("ruin, knob: turn")["door"], "shut")
        self.assertEqual(place("ruin, bed: paper")["bed"], "paper")
        self.assertNotIn("bed", usual)
        self.assertEqual([place(f"doorstep{x}")["shoes"] for x in ("", ", shoes: 2")], [1, 2])  # fmt: skip
        self.assertEqual(place("ruin_yard, shoes: 2")["shoes"], 2)
        self.assertNotIn("shoes", place("ruin_yard"))
        self.assertEqual(place("ruin_yard, watcher: false")["watcher"], False)
        step = place("ruin_yard, shoes: 2, bin: 2.5, prints: true")
        self.assertEqual([step[k] for k in ("bin", "prints")], [2.5, True])
        # pictures made before its colours by day changed are not used again; those of the night are
        self.assertEqual(place("ruin_yard, time: day")["by_day"], 2)
        self.assertNotIn("by_day", place("ruin_yard, time: night"))
        self.assertEqual(place("ruin_yard, bin: open")["bin"], "open")
        self.assertFalse({"feet", "bin", "prints"} & set(place("ruin_yard, feet: none, bin: false, prints: false")))  # fmt: skip
        for wrong in ("feet: tight", "feet: big, shoes: 1", "bin: full", "bin: true", "bin: 1.9", "prints: 3"):  # fmt: skip
            with self.subTest(wrong), self.assertRaises(SystemExit):
                place(f"ruin_yard, {wrong}")
        more = place("ruin, peephole: true, note: 1.4, knocked: 0, table: true, sky: dark")  # fmt: skip
        self.assertEqual([more[k] for k in ("door", "peephole", "note", "knocked", "table", "sky")], ["shut", True, 1.4, 0, True, "dark"])  # fmt: skip
        self.assertEqual(place("ruin, table: empty")["table"], "empty")
        self.assertEqual(place("ruin, note: 0")["note"], 0)
        self.assertEqual(set(usual), {"door", "under", "keys", "kind", "time", "color", "seed"})  # fmt: skip
        self.assertEqual(place("ruin, lit: [keys, door]")["lit"], ["door", "keys"])
        self.assertEqual(place("ruin, lit: clock")["lit"], ["clock"])
        self.assertNotIn("lit", place("ruin"))
        for wrong in ("ruin, door: ajar, peephole: true", "ruin, door: ajar, note: true", "ruin, knocked: true", "ruin, peephole: 2", "ruin, table: full", "ruin, sky: red", "ruin, lit: cat", "ruin, lit: [door, cat]", "room, lit: door", "room, note: true", "ruin_yard, watcher: 3", "ruin_yard, watcher: 0", "ruin_yard, shoes: 4", "forest, shoes: 1", "ruin, door: open", "ruin, under: hands", "ruin, door: ajar, under: feet", "ruin, keys: 4", "ruin, keys: 1.5", "room, door: shut", "street, keys: 1",
                      "ruin, shoes: 1", "doorstep, keys: 1", "doorstep, shoes: 4", "ruin, knob: off", "ruin, door: ajar, knob: turn", "ruin, bed: big"):  # fmt: skip
            with self.subTest(wrong), self.assertRaises(SystemExit):
                place(wrong)

    def test_the_places_to_be_afraid_in(self):
        for kind, open_ in (("forest", True), ("ruin_yard", True), ("ruin", False), ("doorstep", False)):  # fmt: skip
            with self.subTest(kind):
                place = self.shot(f"place: {{kind: {kind}}}")["shots"]["s01"]["place"]
                self.assertEqual((place["kind"], place["time"]), (kind, "night"))
                self.assertEqual(kind in sm.OPEN, open_)
                self.assertEqual(effects.AROUND[kind][0], "wind")
                if open_:
                    self.shot(f"place: {{kind: {kind}, weather: storm}}")
                else:
                    with self.assertRaises(SystemExit):
                        self.shot(f"place: {{kind: {kind}, weather: storm}}")

    def test_what_does_not_go_together_is_refused(self):
        for more in (
            "ride: rocket",
            "ride: {speed: 3}",
            "ride: car, do: walk",
            "ride: car, place: {kind: room}",
            "ride: car, camera: crowd, crowd: 5",
            "ride: car, crowd: 5",
            "ride: bicycle, friend: stand",
            "ride: {kind: car, driver: friend}",
            "ride: {kind: bus, driver: friend}, friend: stand",
            "ride: {kind: car, speed: 0, start: 1}",
            "ride: {kind: car, start: 1, stop: 2}",
            "ride: {kind: car, stop: 1}",
            "ride: {kind: car, helmet: maybe}",
            "ride: {kind: car, speed: 20}, seconds: 40",
            "traffic: car",
            "traffic: []",
            "traffic: [{kind: motorbike, speed: 3}]",
            "traffic: [{kind: car, at: 0}, {kind: car, at: 1}]",
            "traffic: [{kind: car, at: -5, speed: 6}, {kind: bus, at: 4}]",
            "traffic: [car], place: {kind: beach}",
            "traffic: [{kind: car, at: 42}], place: {kind: street}",
            "ride: car, do: eat",
            "ride: car, hold: box",
            "ride: {kind: car, driver: friend}, friend: eat",
            "traffic: [car], do: walk, friend: walk",
        ):
            with (
                self.subTest(more),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                self.shot(more)


class MoreTest(unittest.TestCase):
    """Sizes, three in a shot, touches, animals, weather, cards, changes and recorded voices."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src = pathlib.Path(folder.name)

    def shot(self, text, top=""):
        return sm.read_story(
            f"{top}\nshots:\n  s01: {{seconds: 3, {text}}}\n", self.src
        )

    def refused(self, words, text, top=""):
        with (
            contextlib.redirect_stderr(io.StringIO()) as said,
            contextlib.redirect_stdout(said),
            self.assertRaises(SystemExit) as e,
        ):
            self.shot(text, top)
        self.assertIn(words, f"{e.exception}{said.getvalue()}")

    def test_the_feet_stay_where_they_are_at_every_size(self):
        for name in wardrobe.BODIES:
            size = bodies.SIZES[name]
            (x, y, up), (wide, _w, high) = bodies.sized((3.0, 0.6), size, {"hip": 0.8})
            self.assertAlmostEqual(x + wide * 3.0, 3.0)
            self.assertAlmostEqual(y + wide * 0.6, 0.6)
            self.assertEqual(up + high * 0.0, 0.0)
            seat = bodies.sized((0, 0), size, {"hip": 0.5, "seated": True})
            self.assertAlmostEqual(seat[0][2] + high * 0.5, 0.5)

    def test_an_adult_keeps_the_key_of_the_picture(self):
        plain = sm.keys_of(self.shot("do: stand, friend: wave"))
        same = sm.keys_of(self.shot("do: stand, friend: wave", "character: {body: adult}\nintro: hi\noutro: bye\ntransition: fade"))  # fmt: skip
        self.assertEqual(plain, same)
        for more in ("touch: hug", "pet: dog", "third: stand", "place: {kind: street, weather: rain}"):  # fmt: skip
            self.assertNotEqual(plain, sm.keys_of(self.shot(f"do: stand, friend: wave, {more}")), more)  # fmt: skip

    def test_an_elder_is_grey_and_bent(self):
        look = self.shot("do: stand", "character: {body: elder}")["character"]
        self.assertEqual(
            look["clothes"]["hair"]["color"], sm.ps.colour(bodies.GREY, "")
        )
        look = self.shot("do: stand", 'character: {body: elder, hair: {kind: bun, color: "#000000"}}')["character"]  # fmt: skip
        self.assertEqual(look["clothes"]["hair"]["color"], [0, 0, 0])
        p = moves.pose([act("stand")], 1.0)
        self.assertGreater(bodies.bent(p, "elder")["lean"], p["lean"] + 0.1)
        self.assertIs(bodies.bent(p, "big"), p)

    def test_clothes_of_a_shot_keep_the_size(self):
        spec = self.shot("do: stand, outfit: suit", "character: {body: child}")
        self.assertEqual(spec["shots"]["s01"]["looks"]["character"]["body"], "child")

    def test_three_talk_and_each_has_a_mouth(self):
        spec = sm.read_story("shots:\n  s01:\n    talk: [{who: third, text: a}, {who: me, text: b}, {who: friend, text: c}]\n", self.src)  # fmt: skip
        s = spec["shots"]["s01"]
        self.assertEqual([c[1] for c in s["cuts"]], ["both", "me", "friend"])
        sm.hear(spec, self.src, self.src)
        for k in ("mouth", "friend_mouth", "third_mouth"):
            self.assertTrue(any(x[2] for x in s[k]), k)
        shot = sm.picture_of(spec, "s01")["shot"]
        self.assertEqual(shot["third"]["lips"], s["third_mouth"])

    def test_who_touches_comes_close_and_goes_back_without_a_jump(self):
        for do in bodies.TOUCHES:
            row = {"do": do, "at": 1.0, "seconds": bodies.TOUCHES[do]}
            self.assertEqual(bodies.near(row, 0.5), 0)
            self.assertEqual(bodies.near(row, 1.0), 1)
            self.assertEqual(bodies.near(row, 5.0), 0)
            for side, by in ((1, True), (-1, False)):
                last = None
                for i in range(24 * 5):
                    p = moves.pose([act("stand")], i / 24)
                    p, go, sure = bodies.posed(p, row, i / 24, side, -0.5 * side, (1.0, 1.0), by)  # fmt: skip
                    self.assertTrue(0 <= sure <= 1)
                    self.assertTrue(all(f[2] >= 0.049 for f in p["feet"]))
                    if last:
                        self.assertLess(math.dist(last, go), 0.13, f"{do} {side} {i}")
                    last = go
                self.assertAlmostEqual(math.hypot(*last), 0, 3)

    def test_hands_that_meet_are_within_reach(self):
        for mine, other in ((1.0, 1.0), (1.0, 0.64), (0.94, 1.14)):
            for do in ("shake", "highfive", "push"):
                row = {"do": do, "at": 1.0, "seconds": 1.0}
                far = bodies.APART[do] * (mine + other) / 4
                hands = bodies.hold_of(row, 1.0, 1, (-far, 0), (far, 0), (mine, other))
                shoulder = (-far + 0.06, 0, 1.28 * mine)
                self.assertLess(math.dist(shoulder, hands[1]), 0.72 * mine + 0.12, (do, mine, other))  # fmt: skip

    def test_two_right_hands_meet(self):
        for do in ("shake", "highfive"):
            row = {"do": do, "at": 1.0, "seconds": 1.0}
            a = bodies.hold_of(row, 1.2, 1, (-0.4, 0), (0.4, 0), (1, 1))[1]
            b = bodies.hold_of(row, 1.2, -1, (0.4, 0), (-0.4, 0), (1, 1))[1]
            self.assertLess(math.dist(a, b), 0.12)

    def test_what_cannot_touch_is_refused(self):
        self.refused("it takes two", "touch: hug")
        self.refused("holds a phone", "friend: stand, hold: phone, touch: hug")
        self.refused("does walk", "friend: walk, do: walk, touch: hug")
        self.refused("touch.who", "friend: stand, touch: {do: hug, who: [me, third]}")
        self.refused("after the one before", "friend: stand, touch: [{do: hug, at: 0.5}, {do: push, at: 1}]")  # fmt: skip
        self.refused("not in a shot with a ride", "friend: stand, ride: car, place: {kind: road}, touch: hug")  # fmt: skip
        go = "[{move: walk}, {at: 0.5, move: stand}]"
        self.shot(f"do: {go}, friend: {{do: {go}}}, touch: {{do: hug, at: 1.5}}")

    def test_every_animal_does_everything_over_the_ground(self):
        for kind in pets.KINDS:
            for do in pets.DOES:
                for i in range(60):
                    p = pets.pose(kind, do, i / 12)
                    self.assertTrue(all(f[2] >= 0 for f in p["feet"]), (kind, do))
                    self.assertGreaterEqual(
                        p["head"][2], pets.KINDS[kind]["head"] * 0.9
                    )
                    self.assertGreater(p["up"], 0.05)
        self.assertEqual(pets.pose("cat", "sleep", 1)["lid"], 1.0)

    def test_an_animal_calls_with_its_own_voice(self):
        s = self.shot("do: stand, pet: [{kind: dog, do: call}, cat]")["shots"]["s01"]
        self.assertEqual({c[1] for c in pets.cues(s["pets"], 3)}, {"bark"})
        for k in pets.KINDS.values():
            self.assertTrue(k["sound"] is None or k["sound"] in effects.NAMES)

    def test_an_animal_goes_along(self):
        s = self.shot("do: walk, pet: dog")["shots"]["s01"]
        self.assertEqual(s["pets"][0]["do"], "walk")
        self.refused("walks or runs along", "do: walk, pet: {kind: dog, do: sit}")
        self.refused("does not sit", "do: stand, pet: {kind: elephant, do: sit}")
        self.refused("one to 4", "do: stand, pet: [dog, dog, dog, dog, dog]")

    def test_it_rains_outside_only(self):
        self.refused("outdoors", "place: {kind: kitchen, weather: rain}")
        s = self.shot("place: {kind: kitchen}", "place: {kind: road, weather: rain}")["shots"]["s01"]  # fmt: skip
        self.assertNotIn("weather", s["place"])
        s = self.shot("do: stand", "place: {kind: road, weather: storm}")["shots"][
            "s01"
        ]
        self.assertEqual(s["place"]["weather"], "storm")
        names = {c[1] for c in effects.around("park", 3, "storm")}
        self.assertEqual(names, {"rain", "wind", "thunder"})
        self.assertEqual({c[1] for c in effects.around("park", 3)}, {"birds"})
        self.shot("place: {weather: off}", "place: {kind: road, weather: rain}")

    def test_a_sound_again_and_again(self):
        def at(**more):
            row = {"play": "heart", **more}
            return [x[0] for x in sm.read_sounds(row, "s01", pathlib.Path("."), 6)]

        self.assertEqual(at(at=1, every=1, until=4), [1, 2, 3])
        self.assertEqual(at(), [0])
        beats = at(every=[1.0, 0.5])
        gaps = [b - a for a, b in itertools.pairwise(beats)]
        self.assertEqual(gaps, sorted(gaps, reverse=True))  # faster and faster
        self.assertTrue(gaps[-1] >= 0.5 and beats[-1] < 6)
        for wrong in ({"every": 0.1}, {"every": [1, 0.5, 0.3]}, {"until": 3}, {"every": "fast"}, {"every": 1, "until": 9}, {"at": 3, "every": 1, "until": 2}):  # fmt: skip
            with self.subTest(wrong), self.assertRaises(SystemExit):
                at(**wrong)

    def test_a_door_creaks_in_the_ruin(self):
        self.assertIn("creak", {c[1] for c in effects.around("ruin", 4)})
        self.assertNotIn("creak", {c[1] for c in effects.around("ruin", 2)})
        self.assertNotIn("creak", {c[1] for c in effects.around("ruin", 9, None, True)})  # fmt: skip
        self.assertNotIn("creak", {c[1] for c in effects.around("ruin_yard", 9)})

    def test_every_new_sound_is_made(self):
        for name in ("clap", "rain", "wind", "thunder", "bark", "meow", "cluck", "moo", "trumpet", "creak", "whisper", "heart", "laugh", "knock", "breath", "lid"):  # fmt: skip
            x = effects.made(name, 1)
            self.assertAlmostEqual(float(abs(x).max()), 0.5, 2, name)

    def test_cards_shift_the_shots_and_a_change_does_not(self):
        plain = self.shot("do: stand")
        with_cards = self.shot("do: stand", "intro: {title: hi, seconds: 2}\noutro: {title: bye, seconds: 1}")  # fmt: skip
        self.assertEqual(sm.starts(plain), ({"s01": 0.0}, 3.0))
        self.assertEqual(sm.starts(with_cards), ({"s01": 2.0}, 6.0))
        rows = sm.pieces(with_cards)
        self.assertEqual([r[0] for r in rows], ["intro", "shots/s01", "outro"])
        self.assertEqual([r[1] for r in rows], [0.0, 2.0, 5.0])
        self.assertEqual([r[2] for r in rows], ["none", "fade", "fade"])
        graph = cards.joined([(at, c) for _n, at, c in rows], 24)
        self.assertIn("offset=2.000000", graph)
        self.assertIn("offset=5.000000", graph)
        self.assertTrue(graph.endswith("[clip]"))

    def test_the_sounds_come_after_all_videos(self):
        spec = self.shot("do: stand", "intro: hi")
        spec["music"] = {"level": 0}
        inputs, graph = sm.sound_graph(spec, "m.wav", -14, videos=2)
        self.assertEqual(inputs, ["m.wav"])
        self.assertIn("[2:a]", graph)
        self.assertIn("[1:a]", sm.sound_graph(spec, "m.wav", -14)[1])

    def test_the_story_and_a_shot_choose_the_change(self):
        text = "transition: slide\nshots:\n  a: {seconds: 1}\n  b: {seconds: 1}\n  c: {seconds: 1, transition: none}\n"  # fmt: skip
        spec = sm.read_story(text, self.src)
        self.assertEqual([s["transition"] for s in spec["shots"].values()], ["none", "slide", "none"])  # fmt: skip
        self.refused("nothing comes before", "transition: fade")
        self.refused("transition", "do: stand", "transition: dissolve")

    def test_what_the_first_review_found(self):
        self.refused("no third", "talk: [{who: me, text: a, camera: third}]")
        # each animal calls when its mouth opens
        rows = [{"kind": "dog", "do": "call"}, {"kind": "cat", "do": "call"}]
        first = {}
        for t, sound, _db in pets.cues(rows, 3):
            first.setdefault(sound, t)
        self.assertAlmostEqual(first["bark"], 0.12)
        self.assertAlmostEqual(first["meow"], 0.12 + 1.3 - pets.LATE)
        # too few pictures a second for a change: a cut
        self.assertNotIn("xfade", cards.joined([(0, "none"), (2, "fade")], 1))
        self.assertIn("xfade", cards.joined([(0, "none"), (2, "fade")], 12))
        # a line with only a voice can be looked at before it is recorded
        data = {"shots": {"s": {"talk": [{"who": "me", "voice": "x.wav"}]}}}
        self.assertEqual(voices.without(data, self.src)["shots"]["s"]["talk"][0]["text"], "...")  # fmt: skip

    def test_two_recordings_with_one_stem_are_refused(self):
        data = {"shots": {"a": {"voice": "take.wav"}, "b": {"voice": "take.mp3"}}}
        with tempfile.TemporaryDirectory() as a, self.assertRaisesRegex(ValueError, "called take"):  # fmt: skip
            voices.tidy(data, self.src, a, self.src / "voices")

    def test_what_the_second_review_found(self):
        # one table for two shots, and captions with times
        shot = {"voice": "x.wav", "say": [{"text": "a", "at": 5, "to": 6}]}
        out = voices.without({"shots": {"a": shot, "b": shot}}, self.src)["shots"]
        self.assertNotIn("voice", out["b"])
        self.assertGreaterEqual(out["a"]["seconds"], 6)
        # hands of a child and a tall one meet, each within its own reach
        row = {"do": "highfive", "at": 1, "seconds": 0.5}
        small, big = bodies.SIZES["child"][1], bodies.SIZES["tall"][1]
        far = bodies.APART["highfive"] / 2
        me, other = (-far * small, 0.0), (far * big, 0.0)
        left = bodies.hold_of(row, 1.2, 1, me, other, (small, big))[1]
        right = bodies.hold_of(row, 1.2, -1, other, me, (big, small))[1]
        self.assertAlmostEqual(left[2], right[2])
        self.assertAlmostEqual(left[0], -0.05)
        self.assertAlmostEqual(right[0], 0.05)
        # an animal stands when who it goes with stands
        stand = pets.pose("dog", "stand", 2.0)
        self.assertEqual(pets.going("dog", "walk", 2.0, 0.0)["feet"], stand["feet"])
        self.assertEqual(pets.going("dog", "walk", 2.0, 1.0), pets.pose("dog", "walk", 2.0))  # fmt: skip
        self.assertGreater(pets.pose("buffalo", "call", 0.7)["mouth"], 0.8)

    def test_the_edge_of_a_slide_is_cut_off(self):
        for name, wider in (("slide", 2), ("up", 2), ("fade", 0)):
            graph = cards.joined([(0, "none"), (2, name)], 24)
            self.assertEqual(graph.count(cards.WIDER), wider, name)
            self.assertEqual(graph.count("crop=iw-8:ih-8:4:4"), wider // 2, name)

    def test_a_channel_is_on_both_cards(self):
        spec = self.shot("do: stand", "channel: {name: ก้าน}\nintro: true\noutro: {title: bye, button: go}")  # fmt: skip
        self.assertEqual((spec["intro"]["name"], spec["outro"]["name"]), ("ก้าน", "ก้าน"))
        self.refused("title", "do: stand", "intro: true")
        self.refused(
            "is not in the project", "do: stand", "intro: {title: a, logo: no.png}"
        )
        (self.src / "bad.png").write_text("no picture")
        self.refused("not a picture", "do: stand", "intro: {title: a, logo: bad.png}")

    def test_what_is_still_to_be_recorded_is_told_and_left_out(self):
        data = {"recorded": True, "shots": {"a": {"voice": "a.wav", "say": "สวัสดีครับ"}, "b": {"talk": [{"who": "me", "voice": "b.wav", "text": "ไปไหน", "mood": "happy"}]}}}  # fmt: skip
        told = voices.to_read(data, self.src)
        for words in ("a.wav", "สวัสดีครับ", "b.wav", "ไปไหน", "happy"):
            self.assertIn(words, told)
        self.assertEqual(len(voices.missing(data, self.src)), 2)
        spec = sm.read_story(voices.without(data, self.src), self.src)
        self.assertIsNone(spec["shots"]["a"]["voice"])
        self.assertEqual(data["shots"]["a"]["voice"], "a.wav")

    def test_no_three_in_a_ride_and_no_child_at_the_wheel(self):
        self.refused("with three", "third: stand, ride: car, place: {kind: road}")
        self.refused("cannot drive", "ride: car, place: {kind: road}", "character: {body: child}")  # fmt: skip
        self.shot("ride: {kind: car, driver: friend}, friend: stand, place: {kind: road}", "character: {body: child}")  # fmt: skip

    def test_the_look_is_of_the_story_or_of_a_shot(self):
        def looks(more, own=""):
            spec = self.shot(f"do: stand{own}", more)
            return spec["shots"]["s01"]["look"], sm.picture_of(spec, "s01").get("look")

        self.assertEqual(looks("look: 2d"), ("2d", "2d"))
        self.assertEqual(looks("look: 2.5"), ("2.5d", "2.5d"))
        self.assertEqual(looks("look: 2d", ", look: 2.5D"), ("2.5d", "2.5d"))
        for usual in (looks(""), looks("look: 3d"), looks("look: 2d", ", look: 3d")):
            self.assertEqual(
                usual, (None, None)
            )  # the key is as it was before there were looks
        self.refused("look", "do: stand", "look: 4d")
        self.refused("look", "do: stand, look: flat")

    def test_every_mood_has_a_way_to_stand_and_to_talk(self):
        self.assertEqual(set(manner.MANNERS), set(moves.MOODS))
        for mood in moves.MOODS:
            for move in moves.MANNERED:
                acts = [{**act(move), "mood": mood}]
                was = moves.pose(acts, 0)
                for i in range(1, 120):
                    p = moves.pose(acts, i / 24)
                    for a, b in zip(was["hands"], p["hands"], strict=True):
                        self.assertLess(math.dist(a, b), 0.22, (mood, move, i))
                    hip = [0, 0, p["hip"]]
                    for foot in p["feet"]:
                        self.assertLess(math.dist(foot, hip), 0.86, (mood, move))
                    was = p
        said = [
            moves.pose([{**act("talk"), "mood": m}], 1.0)["hands"] for m in moves.MOODS
        ]
        self.assertGreater(len({str(x) for x in said}), 13)

    def test_a_foot_on_the_ground_stays_where_it_is(self):
        for move in ("walk", "run"):
            for i in range(200):
                a, b = (moves.pose([act(move)], t) for t in (i / 100, i / 100 + 0.01))
                for p, q in zip(a["feet"], b["feet"], strict=True):
                    if move == "walk" and p[2] == q[2] == 0.05:
                        self.assertAlmostEqual(q[0] - p[0], -0.01 * moves.SPEED[move])

    def test_every_mood_has_a_face_that_can_be_mixed(self):
        self.assertEqual(set(feel.FEELS), set(moves.MOODS))
        seen = set()
        for mood in moves.MOODS:
            for k in range(20):
                p = moves.pose([{**act("stand"), "mood": mood}, {**act("laugh", 0.5), "mood": mood}], k / 10)  # fmt: skip
                x = dict(zip(feel.NAMES, p["face"], strict=True))
                upper, lower = feel.lids(x, p["shut"])
                self.assertGreaterEqual(upper, lower - 1e-9, mood)
                parts = feel.mouth(x)
                (_w, _c, _s, top, low), hole = parts["line"], parts["hole"]
                self.assertTrue(low < hole[4] <= hole[3] < top, mood)
                self.assertGreaterEqual(parts["teeth"][4], hole[4] - 1e-9)
            seen.add(tuple(round(v, 3) for v in moves.pose([{**act("stand"), "mood": mood}], 0.5)["face"]))  # fmt: skip
        self.assertEqual(len(seen), len(moves.MOODS))

    def test_a_gaze_goes_to_one_who_is_there_and_ends_with_its_line(self):
        self.refused("cannot look at third", "do: stand, friend: stand, gaze: third")
        self.refused("cannot look at me", "do: stand, gaze: me")
        self.refused("gaze", "gaze: {up: true}, talk: [{who: me, text: Hi, do: sit, gaze: up}]")  # fmt: skip
        rows = talk.acts(
            [
                {"who": "me", "at": 0.3, "end": 1.0, "gaze": "up"},
                {"who": "friend", "at": 1.2, "end": 2.0},
            ],
            "me",
        )
        self.assertEqual([r.get("gaze") for r in rows], [None, "up", None])
        sits = [{**act("sit"), "gaze": "up", "then": [0.8, None]}]
        self.assertEqual([moves.pose(sits, t)["gaze"] for t in (0.5, 1)], ["up", None])

    def test_shut_eyes_meet_and_the_voice_opens_the_mouth(self):
        x = dict(feel.USUAL)
        self.assertAlmostEqual(*feel.lids(x, 1))
        self.assertGreater(feel.lids({**x, "joy": 1}, 1)[0], feel.lids(x, 1)[0])
        face = list(x.values())
        wide = dict(zip(feel.NAMES, feel.speaking(face, [1, 0, 1]), strict=True))
        self.assertGreater(wide["gape"], 0.7)
        self.assertEqual(feel.speaking(face, [0, 0, 0]), face)
        for t in range(50):
            aside, up = feel.eyes({**x, "aside": 0.9, "up": -0.9}, (1, 1), t / 7)
            self.assertTrue(abs(aside) <= 1 and abs(up) <= 1)

    def test_a_story_has_thirty_pictures_a_second(self):
        shot = "shots: {a: {seconds: 2, do: stand}}"
        self.assertEqual(sm.read_story(shot, pathlib.Path("."))["fps"], 30)
        self.assertEqual(
            sm.read_story("fps: 24\n" + shot, pathlib.Path("."))["fps"], 24
        )

    def test_lines_keep_their_width(self):
        with mock.patch.dict(sys.modules, {"bpy": mock.MagicMock(), "mathutils": mock.MagicMock()}):  # fmt: skip
            flat = importlib.import_module("prod_stickman_flat")

        self.assertEqual(flat.straight((3, -4, 1.5), (0, 0, 1)), (0, -5, 1.5))
        same = [(1, 0.02), (2, 0.0201), (3, 0.0199)]
        self.assertEqual(flat.widths(same), [(1, 0.02)])
        cut = [*same, (4, 0.05), (5, 0.05), (6, 0.02)]  # nothing in between at a cut
        self.assertEqual(flat.widths(cut), [(1, 0.02), (3, 0.02), (4, 0.05), (5, 0.05), (6, 0.02)])  # fmt: skip

    def test_a_crowd_of_children(self):
        s = self.shot("do: stand, place: {kind: classroom}, crowd: {count: 6, as: around, body: child}")["shots"]["s01"]  # fmt: skip
        self.assertTrue(all(b["look"]["body"] == "child" for b in s["crowd"]["bodies"]))
        self.refused("body", "do: stand, crowd: {count: 6, body: giant}")


class ScreenTest(unittest.TestCase):
    """The big head, two halves beside each other, names, cards and key words."""

    CAST = "character: {tag: ก}\nfriend: {tag: {text: ข, color: '#112233'}}\n"

    def read(self, text):
        return sm.read_story(text, pathlib.Path("."))

    def refused(self, *stories):
        for text in stories:
            with (
                self.subTest(text),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                self.read(text)

    def halves(self, halves, more=""):
        return self.read(f"{self.CAST}shots:\n  a: {{seconds: 3, {more}split: [{halves}]}}\n")  # fmt: skip

    def test_a_big_head_brings_what_is_usual_for_it(self):
        shot = "shots: {a: {seconds: 1, do: wave, place: {kind: park}}, b: {seconds: 1, do: wave, place: {kind: studio}}}\n"
        chibi, usual = self.read("style: chibi\n" + shot), self.read(shot)
        p = sm.picture_of(chibi, "a")
        self.assertEqual((p["look"], p["face"], p["soft"]), ("2.5d", ["simple", 2], 1))
        self.assertNotIn("soft", sm.picture_of(chibi, "b"))  # its colour was asked for
        for k in ("soft", "style", "tags"):
            self.assertNotIn(k, sm.picture_of(usual, "a"))
        self.assertNotIn("tags", sm.picture_of(usual, "a")["shot"])
        full = self.read("style: chibi\nlook: 3d\nbackdrop: full\nface: dots\n" + shot)  # fmt: skip
        self.assertNotIn("soft", sm.picture_of(full, "a"))
        self.assertNotIn("face", sm.picture_of(full, "a"))
        self.refused("backdrop: blue\n" + shot, "face: big\n" + shot)

    def test_a_tag_under_a_number_card_has_a_key_of_its_own(self):
        text = (
            "headline: x\ncharacter: {tag: a}\nshots: {a: {seconds: 1, do: wave%s}}\n"
        )
        self.assertNotIn("under", sm.picture_of(self.read(text % ""), "a")["shot"])
        shot = sm.picture_of(self.read(text % ", number: {to: 4, title: b}"), "a")[
            "shot"
        ]
        self.assertEqual(1, shot["under"])

    def test_a_big_head_has_hair_of_its_own_for_every_kind(self):
        self.assertEqual(sm.picture_of(self.read("style: chibi\nshots: {a: {seconds: 1, do: wave}}\n"), "a")["style"], ["chibi", 3])  # fmt: skip
        text = (sm.HERE / "prod_stickman_chibi.py").read_text(encoding="utf-8")
        table = text[text.index("ENDS = {") : text.index("def along(")]
        for kind in wardrobe.HAIR:
            self.assertIn(f'"{kind}":', table)

    def test_two_halves_have_a_character_and_a_place_each(self):
        s = self.halves("{do: wave, number: 5}, {mood: sad, place: {kind: park}, number: {to: 7, card: false}}")  # fmt: skip
        left, right = sm.picture_of(s, "a")["split"]
        self.assertEqual([x["size"] for x in (left, right)], [[362, 1286]] * 2)
        self.assertEqual((left["place"]["kind"], right["place"]["kind"]), ("street", "park"))  # fmt: skip
        self.assertEqual([x["shot"]["tags"]["me"]["text"] for x in (left, right)], ["ก", "ข"])  # fmt: skip
        self.assertEqual(right["character"], s["friend"])
        numbers = [x["number"] for x in s["shots"]["a"]["split"]]
        self.assertEqual([x.get("card") for x in numbers], [True, None])
        same = self.halves("{who: me}, {who: me, tag: ค, outfit: suit}")
        a, b = sm.picture_of(same, "a")["split"]
        self.assertEqual(b["shot"]["tags"]["me"]["text"], "ค")
        self.assertNotEqual(a["character"], b["character"])
        self.assertEqual(a["character"], same["character"])

    def test_a_split_is_put_together_as_a_picture_like_the_others(self):
        from PIL import Image

        s = self.halves("wave, wave")

        def made(order, title):
            col = (255, 0, 0, 255) if title.endswith("left") else (0, 0, 255, 255)
            Image.new("RGBA", (180, 640), col).save(pathlib.Path(order["folder"], "0001.png"))  # fmt: skip

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sm, "blender", made), mock.patch.object(sm, "order", lambda _s, _n, folder, **_k: {"folder": folder}):  # fmt: skip
            sm.drawn(s, "a", pathlib.Path(tmp), "a")
            with Image.open(pathlib.Path(tmp, "0001.png")) as im:
                self.assertEqual((im.mode, im.size), ("RGBA", tuple(sm.render_size(s))))
                w, h = im.size
                self.assertEqual([im.getpixel((x, h // 2))[:3] for x in (5, w // 2, w - 5)], [(255, 0, 0), (255, 255, 255), (0, 0, 255)])  # fmt: skip

    def test_a_split_is_two_simple_halves(self):
        for halves in ("wave", "wave, wave, wave", "{friend: wave}, wave", "{seconds: 2}, wave", "{who: dog}, wave"):  # fmt: skip
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):  # fmt: skip
                self.halves(halves)
        for more in ("do: wave, ", "number: 4, ", "crowd: 5, "):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):  # fmt: skip
                self.halves("wave, wave", more)

    def test_names_are_there_for_who_is_and_can_be_left_out(self):
        s = self.read(self.CAST + "shots: {a: {seconds: 1, do: wave}, b: {seconds: 1, do: wave, friend: wave}, c: {seconds: 1, do: wave, tags: false}}\n")  # fmt: skip
        self.assertEqual([list(x["tags"]) for x in s["shots"].values()], [["me"], ["me", "friend"], []])  # fmt: skip
        self.refused("character: {tag: 'a name that is much too long'}\nshots: {a: {seconds: 1, do: wave}}\n")  # fmt: skip

    def test_a_key_word_has_a_colour_of_its_own(self):
        self.assertEqual(writing.plain("2 * 3 is *six* and *so on*"), "2 * 3 is six and so on")  # fmt: skip
        rows = writing.coloured("ab *cd ef* gh", ["ab cd", "ef gh"], (255, 255, 255))
        yellow, white = (rf"{{\1c{writing.ass(c)}}}" for c in (writing.MARK, (255, 255, 255)))  # fmt: skip
        self.assertEqual(rows, [f"ab {yellow}cd", f"ef {white}gh"])
        self.assertEqual(writing.coloured("a|*b*", ["a", "b"], (255, 255, 255))[1], f"{yellow}b")  # fmt: skip
        self.assertEqual(voices.words_of({"say": "เงิน *หมด*"}), "เงิน หมด")

    def test_stars_in_a_sum_stay(self):
        for text in ("2*3*4 = 24", "2 *3 + 4* 5 = 26", "a*b*c", "**", "5 * 4 * 3"):
            self.assertEqual(writing.plain(text), text)
        self.assertEqual(writing.plain("ปี 2567 *เหลือ 12* บาท"), "ปี 2567 เหลือ 12 บาท")
        self.assertEqual(writing.plain("เหลือ*12*บาท"), "เหลือ12บาท")

    def test_what_is_said_over_a_split_keeps_its_pitch_and_both_places_are_heard(self):
        s = self.halves("{place: {kind: park}}, {place: {kind: beach, weather: rain}}")
        a = s["shots"]["a"]
        self.assertEqual(sm.voices_of({**a, "voice": "n.wav"}), [(0, "n.wav", "teller")])  # fmt: skip
        with mock.patch.object(effects, "mix") as mix:
            sm.make_effects(s, pathlib.Path("."), pathlib.Path("."))
        heard = {r[1] for r in mix.call_args[0][0]}
        for kind, sort in (("park", None), ("beach", "rain")):
            self.assertLessEqual({c[1] for c in effects.around(kind, 3, sort)}, heard)

    def test_a_long_word_at_the_top_fits_and_a_pale_card_can_be_read(self):
        s = self.read("headline: antidisestablishmentarianism\nshots: {a: {seconds: 2, do: wave, number: {to: 4, title: t, color: '#ffffff'}}}\n")  # fmt: skip
        ass = sm.captions(s, lambda row, _size, _wide: [row])
        head = next(x for x in ass.splitlines() if "antidis" in x)
        size = int(re.search(r"\\fs(\d+)", head).group(1))
        self.assertLessEqual(writing.wide("antidisestablishmentarianism", size), 1080)
        self.assertNotIn(r"\1c&HFFFFFF&}t", ass)
        self.assertIn(writing.ass(writing.INK) + "}4", ass)

    def test_many_rows_at_the_top_leave_room_for_the_card(self):
        rows = "|".join("abcdefghijklmno")
        s = self.read(f"headline: '{rows}'\nshots: {{a: {{seconds: 2, do: wave, number: {{to: 4, title: t}}}}}}\n")  # fmt: skip
        ass = sm.captions(s, lambda row, _size, _wide: [row])
        top = [int(m) for m in re.findall(r"\\an7\\pos\(\d+,(\d+)\)", ass)]
        self.assertLess(max(top), 1920 * 0.45)

    def test_rain_in_both_halves_is_heard_once(self):
        s = self.halves("{place: {kind: beach, weather: rain}}, {place: {kind: park, weather: rain}}")  # fmt: skip
        with mock.patch.object(effects, "mix") as mix:
            sm.make_effects(s, pathlib.Path("."), pathlib.Path("."))
        rows = mix.call_args[0][0]
        self.assertEqual(len(rows), len(set(rows)))

    def test_a_split_in_another_size_is_made_again(self):
        a = self.halves("wave, wave")
        b = {**a, "size": [a["size"][0] + 2, a["size"][1]]}
        self.assertNotEqual(sm.picture_of(a, "a"), sm.picture_of(b, "a"))

    def test_a_coat_is_made_again(self):
        with_, without = (self.read(f"character: {{top: {k}}}\nshots: {{a: {{seconds: 1, do: wave}}}}\n") for k in ("coat", "suit"))  # fmt: skip
        self.assertEqual(sm.picture_of(with_, "a")["coat"], 2)
        self.assertNotIn("coat", sm.picture_of(without, "a"))

    def test_a_headline_stays_over_shots_and_pushes_the_number_down(self):
        s = self.read("headline: 'big *news*'\nshots: {a: {seconds: 1, do: wave}, b: {seconds: 1, do: wave, number: {to: 5, title: left}}, c: {seconds: 1, do: wave, headline: none}}\n")  # fmt: skip
        ass = sm.captions(s, lambda row, _size, _wide: [row])
        heads = [x for x in ass.splitlines() if "big" in x]
        self.assertEqual([r"\t(0,140" in x for x in heads], [True, False])
        tops = [int(re.search(r"pos\(\d+,(\d+)\)", x).group(1)) for x in ass.splitlines() if "left" in x or r"\p1" in x]  # fmt: skip
        self.assertGreater(min(tops), 1920 * writing.TOP + 100)
        self.assertEqual(sm.picture_of(s, "a")["shot"]["lift"], True)
        self.assertEqual(sm.picture_of(s, "b")["shot"]["lift"], 2)
        self.assertNotIn("lift", sm.picture_of(s, "c")["shot"])

    def test_two_cards_beside_each_other_are_alike_and_fit(self):
        s = self.halves("{number: {to: 1234567, title: a, after: baht}}, {number: {to: 5, title: b}}")  # fmt: skip
        ass = sm.captions(s, lambda row, _size, _wide: [row])
        sizes = {m for x in ass.splitlines() if x.startswith("Dialogue: 3") for m in re.findall(r"\\fs(\d+)", x)}  # fmt: skip
        self.assertEqual(len(sizes), 1)
        for x in ass.splitlines():
            if m := re.search(r"\\an7\\pos\((\d+),\d+\).*\\p1\}m \d+ 0 l (\d+) 0", x):  # fmt: skip
                left, wide = map(int, m.groups())
                self.assertTrue(left % 540 > 0 and left % 540 + wide < 540, x)
        self.refused("shots: {a: {seconds: 2, do: wave, number: {to: 4, title: x, card: false}}}\n")  # fmt: skip

    def test_the_sounds_of_both_halves_are_heard(self):
        s = self.halves("{do: cheer, number: 5}, {do: cry}")
        with mock.patch.object(effects, "mix") as mix:
            sm.make_effects(s, pathlib.Path("."), pathlib.Path("."))
        self.assertIn("cash" if charts.number_cues(s["shots"]["a"]["split"][0]["number"])[0][1] == "cash" else charts.number_cues(s["shots"]["a"]["split"][0]["number"])[0][1], [r[1] for r in mix.call_args[0][0]])  # fmt: skip


if __name__ == "__main__":
    unittest.main()
