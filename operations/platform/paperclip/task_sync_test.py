"""python3 -m unittest task_sync_test   (made-up data only, no network)"""

import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import task_sync as t

ME = "owner-1"
UID = "20000000-0000-4000-8000-%012d"


def task(number, status="todo", version=2, **more):
    return {
        "id": UID % number,
        "number": number,
        "status": status,
        "version": version,
        "tags": [],
        "archived_at": None,
        "title": f"task {number}",
        "description": "made up",
        "project": "demo",
        "priority": 2,
        **more,
    }


def card(number, status="backlog", **more):
    return {
        **dict.fromkeys(t.ASSIGNMENT_FIELDS),
        "id": f"{number:04}",
        "identifier": f"T-{number}",
        "status": status,
        "title": f"task {number}",
        "description": f"สำเนาจาก Solo Empire งาน #{number} (สถานะตอนนำเข้า: todo)",
        "parentId": None,
        "blocks": [],
        "kvLabels": {"empire-task": str(number)},
        **more,
    }


class Board:
    """The few Paperclip calls the sync makes, with the server's own two status rules."""

    def __init__(self, *cards, before_read=None):
        self.cards = {c["id"]: c for c in cards}
        self.writes = []
        self.before_read = before_read or (lambda c: None)

    def __call__(self, method, path, body=None):
        if method == "GET" and "/issues?" in path:
            after = re.search(r"afterId=(\w+)", path)
            rows = [self.cards[k] for k in sorted(self.cards)]
            rows = [r for r in rows if not after or r["id"] > after[1]]
            rows = copy.deepcopy(rows[: t.PAGE])
            for row in rows:  # as the server does
                row["description"] = row["description"][:1200]
            return rows
        if path.endswith("/projects"):
            return [
                {"name": "demo", "id": "p1", "visibility": "open"},
                {"name": "hidden", "id": "p2", "visibility": "private"},
            ]
        if path.endswith("/work-products") and method == "GET":
            return []
        if method == "GET":
            self.before_read(self.cards[path.split("/")[-1]])
            row = copy.deepcopy(self.cards[path.split("/")[-1]])
            if row.get("projectId") and "project" not in row:  # as the server does
                row["project"] = {"id": row["projectId"], "visibility": "open"}
            return row
        self.writes.append((method, body))
        if path.endswith("/work-products"):
            return body
        if body.get("status") == "blocked" and not body.get("unblockDescriptor"):
            raise t.SyncError("422 blocked")
        if body.get("status") == "in_progress" and not body.get("assigneeUserId"):
            raise t.SyncError("422 in_progress")
        if method == "POST":
            row = card(int(body["kvLabels"]["empire-task"]))
            self.cards[row["id"]] = row
        row = self.cards[row["id"] if method == "POST" else path.split("/")[-1]]
        labels = {**row["kvLabels"], **body["kvLabels"]}
        row.update({k: v for k, v in body.items() if k != "kvLabels"})
        row["kvLabels"] = {k: v for k, v in labels.items() if v is not None}
        return copy.deepcopy(row)


def run(board, *tasks, new=(), exclude=None, apply=True, waits=None, **more):
    known = {x["number"]: x for x in tasks}

    def lookup(numbers):
        return {
            "items": [
                {
                    "number": n,
                    "outcome": "found",
                    "task": known[n],
                    "dependencies_truncated": False,
                    **({"blocked_by": waits.get(n, [])} if waits is not None else {}),
                }
                if n in known
                else {"number": n, "outcome": "not_found"}
                for n in numbers
            ]
        }

    return t.sync(board, lookup, lambda: list(new), ME, exclude, apply, **more)


class SyncTest(unittest.TestCase):
    def test_the_cards_for_the_live_steps_passed_every_rule(self):
        kept = []
        run(
            Board(
                card(1),
                card(2),
                card(3, parentId="p", status="todo"),
                card(4),
                card(5, kvLabels={"empire-task": "5", "empire-version": "9"}),
                card(6, kvLabels={"empire-task": "6", "empire-version": "x"}),
                {**card(6), "id": "0066"},
                card(7),
                card(9),
                card(8, parentId="p", status="todo"),
            ),
            task(1),
            task(5),
            task(6),
            task(8),
            task(9),
            task(7, external_url="https://github.com/o/task 4/pull/1"),
            task(2, tags=["client"]),
            task(3, "done"),
            task(4),
            exclude=re.compile("task 4"),
            pr=lambda url: None,
            runs=[{"host": "wsl", "task_number": 9, "repo": "o/task 4"}],
            keep=kept.append,
        )
        self.assertEqual(kept, [{"1": ["0001", UID % 1, 2, None]}])

    def test_a_card_in_a_project_that_is_not_open_is_not_on_the_list(self):
        kept, homes = [], (None, "p1", "p2", "p9")
        run(
            Board(*(card(n, projectId=p) for n, p in enumerate(homes, 1))),
            *(task(n) for n in range(1, 5)),
            exclude=re.compile("nothing-like-it"),
            pr=lambda url: None,
            runs=[],
            keep=kept.append,
        )
        self.assertEqual([list(cards) for cards in kept], [["1", "2"]])

    def test_a_task_that_must_stay_out_leaves_the_list_before_anything_else(self):
        listed = {str(n): [f"000{n}", "u", 1, None] for n in range(1, 6)}
        with tempfile.TemporaryDirectory() as tmp:
            cards = Path(tmp) / "live-cards.json"
            cards.write_text(json.dumps({"at": 1, "words": "w", "cards": listed}))
            with (
                mock.patch.object(t, "CARDS", cards),
                mock.patch.object(t, "LIVE", Path(tmp) / "live.json"),
                mock.patch.object(t, "check", side_effect=t.SyncError("no")),
                self.assertRaises(t.SyncError),
            ):
                run(
                    Board(*(card(n) for n in range(1, 6))),
                    task(1, "done"),
                    task(5, archived_at="2026-01-01"),
                    task(2, tags=["client"]),
                    task(3),
                    runs=[{"host": "wsl", "task_number": 3, "repo": "o/secret-x"}],
                    exclude=re.compile("secret-x"),
                    drop=t.drop_cards,
                )
            got = json.loads(cards.read_text())
        self.assertEqual((got["at"], list(got["cards"])), (1, ["1"]))

    def test_what_must_stay_out_leaves_the_list_batch_by_batch(self):
        dropped = []

        def lookup(numbers):
            if numbers[0] > 100:
                raise t.SyncError("timeout")
            return {
                "items": [
                    {
                        "number": n,
                        "outcome": "found",
                        "task": task(n, tags=["client"] if n == 7 else []),
                        "dependencies_truncated": False,
                    }
                    for n in numbers
                ]
            }

        board = Board(*(card(n) for n in range(1, 151)), {**card(120), "id": "x"})
        with self.assertRaises(t.SyncError):
            t.sync(
                board,
                lookup,
                list,
                ME,
                re.compile("nothing-like-it"),
                True,
                drop=dropped.append,
            )
        self.assertEqual(dropped, [{120}, {7}])

    def test_every_status_then_a_second_run_writes_nothing(self):
        board = Board(*(card(n) for n in range(1, 6)))
        states = ("todo", "blocked", "in_progress", "done", "cancelled")
        tasks = [task(n, s) for n, s in enumerate(states, 1)]
        self.assertEqual(run(board, *tasks)["counts"], {"right": 1, "updated": 4})
        self.assertEqual(
            [c["status"] for c in board.cards.values()],
            ["backlog", "blocked", "in_progress", "done", "cancelled"],
        )
        self.assertTrue(all(c["assigneeAgentId"] is None for c in board.cards.values()))
        writes = len(board.writes)
        self.assertEqual(run(board, *tasks)["counts"], {"right": 5})
        self.assertEqual(len(board.writes), writes)

    def test_title_and_text_are_never_sent(self):
        board = Board(card(1))
        run(board, task(1, "done"))
        self.assertFalse({"title", "description"} & set(board.writes[0][1]))

    def test_dry_run_sends_nothing(self):
        board = Board(card(1))
        result = run(board, task(1, "done"), apply=False)
        self.assertEqual((result["counts"], board.writes), ({"to_update": 1}, []))

    def test_the_owner_lets_go_when_work_stops(self):
        board = Board(card(1))
        run(board, task(1, "in_progress"))
        self.assertEqual(board.cards["0001"]["assigneeUserId"], ME)
        run(board, task(1, "done", 3))
        self.assertIsNone(board.cards["0001"]["assigneeUserId"])
        self.assertNotIn(t.HELD, board.cards["0001"]["kvLabels"])

    def test_a_card_moved_by_hand_is_let_go(self):
        board = Board(card(1))
        run(board, task(1, "in_progress"))
        board.cards["0001"]["status"] = "done"
        self.assertEqual(run(board, task(1, "done", 3))["counts"], {"updated": 1})
        self.assertIsNone(board.cards["0001"]["assigneeUserId"])
        self.assertEqual(run(board, task(1, "done", 3))["counts"], {"right": 1})

    def test_a_holder_that_was_not_asked_for_stops_the_run(self):
        change = {"status": "done", "kvLabels": {}}
        with self.assertRaises(t.SyncError):
            t.check({"status": "done", "assigneeUserId": "x"}, change)

    def test_cards_in_use_are_left_alone(self):
        for more, reason in (
            ({"assigneeAgentId": "a"}, "held_in_paperclip"),
            ({"assigneeUserId": ME}, "held_in_paperclip"),
            ({"executionRunId": "r"}, "held_in_paperclip"),
            ({"parentId": "x"}, "linked_in_paperclip"),
            ({"blocks": [{"id": "x"}]}, "linked_in_paperclip"),
        ):
            with self.subTest(more):
                board = Board(card(1, **more))
                self.assertEqual(run(board, task(1, "done"))["counts"], {reason: 1})
                self.assertEqual(board.writes, [])

    def test_links_go_on_free_cards_only_also_when_the_status_is_right(self):
        url = "https://github.com/bookchaowalit/demo/pull/7"
        for more, wrote in (
            ({}, 1),
            ({"assigneeAgentId": "a"}, 0),
            ({"executionRunId": "r"}, 0),
            ({"blocks": [{"id": "x"}]}, 0),
        ):
            with self.subTest(more):
                board = Board(card(1, **more))
                result = run(
                    board,
                    task(1, external_url=url),
                    exclude=re.compile("secretco"),
                    runs=None,  # the run records could not be read: pull requests go on
                    pr=lambda url: {"status": "merged"},
                )
                self.assertEqual(result["counts"], {"right": 1})
                self.assertEqual(len(board.writes), wrote)
                self.assertIn("could not be read", result["links"]["problem"])

    def test_a_new_card_gets_its_links_in_the_same_run(self):
        url = "https://github.com/bookchaowalit/demo/pull/7"
        board = Board(card(1))
        words = {
            "exclude": re.compile("secretco"),
            "pr": lambda url: {"status": "merged"},
        }
        out = run(board, task(1), new=[task(2, external_url=url)], **words)
        self.assertEqual((out["counts"]["added"], out["links"]["written"]), (1, 1))

    def test_no_links_on_a_private_task_or_from_an_older_answer(self):
        url = "https://github.com/bookchaowalit/demo/pull/7"
        newer = {"empire-task": "1", "empire-task-uuid": UID % 1, "empire-version": "9"}
        for more, labels, pattern in (
            ({"description": "for Secretco"}, None, "secretco"),
            ({}, None, None),
            ({}, newer, "secretco"),
        ):
            with self.subTest(more=more, pattern=pattern):
                board = Board(card(1, **({"kvLabels": labels} if labels else {})))
                run(
                    board,
                    task(1, external_url=url, **more),
                    exclude=re.compile(pattern, re.IGNORECASE) if pattern else None,
                    pr=lambda url: {"status": "merged"},
                )
                self.assertEqual(board.writes, [])

    def test_a_private_or_hidden_card_gets_no_links(self):
        url = "https://github.com/bookchaowalit/demo/pull/7"
        for more, made in (
            ({}, True),
            ({"visibility": "private"}, False),
            ({"project": {"visibility": "private"}}, False),
            ({"projectId": "p1", "project": None}, False),
            ({"channelId": "ch1"}, False),
            ({"externalChannelBinding": {"id": "b1"}}, False),
            ({"projectId": "p1", "project": {"visibility": "open"}}, True),
            ({"hiddenAt": "2026-12-26"}, False),
            ({"harnessKind": "review"}, False),
        ):
            board = Board(card(1, **more))
            run(
                board,
                task(1, external_url=url),
                exclude=re.compile("secretco"),
                pr=lambda url: {"status": "merged"},
            )
            self.assertEqual(bool(board.writes), made, more)

    def test_what_a_task_waits_for_is_a_label_also_when_the_status_is_right(self):
        board = Board(card(1), card(2, "todo"))
        both = task(1), task(2)
        self.assertEqual(
            run(board, *both, waits={1: [9, 7]})["counts"], {"right": 1, "updated": 1}
        )
        self.assertEqual(board.writes, [("PATCH", {"kvLabels": {t.WAITS: "#7 #9"}})])
        self.assertEqual(run(board, *both, waits={1: [7, 9]})["counts"], {"right": 2})
        self.assertEqual(run(board, *both)["counts"], {"right": 2})  # not known: stays
        run(board, *both, waits={})
        self.assertNotIn(t.WAITS, board.cards["0001"]["kvLabels"])
        self.assertEqual(len(board.writes), 2)

    def test_what_it_waits_for_goes_with_a_change_of_status(self):
        board = Board(card(1))
        run(board, task(1, "blocked"), waits={1: [7]})
        self.assertEqual(len(board.writes), 1)
        self.assertEqual(board.cards["0001"]["kvLabels"][t.WAITS], "#7")

    def test_a_card_in_use_gets_no_label(self):
        newer = {"empire-task": "1", "empire-task-uuid": UID % 1, "empire-version": "9"}
        for more in (
            {"assigneeAgentId": "a"},
            {"parentId": "x"},
            {"blocks": [{"id": "x"}]},
            {"kvLabels": newer},
        ):
            with self.subTest(more):
                board = Board(card(1, **more))
                counts = run(board, task(1), waits={1: [7]})["counts"]
                self.assertEqual((counts, board.writes), ({"right": 1}, []))

    def test_a_long_or_cut_list_of_waits(self):
        said = t.waits_of(
            {"blocked_by": list(range(1, 31)), "dependencies_truncated": False}
        )
        self.assertTrue(said.startswith("#1 #2 ") and said.endswith("#12 +18"))
        self.assertIsNone(
            t.waits_of({"blocked_by": [1], "dependencies_truncated": True})
        )
        self.assertIsNone(t.waits_of({}))

    def test_a_long_text_is_read_in_full(self):
        row = card(1)
        row["description"] = "x" * 1500 + "\n" + row["description"]
        board = Board(row)
        self.assertEqual(run(board, task(1, "done"))["counts"], {"updated": 1})

    def test_a_missing_holder_field_counts_as_held(self):
        row = card(1)
        del row["executionRunId"]
        counts = run(Board(row), task(1, "done"))["counts"]
        self.assertEqual(counts, {"held_in_paperclip": 1})

    def test_identity(self):
        labels = {"empire-task": "1", "empire-task-uuid": UID % 9}
        for rows, reason in (
            ([card(1, kvLabels=labels)], "other_task"),
            ([card(1, description="mine")], "card_not_ours"),
            ([card(1), card(1, id="0002")], "two_cards"),
        ):
            with self.subTest(reason):
                board = Board(*rows)
                self.assertEqual(run(board, task(1, "done"))["counts"], {reason: 1})
                self.assertEqual(board.writes, [])

    def test_an_older_answer_does_not_undo_a_newer_one(self):
        board = Board(card(1))
        run(board, task(1, "done", 5))
        counts = run(board, task(1, "blocked", 4))["counts"]
        self.assertEqual(counts, {"older_than_the_card": 1})

    def test_somebody_takes_the_card_just_before_the_change(self):
        board = Board(card(1), before_read=lambda c: c.update(assigneeAgentId="a"))
        counts = run(board, task(1, "done"))["counts"]
        self.assertEqual((counts, board.writes), ({"held_in_paperclip": 1}, []))

    def test_the_label_changes_just_before_the_change(self):
        board = Board(
            card(1), before_read=lambda c: c["kvLabels"].update({"empire-task": "2"})
        )
        counts = run(board, task(1, "done"))["counts"]
        self.assertEqual((counts, board.writes), ({"card_not_ours": 1}, []))

    def test_an_agent_on_the_changed_card_stops_the_run(self):
        change = {"status": "done", "kvLabels": {}}
        with self.assertRaises(t.SyncError):
            t.check({"status": "done", "assigneeAgentId": "a"}, change)

    def test_a_pattern_may_name_a_field_or_the_whole(self):
        row = {"title": "a", "description": "", "project": None, "tags": ["internal"]}
        for pattern, private in (
            (r'\["internal"\]', True),
            ("^internal$", True),
            ("^intern$", False),
        ):
            self.assertIs(t.is_private(row, re.compile(pattern)), private)

    def test_archived_and_private_tasks_stay_as_they_are(self):
        private = "private"
        for more in (
            {"archived_at": "2026-01-01"},
            {"tags": [private]},
            {"tags": [private.title()]},
        ):
            counts = run(Board(card(1)), task(1, "done", **more))["counts"]
            self.assertEqual(counts, {"excluded": 1})

    def test_too_many_changes_stop_before_the_first(self):
        board = Board(card(1), card(2))
        with self.assertRaises(t.SyncError):
            run(board, task(1, "done"), task(2, "done"), limit=1)
        self.assertEqual(board.writes, [])

    def test_more_than_one_page(self):
        board = Board(*(card(n) for n in range(1, 251)))
        result = run(board, *(task(n) for n in range(1, 251)))
        self.assertEqual((result["cards"], result["counts"]), (250, {"right": 250}))

    def test_new_tasks_need_the_exclude_pattern(self):
        board = Board(card(1))
        self.assertEqual(run(board, task(1), new=[task(2)])["counts"], {"right": 1})
        new = [task(2, "in_progress"), task(3, "blocked"), task(4, title="Secretco x")]
        pattern = re.compile("secretco", re.IGNORECASE)
        result = run(board, task(1), new=new, exclude=pattern)
        self.assertEqual(result["counts"], {"right": 1, "excluded": 1, "added": 2})
        self.assertEqual(sorted(board.cards), ["0001", "0002", "0003"])

    def test_a_gap_is_filled_but_copies_of_an_alert_are_not(self):
        board = Board(card(1), card(9))
        new = [task(1), task(5), task(6, title="task 1"), task(7, title="task 5")]
        pattern = re.compile("secretco")
        counts = run(board, task(1), task(9), new=new, exclude=pattern)["counts"]
        self.assertEqual(counts, {"right": 2, "same_title_as_a_card": 2, "added": 1})


if __name__ == "__main__":
    unittest.main()
