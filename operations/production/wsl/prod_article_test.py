"""Tests for prod_article word fixes (no GPU, no models)."""

import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_article  # noqa: E402


class WordFixes(unittest.TestCase):
    def test_longest_first_one_pass(self):
        fixes = {"กด": "x", "กดตะกร่า": "กดตะกร้า", "ตีด": "ติด"}
        self.assertEqual(
            prod_article.fix_words("กดตะกร่า แต่งหน้าไม่ตีด", fixes),
            "กดตะกร้า แต่งหน้าไม่ติด",
        )

    def test_no_fixes(self):
        self.assertEqual(prod_article.fix_words("abc", {}), "abc")

    def test_sources(self):
        with tempfile.TemporaryDirectory() as home:
            shop = pathlib.Path(home, "art", "clipshop", "demo")
            shop.mkdir(parents=True)
            (shop / "fixes.txt").write_text("# list\nสีช้า=สีชา\n\nbad line\n")
            proj = pathlib.Path(home, "proj")
            proj.mkdir()
            (proj / "fixes.txt").write_text("รสสม=รสส้ม\n")
            env = {"SHOP": "demo", "FIX": "ไลน์ วันนี้=ไลฟ์ วันนี้, same=same"}
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(
                    pathlib.Path, "home", return_value=pathlib.Path(home)
                ),
            ):
                fixes = prod_article.word_fixes(proj)
        self.assertEqual(
            fixes,
            {"สีช้า": "สีชา", "รสสม": "รสส้ม", "ไลน์ วันนี้": "ไลฟ์ วันนี้"},
        )

    def test_bad_shop(self):
        with (
            mock.patch.dict(os.environ, {"SHOP": "../x"}),
            self.assertRaises(SystemExit),
        ):
            prod_article.word_fixes(".")


if __name__ == "__main__":
    unittest.main()
