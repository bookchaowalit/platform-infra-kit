"""python3 -m unittest task_live_test   (made-up data only, no network)"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import task_live as t
from task_projection import ASSIGNMENT_FIELDS
from task_sync import SyncError

ME = "owner-1"
START = 1766720640  # 26 Dec 2025 10:44 in Bangkok


def run(headline="ขั้นที่ 1 จาก 4: หาข้อมูลจากเว็บ", sign=START, **more):
    return {
        "run_id": "wsl-1",
        "task_number": 1,
        "kind": "scheduled",
        "host": "wsl",
        "host_label": "WSL",
        "provider": "claude",
        "attempt": 1,
        "created": START,
        "phase": "working",
        "state": "working",
        "outcome": None,
        "pr": None,
        "progress": {"now": headline, "last_seen": sign},
        "headline": headline,
        "lines": ["▶️ 1. หาข้อมูลจากเว็บ · 10:44", "   🔴 รอบ 1 · 10:44"],
        **more,
    }


def over(**more):
    return run("จบแล้ว", phase="ended", state="complete", **more)


class Board:
    """Paperclip as far as this job uses it; a write on an old revision is refused as there."""

    def __init__(self, number=1, **card):
        self.doc, self.products, self.writes, self.lists = None, [], [], 0
        self.card = {
            "id": "c1",
            "kvLabels": {"empire-task": str(number), "empire-task-uuid": "u1"},
            **dict.fromkeys(ASSIGNMENT_FIELDS),
            **card,
        }

    def __call__(self, method, path, body=None):
        parts = path.split("?")[0].split("/")[1:]
        if method != "GET":
            self.writes.append((method, path))
        if parts[0] == "companies":
            self.lists += 1
            return [self.card]
        if parts[0] == "work-products":
            self.products[int(parts[1])].update(body)
            return self.products[int(parts[1])]
        if len(parts) == 2:
            return self.card
        if parts[2] == "work-products":
            if method == "POST":
                self.products.append({"id": str(len(self.products)), **body})
            return self.products
        if method == "PUT":
            base = self.doc and self.doc["latestRevisionId"]
            if base != body["baseRevisionId"]:
                raise SyncError("Paperclip answered 409 to PUT")
            self.doc = {
                **body,
                "key": parts[3],
                "latestRevisionId": str(int(base or 0) + 1),
            }
        if len(parts) == 4:
            return self.doc
        return [{"key": self.doc["key"]}] if self.doc else []


class LiveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(t, "SEEN", Path(tmp.name) / "live.json")
        patch.start()
        self.addCleanup(patch.stop)
        self.now = 1000.0

    def sleep(self, seconds):
        self.now += seconds

    def go(self, board, *looks):
        """--apply over these answers of the records, the last one again and again until it is quiet."""
        left = list(looks)
        with contextlib.redirect_stdout(io.StringIO()):
            t.apply(
                board,
                ME,
                lambda: left.pop(0) if len(left) > 1 else left[0],
                self.sleep,
                lambda: self.now,
            )

    def wait(self, *answers):
        left = list(answers)
        got = t.wait(lambda: left.pop(0), self.sleep, lambda: self.now)
        self.assertEqual(got, t.WAITING)
        return len(answers) - len(left)

    def test_the_steps_are_changed_in_place_and_only_when_they_change(self):
        board, second = Board(), run("ขั้นที่ 2 จาก 4: เขียนเอกสาร")
        self.go(board, [run()], [run()], [second], [over()])
        self.assertEqual(board.doc["latestRevisionId"], "3")
        self.assertIn("**จบแล้ว**", board.doc["body"])
        self.assertEqual((len(board.products), board.lists), (1, 1))
        before = len(board.writes)
        self.go(board, [over()])
        t.SEEN.unlink()  # also when it forgot what it wrote
        self.go(board, [over()])
        self.assertEqual(len(board.writes), before)

    def test_what_the_card_says(self):
        text = t.text_of([run(attempt=2), over()])
        self.assertIn("**ขั้นที่ 1 จาก 4: หาข้อมูลจากเว็บ**", text)
        self.assertIn("ครั้งที่ 2 · claude · WSL · เริ่ม 26 Dec 10:44", text)
        self.assertIn("- ▶️ 1. หาข้อมูลจากเว็บ · 10:44\n  - 🔴 รอบ 1 · 10:44\n", text)
        self.assertIn("รอบก่อนหน้า\n\n- 26 Dec 10:44 · จบแล้ว", text)

    def test_the_last_sign_is_written_at_most_once_a_minute(self):
        board = Board()
        self.go(board, *([run(sign=START + 60 * k)] for k in range(13)), [over()])
        signs = [path for _, path in board.writes if "work-products" in path]
        self.assertEqual(len(signs), 4)  # at 0, 60 and 120 seconds, and at the end
        self.assertEqual(len([p for _, p in board.writes if "documents" in p]), 2)

    def test_a_card_that_is_missing_or_somebodys_is_left_alone(self):
        agent = {next(f for f in ASSIGNMENT_FIELDS if f != "assigneeUserId"): "a"}
        for board in (Board(2), Board(parentId="p"), Board(**agent)):
            t.SEEN.unlink(missing_ok=True)
            self.go(board, [run()])  # it goes on for ever: the job lets go all the same
            self.assertEqual((board.writes, board.lists), ([], 1))
            began = self.now
            self.wait(*([[run()]] * 100))  # and looks for the card again later
            self.assertGreaterEqual(self.now - began, t.AGAIN - 2 * t.QUIET)

    def test_a_document_of_somebody_else_is_not_written_over(self):
        board = Board()
        board.doc = {"key": t.DOCUMENT, "title": "notes", "latestRevisionId": "1"}
        self.go(board, [run()])
        self.assertEqual(board.writes, [])

    def test_waiting_ends_with_a_run_or_news(self):
        self.assertEqual(self.wait(None, [], [run()]), 3)
        self.assertEqual(self.wait([over()]), 1)
        self.go(Board(), [over()])
        self.assertEqual(self.wait([over()], [over()], [run()]), 3)

    def test_records_that_cannot_be_read_write_nothing(self):
        fake = mock.Mock(return_value=mock.Mock(stdout="usage: ..."))
        self.assertIsNone(t.read_runs(fake))
        board = Board()
        self.go(board, None)
        self.assertEqual(board.writes, [])


if __name__ == "__main__":
    unittest.main()
