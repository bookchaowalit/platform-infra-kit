"""python3 -m unittest task_links_test   (made-up data only, no network)"""

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import task_links as t

PR = "https://github.com/bookchaowalit/demo/pull/7"
SESSION = "https://claude.ai/code/session_01Abc"
CHAT = "https://openbot.run/app?chat=server-1&chatAgent=agent-1"


def run(number=1, **more):
    return {
        "run_id": "wsl-1",
        "kind": "targeted",
        "host": "wsl",
        "host_label": "WSL",
        "task_number": number,
        "branch": f"agents/task-t{number}",
        "phase": "ended",
        "state": "waiting_ci",
        "outcome": "pr_opened",
        "pr": PR,
        "remote": {"url": SESSION},
        "ended": 1766720700,
        "last_activity": 1766720640,
        **more,
    }


class Board:
    def __init__(self):
        self.products, self.writes = {}, 0

    def __call__(self, method, path, body=None):
        parts = path.split("/")
        if method == "GET":
            return [p for p in self.products.values() if p["card"] == parts[2]]
        self.writes += 1
        key = parts[2] if method == "PATCH" else str(len(self.products))
        if method == "POST":
            self.products[key] = {"id": key, "card": parts[2]}
        self.products[key].update(body)
        return self.products[key]


class LinksTest(unittest.TestCase):
    def setUp(self):
        self.board, self.state, self.asked = Board(), "ready_for_review", 0
        self.words = "checks passed · commit abc"

    def pr(self, url):
        self.asked += 1
        return self.state and {"status": self.state, "words": self.words}

    def go(self, runs, task=None, apply=True):
        rows = [(task or {"number": 1}, "c1"), ({"number": 2}, "c2")]
        return t.sync_links(self.board, rows, runs, self.pr, apply)

    def test_both_links_then_nothing_until_something_changes(self):
        self.assertEqual(self.go([run()])["written"], 3)
        got = {p["type"]: p for p in self.board.products.values()}
        self.assertEqual(got["pull_request"]["url"], PR)
        self.assertEqual(got["pull_request"]["status"], "ready_for_review")
        self.assertEqual(got["preview_url"]["url"], SESSION)
        self.assertEqual({p["card"] for p in got.values()}, {"c1"})
        self.assertEqual((self.go([run()])["right"], self.board.writes), (3, 3))
        self.state = "merged"
        self.assertEqual(self.go([run()])["written"], 1)
        self.assertEqual(len(self.board.products), 3)  # changed in place
        asked = self.asked
        self.go([run()])
        self.assertEqual(self.asked, asked)  # merged is final

    def test_a_change_of_the_checks_alone_reaches_the_card(self):
        self.words = "checks running · commit abc"
        self.go([run()])
        self.words = "checks passed · commit abc"
        self.assertEqual(self.go([run()])["written"], 1)
        self.assertEqual(self.go([run()])["written"], 0)
        titles = [p.get("title") for p in self.board.products.values()]
        self.assertIn("bookchaowalit/demo#7 · checks passed · commit abc", titles)

    def test_a_pull_request_merged_while_its_checks_ran_is_asked_until_they_end(self):
        self.state, self.words = "merged", "checks running · commit abc"
        self.go([run()])
        self.words = "checks passed · commit abc"
        self.assertEqual(self.go([run()])["written"], 1)
        self.asked = 0
        self.assertEqual((self.go([run()])["written"], self.asked), (0, 0))

    def test_a_merged_card_from_before_the_checks_is_asked_about_once(self):
        self.state = "merged"
        self.go([run()])
        product = next(
            p for p in self.board.products.values() if p["type"] == "pull_request"
        )
        product["title"], product["summary"] = "bookchaowalit/demo#7", "mine"
        self.asked = 0
        self.assertEqual(self.go([run()])["written"], 1)
        self.go([run()])
        self.assertEqual((self.asked, product["summary"]), (1, "mine"))
        self.assertTrue(product["title"].endswith(self.words))

    def test_what_github_says_in_the_words_of_the_card(self):
        def said(**more):
            now = {
                "state": "OPEN",
                "isDraft": False,
                "reviewDecision": "",
                "headRefOid": "abcdef0123",
                "statusCheckRollup": [
                    {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"},
                    {"context": "site", "state": "SUCCESS"},
                ],
                **more,
            }
            got = t.pull_request(
                PR,
                lambda *a, **k: subprocess.CompletedProcess(a, 0, json.dumps(now), ""),
            )
            return got and tuple(
                got[k] for k in ("status", "reviewState", "healthStatus", "words")
            )

        end = " · no review on GitHub · commit abcdef0"
        self.assertEqual(
            said(), ("ready_for_review", "none", "healthy", "checks passed" + end)
        )
        failed = [
            {"name": n, "status": "COMPLETED", "conclusion": "FAILURE"} for n in "dcba"
        ]
        self.assertEqual(
            said(statusCheckRollup=failed)[2:],
            ("unhealthy", "checks failed: a, b, c and 1 more" + end),
        )
        for row in (
            {"name": "x", "status": "IN_PROGRESS", "conclusion": ""},
            {"context": "x", "state": "PENDING"},
        ):
            self.assertEqual(
                said(statusCheckRollup=[row])[2:], ("unknown", "checks running" + end)
            )
        self.assertEqual(said(statusCheckRollup=[])[2:], ("unknown", "no checks" + end))
        self.assertEqual(said(reviewDecision="APPROVED")[:2], ("approved", "approved"))
        self.assertEqual(
            said(reviewDecision="CHANGES_REQUESTED")[:2],
            ("changes_requested", "changes_requested"),
        )
        self.assertEqual(
            said(reviewDecision="REVIEW_REQUIRED")[:2], ("ready_for_review", "none")
        )
        self.assertEqual(said(isDraft=True, reviewDecision="APPROVED")[0], "draft")
        self.assertEqual(
            said(state="MERGED", reviewDecision="APPROVED")[:2], ("merged", "approved")
        )
        self.assertIsNone(said(state="NEW"))

    def test_a_newer_run_replaces_the_session(self):
        self.go([run()])
        newer = run(
            None,
            branch="agents/task-t1",
            kind="fix",
            phase="working",
            state="working",
            outcome="",
            remote={"url": SESSION + "x"},
        )
        self.go([newer, run()])
        got = [p for p in self.board.products.values() if p["type"] == "preview_url"]
        self.assertEqual(
            [(p["url"], p["status"]) for p in got], [(SESSION + "x", "active")]
        )

    def test_a_newest_run_without_a_session_shows_no_older_one_as_present(self):
        self.go([run(remote={}), run()])
        kinds = [p["type"] for p in self.board.products.values()]
        self.assertEqual(sorted(kinds), ["pull_request", "runtime_service"])
        self.go([run()])
        self.go([run(remote={}), run()])
        got = [p for p in self.board.products.values() if p["type"] == "preview_url"]
        self.assertEqual([p["status"] for p in got], ["archived"])

    def test_an_unread_pull_request_leaves_the_card_as_it_is(self):
        self.go([run()])
        product = next(
            p for p in self.board.products.values() if p["type"] == "pull_request"
        )
        product["summary"], self.state = "mine", None
        self.go([run()])
        self.assertEqual(product["summary"], "mine")
        self.state = "merged"
        self.go([run()])
        self.assertEqual((product["summary"], product["status"]), ("mine", "merged"))
        self.assertEqual(t.runs_by_task([run(host="elsewhere")]), {})

    def test_every_pull_request_gets_its_turn(self):
        many = t.MAX_ASKED + 5
        tasks = [
            ({"number": n, "external_url": PR + str(n)}, str(n)) for n in range(many)
        ]
        seen = set()
        for turn in range(9):
            t.sync_links(
                self.board, tasks, [], lambda url: seen.add(url), True, turn=turn
            )
        self.assertEqual(len(seen), many)

    def test_a_run_whose_process_is_gone_is_not_active(self):
        gone = run(phase="working", state="unknown", outcome="")
        self.assertEqual(t.session_of([gone])["status"], "archived")

    def test_slow_answers_stop_the_asking(self):
        rows = [({"number": n, "external_url": PR + str(n)}, str(n)) for n in range(9)]
        clock = iter(range(0, 9000, 50))
        with mock.patch.object(t.time, "monotonic", lambda: next(clock)):
            out = t.sync_links(self.board, rows, [], lambda url: None, True)
        self.assertEqual((out["unread"], out["later"]), (2, 7))

    def test_a_card_that_is_not_ours_now_is_left(self):
        rows = [({"number": 1}, "c1")]
        out = t.sync_links(
            self.board, rows, [run()], self.pr, True, lambda task, card: False
        )
        self.assertEqual((out["left"], self.board.writes), (3, 0))

    def test_what_cannot_be_read_is_not_guessed(self):
        self.state = None
        out = self.go(None, {"number": 1, "external_url": PR})
        self.assertEqual((out["written"], out["unread"]), (0, 1))
        self.assertIn("could not be read", out["problem"])
        self.state = "merged"
        self.go(None, {"number": 1, "external_url": PR})
        self.assertEqual(self.board.writes, 1)

    def test_only_our_links(self):
        for url in ("https://evil.example/x", "https://github.com/other/demo/pull/1"):
            out = self.go(
                [run(pr=url, remote={"url": url}), "damaged"],
                {"number": 1, "external_url": url},
            )
            kinds = {p["type"] for p in self.board.products.values()}
            self.assertEqual((out["unread"], kinds), (0, {"runtime_service"}))
            self.assertNotIn(url, json.dumps(self.board.products))

    def test_a_repository_whose_name_stays_out(self):
        rows = [({"number": 1}, "c1")]
        words = re.compile("demo")
        t.sync_links(self.board, rows, [run()], self.pr, True, exclude=words)
        self.assertEqual((self.board.writes, self.asked), (0, 0))
        other = [({"number": 1, "external_url": PR.replace("demo", "open")}, "c1")]
        t.sync_links(self.board, other, [run()], self.pr, True, exclude=words)
        self.assertEqual(self.board.writes, 0)  # also when only its run is there

    def test_the_limit_of_the_run_holds_for_links(self):
        out = t.sync_links(
            self.board, [({"number": 1}, "c1")], [run()], self.pr, True, limit=1
        )
        self.assertEqual((out["written"], out["later"], self.board.writes), (1, 2, 1))

    def test_a_look_writes_nothing(self):
        self.assertEqual(self.go([run()], apply=False)["written"], 3)
        self.assertEqual(self.board.writes, 0)

    def test_is_the_ai_still_at_work(self):
        def said(**more):
            got = t.agent_of([run(**{"phase": "working", "outcome": "", **more})])
            return got["title"], got["status"], got["healthStatus"]

        seen = "last sign 26 Dec 10:44"
        self.assertEqual(
            said(state="working"), (f"AI working · {seen} · WSL", "active", "healthy")
        )
        self.assertEqual(
            said(state="stale"), (f"AI is quiet · {seen} · WSL", "active", "unhealthy")
        )
        # the job around it goes on: a quiet one shows when the AI itself did something
        job = {"last_seen": 1.0}
        self.assertIn(seen, said(state="stale", progress=job)[0])
        self.assertIn("01 Jan 07:00", said(state="working", progress=job)[0])
        self.assertEqual(
            said(state="unknown", host="mac", host_label="Mac mini"),
            (
                f"AI: not known if it still works · {seen} · Mac mini",
                "archived",
                "unknown",
            ),
        )
        self.assertEqual(
            said(phase="ended", outcome="pr_opened"),
            ("AI finished: pr_opened · 26 Dec 10:45 · WSL", "archived", "unknown"),
        )
        self.assertEqual(said(phase="ended", outcome="failed")[1], "failed")
        self.assertIn(
            "last sign ?", said(state="queued", last_activity=None, created=None)[0]
        )
        self.assertIsNone(t.agent_of([]))

    def test_a_sign_of_life_moves_and_a_quiet_card_is_not_written(self):
        going = {"phase": "working", "state": "working", "outcome": "", "pr": None}
        self.go([run(**going)])
        self.assertEqual(self.go([run(**going)])["written"], 0)
        later = self.go([run(**going, last_activity=1766720940)])
        self.assertEqual(later["written"], 1)

    def test_a_run_on_the_mac_counts_and_the_newest_wins(self):
        mac = run(host="mac", host_label="Mac mini", phase="working", state="working")
        self.go([mac, run()])
        titles = " ".join(str(p.get("title")) for p in self.board.products.values())
        self.assertIn("AI working", titles)
        self.assertIn("Mac mini", titles)
        self.assertNotIn("AI finished", titles)

    def test_the_way_to_openbot(self):
        rows = [
            ({"number": 1, "tags": ["agent:claude"], "status": "todo"}, "c1"),
            ({"number": 2, "tags": ["agent:claude"], "status": "done"}, "c2"),
            ({"number": 3, "tags": [], "status": "todo"}, "c3"),
        ]

        def go(link):
            return t.sync_links(self.board, rows, [], self.pr, True, openbot=link)

        self.assertEqual(go(None)["written"], 0)
        for bad in (
            "openbot://chat/a/b",
            "https://evil.example/app?chat=a&chatAgent=b",
        ):
            out = go(bad)
            self.assertEqual(out["written"], 0)
            self.assertIn("no OpenBot chat link", out["problem"])
        self.assertEqual((go(CHAT)["written"], go(CHAT)["written"]), (1, 0))
        (got,) = self.board.products.values()
        self.assertEqual((got["card"], got["url"]), ("c1", CHAT))
        self.assertIn("ไม่ได้เปิดตรงไปที่งานนี้", got["title"])

    def test_the_session_and_the_chat_have_the_same_type_and_stay_apart(self):
        rows = [({"number": 1}, "c1")]
        for _ in range(2):
            out = t.sync_links(self.board, rows, [run()], self.pr, True, openbot=CHAT)
        self.assertEqual((out["written"], out["right"]), (0, 4))
        urls = {
            p["externalId"]: p.get("url")
            for p in self.board.products.values()
            if p["type"] == "preview_url"
        }
        self.assertEqual(
            urls, {"empire-task-session": SESSION, "empire-task-openbot": CHAT}
        )

    def test_a_product_of_somebody_else_stays(self):
        mine = {
            "id": "z",
            "card": "c1",
            "type": "pull_request",
            "externalId": "other",
            "url": "u",
        }
        self.board.products["z"] = dict(mine)
        self.go([run()])
        self.assertEqual(self.board.products["z"], mine)

    def test_readers_say_none_when_there_is_no_answer(self):
        def bad(*a, **k):
            return subprocess.CompletedProcess(a, 1, "", "no")

        self.assertIsNone(t.pull_request(PR, bad))
        self.assertIsNone(t.read_runs(bad))

    def test_the_line_of_a_run_on_the_mac_is_made_here(self):
        far = {**run(repo="o/r"), "host": "mac", "phase": "working", "state": "stale"}
        with tempfile.TemporaryDirectory() as tmp:
            hub = Path(tmp) / "run_records.py"
            hub.write_text(
                "import re, pathlib, types\nRUN_ID = re.compile('x')\n"
                "root = lambda: pathlib.Path('/nowhere')\n"
                "listing = lambda *a, **k: {'runs': []}\n"
                f"mac_runs = lambda: [{far!r}, {{**{far!r}, 'plan': ''}}]\n"
                "st = types.SimpleNamespace(\n"
                "    progress=lambda r, s: None if 'plan' in r else {'last_seen': 5},\n"
                "    headline=lambda r, p: 'step 2')\n"
            )
            with mock.patch.object(t, "RECORDS", hub):
                rows = t.read_runs()
        self.assertIn(" · step 2 · ", t.agent_of(rows[:1])["title"])
        self.assertNotIn("headline", rows[1])  # (one without steps)


if __name__ == "__main__":
    unittest.main()
