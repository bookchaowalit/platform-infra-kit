"""Tests for prod_updates: only a new sentence about an end, a price or terms is news, and only once; a page
whose site refuses programs is never opened; nothing counts as working before it was read. No network,
made-up names. Standard library only.

  python3 operations/production/wsl/prod_updates_test.py
"""

import json
import pathlib
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_hub as hub
import prod_presence as pr
import prod_updates as u

REGISTRY = """# Registry
| Platform / service | Group | Evidence state | Account ref | Source | Queue |
|---|---|---|---|---|---|
| Acme | Work | CONFIRMED_RECORD | ACC-0001 | secret evidence | registered watch |
| Shut Shop | Work | INFERRED | — | x | verify first |
| Nobody | Work | UNKNOWN | — | x | verify first |
| Quiet | Work | PLANNED | — | x | verify first |

after
"""
HEAD = """## 3
| No. | Platform | Type | Link or result | Format | Automated access or rate limit | Check interval and reason |
|---|---|---|---|---|---|---|
"""
ROWS = """| 1 | Acme | changelog | https://acme.test/changes (seen) | web | not stated | Weekly; often |
| 1 | Acme | deprecations | https://acme.test/changes | web | not stated | Daily; dates |
| 1 | Acme | fees | https://acme.test/prices | web | not stated | Monthly; can change |
| 1 | Acme | status | https://status.acme-up.test/feed.atom | Atom | not stated | Daily; outages |
| 1 | Acme | terms | refused (acme.test/terms 403) | - | - | By hand |
| 2 | Shut Shop | terms | https://www.shut.test/terms | web | Scraping without written consent banned | Monthly; x |
| 2 | Shut Shop | changelog | https://news.shut.test/ | web | not stated | Weekly; x |
| 4 | Quiet | fees, terms | searched, none | - | - | Quarterly; x |
"""
FILL = "<p>" + "Words that say nothing of note. " * 20 + "</p>"
FEED = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Up</title>
<entry><title>Slow pages</title><summary>Fixed</summary></entry>%s</feed>"""


def page(*lines):
    text = "".join(f"<p>{x}</p>" for x in lines)
    return (
        f"<html><head><title>t</title></head><body>{FILL}{text}</body></html>".encode()
    )


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        self.day = "2027-01-01"
        for target, name, value in (
            (hub, "STATE", root / "state"),
            (u, "KNOWLEDGE", root / "kb"),
            (pr, "now", lambda: f"{self.day}T08:00:00+07:00"),
        ):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.write(u.REGISTRY, REGISTRY)
        self.write(u.SOURCES, HEAD + ROWS)
        self.asked, self.told, self.naps = [], [], []
        self.delivers = True
        self.web = {
            "https://acme.test/changes": page("Version 2 is out"),
            "https://acme.test/prices": page("Plan A costs $10"),
            "https://status.acme-up.test/feed.atom": FEED % b"",
        }

    def write(self, name, text):
        f = u.KNOWLEDGE / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def fetch(self, url, limit=0, allow=None):
        self.asked.append(url)
        got = self.web.get(url)
        if isinstance(got, str):  # sent on to another address
            allow(got)
            return self.fetch(got)
        if isinstance(got, Exception):
            raise got
        if got is None:
            raise self.http(404, url)
        kind = "application/atom+xml" if url.endswith("atom") else "text/html"
        return ("text/plain" if url.endswith("robots.txt") else kind), got, url

    @staticmethod
    def http(code, url="https://acme.test/changes"):
        return urllib.error.HTTPError(url, code, "x", {}, None)

    def run_on(self, day):
        self.day = day
        self.asked.clear()
        return u.run(
            fetch=self.fetch,
            tell=lambda text: self.told.append(text) or self.delivers,
            nap=self.naps.append,
        )

    def record(self, url="https://acme.test/changes"):
        return u.load()["pages"][url]

    def test_first_look_tells_nothing_and_then_only_what_is_new_once(self):
        self.web["https://acme.test/changes"] = page("The old API is deprecated")
        self.assertEqual(self.run_on("2027-01-01"), [])
        self.assertEqual(self.record()["outcome"], "first")
        self.assertEqual(self.run_on("2027-01-02"), [])
        self.assertEqual(self.record()["outcome"], "same")
        self.web["https://acme.test/changes"] = page(
            "A new colour", "The old API is deprecated"
        )
        self.assertEqual(self.run_on("2027-01-03"), [])
        self.assertEqual(self.record()["outcome"], "changed")
        self.web["https://acme.test/changes"] = page(
            "The v1 API will be removed in May"
        )
        (one,) = self.run_on("2027-01-04")
        self.assertEqual((one["platform"], one["kind"]), ("Acme", "changelog"))
        self.assertEqual(len(self.told), 1)
        self.assertIn("v1 API will be removed", self.told[0])
        # gone from the page and back again: not news a second time
        self.web["https://acme.test/changes"] = page("Nothing")
        self.run_on("2027-01-05")
        self.web["https://acme.test/changes"] = page(
            "The v1 API will be removed in May"
        )
        self.assertEqual(self.run_on("2027-01-06"), [])
        self.assertEqual(len(self.told), 1)

    def test_a_message_that_was_not_delivered_is_sent_again(self):
        self.run_on("2027-01-01")
        self.web["https://acme.test/changes"] = page("The v1 API is deprecated")
        self.delivers = False
        self.run_on("2027-01-02")
        self.delivers = True
        self.run_on("2027-01-03")
        self.run_on("2027-01-04")
        self.assertEqual(len(self.told), 2)

    def test_one_page_for_two_kinds_is_read_once_and_at_the_shorter_interval(self):
        self.run_on("2027-01-01")
        self.assertEqual(self.asked.count("https://acme.test/changes"), 1)
        self.assertEqual(self.record()["due"], "2027-01-02")
        self.assertEqual(self.record("https://acme.test/prices")["due"], "2027-01-31")
        self.run_on("2027-01-02")
        self.assertNotIn("https://acme.test/prices", self.asked)

    def test_an_amount_is_news_only_on_a_page_of_prices(self):
        self.assertTrue(u.notable("Plan A costs $12", {"fees"}))
        self.assertFalse(u.notable("We raised $12 for trees", {"changelog"}))
        self.assertTrue(u.notable("แจ้งปรับราคาแพ็กเกจ", {"changelog"}))
        self.assertTrue(u.notable("Terms of Service, effective March 1", {"terms"}))
        self.assertFalse(u.notable("All systems are up", {"status"}))

    def test_a_feed_tells_the_new_entry(self):
        self.run_on("2027-01-01")
        self.web["https://status.acme-up.test/feed.atom"] = FEED % (
            b"<entry><title>Flows is being deprecated</title></entry>"
        )
        (one,) = self.run_on("2027-01-02")
        self.assertEqual(
            (one["kind"], one["text"]), ("status", "Flows is being deprecated")
        )
        with self.assertRaises(ValueError):
            u.feed_lines("<!DOCTYPE x [<!ENTITY a 'b'>]><rss/>")

    def test_a_site_that_bans_programs_is_never_opened(self):
        self.run_on("2027-01-01")
        self.assertFalse([x for x in self.asked if "shut.test" in x])
        rows = {r["platform"]: r for r in u.matrix()[0]}
        self.assertEqual(rows["Shut Shop"]["state"], "manual")
        self.assertEqual(rows["Shut Shop"]["kinds"]["changelog"]["state"], "manual")

    def test_robots_txt_is_kept(self):
        self.web["https://acme.test/robots.txt"] = b"User-agent: *\nDisallow: /changes"
        self.run_on("2027-01-01")
        self.assertNotIn("https://acme.test/changes", self.asked)
        self.assertEqual(self.record()["outcome"], "refused")
        self.assertEqual(self.asked.count("https://acme.test/robots.txt"), 1)
        self.web["https://acme.test/robots.txt"] = self.http(500)
        self.run_on("2027-05-01")
        self.assertNotIn("https://acme.test/changes", self.asked)

    def test_failures_wait_longer_and_busy_stops_the_host(self):
        self.web["https://acme.test/changes"] = TimeoutError()
        waits = []
        for _ in range(3):
            self.run_on(self.day)
            waits.append(self.record()["due"])
            self.day = waits[-1]
        self.assertEqual(waits, ["2027-01-02", "2027-01-04", "2027-01-08"])
        self.assertEqual(self.told, [])
        self.web["https://acme.test/changes"] = self.http(429)
        self.web["https://acme.test/prices"] = page("Plan A costs $99")
        self.run_on("2027-02-20")
        self.assertEqual(self.record()["outcome"], "busy")
        self.assertNotIn(
            "https://acme.test/prices",
            self.asked[self.asked.index("https://acme.test/changes") :],
        )

    def test_a_failure_keeps_what_was_known(self):
        self.run_on("2027-01-01")
        good = self.web["https://acme.test/changes"]
        self.web["https://acme.test/changes"] = self.http(503)
        self.run_on("2027-01-02")
        self.assertEqual(self.record()["read"][:10], "2027-01-01")
        self.web["https://acme.test/changes"] = good + page(
            "Old API: end of life in May"
        )
        self.assertEqual(len(self.run_on("2027-01-03")), 1)

    def test_a_page_without_text_is_not_called_working(self):
        self.web["https://acme.test/changes"] = (
            b"<html><body><div id=app></div></body></html>"
        )
        self.run_on("2027-01-01")
        self.assertEqual(self.record()["outcome"], "unreadable")
        acme = u.matrix()[0][0]
        self.assertEqual(acme["kinds"]["changelog"]["state"], "manual")

    def test_every_platform_has_a_state_and_a_reason(self):
        rows, lost = u.matrix()
        self.assertEqual(
            [r["state"] for r in rows],
            ["waiting", "manual", "not-searched", "unsupported"],
        )
        self.assertEqual(lost, [])
        self.run_on("2027-01-01")
        rows, _ = u.matrix()
        self.assertEqual(rows[0]["state"], "verified")
        self.assertEqual(sum(u.counts(rows).values()), 4)
        text = u.table(rows)
        self.assertEqual(len(text.splitlines()), 6)
        self.assertNotIn("secret evidence", text + json.dumps(rows))

    def test_our_account_is_a_separate_question_and_a_personal_one_is_left_alone(self):
        self.write(u.REGISTRY, REGISTRY.replace("Acme", "LinkedIn"))
        pr.change_brand("acme", ["title=Acme"])
        pr.add_profile("acme-in", ["platform=linkedin", "brand=acme"])
        self.assertEqual(u.matrix()[0][0]["account"], "ยังไม่ได้ดู")
        pr.mark("acme-in", ["bio=have"])
        self.assertEqual(u.matrix()[0][0]["account"], "ดูล่าสุด 2027-01-01")
        self.assertEqual(
            u.account([{"purpose": "personal", "items": {"bio": {"at": "2027"}}}]),
            "ไม่ตรวจ (บัญชีส่วนตัว)",
        )

    def test_a_profile_belongs_to_one_row_of_the_registry(self):
        names = ["LINE", "LINE OA", "DEV Community", "Pinterest", "Tumblr"]
        names += ["Spring (creator shop)", "Facebook", "Fastwork", "acme.test"]
        rows = [{"platform": x} for x in names]
        for platform, title, url, want in (
            ("line", "LINE OA @acme", "", "LINE OA"),
            ("devto", "", "", "DEV Community"),
            ("pinterest", "Tumblr", "", "Tumblr"),
            ("pinterest", "", "", "Pinterest"),
            ("shop", "Spring (creator shop)", "", "Spring (creator shop)"),
            ("shop", "Another shop", "", ""),
            ("facebook", "Acme", "", "Facebook"),
            ("facebook", "Pinterest", "", "Facebook"),
            ("facebook", "Pinterest (acme)", "", "Facebook"),
            ("fastwork", "Fastwork (acme)", "", "Fastwork"),
            ("website", "LINE", "https://www.acme.test/", "acme.test"),
            ("website", "", "https://shop.acme.test/", ""),
            ("website", "", None, ""),
        ):
            p = {"platform": platform, "title": title, "url": url}
            self.assertEqual(u.row_of(rows, p), want, (platform, title, url))
        for name, p in (
            ("DEV", {"platform": "devto"}),
            ("", {"platform": "line", "title": "LINE"}),
            ("a-cme.test", {"platform": "website", "url": "https://a-cme.test/"}),
        ):
            rows = [{"platform": x} for x in ("LINE", "acme.test", "DEV", "a-cme.test")]
            self.assertEqual(u.row_of(rows, p), name)

    def test_a_site_is_matched_as_written_before_its_short_form(self):
        rows = [{"platform": x} for x in ("acme.test", "th.acme.test")]
        for host, want in (
            ("th.acme.test", "th.acme.test"),
            ("m.acme.test", "acme.test"),
        ):
            p = {"platform": "website", "url": f"https://{host}/"}
            self.assertEqual(u.row_of(rows, p), want)

    def test_a_link_by_hand_does_not_hide_one_that_is_read(self):
        hand = "| 1 | Acme | changelog | https://acme.test/board | web | not stated | By hand |\n"
        for rows in (ROWS + hand, hand + ROWS):
            self.write(u.SOURCES, HEAD + rows)
            self.run_on("2027-01-01")
            got = u.matrix()[0][0]["kinds"]["changelog"]
            self.assertEqual(
                (got["state"], got["url"]), ("verified", "https://acme.test/changes")
            )

    def test_only_a_site_that_wants_a_contact_is_by_hand_for_it(self):
        for said, want in (
            ("use the API, and send a contact URL or email", True),
            ("Contact email required", True),
            ("You must provide a valid contact email", True),
            ("send no contact email", False),
            ("No contact email required", False),
            ("do not send a contact email", False),
        ):
            self.assertEqual(bool(u.CONTACT.search(said)), want, said)

    def test_a_shop_known_by_its_title_has_an_account_in_the_matrix(self):
        self.write(u.REGISTRY, REGISTRY.replace("Nobody", "Art Store"))
        pr.change_brand("acme", ["title=Acme"])
        pr.add_profile("art", ["platform=shop", "brand=acme", "title=Art Store"])
        got = {r["platform"]: r["account"] for r in u.matrix()[0]}
        self.assertEqual(got["Art Store"], "ยังไม่ได้ดู")
        self.assertEqual(got["Quiet"], "ไม่มีโปรไฟล์ในทะเบียน")

    def test_a_row_that_points_to_section_4_gets_the_links_there(self):
        self.write(
            u.SOURCES,
            HEAD
            + """| 1 | Acme | all six | see section 4 | - | see section 4 | see section 4 |

## 4
| Platform | Type | Link | Format and page date | Opened | Rule on automated access | Interval and reason |
|---|---|---|---|---|---|---|
| Nobody | Fees | [Plans](https://nobody.test/) | Web page | x | None | Weekly; x |
| Acme | Status | [Feed](https://acme-up.test/i.atom) | Atom feed, 2026 | x | Send a contact URL or email | Hourly; x |
| Acme | Changelog | [News](https://acme.test/news) | Web page (RSS feed available separately) | x | None | Weekly; x |
| Acme | Deprecations (API) | [Feed](https://docs.acme.test/end.xml) | RSS feed, 2026 | x | No limit found | Weekly; x |
| Acme | Terms | [Terms](https://acme.test/terms) | Web page | x | Terms restrict automated requests | Monthly; x |
| Acme | Eligibility | [Who](https://who.test/) | Web page | x | Same | Monthly; x |

## 5
| Acme | Fees | [Not a source](https://elsewhere.test/) | Web page | x | None | Weekly; x |
""",
        )
        rows = {r["kind"]: r for r in u.plan()[1]}
        for kind, url, state in (
            ("status", "https://acme-up.test/i.atom", "manual"),
            ("changelog", "https://acme.test/news", "manual"),
            ("terms", "https://acme.test/terms", "manual"),
            ("fees", "", "manual"),  # section 4 has none: it stays as it was
            ("deprecations", "https://docs.acme.test/end.xml", ""),
            ("eligibility", "https://who.test/", "manual"),
        ):
            self.assertEqual((rows[kind]["url"], rows[kind]["state"]), (url, state))
        self.assertIn("ติดต่อ", rows["status"]["why"])

    def test_a_site_that_keeps_asking_to_slow_down_is_read_by_hand(self):
        url = "https://acme.test/prices"
        self.web[url] = self.http(429)
        states = []
        for _ in range(u.BUSY):
            self.run_on(self.day)
            states.append(u.matrix()[0][0]["kinds"]["fees"]["state"])
            self.day = self.record(url)["due"]
        self.assertEqual(states, ["failing", "failing", "manual"])
        self.web[url] = page("Plan A costs $10")
        self.run_on(self.day)  # it is still asked, and counts again when it answers
        self.assertEqual(u.matrix()[0][0]["kinds"]["fees"]["state"], "verified")

    def test_other_failures_do_not_count_as_asking_to_slow_down(self):
        url = "https://acme.test/prices"
        for code in (500, 500, 429):
            self.web[url] = self.http(code)
            self.run_on(self.day)
            self.day = self.record(url)["due"]
        self.assertEqual(u.matrix()[0][0]["kinds"]["fees"]["state"], "failing")

    def test_a_restriction_counts_as_a_rule_not_as_a_note_on_the_schedule(self):
        def row(access, every):
            got = u.source(
                ["1", "A", "terms", "https://a.test/t", "web", access, every]
            )
            return got["state"], got["banned"]

        rule = "Automated requests are restricted to approved clients"
        self.assertEqual(row(rule, "Monthly; x"), ("manual", True))
        note = "Monthly by hand: automation is restricted"
        self.assertEqual(row("not stated", note), ("manual", False))
        free = "Automated requests are not restricted"
        self.assertEqual(row(free, "Monthly; x"), ("", False))

    def test_limits_of_a_run_and_the_dry_run(self):
        many = "".join(
            f"| 1 | Acme | changelog | https://acme.test/{n} | web | not stated | Daily |\n"
            for n in range(9)
        )
        self.write(u.SOURCES, HEAD + many)
        with mock.patch("builtins.print"):
            u.run(dry=True, fetch=self.fetch)
        self.assertEqual((self.asked, u.load()["pages"]), ([], {}))
        self.run_on("2027-01-01")
        self.assertEqual(len([x for x in self.asked if "robots" not in x]), u.A_HOST)
        self.assertEqual(self.naps, [u.GAP] * (u.A_HOST - 1))

    def test_a_name_with_a_note_finds_its_row_unless_two_could_be_meant(self):
        rows = [
            {"platform": x}
            for x in ("Acme (acme.org)", "Shop (buyer)", "Shop (seller)")
        ]
        self.assertEqual(u.registered(rows, "Acme"), "acmeacmeorg")
        self.assertEqual(u.registered(rows, "Shop"), "")

    def test_the_words_of_the_terms_decide(self):
        for text in (
            "Bots and cheat tools banned (s.15)",
            "Monthly hand; bots banned",
            "scraping banned without permission",
            "Terms restrict automated requests",
        ):
            self.assertTrue(u.refused(text), text)
        for text in (
            "harmful bots banned",
            "bot accounts banned except machine accounts",
            "not stated",
            "No restrictions on automated requests",
            "Automated requests are not restricted",
            "unrestricted automated requests",
            "Automated requests are allowed with rate restrictions",
            "Monthly by hand: automation is restricted",  # bars no other page of its site
        ):
            self.assertFalse(u.refused(text), text)
        row = u.source(
            [
                "1",
                "A",
                "terms",
                "https://a.test/t",
                "web",
                "not stated",
                "Monthly hand; x",
            ]
        )
        self.assertEqual(row["state"], "manual")

    def test_last_updated_is_news_only_on_a_page_of_rules(self):
        self.assertTrue(u.notable("Last updated: 1 May 2027", {"terms"}))
        self.assertFalse(
            u.notable("Last updated Dec 28, 2026 at 4:46am UTC", {"status"})
        )

    def test_robots_patterns(self):
        rules = u.rules_for(
            "User-agent: other\nDisallow: /\n\nUser-agent: *\nDisallow: /*.atom$\nDisallow: /a\nAllow: /a/b # x\n"
        )
        for url, may in (
            ("/r.atom", False),
            ("/r.atom?x=1", True),
            ("/a/c", False),
            ("/%61/c", False),
            ("/a/b/c", True),
            ("", True),
        ):
            self.assertEqual(u.allowed(rules, "https://x.test" + url), may, url)
        self.assertFalse(
            u.allowed(
                u.rules_for("User-agent: a\nUser-agent: prod-presence\nDisallow: /"),
                "https://x.test/",
            )
        )

    def test_a_redirect_is_checked_before_it_is_followed(self):
        for to in (
            "https://www.shut.test/x",
            "https://other.test/",
            "https://acme.test:8443/x",
            "https://acme.test/login",
            "https://acme.test/closed",
        ):
            self.web["https://acme.test/robots.txt"] = (
                b"User-agent: *\nDisallow: /closed"
            )
            self.web["https://acme.test/changes"] = to
            self.day = self.record()["due"] if self.asked else self.day
            self.run_on(self.day)
            self.assertNotIn(to, self.asked)
            self.assertEqual(self.record()["outcome"], "refused")

    def test_every_page_with_news_is_told_and_the_same_words_elsewhere_too(self):
        rows = "".join(
            f"| 1 | P{n} | changelog | https://a{n}.test/ | web | not stated | Daily |\n"
            for n in range(14)
        )
        self.write(u.SOURCES, HEAD + rows)
        self.web = {f"https://a{n}.test/": page("x") for n in range(14)}
        self.run_on("2027-01-01")
        self.web = {
            f"https://a{n}.test/": page(
                "The free plan will be removed on May 1", "v1 is deprecated"
            )
            for n in range(14)
        }
        self.assertEqual(len(self.run_on("2027-01-02")), 28)
        self.assertEqual(len(self.told), 3)
        self.assertEqual("".join(self.told).count("v1 is deprecated"), 12)
        self.run_on("2027-01-03")
        self.assertEqual("".join(self.told).count("v1 is deprecated"), 14)
        self.run_on("2027-01-04")
        self.assertEqual(len(self.told), 4)

    def test_what_one_host_gave_is_kept_when_another_breaks_the_run(self):
        self.web["https://acme.test/changes"] = KeyError("a bug")
        with self.assertRaises(KeyError):
            self.run_on("2027-01-01")
        self.assertEqual(
            list(u.load()["pages"]), ["https://status.acme-up.test/feed.atom"]
        )

    def test_a_price_stays_with_its_plan_and_hidden_text_is_not_read(self):
        got = u.lines_of(
            "text/html",
            page("x").replace(
                b"<p>x</p>",
                b"<table><tr><td>Basic</td><td>$10</td></tr></table><div hidden><div>a</div>API removed</div>End",
            ),
        )
        self.assertIn("Basic $10", got)
        self.assertNotIn("API removed", " ".join(got))
        self.assertIn("End", got)

    def test_a_price_card_that_takes_the_price_of_another_is_news(self):
        self.web["https://acme.test/prices"] = page("Basic", "$10", "Pro", "$20")
        self.run_on("2027-01-01")
        self.web["https://acme.test/prices"] = page("Basic", "$20", "Pro", "$20")
        (one,) = self.run_on("2027-02-01")
        self.assertEqual(one["text"], "Basic $20")

    def test_a_robots_file_with_a_byte_order_mark(self):
        self.web["https://acme.test/robots.txt"] = (
            b"\xef\xbb\xbfUser-agent: *\nDisallow: /changes"
        )
        self.run_on("2027-01-01")
        self.assertNotIn("https://acme.test/changes", self.asked)

    def test_a_list_that_cannot_be_read_stops_the_run(self):
        self.write(u.SOURCES, "nothing")
        with self.assertRaises(SystemExit):
            self.run_on("2027-01-01")
        self.assertEqual(self.asked, [])


if __name__ == "__main__":
    unittest.main()
