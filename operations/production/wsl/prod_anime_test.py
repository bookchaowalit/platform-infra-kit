"""Tests for prod_anime.py: python3 -m unittest prod_anime_test

Reading anime.yaml, the time sheet, what is made again after a change, and (where numpy, OpenCV
and Pillow are installed) the picture itself: colours, light, camera, and the PSD read back."""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_anime as pa
import itertools

try:
    import yaml  # noqa: F401

    HAVE = True
except ImportError:
    HAVE = False
try:
    import cv2  # noqa: F401
    import numpy as np
    import scipy  # noqa: F401
    from PIL import Image

    PIX = HAVE
except ImportError:
    PIX = False

ANIME = """
size: 320x180
cels:
  bg: {file: bg.png, fill: 1}
  hero: {files: [h1.png, h2.png], height: 90, shade: 0.5}
effects:
  rain: {kind: rain}
looks:
  day: {preset: day}
  dusk: {preset: sunset}
shots:
  c01: {look: day, use: {bg: {depth: 3}, hero: {}}}
  c02: {look: dusk, seconds: 1, use: {bg: {}, rain: {}}}
"""


@unittest.skipUnless(HAVE, "PyYAML is not installed")
class AnimeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = pathlib.Path(tmp.name, "acme")
        self.src.mkdir()
        self.jobs = pathlib.Path(tmp.name, "renders/acme/anime")
        for f in ("bg.png", "h1.png", "h2.png"):
            (self.src / f).write_text(f)
        self.write(ANIME)

    def write(self, text):
        (self.src / "anime.yaml").write_text(text)

    def run_job(self, version, **env):
        """The parts made by this run."""
        made = []

        def make(kind):
            def go(name, *args):
                made.append(f"{kind}/{name}")
                out = next(a for a in args if a == self.jobs / version)
                (out / kind).mkdir(exist_ok=True)
                (out / kind / name).write_text(version)
                return [f"{kind}/{name}"], {"frames": 1}

            return go

        def cube(path, _look):
            made.append(f"looks/{path.stem}")
            path.parent.mkdir(exist_ok=True)
            path.write_text("lut")

        class Video:
            def __init__(self, path, *_a):
                made.append(f"effects/{path.stem}")
                path.parent.mkdir(exist_ok=True)
                path.write_text("fx")

            def close(self):
                pass

        with (
            mock.patch.object(pa, "make_cel", make("cels")),
            mock.patch.object(pa, "make_shot", make("shots")),
            mock.patch.object(pa, "write_cube", cube),
            mock.patch.object(pa, "Video", Video),
            mock.patch.object(
                pa,
                "Effect",
                mock.Mock(return_value=mock.Mock(frames=0, e={"kind": "rain"})),
            ),
            mock.patch.dict(os.environ, env),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            pa.anime(self.src, self.jobs / version)
        return made

    def fails(self, text, words):
        with (
            self.assertRaises(SystemExit) as e,
            contextlib.redirect_stderr(io.StringIO()) as err,
        ):
            pa.read_anime(text, self.src)
        self.assertIn(words, f"{e.exception} {err.getvalue()}")

    def test_only_what_a_change_touches_is_made_again(self):
        self.assertEqual(len(self.run_job("v001")), 7)
        self.assertEqual(self.run_job("v002"), [])
        reg = json.loads((self.jobs / "v002/anime.json").read_text())["parts"]
        self.assertEqual(reg["cels/bg"]["used_by"], ["c01", "c02"])
        self.assertEqual(reg["looks/dusk"]["used_by"], ["c02"])
        (self.src / "h2.png").write_text("another drawing")
        self.assertEqual(self.run_job("v003"), ["cels/hero", "shots/c01"])
        self.write(ANIME.replace("preset: sunset", "preset: night"))
        self.assertEqual(self.run_job("v004"), ["looks/dusk", "shots/c02"])
        self.write(ANIME)
        self.assertEqual(self.run_job("v005"), [])
        self.assertEqual(len(self.run_job("v006", FORCE="1")), 7)

    def test_a_new_order_is_another_picture(self):
        self.run_job("v001")
        self.write(
            ANIME.replace("{bg: {depth: 3}, hero: {}}", "{hero: {}, bg: {depth: 3}}")
        )
        self.assertEqual(self.run_job("v002"), ["shots/c01"])

    def test_mistakes_are_named(self):
        self.fails(ANIME.replace("h2.png", "h3.png"), "h3.png is not in the project")
        self.fails(ANIME.replace("hero: {}}}", "hiro: {}}}"), "no cel or effect 'hiro'")
        self.fails(ANIME.replace("hero: {}}}", 'hero: {sheet: "3"}}}'), "the cel has 2")
        self.fails(
            ANIME.replace("hero: {}}}", 'hero: {sheet: "1*0"}}}'), "drawing*frames"
        )
        self.fails(ANIME.replace("hero: {}}}", "hero: {with: hero}}}"), "circle")
        self.fails(ANIME.replace("rain: {}", "rain: {wave: 3}"), "is for a cel")
        self.fails(ANIME.replace("look: day", "look: [day]"), "no look")
        self.fails(ANIME.replace("  rain:", "  hero:"), "one name")
        self.fails(ANIME.replace("c02:", "c01:"), "c01 is there twice")

    def test_mistakes_in_talk_are_named(self):
        self.fails(
            ANIME.replace("hero: {}}}", "hero: {talk: true}}}"), "talk needs a sound"
        )
        self.fails(ANIME.replace("hero: {}}}", "hero: {blink: 1}}}"), "true or false")
        self.fails(
            ANIME.replace("hero: {}}}", 'hero: {blink: true, sheet: "1"}}}'),
            "one of sheet",
        )
        self.fails(ANIME.replace("rain: {}", "rain: {blink: true}"), "is for a cel")
        self.fails(
            ANIME.replace("seconds: 1", "seconds: 1, sound: v.wav"),
            "v.wav is not in the project",
        )
        self.fails(
            ANIME.replace("seconds: 1", "seconds: 1, sound: h1.png"),
            "a pushed sound file",
        )
        self.fails(
            ANIME.replace("seconds: 1", "seconds: 1, sound_at: 1"),
            "sound_at needs sound",
        )
        self.fails(
            ANIME.replace("file: bg.png, fill: 1", "shape: nose"),
            "mouth, vowels, eyelid",
        )
        self.fails(
            ANIME.replace("fill: 1", 'fill: 1, skin: "#ffffff"'), "is for a shape"
        )

    def test_the_sheet_of_a_mouth(self):
        self.assertEqual(
            pa.talk_sheet([0, 0, 0.5, 0.3, 1, 1, 0], 3, 2),
            [[1, 2], [2, 2], [3, 2], [1, 1]],
        )
        self.assertEqual(
            pa.talk_sheet([0, 0, 1, 1, 0, 0], 2, 6), [[1, 2], [2, 2], [1, 2]]
        )
        self.assertEqual(pa.talk_sheet([0, 1], 2, 1), [[1, 1], [2, 1]])

    def test_a_mouth_by_the_words(self):
        import prod_lips as lips

        for word, shapes in {
            "สวัสดี": "ai", "ครับ": "ax", "เพลง": "xe", "เกม": "ex", "สวน": "ua", "เรียน": "ia",
            "ขอบคุณ": "oxu", "น้ำ": "ax", "พบ": "xox", "เธอ": "e", "ไทย": "ai", "กรรม": "ox",
        }.items():  # fmt: skip
            self.assertEqual("".join(lips.shapes_of(word)), shapes, word)
        self.assertEqual("".join(lips.shapes_of("こんにちは", "ja")), "oxia")
        self.assertEqual(lips.shapes_of("...", "th"), [])
        spans = lips.words_to_spans([(0.0, 1.0, "มา"), (1.5, 2.0, "ดู")])
        self.assertEqual([s for _a, _b, s in spans], ["x", "a", "u"])
        self.assertAlmostEqual(spans[1][1], 1.0)
        loud = [1.0] * 10 + [0.0] * 5 + [1.0] * 5 + [0.05] * 2 + [0.7] * 2
        sheet = lips.lip_sheet(spans, loud, 10, 1)
        self.assertEqual(sum(n for _d, n in sheet), len(loud))
        self.assertEqual(sheet, [[1, 3], [2, 7], [1, 5], [4, 5], [1, 2], [2, 2]])
        # kanji do not tell their sound; a word with no time of its own goes with its neighbour
        self.assertEqual(lips.shapes_of("食べます", "ja"), [])
        words = [(0.0, 0.0, "a"), (0.1, 0.3, "b"), (0.3, 0.3002, "c"), (0.4, 0.5, "d")]
        words = lips.settled(words)
        self.assertEqual(words, [(0.1, 0.3, "abc"), (0.4, 0.5, "d")])
        self.assertEqual(
            lips.files_for("voice.take.wav", "th"),
            ["voice.take.th.srt", "voice.take.srt"],
        )
        with tempfile.TemporaryDirectory() as d:
            from prod_ai import read_subs

            f = pathlib.Path(d, "voice.srt")
            lips.write_words(f, words)
            cues, errors, _warnings = read_subs(f)
            self.assertEqual(([tuple(c) for c in cues], errors), (words, []))
        late = lips.lip_sheet(spans, [1.0] * 10, 10, 1, late=0.5)
        self.assertEqual(late[-1][0], 2)
        self.assertEqual(
            late[0][0], 2
        )  # a sound before the first word: by its loudness

    def test_two_sounds_do_not_share_their_words(self):
        shot = {"language": "en", "use": [["mouth", {"talk": "words"}]]}
        for a, b in (("v.wav", "v.mp3"), ("v.wav", "v.en.wav")):
            spec = {"shots": {"a": {**shot, "sound": a}, "b": {**shot, "sound": b}}}
            with (
                self.assertRaises(SystemExit),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                pa.said_in(spec, pathlib.Path("none"), pathlib.Path("none"))

    def test_the_sheet_of_eyes(self):
        sheet = pa.blink_sheet("c01 lid", 1, 240, 24)
        self.assertEqual(sheet, pa.blink_sheet("c01 lid", 1, 240, 24))
        self.assertEqual([d for d, _n in sheet][:4], [0, 1, 0, 1])
        self.assertGreaterEqual(sum(n for _d, n in sheet), 240)
        self.assertEqual(
            [d for d, _n in pa.blink_sheet("x", 2, 24, 24)][:4], [0, 1, 2, 1]
        )
        for fps in (12, 24, 25, 30):  # it shuts whole, however few frames it has
            self.assertEqual(max(d for d, _n in pa.blink_sheet("x", 5, 99, fps)), 5)
        ends = [sum(n for _d, n in pa.blink_sheet("x", k, 2400, 24)) for k in (1, 2, 3)]
        self.assertEqual(
            len(set(ends)), 1
        )  # an eye with more drawings keeps the other's time

    def test_the_sheet(self):
        sheet = pa.read_sheet("1*2 2 0*2", "x", 2)
        self.assertEqual(
            [pa.drawing(sheet, f) for f in range(7)], [1, 1, 2, 0, 0, 1, 1]
        )
        spec = pa.read_anime(
            ANIME.replace("hero: {}}}", 'hero: {sheet: "1*2 2 0*2"}}}'), self.src
        )
        with tempfile.TemporaryDirectory() as d:
            pa.write_sheets(pathlib.Path(d), "c01", spec["shots"]["c01"], 5, 24)
            rows = pathlib.Path(d, "sheets/c01.csv").read_text().splitlines()
            head, body = pathlib.Path(d, "sheets/c01.xdts").read_text().split("\n", 1)
        self.assertEqual(rows[0], "frame,seconds,bg,hero")
        self.assertEqual([r.split(",")[3] for r in rows[1:]], ["1", "", "2", "x", ""])
        self.assertEqual(head, "exchangeDigitalTimeSheet Save Data")
        t = json.loads(body)["timeTables"][0]
        self.assertEqual(t["duration"], 5)
        self.assertEqual(
            [x["frame"] for x in t["fields"][0]["tracks"][1]["frames"]], [0, 2, 3, 5]
        )


@unittest.skipUnless(PIX, "numpy, OpenCV, SciPy or Pillow is not installed")
class PictureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src, self.out = (
            pathlib.Path(tmp.name, "acme"),
            pathlib.Path(tmp.name, "out"),
        )
        self.src.mkdir()
        self.out.mkdir()
        bg = np.zeros((180, 320, 4), np.uint8)
        bg[:] = (40, 160, 60, 255)
        Image.fromarray(bg).save(self.src / "bg.png")
        h = np.zeros((400, 400, 4), np.uint8)
        h[100:300, 100:300] = (0, 0, 0, 255)  # a black outline
        h[103:297, 103:297] = (200, 40, 40, 255)  # a red square
        h[200:297, 103:297] = (140, 28, 28, 255)  # its own shadow
        Image.fromarray(h).save(self.src / "h1.png")
        Image.fromarray(h[:, ::-1]).save(self.src / "h2.png")

    def shot(self, text, name="c01", frames=1):
        spec = pa.read_anime(text, self.src)
        for n, c in spec["cels"].items():
            pa.make_cel(n, c, self.src, self.out)
        return pa.Shot(spec["shots"][name], spec, self.out, frames)

    def test_colours_change_and_shading_stays(self):
        spec = pa.read_anime(
            ANIME.replace(
                "height: 90,",
                'height: 90, colors: {"#c82828": "#2850c8"}, line: "#ffffff",',
            ),
            self.src,
        )
        pa.make_cel("hero", spec["cels"]["hero"], self.src, self.out)
        x = np.asarray(Image.open(self.out / "cels/hero/0001.png")).astype(int)
        light, dark = x[150, 200], x[250, 200]
        self.assertLess(abs(light[:3] - (0x28, 0x50, 0xC8)).max(), 12)
        self.assertGreater(dark[2], dark[0] + 40)
        self.assertLess(dark[:3].sum(), light[:3].sum() - 60)
        self.assertGreater(x[101, 200][:3].min(), 200)  # the line is white
        self.assertEqual(x[50, 50][3], 0)
        flats = np.asarray(Image.open(self.out / "cels/hero/color/0001.png")).astype(
            int
        )
        self.assertGreater(flats[101, 200][2], 150)  # and under it the colour goes on

    def test_an_unchanged_cel_is_as_drawn(self):
        self.shot(ANIME)
        a, b = (
            np.asarray(Image.open(p)).astype(int)
            for p in (self.src / "h1.png", self.out / "cels/hero/0001.png")
        )
        self.assertLessEqual(abs(a - b).max(), 1)

    def test_the_camera_and_depth(self):
        still = self.shot(ANIME).frame(0)[0]["hero"][..., 3]
        ys, xs = np.nonzero(still > 0.5)
        self.assertAlmostEqual(xs.mean(), 159.5, delta=1)
        self.assertAlmostEqual(np.ptp(ys), 45, delta=2)
        moved = ANIME.replace(
            "c01: {look: day,", "c01: {look: day, camera: {at: [180, 90]},"
        )
        near = self.shot(moved).frame(0)[0]["hero"][..., 3]
        far = self.shot(moved.replace("hero: {}}}", "hero: {depth: 3}}}")).frame(0)[0][
            "hero"
        ][..., 3]
        self.assertAlmostEqual(np.nonzero(near > 0.5)[1].mean(), 139.5, delta=1)
        self.assertAlmostEqual(np.nonzero(far > 0.5)[1].mean(), 154.5, delta=1)

    def test_a_layer_goes_with_another(self):
        text = ANIME.replace(
            "hero: {}}}",
            "hero: {at: [100, 90], to: [200, 90]}, two: {cel: hero, at: [100, 40], with: hero}}}",
        )
        s = self.shot(text, frames=5)
        for f, x in ((0, 100), (4, 200)):
            got = s.frame(f)[0]["two"][..., 3]
            self.assertAlmostEqual(np.nonzero(got > 0.5)[1].mean(), x - 0.5, delta=1)

    def test_what_lies_on_a_waving_cel_goes_with_it(self):
        text = ANIME.replace(
            "hero: {}}}",
            "hero: {at: [160, 90], wave: 12, hold: 1}, two: {cel: hero, at: [160, 80], with: hero, scale: 0.1}}}",
        )
        s = self.shot(text, frames=25)
        for f in (0, 7, 14):
            got = s.frame(f)[0]
            row = got["hero"][80, :, 3]
            self.assertAlmostEqual(
                np.nonzero(got["two"][..., 3] > 0.5)[1].mean(),
                np.nonzero(row > 0.5)[0].mean(),
                delta=1.5,
            )

    def test_a_see_through_cel_keeps_its_shadow_to_itself(self):
        text = ANIME.replace("hero: {}}}", "hero: {opacity: 0.5}}}")
        s = self.shot(text)
        self.assertEqual([n for n, _m in s.stack()], ["bg", "hero"])
        got = s.frame(0)[0]["hero"]
        self.assertAlmostEqual(float(got[..., 3].max()), 0.5, places=2)
        self.assertTrue((got[..., :3] <= got[..., 3:] + 1e-5).all())
        full = self.shot(ANIME).frame(0)[0]
        self.assertGreater(
            float(np.abs(got - full["hero"] * 0.5).max()), 0.05
        )  # the shadow is in it

    def test_shapes(self):
        for shape, count in pa.SHAPES.items():
            cel = pa.read_cel({"shape": shape, "width": 40}, "x", self.src)
            pics = pa.draw_shape(cel)
            self.assertEqual(len(pics), count)
            for p in pics:
                self.assertLess(float(p[0, 0, 3]), 0.01)
                self.assertGreater(float(p[p.shape[0] // 2, p.shape[1] // 2, 3]), 0.99)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_a_shot_that_talks(self):
        t = np.arange(16000) / 16000
        beep = (np.sin(2 * np.pi * 220 * t) * 0.5 * (t >= 0.5) * 32767).astype("<i2")
        with wave.open(str(self.src / "v.wav"), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(beep.tobytes())
        (self.src / "anime.yaml").write_text(
            ANIME.replace(
                "  hero: {f", "  mouth: {shape: mouth, width: 30}\n  hero: {f"
            ).replace(
                "c01: {look: day, use: {bg: {depth: 3}, hero: {}}}",
                "c01: {sound: v.wav, use: {bg: {}, hero: {}, mouth: {with: hero, talk: true}}}",
            )
        )
        with contextlib.redirect_stdout(io.StringIO()):
            pa.anime(self.src, self.out)
        rows = (self.out / "sheets/c01.csv").read_text().splitlines()
        self.assertEqual(len(rows), 25)  # as long as the sound
        self.assertEqual(rows[1].split(",")[-1], "1")
        self.assertIn("3", [r.split(",")[-1] for r in rows[12:16]])
        va = ["video", "audio"]
        for f, want in (
            ("c01.mp4", va),
            ("c02.mp4", ["video"]),
            ("acme_anime.mp4", va),
        ):
            kinds = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(self.out / f)],
                capture_output=True, text=True, check=True).stdout.split()  # fmt: skip
            self.assertEqual(kinds, want, f)
        times = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "packet=dts", "-of", "csv=p=0",
             str(self.out / "acme_anime.mp4")], capture_output=True, text=True, check=True).stdout.split()  # fmt: skip
        times = [int(x.strip(",")) for x in times]
        self.assertTrue(
            all(b - a <= 1024 and b > a for a, b in itertools.pairwise(times))
        )

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_how_loud_each_frame_is(self):
        x = np.zeros(16000 * 10)
        x[16000 : 16000 + 4800] = 0.4 * np.sin(
            np.arange(4800) * 0.2
        )  # 0.3 s in 10 s of silence
        with wave.open(str(self.src / "v.wav"), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes((x * 32767).astype("<i2").tobytes())
        loud = pa.loudness(self.src / "v.wav", 60, 720)  # 2 s longer than the sound
        on = np.nonzero(loud > 0.5)[0]
        self.assertEqual((on[0], on[-1]), (60, 77))
        self.assertEqual(
            np.nonzero(pa.loudness(self.src / "v.wav", 60, 720, 0.5) > 0.5)[0][0], 90
        )
        self.assertEqual(
            pa.loudness(self.src / "v.wav", 24, 48, 5).max(), 0
        )  # it starts after the shot

    def test_the_shadow_is_away_from_the_light(self):
        text = ANIME.replace("preset: day", "preset: day, light: 90, rim: 1").replace(
            "hero: {}}}", "hero: {cast: 0.5}}}"
        )
        s = self.shot(text)
        self.assertEqual(
            [n for n, _m in s.stack()],
            ["bg", "hero cast", "hero", "hero shadow", "hero light"],
        )
        got = s.frame(0)[0]
        ys, _xs = np.nonzero(got["hero"][..., 3] > 0.99)
        shadow, light, cast = (
            got[f"hero {k}"][:, 160, 3] for k in ("shadow", "light", "cast")
        )
        self.assertGreater(shadow[ys.max() - 2], 0.2)
        self.assertLess(shadow[ys.min() + 4], 0.01)
        self.assertGreater(light[ys.min() : ys.min() + 2].max(), 0.1)
        self.assertLess(light[ys.max() - 4], 0.01)
        on = np.nonzero(cast > 0.25)[
            0
        ]  # lying behind the feet, lower than the figure is tall
        self.assertAlmostEqual(on.max(), ys.max(), delta=2)
        self.assertLess(np.ptp(on), np.ptp(ys) * 0.4)

    def test_the_ground_shadow_ignores_how_the_cel_is_turned(self):
        text = ANIME.replace("preset: day", "preset: day, light: 0")
        for how in ("turn: 0", "turn: 180", "flip: true"):
            s = self.shot(text.replace("hero: {}}}", f"hero: {{cast: 1, {how}}}}}}}"))
            got = s.frame(0)[0]
            cast = np.nonzero(got["hero cast"][..., 3] > 0.3)[1].mean()
            self.assertLess(cast, 155, how)  # the light is on the right

    def test_a_thin_cel_casts_from_its_foot(self):
        h = np.zeros((16, 16, 4), np.uint8)
        h[2:14, 1:4] = (90, 60, 30, 255)
        Image.fromarray(h).save(self.src / "h1.png")
        text = "size: 64x64\ncels: {pole: {file: h1.png}}\nlooks: {day: {light: 90}}\nshots: {c01: {use: {pole: {at: [32, 40], cast: 1}}}}\n"
        got = self.shot(text).frame(0)[0]
        self.assertGreater(np.nonzero(got["pole cast"][..., 3] > 0.3)[0].max(), 42)

    def test_a_see_through_shape_is_not_a_line(self):
        h = np.zeros((64, 64, 4), np.uint8)
        h[8:56, 8] = (0, 0, 0, 255)
        h[24:40, 40:56] = (255, 0, 0, 102)
        Image.fromarray(h).save(self.src / "h1.png")
        text = 'cels: {hero: {file: h1.png, line: "#ffffff"}}\n'
        self.shot(text)
        x = np.asarray(Image.open(self.out / "cels/hero/0001.png"))
        self.assertEqual(x[30, 48].tolist(), [255, 0, 0, 102])

    def test_cut_numbers(self):
        spec = pa.read_anime(
            "cels: {hero: {file: h1.png}}\nshots: {c42: {}, intro: {}, c1: {}, d1: {}}\n",
            self.src,
        )
        self.assertEqual(
            [s["cut"] for s in spec["shots"].values()], ["42", "2", "1", "3"]
        )

    def test_no_drawing_no_shadow(self):
        s = self.shot(ANIME.replace("hero: {}}}", 'hero: {sheet: "0", cast: 1}}}'))
        got, done = s.frame(0)
        self.assertEqual(max(got[k].max() for k in got if k.startswith("hero")), 0)
        self.assertLess(np.ptp(done[..., 1]), 0.02)

    def test_effects_come_round(self):
        for kind in ("rain", "snow", "petals", "dust"):
            e = pa.Effect(
                pa.read_effect({"kind": kind, "loop": 0.5}, "x"), [320, 180], 24
            )
            self.assertTrue(np.array_equal(e.draw(0), e.draw(12)), kind)
            self.assertFalse(np.array_equal(e.draw(0), e.draw(6)), kind)
            self.assertGreater(e.draw(3)[..., 3].sum(), 5, kind)

    def test_the_psd_reads_back(self):
        got, done = self.shot(ANIME).frame(0)
        layers = [
            ("bg", pa.straight(got["bg"]), "normal"),
            ("ฮีโร่", pa.straight(got["hero"]), "multiply"),
        ]
        p = self.out / "x.psd"
        pa.write_psd(p, [320, 180], layers, pa.eight(done))
        with Image.open(p) as im:
            self.assertEqual((im.size, im.n_frames), ((320, 180), 2))
            self.assertTrue(
                np.array_equal(np.asarray(im.convert("RGB")), pa.eight(done))
            )
            _name, mode, box, _tiles = im.layers[1]
            self.assertEqual(mode, "RGBA")
            self.assertEqual(
                box[3] - box[1], np.ptp(np.nonzero(layers[1][1][..., 3])[0]) + 1
            )

    def test_a_new_line_colour_keeps_the_edge(self):
        h = np.zeros((400, 400, 4), np.uint8)
        h[100:300, 100:300] = (0, 0, 0, 153)
        h[103:297, 103:297] = (200, 40, 40, 255)
        Image.fromarray(h).save(self.src / "h1.png")
        self.shot(ANIME.replace("height: 90,", 'height: 90, line: "#000000",'))
        x = np.asarray(Image.open(self.out / "cels/hero/0001.png"))
        self.assertTrue(np.array_equal(x[..., 3], h[..., 3]))
        h[98:100, 100:300] = (0, 0, 0, 90)  # a soft outer edge takes the new colour too
        Image.fromarray(h).save(self.src / "h1.png")
        self.shot(ANIME.replace("height: 90,", 'height: 90, line: "#ffffff",'))
        x = np.asarray(Image.open(self.out / "cels/hero/0001.png"))
        self.assertGreater(x[99, 200, 0], 200)

    def test_a_shot_and_its_files(self):
        text = 'background: "#0000ff"\n' + ANIME.replace(
            "hero: {}}}", 'hero: {hold: 3, sheet: "0"}}}'
        )
        spec = pa.read_anime(text, self.src)
        for n, c in spec["cels"].items():
            pa.make_cel(n, c, self.src, self.out)
        pa.make_shot("c01", spec["shots"]["c01"], spec, self.out, True, self.src)
        with Image.open(self.out / "psd/c01.psd") as im:
            self.assertEqual(
                [x[0] for x in im.layers], ["background", "bg", "hero", "hero shadow"]
            )
            self.assertEqual(im.layers[2][2], (0, 0, 1, 1))
        self.assertIn('"cut": "01"', (self.out / "sheets/c01.xdts").read_text())

    def test_speedlines_come_round(self):
        e = pa.Effect(
            pa.read_effect({"kind": "speedlines", "loop": 0.5}, "x"), [320, 180], 24
        )
        self.assertTrue(np.array_equal(e.draw(0), e.draw(12)))

    def test_drawings_in_the_order_of_their_numbers(self):
        for n in (1, 2, 10):
            (self.src / (f"walk_{n}.png" if n < 10 else "walk-10.png")).write_bytes(
                (self.src / "h1.png").read_bytes()
            )
        spec = pa.read_anime(pa.first_anime(self.src), self.src)
        self.assertEqual(
            spec["cels"]["walk"]["files"], ["walk_1.png", "walk_2.png", "walk-10.png"]
        )

    def test_first_anime(self):
        text = pa.first_anime(self.src)
        spec = pa.read_anime(text, self.src)
        self.assertEqual([n for n, _u in spec["shots"]["c01"]["use"]], ["bg", "h"])
        self.assertEqual(spec["cels"]["h"]["files"], ["h1.png", "h2.png"])

    def test_the_cube_is_the_look(self):
        look = pa.read_look({"preset": "night"}, "x")
        pa.write_cube(self.out / "n.cube", look)
        rows = (self.out / "n.cube").read_text().splitlines()[2:]
        self.assertEqual(len(rows), 33**3)
        self.assertEqual(
            rows[32],
            "{:.6f} {:.6f} {:.6f}".format(*pa.grade(np.float32([[1, 0, 0]]), look)[0]),
        )


if __name__ == "__main__":
    unittest.main()
