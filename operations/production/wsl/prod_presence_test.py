"""Tests for prod_presence: an item nobody looked at is never called missing; the search stays inside
the brand and nearest first; only an approved public asset is ready; a page that cannot be read
changes nothing. No network, made-up names. Standard library only.

  python3 operations/production/wsl/prod_presence_test.py
"""

import datetime as dt
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_hub as hub
import prod_presence as pr
import prod_presence_map as whole
import prod_updates
import prod_works

os.environ["PROD_UPDATES"] = (
    "off"  # it reads the internet; its own tests are prod_updates_test.py
)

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
            (
                prod_updates,
                "run",
                mock.Mock(),
            ),  # its own tests are prod_updates_test.py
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
            "https://acme.test/sitemap.xml": ("application/xml", b""),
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
                "seo": "missing",
                "analytics": "missing",
                # Almost no words in the page: its scripts draw it, so nothing is called missing.
                "contact": "unknown",
                "cta": "unknown",
                "social": "unknown",
                "privacy": "unknown",
            },
        )

    def test_what_the_links_of_a_page_say(self):
        body = (
            "<html><head><title>Acme</title><link rel='canonical' href='https://acme.test/'>"
            "<script type='application/ld+json'>{}</script><script src='/a.js'></script></head><body>"
            + "<p>Tools for small shops.</p>"
            * 20
            + "<a href='mailto:x'>ติดต่อเรา</a><a href='/privacy'>ความเป็นส่วนตัว</a><a href='/old-terms'>terms</a><a href='/terms'>terms</a><button>เริ่มใช้</button>"
            "<a href='https://x.com/acme'>X</a><a href='/cdn-cgi/l/email-protection'>e</a></body></html>"
        ).encode()

        def fetch(u, limit=0):
            kinds = {
                "https://acme.test/": ("text/html", body),
                "https://acme.test/privacy": ("", b""),
                "https://acme.test/old-terms": ("", b""),
                "https://acme.test/terms": ("text/html", b""),
                "https://acme.test/sitemap.xml": ("application/xml", b""),
                "https://acme.test/a.js": ("text/javascript", b"'/_vercel/insights'"),
                "https://acme.test/favicon.ico": ("image/x-icon", b""),
            }
            return (*kinds[u], u)

        with mock.patch.object(pr, "fetch", fetch):
            pr.check(("acme-web",))
        p = pr.load()["profiles"]["acme-web"]
        state = {k: v["state"] for k, v in p["items"].items()}
        self.assertEqual(state["contact"], "have")
        self.assertEqual(state["cta"], "have")
        self.assertEqual(state["social"], "have")
        self.assertEqual(state["seo"], "have")
        self.assertEqual(state["privacy"], "missing")  # its link does not open
        self.assertEqual(p["items"]["analytics"]["note"], "Vercel Analytics")
        self.assertEqual(
            p["out"],
            [f"https://acme.test/{x}" for x in ("privacy", "old-terms", "terms")]
            + ["https://x.com/acme"],
        )

    def test_links_stay_when_one_page_does_not_answer(self):
        words = b"word " * 100
        page = (
            b"<html><head><title>A</title></head><body><a href='https://x.com/a'>x</a>"
            + words
            + b"</body></html>"
        )

        def fetch(u, limit=0):
            if u.endswith("/more"):
                raise pr.urllib.error.URLError("busy")
            return ("text/html", page, u) if u == "https://acme.test/" else ("", b"", u)

        data = pr.load()
        data["profiles"]["acme-web"].update(pages=["/more"], out=["https://b.test/"])
        pr.save(data)
        with mock.patch.object(pr, "fetch", fetch):
            _, problems = pr.check(("acme-web",))
        self.assertEqual(pr.load()["profiles"]["acme-web"]["out"], ["https://b.test/"])
        self.assertIn(
            "acme-web: not every page could be read, its links stay as they were",
            problems,
        )

    def test_only_public_addresses(self):
        for ip in (
            "127.0.0.1",
            "192.168.1.5",
            "fec0::1",
            "fd00::1",
            "::1",
            "64:ff9b::a00:1",
        ):
            self.assertFalse(pr.on_the_internet(ip), ip)
        for ip in ("1.1.1.1", "2606:4700::1111"):
            self.assertTrue(pr.on_the_internet(ip), ip)
        self.assertFalse(pr.is_address("https://[2001:db8::1"))

    def test_a_look_is_not_undone_by_words_not_found(self):
        page = (
            b"<html><head><title>A</title></head><body>"
            + b"word " * 100
            + b"</body></html>"
        )

        def fetch(u, limit=0):
            return ("text/html", page, u) if u == "https://acme.test/" else ("", b"", u)

        pr.mark("acme-web", ["contact=have", "title=have"])
        with mock.patch.object(pr, "fetch", fetch):
            pr.check(("acme-web",))
        items = pr.load()["profiles"]["acme-web"]["items"]
        self.assertEqual(items["contact"]["by"], "look")
        self.assertEqual(items["title"]["by"], "check")

    def test_a_look_at_a_page_drawn_by_scripts_stays(self):
        page = (
            b"<html><head><title>A</title><script src=/a.js></script></head>"
            b"<body><div id=root></div></body></html>"
        )

        def fetch(u, limit=0):
            return ("text/html", page, u) if u == "https://acme.test/" else ("", b"", u)

        pr.mark("acme-web", ["contact=missing"])
        with mock.patch.object(pr, "fetch", fetch):
            pr.check(("acme-web",))
        items = pr.load()["profiles"]["acme-web"]["items"]
        self.assertEqual(
            (items["contact"]["state"], items["contact"]["by"]), ("missing", "look")
        )
        self.assertEqual(items["cta"]["state"], "unknown")  # nobody looked at this one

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


class Whole(unittest.TestCase):
    """The map: whose it is, what links to what, what is left to do."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        for target, name, value in (
            (hub, "STATE", root / "state"),
            (hub, "ROOT", root / "art"),
            (pr, "REPOS", root / "repos"),
        ):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.root = root
        ours = {"status": "verified", "evidence": "our domain", "at": pr.now()}
        self.give(
            {
                "root": "acme.test",
                "owner": "ann",
                "brands": {
                    "ann": {"kind": "person"},
                    "shop": {"kind": "saas", "parent": "ann"},
                    "later": {"kind": "brand", "status": "planned"},
                },
                "profiles": {
                    "website": {
                        "platform": "website",
                        "brand": "ann",
                        "url": "https://acme.test/",
                        "own": ours,
                    },
                    "ann-x": {
                        "platform": "x",
                        "brand": "ann",
                        "url": "https://x.com/ann",
                        "own": ours,
                    },
                    "shop": {
                        "platform": "saas",
                        "brand": "shop",
                        "url": "https://shop.acme.test/",
                        "own": ours,
                    },
                    "same-name": {
                        "platform": "gitlab",
                        "brand": "ann",
                        "url": "https://gitlab.com/ann",
                    },
                    "later-x": {"platform": "x", "brand": "later"},
                },
                "opportunities": {
                    "hunt": dict.fromkeys(whole.OPP_WEIGHTS, 5),
                    "half": {"revenue": 3},
                },
            }
        )

    def give(self, records):
        f = self.root / "in.json"
        f.write_text(pr.json.dumps(records))
        return whole.import_file(f)

    def set(self, work):
        data = whole.load()
        work(data)
        pr.save(data)

    def edges(self):
        return {(e["from"], e["to"]): e["state"] for e in whole.graph(whole.load())}

    def test_import_adds_and_never_overwrites(self):
        pr.change_brand("ann", ["title=Ann"])
        self.assertEqual(self.give({"brands": {"ann": {"title": "Other"}}}), [])
        self.assertEqual(whole.load()["brands"]["ann"]["title"], "Ann")
        with self.assertRaises(SystemExit):
            self.give({"profiles": {"new": {"platform": "nope", "brand": "ann"}}})

    def test_the_same_name_is_not_ours(self):
        data = whole.load()
        self.assertEqual(whole.status(data, "same-name"), "unverified")
        self.assertIn("same-name:own", {g["key"] for g in whole.gaps(data)})
        for words in (["status=verified"], ["status=mine", "evidence=x"]):
            with self.assertRaises(SystemExit):
                whole.own("same-name", words)
        whole.own("same-name", ["status=not-ours", "evidence=another person"])
        data = whole.load()
        self.assertEqual(whole.status(data, "same-name"), "not-applicable")
        self.assertNotIn("same-name", whole.live(data))
        self.assertIn('"presence"', (hub.STATE / "audit.jsonl").read_text())

    def test_import_does_not_replace_evidence(self):
        claim = {"status": "claimed", "evidence": "a guess"}
        for by in ("sync", "look"):
            self.set(lambda d, by=by: d["profiles"]["shop"]["own"].update(by=by))
            self.give({"profiles": {"shop": {"own": dict(claim)}}})
            self.assertEqual(
                whole.load()["profiles"]["shop"]["own"]["status"], "verified"
            )

    def test_a_short_name_that_is_taken_verifies_nothing(self):
        self.set(lambda d: d["profiles"]["shop"].pop("own"))
        lists = {
            "vercel-projects.yaml": {
                "projects": [{"url": "https://shop.test", "repository": "o/x"}]
            },
            "online-systems.yaml": {"systems": []},
        }
        with (
            mock.patch.object(whole, "registry", lists.get),
            mock.patch.object(whole.subprocess, "run"),
        ):
            whole.sync()
        data = whole.load()
        self.assertNotIn("own", data["profiles"]["shop"])
        self.assertEqual(data["profiles"]["shop-test"]["url"], "https://shop.test")

    def test_a_site_that_comes_back(self):
        site = {
            "url": "https://shop.acme.test",
            "repository": "o/x",
            "status": "archived",
        }
        lists = {
            "vercel-projects.yaml": {"projects": [site]},
            "online-systems.yaml": {
                "systems": [
                    {
                        "id": "api",
                        "kind": "service",
                        "status": "online",
                        "url": "https://api.acme.test",
                    },
                ]
            },
        }
        self.set(lambda d: d["systems"].update(api="product:shop"))
        with (
            mock.patch.object(whole, "registry", lists.get),
            mock.patch.object(whole.subprocess, "run"),
        ):
            whole.sync()
            p = whole.load()["profiles"]["shop"]
            self.assertEqual(
                (p["life"], p["also"]), ("retired", ["https://api.acme.test"])
            )
            site.pop("status")
            whole.sync()
        self.assertNotIn("life", whole.load()["profiles"]["shop"])

    def test_a_long_list_of_links_is_opened_in_parts(self):
        urls = [f"https://a{i}.test/" for i in range(5)]
        self.set(lambda d: d["profiles"]["website"].update(out=urls))
        seen = []
        with (
            mock.patch.object(whole, "LINKS_A_RUN", 3),
            mock.patch.object(
                whole,
                "open_link",
                side_effect=lambda u: (seen.append(u), ("unknown", ""))[1],
            ),
        ):
            whole.check_links()
            whole.check_links()
        self.assertEqual(len(seen), 6)
        self.assertLessEqual(set(urls), set(seen))

    def test_a_slow_site_holds_nobody(self):
        stop = threading.Event()
        self.addCleanup(stop.set)
        urls = ["https://slow.test/", "https://dead.test/"]
        self.set(lambda d: d["profiles"]["website"].update(out=urls))

        def slow(url):
            if "slow" in url:
                stop.wait(30)
            return "broken", "404"

        with (
            mock.patch.object(whole, "LINK_WAIT", 0.2),
            mock.patch.object(whole, "open_link", slow),
        ):
            whole.check_links()
        links = whole.load()["links"]
        self.assertEqual([links[u]["state"] for u in urls], ["unknown", "broken"])

    def test_a_page_cut_short_changes_no_link(self):
        self.set(lambda d: d["profiles"]["website"].update(out=["https://x.com/acme"]))
        page = b"<title>A</title><a href='https://y.test/'>y</a>" + b"word " * 100
        url = whole.load()["profiles"]["website"]["url"]
        with (
            mock.patch.object(pr, "PAGE", len(page)),
            mock.patch.object(
                pr,
                "fetch",
                lambda u, limit=0: ("text/html", page if u == url else b"", u),
            ),
        ):
            pr.check(("website",))
        self.assertEqual(
            whole.load()["profiles"]["website"]["out"], ["https://x.com/acme"]
        )
        self.assertNotIn("contact", whole.load()["profiles"]["website"]["items"])

    def test_a_dead_link_stays_dead_until_it_answers(self):
        self.set(lambda d: d["profiles"]["website"].update(out=["https://dead.test/"]))
        for state, seen in (("broken", "broken"), ("unknown", "broken"), ("ok", "ok")):
            with mock.patch.object(whole, "open_link", return_value=(state, "")):
                whole.check_links()
            self.assertEqual(whole.load()["links"]["https://dead.test/"]["state"], seen)

    def test_only_a_site_that_is_off_is_retired(self):
        for said, off in (
            ("", False),
            ("active; a second project", False),
            ("repo archived 2026-12-10; the site answered 200 again", False),
            ("archived 2026-10-13; moved", True),
            ("paused 2026-12-11", True),
        ):
            self.assertEqual(whole.switched_off({"status": said}), off, said)

    def test_what_a_person_saw_stays_until_the_program_knows_better(self):
        for state, note, kept in (
            ("have", "/contact", True),
            ("have", "Contact us about noindex", True),
            ("missing", "", True),
            ("missing", "หน้าเว็บตั้ง noindex", False),
            ("missing", "ลิงก์ /x เปิดไม่ได้", False),
        ):
            pr.mark("website", ["seo=have", "note=seen"])
            with mock.patch.dict(
                pr.CHECKS, {"website": lambda p, s=state, n=note: {"seo": (s, n)}}
            ):
                pr.check(("website",))
            now = whole.load()["profiles"]["website"]["items"]["seo"]
            self.assertEqual(now["note"] == "seen", kept, note)

    def test_a_pause_by_hand_stays(self):
        self.set(
            lambda d: d["profiles"]["website"].update(life="retired", life_by="sync")
        )
        pr.add_profile("website", ["life=paused"])
        lists = {
            "vercel-projects.yaml": {"projects": []},
            "online-systems.yaml": {"systems": []},
        }
        with (
            mock.patch.object(whole, "registry", lists.get),
            mock.patch.object(whole.subprocess, "run"),
        ):
            whole.sync()
        self.assertEqual(whole.load()["profiles"]["website"]["life"], "paused")

    def test_one_dead_link_beside_a_good_one(self):
        def read(data):
            data["profiles"]["website"]["out"] = [
                "https://shop.acme.test/old",
                "https://shop.acme.test/",
            ]
            data["links"]["https://shop.acme.test/old"] = {
                "state": "broken",
                "why": "404",
                "at": pr.now(),
            }

        self.set(read)
        self.assertEqual(self.edges()["website", "shop"], "ok")
        self.set(lambda d: d["profiles"]["website"]["out"].pop())
        self.assertEqual(self.edges()["website", "shop"], "broken")

    def test_what_the_phone_did_not_get_is_told_again(self):
        tell = self.root / "a/b/c"
        tell.mkdir(parents=True)
        (self.root / "a/bin").mkdir()
        (self.root / "a/bin/prod-notify").touch()
        answer = mock.Mock(returncode=1)
        with (
            mock.patch.object(whole, "__file__", str(tell / "m.py")),
            mock.patch.object(whole.subprocess, "run", return_value=answer),
            mock.patch.object(whole, "sync", return_value=([], [])),
            mock.patch.object(pr, "check", return_value=([], [])),
            mock.patch.object(whole, "check_links", return_value=[]),
        ):
            whole.watch()
            pr.mark("shop", ["pricing=missing"])
            self.assertEqual(len(whole.watch()), 1)
            answer.returncode = 0
            self.assertEqual(len(whole.watch()), 1)
            self.assertEqual(whole.watch(), [])

    def test_what_is_not_open_yet_has_no_gaps(self):
        data = whole.load()
        self.assertEqual(whole.status(data, "later-x"), "not-applicable")
        self.assertFalse([g for g in whole.gaps(data) if g["key"].startswith("later")])

    def test_the_graph(self):
        self.assertEqual(
            self.edges()["website", "ann-x"], "unknown"
        )  # nobody read the page

        def read(data):
            data["profiles"]["website"]["out"] = [
                "https://twitter.com/Ann/",
                "https://dead.test/a",
            ]
            data["profiles"]["shop"]["out"] = ["https://acme.test/en"]
            data["profiles"]["ann-x"]["items"]["link"] = {
                "state": "missing",
                "at": pr.now(),
            }
            data["links"]["https://dead.test/a"] = {
                "state": "broken",
                "why": "404",
                "at": pr.now(),
            }

        self.set(read)
        e = self.edges()
        self.assertEqual(e["website", "ann-x"], "ok")
        self.assertEqual(e["ann-x", "website"], "missing")
        self.assertEqual(e["shop", "website"], "ok")
        self.assertEqual(e["website", "shop"], "missing")
        self.assertEqual(e["b:shop", "x:crm"], "unknown")
        self.assertNotIn(("website", "same-name"), e)
        data = whole.load()
        keys = {g["key"] for g in whole.gaps(data)}
        self.assertIn("dead:website>dead.test/a", keys)
        self.assertIn("link:website>shop", keys)
        m = whole.metrics(data)
        self.assertEqual((m["links_ok"], m["links_missing"]), (2, 2))
        self.assertIn("<svg", whole.svg(data, "ann", whole.graph(data)))

    def test_only_not_here_makes_a_link_dead(self):
        def answer(problem):
            with mock.patch.object(pr, "fetch", side_effect=problem):
                return whole.open_link("https://a.test/")[0]

        error = pr.urllib.error.HTTPError
        self.assertEqual(answer(error("", 404, "", {}, None)), "broken")
        for code in (403, 429, 500, 999):
            self.assertEqual(answer(error("", code, "", {}, None)), "unknown")
        gone = whole.socket.gaierror(whole.socket.EAI_NONAME, "")
        self.assertEqual(answer(pr.urllib.error.URLError(gone)), "broken")
        busy = whole.socket.gaierror(whole.socket.EAI_AGAIN, "")
        self.assertEqual(answer(pr.urllib.error.URLError(busy)), "unknown")

    def test_an_account_nobody_registered_is_named(self):
        def read(data):
            data["profiles"]["website"]["out"] = [
                "https://x.com/ann2",
                "https://x.com/intent/post?text=a",
                "https://github.com/ann/repo",
            ]

        self.set(read)
        found = whole.strangers(whole.load())
        self.assertEqual(
            [(s["url"], s["registered"]) for s in found],
            [("https://x.com/ann2", ["ann-x"])],
        )

    def test_sync_sees_a_site_only_the_coverage_registry_has(self):
        def site(name, **more):
            return {
                "id": name,
                "url": f"https://{name}.acme.test",
                "status": "live",
                "kind": "lab",
                "repo": f"o/{name}",
                **more,
            }

        lists = {
            "vercel-projects.yaml": {
                "projects": [
                    {
                        "url": "https://rest.acme.test",
                        "repository": "o/rest",
                        "status": "archived 2026; paused",
                    }
                ]
            },
            "online-systems.yaml": {"systems": []},
            "interface-coverage.yaml": {
                "authored": {
                    "static_sweep_extra": [
                        {"url": "https://rest.acme.test", "reason": "paused"},
                        {"url": "https://clip.test", "reason": "new"},
                    ]
                },
                "inventory": [
                    site("money"),
                    site("rest", kind="showcase"),
                    site("api", kind="product-cell"),
                    site("gone", status="archived"),
                    site("friend"),
                    site("same-code", repo="o/rest"),
                    site("two-names", frontend_urls=["https://rest.acme.test"]),
                ],
            },
        }
        self.set(lambda d: d["systems"].update({"friend": "internal"}))
        with (
            mock.patch.object(whole, "registry", lists.get),
            mock.patch.object(whole.subprocess, "run"),
        ):
            self.assertEqual(whole.sync(), ([], ["money", "clip-test"]))
            self.set(lambda d: d["systems"].update({"clip-test": "internal"}))
            self.assertIn("system:money", [g["key"] for g in whole.gaps(whole.load())])
            self.set(lambda d: d["systems"].update({"money": "product:money"}))
            self.assertEqual(whole.sync(), (["brand money", "profile money"], []))
            self.assertEqual(whole.sync(), ([], []))
            self.set(lambda d: d["profiles"]["money"].update(also=None))
            lists["interface-coverage.yaml"]["inventory"] += [
                site("money-tools", url="https://money.acme.test/tools"),
                site("one", url="https://api.test", frontend_urls=["https://one.test"]),
                site("two"),
            ]
            self.set(
                lambda d: d["systems"].update(one="product:pair", two="product:pair")
            )
            self.assertEqual(whole.sync()[1], ["money-tools"])
            pair = whole.load()["profiles"]["pair"]
            self.assertEqual(
                (pair["url"], pair["also"]),
                ("https://one.test", ["https://two.acme.test"]),
            )
            lists["online-systems.yaml"]["systems"].append(
                {"id": "x", "status": "archived", "url": "https://money.acme.test"}
            )
            lists["interface-coverage.yaml"]["inventory"][0]["status"] = "archived"
            more = site("money-two", frontend_urls=["https://two-money.test"])
            lists["interface-coverage.yaml"]["inventory"].append(
                {**more, "url": "https://one.test"}  # its backend is a page we know
            )
            self.set(lambda d: d["systems"].update({"money-two": "product:money"}))
            whole.sync()  # one address ended, another began: still alive
            money = whole.load()["profiles"]["money"]
            self.assertEqual(money["also"], ["https://two-money.test"])
            lists["interface-coverage.yaml"]["inventory"][-1]["status"] = "archived"
            whole.sync()
            self.assertEqual(whole.load()["profiles"]["money"]["life"], "retired")
        data = whole.load()
        self.assertEqual(data["profiles"]["money"]["url"], "https://money.acme.test")
        self.assertEqual(data["brands"]["money"]["kind"], "product")

    def test_sync(self):
        self.set(
            lambda d: d["profiles"]["shop"].update(
                own={"status": "claimed", "evidence": "seen", "by": "look"}
            )
        )
        lists = {
            "vercel-projects.yaml": {
                "projects": [
                    {"url": "https://acme.test", "repository": "o/site"},
                    {"url": "https://tool.acme.test", "repository": "o/tool"},
                    {"url": "https://law.agency.acme.test", "repository": "o/law"},
                    {
                        "url": "https://old.acme.test",
                        "repository": "o/old",
                        "status": "archived",
                    },
                ]
            },
            "online-systems.yaml": {
                "systems": [
                    {
                        "id": "shop-api",
                        "kind": "service",
                        "status": "online",
                        "url": "https://shop.acme.test",
                    },
                    {
                        "id": "fresh",
                        "kind": "service",
                        "status": "online",
                        "url": "https://fresh.test",
                    },
                    {
                        "id": "cell",
                        "kind": "cell",
                        "status": "online",
                        "url": "https://cell.test",
                    },
                ]
            },
        }
        self.set(lambda d: d["systems"].update({"shop-api": "product:shop"}))
        with (
            mock.patch.object(whole, "registry", lists.get),
            mock.patch.object(whole.subprocess, "run"),
        ):
            new, left = whole.sync()
            self.assertEqual(whole.sync()[0], [])
        self.assertEqual(
            new,
            ["brand tool", "brand agency-law", "profile tool", "profile agency-law"],
        )
        self.assertEqual(left, ["fresh"])
        data = whole.load()
        self.assertEqual(data["profiles"]["tool"]["own"]["status"], "verified")
        self.assertEqual(data["profiles"]["shop"]["own"]["evidence"], "seen")
        self.assertEqual(data["brands"]["agency-law"]["kind"], "agency")
        self.assertIn("system:fresh", {g["key"] for g in whole.gaps(data)})

    def test_opportunities(self):
        rows = whole.opps(whole.load())
        self.assertEqual(
            [(r["id"], r["score"]) for r in rows], [("hunt", 100), ("half", None)]
        )
        self.assertEqual(whole.metrics(whole.load())["opportunity_coverage"], 0)
        whole.opp_change("hunt", ["state=approval", "cost=1"])
        self.assertEqual(whole.opp_score(whole.load()["opportunities"]["hunt"]), 92)
        self.assertEqual(whole.metrics(whole.load())["opportunity_coverage"], 50)
        for words in (["state=maybe"], ["risk=9"]):
            with self.assertRaises(SystemExit):
                whole.opp_change("hunt", words)

    def test_a_purpose_decides_what_is_missing(self):
        def keys():
            return {g["key"] for g in whole.gaps(whole.load())}

        everything = [f"{i}=missing" for i in pr.SOCIAL]
        pr.mark("ann-x", [*everything, "banner=have"])
        before = {k for k in keys() if not k.startswith("ann-x")}
        self.assertIn("ann-x:recent_post", keys())
        whole.set_purpose("ann-x", "professional")
        self.assertNotIn("ann-x:recent_post", keys())
        self.assertIn("ann-x:bio", keys())
        whole.set_purpose("ann-x", "commercial")
        self.assertIn("ann-x:recent_post", keys())
        for purpose in pr.UNSCORED:
            whole.set_purpose("ann-x", purpose)
            data = whole.load()
            row = pr.audit(data["profiles"]["ann-x"])
            self.assertEqual((row["score"], row["missing"], row["of"]), (None, [], 0))
            self.assertFalse([k for k in keys() if "ann-x" in k], purpose)
            self.assertFalse([e for e in self.edges() if "ann-x" in e], purpose)
            self.assertEqual(before, keys(), "the others are judged as before")
        self.assertEqual(whole.status(data, "ann-x"), "complete")
        self.assertEqual(whole.metrics(data)["purposes"]["academic"], 1)
        whole.set_purpose("ann-x", "none")
        self.assertIn("ann-x:recent_post", keys())

    def test_an_art_account_still_tells_whose_it_is(self):
        whole.set_purpose("same-name", "artistic")
        self.assertIn("same-name:own", {g["key"] for g in whole.gaps(whole.load())})
        whole.set_purpose("same-name", "personal")
        data = whole.load()
        self.assertNotIn("same-name:own", {g["key"] for g in whole.gaps(data)})
        self.assertNotIn("same-name", whole.live(data))
        self.assertEqual(whole.status(data, "same-name"), "not-applicable")

    def test_a_personal_page_is_not_read(self):
        self.set(
            lambda d: d["profiles"].update(
                me={
                    "platform": "github",
                    "brand": "ann",
                    "url": "https://github.com/ann",
                    "items": {},
                    "purpose": "personal",
                }
            )
        )
        read = mock.Mock(return_value={})
        with mock.patch.dict(pr.CHECKS, dict.fromkeys(pr.CHECKS, read)):
            done, _ = pr.check()
        self.assertNotIn("me", done)
        self.assertIn("website", done)
        with self.assertRaises(SystemExit):
            pr.check(["me"])

    def test_a_link_to_a_personal_page_is_not_opened(self):
        url = whole.load()["profiles"]["ann-x"]["url"]
        self.set(lambda d: d["profiles"]["website"].update(out=[url]))
        opened = mock.Mock(return_value=("broken", "404"))
        with mock.patch.object(whole, "open_in_time", opened):
            self.assertEqual([u for u, _, _ in whole.check_links(True)], [url])
            whole.set_purpose("ann-x", "personal")
            opened.reset_mock()
            self.assertEqual(whole.check_links(True), [])
        opened.assert_not_called()
        self.assertEqual(whole.metrics(whole.load())["dead_links"], 0)
        whole.set_purpose("ann-x", "none")  # what was known of it is still there
        self.assertEqual(whole.metrics(whole.load())["dead_links"], 1)

    def test_one_spelling_names_one_account(self):
        self.assertEqual(pr.norm("https://github.com./Ann"), "github.com/ann")
        a, b = (
            pr.norm(f"https://scholar.google.com/citations?hl=th&user={u}")
            for u in ("AAA", "BBB")
        )
        self.assertNotEqual(a, b)
        coded = "https://scholar.google.com/citations?user=%41AA"
        self.assertEqual(pr.norm(coded), a)

    def test_an_account_made_personal_during_a_check_is_left_alone(self):
        one = {"platform": "github", "brand": "ann", "items": {}}
        one["url"] = "https://github.com/ann"
        self.set(lambda d: d["profiles"].update(me=one))
        self.addCleanup(pr.PRIVATE.clear)

        def read(p):
            whole.set_purpose("me", "personal")
            return {"bio": ("have", "x"), "links": ["https://a.test"]}

        with mock.patch.dict(pr.CHECKS, {"github": read}):
            pr.check(["me"])
        me = whole.load()["profiles"]["me"]
        self.assertEqual((me["items"], me.get("out")), ({}, None))

    def test_other_spellings_and_hosts_do_not_reach_a_personal_account(self):
        self.assertEqual(pr.norm("https://git%68ub.com/ann"), "github.com/ann")
        with mock.patch.object(pr.subprocess, "run") as run:
            for read in (pr.check_github, pr.check_org):
                with self.assertRaises(ValueError):
                    read({"url": "https://github.example.com/ann"})
        run.assert_not_called()

    def test_dots_in_a_path_are_the_same_page(self):
        for path in ("/x/../ann", "/./ann", "//ann", "/%2e/ann/"):
            self.assertEqual(pr.norm("https://github.com" + path), "github.com/ann")
        self.assertEqual(pr.norm("https://a.test/"), "a.test")

    def test_a_finding_that_rests_on_a_personal_page_is_forgotten(self):
        url = whole.load()["profiles"]["ann-x"]["url"]
        rec = {"state": "have", "note": url, "at": pr.now(), "by": "check"}
        end = {"state": "ok", "why": whole.PRIVATE_END, "at": pr.now(), "to": url}
        other = dict(end, to="https://x.com/somebody")
        named = dict(rec, note="X")

        def work(d):
            d["profiles"]["website"]["items"] = {
                "social": rec,
                "title": dict(rec, note="t"),
            }
            d["links"]["https://old.test"] = end
            d["links"]["https://other.test"] = other
            d["profiles"]["website"]["items"]["contact"] = named
            d["profiles"]["website"]["out"] = [url]

        self.set(work)
        whole.set_purpose("ann-x", "personal")
        got = whole.load()
        self.assertEqual(list(got["profiles"]["website"]["items"]), ["title"])
        self.assertIn("https://old.test", got["links"])
        whole.set_purpose("ann-x", "none")
        self.assertEqual(list(whole.load()["links"]), ["https://other.test"])

    def test_a_record_that_knows_two_addresses_joins_them(self):
        a, b = "https://x.com/a", "https://x.com/b"
        rows = {"a": {"url": a}, "b": {"url": b}, "c": {"url": a, "also": [b]}}
        self.assertEqual(list(pr.accounts({"profiles": rows})), ["a"])
        self.assertEqual(list(pr.accounts({"profiles": rows}, ["b", "a"])), ["a"])
        self.assertEqual(list(pr.accounts({"profiles": rows}, ["b"])), ["b"])

    def test_an_address_is_named_after_its_site(self):
        for url, want in (
            ("https://gone.bandcamp.com/album/x", "bandcamp"),
            ("https://www.artstation.com/ann", "artstation"),
            ("https://github.com/a", "github"),
            ("https://somewhere.test", ""),
        ):
            self.assertEqual(prod_works.place_of(url, ["artstation"]), want)

    def test_two_records_of_one_account_count_once(self):
        def two(d):
            one = {"platform": "x", "brand": "ann", "items": {}}
            d["profiles"] = {
                "a": {**one, "url": "https://x.com/a", "also": ["https://x.com/b"]},
                "b": {**one, "url": "https://x.com/b"},
            }

        self.set(two)
        self.assertEqual(list(pr.accounts(whole.load())), ["a"])
        whole.set_purpose("a,b", "personal")
        self.assertEqual(whole.metrics(whole.load())["purposes"], {"personal": 1})

    def test_a_work_shown_at_an_unknown_account_is_shown_there(self):
        book = self.book()
        book["works"][0]["publications"] = [
            {
                "profile": "gone",
                "url": "https://gone.bandcamp.com/x",
                "seen": "2026-12-27",
            }
        ]
        field = book["works"][0]["disciplines"][0]
        row = next(r for r in prod_works.fields(whole.load(), book) if r["id"] == field)
        got = {p["platform"]: p["state"] for p in row["places"]}
        self.assertEqual(got["bandcamp"], "using")

    def test_a_page_of_a_personal_account_is_private_too(self):
        private = {"youtube.com/@ann"}
        self.assertTrue(pr.is_private("https://youtube.com/@ann/videos", private))
        self.assertFalse(pr.is_private("https://youtube.com/@anna", private))
        own = {"ann.bandcamp.com"}
        self.assertTrue(pr.is_private("https://ann.bandcamp.com/album/x", own))

    def test_a_dead_link_is_remembered_while_its_page_is_paused(self):
        url = "https://gone.test/x"
        self.set(lambda d: d["profiles"]["website"].update(out=[url]))
        dead = mock.Mock(return_value=("broken", "404"))
        with mock.patch.object(whole, "open_in_time", dead):
            whole.check_links(True)
            self.set(lambda d: d["profiles"]["website"].update(life="paused"))
            whole.check_links(True)
        self.assertEqual(whole.load()["links"][url]["state"], "broken")
        self.assertEqual(whole.metrics(whole.load())["dead_links"], 0)

    def test_a_paused_account_is_not_unassessed(self):
        self.set(lambda d: d["profiles"]["ann-x"].update(life="paused"))
        self.book()
        state, who = prod_works.channel(whole.load(), "music", "x")
        self.assertEqual((state, who), ("paused", ["ann-x"]))

    def test_an_old_address_of_a_personal_account_is_no_stranger(self):
        url = "https://github.com/ann-old"
        self.set(lambda d: d["profiles"]["website"].update(out=[url]))
        self.assertEqual(len(whole.strangers(whole.load())), 1)
        with mock.patch.object(pr, "fetch", side_effect=pr.Private):
            whole.check_links(True)
        self.assertEqual(whole.strangers(whole.load()), [])

    def test_profiles_at_one_personal_address_change_together(self):
        url = whole.load()["profiles"]["ann-x"]["url"]
        twin = {"platform": "x", "brand": "ann", "url": url, "items": {}}
        self.set(lambda d: d["profiles"].update(twin=twin))
        with self.assertRaisesRegex(SystemExit, "twin"):
            whole.set_purpose("ann-x", "personal")
        whole.set_purpose("ann-x,twin", "personal")
        self.assertNotIn("twin", whole.live(whole.load()))
        with self.assertRaises(SystemExit):
            whole.set_purpose("ann-x", "none")
        whole.set_purpose("ann-x,twin", "none")
        self.assertIn("twin", whole.live(whole.load()))

    def test_a_link_to_a_personal_page_on_our_site_is_no_way_to_the_site(self):
        page = {"platform": "x", "brand": "ann", "items": {}}
        page.update(url="https://ann.test/me", purpose="personal")

        def work(d):
            d["profiles"].update(me=page)
            d["profiles"]["website"]["url"] = "https://ann.test"
            d["profiles"]["ann-x"]["out"] = ["https://ann.test/me"]

        self.set(work)
        self.assertEqual(whole.goes_to(whole.load(), "ann-x", "website"), "missing")

        def older(d):
            d["profiles"]["ann-x"]["out"] = ["https://ann.test/old"]
            d["links"]["https://ann.test/old"] = {
                "state": "ok",
                "why": whole.PRIVATE_END,
                "at": pr.now(),
            }

        self.set(older)
        self.assertEqual(whole.goes_to(whole.load(), "ann-x", "website"), "missing")

    def test_an_address_made_personal_meanwhile_is_closed_at_once(self):
        self.addCleanup(pr.PRIVATE.clear)
        url = whole.load()["profiles"]["ann-x"]["url"]
        self.assertEqual(pr.outside(url), url)
        whole.set_purpose("ann-x", "personal")
        with self.assertRaises(pr.Private):
            pr.outside(url)

    def test_a_personal_account_is_no_social_link_of_a_site(self):
        self.addCleanup(pr.PRIVATE.clear)
        page = mock.Mock(links=[("https://github.com/ann", "GitHub")], text=[])
        page.drawn.return_value = False
        for private, state in (([], "have"), (["github.com/ann"], "missing")):
            pr.PRIVATE.update(private)
            got = pr.site_leads({"social": 1}, page, "", "https://acme.test")
            self.assertEqual(got["social"][0], state)

    def test_a_page_that_is_gone_shows_no_links(self):
        url = "https://gone.test/x"
        self.set(lambda d: d["profiles"]["ann-x"].update(out=[url]))
        self.assertIn(url, whole.shown(whole.load()))
        self.set(lambda d: d["profiles"]["ann-x"].update(exists="no"))
        self.assertNotIn(url, whole.shown(whole.load()))

    def test_a_paused_account_is_still_counted_by_purpose(self):
        whole.set_purpose("ann-x", "personal")
        self.set(lambda d: d["profiles"]["ann-x"].update(life="paused"))
        self.assertEqual(whole.metrics(whole.load())["purposes"]["personal"], 1)

    def test_a_second_profile_does_not_open_a_personal_page(self):
        def two(d):
            one = {"platform": "github", "brand": "ann", "items": {}}
            one["url"] = "https://github.com/ann"
            d["profiles"].update(me={**one, "purpose": "personal"}, again=dict(one))

        with self.assertRaisesRegex(SystemExit, "again"):
            self.set(two)
        self.assertNotIn("again", whole.load()["profiles"])
        with mock.patch.object(pr, "fetch", side_effect=pr.Private):
            self.assertEqual(whole.open_link("https://a.test")[0], "ok")

    def test_no_way_leads_to_a_personal_page(self):
        def private(d):
            d["profiles"]["ann-x"].update(
                purpose="personal", also=["https://ann.example/me"]
            )
            d["links"]["https://ann.example/me"] = {"state": "broken", "why": "404"}
            d["profiles"]["website"]["out"] = ["https://ann.example/me"]

        self.set(private)
        data = whole.load()
        url = data["profiles"]["ann-x"]["url"]
        self.assertEqual(whole.metrics(data)["dead_links"], 0)
        self.assertEqual(whole.shown(data), {})
        self.addCleanup(pr.PRIVATE.clear)
        pr.keep_private(data)
        with mock.patch.object(pr.socket, "getaddrinfo") as looked_up:
            for address in (url, "https://www.ann.example/me/"):
                self.assertIsNone(pr.reads(address), "not known, so not missing")
                with self.assertRaises(pr.Private):
                    pr.Outside().redirect_request(
                        pr.urllib.request.Request("https://acme.test"),
                        None,
                        302,
                        "",
                        {},
                        address,
                    )
        looked_up.assert_not_called()

    def test_an_art_page_may_link_to_any_account(self):
        self.set(
            lambda d: d["profiles"]["ann-x"].update(out=["https://github.com/other"])
        )
        self.assertEqual(len(whole.strangers(whole.load())), 1)
        whole.set_purpose("ann-x", "artistic")
        self.assertEqual(whole.strangers(whole.load()), [])

    def test_another_address_of_an_account_is_not_a_stranger(self):
        def link(d):
            d["profiles"]["website"]["out"] = ["https://github.com/other"]

        self.set(link)
        self.assertEqual(len(whole.strangers(whole.load())), 1)
        self.set(
            lambda d: d["profiles"]["ann-x"].update(also=["https://github.com/other"])
        )
        self.assertEqual(whole.strangers(whole.load()), [])

    def test_a_check_writes_nothing_an_art_page_is_not_asked(self):
        self.set(
            lambda d: d["profiles"].update(
                art={
                    "platform": "github",
                    "brand": "ann",
                    "url": "https://github.com/art",
                    "items": {},
                    "purpose": "artistic",
                }
            )
        )
        read = mock.Mock(return_value={"bio": ("missing", ""), "links": []})
        with mock.patch.dict(pr.CHECKS, {"github": read}):
            pr.check(["art"])
        p = whole.load()["profiles"]["art"]
        self.assertEqual((p["items"], p["out"]), ({}, []))
        p["items"]["bio"] = {"state": "missing", "note": "old", "at": pr.now()}
        self.assertEqual({i["note"] for i in pr.audit(p)["items"]}, {""})
        self.assertEqual({i["state"] for i in pr.audit(p)["items"]}, {"not-asked"})

    def test_import_refuses_a_bad_purpose_for_an_account_that_has_one(self):
        whole.set_purpose("ann-x", "professional")
        for purpose in ("fun", None):
            with self.assertRaises(SystemExit):
                self.give({"profiles": {"ann-x": {"purpose": purpose}}})
        self.assertEqual(whole.load()["profiles"]["ann-x"]["purpose"], "professional")

    def test_import_refuses_a_purpose_that_makes_no_sense(self):
        for platform, purpose in (
            ("website", "personal"),
            ("x", ["personal"]),
            ("x", "fun"),
        ):
            one = {"platform": platform, "brand": "ann", "purpose": purpose}
            with self.assertRaises(SystemExit):
                self.give({"profiles": {"new-one": one}})
        self.assertNotIn("new-one", whole.load()["profiles"])

    def test_a_purpose_that_makes_no_sense_is_refused(self):
        for name, purpose in (
            ("ann-x", "fun"),
            ("website", "artistic"),
            ("no", "none"),
        ):
            with self.assertRaises(SystemExit):
                whole.set_purpose(name, purpose)

    def book(self, **more):
        """The works file as the business catalog writes it, with made-up works."""
        f = self.root / "catalog" / prod_works.EXPORT
        f.parent.mkdir(parents=True, exist_ok=True)
        works = [
            {
                "id": "song",
                "title": "Song",
                "made_by": "human",
                "disciplines": ["music"],
                "collection": "night",
                "stage": "published",
                "credits": {"line_th": "Ann · ทำเอง"},
                "publications": [
                    {"profile": "ann-x", "url": "https://x.com/ann/1"},
                    {"profile": "gone", "url": "https://gone.test/1"},
                ],
            },
            {
                "id": "loop",
                "title": "Loop",
                "made_by": "ai-generated",
                "disciplines": ["music", "film"],
                "credits": {"line_th": "Ann · สร้างด้วย AI"},
            },
            {
                "id": "clip",
                "title": "Clip",
                "made_by": "third-party",
                "disciplines": ["film"],
                "credits": {"line_th": "งานของผู้อื่น"},
            },
        ]
        f.write_text(
            json.dumps(
                {
                    "disciplines": [
                        {
                            "id": "music",
                            "th": "ดนตรี",
                            "en": "Music",
                            "platforms": ["x", "bandcamp", "hunt"],
                        },
                        {"id": "film", "th": "หนัง", "en": "Film", "platforms": []},
                    ],
                    "collections": [{"id": "night", "title": "Night", "th": "กลางคืน"}],
                    "works": works,
                    **more,
                }
            )
        )
        env = mock.patch.dict(
            os.environ, {"SOLO_BUSINESS_CATALOG_ROOT": str(self.root / "catalog")}
        )
        env.start()
        self.addCleanup(env.stop)
        return prod_works.load()

    def test_a_place_we_do_not_use_is_no_gap(self):
        book = self.book()
        before = {g["key"] for g in whole.gaps(whole.load())}

        def state(place="x"):
            return prod_works.channel(whole.load(), "music", place)[0]

        self.assertEqual(state(), "account")
        whole.set_purpose("ann-x", "personal")
        self.assertEqual(state(), "personal")
        whole.set_purpose("ann-x", "none")
        prod_works.set_disciplines("ann-x", "music,film")
        self.assertEqual(state(), "using")
        whole.set_purpose("ann-x", "personal")
        self.assertEqual(state(), "personal")
        whole.set_purpose("ann-x", "none")
        self.assertEqual(
            pr.audit(whole.load()["profiles"]["ann-x"])["disciplines"],
            ["music", "film"],
        )
        self.assertEqual(state("bandcamp"), "unassessed")
        for said, want in (
            ("later", "known"),
            ("approval", "planned"),
            ("rejected", "not-used"),
        ):
            whole.opp_change("hunt", [f"state={said}"])
            self.assertEqual(state("hunt"), want)
        self.assertEqual({g["key"] for g in whole.gaps(whole.load())}, before)
        music, film = prod_works.fields(whole.load(), book)
        self.assertEqual((music["works"], music["by_hand"]), (2, 1))
        self.assertEqual(music["titles"], {"song": "Song", "loop": "Loop"})
        prod_works.set_disciplines("ann-x", "none")
        shown = prod_works.fields(whole.load(), book)[0]["places"][0]
        self.assertEqual((shown["state"], shown["profiles"]), ("using", ["ann-x"]))
        self.assertEqual((film["works"], film["by_others"]), (1, 1))
        prod_works.set_disciplines("ann-x", "none")
        self.assertEqual(state(), "account")
        for words in ("magic", "music,"):
            with self.assertRaises(SystemExit):
                prod_works.set_disciplines("ann-x", words)

    def test_a_work_says_how_it_was_made_and_where_it_is(self):
        book, data = self.book(), whole.load()
        song = prod_works.works(data, book, collection="night")
        self.assertEqual([w["id"] for w in song], ["song"])
        self.assertEqual(song[0]["credit"], "Ann · ทำเอง")
        self.assertEqual([p["known"] for p in song[0]["shown"]], [True, False])
        both = prod_works.works(data, book, discipline="film", made="ai-generated")
        self.assertEqual([w["id"] for w in both], ["loop"])
        film = prod_works.works(data, book, discipline="film")
        self.assertEqual([w["id"] for w in film], ["loop"], "not the work by others")
        others = prod_works.works(data, book, made="third-party")
        self.assertEqual([w["id"] for w in others], ["clip"])

    def test_a_place_the_list_lacks_is_shown_when_it_is_used(self):
        book = self.book()
        self.assertEqual(prod_works.fields(whole.load(), book)[1]["places"], [])
        prod_works.set_disciplines("ann-x", "film")
        film = prod_works.fields(whole.load(), book)[1]["places"]
        self.assertEqual([(p["platform"], p["state"]) for p in film], [("x", "using")])
        prod_works.set_disciplines("website", "film")
        film = prod_works.fields(whole.load(), book)[1]["places"]
        self.assertEqual([p["platform"] for p in film], ["website", "x"])
        prod_works.set_disciplines("website", "none")
        whole.set_purpose("ann-x", "personal")
        film = prod_works.fields(whole.load(), book)[1]["places"]
        self.assertEqual([p["state"] for p in film], ["personal"])

    def test_a_credit_never_goes_without_how_it_was_made(self):
        book = self.book()
        book["works"][1]["credits"] = {"line_th": "Ann"}
        loop = prod_works.works(whole.load(), book, made="ai-generated")
        self.assertEqual(loop[0]["credit"], "Ann · สร้างด้วย AI")

    def test_no_works_file_is_said(self):
        self.assertTrue(self.book(disciplines=[])["why"])
        for words in ("not json", "[]"):
            (self.root / "catalog" / prod_works.EXPORT).write_text(words)
            self.assertTrue(prod_works.load()["why"])
        with self.assertRaises(SystemExit):
            prod_works.run("works", [])

    def test_every_new_place_has_items(self):
        for key in ("artstation", "orcid", "world-anvil", "steam"):
            self.assertTrue(pr.PLATFORMS[key][1])
        with self.assertRaises(SystemExit):
            self.give(
                {"profiles": {"n": {"platform": "x", "brand": "ann", "disciplines": 1}}}
            )

    def test_a_task_covers_its_group(self):
        pr.mark("shop", ["pricing=missing"])
        self.assertEqual(whole.metrics(whole.load())["gaps_with_task"], 0)
        whole.set_task("site-shop", "#12")
        g = next(g for g in whole.gaps(whole.load()) if g["key"] == "shop:pricing")
        self.assertEqual((g["task"], g["approval"]), (12, False))
        with self.assertRaises(SystemExit):
            whole.set_task("nothing-here", "12")

    def test_the_first_watch_is_quiet_and_the_next_tells_what_is_new(self):
        with (
            mock.patch.object(whole, "sync", return_value=([], [])),
            mock.patch.object(pr, "check", return_value=([], [])),
            mock.patch.object(whole, "check_links", return_value=[]),
        ):
            self.assertEqual(whole.watch(), [])
            pr.mark("shop", ["pricing=missing"])
            self.assertEqual([g["key"] for g in whole.watch()], ["shop:pricing"])
            self.assertEqual(whole.watch(), [])
            with (
                mock.patch.object(prod_updates, "run") as run,
                mock.patch.dict(os.environ, {"PROD_UPDATES": ""}),
            ):
                whole.watch()
            run.assert_called_once_with()
        self.assertEqual(len(whole.history().read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
