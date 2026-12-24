"""Tests for prod_presence: an item nobody looked at is never called missing; the search stays inside
the brand and nearest first; only an approved public asset is ready; a page that cannot be read
changes nothing. No network, made-up names. Standard library only.

  python3 operations/production/wsl/prod_presence_test.py
"""

import datetime as dt
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_hub as hub
import prod_presence as pr

PAGE = b"""<html><head><title>Acme</title><meta name="description" content="Tools">
<link rel="shortcut icon" href="/i.png"><meta property="og:image" content="/og.svg"></head></html>"""


class Presence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        for target, name, value in (
            (hub, "STATE", self.root / "state"),
            (hub, "ROOT", self.root / "art"),
            (pr, "REPOS", self.root / "repos"),
        ):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        for repo in ("acme/site", "other/site"):
            (self.root / "repos" / repo / ".git").mkdir(parents=True)
        pr.change_brand("acme", ["repos=acme/site"])
        pr.change_brand("other", ["repos=other/site"])
        pr.add_profile("acme-in", ["platform=linkedin", "brand=acme"])
        pr.add_profile(
            "acme-web", ["platform=website", "brand=acme", "url=https://acme.test/"]
        )

    def file(self, rel, text="x"):
        f = self.root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return f

    def project(self):
        make = pr.find(pr.load(), "acme-in", "banner")[-1]["what"]
        return pr.re.search(r"presence-[a-z0-9-]+", make)[0]

    def row(self, name):
        return pr.audit(pr.load()["profiles"][name])

    def test_unknown_is_not_missing(self):
        r = self.row("acme-in")
        self.assertIsNone(r["score"])
        self.assertEqual(r["missing"], [])
        pr.mark("acme-in", ["avatar=have", "banner=missing", "skills=skip"])
        r = self.row("acme-in")
        self.assertEqual((r["score"], r["seen"], r["missing"]), (60, 3, ["banner"]))
        self.assertIn("bio", r["unknown"])

    def test_old_result_is_said(self):
        pr.mark("acme-in", ["avatar=have"])
        p = pr.load()["profiles"]["acme-in"]
        later = dt.datetime.now().astimezone() + dt.timedelta(days=91)
        self.assertFalse(pr.audit(p)["stale"])
        self.assertTrue(pr.audit(p, later)["stale"])

    def test_unknown_item_or_state_is_refused(self):
        for words in (["nope=have"], ["avatar=maybe"], ["note=only"]):
            with self.assertRaises(SystemExit):
                pr.mark("acme-in", words)
        self.assertEqual(self.row("acme-in")["seen"], 0)

    def test_find_stays_in_the_brand_and_ends_with_how_to_make_it(self):
        mine = self.file("repos/acme/site/public/cover.png")
        self.file("repos/acme/site/node_modules/x/cover.png")
        self.file("repos/acme/site/public/discover.png")
        self.file("repos/other/site/public/cover.png")
        got = pr.find(pr.load(), "acme-in", "banner")
        self.assertEqual([c["where"] for c in got], ["repo", "make"])
        self.assertEqual(got[0]["what"], str(mine))
        self.assertIn("SIZE=1584x396", got[-1]["what"])

    def test_a_face_is_never_made(self):
        self.assertEqual(
            [c["where"] for c in pr.find(pr.load(), "acme-in", "avatar")], ["owner"]
        )

    def test_only_approved_public_assets_are_ready(self):
        f = self.file("inbox/a.png")
        key = pr.asset_add(str(f), ["type=banner", "brand=acme"])
        where = lambda: pr.find(pr.load(), "acme-in", "banner")[0]["where"]  # noqa: E731
        self.assertEqual(where(), "asset")
        with self.assertRaises(SystemExit):  # public needs the rights written down
            pr.asset_approve(key[:12], ["visibility=public"])
        self.assertEqual(where(), "asset")
        pr.asset_approve(key[:12], ["visibility=public", "rights=own"])
        self.assertEqual(where(), "ready")

    def test_private_assets_are_never_offered(self):
        key = pr.asset_add(
            "drive:abcdefghij123",
            ["type=banner", "brand=acme", "visibility=restricted"],
        )
        pr.asset_approve(key[:12], [])
        self.assertEqual(
            [c["where"] for c in pr.find(pr.load(), "acme-in", "banner")], ["make"]
        )

    def test_a_variant_keeps_its_brand(self):
        key = pr.asset_add("https://acme.test/a.png", ["type=banner", "brand=acme"])
        with self.assertRaises(SystemExit):
            pr.asset_add(
                "https://acme.test/b.png",
                ["type=banner", "brand=other", f"from={key[:12]}"],
            )
        small = pr.asset_add(
            "https://acme.test/b.png", ["type=banner", "brand=acme", f"from={key[:12]}"]
        )
        self.assertEqual(pr.load()["assets"][small]["from"], key)

    def test_site_check(self):
        kinds = {
            "https://acme.test/": ("text/html", PAGE),
            "https://acme.test/i.png": ("image/png", b""),
            "https://acme.test/og.svg": ("image/svg+xml", b""),
        }
        pr.mark("acme-web", ["icon=skip"])
        with mock.patch.object(pr, "fetch", lambda u, limit=0: (*kinds[u], u)):
            self.assertEqual(pr.check(("acme-web",)), (["acme-web"], []))
        state = {i["item"]: i["state"] for i in self.row("acme-web")["items"]}
        self.assertEqual(
            state,
            {
                "title": "have",
                "description": "have",
                "icon": "skip",
                "share_image": "missing",
            },
        )

    def test_a_page_cannot_point_at_this_machine_or_the_home_network(self):
        def where(host, port, **kw):
            return [(0, 0, 0, "", ("192.168.1.10", port))]

        with (
            mock.patch.object(pr.socket, "getaddrinfo", where),
            mock.patch.object(pr.socket, "create_connection") as opened,
        ):
            for url in ("file:///etc/hosts", "http://a.test/", "https://router.test/"):
                self.assertEqual(pr.reads(url), "")
        opened.assert_not_called()
        with self.assertRaises(ValueError):
            pr.Outside().redirect_request(None, None, 302, "", {}, "http://a.test")

    def test_the_checked_address_is_the_one_opened(self):
        def where(host, port, **kw):
            return [(0, 0, 0, "", ("93.184.216.34", port))]

        with (
            mock.patch.object(pr.socket, "getaddrinfo", where),
            mock.patch.object(
                pr.socket, "create_connection", side_effect=OSError
            ) as opened,
        ):
            self.assertIsNone(pr.reads("https://a.test/"))
        self.assertEqual(opened.call_args[0][0], ("93.184.216.34", 443))

    def test_the_next_address_is_tried(self):
        ips = [(0, 0, 0, "", (ip, 443)) for ip in ("93.184.216.34", "93.184.216.35")]
        with (
            mock.patch.object(pr.socket, "getaddrinfo", return_value=ips),
            mock.patch.object(
                pr.socket, "create_connection", side_effect=[OSError, "open"]
            ),
        ):
            self.assertEqual(pr.connect_outside(("a.test", 443)), "open")

    def test_a_page_cut_short_is_not_read(self):
        for left, wanted in ((9, None), (0, "text/html")):
            answer = mock.MagicMock(length=left)
            answer.__enter__.return_value = answer
            answer.read.return_value = b"<html>"
            answer.headers.get_content_type.return_value = "text/html"
            with mock.patch.object(pr.urllib.request, "build_opener") as opener:
                opener.return_value.open.return_value = answer
                self.assertEqual(pr.reads("https://a.test/"), wanted)

    def test_a_file_that_cannot_be_read_hides_nothing_else(self):
        self.file("repos/acme/site/a/cover.png", "secret")
        good = self.file("repos/acme/site/b/cover.png")
        real = pr.digest

        def digest(f):
            if "/a/" in str(f):
                raise PermissionError
            return real(f)

        with mock.patch.object(pr, "digest", digest):
            got = pr.find(pr.load(), "acme-in", "banner")
        self.assertEqual([c["what"] for c in got[:-1]], [str(good)])

    def test_a_cut_off_answer_does_not_stop_the_rest(self):
        cut = pr.http.client.IncompleteRead(b"")
        with mock.patch.object(pr, "fetch", side_effect=cut):
            self.assertEqual(len(pr.check()[1]), 1)
            self.assertIsNone(pr.reads("https://a.test/"))

    def github(self, repository):
        user = {
            "bio": "",
            "websiteUrl": "https://acme.test",
            "pinnedItems": {"totalCount": 0},
            "repository": repository,
        }
        answer = mock.Mock(returncode=1, stdout=pr.json.dumps({"data": {"user": user}}))
        with mock.patch.object(pr.subprocess, "run", return_value=answer):
            got = pr.check_github({"url": "https://github.com/acme"})
        return {k: v[0] for k, v in got.items()}

    def test_github_without_a_public_readme(self):
        for repo in (None, {"isPrivate": True, "object": {"byteSize": 9}}):
            got = self.github(repo)
            self.assertEqual((got["readme"], got["link"]), ("missing", "have"))
        got = self.github({"isPrivate": False, "object": {"byteSize": 9}})
        self.assertEqual(got["readme"], "have")

    def test_a_job_picture_of_the_right_size_is_found_by_its_size(self):
        run = f"art/renders/{self.project()}/layout/v001"
        self.file(f"{run}/_job.log", "done in 9 s\n")
        f = self.file(f"{run}/hero_1584x396.jpg")
        with mock.patch.object(pr, "pixels", lambda file: [1584, 396]):
            got = pr.find(pr.load(), "acme-in", "banner")
            self.assertEqual((got[0]["what"], got[0]["fit"]), (str(f), "ok"))
            places = pr.find(pr.load(), "acme-in", "avatar")
            self.assertEqual([c["where"] for c in places], ["owner"])
            pr.add_profile("acme-in", ["brand=other"])  # the old brand's stays behind
            got = pr.find(pr.load(), "acme-in", "banner")
            self.assertEqual([c["where"] for c in got], ["make"])

    def test_a_picture_that_times_out_is_left_as_it_was(self):
        pr.mark("acme-web", ["icon=have"])

        def fetch(url, limit=0):
            if url == "https://acme.test/":
                return "text/html", PAGE, url
            raise OSError("timed out")

        with mock.patch.object(pr, "fetch", fetch):
            done, problems = pr.check()
        self.assertEqual((done, len(problems)), (["acme-web"], 2))
        state = {i["item"]: i["state"] for i in self.row("acme-web")["items"]}
        self.assertEqual((state["icon"], state["share_image"]), ("have", "unknown"))

    def test_a_changed_or_deleted_file_is_not_ready(self):
        f = self.file("inbox/a.png")
        key = pr.asset_add(str(f), ["type=banner", "brand=acme"])
        pr.asset_approve(key[:12], ["visibility=public", "rights=own"])
        f.write_text("another picture")
        first = pr.find(pr.load(), "acme-in", "banner")[0]
        self.assertEqual(first["where"], "changed")
        with self.assertRaises(SystemExit):
            pr.asset_approve(key[:12], [])
        pr.asset_add(str(f), ["type=banner", "brand=acme"])
        got = [c["where"] for c in pr.find(pr.load(), "acme-in", "banner")]
        self.assertEqual(got, ["asset", "make"])
        f.unlink()
        got = [c["where"] for c in pr.find(pr.load(), "acme-in", "banner")]
        self.assertEqual(got, ["make"])

    def test_a_restricted_file_is_not_offered_as_another_type(self):
        f = self.file("repos/acme/site/logo-cover.png")
        pr.asset_add(str(f), ["type=logo", "brand=acme", "visibility=restricted"])
        f.rename(f.with_name("cover-final.png"))
        got = [c["where"] for c in pr.find(pr.load(), "acme-in", "banner")]
        self.assertEqual(got, ["make"])

    def test_only_finished_jobs_are_offered(self):
        run = f"art/renders/{self.project()}/layout"
        self.file(f"{run}/v002/cover.png")
        self.assertEqual(len(pr.find(pr.load(), "acme-in", "banner")), 1)
        self.file(f"{run}/v001/_job.log", "made\ndone in 9 s\n")
        old = self.file(f"{run}/v001/cover.png")
        dated = self.file("art/renders/2026-01-01/acme/cover.png")
        self.file("art/renders/2026-01-01/acme/_job.log", "done in 3 s\n")
        got = {c["what"] for c in pr.find(pr.load(), "acme-in", "banner")[:-1]}
        self.assertEqual(got, {str(old), str(dated)})

    def test_a_new_address_starts_from_nothing(self):
        pr.mark("acme-web", ["title=have"])
        pr.add_profile("acme-web", ["title=Acme"])
        self.assertEqual(self.row("acme-web")["seen"], 1)
        pr.add_profile("acme-web", ["url=https://new.test/"])
        self.assertEqual(self.row("acme-web")["seen"], 0)

    def test_a_page_that_does_not_answer_changes_nothing(self):
        pr.mark("acme-web", ["title=have"])
        with mock.patch.object(pr, "fetch", side_effect=OSError("down")):
            done, problems = pr.check()
        self.assertEqual((done, len(problems)), ([], 1))
        self.assertEqual(self.row("acme-web")["score"], 100)

    def test_links_and_repos_are_checked(self):
        for url in ("http://a.test", "file:///etc/passwd", "https://u:p@a.test"):
            with self.assertRaises(SystemExit):
                pr.add_profile("bad", ["platform=website", "brand=acme", f"url={url}"])
        for repo in ("/etc", "../x", ".", "acme", "acme/site/."):
            with self.assertRaises(SystemExit):
                pr.change_brand("acme", [f"repos={repo}"])

    def test_every_item_has_a_known_type(self):
        for _, items in pr.PLATFORMS.values():
            for _, kind, weight, _ in items.values():
                self.assertIn(kind, pr.TYPES)
                self.assertGreater(weight, 0)


if __name__ == "__main__":
    unittest.main()
