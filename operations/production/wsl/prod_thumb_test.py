"""Tests for prod_thumb.py: python3 -m unittest prod_thumb_test

How the title is set needs only the standard library."""

import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prod_thumb as t  # noqa: E402


def stats(left=0.01, right=0.2, bottom=0.2, paper=0.0):
    return {"left": left, "right": right, "bottom": bottom, "paper": paper}


class StyleTest(unittest.TestCase):
    def test_a_photo_with_a_calm_side_keeps_the_title_over_it(self):
        self.assertEqual(t.choose_style(stats(), False), ("over", "left"))
        self.assertEqual(t.choose_style(stats(0.2, 0.01), False), ("over", "right"))
        self.assertEqual(
            t.choose_style(stats(0.2, 0.2, 0.01), False), ("over", "bottom")
        )

    def test_busy_white_or_tall_frames_get_a_panel(self):
        self.assertEqual(t.choose_style(stats(0.2), False), ("panel", "left"))
        self.assertEqual(t.choose_style(stats(paper=0.9), False), ("panel", "left"))
        self.assertEqual(t.choose_style(stats(), True), ("panel", "left"))

    def test_never_on_the_face(self):
        for style in ("auto", "panel", "over"):
            self.assertEqual(
                t.choose_style(stats(), False, style, face_x=0.3)[1], "right"
            )
            self.assertEqual(
                t.choose_style(stats(0.2, 0.01), False, style, face_x=0.7)[1], "left"
            )

    def test_the_setting_wins(self):
        self.assertEqual(
            t.choose_style(stats(paper=0.9), False, "over", "bottom"),
            ("over", "bottom"),
        )
        self.assertEqual(
            t.choose_style(stats(), False, "panel", "right", face_x=0.9),
            ("panel", "right"),
        )


class TitleTest(unittest.TestCase):
    def test_at_most_three_lines(self):
        self.assertEqual(t.title_lines("a|b"), ["a", "b"])
        self.assertEqual(t.title_lines(" a | |b "), ["a", "b"])
        self.assertEqual(t.title_lines("a|b|c|d"), ["a b c d"])

    def test_broken_again_when_the_lines_are_too_small(self):
        def lockup(size):
            return types.SimpleNamespace(rows=[("x", size, 0)])

        look = mock.Mock(H=t.H)
        look.lockup.side_effect = [lockup(t.READ + 1)]
        self.assertEqual(t.set_title(look, "a|b", 500, 500).rows[0][1], t.READ + 1)
        look.lockup.side_effect = [lockup(40), lockup(90)]
        self.assertEqual(t.set_title(look, "a|b", 500, 500).rows[0][1], 90)
        look.lockup.side_effect = [lockup(60), lockup(62)]  # no gain: the writer's own
        self.assertEqual(t.set_title(look, "a|b", 500, 500).rows[0][1], 60)

    def test_the_time_badge_stays_free(self):
        x, y = t.BADGE
        self.assertGreaterEqual(t.W - x, 150)
        self.assertGreaterEqual(t.H - y, 80)


if __name__ == "__main__":
    unittest.main()
