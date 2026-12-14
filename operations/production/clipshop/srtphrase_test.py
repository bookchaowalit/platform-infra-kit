"""Tests for srtphrase.py (one caption per script phrase, timed from Whisper) and the
pure parts of photoedit.py (which picture each script line shows)."""

import os
import subprocess
import sys
import tempfile
import unittest
import itertools

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photoedit  # noqa: E402

HEARD = """1
00:00:00,500 --> 00:00:02,000
ผิวหมองแต่งหน้าไม่ติด

2
00:00:02,000 --> 00:00:04,000
เซรั่มตัวนี้ช่วยได้

3
00:00:04,000 --> 00:00:05,000
กดตระกร้าเลย
"""

# three lines, five phrases; Whisper misspelled ตะกร้า
SCRIPT = "ผิวหมอง แต่งหน้าไม่ติด\nเซรั่มตัวนี้ ช่วยได้\nกดตะกร้าเลย\n"


def run(heard, script):
    with tempfile.TemporaryDirectory() as d:
        h, s = os.path.join(d, "h.srt"), os.path.join(d, "s.txt")
        with open(h, "w", encoding="utf-8") as f:
            f.write(heard)
        with open(s, "w", encoding="utf-8") as f:
            f.write(script)
        return subprocess.run(
            [sys.executable, os.path.join(HERE, "srtphrase.py"), h, s],
            check=True,
            capture_output=True,
            text=True,
        ).stdout


def parse(out):
    cues = []
    for b in out.strip().split("\n\n"):
        lines = b.splitlines()
        a, z = lines[1].split(" --> ")
        cues.append((photoedit_sec(a), photoedit_sec(z), lines[2]))
    return cues


def photoedit_sec(v):
    h, m, s = v.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


class SrtPhrase(unittest.TestCase):
    def test_one_caption_per_phrase_spelled_from_script(self):
        cues = parse(run(HEARD, SCRIPT))
        self.assertEqual(
            [c[2] for c in cues],
            ["ผิวหมอง", "แต่งหน้าไม่ติด", "เซรั่มตัวนี้", "ช่วยได้", "กดตะกร้าเลย"],
        )

    def test_times_follow_whisper_in_order(self):
        cues = parse(run(HEARD, SCRIPT))
        self.assertAlmostEqual(cues[0][0], 0.5, places=2)
        self.assertAlmostEqual(cues[2][0], 2.0, delta=0.15)
        self.assertAlmostEqual(cues[4][0], 4.0, delta=0.15)
        self.assertAlmostEqual(cues[-1][1], 5.0, places=2)
        for prev, cur in itertools.pairwise(cues):
            self.assertLessEqual(prev[0], cur[0])
        for a, b, _ in cues:
            self.assertGreaterEqual(b - a, 0.35 - 1e-6)


class PhotoEditPlan(unittest.TestCase):
    def test_line_starts_from_first_phrase_of_each_line(self):
        cues = parse(run(HEARD, SCRIPT))
        with tempfile.NamedTemporaryFile(
            "w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write(SCRIPT)
        try:
            starts = photoedit.line_starts(f.name, cues, 0.25)
        finally:
            os.unlink(f.name)
        self.assertEqual(len(starts), 3)
        self.assertAlmostEqual(starts[0], cues[0][0] + 0.25)
        self.assertAlmostEqual(starts[1], cues[2][0] + 0.25)
        self.assertAlmostEqual(starts[2], cues[4][0] + 0.25)

    def test_each_line_shows_its_picture_and_shots_fill_the_clip(self):
        shots = photoedit.plan(["a.png", "b.png", "c.png"], 9.0, [0.0, 3.0, 6.0])
        self.assertAlmostEqual(sum(s[1] for s in shots), 9.0)
        t, seen = 0.0, []
        for pic, secs, *_ in shots:
            seen.append((round(t, 3), pic))
            t += secs
        self.assertTrue(all(p == "a.png" for s, p in seen if s < 3.0))
        self.assertTrue(all(p == "b.png" for s, p in seen if 3.0 <= s < 6.0))
        self.assertTrue(all(p == "c.png" for s, p in seen if s >= 6.0))
        # a cut about every 1.2 s, not a slideshow
        self.assertTrue(all(0.8 <= s[1] <= 1.6 for s in shots))


if __name__ == "__main__":
    unittest.main()
