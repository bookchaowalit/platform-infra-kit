"""Tests for prod_ai's sound levelling (needs ffmpeg): python3 -m unittest prod_audio_test"""

import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_ai  # noqa: E402


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class LevelTest(unittest.TestCase):
    def test_sharp_clicks_stay_under_the_ceiling_after_aac(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = pathlib.Path(tmp, "clicks.mp4")
            # a tone switched on and off: sharp edges that AAC pushes over a limiter's level
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x240:d=6",
                            "-f", "lavfi", "-i", "sine=f=880:d=6", "-af",
                            "volume='if(lt(mod(t,0.5),0.06),1,0.05)':eval=frame", "-shortest",
                            "-c:v", "libx264", "-c:a", "aac", str(clip)], check=True)  # fmt: skip
            prod_ai.level_video(clip, -14)
            peak = prod_ai.true_peak(clip)
            self.assertIsNotNone(peak)
            self.assertLessEqual(peak, prod_ai.CEILING)

    def test_a_muted_track_is_not_brought_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = pathlib.Path(tmp, "muted.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x240:d=3",
                            "-f", "lavfi", "-i", "sine=f=440:d=3", "-af", "volume=-70dB", "-shortest",
                            "-c:v", "libx264", "-c:a", "aac", str(clip)], check=True)  # fmt: skip
            note = prod_ai.level_video(clip, -14)
            self.assertIn("silent", note)
            self.assertLess(
                prod_ai.measure(clip, None), prod_ai.SILENT
            )  # -70 dB stays -70

    def test_a_short_loud_clip_is_still_limited(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = pathlib.Path(tmp, "blip.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x240:d=0.25",
                            "-f", "lavfi", "-i", "sine=f=440:d=0.25", "-af", "volume=8dB", "-shortest",
                            "-c:v", "libx264", "-c:a", "aac", str(clip)], check=True)  # fmt: skip
            prod_ai.level_video(clip, -14)
            peak = prod_ai.true_peak(clip)
            self.assertTrue(peak is None or peak <= prod_ai.CEILING, peak)

    def test_silence_has_no_peak(self):
        with tempfile.TemporaryDirectory() as tmp:
            quiet = pathlib.Path(tmp, "quiet.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=d=1", str(quiet)],
                           check=True)  # fmt: skip
            self.assertIsNone(prod_ai.true_peak(quiet))


if __name__ == "__main__":
    unittest.main()
