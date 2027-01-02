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


class VoiceTest(unittest.TestCase):
    def test_the_licence_of_the_voice_is_asked_for(self):
        m, rights = load(), mock.Mock()
        rights.voice_warnings.return_value = ["free plan"]
        with mock.patch.dict(sys.modules, prod_rights=rights):
            self.assertEqual(m.voice_checks("show/social/v001"), ["free plan"])
        job = rights.voice_warnings.call_args.args[0]
        self.assertEqual(job, pathlib.Path(m.RENDERS, "show/social/v001"))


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

    def run_post(self, *argv, caption="hello there"):
        """(what it printed, what it would have sent); any way out to the network fails the test.
        self.posts: the queued posts; self.err: the refusals; self.exit: the exit code, if any."""
        m = load()
        self.posts, self.err, self.exit = [], io.StringIO(), None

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
            m.voice_checks = lambda job: []
            m.in_r2 = lambda paths: dict.fromkeys(paths, True)  # only lists a bucket
            m.lock = contextlib.nullcontext
            m.write_post = lambda p: (
                self.posts.append(p),
                sent.append(("queued", p["at"])),
            )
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
            stack.enter_context(contextlib.redirect_stderr(self.err))
            m.sys.argv, before = (
                ["prod-post", self.JOB, "--caption", caption, *argv],
                m.sys.argv,
            )
            try:
                m.main()
            except SystemExit as e:
                self.exit = e.code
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


class UtmRulesTest(unittest.TestCase):
    """Which links get utm_ values, and what they carry (the rules of tag_links)."""

    def setUp(self):
        self.m = load()
        self.domains = self.m.UTM_DOMAINS

    def tag(
        self, text, platform="instagram", campaign="launch_social_202612", content=""
    ):
        return self.m.tag_links(text, platform, campaign, content, self.domains)

    def test_an_address_that_may_go_on_or_has_an_encoded_utm_key_is_not_changed_wrongly(
        self,
    ):
        for link in (
            "https://bookchaowalit.com/x?coupon=VIP!",
            "https://bookchaowalit.com/x?coupon=VIP:",
            "https://bookchaowalit.com/x<br>",
        ):
            self.assertEqual(
                self.m.tag_links(link, "tiktok", "c", "", self.domains), (link, 0)
            )
        for link in (
            "https://bookchaowalit.com/shop/item(blue)",
            "https://bookchaowalit.com/shop/owner's-guide",
            "https://bookchaowalit.com/x?color[]=blue",
            "https://bookchaowalit.com/ร้านค้า",
        ):
            got = self.m.tag_links(link, "tiktok", "c", "", self.domains)[0]
            self.assertTrue(
                got.startswith(link) and got.endswith("utm_campaign=c"), got
            )
        got = self.m.tag_links(
            "https://bookchaowalit.com/?utm%5Fsource=mail",
            "tiktok",
            "c",
            "",
            self.domains,
        )[0]
        self.assertNotIn("utm_source=tiktok", got)
        self.assertIn("utm_campaign=c", got)

    def test_our_hosts_and_their_subdomains_get_the_values(self):
        for link in (
            "https://bookchaowalit.com/a",
            "http://bookchaowalit.com/a",
            "https://www.bookchaowalit.com/a",
            "https://shop.bookchaowalit.com/a",
            "https://BOOKCHAOWALIT.com:443/a",
        ):
            with self.subTest(link=link):
                text, n = self.tag(link)
                self.assertEqual(n, 1)
                self.assertEqual(
                    text,
                    link
                    + "?utm_source=instagram&utm_medium=social&utm_campaign=launch_social_202612",
                )

    def test_other_links_are_never_touched(self):
        for link in (
            "https://evilbookchaowalit.com/a",
            "https://bookchaowalit.com.evil.com/a",
            "https://notbookchaowalit.com/a",
            "https://bookchaowalit.com@evil.com/a",
            "https://example.com/bookchaowalit.com",
            "https://example.org/a",
        ):
            with self.subTest(link=link):
                self.assertEqual(self.tag(link), (link, 0))

    def test_a_setting_adds_other_domains(self):
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "utm-domains.txt").write_text(
                "# our other shop\nShop.Example.net  # note\n\n", encoding="utf-8"
            )
            self.m.CONF = tmp
            domains = self.m.utm_domains()
        self.assertIn("shop.example.net", domains)
        self.assertIn("bookchaowalit.com", domains)
        self.assertEqual(
            self.m.tag_links("https://shop.example.net/x", "tiktok", "c", "", domains)[
                1
            ],
            1,
        )
        self.assertEqual(
            self.m.tag_links("https://a.example.org/x", "tiktok", "c", "", domains)[1],
            0,
        )

    def test_a_bad_domain_in_the_setting_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "utm-domains.txt").write_text(
                "not a domain!\n", encoding="utf-8"
            )
            self.m.CONF = tmp
            with self.assertRaises(self.m.Fail):
                self.m.utm_domains()

    def test_query_values_and_fragment_are_kept_and_an_existing_utm_value_wins(self):
        text, n = self.tag(
            "https://bookchaowalit.com/a?x=1&utm_source=mine#top", "facebook", "c"
        )
        self.assertEqual(n, 1)
        self.assertEqual(
            text,
            "https://bookchaowalit.com/a?x=1&utm_source=mine&utm_medium=social&utm_campaign=c#top",
        )

    def test_adding_twice_changes_nothing(self):
        once, _ = self.tag("ดู https://bookchaowalit.com/a?x=1#f", content="reel1")
        self.assertEqual(self.tag(once, content="reel1"), (once, 0))

    def test_punctuation_brackets_and_thai_next_to_a_link_are_kept(self):
        cases = {
            "(https://bookchaowalit.com/a).": "(https://bookchaowalit.com/a?{q}).",
            "“https://bookchaowalit.com/a”": "“https://bookchaowalit.com/a?{q}”",
            "ดู https://bookchaowalit.com/a, นะ": "ดู https://bookchaowalit.com/a?{q}, นะ",
            "ลิงก์:https://bookchaowalit.com/a!": "ลิงก์:https://bookchaowalit.com/a?{q}!",
        }
        q = "utm_source=instagram&utm_medium=social&utm_campaign=launch_social_202612"
        for before, after in cases.items():
            with self.subTest(text=before):
                self.assertEqual(self.tag(before)[0], after.format(q=q))

    def test_a_bracket_that_closes_the_one_before_ends_a_link_with_a_query(self):
        base = "https://bookchaowalit.com/shop?ref=launch"
        self.assertEqual(
            self.tag(f"Shop ({base})."),
            (
                f"Shop ({base}&utm_source=instagram&utm_medium=social&utm_campaign=launch_social_202612).",
                1,
            ),
        )
        for text in (
            f"Shop {base})",
            f"Shop ({base}!)",
            f"Shop ({base}))",
        ):  # not sure where it ends
            self.assertEqual(self.tag(text), (text, 0))

    def test_a_link_with_thai_running_on_from_it_is_left_alone(self):
        text = "https://bookchaowalit.com/aนะครับ"  # where the link ends is not known
        self.assertEqual(self.tag(text), (text, 0))

    def test_hashtags_keep_their_count(self):
        text = "ลองดู https://bookchaowalit.com/a #โปรโมชัน #ดี"
        tagged, _ = self.tag(text)
        self.assertEqual(
            len(self.m.hashtag_spans(tagged)), len(self.m.hashtag_spans(text))
        )
        self.assertEqual(len(self.m.hashtag_spans(tagged)), 2)

    def test_campaign_default_is_job_name_and_publish_month(self):
        when = dt.datetime(2026, 12, 15, 3, 0, tzinfo=dt.UTC)
        self.assertEqual(
            self.m.utm_campaign("launch/social/v002", when), "launch_social_202612"
        )
        self.assertEqual(
            self.m.utm_campaign("2026-12-31/name", when), "2026-12-31_name_202612"
        )
        # 23:30 UTC on 31 December is 1 January in Bangkok
        late = dt.datetime(2026, 12, 31, 23, 30, tzinfo=dt.UTC)
        self.assertTrue(self.m.utm_campaign("launch/social", late).endswith("_202701"))
        long = self.m.utm_campaign("a" * 120 + "/social/v001", when)
        self.assertLessEqual(len(long), 100)
        self.assertTrue(long.endswith("_202612"))

    def test_utm_words_are_lower_case_and_short(self):
        self.assertEqual(
            self.m.utm_word(" Spring-Sale_1 ", "--campaign"), "spring-sale_1"
        )
        for bad in ("", "a b", "ไทย", "a.b", "a" * 101, "a/b", "a&b"):
            with self.subTest(value=bad), self.assertRaises(self.m.Fail):
                self.m.utm_word(bad, "--campaign")


class UtmPlanTest(unittest.TestCase):
    """What the plan shows is what the sender gets, through the same prod-post run."""

    def setUp(self):
        self.h = NothingWithoutYesTest("test_yes_is_what_sends")

    def test_each_platform_gets_its_own_source_and_the_plan_shows_it(self):
        caption = (
            "ดูโปรที่ https://bookchaowalit.com/shop?x=1#top และ https://other.example/a"
        )
        printed, sent = self.h.run_post("--now", "--yes", caption=caption)
        self.assertEqual([kind for kind, _ in sent], ["queued", "sent"])
        targets = self.h.posts[0]["targets"]
        self.assertEqual(
            sorted(t["platform"] for t in targets),
            ["facebook", "instagram", "tiktok", "youtube"],
        )
        for t in targets:
            with self.subTest(platform=t["platform"]):
                self.assertRegex(
                    t["caption"],
                    rf"\?x=1&utm_source={t['platform']}&utm_medium=social"
                    r"&utm_campaign=\w+#top",
                )
                self.assertIn("https://other.example/a", t["caption"])
                for line in t["caption"].split("\n"):
                    self.assertIn(f"  | {line}", printed)
        self.assertIn(
            "utm (links of our sites): utm_medium=social, utm_campaign=", printed
        )

    def test_no_utm_leaves_the_text_alone(self):
        printed, _ = self.h.run_post("--now", "--no-utm")
        self.assertIsNone(self.h.exit)
        self.assertIn("hello there", printed)
        self.assertNotIn("utm", printed)
        self.assertEqual(self.h.posts, [])

    def test_the_length_is_checked_after_the_link_grows(self):
        base = "https://bookchaowalit.com/a "
        caption = base + "ก" * (
            2200 - len(base)
        )  # exactly Instagram's limit before utm
        title = [
            "--title",
            "a short title",
        ]  # YouTube takes the first line as its title otherwise
        self.h.run_post("--now", "--no-utm", *title, caption=caption)
        self.assertIsNone(self.h.exit)  # the text as written fits
        self.h.run_post(
            "--now", *title, caption=caption
        )  # with utm the link is longer than the limit
        self.assertEqual(self.h.exit, 1)
        self.assertIn("Instagram: caption is", self.h.err.getvalue())

    def test_campaign_and_content_are_used_and_checked(self):
        self.h.run_post("--now", "--yes", "--campaign", "Spring-Sale_2026", "--utm-content", "reel1",
                        caption="https://bookchaowalit.com/a")  # fmt: skip
        self.assertIn("utm_campaign=spring-sale_2026&utm_content=reel1",
                      self.h.posts[0]["targets"][0]["caption"])  # fmt: skip
        self.h.run_post(
            "--now", "--campaign", "Bad Name", caption="https://bookchaowalit.com/a"
        )
        self.assertEqual(self.h.exit, 1)
        self.assertIn("--campaign", self.h.err.getvalue())

    def test_no_utm_with_a_campaign_is_refused(self):
        self.h.run_post("--now", "--no-utm", "--campaign", "x")
        self.assertEqual(self.h.exit, 2)  # die() exits 2
        self.assertIn("--no-utm", self.h.err.getvalue())


class QueuedBeforeUtmTest(unittest.TestCase):
    """A post queued before this change has no caption per platform: it sends as it was."""

    def test_the_post_caption_is_sent_when_the_target_has_none(self):
        g = FakeGraph()
        m = load()
        m.graph = g
        m.load = lambda name: {"ig_id": "IG", "page_id": "PAGE", "page_token": "T"}
        m.r2_link = lambda path: "https://r2/a.jpg"
        t = {"platform": "facebook", "fmt": "4x5", "path": "/j/a_4x5.jpg", "video": False,
             "state": "queued"}  # fmt: skip
        m.send_facebook(t, {"caption": "เก่า https://bookchaowalit.com/a"})
        self.assertTrue(
            any("เก่า https://bookchaowalit.com/a" in str(c[2]) for c in g.calls)
        )
        self.assertNotIn("utm_", str(g.calls))


class ChannelTest(unittest.TestCase):
    """A series has accounts of its own: nothing of it may reach another channel's."""

    def setUp(self):
        self.m = m = load()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        m.CONF, m.POSTS = f"{tmp.name}/social", f"{tmp.name}/posts"
        m.notify = m.audit = lambda *a, **k: None
        self.conf = pathlib.Path(m.CONF)
        m.save(
            "tiktok-token.json", {"id": "book", "name": "@book", "access_token": "B"}
        )
        m.save(
            "meta-token.json",
            {"page_id": "P", "page_name": "Book", "page_token": "B", "ig_id": "I"},
        )
        self.before = {p.name: p.read_bytes() for p in self.conf.glob("*-token.json")}

    def sign_in(self, channel, who):
        with self.m.using_channel(channel):
            self.m.save_sign_in(
                "tiktok-token.json", {"id": who, "name": f"@{who}", "access_token": who}
            )

    def quiet(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with mock.patch.object(sys, "argv", ["prod-post", *argv]), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):  # fmt: skip
            try:
                self.m.main()
            except SystemExit as e:
                code = e.code
        return code, out.getvalue() + err.getvalue()

    def test_a_channel_has_files_of_its_own_and_main_keeps_its(self):
        self.sign_in("ghost", "g")
        saved = self.conf / "channels/ghost/tiktok-token.json"
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        for folder in (saved.parent, saved.parent.parent):
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual(
            {p.name: p.read_bytes() for p in self.conf.glob("*-token.json")},
            self.before,
        )
        self.assertEqual(self.m.account("tiktok"), "book")
        with self.m.using_channel("ghost"):
            self.assertEqual(self.m.account("tiktok"), "g")
            self.assertEqual(
                self.m.conf_path("tiktok.env"), str(self.conf / "tiktok.env")
            )  # the app is shared
        self.assertEqual(self.m.account("tiktok"), "book")

    def test_a_channel_never_borrows_an_account(self):
        self.sign_in("ghost", "g")
        with self.m.using_channel("ghost"):
            for p in ("instagram", "facebook", "youtube"):
                name, why = self.m.connected(p)
                self.assertIsNone(name)
                self.assertIn("--channel ghost", why)
            with self.assertRaisesRegex(self.m.Fail, "not connected"):
                self.m.send_facebook({}, {})

    def test_an_account_of_one_channel_is_refused_for_another(self):
        with self.assertRaisesRegex(self.m.Fail, "already the account of channel main"):
            self.sign_in("ghost", "book")
        self.assertFalse((self.conf / "channels/ghost/tiktok-token.json").exists())
        for got in ({"page_id": "P"}, {"page_id": "Q", "ig_id": "I"}):
            with self.m.using_channel("ghost"), self.assertRaises(self.m.Fail):
                self.m.save_sign_in("meta-token.json", {"page_name": "x", **got})
        self.sign_in(
            "main", "book"
        )  # the same account again in its own channel is fine
        self.sign_in("ghost", "g")
        with self.assertRaises(self.m.Fail):  # nor the other way round
            self.sign_in("main", "g")
        with (
            self.m.using_channel("old"),
            self.assertRaises(self.m.Fail),
        ):  # an old sign-in has no id
            self.m.save_sign_in("tiktok-token.json", {"name": "@book"})

    def test_a_tied_project_goes_only_to_its_channel(self):
        m = self.m
        m.tie("ghost", ["Rule_One*", "miss-one-day"])
        for job in (
            "rule-one-v5/social/v001",
            "miss-one-day/social/v002",
            "2027-01-02/rule-one-x",
        ):
            self.assertEqual(m.pick_channel(None, job), "ghost")
            self.assertEqual(m.pick_channel("ghost", job), "ghost")
            with self.assertRaisesRegex(m.Fail, "belongs to channel ghost"):
                m.pick_channel("main", job)
        for job in (
            "rule_one/social/v001",
            "rule_one_v5/social/v001",
            "miss_one_day/social/v001",
        ):
            self.assertEqual(
                m.pick_channel(None, job), "ghost"
            )  # _ and - are the same project
        self.assertEqual(
            m.pick_channel(None, "2027-01-02"), "main"
        )  # no job: refused later, in words
        self.assertEqual(m.pick_channel(None, "miss-one-day-2/social/v001"), "main")
        m.tie("other", ["rule-one-v9"])
        self.assertEqual(
            m.pick_channel(None, "rule-one-v9/social/v001"), "other"
        )  # the longer name
        m.tie("other", ["rule-one"])
        self.assertEqual(
            m.pick_channel(None, "rule-one/social/v001"), "other"
        )  # its own name first
        m.tie("main", ["miss-one-day"])
        self.assertEqual(m.pick_channel(None, "miss-one-day/social/v002"), "main")
        with self.assertRaises(m.Fail):
            m.pick_channel(
                "gohst", "shop/social/v001"
            )  # a slip of the pen makes no channel
        for bad in ("*", "a*b", "a/b", ""):
            with self.assertRaises(m.Fail):
                m.tie("ghost", [bad])
        for bad in ("../x", "A", "", "-a", "a\n"):
            with self.assertRaises(m.Fail):
                m.tie(bad, ["x"])

    def test_ties_that_cannot_be_read_stop_the_post(self):
        for text in ("{", "[]", '{"a": 1}', '{"a": "../x"}', '{"rule_one": "ghost"}'):
            (self.conf / "channels.json").write_text(text)
            code, said = self.quiet("rule-one/social/v001", "--caption", "x")
            self.assertEqual(code, 1, text)
            self.assertIn("channels.json", said)

    def test_the_post_keeps_its_channel_and_is_sent_with_its_sign_in(self):
        m = self.m
        self.sign_in("ghost", "g")
        sent = []
        m.SEND = {
            "tiktok": lambda t, p: sent.append(
                m.load("tiktok-token.json")["access_token"]
            )
        }

        def post(**more):
            p = {"id": "0102030405ab", "at": m.now().isoformat(), "job": "a/social/v001", "caption": "",
                 "targets": [{"platform": "tiktok", "state": "queued", "path": "/x", "account": "g"}]}  # fmt: skip
            p.update(more)
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                m.send_post(p, alert=True)
            return p["targets"][0]

        self.assertEqual(post(channel="ghost")["state"], "published")
        self.assertEqual(sent, ["g"])
        self.assertEqual(m.CHANNEL.get(), "main")
        self.assertEqual(
            post()["state"], "failed"
        )  # main has another account than it was queued for
        bare = [{"platform": "tiktok", "state": "queued", "path": "/x"}]
        self.assertEqual(post(channel="ghost", targets=bare)["state"], "failed")
        self.assertEqual(post(channel="../x")["state"], "failed")
        self.assertEqual(sent, ["g"])
        old = [
            {"platform": "tiktok", "state": "queued", "path": "/x", "account": "book"}
        ]
        self.assertEqual(
            post(targets=old)["state"], "published"
        )  # queued before there were channels
        self.assertEqual(sent, ["g", "B"])

    def test_a_waiting_post_stays_in_when_its_project_moves(self):
        m = self.m
        m.SEND = {"tiktok": lambda t, p: self.fail("it went out")}
        for n, more in enumerate(
            ({}, {"channel": "main"})
        ):  # queued before and after there were channels
            p = {"id": f"010203040{n}ab", "at": m.now().isoformat(), "job": "rule_one/social/v001", "caption": "",
                 "targets": [{"platform": "tiktok", "state": "queued", "path": "/x", "account": "book"}], **more}  # fmt: skip
            m.write_post(p)
        said = self.quiet("channel", "ghost", "rule-one")[1]
        self.assertEqual(said.count("will not go out"), 2)
        self.quiet("--tick")
        for p in m.all_posts():
            self.assertEqual(p["targets"][0]["state"], "failed")
            self.assertIn("belongs to channel ghost", p["targets"][0]["error"])

    def test_the_plan_and_the_queue_name_the_channel(self):
        m = self.m
        self.sign_in("ghost", "g")
        m.tie("ghost", ["rule-one*"])
        m.RENDERS = str(self.conf.parent / "renders")
        folder = pathlib.Path(m.RENDERS, "rule-one-v5/social/v001")
        folder.mkdir(parents=True)
        (folder / "clip_9x16.mp4").write_bytes(b"x")
        m.duration, m.qc_checks, m.voice_checks = (
            lambda p: 70,
            lambda p: ([], []),
            lambda j: [],
        )
        at = (
            (m.now() + dt.timedelta(days=2))
            .astimezone(m.BKK)
            .strftime("%Y-%m-%d %H:%M")
        )
        argv = ("rule-one-v5/social/v001", "--caption", "x", "--at", at)
        code, said = self.quiet(*argv)
        self.assertEqual(code, 0, said)
        self.assertIn("\nchannel: ghost\n", said)
        self.assertIn("@g", said)
        self.assertNotIn("@book", said)
        self.assertEqual(m.all_posts(), [])
        self.assertEqual(self.quiet(*argv, "--channel", "main", "--yes")[0], 1)
        self.assertEqual(m.all_posts(), [])
        self.assertEqual(self.quiet(*argv, "--yes")[0], 0)
        (p,) = m.all_posts()
        self.assertEqual(
            (p["channel"], [t["account"] for t in p["targets"]]), ("ghost", ["g"])
        )
        self.assertIn("[ghost]", self.quiet("list")[1])
        listed = self.quiet("channels")[1]
        self.assertIn("channel ghost", listed)
        self.assertIn("rule-one*", listed)

    def test_counts_are_read_with_the_sign_in_of_each_channel(self):
        m = self.m
        self.sign_in("ghost", "g")
        asked = []

        def read(targets, why):
            asked.append((m.account("tiktok"), [t["remote_id"] for t in targets]))
            why.add("slow")

        m.STATS = {"tiktok": read}

        def post(rid, **more):
            return {
                "id": rid,
                **more,
                "targets": [
                    {"platform": "tiktok", "state": "published", "remote_id": rid}
                ],
            }

        why = m.fetch_stats(
            [post("1"), post("2", channel="ghost"), post("3", channel="main")]
        )
        self.assertEqual(sorted(asked), [("book", ["1", "3"]), ("g", ["2"])])
        self.assertEqual(why, {"slow", "ghost: slow"})


if __name__ == "__main__":
    unittest.main()
