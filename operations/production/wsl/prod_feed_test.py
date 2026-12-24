"""Tests for prod_feed.py: the sheet is checked before any work starts."""

import pathlib
import tempfile
import unittest

import prod_feed as pf


class Feed(unittest.TestCase):
    def sheet(self, text):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = pathlib.Path(d.name) / "feed.csv"
        p.write_text(text, encoding="utf-8")
        return p

    def test_rows_and_ids(self):
        rows = pf.read_feed(
            self.sheet("image,title,size\na.png,Hi,post+story\na.png,สวัสดี,\n"),
            {"a.png"},
        )
        self.assertEqual([r["id"] for r in rows], ["a-001", "a-002"])
        self.assertEqual(rows[0]["sizes"], ["post", "story"])
        self.assertEqual(rows[1]["sizes"], [])

    def test_bad_rows_stop_before_work(self):
        cases = [
            "image,title\nmissing.png,Hi\n",
            "image,title,size\na.png,Hi,huge\n",
            "image,title,style\na.png,Hi,fancy\n",
            "image,title,accent\na.png,Hi,red\n",
            "image,title,url\na.png,Hi,ftp://x\n",
            "id,image,title\nx,a.png,Hi\nX,a.png,Yo\n",
            "image,title,colour\na.png,Hi,red\n",
            "image\na.png\n",
            "image,title\na.png,\n",
            "id,image,title\n_sale,a.png,Hi\n",
            "id,image,title\nlayout-x,a.png,Hi\n",
            "image,title,price\na.png,Hi,1,290\n",
            "id,image,title\nlogo,a.png,Hi\n",
        ]
        for text in cases:
            with self.assertRaises(SystemExit, msg=text):
                pf.read_feed(self.sheet(text), {"a.png"})

    def test_ids_from_picture_names(self):
        rows = pf.read_feed(
            self.sheet("image,title\nMy Product.jpg,Hi\n"), {"My Product.jpg"}
        )
        self.assertEqual(rows[0]["id"], "My-Product-001")
        rows = pf.read_feed(
            self.sheet("image,title\nlayout-ref.png,Hi\nlogo.png,Yo\n"),
            {"layout-ref.png", "logo.png"},
        )
        self.assertEqual(
            [r["id"] for r in rows], ["img-layout-ref-001", "img-logo-002"]
        )

    def test_settings_come_back(self):
        import os

        os.environ["SUB"] = "job"
        seen = {}
        why = pf.with_env(
            {"TITLE": "t", "SUB": None},
            lambda: seen.update(t=os.environ["TITLE"], s=os.environ["SUB"]),
        )
        self.assertEqual(
            (why, seen), ("", {"t": "t", "s": "job"})
        )  # an empty cell keeps the job's own
        self.assertNotIn("TITLE", os.environ)
        self.assertIn(
            "stopped here",
            pf.with_env({}, lambda: (_ for _ in ()).throw(SystemExit("stopped here"))),
        )
        self.assertIn(
            "OSError",
            pf.with_env({}, lambda: (_ for _ in ()).throw(OSError("broken picture"))),
        )
        os.environ.pop("SUB")


if __name__ == "__main__":
    unittest.main()
