"""Tests for prod_voiceover.py (standard library; ffmpeg for the last one): python3 -m unittest prod_voiceover_test"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_voiceover as vo  # noqa: E402

S = {"start": 0.5, "tail": 0.5, "original": -18.0, "mix": "replace"}


class ScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        self.video = self.d / "app.mp4"
        self.video.write_text("v")

    def tearDown(self):
        self.tmp.cleanup()

    def test_own_script_wins_over_shared(self):
        (self.d / "vo.txt").write_text("ทุกคลิป", encoding="utf-8")
        self.assertEqual(vo.script_for(self.video).name, "vo.txt")
        (self.d / "app_vo.txt").write_text("ของคลิปนี้", encoding="utf-8")
        self.assertEqual(vo.script_for(self.video).name, "app_vo.txt")

    def test_no_script_is_none_and_an_empty_one_stops(self):
        self.assertIsNone(vo.script_for(self.video))
        (self.d / "app_vo.txt").write_text("  \n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            vo.script_for(self.video)


class TimingTest(unittest.TestCase):
    def test_the_video_is_held_when_the_voice_is_longer(self):
        self.assertAlmostEqual(vo.length(3.0, 4.0, S), 5.0)
        self.assertAlmostEqual(vo.length(10.0, 4.0, S), 10.0)
        cmd = " ".join(vo.command("a.mp4", "v.wav", "o.mp4", 3.0, 4.0, False, S))
        self.assertIn("tpad=stop_mode=clone:stop_duration=2.000", cmd)
        self.assertIn("adelay=500", cmd)
        self.assertIn("-t 5.000", cmd)
        self.assertIn("scale=trunc(iw/2)*2:trunc(ih/2)*2", cmd)  # an odd recording size

    def test_mix_over_keeps_the_own_sound_lowered_only_when_there_is_one(self):
        over = dict(S, mix="over")
        cmd = " ".join(vo.command("a.mp4", "v.wav", "o.mp4", 10.0, 4.0, True, over))
        self.assertIn("volume=-18.0dB", cmd)
        self.assertIn("amix", cmd)
        self.assertNotIn("tpad", cmd)
        cmd = " ".join(vo.command("a.mp4", "v.wav", "o.mp4", 10.0, 4.0, False, over))
        self.assertNotIn("amix", cmd)

    def test_srt_moves_by_the_start(self):
        srt = "1\n00:00:00,000 --> 00:00:01,250\nสวัสดี\n\n2\n00:00:59,900 --> 00:01:00,100\nครับ\n"
        moved = vo.shift_srt(srt, 0.5)
        self.assertIn("00:00:00,500 --> 00:00:01,750", moved)
        self.assertIn("00:01:00,400 --> 00:01:00,600", moved)
        said = vo.shift_srt(
            "1\n00:00:01,000 --> 00:00:02,000\nเริ่ม 00:00:59.900 ตรงเวลา\n", 0.5
        )
        self.assertIn(
            "เริ่ม 00:00:59.900 ตรงเวลา", said
        )  # a time in the words is not moved

    def test_bad_settings_stop(self):
        for env in ({"MIX": "loud"}, {"START": "x"}, {"ORIGINAL": "5"}):
            with mock.patch.dict(os.environ, env), self.assertRaises(SystemExit):
                vo.settings()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class FfmpegTest(unittest.TestCase):
    def test_a_short_silent_video_gets_the_whole_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            run = lambda *a: subprocess.run(
                ["ffmpeg", "-v", "error", "-y", *a], check=True
            )  # noqa: E731
            run(
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:s=320x240:d=2",
                "-r",
                "30",
                str(d / "a.mp4"),
            )
            run("-f", "lavfi", "-i", "sine=frequency=440:duration=3", str(d / "v.wav"))
            subprocess.run(
                vo.command(d / "a.mp4", d / "v.wav", d / "o.mp4", 2.0, 3.0, False, S),
                check=True,
            )
            total, sound = vo.probe(d / "o.mp4")
            self.assertTrue(sound)
            self.assertAlmostEqual(total, 4.0, delta=0.1)
            run(
                "-f",
                "lavfi",
                "-i",
                "color=c=red:s=320x240:d=2",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=220:duration=5",
                "-r",
                "30",
                str(d / "long.mp4"),
            )  # sound longer than picture
            picture, _ = vo.probe(d / "long.mp4")
            self.assertAlmostEqual(picture, 2.0, delta=0.1)  # fmt: skip


if __name__ == "__main__":
    unittest.main()
