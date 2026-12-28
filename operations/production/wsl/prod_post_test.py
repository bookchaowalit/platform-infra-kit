"""Tests for prod-post's checks before sending (standard library): python3 -m unittest prod_post_test"""

import ast
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).parent


def load():
    loader = importlib.machinery.SourceFileLoader("prod_post", str(HERE / "prod-post"))
    spec = importlib.util.spec_from_loader("prod_post", loader)
    mod = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, ["prod-post"]
    try:
        loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod


class HashtagTest(unittest.TestCase):
    def setUp(self):
        self.m = load()

    def tags(self, platform, caption):
        return [
            p
            for p in self.m.check(platform, caption, "a title", False)
            if "hashtag" in p
        ]

    def test_instagram_takes_five(self):
        five = "ลองดื่มวันละ 1 ช้อน\n\n#ผงรสส้ม #ดื่มตอนเช้า #สุขภาพดี #a #b"
        self.assertEqual(self.tags("instagram", five), [])
        self.assertEqual(len(self.tags("instagram", five + " #หก")), 1)

    def test_a_lone_number_sign_is_not_a_hashtag(self):
        self.assertEqual(self.tags("instagram", "ลด 50% # คุ้ม #1 #2 #3 #4 #5"), [])

    def test_a_queued_post_is_checked_again_when_sent(self):
        m = self.m
        m.load = lambda name: {"ig_id": "1", "page_token": "t"}
        m.r2_link = lambda path: self.fail("nothing is uploaded")
        t = {
            "path": "/x/a_4x5.jpg",
            "video": False,
            "caption": " ".join(f"#t{i}" for i in range(6)),
        }
        with self.assertRaises(m.Fail):
            m.send_instagram(t, {"caption": ""})

    def test_other_platforms_are_not_held_to_five(self):
        self.assertEqual(self.tags("tiktok", " ".join(f"#t{i}" for i in range(8))), [])


class VersionTest(unittest.TestCase):
    def test_the_latest_version_is_by_number(self):
        import tempfile

        m = load()
        with tempfile.TemporaryDirectory() as tmp:
            for v, text in (("v999", "old"), ("v1000", "new")):
                d = pathlib.Path(tmp, "launch", "posttext", v)
                d.mkdir(parents=True)
                (d / "clip_youtube.txt").write_text(f"title\n{text}")
            m.RENDERS = tmp
            tjob, out = m.posttext_files("launch/posttext", "clip", "launch/posttext")
        self.assertEqual(tjob, "launch/posttext/v1000")
        self.assertEqual(out["youtube"][0], "new")


class FakeGraph:
    """Stands in for the Graph API: records each call, answers like it."""

    def __init__(self):
        self.calls, self.n = [], 0

    def __call__(self, method, path, token, form=None, host="graph.facebook.com"):
        self.calls.append((method, path, dict(form or {})))
        if method == "GET":
            return {
                "status_code": "FINISHED",
                "permalink": "https://x/p",
                "permalink_url": "https://x/f",
            }
        self.n += 1
        return {"id": f"id{self.n}"}


class CarouselStoryTest(unittest.TestCase):
    def setUp(self):
        self.m = load()
        self.g = FakeGraph()
        self.m.graph = self.g
        self.m.load = lambda name: {"ig_id": "IG", "page_id": "PAGE", "page_token": "T"}
        self.m.r2_link = lambda path: f"https://r2/{pathlib.Path(path).name}"

    def test_instagram_carousel_is_items_then_one_post(self):
        t = {"platform": "instagram", "kind": "carousel", "path": "/j/a_4x5.jpg", "video": False,
             "paths": ["/j/a_4x5.jpg", "/j/b_4x5.mp4"], "caption": "สองรูป #a"}  # fmt: skip
        self.m.send_instagram(t, {"caption": ""})
        posts = [c for c in self.g.calls if c[0] == "POST"]
        self.assertEqual(
            posts[0][2],
            {"is_carousel_item": "true", "image_url": "https://r2/a_4x5.jpg"},
        )
        self.assertEqual(posts[1][2]["media_type"], "VIDEO")
        self.assertEqual(
            posts[2][2],
            {"media_type": "CAROUSEL", "children": "id1,id2", "caption": "สองรูป #a"},
        )
        self.assertEqual(posts[3], ("POST", "IG/media_publish", {"creation_id": "id3"}))

    def test_facebook_carousel_is_unpublished_photos_in_one_post(self):
        t = {"platform": "facebook", "kind": "carousel", "path": "/j/a_4x5.jpg", "video": False,
             "paths": ["/j/a_4x5.jpg", "/j/b_4x5.jpg"], "caption": "สองรูป"}  # fmt: skip
        self.m.send_facebook(t, {"caption": ""})
        posts = [c for c in self.g.calls if c[0] == "POST"]
        self.assertEqual(posts[0][2]["published"], "false")
        feed = posts[2]
        self.assertEqual(feed[1], "PAGE/feed")
        self.assertEqual(feed[2]["attached_media[1]"], '{"media_fbid": "id2"}')
        self.assertEqual(t["remote_id"], "id3")

    def test_a_story_has_no_caption(self):
        t = {
            "platform": "instagram",
            "kind": "story",
            "path": "/j/a_9x16.jpg",
            "video": False,
        }
        self.m.send_instagram(t, {"caption": "ไม่ใช้"})
        first = next(c for c in self.g.calls if c[0] == "POST")[2]
        self.assertEqual(
            first, {"media_type": "STORIES", "image_url": "https://r2/a_9x16.jpg"}
        )

    def test_a_story_is_not_held_to_the_hashtag_limit(self):
        caption = " ".join(f"#t{i}" for i in range(8))
        t = {
            "platform": "instagram",
            "kind": "story",
            "path": "/j/a_9x16.jpg",
            "video": False,
        }
        self.m.send_instagram(t, {"caption": caption})  # the caption is not sent
        t = {"platform": "instagram", "path": "/j/a_4x5.jpg", "video": False}
        with self.assertRaises(self.m.Fail):
            self.m.send_instagram(t, {"caption": caption})

    def test_targets(self):
        files = {"9x16": "/j/a_9x16.jpg", "4x5": "/j/a_4x5.jpg"}
        t, why = self.m.story_target("instagram", files)
        self.assertEqual((t["kind"], t["path"], why), ("story", "/j/a_9x16.jpg", None))
        self.assertIsNone(self.m.story_target("facebook", files)[0])
        src = [("a", {"4x5": "/j/a_4x5.jpg"}), ("b", {"1x1": "/j/b_1x1.mp4"})]
        t, why = self.m.carousel_target("instagram", src)
        self.assertEqual(t["paths"], ["/j/a_4x5.jpg", "/j/b_1x1.mp4"])
        self.assertIsNone(
            self.m.carousel_target("facebook", src)[0]
        )  # Facebook: pictures only
        self.assertIsNone(self.m.carousel_target("youtube", src)[0])
        both = [
            ("a", {"4x5": "/j/a_4x5.mp4", "1x1": "/j/a_1x1.jpg"}),
            ("b", {"4x5": "/j/b_4x5.jpg"}),
        ]
        t, _ = self.m.carousel_target("facebook", both)
        self.assertEqual(
            t["paths"], ["/j/a_1x1.jpg", "/j/b_4x5.jpg"]
        )  # the picture, not the 4:5 video

    def test_carousel_files_keep_the_order_and_the_limits(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp, "shop", "graphic", "v001")
            d.mkdir(parents=True)
            for n in ("a", "b", "c"):
                (d / f"{n}_4x5.jpg").write_text("p")
            self.m.RENDERS = tmp
            got = self.m.carousel_files("shop/graphic/v001", "c,a")
            self.assertEqual([x for x, _ in got], ["c", "a"])
            (d / "a_02_9x16.jpg").write_text(
                "story"
            )  # a factory's story is a source of its own
            self.assertEqual(
                [x for x, _ in self.m.carousel_files("shop/graphic/v001", "all")],
                ["a", "b", "c"],
            )
            for bad in ("a", "a,a", "a,z"):
                with self.assertRaises(SystemExit):
                    self.m.carousel_files("shop/graphic/v001", bad)


class PosttextTest(unittest.TestCase):
    def test_posttext_asks_instagram_for_five_at_most(self):
        tree = ast.parse((HERE / "prod_posttext.py").read_text(encoding="utf-8"))
        values = {
            node.targets[0].id: ast.literal_eval(node.value)
            for node in tree.body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ("PLATFORMS", "IG_HASHTAGS")
        }  # fmt: skip
        self.assertEqual(values["PLATFORMS"]["instagram"][0][1], 5)
        self.assertEqual(
            values["IG_HASHTAGS"], load().IG_HASHTAGS
        )  # the writer and the check agree


class CapTest(unittest.TestCase):
    def test_only_the_extra_hashtags_go(self):
        import importlib

        sys.path.insert(0, str(HERE))
        sys.modules.setdefault("prod_ai", type(sys)("prod_ai"))
        for name in ("IMAGE", "VIDEO"):
            setattr(sys.modules["prod_ai"], name, set())
        for name in ("env_int", "inputs", "load_audio", "whisper_model"):
            setattr(sys.modules["prod_ai"], name, None)
        pt = importlib.import_module("prod_posttext")
        body = "ลอง #หนึ่ง #สอง วันนี้ #สาม #สี่ #ห้า #หก แล้วกดติดตาม\n\n#เจ็ด"
        got = pt.cap_hashtags(body, 5)
        self.assertEqual(got, "ลอง #หนึ่ง #สอง วันนี้ #สาม #สี่ #ห้า แล้วกดติดตาม")
        self.assertIn("แล้วกดติดตาม", got)  # the call to action stays
        self.assertEqual(pt.cap_hashtags("ไม่มีแท็ก", 5), "ไม่มีแท็ก")
        link = "#a #b #c #d #e อ่าน https://x.com/offer#terms #🌵"
        self.assertEqual(
            pt.cap_hashtags(link, 5), "#a #b #c #d #e อ่าน https://x.com/offer#terms"
        )
        price = "#a #b #c #d #e #sale$25 วันนี้"
        self.assertEqual(pt.cap_hashtags(price, 5), "#a #b #c #d #e $25 วันนี้")
        stuck = "#a #b #c #d #e\n#f#g อ่านต่อ"
        self.assertEqual(len(pt.hashtag_spans(pt.cap_hashtags(stuck, 5))), 5)
        link2 = "#a #b #c #d #e https://x.com #ลด/โปร"
        self.assertEqual(pt.cap_hashtags(link2, 5), "#a #b #c #d #e https://x.com /โปร")
        keycap = "#\ufe0f\u20e3 ดูรายละเอียด #a #b #c #d #e"
        self.assertEqual(len(pt.hashtag_spans(keycap)), 5)
        self.assertEqual(len(pt.hashtag_spans("#a #b #c #d #e#f")), 6)
        self.assertEqual(len(pt.hashtag_spans("\uff03ลดราคา #a")), 2)
        self.assertEqual(pt.cap_hashtags("#a #b #c #d #e#f ok", 5), "#a #b #c #d #e ok")
        self.assertEqual(len(pt.hashtag_spans("#a,#b #c")), 3)
        self.assertEqual(
            pt.hashtag_spans("en.wikipedia.org/wiki/Avatar_(2009_film)#Plot"), []
        )
        # the writer and the check count alike
        for text in (
            body,
            link,
            "#🌵 #a",
            "ลด 50% # คุ้ม",
            keycap,
            "#$25 #a",
            price,
            "#เจ็ด#แปด",
        ):
            self.assertEqual(
                len(pt.hashtag_spans(text)), len(load().hashtag_spans(text)), text
            )
        accent = "#a #b #c #d #e #cafe\u0301time ok"
        self.assertEqual(pt.cap_hashtags(accent, 5), "#a #b #c #d #e ok")
        six = "#a #b #c #d #e #โปรโมชัน(ถึงวันศุกร์)"
        self.assertEqual(pt.cap_hashtags(six, 5), "#a #b #c #d #e (ถึงวันศุกร์)")


class NothingWithoutYesTest(unittest.TestCase):
    """The owner's rule: prod-post only shows its plan until --yes."""

    JOB = "launch/social/v001"

    def run_post(self, *argv):
        """(what it printed, what it would have sent); any way out to the network fails the test."""
        m = load()

        def no(*a, **k):
            raise AssertionError(f"went out: {a[:1]}")

        sent = []
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            folder = pathlib.Path(tmp, self.JOB)
            folder.mkdir(parents=True)
            for name in ("clip_9x16.mp4", "clip_4x5.mp4"):
                (folder / name).write_bytes(b"x")
            m.RENDERS = tmp
            m.connected = lambda p: (f"account of {p}", "")
            m.account = lambda p: f"account of {p}"
            m.duration = lambda path: 20
            m.qc_checks = lambda plan: ([], [])
            m.in_r2 = lambda paths: dict.fromkeys(paths, True)  # only lists a bucket
            m.lock = contextlib.nullcontext
            m.write_post = lambda p: sent.append(("queued", p["at"]))
            m.send_post = lambda p, alert: sent.append(
                ("sent", [t["platform"] for t in p["targets"]])
            )
            for name in (
                "call",
                "graph",
                "r2_link",
                "send_instagram",
                "send_facebook",
                "send_youtube",
                "send_tiktok",
            ):
                self.assertTrue(callable(getattr(m, name)))
                setattr(m, name, no)
            stack.enter_context(mock.patch("socket.socket.connect", no))
            stack.enter_context(mock.patch("socket.create_connection", no))
            stack.enter_context(mock.patch("urllib.request.urlopen", no))
            stack.enter_context(mock.patch.object(m.subprocess, "run", no))
            out = io.StringIO()
            stack.enter_context(contextlib.redirect_stdout(out))
            m.sys.argv, before = (
                ["prod-post", self.JOB, "--caption", "hello there", *argv],
                m.sys.argv,
            )
            try:
                m.main()
            finally:
                m.sys.argv = before
        return out.getvalue(), sent

    def test_the_plan_is_shown_and_nothing_goes_out(self):
        soon = (dt.datetime.now(dt.UTC) + dt.timedelta(days=2)).strftime(
            "%Y-%m-%d %H:%M"
        )
        for when in ([], ["--now"], ["--at", soon]):
            with self.subTest(when=when), mock.patch.dict("os.environ"):
                printed, sent = self.run_post(*when)
                self.assertEqual(sent, [])
                self.assertIn("Nothing sent", printed)
                self.assertIn("hello there", printed)
                for platform in ("instagram", "facebook", "youtube", "tiktok"):
                    self.assertIn(f"account of {platform}", printed)

    def test_yes_is_what_sends(self):
        """The same run with --yes does reach the sender: the test above would notice a missing check."""
        _, sent = self.run_post("--now", "--yes")
        self.assertEqual([kind for kind, _ in sent], ["queued", "sent"])


if __name__ == "__main__":
    unittest.main()
