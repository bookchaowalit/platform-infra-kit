"""Tests for prod_web.py (no browser needed)."""

import json
import unittest

import prod_web as pw


class Tokens(unittest.TestCase):
    def test_brand_colour_is_primary_500(self):
        t = pw.build_tokens((226, 84, 28), {}, "")
        self.assertEqual(t["primary"][500], (226, 84, 28))
        self.assertEqual(len(t["primary"]), 10)

    def test_overrides_and_outputs(self):
        t = pw.build_tokens(
            (10, 20, 30), {"primary": "#3366cc", "radius": "12"}, "Kanit"
        )
        self.assertEqual(pw.hexc(t["primary"][500]), "#3366cc")
        self.assertEqual(t["radius"]["md"], 12)
        css = pw.tokens_css(t)
        self.assertIn("--color-primary-500: #3366cc;", css)
        self.assertIn('[data-theme="dark"]', css)
        data = pw.tokens_json(t)
        self.assertEqual(data["color"]["primary"]["500"]["$type"], "color")
        json.loads(pw.tailwind(t).split("module.exports = ", 1)[1].rstrip(";\n"))

    def test_bad_values(self):
        with self.assertRaises(SystemExit):
            pw.build_tokens((1, 2, 3), {"base": "40"}, "")
        with self.assertRaises(SystemExit):
            pw.rgb("blue")


class Wireframe(unittest.TestCase):
    def test_parse_and_links(self):
        s = pw.parse_wireframe(
            "# Home\nnav: A -> Home | B -> Shop\nhero: t | s | Go -> Shop\n# Shop\ncards: 2\n"
        )
        self.assertEqual([n for n, _c in s], ["Home", "Shop"])
        page = pw.prototype_page("T", s)
        self.assertIn('href="#shop"', page)

    def test_link_to_missing_screen(self):
        with self.assertRaises(SystemExit):
            pw.parse_wireframe("# Home\nbutton: Buy -> Cart\n")

    def test_unknown_component_and_duplicates(self):
        with self.assertRaises(SystemExit):
            pw.parse_wireframe("# Home\ncarousel: 3\n")
        with self.assertRaises(SystemExit):
            pw.parse_wireframe("# A\ntext:\n# A\ntext:\n")

    def test_text_is_escaped(self):
        self.assertIn("&lt;b&gt;", pw.component("title", ["<b>"]))


class Flow(unittest.TestCase):
    def test_parse(self):
        f = pw.parse_flow("a.png 10,20,90,30 -> b.png\n", ["a.png", "b.png"])
        self.assertEqual(f["a.png"][0], (10.0, 20.0, 90.0, 30.0, "b.png"))

    def test_bad_box_or_picture(self):
        with self.assertRaises(SystemExit):
            pw.parse_flow("a.png 50,20,40,30 -> b.png\n", ["a.png", "b.png"])
        with self.assertRaises(SystemExit):
            pw.parse_flow("a.png 1,2,3,4 -> c.png\n", ["a.png", "b.png"])


class Story(unittest.TestCase):
    def test_parse_and_reach(self):
        title, p, start = pw.parse_story(
            "title: T\n# A\nhi\n[[go -> B]]\n# B\nend\n# C\nlost\n"
        )
        self.assertEqual((title, start), ("T", "A"))
        self.assertEqual(p["A"]["choices"], [("go", "B")])
        self.assertEqual(pw.reachable(p, start), {"A", "B"})

    def test_missing_passage(self):
        with self.assertRaises(SystemExit):
            pw.parse_story("# A\n[[B]]\n")


class Ad(unittest.TestCase):
    def test_click_tag_and_size(self):
        h = pw.ad_html(
            300,
            250,
            "T <x>",
            "9",
            "Buy",
            "https://e.com/a?b=1",
            (10, 20, 30),
            False,
            "product.jpg",
        )
        self.assertIn('var clickTag = "https://e.com/a?b=1";', h)
        self.assertIn('content="width=300,height=250"', h)
        self.assertIn("T &lt;x&gt;", h)


if __name__ == "__main__":
    unittest.main()
