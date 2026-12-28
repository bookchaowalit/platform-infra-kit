"""python3 -m unittest task_sync_test   (made-up data only, no network)"""

import contextlib
import copy
import io
import json
import re
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import task_commands
import task_facts
import task_projection_live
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
        **dict.fromkeys(("executionPolicy", "executionState")),
        "id": f"{number:04}",
        "identifier": f"T-{number}",
        "status": status,
        "title": f"task {number}",
        "description": f"สำเนาจาก Solo Empire งาน #{number} (สถานะตอนนำเข้า: todo)",
        "parentId": None,
        "blocks": [],
        "kvLabels": {"empire-task": str(number), t.TYPE: "none"},
        **more,
    }


class Board:
    """The few Paperclip calls the sync makes, with the server's own two status rules."""

    def __init__(self, *cards, before_read=None):
        self.cards = {c["id"]: c for c in cards}
        self.writes, self.docs, self.comments = [], {}, []
        self.listed = lambda doc: doc  # what the list of documents makes of one
        self.fail = lambda method, path, body: None  # an error to raise
        self.before_read = before_read or (lambda c: None)

    def __call__(self, method, path, body=None):
        if why := self.fail(method, path, body):
            raise t.SyncError(why)
        if method == "GET" and "/issues?" in path:
            after = re.search(r"afterId=(\w+)", path)
            rows = [self.cards[k] for k in sorted(self.cards)]
            rows = [r for r in rows if not after or r["id"] > after[1]]
            rows = copy.deepcopy(rows[: t.PAGE])
            for row in rows:  # as the server does
                row["description"] = row["description"][:1200]
                row.update(executionPolicy=None, executionState=None)
            return rows
        if path.endswith("/projects"):
            return [
                {"name": "demo", "id": "p1", "visibility": "open"},
                {"name": "hidden", "id": "p2", "visibility": "private"},
            ]
        if path.endswith("/work-products") and method == "GET":
            return []
        if "/issue-documents?" in path:
            asked = path.split("issueIds=")[1].split(",")
            docs = {i: copy.deepcopy(self.docs.get(i)) for i in asked}
            rows = [
                {"issueId": i, "document": doc and self.listed(doc)}
                for i, doc in docs.items()
            ]
            return {"key": task_facts.DOCUMENT, "items": rows}
        if method == "GET" and "/documents/" in path:
            if path.split("/")[2] not in self.docs:
                raise t.SyncError("Paperclip answered 404 to GET")
            return copy.deepcopy(self.docs[path.split("/")[2]])
        if method == "GET":
            self.before_read(self.cards[path.split("/")[-1]])
            row = copy.deepcopy(self.cards[path.split("/")[-1]])
            if row.get("projectId") and "project" not in row:  # as the server does
                row["project"] = {"id": row["projectId"], "visibility": "open"}
            return row
        self.writes.append((method, body))
        if "/documents/" in path:
            card_id = path.split("/")[2]
            base = (self.docs.get(card_id) or {}).get("latestRevisionId")
            if base != body["baseRevisionId"]:
                raise t.SyncError("Paperclip answered 409 to PUT")
            made = {**body, "latestRevisionId": str(int(base or 0) + 1)}
            self.docs[card_id] = made
            return made
        if path.endswith("/comments"):
            self.comments.append((path.split("/")[2], body))
            return {}
        if path.endswith("/work-products"):
            return body
        if body.get("status") == "blocked" and not body.get("unblockDescriptor"):
            raise t.SyncError("422 blocked")
        if body.get("status") == "in_progress" and not body.get("assigneeUserId"):
            raise t.SyncError("422 in_progress")
        if method == "POST":
            row = card(int(body["kvLabels"]["empire-task"]), kvLabels={})
            self.cards[row["id"]] = row
        row = self.cards[row["id"] if method == "POST" else path.split("/")[-1]]
        labels = {**row["kvLabels"], **body["kvLabels"]}
        row.update({k: v for k, v in body.items() if k != "kvLabels"})
        row["kvLabels"] = {k: v for k, v in labels.items() if v is not None}
        return copy.deepcopy(row)


def run(board, *tasks, new=(), exclude=None, apply=True, waits=None, cut=(), **more):
    known = {x["number"]: x for x in tasks}

    def lookup(numbers):
        return {
            "items": [
                {
                    "number": n,
                    "outcome": "found",
                    "task": known[n],
                    "dependencies_truncated": n in cut,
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


WORDS = re.compile("secretco", re.IGNORECASE)
CHAT = "https://openbot.run/app?chat=server-1&chatAgent=agent-1"
PR = "https://github.com/bookchaowalit/demo/pull/7"


class FactsTest(unittest.TestCase):
    """What the card says in words, in its one document."""

    def go(self, board, *tasks, **more):
        args = {
            "exclude": WORDS,
            "waits": {},
            "runs": [],
            "pr": lambda url: {"status": "merged"},
            "facts_turn": lambda: contextlib.nullcontext(True),
            **more,
        }
        return run(board, *tasks, **args)

    def said(self, board, number, name):
        body = board.docs[f"{number:04}"]["body"]
        (line,) = [x for x in body.splitlines() if x.startswith(f"- {name}: ")]
        return line.removeprefix(f"- {name}: ")

    def test_what_waits_for_what_by_number_and_status(self):
        board = Board(card(1), card(2, "todo"))
        two = task(2, title="fix [the] door", updated_at="2026-12-28T07:00:00Z")
        self.go(board, task(1), two, waits={1: [2]})
        self.assertEqual(self.said(board, 1, "รองาน"), "#2 (รอทำ)")
        self.assertEqual(self.said(board, 1, "งานที่รองานนี้"), "ไม่มีบนบอร์ดนี้")
        self.assertIn("รองาน", self.said(board, 1, "ติดเพราะ"))
        self.assertEqual(self.said(board, 2, "รองาน"), "ไม่รองานอื่น")
        self.assertEqual(self.said(board, 2, "งานที่รองานนี้"), "#1 (รอทำ)")
        self.assertEqual(self.said(board, 2, "งานแก้ล่าสุด"), "28 Dec 14:00")
        self.assertTrue(self.said(board, 2, "งานกลาง").startswith("#2 · รอทำ"))
        self.assertIn(task_facts.STAMP, board.docs["0002"]["body"])
        for doc in board.docs.values():  # a title is on its own card only
            self.assertNotIn("task 1", doc["body"])
            self.assertNotIn("door", doc["body"])

    def test_not_read_is_not_none(self):
        board = Board(card(1), card(2))
        self.go(board, task(1), task(2), waits=None)
        self.assertIn("อ่านไม่ได้", self.said(board, 1, "รองาน"))
        self.assertIn("อ่านไม่ได้", self.said(board, 1, "งานที่รองานนี้"))
        self.go(board, task(1), task(2), waits={1: [2]}, cut=(1,))
        self.assertIn("ไม่ครบ", self.said(board, 1, "รองาน"))
        self.assertIn("ไม่ครบ", self.said(board, 2, "งานที่รองานนี้"))

    def test_a_task_that_stays_out_gets_nothing_and_is_not_named(self):
        for more in (
            {"tags": ["client"]},
            {"title": "for Secretco"},
            {"external_url": "https://github.com/bookchaowalit/secretco/pull/1"},
            {"archived_at": "2026-01-01"},
        ):
            with self.subTest(more):
                board = Board(card(1), card(2))
                out = {"title": "hidden words", **more}
                self.go(board, task(1), task(2, **out), waits={1: [2, 9]})
                self.assertEqual(list(board.docs), ["0001"])
                self.assertEqual(
                    self.said(board, 1, "รองาน"),
                    "#2 (ไม่แสดงชื่อบนบอร์ดนี้) · #9 (ไม่แสดงชื่อบนบอร์ดนี้)",
                )

    def test_no_pull_request_and_one_that_cannot_be_read(self):
        for more, args, wanted in (
            ({}, {}, "ยังไม่มี PR"),
            ({"external_url": PR}, {}, f"[bookchaowalit/demo#7]({PR}) รวมแล้ว"),
            ({"external_url": PR}, {"pr": lambda url: None}, "อ่านสถานะจาก GitHub ไม่ได้"),
            ({"external_url": "https://github.com/o/x/pull/1"}, {}, "ไม่ใช่ repo"),
        ):
            with self.subTest(wanted):
                board = Board(card(1))
                self.go(board, task(1, **more), **args)
                self.assertIn(wanted, self.said(board, 1, "PR"))

    def test_the_run_and_the_chat(self):
        board, session = Board(card(1), card(2)), "https://claude.ai/code/session_01Abc"
        row = {"host": "wsl", "task_number": 1, "created": 1766720640}
        self.go(
            board,
            task(1),
            task(2),
            runs=[{**row, "remote": {"url": session}}],
            openbot=CHAT,
        )
        name = "รอบทำงานล่าสุดของ AI"
        self.assertEqual(
            self.said(board, 1, name), f"[เปิดดู]({session}) เริ่ม 26 Dec 10:44"
        )
        self.assertIn("ยังไม่มี", self.said(board, 2, name))
        chat = self.said(board, 2, "ใครทำงานนี้")
        self.assertIn(f"[เปิดแชตใน OpenBot]({CHAT}) ลิงก์นี้ไม่ได้เปิดตรงไปที่งาน", chat)
        self.assertIn("#2", chat)
        self.go(board, task(1), task(2))
        self.assertNotIn("OpenBot", board.docs["0001"]["body"])

    def test_why_it_is_stuck(self):
        def stuck(line, notes="", **more):
            board = Board(card(1))
            at = datetime(2026, 12, 28, 3, tzinfo=UTC)
            if line:
                notes = task_commands.stamped(notes, "c1", at, line)
            self.go(board, task(1, "blocked", notes=notes, **more))
            return self.said(board, 1, "ติดเพราะ")

        self.assertEqual(
            stuck("blocked: รอไฟล์"),
            "เจ้าของสั่งพักงานไว้เมื่อ 2026-12-28 10:00 เหตุผลอยู่ในโน้ตของงาน #1 ในระบบงานกลาง",
        )
        old = "[owner 2026-12-27 10:00 paperclip:c0] blocked: เรื่องเก่า"
        self.assertNotIn("เจ้าของสั่ง", stuck("status -> todo", old))
        self.assertNotIn("เจ้าของสั่ง", stuck("", f"{old}\n[agent 2026-12-28] stopped"))
        self.assertIn("2026-12-27 10:00", stuck("", f"{old}\nบรรทัดที่สอง"))
        # what an agent wrote in the notes stays there
        self.assertIn("ดูโน้ตของงาน #1", stuck("", "[agent] a private word"))
        self.assertIn("ด่านอนุมัติ", stuck("", tags=["agent:gate"]))

    def test_the_owners_own_words_are_not_on_the_card(self):
        """The comment they came from may be deleted by now."""
        board, at = Board(card(1)), datetime(2026, 12, 28, 3, tzinfo=UTC)
        notes = task_commands.stamped("", "c1", at, "blocked: คำที่ลบไปแล้ว")
        self.go(board, task(1, "blocked", notes=notes))
        self.assertNotIn("คำที่ลบไปแล้ว", board.docs["0001"]["body"])

    def test_a_card_closed_to_others_during_the_run_is_not_named(self):
        for closed in (
            {"visibility": "private"},
            {"hiddenAt": "2026-12-28"},
            {"projectId": "p2"},  # moved into a private project
        ):
            with self.subTest(closed):
                board = Board(card(1), card(2))

                def slow(url, board=board, closed=closed):
                    board.cards["0002"].update(closed)
                    return {"status": "merged"}

                one = task(1, external_url=PR)
                two = task(2, title="hidden words")
                self.go(board, one, two, waits={1: [2]}, pr=slow)
                self.assertEqual(list(board.docs), ["0001"])
                said = self.said(board, 1, "รองาน")
                self.assertEqual(said, "#2 (ไม่แสดงชื่อบนบอร์ดนี้)")

    def test_when_it_cannot_be_read_again_who_sees_the_cards_nothing_is_written(self):
        board, lists = Board(card(1)), []

        def second(method, path, body):
            if "/issues?" in path:
                lists.append(path)
            return "Paperclip answered 500 to GET" if len(lists) > 1 else None

        board.fail = second
        out = self.go(board, task(1, "done"))
        self.assertEqual((out["counts"], board.docs), ({"updated": 1}, {}))
        self.assertIn("500", t.problems_of(out)[0])

    def test_a_second_run_writes_nothing_and_a_new_status_does(self):
        board = Board(card(1), card(2, "done"))
        self.go(board, task(1), task(2, "done"))
        self.assertEqual(list(board.docs), ["0001"])  # none is begun on a finished one
        writes = len(board.writes)
        with mock.patch.object(t.time, "time", lambda: 1.0):  # at another time
            out = self.go(board, task(1), task(2, "done"))
        self.assertEqual((out["facts"]["right"], len(board.writes)), (1, writes))
        self.go(board, task(1, "done", 3), task(2, "done"))
        self.assertIn("เสร็จแล้ว", self.said(board, 1, "งานกลาง"))

    def test_the_steps_of_the_ai_stay_and_somebodys_document_too(self):
        board = Board(card(1), card(2), card(3))
        old = {"latestRevisionId": "1", "body": "**ขั้นที่ 1**\n"}
        board.docs["0001"] = {**old, "title": task_facts.TITLE}
        board.docs["0002"] = {**old, "title": "my notes"}
        out = self.go(board, task(1), task(2), task(3))["facts"]
        self.assertEqual((out["written"], out["left"]), (2, 1))
        _, steps = task_facts.split(board.docs["0001"])
        self.assertEqual(steps, "**ขั้นที่ 1**")
        self.assertEqual(board.docs["0002"]["body"], old["body"])

    def test_no_words_on_a_card_that_an_agent_holds_or_when_the_settings_changed(self):
        board = Board(card(1, assigneeAgentId="a"), card(2))
        self.go(board, task(1), task(2))
        self.assertEqual(list(board.docs), ["0002"])
        board = Board(card(1))
        self.go(board, task(1), facts_turn=lambda: contextlib.nullcontext(False))
        self.assertEqual(board.docs, {})

    def test_a_look_and_a_failure(self):
        board = Board(card(1))
        out = self.go(board, task(1), apply=False)["facts"]
        self.assertEqual((out["written"], board.writes), (1, []))

        def broken(method, path, body=None):
            if "/issue-documents?" in path:
                raise t.SyncError("Paperclip answered 500 to GET")
            return board(method, path, body)

        out = self.go(broken, task(1, "done"))
        self.assertEqual(out["counts"], {"updated": 1})  # the rest was done
        self.assertIn("500", out["facts"]["problem"])

    def test_a_card_that_is_not_open_to_all_is_not_named(self):
        for more in (
            {"visibility": "private"},
            {"hiddenAt": "2026-12-28"},
            {"channelId": "ch1"},
            {"projectId": "p2"},  # a private project
            {"projectId": "p9"},  # one that is not listed
        ):
            with self.subTest(more):
                board = Board(card(1), card(2, **more), card(3, projectId="p1"))
                tasks = task(1), task(2, title="hidden words"), task(3)
                self.go(board, *tasks, waits={1: [2, 3]})
                self.assertEqual(sorted(board.docs), ["0001", "0003"])
                self.assertEqual(
                    self.said(board, 1, "รองาน"),
                    "#2 (ไม่แสดงชื่อบนบอร์ดนี้) · #3 (รอทำ)",
                )

    def test_without_the_run_records_the_documents_stay_as_they_are(self):
        board = Board(card(1), card(2))
        self.go(board, task(1), task(2))
        before = copy.deepcopy(board.docs)
        out = self.go(board, task(1, "done", 3), task(2, title="other"), runs=None)
        self.assertEqual((board.docs, out["facts"]["written"]), (before, 0))
        self.assertIn("could not be read", t.problems_of(out)[0])

    def test_a_list_without_texts_or_with_cut_ones_loses_no_steps(self):
        steps = "**ขั้นที่ 1**\n- ขั้นที่ 2"
        for listed in (
            lambda doc: {k: v for k, v in doc.items() if k != "body"},
            lambda doc: {**doc, "body": doc["body"][:20]},
        ):
            board = Board(card(1))
            self.go(board, task(1))
            facts, _ = task_facts.split(board.docs["0001"])
            board.docs["0001"]["body"] = task_facts.join(facts, steps)
            board.listed, writes = listed, len(board.writes)
            out = self.go(board, task(1))["facts"]
            self.assertEqual((out["right"], len(board.writes)), (1, writes))
            self.go(board, task(1, title="new", version=3, tags=["work:plan"]))
            self.assertIn("plan", self.said(board, 1, "งานกลาง"))
            self.assertEqual(task_facts.split(board.docs["0001"])[1], steps)

    def test_a_document_that_is_not_all_there_is_not_written(self):
        for gone in ("body", "latestRevisionId"):
            board = Board(card(1))
            whole = {"title": task_facts.TITLE, "body": "x", "latestRevisionId": "1"}
            board.docs["0001"] = {k: v for k, v in whole.items() if k != gone}
            self.assertEqual(self.go(board, task(1))["facts"]["left"], 1)
            self.assertEqual(board.writes, [])

    def test_an_answer_of_another_shape_is_a_problem_and_not_the_end(self):
        for answer in ({}, [], {"items": [{}]}, {"items": 5}, {"items": ["x"]}):
            board = Board(card(1))

            def odd(method, path, body=None, board=board, answer=answer):
                if "/issue-documents?" in path:
                    return answer
                return board(method, path, body)

            out = self.go(odd, task(1, "done"))
            self.assertEqual(out["counts"], {"updated": 1})
            self.assertIn("unknown shape", t.problems_of(out)[0])

    def test_every_card_gets_its_turn(self):
        rows = [({"status": "todo"}, f"{n:04}", "x") for n in range(1, 8)]
        tried = set()
        for turn in range(7):
            board = Board(*(card(n) for n in range(1, 8)))
            lock = mock.Mock(side_effect=lambda: contextlib.nullcontext(True))
            args = True, lambda task, card: True, lock, t.SyncError, turn
            out = task_facts.write(board, "c", rows, *args, limit=2)
            self.assertEqual((out["written"], out["later"]), (2, 5))
            tried |= set(board.docs)
        self.assertEqual(len(tried), 7)

    def test_a_refused_card_does_not_hold_the_others(self):
        for code in (400, 404, 409, 413, 422, 423):
            board = Board(card(1), card(2))
            board.fail = lambda method, path, body, code=code: (
                f"Paperclip answered {code} to PUT"
                if method == "PUT" and "0001" in path
                else None
            )
            out = self.go(board, task(1), task(2))["facts"]
            self.assertEqual((out["left"], out["problem"]), (1, ""), code)
            self.assertEqual(list(board.docs), ["0002"])

    def test_a_document_too_big_for_the_list_holds_only_its_own_card(self):
        board = Board(*(card(n) for n in range(1, 6)))
        board.fail = lambda method, path, body: (
            "Paperclip answered 413 to GET"
            if "/issue-documents?" in path and "0003" in path
            else None
        )
        out = self.go(board, *(task(n) for n in range(1, 6)))["facts"]
        self.assertEqual((out["written"], out["left"], out["problem"]), (4, 1, ""))

    def test_an_answer_longer_than_is_read_here_is_split_like_a_413(self):
        asked = []

        class Connection:
            """Paperclip over HTTP, with one document that is too long."""

            def __init__(self, *args, **more):
                pass

            def request(self, method, path, data, headers):
                self.ids = path.split("issueIds=")[1].split(",")
                asked.append(self.ids)

            def getresponse(self):
                rows = [
                    {"issueId": i, "document": {"body": "x" * (900 * (i == "c"))}}
                    for i in self.ids
                ]
                body = io.BytesIO(json.dumps({"items": rows}).encode())
                return mock.Mock(status=200, read=body.read)

            def close(self):
                pass

        with (
            mock.patch.object(t.http.client, "HTTPConnection", Connection),
            mock.patch.object(task_projection_live, "MAX_RESPONSE", 500),
        ):
            found = task_facts.documents(t.paperclip, "co", list("abcde"))
        self.assertEqual(sorted(found), list("abde"))
        self.assertIn(["c"], asked)

    def test_a_task_that_the_lookup_left_out_is_not_none(self):
        board = Board(card(1), card(2))
        self.go(board, task(1))  # an answer about 2: there is no such task
        self.assertEqual(self.said(board, 1, "งานที่รองานนี้"), "ไม่มีบนบอร์ดนี้")
        board, one = Board(card(1), card(2)), task(1)
        item = {"number": 1, "outcome": "found", "task": one, "blocked_by": []}
        t.sync(
            board,
            lambda numbers: {"items": [{**item, "dependencies_truncated": False}]},
            list,
            ME,
            WORDS,
            True,
            runs=[],
            pr=lambda url: None,
            facts_turn=lambda: contextlib.nullcontext(True),
        )
        self.assertEqual(self.said(board, 1, "งานที่รองานนี้"), task_facts.UNREAD)


class KindTest(unittest.TestCase):
    def test_a_failure_comes_last_and_does_not_stop_the_rest(self):
        board = Board(card(1, kvLabels={"empire-task": "1"}), card(2))
        board.fail = lambda method, path, body: (
            "Paperclip answered 500 to PATCH"
            if method == "PATCH" and set(body["kvLabels"]) == {t.TYPE}
            else None
        )
        out = run(
            board,
            task(1),
            task(2, "done"),
            exclude=WORDS,
            runs=[],
            waits={},
            pr=lambda url: None,
            facts_turn=lambda: contextlib.nullcontext(True),
        )
        self.assertEqual(out["counts"], {"updated": 1})
        self.assertEqual(list(board.docs), ["0001"])
        self.assertIn("kind of work", t.problems_of(out)[0])
        board.fail = lambda method, path, body: None
        run(board, task(1), task(2, "done"), exclude=WORDS)
        self.assertEqual(board.writes[-1], ("PATCH", {"kvLabels": {t.TYPE: "none"}}))

    def test_the_label_never_goes_with_another_change(self):
        board = Board(card(1), card(2))
        both = task(1, "done", tags=["work:plan"]), task(2, tags=["work:plan"])
        out = run(board, *both, new=[task(3)], exclude=WORDS, waits={2: [1]})
        self.assertEqual(out["counts"], {"updated": 2, "added": 1})
        kinds = [body for _, body in board.writes if t.TYPE in body["kvLabels"]]
        self.assertEqual(kinds, [{"kvLabels": {t.TYPE: "plan"}}] * 2)
        self.assertEqual(board.writes[-2:], [("PATCH", kinds[0])] * 2)
        self.assertEqual(board.cards["0001"]["status"], "done")

    def test_a_card_that_refuses_its_label_does_not_hold_the_others(self):
        board = Board(*(card(n) for n in range(1, 4)))
        board.fail = lambda method, path, body: (
            "Paperclip answered 422 to PATCH"
            if method == "PATCH" and "0001" in path and t.TYPE in body["kvLabels"]
            else None
        )
        tasks = [task(n, tags=["work:plan"]) for n in range(1, 4)]
        out = run(board, *tasks, exclude=WORDS, limit=2)
        self.assertEqual(out["counts"], {"type_left": 1, "updated": 2})
        self.assertEqual(t.problems_of(out), [])
        kinds = [c["kvLabels"][t.TYPE] for c in board.cards.values()]
        self.assertEqual(kinds, ["none", "plan", "plan"])

    def test_the_tags_say_it_and_nothing_else(self):
        for tags, kind in (
            (["work:research"], "research"),
            (["repo:me/shop", "agent:claude"], "code"),
            (["repo:me/shop", "work:Design"], "design"),
            (["web", "work:"], "none"),
            (["work:a b"], "none"),
            ([], "none"),
        ):
            self.assertEqual(task_facts.kind_of(tags), kind, tags)

    def test_the_label_goes_on_old_and_new_cards(self):
        old = card(1, kvLabels={"empire-task": "1"})
        board = Board(old, card(2))
        coded = task(3, tags=["repo:me/shop"])
        todo = task(1, title="research this"), task(2, tags=["work:plan"])
        run(board, *todo, new=[coded], exclude=WORDS)
        self.assertNotIn(t.TYPE, board.cards["0003"]["kvLabels"])  # in the next run
        run(board, *todo, coded, exclude=WORDS)
        kinds = [c["kvLabels"][t.TYPE] for c in board.cards.values()]
        self.assertEqual(kinds, ["none", "plan", "code"])
        self.assertNotIn("status", board.writes[-1][1])
        writes = len(board.writes)
        run(board, *todo, coded, exclude=WORDS)
        self.assertEqual(len(board.writes), writes)

    def test_none_on_a_task_that_stays_out(self):
        for more, exclude in (({"title": "Secretco"}, WORDS), ({}, None)):
            board = Board(card(1))
            run(board, task(1, tags=["work:plan"], **more), exclude=exclude)
            self.assertEqual(board.writes, [])

    def test_the_first_run_does_not_stop_over_the_labels(self):
        cards = [card(n, kvLabels={"empire-task": str(n)}) for n in range(1, 6)]
        cards[0]["status"], tasks = "done", [task(1, "done")]
        board = Board(*cards)
        tasks += [task(n) for n in range(2, 6)]
        first = run(board, *tasks, exclude=WORDS, limit=4)["counts"]
        self.assertEqual(first, {"updated": 4, "type_later": 1})
        self.assertNotIn(t.TYPE, board.cards["0001"]["kvLabels"])  # open ones first
        self.assertEqual(
            run(board, *tasks, exclude=WORDS, limit=4)["counts"],
            {"updated": 1, "right": 4},
        )


class HandMadeTest(unittest.TestCase):
    """A card that the owner made in Paperclip, without an order."""

    def mine(self, minutes=60, **more):
        made = datetime.now(UTC) - timedelta(minutes=minutes)
        return card(
            5,
            **{
                "kvLabels": {},
                "description": "",
                "createdAt": made.isoformat().replace("+00:00", "Z"),
                "createdByUserId": ME,
                "createdByAgentId": None,
                "originKind": "manual",
                **more,
            },
        )

    def test_it_gets_no_comment_and_no_label(self):
        """A comment wakes the agent that took the card since it was read."""
        for more in ({}, {"assigneeUserId": ME}):
            board = Board(card(1), self.mine(**more))
            self.assertEqual(run(board, task(1))["counts"], {"right": 1})
            self.assertEqual((board.comments, board.writes), ([], []))


class NobodyWakesTest(unittest.TestCase):
    def test_a_card_with_steps_of_review_gets_no_write_at_all(self):
        """Paperclip would name the agent of the next step and start it. The list does not say that there are any."""
        stage = {"type": "review", "participants": [{"type": "agent", "agentId": "a"}]}
        for more in (
            {"executionPolicy": {"stages": [stage]}},
            {"executionState": {"status": "pending"}},
        ):
            for status, tags in (("done", []), ("todo", ["work:plan"])):
                with self.subTest(more=more, status=status):
                    board = Board(card(1, **more))
                    one = task(1, status, tags=tags, external_url=PR)
                    for apply in (False, True):
                        out = run(
                            board,
                            one,
                            apply=apply,
                            exclude=WORDS,
                            waits={1: [7]},
                            runs=[],
                            pr=lambda url: {"status": "merged"},
                            facts_turn=lambda: contextlib.nullcontext(True),
                        )
                        self.assertEqual(out["counts"]["review_in_paperclip"], 1)
                        self.assertNotIn("updated", out["counts"])
                    self.assertEqual((board.writes, board.docs), ([], {}))

    def test_steps_of_review_that_come_right_before_the_change(self):
        board = Board(card(1))
        board.before_read = lambda c: c.update(executionPolicy={"stages": [1]})
        out = run(board, task(1, "done"))
        self.assertEqual(
            (out["counts"], board.writes), ({"review_in_paperclip": 1}, [])
        )
        board = Board(card(1))
        del board.cards["0001"]["executionPolicy"]  # an answer that does not say it
        with mock.patch.object(t, "all_cards", lambda call: [card(1)]):
            out = run(board, task(1, "done"))
        self.assertEqual(
            (out["counts"], board.writes), ({"review_in_paperclip": 1}, [])
        )

    def test_no_write_names_an_agent_or_a_blocker_or_comments_on_a_task(self):
        board = Board(*(card(n) for n in range(1, 6)))
        states = ("todo", "blocked", "in_progress", "done", "cancelled")
        tasks = [
            task(n, s, tags=["agent:claude", "repo:me/shop"], external_url=PR)
            for n, s in enumerate(states, 1)
        ]
        run(
            board,
            *tasks,
            new=[task(6, "in_progress")],
            exclude=WORDS,
            waits={1: [2], 2: [3]},
            runs=[{"host": "wsl", "task_number": 1}],
            pr=lambda url: {"status": "merged"},
            openbot=CHAT,
            facts_turn=lambda: contextlib.nullcontext(True),
        )
        self.assertGreater(len(board.writes), 10)
        never = {"assigneeAgentId", "blockedByIssueIds", "comment", "reopen", "resume"}
        for _, body in board.writes:
            self.assertFalse(never & set(body), body)
            self.assertIn(body.get("assigneeUserId"), (None, ME))
        self.assertEqual(board.comments, [])


if __name__ == "__main__":
    unittest.main()
