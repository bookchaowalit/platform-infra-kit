"""The parts that were still missing in prod ai stickman: effects, moves as key poses, fingers, another
language and the master files."""

import math
import pathlib
import subprocess
import tempfile
import unittest
from typing import ClassVar

import prod_stickman as sm
import prod_stickman_effects as blasts
import prod_stickman_into as other
import prod_stickman_library as poses
import prod_stickman_master as masters
import prod_stickman_moves as moves
import prod_stickman_sounds as sounds
import prod_stickman_talk as talk

HERE = pathlib.Path(".")


def story(shot="", top=""):
    return sm.read_story(f"{top}\nshots:\n  s1: {{seconds: 3{', ' + shot if shot else ''}}}\n", HERE)  # fmt: skip


def key(spec):
    return sm.picture_of(spec, "s1")


class Effects(unittest.TestCase):
    def test_every_kind_is_drawn_and_in_reach(self):
        for kind in blasts.KINDS:
            for thing in blasts.THINGS if kind == "break" else [None]:
                more = f", thing: {thing}, up: 1" if thing else ""
                row = story(f"effect: {{kind: {kind}{more}}}")["shots"]["s1"]["effects"][0]  # fmt: skip
                seen = 0
                for p in blasts.pieces(row):
                    for t in (0.0, 0.1, 0.4, 1.0, 2.7):
                        if got := p["move"](t):
                            seen += 1
                            at, wide, turn = got
                            self.assertTrue(all(map(math.isfinite, [*at, *wide, *turn])), kind)  # fmt: skip
                            self.assertLess(max(map(abs, at)), 5, kind)
                            self.assertTrue(all(w >= 0 for w in wide), (kind, wide))
                self.assertGreater(seen, 5, kind)

    def test_what_breaks_is_whole_until_then_and_lies_on_the_ground_after(self):
        for thing in blasts.THINGS:
            row = story(f"effect: {{kind: break, thing: {thing}, up: 1, at: 1}}")["shots"]["s1"]["effects"][0]  # fmt: skip
            for p in blasts.pieces(row):
                self.assertAlmostEqual(p["move"](-0.9)[0][2] - p["move"](-1e-6)[0][2], 1, 2)  # fmt: skip
                near, after = p["move"](-1e-6)[0], p["move"](1e-6)[0]
                self.assertLess(math.dist(near, after), 0.01)
                self.assertLess(p["move"](3)[0][2], 0.05)

    def test_the_same_every_time(self):
        row = story("effect: fire")["shots"]["s1"]["effects"][0]
        a, b = ([p["move"](0.7) for p in blasts.pieces(row)] for _ in range(2))
        self.assertEqual(a, b)

    def test_an_effect_has_its_sound(self):
        for kind in blasts.KINDS:
            for at, name, _db in blasts.cues(story(f"effect: {kind}")["shots"]["s1"]["effects"], 3):  # fmt: skip
                self.assertIn(name, sounds.NAMES)
                self.assertLess(at, 3)
        for name in ("splash", "boom", "crackle", "shimmer", "crash", "zap"):
            self.assertGreater(abs(sounds.made(name)).max(), 0.05, name)

    def test_mistakes_are_named(self):
        for shot, word in (("effect: flood", "effect"), ("effect: {kind: fire, thing: egg}", "thing"),
                           ("effect: {kind: splash, seconds: 1}", "by itself"), ("effect: {kind: fire, at: 9}", "at"),
                           ("effect: fire, place: {kind: city}", "city"), ("effect: []", "effect"), ("blur: 3", "blur")):  # fmt: skip
            with self.assertRaises(SystemExit, msg=shot) as e:
                story(shot)
            self.assertIn(word, str(e.exception))


class Moves(unittest.TestCase):
    def test_every_new_move_is_a_body(self):
        for name in poses.LIBRARY:
            acts = story(f"do: {name}")["shots"]["s1"]["do"]
            for i in range(90):
                p = moves.pose(acts, i / 30)
                self.assertTrue(math.isfinite(p["hip"] + p["lean"] + p["stretch"]), name)  # fmt: skip
                self.assertGreater(p["hip"], 0.3, name)

    def test_what_repeats_has_no_jump(self):
        for name, m in poses.LIBRARY.items():
            last = None
            for i in range(300):
                hand = poses.keyed(m, i / 60, moves.body())["hands"][1]
                if last:
                    self.assertLess(math.dist(hand, last), 0.15, (name, i))
                last = hand

    def test_a_move_of_the_story(self):
        top = "moves: {fan: {keys: [{at: 0}, {at: 0.4, right: [0.3, -0.1, 1.5]}, {at: 0.8}], again: 0}}"
        spec = story("do: fan", top)
        hand = moves.pose(spec["shots"]["s1"]["do"], 1.2)["hands"][1]
        self.assertAlmostEqual(hand[2], 1.5, 1)
        other_one = story("do: fan", top.replace("1.5", "1.4"))
        self.assertNotEqual(key(spec), key(other_one))
        with self.assertRaises(SystemExit):
            story("do: fan")  # it does not stay for the next story

    def test_mistakes_in_a_move_are_named(self):
        for m, word in (("{wai: {keys: [{at: 0}, {at: 1}]}}", "already"), ("{a: {keys: [{at: 0}]}}", "2 to 24"),
                        ("{a: {keys: [{at: 0}, {at: 1, arm: 2}]}}", "arm"), ("{a: {keys: [{at: 0.2}, {at: 1}]}}", "first"),
                        ("{a: {keys: [{at: 0}, {at: 1, nod: 9}]}}", "nod"), ("{a: {keys: [{at: 0}, {at: 1}], again: 0.2}}", "three"),
                        ("{a: {keys: [{at: 0}, {at: 1, right: [0, 0]}]}}", "right")):  # fmt: skip
            with self.assertRaises(SystemExit, msg=m) as e:
                story(top=f"moves: {m}")
            self.assertIn(word, str(e.exception))

    def test_a_move_is_prepared_and_comes_to_rest(self):
        acts = story("do: [{move: stand}, {at: 1, move: cheer}]")["shots"]["s1"]["do"]
        plain = moves.pose(acts[:1], 0.95)["hip"]
        self.assertLess(moves.pose(acts, 0.95)["hip"], plain - 0.01)
        still = story("do: [{move: stand}, {at: 1, move: talk}]")["shots"]["s1"]["do"]
        self.assertAlmostEqual(moves.pose(still, 0.95)["hip"], plain, 2)


class Hands(unittest.TestCase):
    def test_numbers_and_names(self):
        for v, name in ((0, "fist"), (1, "point"), (5, "open"), ("thumb", "thumb")):
            self.assertEqual(story(f"do: wave, hand: {v}")["shots"]["s1"]["do"][0]["hand"], name)  # fmt: skip
        with self.assertRaises(SystemExit):
            story("hand: 7")

    def test_a_hand_that_holds_something_has_no_fingers(self):
        p = moves.pose(story("do: wave, hold: phone, hand: open")["shots"]["s1"]["do"], 1)  # fmt: skip
        self.assertEqual(p["fingers"][1], poses.fingers("mitten"))
        self.assertEqual(p["fingers"][0], poses.fingers("open"))

    def test_the_story_gives_hands_that_fit(self):
        self.assertEqual(story("do: point", "fingers: true")["shots"]["s1"]["do"][0]["hand"], "point")  # fmt: skip
        self.assertNotIn("hand", story("do: point")["shots"]["s1"]["do"][0])

    def test_a_line_has_a_hand(self):
        rows = talk.acts([{"who": "me", "at": 0.3, "end": 1.0, "hand": "peace"}], "me")
        self.assertEqual([r.get("hand") for r in rows], [None, "peace", None])


class Keys(unittest.TestCase):
    def test_what_is_not_used_makes_no_new_picture(self):
        k = key(story("do: wave"))
        for word in ("effects", "blur", "blasts"):
            self.assertNotIn(word, k)
        self.assertNotIn("hand", k["do"][0] if "do" in k else {})
        self.assertNotEqual(k, key(story("do: wave, effect: fire")))
        self.assertNotEqual(k, key(story("do: wave, blur: true")))
        self.assertNotEqual(k, key(story("do: wave, hand: 3")))


class Into(unittest.TestCase):
    DATA: ClassVar = {"channel": {"name": "ช่อง"}, "headline": "none", "shots": {"a": {"say": ["หนึ่ง", {"text": "สอง"}], "number": {"after": "บาท"}},
            "b": {"talk": [{"who": "me", "voice": "a1.wav", "text": "หนึ่ง"}], "chart": {"data": [{"label": "2567"}]}}}}  # fmt: skip

    def ready(self, files, lang="en"):
        def fail(text):
            raise SystemExit(text)

        with tempfile.TemporaryDirectory() as tmp:
            for n, text in files.items():
                pathlib.Path(tmp, n).write_text(text, "utf-8")
            return other.ready(
                self.DATA, pathlib.Path(tmp), lang, sm.ps.load_yaml, fail
            )

    def test_what_is_read_is_asked_for_once(self):
        self.assertEqual(other.words(self.DATA), ["หนึ่ง", "สอง", "บาท"])
        got, left, sheet, _voices = self.ready({"words.en.yaml": '"สอง": "two"\n'})
        self.assertIsNone(got)
        self.assertEqual(left, ["หนึ่ง", "บาท"])
        self.assertIn('"สอง": "two"', sheet)

    def test_words_and_voices(self):
        table = {"words.en.yaml": '"หนึ่ง": one\n"สอง": two\n"บาท": baht\n'}
        got, _left, _sheet, spoken = self.ready(table)
        self.assertEqual((spoken, got["shots"]["b"]["talk"][0]["voice"]), (False, "a1.wav"))  # fmt: skip
        self.assertEqual(got["shots"]["a"]["say"], ["one", {"text": "two"}])
        got, _left, _sheet, spoken = self.ready(table | {"a1.en.wav": ""})
        self.assertEqual((spoken, got["shots"]["b"]["talk"][0]["voice"], got["language"]), (True, "a1.en.wav", "en"))  # fmt: skip
        self.assertEqual(self.DATA["shots"]["b"]["talk"][0]["voice"], "a1.wav")

    def test_a_language_is_no_path(self):
        for lang in ("../x", "EN", "english"):
            with self.assertRaises(SystemExit):
                self.ready({}, lang)


class Master(unittest.TestCase):
    def test_the_captions_as_a_file(self):
        spec = {"shots": {"a": {"say": [{"at": 0.5, "to": 2, "text": "*ดี* มาก"}]}}}
        self.assertEqual(masters.srt(spec, {"a": 61}, lambda t: t.replace("*", "")), "1\n00:01:01,500 --> 00:01:03,000\nดี มาก\n")  # fmt: skip

    def test_the_sounds_apart(self):
        def sound(f, hz):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"sine=f={hz}:d=1", str(f)], check=True)  # fmt: skip

        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            sound(tmp / "a.wav", 300)
            sound(tmp / "m.wav", 200)
            spec = sm.read_story("music: m.wav\nshots:\n  a: {voice: a.wav, seconds: 2}\n", tmp)  # fmt: skip
            graph = sm.sound_graph(spec, "m.wav", None, None, 0, True)
            self.assertEqual(set(graph[2]), {"voice", "music"})
            masters.stems(graph, tmp, tmp, 2.0)
            masters.surround(tmp, 2.0)
            for n, count in (("voice", 2), ("music", 2), ("effects", 2), ("mix_5.1", 6)):  # fmt: skip
                said = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels:format=duration", "-of", "csv=p=0",
                                       str(tmp / f"{n}.wav")], capture_output=True, text=True, check=True).stdout.split()  # fmt: skip
                self.assertEqual((int(said[0]), round(float(said[1]), 2)), (count, 2.0), n)  # fmt: skip


if __name__ == "__main__":
    unittest.main()
