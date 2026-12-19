"""Tests for prod-post's checks before sending (standard library): python3 -m unittest prod_post_test"""

import ast
import importlib.machinery
import importlib.util
import pathlib
import sys
import unittest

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


if __name__ == "__main__":
    unittest.main()
