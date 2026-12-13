"""Tests for wordfix.py: misheard words fixed in place, longest first."""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class WordFix(unittest.TestCase):
    def test_fixes_in_place_longest_first(self):
        with tempfile.TemporaryDirectory() as d:
            fixes, srt = os.path.join(d, "fixes.txt"), os.path.join(d, "a.srt")
            with open(fixes, "w", encoding="utf-8") as f:
                f.write(
                    "# shop words\nตะมินซี=วิตามินซี\nผงตะมินซี=วิตามินซีชนิดผง\n\nแคนวัส=แคนวาส\nno sign\n"
                )
            with open(srt, "w", encoding="utf-8") as f:
                f.write("1\n00:00:01,000 --> 00:00:02,000\nผงตะมินซี กับกระเป๋าแคนวัส\n")
            subprocess.run(
                [sys.executable, os.path.join(HERE, "wordfix.py"), fixes, srt],
                check=True,
            )
            with open(srt, encoding="utf-8") as f:
                out = f.read()
            self.assertIn("วิตามินซีชนิดผง กับกระเป๋าแคนวาส", out)
            self.assertIn("00:00:01,000 --> 00:00:02,000", out)

    def test_empty_fix_list_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            fixes, txt = os.path.join(d, "fixes.txt"), os.path.join(d, "a.txt")
            open(fixes, "w").close()
            with open(txt, "w", encoding="utf-8") as f:
                f.write("เหมือนเดิม")
            subprocess.run(
                [sys.executable, os.path.join(HERE, "wordfix.py"), fixes, txt],
                check=True,
            )
            with open(txt, encoding="utf-8") as f:
                self.assertEqual(f.read(), "เหมือนเดิม")


if __name__ == "__main__":
    unittest.main()
