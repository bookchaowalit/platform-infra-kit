"""Tests for prod_web3d.py (no browser, no download)."""

import hashlib
import io
import json
import pathlib
import tarfile
import tempfile
import unittest
from unittest import mock

import prod_web3d as w3

TEXT = """title: โหลแดง
bg: #101014
# แรก
view: front
บรรทัดหนึ่ง
# สอง
view: 40,15,1.6
# <สาม>
"""


class Parse(unittest.TestCase):
    def test_sections_and_views(self):
        p = w3.parse(TEXT)
        self.assertEqual((p["title"], p["bg"]), ("โหลแดง", "#101014"))
        self.assertEqual([s["head"] for s in p["sections"]], ["แรก", "สอง", "<สาม>"])
        self.assertEqual(p["sections"][0]["text"], ["บรรทัดหนึ่ง"])
        self.assertEqual(p["sections"][1]["view"], (40.0, 15.0, 1.6))

    def test_mistakes_stop_it(self):
        for bad in (
            "words first",
            "view: front",
            "# a\nview: under",
            "# a\nview: 0,0,99",
        ):
            with self.subTest(bad), self.assertRaises(SystemExit):
                w3.parse(bad)


class Page(unittest.TestCase):
    def test_words_are_escaped_and_the_button_is_last(self):
        page = w3.build(w3.parse(TEXT), "https://shop.example/?a=1&b=2|ซื้อ")
        self.assertIn("<h2>&lt;สาม&gt;</h2>", page)
        self.assertEqual(page.count("<section>"), 3)
        self.assertEqual(page.count('class="buy"'), 1)
        self.assertLess(page.index("&lt;สาม&gt;"), page.index('class="buy"'))
        self.assertIn("a=1&amp;b=2", page)
        self.assertNotRegex(page, r"@[A-Z]+@")
        self.assertNotIn("cdn", page)

    def test_words_that_look_like_a_slot_stay_words(self):
        page = w3.build(w3.parse("# @SCENE@\n@BG@"))
        self.assertIn("<h1>@SCENE@</h1><p>@BG@</p>", page)

    def test_ink_reads_on_the_background(self):
        self.assertEqual(w3.ink("#101014"), "#ffffff")
        self.assertEqual(w3.ink("#f5f5f7"), "#1d1f24")

    def test_bad_link_and_colour(self):
        p = w3.parse(TEXT)
        with self.assertRaises(SystemExit):
            w3.build(p, "javascript:alert(1)|x")
        with self.assertRaises(SystemExit):
            w3.build({**p, "bg": "red"})


class Model(unittest.TestCase):
    def test_a_glb_with_files_beside_it_is_noticed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / "a.glb"
            for doc, outside in (
                ({"buffers": [{"byteLength": 4}]}, False),
                ({"images": [{"uri": "data:image/png;base64,AA"}]}, False),
                ({"buffers": [{"uri": "a.bin"}]}, True),
                ({"images": [{"uri": "a.png"}]}, True),
            ):
                body = json.dumps(doc).encode()
                head = b"glTF" + (2).to_bytes(4, "little") + bytes(4)
                f.write_bytes(head + len(body).to_bytes(4, "little") + b"JSON" + body)
                self.assertEqual(w3.outside_files(f), outside)
            body = b'{"extensionsRequired": ["EXT_meshopt_compression"]}'
            f.write_bytes(head + len(body).to_bytes(4, "little") + b"JSON" + body)
            with self.assertRaises(SystemExit):
                w3.outside_files(f)
            f.write_bytes(b"x")
            with self.assertRaises(SystemExit):
                w3.outside_files(f)


class Libraries(unittest.TestCase):
    def test_a_changed_archive_is_refused_and_the_right_one_kept(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            info = tarfile.TarInfo("package/a.js")
            info.size = 2
            t.addfile(info, io.BytesIO(b"ok"))
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            for sha, good in (
                ("0" * 64, False),
                (hashlib.sha256(data).hexdigest(), True),
            ):
                with (
                    mock.patch.object(w3, "CACHE", home),
                    mock.patch.object(w3, "LIBS", [("x", "1", sha, ["a.js"])]),
                    mock.patch("urllib.request.urlopen", return_value=io.BytesIO(data)),
                ):
                    if good:
                        w3.copy_libraries(home / "lib")
                        self.assertEqual((home / "lib/x/a.js").read_bytes(), b"ok")
                    else:
                        with self.assertRaises(SystemExit):
                            w3.libraries()
                        self.assertFalse((home / "x-1").exists())


if __name__ == "__main__":
    unittest.main()
