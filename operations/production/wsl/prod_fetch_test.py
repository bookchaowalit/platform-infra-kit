"""Tests for prod_fetch.py on made-up pages served from this machine.

python3 -m unittest prod_fetch_test"""

import functools
import http.server
import os
import pathlib
import sys
import tempfile
import threading
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE))
import prod_fetch as pf  # noqa: E402

PAGE = """<html><head><link rel="stylesheet" href="/s.css"></head><body>
<img src="/logo.png" width="900" height="200">
<div id="comic"><img src="/c/{n}.jpg" alt="page"></div>
<div class="nav">{nav}</div></body></html>"""


class ParseTest(unittest.TestCase):
    def test_comic_picture_and_next(self):
        page = PAGE.format(
            n=1, nav='<a href="/p0">Prev</a> <a href="/p2" class="comic-nav-next">›</a>'
        )
        images, nexts = pf.parse(page, "https://x.test/p1")
        self.assertEqual(pf.pick_image(images), "https://x.test/c/1.jpg")
        self.assertEqual(
            pf.pick_next(nexts, "https://x.test/p1", set()), "https://x.test/p2"
        )

    def test_rel_next_and_words(self):
        _i, nexts = pf.parse(
            '<a href="/b">Next</a><link rel="next" href="/a">', "https://x.test/"
        )
        self.assertEqual(nexts[0], "https://x.test/a")
        _i, nexts = pf.parse(
            '<a href="/b">ต่อไป</a>', "https://x.test/", (*pf.NEXT_WORDS, "ต่อไป")
        )
        self.assertEqual(nexts, ["https://x.test/b"])

    def test_largest_without_comic_element(self):
        imgs, _n = pf.parse(
            '<img src="/a.jpg" width="10" height="10"><img src="/b.jpg" width="800" height="1200">',
            "https://x.test/",
        )
        self.assertEqual(pf.pick_image(imgs), "https://x.test/b.jpg")
        self.assertEqual(pf.pick_image(imgs, match="/a."), "https://x.test/a.jpg")


class SchemeTest(unittest.TestCase):
    def test_only_web_addresses(self):
        with self.assertRaises(pf.urllib.error.URLError):
            pf.get("file:///etc/passwd")


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class RunTest(unittest.TestCase):
    def test_follows_and_resumes(self):
        with (
            tempfile.TemporaryDirectory() as site,
            tempfile.TemporaryDirectory() as inbox,
        ):
            site = pathlib.Path(site)
            (site / "c").mkdir()
            for n in (1, 2, 3):
                nav = f'<a href="/p{n + 1}.html">Next</a>' if n < 3 else ""
                (site / f"p{n}.html").write_text(PAGE.format(n=n, nav=nav))
                (site / "c" / f"{n}.jpg").write_bytes(b"jpg%d" % n)
            (site / "robots.txt").write_text("User-agent: *\nDisallow:\n")
            srv = http.server.ThreadingHTTPServer(
                ("127.0.0.1", 0), functools.partial(Handler, directory=str(site))
            )
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{srv.server_port}"
            try:
                os.environ.update(DELAY="1", MAX="2")
                pf.fetch("book", f"{base}/p1.html", inbox)
                out = pathlib.Path(inbox) / "book"
                self.assertEqual(
                    sorted(p.name for p in out.glob("*.jpg")), ["0001.jpg", "0002.jpg"]
                )
                os.environ["MAX"] = "10"
                pf.fetch("book", f"{base}/p1.html", inbox)  # carries on, no repeats
                self.assertEqual((out / "0003.jpg").read_bytes(), b"jpg3")
                self.assertEqual(len(list(out.glob("*.jpg"))), 3)
            finally:
                srv.shutdown()
                srv.server_close()
                for k in ("DELAY", "MAX"):
                    os.environ.pop(k, None)


if __name__ == "__main__":
    unittest.main()
