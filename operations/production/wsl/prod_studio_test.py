"""Tests for prod-studio: only the key opens the page and forms need its token; a post is
sent only from its confirm page, once; a boost is made off, stays under the cap, and
starts only from its confirm page with the budget Meta itself reports; sales are read
from and written to the ledger; pasted ad numbers are checked. No network, made-up
figures. Standard library only.

  python3 operations/production/wsl/prod_studio_test.py
"""

import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
KEY = "ab" * 16


def load(home):
    os.environ.update(
        HOME=home,
        PROD_ROOT=f"{home}/art",
        PROD_POST_BIN=str(HERE / "prod-post"),
        PROD_MCP_BIN=str(HERE / "prod-mcp"),
        PROD_PRESENCE_DIR=str(HERE),
    )
    loader = importlib.machinery.SourceFileLoader(
        "prod_studio", str(HERE / "prod-studio")
    )
    mod = importlib.util.module_from_spec(
        importlib.util.spec_from_loader("prod_studio", loader)
    )
    loader.exec_module(mod)
    return mod


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        self.addCleanup(self.tmp.cleanup)
        os.environ["SOLO_BUSINESS_CATALOG_ROOT"] = str(
            pathlib.Path(self.tmp.name, "no-catalog")
        )  # the machine's own works stay out
        self.m = load(self.tmp.name)
        self.m.S = self.m.State(KEY)
        self.graph, self.budget, self.fail_on = [], None, None
        self.adsets, self.camp = ["102"], {}
        self.m.pp.graph = self.fake_graph
        self.rows = [
            {
                "id": 1,
                "source_type": "service",
                "source_name": "Fastwork: logo",
                "amount": 1000.0,
                "currency": "THB",
                "revenue_date": str(self.m.today()),
                "received": 1,
            },
            {
                "id": 2,
                "source_type": "other",
                "source_name": "abroad",
                "amount": 7.0,
                "currency": "USD",
                "revenue_date": str(self.m.today()),
                "received": 1,
            },
        ]
        self.wrote = []
        self.m.ledger = self.fake_ledger
        self.srv = self.m.Server(("127.0.0.1", 0), self.m.Handler)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.opener = urllib.request.build_opener(NoRedirect)

    def fake_graph(self, method, path, token, form=None, host=None):
        if method == "GET" and "adsets" in path:
            return {
                "account_id": "1",
                "adsets": {"data": [{"id": x} for x in self.adsets]},
                **self.camp,
            }
        if method == "GET":
            return {"lifetime_budget": str(self.budget), "daily_budget": "0"}
        self.graph.append((path, form))
        if self.fail_on and path.endswith(self.fail_on):
            raise self.m.Fail("no")
        return {"id": str(100 + len(self.graph))}

    def fake_ledger(self, method, path, body=None):
        if method == "POST":
            self.wrote.append(body)
            return {"outcome": "created", "revenue": {"id": 9}}
        return {"items": [dict(r) for r in self.rows]}

    def req(self, path, data=None, cookie=True, headers=()):
        r = urllib.request.Request(
            f"http://127.0.0.1:{self.srv.server_address[1]}{path}",
            data=urllib.parse.urlencode(data, doseq=True).encode() if data else None,
            headers={"Host": "studio.localhost:8768", **dict(headers)},
        )
        if cookie:
            r.add_header("Cookie", f"prodstudio={self.m.S.session}")
        try:
            with self.opener.open(r, timeout=10) as resp:
                return resp.status, resp.read().decode("utf-8", "replace"), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), e.headers

    def form(self, path, **f):
        return self.req(path, {"t": self.m.S.form, **f})

    def connect_ads(self, currency="THB"):
        self.m.pp.save(
            "meta-token.json", {"page_id": "55", "page_name": "Shop", "page_token": "x"}
        )
        self.m.pp.save(
            "meta-ads.json",
            {
                "token": "x",
                "expires_at": time.time() + 9e6,
                "account": "act_1",
                "name": "Ads",
                "currency": currency,
            },
        )


class Access(Base):
    def test_key_host_and_form_token(self):
        self.assertEqual(self.req("/", cookie=False)[0], 403)
        self.assertEqual(self.req("/?k=" + "cd" * 16, cookie=False)[0], 403)
        self.assertEqual(self.req("/", headers={"Host": "evil.example"})[0], 403)
        for host in (
            "localhost:8768",
            "127.0.0.1:8768",
        ):  # their cookies reach other local servers
            self.assertEqual(self.req("/", headers={"Host": host})[0], 403)
            self.assertEqual(
                self.req(f"/?k={KEY}", cookie=False, headers={"Host": host})[0], 403
            )
        code, _, h = self.req(f"/?k={KEY}", cookie=False)
        self.assertEqual(code, 303)
        self.assertIn("HttpOnly", h["Set-Cookie"])
        self.assertNotIn(KEY, h["Set-Cookie"])
        self.assertEqual(
            self.req(f"/?k={KEY}", cookie=False)[0], 403
        )  # the key works once
        self.assertEqual(self.req("/?k=", cookie=False)[0], 403)
        code, _, h = self.req(
            "/callback/ads?state=a&code=b",
            cookie=False,
            headers={"Host": "localhost:8768"},
        )
        self.assertEqual(
            (code, h["Location"]),
            (303, "http://studio.localhost:8768/callback/ads?state=a&code=b"),
        )
        self.assertEqual(self.req("/ads/advertiser", {"t": "wrong", "id": "1"})[0], 403)
        self.assertEqual(self.m.note_get("advertiser"), "")

    def test_every_page_opens_empty_and_escapes(self):
        for p in (
            "/",
            "/posts",
            "/posts/new",
            "/ads",
            "/sales",
            "/?days=90",
            "/?days=x",
        ):
            self.assertEqual(self.req(p)[0], 200, p)
        self.rows[0]["source_name"] = "<script>x</script>"
        self.assertNotIn("<script>", self.req("/sales")[1])

    def test_profiles_page_says_what_is_missing_and_escapes(self):
        self.assertIn("ยังไม่มีแบรนด์", self.req("/presence")[1])
        self.assertIn("ยังไม่มีโปรไฟล์", self.req("/presence?v=profiles")[1])
        import prod_presence as pr
        import prod_presence_map as whole

        old = pr.hub.STATE
        self.addCleanup(setattr, pr.hub, "STATE", old)
        pr.hub.STATE = pathlib.Path(self.tmp.name, "presence-state")
        pr.change_brand("acme", ["title=<b>Acme</b>"])
        pr.add_profile("acme-in", ["platform=linkedin", "brand=acme"])
        pr.mark("acme-in", ["banner=missing", "bio=have", "note=<script>x</script>"])
        whole.own("acme-in", ["status=claimed", "evidence=<script>y</script>"])
        whole.change(
            "test",
            lambda d: d["opportunities"].update(
                {
                    "hunt": {
                        "state": "new",
                        "title": "<script>h</script>",
                        "url": "https://hunt.test/",
                    }
                }
            ),
        )
        self.assertIn("ยังอ่านทะเบียน", self.req("/presence?v=updates")[1])
        import prod_updates as pu

        kb = pathlib.Path(self.tmp.name, "kb")
        for name, text in (
            (
                pu.REGISTRY,
                "| Platform / service | Group | Record |\n|---|---|---|\n| <script>P</script> | x | UNKNOWN |\n",
            ),
            (
                pu.SOURCES,
                "| No. | a |\n|---|---|\n| 1 | Q | fees | searched, none | - | - | - |\n",
            ),
        ):
            (kb / name).parent.mkdir(parents=True, exist_ok=True)
            (kb / name).write_text(text)
        pu.KNOWLEDGE = kb
        pu.hub.save_projects(
            {
                "notices": [
                    {
                        "at": "2027-01-01",
                        "platform": "Q",
                        "kind": "fees",
                        "text": "<script>n</script>",
                        "url": "https://q.test/",
                        "told": True,
                    }
                ]
            },
            pu.path(),
        )
        for p, words in (
            ("/presence", "ความครบของโปรไฟล์"),
            ("/presence?v=updates", "https://q.test/"),
            ("/presence?p=nobody", "ความครบของโปรไฟล์"),
            ("/presence?brand=nobody", "ความครบของโปรไฟล์"),
            ("/presence?p=acme-in", "ภาพปก"),
            ("/presence?v=profiles", "ภาพปก"),
            ("/presence?v=work", "ภาพปก"),
            ("/presence?v=opps", "https://hunt.test/"),
            ("/presence?brand=acme", "ภาพปก"),
        ):
            code, text = self.req(p)[:2]
            self.assertEqual(code, 200, p)
            self.assertIn(words, text, p)
            self.assertNotIn("<script>", text, p)
            self.assertNotIn("<b>Acme", text, p)
        self.assertIn("SIZE=1584x396", self.req("/presence?p=acme-in")[1])
        self.assertIn("ยังไม่มีทะเบียนผลงาน", self.req("/presence?v=works")[1])
        self.assertIn("ยังไม่มีทะเบียนผลงาน", self.req("/presence?v=fields")[1])
        root = pathlib.Path(self.tmp.name, "catalog")
        (root / "data").mkdir(parents=True)
        evil = "<script>z</script>"
        (root / "data" / "ip-register.json").write_text(
            json.dumps(
                {
                    "disciplines": [
                        {"id": "music", "th": "ดนตรี", "en": "M", "platforms": [evil]}
                    ],
                    "collections": [{"id": "night", "title": evil, "th": evil}],
                    "works": [
                        {
                            "id": "a",
                            "title": f"Song {evil}",
                            "made_by": "human",
                            "disciplines": ["music"],
                            "collection": "night",
                            "credits": {"line_th": f"Ann · ทำเอง {evil}"},
                            "publications": [
                                {"profile": "p", "url": "https://a.test/"},
                                {"profile": "p", "url": "javascript:alert(1)"},
                            ],
                        },
                        {
                            "id": "b",
                            "title": "Other",
                            "made_by": "ai-generated",
                            "disciplines": [],
                        },
                    ],
                }
            )
        )
        os.environ["SOLO_BUSINESS_CATALOG_ROOT"] = str(root)
        whole.change(
            "test", lambda d: d["profiles"]["acme-in"].update(disciplines=["music"])
        )
        for p, words, absent in (
            ("/presence?v=fields", "ดนตรี", "ยอดคนดู"),
            ("/presence?v=works", "Other", "javascript:alert(1)'"),
            ("/presence?v=works&discipline=music", "https://a.test/", "Other"),
            ("/presence?v=works&made=ai-generated", "Other", "Song"),
            ("/presence?v=works&discipline=nope", "ไม่มีผลงานตามที่เลือก", "Song"),
            ("/presence?v=profiles&discipline=music", "p=acme-in", evil),
            ("/presence?v=profiles&purpose=personal", "ไม่มีโปรไฟล์ตามที่เลือก", "p=acme-in"),
            ("/presence?v=profiles&purpose=none", "p=acme-in", evil),
        ):
            code, text = self.req(p)[:2]
            self.assertEqual(code, 200, p)
            self.assertIn(words, text, p)
            self.assertNotIn(absent, text, p)
            self.assertNotIn("<script>", text, p)
        whole.set_purpose("acme-in", "personal")
        text = self.req("/presence?p=acme-in")[1]
        self.assertIn("ไม่ตรวจกับบัญชีประเภทนี้", text)
        self.assertNotIn("<b>ขาด</b>", text)

    def test_file_stays_in_the_jobs(self):
        d = pathlib.Path(self.tmp.name, "art/renders/shop/social/v001")
        d.mkdir(parents=True)
        (d / "a_4x5.jpg").write_bytes(b"0123456789")
        ok = "/file?job=shop/social/v001&f="
        self.assertEqual(self.req(ok + "a_4x5.jpg")[1], "0123456789")
        code, body, h = self.req(ok + "a_4x5.jpg", headers={"Range": "bytes=2-4"})
        self.assertEqual((code, body, h["Content-Range"]), (206, "234", "bytes 2-4/10"))
        self.assertEqual(self.req(ok + "../../../../x_4x5.jpg")[0], 404)
        self.assertEqual(self.req("/file?job=../../etc&f=a_4x5.jpg")[0], 404)


class Posts(Base):
    def setUp(self):
        super().setUp()
        self.ran = []

        def run(cmd, stdin=None):
            self.ran.append((cmd[1:], stdin))
            return 0, "plan <b>"

        self.m.mcp.run = run
        self.m.mcp.resolve = lambda job: self.fail("the picked job is exact")

    def plan(self, **f):
        return self.form(
            "/posts/plan",
            job="shop/social/v001",
            to=["instagram", "tiktok"],
            caption="สวัสดี",
            when="at",
            at="2027-01-05T19:00",
            **f,
        )

    def test_nothing_goes_out_before_the_confirm_page_and_only_once(self):
        code, body, _ = self.plan()
        self.assertEqual(code, 200)
        self.assertIn("plan &lt;b&gt;", body)
        self.assertNotIn("--yes", self.ran[0][0])
        pid = re.search(r"name='plan' value='(\w+)'", body)[1]
        self.form("/posts/send", plan=pid)
        argv, caption = self.ran[1]
        self.assertEqual(argv[-1], "--yes")
        self.assertIn("instagram,tiktok", argv)
        self.assertIn("2027-01-05 19:00", argv)
        self.assertEqual(caption, "สวัสดี")
        self.form("/posts/send", plan=pid)
        self.assertEqual(len(self.ran), 2)
        self.assertIn("ใช้ไปแล้ว", self.req("/posts")[1])

    def test_another_account_after_the_confirm_page_stops_it(self):
        self.m.pp.save(
            "meta-token.json", {"page_id": "55", "ig_id": "1", "ig_username": "a"}
        )
        _, body, _ = self.plan()
        self.assertIn("@a", body)
        self.m.pp.save(
            "meta-token.json", {"page_id": "66", "ig_id": "2", "ig_username": "b"}
        )
        self.form("/posts/send", plan=re.search(r"name='plan' value='(\w+)'", body)[1])
        self.assertEqual(len(self.ran), 1)

    def test_a_queued_post_stays_with_its_account(self):
        pp, sent = self.m.pp, []
        pp.SEND = {"facebook": lambda t, p: sent.append(t["account"])}
        pp.write_post, pp.audit = lambda p: None, lambda *a, **k: None
        pp.save("meta-token.json", {"page_id": "66"})
        states = []
        for was in ("55", "66", None):  # None: queued before accounts were kept
            t = {
                "platform": "facebook",
                "state": "queued",
                "path": "a.jpg",
                "account": was,
            }
            pp.send_post({"id": "1", "job": "j", "targets": [t]}, alert=False)
            states.append(t["state"])
        self.assertEqual(states, ["failed", "published", "published"])
        self.assertEqual(sent, ["66", None])

    def test_the_same_name_is_not_the_same_account(self):
        pp, sent = self.m.pp, []
        pp.SEND = {"tiktok": lambda t, p: sent.append(t["account"])}
        pp.write_post, pp.audit = lambda p: None, lambda *a, **k: None
        pp.save("tiktok-token.json", {"id": "o1", "name": "@me"})
        for was in ("@me", "o1", "@other", "o2"):
            t = {
                "platform": "tiktok",
                "state": "queued",
                "path": "a.mp4",
                "account": was,
            }
            pp.send_post({"id": "1", "job": "j", "targets": [t]}, alert=False)
        self.assertEqual(sent, ["o1"])

    def test_jobs_with_any_name_are_offered(self):
        root = pathlib.Path(self.tmp.name, "art/renders")
        for d, name in (
            ("shop/launch/v001", "a_4x5.jpg"),
            ("2026-12-01/promo", "b_9x16.mp4"),
            ("shop/scene/v001", "frame.png"),
        ):
            (root / d).mkdir(parents=True)
            (root / d / name).write_bytes(b"x")
        self.assertEqual(
            {j for j, _ in self.m.social_jobs()},
            {"shop/launch/v001", "2026-12-01/promo"},
        )

    def test_now_goes_through_the_timer(self):
        _, body, _ = self.form(
            "/posts/plan", job="shop/social/v001", to="tiktok", when="now"
        )
        self.assertNotIn("--at", self.ran[0][0])
        self.form("/posts/send", plan=re.search(r"name='plan' value='(\w+)'", body)[1])
        self.assertIn("--at", self.ran[1][0])
        self.assertNotIn("--now", self.ran[1][0])

    def test_no_platform_is_refused(self):
        self.form("/posts/plan", job="shop/social/v001", when="now")
        self.assertEqual(self.ran, [])


class Ads(Base):
    def make(self, **f):
        return self.form(
            "/ads/plan",
            **{
                "post": "55_77",
                "budget": "300",
                "days": "3",
                "age_min": "20",
                "age_max": "55",
                **f,
            },
        )

    def test_boost_is_made_off_with_the_whole_budget(self):
        self.connect_ads()
        self.make()
        paths = [p for p, _ in self.graph]
        self.assertEqual(
            paths, ["act_1/campaigns", "act_1/adsets", "act_1/adcreatives", "act_1/ads"]
        )
        self.assertEqual(self.graph[0][1]["status"], "PAUSED")
        adset = self.graph[1][1]
        self.assertEqual(adset["lifetime_budget"], "30000")  # satang
        self.assertNotIn("daily_budget", adset)
        self.assertEqual(
            json.loads(adset["targeting"])["geo_locations"], {"countries": ["TH"]}
        )

    def test_limits(self):
        self.connect_ads()
        for bad in (
            {"budget": str(self.m.ADS_MAX + 1)},
            {"budget": "0"},
            {"budget": "-5"},
            {"budget": "1e3"},
            {"days": "31"},
            {"age_min": "13"},
            {"age_max": "19"},
            {"post": "99_1"},
            {"post": "x"},
        ):
            self.make(**bad)
        self.connect_ads("USD")
        self.make()
        self.assertEqual(self.graph, [])

    def test_half_made_boost_is_removed(self):
        self.connect_ads()
        self.fail_on = "/ads"
        self.make()
        self.assertEqual(self.graph[-1], ("101", {"status": "DELETED"}))
        self.assertIn("สร้างโฆษณาไม่สำเร็จ", self.req("/ads")[1])

    def confirm(self):
        body = self.req("/ads/start?id=101")[1]
        self.assertIn("300 บาท", body)
        return re.search(r"name='plan' value='(\w+)'", body)[1]

    def test_start_needs_the_confirm_page_and_the_same_budget(self):
        self.connect_ads()
        self.make()
        done = len(self.graph)
        self.form("/ads/start", plan="0" * 16)
        self.assertEqual(len(self.graph), done)
        self.budget = 90000  # raised in Ads Manager meanwhile
        self.form("/ads/start", plan=self.confirm())
        self.assertEqual(len(self.graph), done)
        self.budget = 30000
        for self.adsets, self.camp in (
            (["102", "900"], {}),
            ([], {}),
            (["102"], {"daily_budget": "5000"}),
            (["102"], {"account_id": "2"}),
        ):
            self.form(
                "/ads/start", plan=self.confirm()
            )  # something else in it could spend too
            self.assertEqual(len(self.graph), done)
        self.adsets, self.camp = ["102"], {}
        pid = self.confirm()
        self.form("/ads/start", plan=pid)
        self.form("/ads/start", plan=pid)
        self.assertEqual([p for p, _ in self.graph[done:]], ["102", "101"])
        self.assertEqual(self.graph[-1][1], {"status": "ACTIVE"})

    def test_other_campaigns_can_only_be_paused(self):
        self.connect_ads()
        with self.m.db() as c:
            c.execute("INSERT INTO campaigns VALUES ('7','big','ACTIVE','')")
        self.assertEqual(self.req("/ads/start?id=7")[0], 303)
        self.form("/ads/pause", id="7")
        self.form("/ads/pause", id="8")
        self.assertEqual(self.graph, [("7", {"status": "PAUSED"})])

    def test_sign_in_answer_must_match(self):
        self.m.ads_finish = lambda code: self.fail("took a foreign answer")
        self.assertEqual(self.req("/callback/ads?state=x&code=y")[0], 303)
        self.m.S.flow = ("right", time.time())
        self.req("/callback/ads?state=wrong&code=y")
        self.assertEqual(self.m.S.flow[0], "right")  # the sign-in under way goes on

    def test_csv(self):
        day = str(self.m.today())
        head = "Date,Platform,Campaign,Spend,Impressions,Clicks\n"
        good = head + f'{day},tiktok,Sale,"1,200.50",9000,30\n'
        for _ in range(2):  # the same day again replaces, never doubles
            self.form("/ads/csv", csv=good)
        self.assertEqual([x["spend"] for x in self.m.ad_totals(day)], [1200.5])
        for bad in (
            head + f"{day},myspace,a,1,1,1",
            head + "31/12/2026,tiktok,a,1,1,1",
            head + "2999-01-01,tiktok,a,1,1,1",
            head + f"{day},tiktok,a,-1,1,1",
            head + f"{day},tiktok,a,nan,1,1",
            "a,b\n1,2",
            "",
        ):
            with self.assertRaises(self.m.Fail):
                self.m.ad_rows(bad)


SALE = {
    "name": "เสื้อ",
    "amount": "1,250.50",
    "channel": "instagram",
    "type": "product",
    "day": "2026-12-20",
    "received": "1",
}


class Sales(Base):
    def test_overview_counts_baht_and_ad_sales(self):
        self.form("/sales/tag", id="1", channel="tiktok", from_ad="1")
        self.m.ad_save([("tiktok", "a", "a", str(self.m.today()), 250.0, 10, 5)])
        body = self.req("/")[1]
        self.assertIn("<b>1,000</b>", body)  # the 7 USD are not added to baht
        self.assertIn("<b>4.00</b>", body)

    def test_channel_is_guessed_until_marked(self):
        r = self.m.sales("2026-01-01")[0]
        self.assertEqual((r["channel"], r["guessed"]), ("fastwork", True))
        self.form("/sales/tag", id="1", channel="line")
        r = self.m.sales("2026-01-01")[0]
        self.assertEqual((r["channel"], r["guessed"]), ("line", False))

    def test_a_new_sale_goes_to_the_ledger_after_its_confirm_page(self):
        body = self.form("/sales/add", **SALE)[1]
        self.assertEqual(self.wrote, [])
        self.assertIn("1,250.50 บาท", body)
        pid = re.search(r"name='plan' value='(\w+)'", body)[1]
        for _ in range(2):
            self.form("/sales/save", plan=pid)
        self.assertEqual([w["amount"] for w in self.wrote], [1250.5])
        for bad in (
            {"amount": "-1"},
            {"amount": "0"},
            {"channel": "x9"},
            {"day": "soon"},
        ):
            self.assertEqual(self.form("/sales/add", **{**SALE, **bad})[0], 303)

    def test_a_lost_answer_is_tried_again_with_the_same_key(self):
        keys, real = [], self.m.ledger

        def lost(method, path, body=None):
            if method == "POST":
                keys.append(body["idempotency_key"])
                if len(keys) == 1:
                    raise self.m.Fail("ติดต่อไม่ได้")
            return real(method, path, body)

        self.m.ledger = lost
        body = self.form("/sales/add", **SALE)[1]
        body = self.form(
            "/sales/save", plan=re.search(r"name='plan' value='(\w+)'", body)[1]
        )[1]
        self.assertIn("ติดต่อไม่ได้", body)
        self.form("/sales/save", plan=re.search(r"name='plan' value='(\w+)'", body)[1])
        self.assertEqual(len(keys), 2)
        self.assertEqual(len(set(keys)), 1)

    def test_two_open_confirm_pages_save_once(self):
        def pid(body):
            return re.search(r"name='plan' value='(\w+)'", body)[1]

        one, two = (pid(self.form("/sales/add", **SALE)[1]) for _ in range(2))
        self.form("/sales/save", plan=one)
        self.rows.append(
            {**self.rows[0], "id": 9, "amount": 1250.5, "revenue_date": SALE["day"]}
        )
        body = self.form("/sales/save", plan=two)[1]
        self.assertIn("เพิ่งถูกบันทึก", body)
        self.assertEqual(len(self.wrote), 1)
        self.form("/sales/save", plan=pid(body))  # the owner says it is another sale
        self.assertEqual(len(self.wrote), 2)

    def test_the_same_amount_on_the_same_day_is_pointed_out(self):
        f = {**SALE, "amount": "1000", "day": str(self.m.today())}
        self.assertIn("อยู่แล้ว", self.form("/sales/add", **f)[1])

    def test_a_full_page_of_sales_is_said_on_the_overview(self):
        self.assertNotIn("อาจไม่ครบ", self.req("/")[1])
        self.rows = self.rows[:1] * self.m.ROWS_MAX
        self.assertIn("อาจไม่ครบ", self.req("/")[1])

    def test_ledger_away_does_not_hide_the_rest(self):
        def away(*a, **k):
            raise self.m.Fail("ติดต่อสมุดรายรับ (CRM) ไม่ได้")

        self.m.ledger = away
        code, body, _ = self.req("/")
        self.assertEqual(code, 200)
        self.assertIn("ติดต่อสมุดรายรับ", body)


class Sync(Base):
    def test_one_failing_account_keeps_the_others(self):
        day = str(self.m.today())

        def bad():
            raise self.m.Fail("expired")

        self.m.READERS = {
            "tiktok": lambda: (
                None,
                [("1", "clip", "https://t/1", day, {"views": 50, "likes": 2})],
            ),
            "instagram": bad,
            "youtube": lambda: None,
            "facebook": lambda: (3, [], "only ours"),
        }
        self.assertEqual(self.m.sync(), ["Instagram: expired", "only ours"])
        self.m.sync()
        self.assertEqual([m["views"] for m in self.m.media()], [50])
        self.assertIn("clip", self.req("/posts?on=tiktok")[1])

    def test_only_the_owner_can_read_the_file(self):
        self.m.note_set("a", "b")
        self.assertEqual(os.stat(self.m.DB).st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
