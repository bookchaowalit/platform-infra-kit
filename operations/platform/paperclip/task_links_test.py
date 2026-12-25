"""python3 -m unittest task_links_test   (made-up data only, no network)"""

import re
import subprocess
import unittest
from unittest import mock

import task_links as t

PR = "https://github.com/bookchaowalit/demo/pull/7"
SESSION = "https://claude.ai/code/session_01Abc"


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

    def pr(self, url):
        self.asked += 1
        return self.state

    def go(self, runs, task=None, apply=True):
        rows = [(task or {"number": 1}, "c1"), ({"number": 2}, "c2")]
        return t.sync_links(self.board, rows, runs, self.pr, apply)

    def test_both_links_then_nothing_until_something_changes(self):
        self.assertEqual(self.go([run()])["written"], 2)
        got = {p["type"]: p for p in self.board.products.values()}
        self.assertEqual(got["pull_request"]["url"], PR)
        self.assertEqual(got["pull_request"]["status"], "ready_for_review")
        self.assertEqual(got["preview_url"]["url"], SESSION)
        self.assertEqual({p["card"] for p in got.values()}, {"c1"})
        self.assertEqual((self.go([run()])["right"], self.board.writes), (2, 2))
        self.state = "merged"
        self.assertEqual(self.go([run()])["written"], 1)
        self.assertEqual(len(self.board.products), 2)  # changed in place
        asked = self.asked
        self.go([run()])
        self.assertEqual(self.asked, asked)  # merged is final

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
        self.assertEqual(kinds, ["pull_request"])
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
        self.assertEqual(t.runs_by_task([run(host="mac")]), {})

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
        self.assertEqual((out["left"], self.board.writes), (2, 0))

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
            self.assertEqual((out["written"], self.board.writes), (0, 0))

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
        self.assertEqual((out["written"], out["later"], self.board.writes), (1, 1, 1))

    def test_a_look_writes_nothing(self):
        self.assertEqual(self.go([run()], apply=False)["written"], 2)
        self.assertEqual(self.board.writes, 0)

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


if __name__ == "__main__":
    unittest.main()
