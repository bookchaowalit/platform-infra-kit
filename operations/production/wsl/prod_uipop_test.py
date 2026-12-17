"""Tests for prod_uipop.py: python3 -m unittest prod_uipop_test

Cue parsing and the ffmpeg filter need only the standard library; drawing the
cards needs Pillow and the prod fonts (skipped without them)."""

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
        hdr = u.overlay_filter([(cue, 54, 130, 200)], hdr=True)
        self.assertTrue(
            hdr.startswith("[0:v]zscale=t=linear") and "tonemap=hable" in hdr
        )
        self.assertIn("[base][c1]overlay", hdr)
        self.assertIn(
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709[out]", hdr
        )
        self.assertNotIn("zscale", u.overlay_filter([(cue, 54, 130, 200)]))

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
        f = u.overlay_filter([(cue, 1, 2, 3)], fps="29.97")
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

    def test_filter_slides_and_fades_each_card(self):
        cues = [{"start": 0.5, "end": 3, "kind": "notify", "where": "top"},
                {"start": 3, "end": 6, "kind": "popup", "where": "middle"}]  # fmt: skip
        f = u.overlay_filter([(cues[0], 54, 130, 200), (cues[1], 100, 800, 300)])
        self.assertIn(
            "[1:v]format=rgba,fade=in:st=0.500:d=0.18:alpha=1,fade=out:st=2.850", f
        )
        self.assertIn(
            "[0:v][c1]overlay=x=54:y='130+-24.0*max(0\\,1-(t-0.500)/0.22)'", f
        )  # top: down
        self.assertIn(
            "[v1][c2]overlay=x=100:y='800+36.0*max(0\\,1-(t-3.000)/0.22)'", f
        )  # up
        self.assertIn("enable='between(t\\,3.000\\,6.000)'[v2]", f)
        self.assertTrue(
            f.endswith("[v2]crop=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p[out]")
        )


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
                    img, x, y = u.card_image(cue, W, H, FakeFonts(), pal)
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
