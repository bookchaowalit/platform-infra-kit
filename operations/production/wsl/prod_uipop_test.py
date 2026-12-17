"""Tests for prod_uipop.py: python3 -m unittest prod_uipop_test

Cue parsing and the ffmpeg filter need only the standard library; drawing the
cards needs Pillow and the prod fonts (skipped without them)."""

import itertools
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
for name in (
    "prod_ai",
    "prod_gen",
    "prod_sfx",
):  # heavy modules: only their names are used
    sys.modules.setdefault(name, mock.MagicMock())
import prod_uipop as u  # noqa: E402


class CueTest(unittest.TestCase):
    def test_lines(self):
        cues = u.parse_cues(
            "# a day\n"
            "0.5-3 notify ปฏิทิน | ประชุม 10:30\n"
            "3-6   popup AirDrop | อยากรับไหม | ไม่ | รับ\n"
            "\n"
            "1:02-1:04.5 select ข้อความ @bottom  # moved\n"
            "9-90 folder งานวันนี้\n",
            70.0,
        )
        self.assertEqual(
            [c["kind"] for c in cues], ["notify", "popup", "select", "folder"]
        )
        self.assertEqual(cues[0]["parts"], ["ปฏิทิน", "ประชุม 10:30"])
        self.assertEqual(
            (cues[0]["where"], cues[1]["where"], cues[2]["where"]),
            ("top", "middle", "bottom"),
        )
        self.assertEqual((cues[2]["start"], cues[2]["end"]), (62.0, 64.5))
        self.assertEqual(cues[3]["end"], 70.0)  # kept inside the video

    def test_long_words_are_cut_to_the_width(self):
        class Face:
            def width(self, text):
                return len(text)

        got = u.clip_lines(
            ["https://example.com/" + "x" * 40, "short", "third"], Face(), 20, 2
        )
        self.assertEqual(len(got), 2)
        self.assertTrue(all(len(x) <= 20 for x in got), got)
        self.assertTrue(got[0].endswith("…") and got[1] == "short…")
        self.assertEqual(u.clip_lines(["a b"], Face(), 20, 2), ["a b"])

    def test_two_videos_with_one_name(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("day.mov", "day.mp4"):
                pathlib.Path(d, name).write_bytes(b"")
            with (
                mock.patch.object(
                    u, "inputs", lambda src, kinds: sorted(pathlib.Path(src).iterdir())
                ),
                self.assertRaises(SystemExit) as e,
            ):
                u.uipop(d, d)
            self.assertIn("day.mov, day.mp4", str(e.exception))

    def test_hdr_is_made_sdr_under_the_cards(self):
        cue = {"start": 0.5, "end": 3, "kind": "notify", "where": "top"}
        hdr = u.overlay_filter([cue], hdr=True)
        self.assertTrue(
            hdr.startswith("[0:v]zscale=t=linear") and "tonemap=hable" in hdr
        )
        self.assertIn("[base][c1]overlay", hdr)
        self.assertIn(
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709[out]", hdr
        )
        self.assertNotIn("zscale", u.overlay_filter([cue]))

    def test_results_of_an_earlier_run_are_left_out(self):
        seen = []
        with tempfile.TemporaryDirectory() as d:
            for name in ("day.mp4", "day_ui.mp4", "login_ui.mp4"):
                pathlib.Path(d, name).write_bytes(b"")
            with (
                mock.patch.object(
                    u, "inputs", lambda src, kinds: sorted(pathlib.Path(src).iterdir())
                ),
                mock.patch.object(u, "Fonts", lambda: None),
                mock.patch.object(u, "palette", lambda: None),
                mock.patch.object(u, "VIDEO", {".mp4", ".mov"}),
                mock.patch.object(u, "uipop_one", lambda f, *a: seen.append(f.name)),
            ):
                u.uipop(d, d)
        self.assertEqual(seen, ["day.mp4", "login_ui.mp4"])

    def test_shared_file_leaves_out_cards_a_short_clip_cannot_hold(self):
        text = "0.5-3 notify a\n9-12 folder b\n"
        self.assertEqual(
            [c["kind"] for c in u.parse_cues(text, 7.0, shared=True)], ["notify"]
        )
        with self.assertRaises(SystemExit):
            u.parse_cues(text, 7.0)  # the clip's own file must fit it

    def test_a_clip_with_no_shared_card_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, "ui.txt").write_text("3-6 notify a\n", encoding="utf-8")
            self.assertEqual(u.cues_for(pathlib.Path(d, "short.mp4"), 2.0), [])
            pathlib.Path(d, "short_ui.txt").write_text(
                "3-6 notify a\n", encoding="utf-8"
            )
            with self.assertRaises(SystemExit):  # its own file must fit it
                u.cues_for(pathlib.Path(d, "short.mp4"), 2.0)

    def test_constant_frame_rate_first(self):
        cue = {"start": 0.5, "end": 3, "kind": "notify", "where": "top"}
        f = u.overlay_filter([cue], fps="29.97")
        self.assertTrue(f.startswith("[0:v]fps=29.97[base];"), f)
        self.assertEqual(u.rate({"fps": 30000 / 1001}), "29.97")
        self.assertEqual(u.rate({"fps": 120}), "60")
        self.assertEqual(u.rate({"fps": 0}), "30")

    def test_exactly_half_a_second(self):
        cue = u.parse_cues("0.9-1.4 notify hi", 5.0)[0]
        self.assertAlmostEqual(cue["end"] - cue["start"], 0.5)

    def test_bad_lines_name_the_line(self):
        for text, words in [
            ("0.5-3 banner hi", "line 1: banner"),
            ("hello", "line 1: write it"),
            ("1-1.2 notify hi", "line 1: a card needs"),
            ("0.5-3 notify  |  x", "line 1: no text"),
            ("\n1:2:3-4 notify hi", "line 2"),
            ("30-40 notify hi", "line 1: a card needs"),
        ]:
            with self.assertRaises(SystemExit) as e:
                u.parse_cues(text, 20.0)
            self.assertIn(words, str(e.exception), text)

    def test_text_setting_without_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d, "a.mp4")
            with mock.patch.dict(os.environ, {"TEXT": "ทดสอบ"}, clear=False):
                os.environ.pop("TITLE", None)
                cues = u.cues_for(f, 6.0)
            self.assertEqual(cues, [{"start": 0.5, "end": 5.7, "kind": "notify",
                                     "parts": ["ข้อความใหม่", "ทดสอบ"], "where": "top"}])  # fmt: skip
            with mock.patch.dict(os.environ, {"TEXT": "x"}):
                short = u.cues_for(f, 1.0)[0]
                self.assertTrue(0 <= short["start"] and short["end"] <= 1.0, short)
                self.assertGreaterEqual(short["end"] - short["start"], 0.5)
                with self.assertRaises(SystemExit):
                    u.cues_for(f, 0.5)
            pathlib.Path(d, "ui.txt").write_text("1-2 folder x\n", encoding="utf-8")
            self.assertEqual(
                u.cues_for(f, 6.0)[0]["kind"], "folder"
            )  # the project's ui.txt
            pathlib.Path(d, "a_ui.txt").write_text("1-2 select y\n", encoding="utf-8")
            self.assertEqual(
                u.cues_for(f, 6.0)[0]["kind"], "select"
            )  # the video's own wins
        with (  # no cue file and no TEXT
            tempfile.TemporaryDirectory() as d,
            mock.patch.dict(os.environ, {"TEXT": ""}),
            self.assertRaises(SystemExit),
        ):
            u.cues_for(pathlib.Path(d, "b.mp4"), 6.0)

    def test_filter_lays_each_card_from_its_start(self):
        cues = [{"start": 0.5, "end": 3, "kind": "notify", "where": "top"},
                {"start": 3, "end": 6, "kind": "popup", "where": "middle"}]  # fmt: skip
        f = u.overlay_filter(cues)
        self.assertIn("[1:v]format=rgba,setpts=PTS-STARTPTS+0.500/TB[c1]", f)
        self.assertIn(
            "[0:v][c1]overlay=x=0:y=0:eof_action=pass:enable='between(t\\,0.500\\,3.000)'[v1]",
            f,
        )
        self.assertIn("[v1][c2]overlay=x=0:y=0:eof_action=pass", f)
        self.assertTrue(
            f.endswith("[v2]crop=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p[out]")
        )


class MotionTest(unittest.TestCase):
    W, H, FPS = 1080, 1920, 30

    def poses(
        self,
        kind,
        length,
        rest=(100, 130),
        size=(880, 200),
        target=None,
        style="lively",
    ):
        cue = {"start": 1.0, "end": 1.0 + length, "kind": kind, "where": "top"}
        return u.timeline(cue, size, rest, (self.W, self.H), self.FPS, style, target)

    def test_the_whole_card_time_is_covered(self):
        for kind in ("notify", "popup", "select", "folder"):
            for length in (0.6, 2.5, 6.0):
                steps = self.poses(kind, length)
                self.assertAlmostEqual(
                    sum(d for _q, d in steps),
                    round(length * self.FPS) / self.FPS,
                    places=6,
                )

    def test_still_time_is_one_long_step(self):
        steps = self.poses("notify", 6.0)
        self.assertLess(
            len(steps), 40
        )  # in and out move frame by frame, the hold is one entry
        self.assertGreater(max(d for _q, d in steps), 4.0)

    def test_notification_drops_from_above_the_screen_and_settles(self):
        steps = self.poses("notify", 3.0)
        first, _ = steps[0]
        self.assertLessEqual(
            130 + first["dy"] + 200, 1
        )  # starts wholly above the top edge
        held = max(steps, key=lambda s: s[1])[0]
        self.assertEqual((round(held["dy"]), held["alpha"]), (0, 1.0))
        overshoot = max(q["dy"] for q, _d in steps)
        self.assertGreater(overshoot, 1)  # the spring goes past rest a little
        self.assertLess(overshoot, 40)

    def test_popup_pointer_clicks_the_button(self):
        target = (660.0, 150.0)
        steps = self.poses(
            "popup", 3.0, rest=(100, 800), size=(880, 220), target=target
        )
        pressed = [q for q, _d in steps if q["pressed"]]
        self.assertTrue(pressed)
        ptr = pressed[0]["pointer"]
        self.assertAlmostEqual(ptr["x"], 100 + 660, delta=1)
        self.assertAlmostEqual(ptr["y"], 800 + 150, delta=1)
        self.assertEqual(ptr["scale"], 0.85)  # the press
        self.assertTrue(
            any(q["scale"] < 0.8 for q, _d in steps[:3])
        )  # it springs up from small
        self.assertFalse(
            any(q["pointer"] for q, _d in self.poses("popup", 1.0))
        )  # too short to click

    def test_select_highlight_sweeps(self):
        sweeps = [q["sweep"] for q, _d in self.poses("select", 3.0)]
        self.assertEqual(sweeps[0], 0.0)
        self.assertEqual(sweeps[-1], 1.0)
        self.assertEqual(sweeps, sorted(sweeps))

    def test_folder_drops_with_a_bounce(self):
        screen = (self.W, self.H)
        dys = [
            u.pose("folder", i / 30, 3.0, (60, 1500), (360, 380), screen)["dy"]
            for i in range(40)
        ]
        self.assertLess(dys[0], -300)
        self.assertEqual(round(dys[30]), 0)
        rising = [i for i in range(1, 25) if dys[i] < dys[i - 1]]
        self.assertTrue(rising)  # it goes back up after touching down

    def test_every_card_is_gone_by_its_last_frame(self):
        for kind in ("notify", "popup", "select", "folder"):
            for fps in (24, 30, 60):
                cue = {"start": 0, "end": 0.5, "kind": kind, "where": "top"}
                last = u.timeline(cue, (880, 200), (100, 130), (1080, 1920), fps)[-1][0]
                self.assertAlmostEqual(
                    last["alpha"] if kind != "notify" else 0.0,
                    0.0,
                    msg=(kind, fps, last),
                )
                if kind == "notify":  # it leaves upward, wholly off the screen
                    self.assertLessEqual(130 + last["dy"] + 200, 1, (fps, last))

    def test_short_folder_never_jumps(self):
        screen = (self.W, self.H)
        dys = [
            u.pose("folder", i / 30, 0.5, (60, 1500), (360, 380), screen)["dy"]
            for i in range(15)
        ]
        self.assertTrue(all(abs(b - a) < 120 for a, b in itertools.pairwise(dys)), dys)

    def test_frames_are_numbered_at_the_video_rate(self):
        class Img:
            size = (100, 50)

        calls = []

        class Frame:
            def save(self, path, compress_level):
                pathlib.Path(path).write_bytes(b"png")
                calls.append(path)

        cue = {"start": 0, "end": 3.0, "kind": "notify", "where": "top"}
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(u, "render_pose", lambda *a: Frame()),
        ):
            pattern, n = u.write_frames(cue, {"img": Img()}, (10, 10), (1080, 1920), 30.0,
                                        pathlib.Path(d), None, "lively")  # fmt: skip
            self.assertEqual(n, 90)  # every frame of the card's 3 s at 30 fps
            self.assertEqual(len(list(pathlib.Path(d).glob("f*.png"))), 90)
            self.assertLess(len(calls), 40)  # still frames are links, not drawn again
            self.assertEqual(pattern.name, "f%05d.png")

    def test_soft_style_only_fades_and_slides(self):
        for kind in ("notify", "popup", "select", "folder"):
            steps = self.poses(kind, 3.0, style="soft")
            self.assertTrue(
                all(
                    q["scale"] == 1 and not q["pointer"] and not q["pressed"]
                    for q, _d in steps
                )
            )
            self.assertEqual(steps[0][0]["alpha"], 0.0)

    def test_motion_setting(self):
        with (
            mock.patch.dict(os.environ, {"MOTION": "wild"}),
            self.assertRaises(SystemExit),
        ):
            u.motion()
        with mock.patch.dict(os.environ, {"MOTION": "soft"}):
            self.assertEqual(u.motion(), "soft")


def _have_pil():
    try:
        import PIL  # noqa: F401

        return True
    except ImportError:
        return False


@unittest.skipUnless(_have_pil() and subprocess.run(["which", "ffmpeg"], capture_output=True, check=False).returncode == 0,
                     "needs Pillow and ffmpeg (the prod venv)")  # fmt: skip
class DrawTest(unittest.TestCase):
    def test_every_card_fits_the_video(self):
        class FakeFace:
            def __init__(self, size):
                self.size = size

            def width(self, text):
                return len(text) * self.size * 0.55

            def draw(self, d, x, y, text, fill):
                pass

        class FakeFonts:
            def face(self, size, bold=False):
                return FakeFace(size)

            def lines(self, text, face, width, most):
                words, lines = text.split(), [""]
                for w in words:
                    if face.width((lines[-1] + " " + w).strip()) > width and lines[-1]:
                        lines.append(w)
                    else:
                        lines[-1] = (lines[-1] + " " + w).strip()
                return lines[:most]

        with mock.patch.dict(
            os.environ, {"THEME": "light", "ACCENT": "#0A84FF", "SCALE": "1"}
        ):
            pal = u.palette()
        u.env_float = lambda name, default, low, high: default
        long = "ข้อความยาว " * 30
        for W, H in ((1080, 1920), (1920, 1080), (720, 720)):
            for kind, parts in (("notify", ["App", long]), ("popup", ["AirDrop", long, "", ""]),
                                ("select", [long]), ("folder", ["งาน วัน นี้"])):  # fmt: skip
                for where in ("top", "middle", "bottom"):
                    cue = {"kind": kind, "parts": parts, "where": where}
                    card, x, y = u.card_image(cue, W, H, FakeFonts(), pal)
                    img = card["img"]
                    self.assertTrue(
                        0 <= x and x + img.width <= W, (W, H, kind, x, img.width)
                    )
                    self.assertTrue(
                        0 <= y and y + img.height <= H,
                        (W, H, kind, where, y, img.height),
                    )

    def test_bad_theme_and_accent(self):
        for env in ({"THEME": "neon"}, {"ACCENT": "blue"}):
            with mock.patch.dict(os.environ, env), self.assertRaises(SystemExit):
                u.palette()


if __name__ == "__main__":
    unittest.main()
