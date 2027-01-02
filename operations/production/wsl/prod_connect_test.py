"""Tests for prod-connect: only the key opens the page, forms need the page token,
keys are checked and saved with mode 600, a platform's answer is taken only for a
sign-in started here, a Page is chosen from Meta's list, disconnect keeps the old
file. No network: the platform calls are replaced. Standard library only.

  python3 operations/production/wsl/prod_connect_test.py
"""

import importlib.machinery
import importlib.util
import os
import pathlib
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
KEY = "ab" * 16


def load(home):
    os.environ["HOME"] = home
    os.environ["PROD_POST_BIN"] = str(HERE / "prod-post")
    loader = importlib.machinery.SourceFileLoader(
        "prod_connect", str(HERE / "prod-connect")
    )
    spec = importlib.util.spec_from_loader("prod_connect", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("HOME")
        self.m = load(self.tmp.name)
        self.m.S = self.m.State(KEY)
        self.srv = self.m.Server(("127.0.0.1", 0), self.m.Handler)
        self.port = self.srv.server_address[1]
        self.m.PAGE_PORT = self.port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.opener = urllib.request.build_opener(NoRedirect)
        self.conf = pathlib.Path(self.tmp.name, ".config/prod/social")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        os.environ["HOME"] = self.old_home
        self.tmp.cleanup()

    def req(self, path, data=None, cookie=True, host=None):
        r = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=urllib.parse.urlencode(data).encode() if data else None,
        )
        if cookie:
            r.add_header("Cookie", f"prodconnect={KEY}")
        if host:
            r.add_header("Host", host)
        try:
            with self.opener.open(r, timeout=10) as resp:
                return resp.status, resp.read().decode(), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), dict(e.headers)

    def form(self, **f):
        return self.req(f"/{f.pop('action')}", {"t": self.m.S.form, **f})


class Access(Base):
    def test_key_sets_cookie_and_others_are_refused(self):
        code, _, h = self.req(f"/?k={KEY}", cookie=False)
        self.assertEqual(code, 303)
        self.assertIn(f"prodconnect={KEY}", h["Set-Cookie"])
        self.assertIn("HttpOnly", h["Set-Cookie"])
        self.assertEqual(self.req("/?k=" + "cd" * 16, cookie=False)[0], 403)
        self.assertEqual(self.req("/", cookie=False)[0], 403)
        self.assertEqual(self.req("/", host="evil.example")[0], 403)
        code, body, _ = self.req("/")
        self.assertEqual(code, 200)
        self.assertIn("Instagram + Facebook Page", body)

    def test_forms_need_the_page_token(self):
        code, _, _ = self.req(
            "/keys", {"t": "wrong", "p": "meta", "id": "1", "secret": "s"}
        )
        self.assertEqual(code, 403)
        self.assertFalse((self.conf / "meta.env").exists())
        self.assertEqual(
            self.req("/keys", {"t": self.m.S.form, "p": "meta"}, cookie=False)[0], 403
        )


class Keys(Base):
    def test_saved_with_mode_600_and_shape_checked(self):
        self.assertEqual(
            self.form(action="keys", p="meta", id="12345", secret="s3cr3t")[0], 303
        )
        f = self.conf / "meta.env"
        self.assertEqual(oct(f.stat().st_mode & 0o777), "0o600")
        self.assertEqual(f.read_text(), "META_APP_ID=12345\nMETA_APP_SECRET=s3cr3t\n")
        body = self.req("/")[1]
        self.assertIn("บันทึกกุญแจ", body)
        self.assertNotIn("s3cr3t", body)
        self.form(action="keys", p="youtube", id="nope", secret="x")
        self.assertFalse((self.conf / "youtube.env").exists())
        self.assertIn("does not look right", self.req("/")[1])
        self.form(action="keys", p="tiktok", id="abc", secret="a=b")
        self.assertFalse((self.conf / "tiktok.env").exists())

    def test_names_are_escaped(self):
        self.m.pp.save(
            "youtube-token.json", {"refresh_token": "r", "name": "<script>x</script>"}
        )
        body = self.req("/")[1]
        self.assertNotIn("<script>x", body)
        self.assertIn("&lt;script&gt;", body)


class SignIn(Base):
    def setUp(self):
        super().setUp()
        self.form(action="keys", p="meta", id="12345", secret="s3cr3t")
        self.calls = []

        def fake_call(method, url, form=None, headers=None, **k):
            self.calls.append(url)
            if "/me/accounts" in url:
                return {
                    "data": [
                        {
                            "id": "1",
                            "name": "Shop",
                            "access_token": "PT1",
                            "instagram_business_account": {
                                "id": "9",
                                "username": "shop_ig",
                            },
                        },
                        {"id": "2", "name": "Other", "access_token": "PT2"},
                    ]
                }
            return {"access_token": "tok"}

        self.m.pp.call = fake_call

    def start_meta(self):
        code, _, h = self.form(action="start", p="meta")
        self.assertEqual(code, 303)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(h["Location"]).query)
        self.assertTrue(h["Location"].startswith("https://www.facebook.com/"))
        self.assertIn("instagram_content_publish", q["scope"][0])
        self.assertEqual(
            q["redirect_uri"][0], f"http://localhost:{self.port}/callback/meta"
        )
        return q["state"][0]

    def test_answer_for_unknown_state_is_refused(self):
        self.start_meta()
        body = self.req("/callback/meta?state=forged&code=x", cookie=False)[1]
        self.assertIn("ยังเชื่อมไม่ได้", body)
        self.assertEqual(self.calls, [])

    def test_meta_flow_lists_pages_then_saves_the_chosen_one(self):
        state = self.start_meta()
        body = self.req(f"/callback/meta?state={state}&code=abc", cookie=False)[1]
        self.assertIn("เลือกเพจ", body)
        self.assertFalse((self.conf / "meta-token.json").exists())
        page = self.req("/")[1]
        self.assertIn("Instagram @shop_ig", page)
        self.form(action="page", i="0")
        saved = self.m.pp.load("meta-token.json")
        self.assertEqual(
            (saved["page_name"], saved["ig_username"], saved["page_token"]),
            ("Shop", "shop_ig", "PT1"),
        )
        self.assertIn("เชื่อมแล้ว", self.req("/")[1])
        # the same answer cannot be used twice
        self.req(f"/callback/meta?state={state}&code=abc", cookie=False)
        self.assertEqual(sum("/me/accounts" in c for c in self.calls), 1)

    def test_tiktok_without_profile_scope_still_connects(self):
        self.form(action="keys", p="tiktok", id="sbawabc123", secret="s3cr3t")

        def fake_call(method, url, form=None, headers=None, **k):
            if "fields=username" in url:
                raise self.m.pp.Fail("HTTP 401: scope_not_authorized")
            if "/user/info/" in url:
                return {"data": {"user": {"open_id": "o", "display_name": "Book"}}}
            return {"access_token": "a", "refresh_token": "r", "expires_in": 86400}

        self.m.pp.call = fake_call
        self.m.TIKTOK_PORT = self.port  # the return comes to this test server
        _, _, h = self.form(action="start", p="tiktok")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(h["Location"]).query)
        body = self.req(f"/callback/?state={q['state'][0]}&code=c", cookie=False)[1]
        self.assertIn("เชื่อมต่อแล้ว", body)
        saved = self.m.pp.load("tiktok-token.json")
        self.assertEqual((saved["name"], saved["username"]), ("@Book", ""))
        self.assertEqual(self.m.pp.account("tiktok"), "o")  # the id, not the name

    def test_disconnect_keeps_the_old_file(self):
        self.m.pp.save(
            "meta-token.json", {"page_name": "Shop", "page_id": "1", "page_token": "t"}
        )
        self.form(action="disconnect", p="meta")
        self.assertFalse((self.conf / "meta-token.json").exists())
        self.assertTrue((self.conf / "meta-token.json.removed").exists())


class ForAChannel(SignIn):
    """The page for one channel saves there, and refuses the account of another."""

    def setUp(self):
        super().setUp()
        self.m.S.channel = "ghost"

    test_meta_flow_lists_pages_then_saves_the_chosen_one = None
    test_tiktok_without_profile_scope_still_connects = None
    test_disconnect_keeps_the_old_file = None
    test_answer_for_unknown_state_is_refused = None

    def choose(self, i):
        state = self.start_meta()
        self.req(f"/callback/meta?state={state}&code=abc", cookie=False)
        self.form(action="page", i=str(i))
        return self.req("/")[1]

    def test_the_page_is_saved_for_the_channel(self):
        self.assertIn("<b>ghost</b>", self.req("/")[1])
        self.assertIn("เชื่อมแล้ว: Shop", self.choose(0))
        self.assertTrue((self.conf / "channels/ghost/meta-token.json").exists())
        self.assertFalse((self.conf / "meta-token.json").exists())
        self.form(action="disconnect", p="meta")
        self.assertTrue((self.conf / "channels/ghost/meta-token.json.removed").exists())

    def test_the_main_account_is_refused_and_stays(self):
        self.m.pp.save(
            "meta-token.json", {"page_id": "1", "page_name": "Shop", "page_token": "t"}
        )
        before = (self.conf / "meta-token.json").read_bytes()
        self.assertIn("already the account of channel main", self.choose(0))
        self.assertFalse((self.conf / "channels/ghost/meta-token.json").exists())
        self.assertIn("เชื่อมแล้ว: Other", self.choose(1))
        self.form(action="disconnect", p="meta")
        self.assertEqual((self.conf / "meta-token.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
