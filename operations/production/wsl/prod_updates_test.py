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

    def fetch(self, url, limit=0):
        self.asked.append(url)
        got = self.web.get(url)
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

    def test_a_list_that_cannot_be_read_stops_the_run(self):
        self.write(u.SOURCES, "nothing")
        with self.assertRaises(SystemExit):
            self.run_on("2027-01-01")
        self.assertEqual(self.asked, [])


if __name__ == "__main__":
    unittest.main()
