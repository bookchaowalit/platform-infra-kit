"""python3 -m unittest task_live_test   (made-up data only, no network)"""

import contextlib
import fcntl
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import task_facts
import task_links
import task_live as t
import task_sync
from task_projection import ASSIGNMENT_FIELDS
from task_sync import SyncError

ME = "owner-1"
AGENT = task_links.KINDS["agent"][1]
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
        "repo": "bookchaowalit/demo",
        "branch": "",
        "progress": {"last_seen": sign},
        "headline": headline,
        "lines": ["▶️ 1. หาข้อมูลจากเว็บ · 10:44", "   🔴 รอบ 1 · 10:44"],
        **more,
    }


def over(**more):
    return run("จบแล้ว", phase="ended", state="complete", **more)


class Board:
    """Paperclip as far as this job uses it; a write on an old revision is refused as there."""

    def __init__(self, **card):
        self.doc, self.products, self.writes, self.locked = None, [], [], False
        self.card = {
            "id": "c1",
            "kvLabels": {"empire-task": "1", "empire-task-uuid": "u1"},
            **dict.fromkeys(ASSIGNMENT_FIELDS),
            **dict.fromkeys(("executionPolicy", "executionState")),
            **card,
        }

    def __call__(self, method, path, body=None):
        parts = path.split("?")[0].split("/")[1:]
        if method != "GET":
            self.writes.append((method, path))
        if parts[0] == "work-products":
            self.products[int(parts[1])].update(body)
            return self.products[int(parts[1])]
        if len(parts) == 2:
            return self.card
        if parts[2] == "work-products":
            if method == "POST":
                self.products.append({"id": str(len(self.products)), **body})
            return self.products
        if method == "PUT" and self.locked:
            raise SyncError("Paperclip answered 409 to PUT")
        if method == "PUT":
            base = self.doc and self.doc["latestRevisionId"]
            if base != body["baseRevisionId"]:
                raise SyncError("Paperclip answered 409 to PUT")
            self.doc = {
                **body,
                "key": parts[3],
                "latestRevisionId": str(int(base or 0) + 1),
            }
        if len(parts) == 4 and not self.doc:
            raise SyncError("Paperclip answered 404 to GET")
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
        state = mock.patch.object(t, "STATE", Path(tmp.name))
        state.start()
        self.addCleanup(state.stop)
        self.now = 1000.0
        words = {"PAPERCLIP_SYNC_EXCLUDE": "secret-client", "PAPERCLIP_SETTINGS": ""}
        env = mock.patch.dict(os.environ, words)
        env.start()
        self.addCleanup(env.stop)
        conf = mock.patch.object(task_sync, "CONF", Path(tmp.name) / "settings.conf")
        conf.start()
        self.addCleanup(conf.stop)
        turn = mock.patch.object(task_sync, "LIVE", Path(tmp.name) / "live.json")
        turn.start()
        self.addCleanup(turn.stop)
        file = mock.patch.object(t, "CARDS", Path(tmp.name) / "cards.json")
        file.start()
        self.addCleanup(file.stop)
        self.cards({"1": ["c1", "u1", 5]}, at=1000.0)

    def cards(self, cards, at):
        listed = {
            "at": at,
            "words": t.words_mark(),
            "cards": {n: [*c, None][:4] for n, c in cards.items()},
        }
        t.CARDS.write_text(json.dumps(listed))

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
        got = t.RELOAD
        while got == t.RELOAD:  # as task_sync.sh does
            got = t.wait(lambda: left.pop(0), self.sleep, lambda: self.now)
        self.assertEqual(got, t.WAITING)
        return len(answers) - len(left)

    def test_the_steps_are_changed_in_place_and_only_when_they_change(self):
        board, second = Board(), run("ขั้นที่ 2 จาก 4: เขียนเอกสาร")
        self.go(board, [run()], [run()], [second], [over()])
        self.assertEqual(board.doc["latestRevisionId"], "3")
        self.assertIn("**จบแล้ว**", board.doc["body"])
        self.assertEqual(len(board.products), 1)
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
        other = {"empire-task": "1", "empire-task-uuid": "u2"}
        mine = {"empire-task": "1", "empire-task-uuid": "u1"}
        two = {"empire-task": "2", "empire-task-uuid": "u1"}
        for board in (
            Board(kvLabels=other),
            Board(kvLabels=two),
            Board(kvLabels={**mine, "empire-version": "6"}),
            Board(kvLabels={**mine, "empire-version": "x"}),
            Board(parentId="p"),
            Board(**agent),
            Board(executionPolicy={"stages": [{"type": "review"}]}),
        ):
            t.SEEN.unlink(missing_ok=True)
            self.cards({"1": ["c1", "u1", 5]}, at=self.now)
            self.go(board, [run()])  # it goes on for ever: the job lets go all the same
            self.assertEqual(board.writes, [])
            began = self.now
            self.wait(*([[run()]] * 100))  # and looks for the card again later
            self.assertGreaterEqual(self.now - began, t.AGAIN - 2 * t.QUIET)

    def test_a_card_that_paperclip_refuses_does_not_stop_the_others(self):
        rows = [run(), run(task_number=2, run_id="wsl-2")]
        for code in (400, 413, 422):
            for where in ("documents", "work-products"):
                with self.subTest(code=code, where=where):
                    t.SEEN.unlink(missing_ok=True)
                    self.cards(
                        {"1": ["c1", "u1", 5], "2": ["c2", "u2", 5]}, at=self.now
                    )
                    labels = {"empire-task": "2", "empire-task-uuid": "u2"}
                    bad, good = Board(), Board(id="c2", kvLabels=labels)

                    def call(
                        method,
                        path,
                        body=None,
                        bad=bad,
                        good=good,
                        code=code,
                        where=where,
                    ):
                        if "/c1" not in path:
                            return good(method, path, body)
                        if method != "GET" and where in path:
                            raise SyncError(f"Paperclip answered {code} to {method}")
                        return bad(method, path, body)

                    self.go(call, rows)
                    self.assertTrue(good.doc and good.products)

    def test_a_document_of_somebody_else_is_not_written_over(self):
        board = Board()
        board.doc = {"key": t.DOCUMENT, "title": "notes", "latestRevisionId": "1"}
        self.go(board, [run()])
        self.assertEqual(board.writes, [])

    def test_the_facts_of_the_sync_stay_and_an_old_document_goes_on(self):
        for title, body, facts in (
            (t.TITLE, task_facts.join("- PR: ยังไม่มี PR", ""), "- PR: ยังไม่มี PR"),
            (t.TITLE, "**ขั้นเก่า**\n", ""),
        ):
            t.SEEN.unlink(missing_ok=True)
            board = Board()
            board.doc = {"title": title, "body": body, "latestRevisionId": "1"}
            self.go(board, [over()])
            got = task_facts.split(board.doc)
            self.assertEqual(got, (facts, t.text_of([over()]).strip()))
            # an older version of this job writes to a document with this title only
            self.assertEqual(board.doc["title"], "ความคืบหน้าของ AI (สด)")

    def test_a_document_without_its_text_is_not_written_over(self):
        for more in ({"latestRevisionId": "1"}, {"body": "x"}):
            t.SEEN.unlink(missing_ok=True)
            board = Board()
            board.doc = {"title": t.TITLE, **more}
            self.go(board, [over()])
            self.assertEqual([p for _, p in board.writes if "documents" in p], [])

    def test_words_that_stay_out_and_cards_the_sync_did_not_name(self):
        board = Board()
        pr = "https://github.com/bookchaowalit/secret-client/pull/7"
        self.go(board, [over(pr=pr)])
        self.go(board, [over(), over(repo="bookchaowalit/Secret-Client")])
        self.go(board, [{k: v for k, v in over().items() if k != "repo"}])
        with mock.patch.dict(os.environ, {"PAPERCLIP_SYNC_EXCLUDE": ""}):
            self.go(board, [over()])
        self.cards({"2": ["c2", "u2", 5]}, at=self.now)
        self.go(board, [over()])
        self.cards({"1": ["c1", "u1", 5]}, at=self.now - t.CARDS_AGE)
        self.go(board, [over()])
        self.assertEqual(board.writes, [])
        self.cards({"1": ["c1", "u1", 5]}, at=self.now)
        self.go(board, [over()])
        self.assertIn("จบแล้ว", board.doc["body"])

    def test_a_pattern_is_held_against_each_name_as_it_is(self):
        board = Board()
        for pattern, name in (("^o/hidden$", "o/hidden"), ("ลับ", "o/งานลับ")):
            with mock.patch.dict(os.environ, {"PAPERCLIP_SYNC_EXCLUDE": pattern}):
                self.go(board, [over(repo=name)])
                task = {"external_url": None}
                self.assertTrue(
                    task_links.stays_out(task, [{"repo": name}], t.exclude())
                )
        self.assertEqual(board.writes, [])

    def test_a_list_made_with_other_words_names_no_card(self):
        board = Board()
        with mock.patch.dict(os.environ, {"PAPERCLIP_SYNC_EXCLUDE": "one more"}):
            self.go(board, [over()])
        self.assertEqual(board.writes, [])
        both = re.compile("(?=.*project-x)(?=.*internal)")
        self.assertTrue(task_links.named(both, ["project-x", None, "internal"]))
        self.assertFalse(task_links.named(both, ["project-x"]))

    def test_a_wait_ends_to_read_the_settings_and_gives_the_title_back(self):
        t.save({n: ["said", self.now, "c1", START] for n in "12"})
        self.cards({}, at=self.now)
        self.assertEqual(t.wait(lambda: None, self.sleep, lambda: self.now), t.RELOAD)
        self.assertEqual(list(t.load()), ["1", "2"])  # the records were not read
        self.assertEqual(
            t.wait(lambda: [over()], self.sleep, lambda: self.now), t.RELOAD
        )
        self.assertEqual(
            [(n, v[1] > 0) for n, v in t.load().items()], [("1", True), ("2", False)]
        )
        self.assertFalse(t.release(t.load(), {1: []}, self.now, []))  # said once
        old = {"2": ["", 0, "c1", self.now - 3 * 86400]}
        self.assertTrue(t.release(old, {}, self.now, []))
        self.assertEqual(old, {})

    def test_new_settings_stop_the_writing_at_once(self):
        board = Board()

        def call(method, path, body=None):
            if method == "GET" and path.endswith(t.DOCUMENT):
                task_sync.CONF.write_text("changed")
            return board(method, path, body)

        self.go(call, [run()])
        self.assertEqual((board.writes, t.load()), ([], {}))
        began = self.now
        self.assertEqual(t.wait(list, self.sleep, lambda: self.now), t.RELOAD)
        self.assertEqual(self.now - began, t.EVERY)

    def test_settings_that_change_while_the_state_is_kept_stop_the_write(self):
        board, save = Board(), t.save

        def slow(seen):
            save(seen)
            task_sync.CONF.write_text("changed")

        with mock.patch.object(t, "save", slow):
            self.go(board, [run()])
        self.assertEqual((board.writes, t.load()), ([], {}))

    def test_what_is_taken_out_of_the_settings_is_gone_in_the_next_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            here = Path(tmp)
            (here / ".config").mkdir()
            conf = here / ".config" / "paperclip-task-sync.conf"
            conf.write_text("AGENT_RUNS_DIR=/old\nPAPERCLIP_SYNC_EXCLUDE=a\n")
            shutil.copy(Path(t.__file__).with_name("task_sync.sh"), here)
            (here / "task_live.py").write_text(  # (writes what it was given, and ends)
                "import os, pathlib, sys\n"
                f"out, conf = pathlib.Path({str(here / 'out')!r}), pathlib.Path({str(conf)!r})\n"
                "names = ('AGENT_RUNS_DIR', 'PAPERCLIP_SYNC_EXCLUDE')\n"
                "first = not out.exists()\n"
                "with out.open('a') as f:\n"
                "    print([os.environ.get(k) for k in names], file=f)\n"
                "conf.write_text('PAPERCLIP_SYNC_EXCLUDE=b')\n"
                "sys.exit(11 if first else 3)\n"
            )
            env = {"HOME": tmp, "PATH": os.environ["PATH"]}
            env["PAPERCLIP_SYNC_EXCLUDE"] = "from before"
            line = ["bash", str(here / "task_sync.sh"), "--live"]
            got = subprocess.run(line, check=False, env=env, timeout=30)
            said = (here / "out").read_text().splitlines()
            conf.write_text("")  # what was there before is not used
            line[-1] = "--live-look"
            subprocess.run(line, check=False, env=env, timeout=30)
            last = (here / "out").read_text().splitlines()[-1]
        self.assertEqual(last, "[None, None]")
        self.assertEqual((got.returncode, said), (3, ["['/old', 'a']", "[None, 'b']"]))

    def test_a_right_title_is_kept_as_the_newest_runs(self):
        board, old, new = Board(), run(created=START), run(created=START + 60)
        rows = [({"number": 1}, "c1")]

        def sync(runs):
            task_links.sync_links(
                board,
                rows,
                runs,
                mock.Mock(return_value=None),
                True,
                ours=lambda *_: True,
                agent_turn=task_sync.agent_turn,
            )

        with mock.patch.object(
            task_sync, "titled"
        ):  # (a title from before it was kept)
            sync([new])
        self.assertEqual(task_sync.titles(), {})
        sync([new])
        self.assertEqual(
            (task_sync.titles()["c1"][0], len(board.writes)), (START + 60, 1)
        )
        sync([old])  # the Mac's report is gone
        self.assertEqual(len(board.writes), 1)

    def test_words_are_looked_for_in_all_runs_of_a_task(self):
        rows = [over(branch="internal"), over(repo="o/project-x")]
        for pattern, shown in (
            ("(?=.*project-x)(?=.*internal)", False),
            ("project-x.*null", False),
            ("project-y", True),
        ):
            with mock.patch.dict(os.environ, {"PAPERCLIP_SYNC_EXCLUDE": pattern}):
                self.cards({"1": ["c1", "u1", 5]}, at=self.now)
                cards = t.cards_of(self.now, t.by_task(rows))
                self.assertEqual(bool(cards), shown)

    def test_a_new_step_is_in_the_title_at_once(self):
        board = Board()

        second = run("ขั้นที่ 2 จาก 4: เขียนเอกสาร")
        titles = []

        def call(method, path, body=None):
            if method != "GET" and "work-products" in path:
                titles.append((self.now, body["title"]))
            return board(method, path, body)

        self.go(call, [run()], [second], [over()])
        self.assertIn("เขียนเอกสาร", titles[1][1])
        self.assertEqual(titles[1][0] - titles[0][0], t.EVERY)

    def test_a_run_that_began_since_is_held_against_the_tasks_link(self):
        board = Board()
        link = "https://github.com/o/project-x/pull/1"
        both = {"PAPERCLIP_SYNC_EXCLUDE": "(?=.*project-x)(?=.*internal)"}
        with mock.patch.dict(os.environ, both):
            self.cards({"1": ["c1", "u1", 5, link]}, at=self.now)
            self.go(board, [over(branch="internal")])
            self.assertEqual(board.writes, [])
            self.go(board, [over(branch="public")])
            self.assertEqual(len(board.writes), 2)

    def test_a_run_that_is_not_shown_keeps_the_task_out_too(self):
        said = {"whole": True, "runs": [over()], "places": []}
        for repo, shown in (("o/demo", [1]), ("o/secret-x", [])):
            said["places"] = [
                {
                    "run_id": "wsl-1",
                    "task_number": 1,
                    "repo": repo,
                    "branch": "",
                    "pr": "",
                }
            ]
            fake = mock.Mock(return_value=mock.Mock(stdout=json.dumps(said)))
            with mock.patch.dict(os.environ, {"PAPERCLIP_SYNC_EXCLUDE": "secret-x"}):
                self.assertEqual(list(t.by_task(t.read_runs(fake))), shown)

    def test_a_pattern_for_the_whole_list_sees_each_run_once(self):
        said = {"whole": True, "runs": [over()], "places": []}
        said["places"] = [
            {"run_id": "wsl-1", "task_number": 1, "repo": "o/x", "branch": "", "pr": ""}
        ]
        fake = mock.Mock(return_value=mock.Mock(stdout=json.dumps(said)))
        rows = t.read_runs(fake)
        self.assertEqual(t.everywhere(rows), said["places"])

    def test_a_run_that_nobody_can_place_stops_the_reading(self):
        place = {"run_id": "mac-9", "task_number": 1, "repo": "o/x", "branch": ""}
        said = {"whole": True, "runs": [over()], "places": [place]}
        fake = mock.Mock(return_value=mock.Mock(stdout=json.dumps(said)))
        self.assertIsNone(t.read_runs(fake))

    def test_a_pattern_for_the_whole_list_waits_for_the_tasks_own_link(self):
        with mock.patch.dict(os.environ, {"PAPERCLIP_SYNC_EXCLUDE": r"^\[null,"}):
            self.assertEqual(list(t.by_task([over()])), [1])

    def test_waiting_keeps_what_another_one_wrote_meanwhile(self):
        old = {"2": ["said", self.now, "c1", self.now]}
        new = {**old, "3": ["new", self.now, "c3", self.now]}
        t.save(old)

        def reader():  # the other one writes after this one read the state
            t.save(new)
            return [over()]

        t.wait(reader, self.sleep, lambda: self.now)
        self.assertEqual(t.load(), new)

    def test_a_card_that_was_made_private_or_hidden_is_left(self):
        for more in (
            {"visibility": "private"},
            {"hiddenAt": "2026-12-26"},
            {"harnessKind": "x"},
        ):
            board = Board()

            def call(method, path, body=None, more=more, board=board):
                got = board(method, path, body)
                return {**got, **more} if path == "/issues/c1" else got

            t.save({})
            self.go(call, [over()])
            self.assertEqual(board.writes, [])

    def test_waiting_leaves_the_state_to_the_one_that_writes(self):
        before = {"2": ["said", self.now, "c1", self.now]}
        t.save(before)
        with t.writing() as first, t.writing() as second:
            self.assertEqual((first, second), (True, False))
            self.wait([over()])
            self.assertEqual(t.load(), before)

    def test_an_older_run_does_not_take_the_place_of_a_newer_one(self):
        board = Board()
        newer = {**over(created=START + 60), "headline": "รอบบน Mac"}
        self.go(board, [newer, over()])
        writes = len(board.writes)
        self.go(board, [], [over()])  # the Mac's report is not there for now
        self.assertEqual(len(board.writes), writes)
        self.assertIn("รอบบน Mac", board.doc["body"])
        self.go(board, [over(created=START + 120)])
        self.assertGreater(len(board.writes), writes)

    def test_the_run_in_the_document_is_known_when_the_title_fails(self):
        for error in (None, SyncError("Paperclip answered 500 to POST")):
            board = Board()
            t.SEEN.unlink(missing_ok=True)
            with (
                mock.patch.object(
                    t, "write_sign", return_value=False, side_effect=error
                ),
                contextlib.suppress(SyncError),
            ):
                self.go(board, [over(created=START + 60)])
            self.assertEqual(t.load()["1"][3], START + 60)
            writes = len(board.writes)
            self.now += t.AGAIN + 1
            self.cards({"1": ["c1", "u1", 5]}, at=self.now)
            self.go(board, [over()])
            self.assertEqual(len(board.writes), writes)

    def test_a_quiet_title_shows_the_ais_own_last_sign(self):
        board = Board()
        self.go(board, [run(state="stale", last_activity=1.0, sign=START)])
        self.assertIn("last sign 01 Jan 07:00", board.products[0]["title"])

    def test_one_that_writes_already_is_no_quiet_end(self):
        with (
            t.writing(),
            mock.patch.object(t.sys, "argv", ["task_live.py", "--apply"]),
            mock.patch.dict(t.os.environ, {t.KEY_NAME: "made-up"}),
            self.assertRaises(SyncError),
        ):
            t.main()

    def test_a_run_that_goes_quiet_gets_another_title(self):
        board = Board()
        self.go(board, [run()], [run(state="unknown")])
        self.assertNotIn("AI working", board.products[0]["title"])
        self.assertEqual(board.doc["latestRevisionId"], "1")
        self.go(board, [run()])
        self.cards({"1": ["c1", "u1", 5]}, at=self.now)
        self.assertEqual(self.wait([run(state="unknown")]), 1)  # also after a restart

    def test_another_card_for_the_task_is_tried_at_once(self):
        locked, board = Board(), Board()
        locked.locked = True

        def call(method, path, body=None):
            return (locked if "/c1" in path else board)(method, path, body)

        def later(seconds):
            self.now += seconds
            self.cards({"1": ["c3", "u1", 5]}, at=self.now)

        with contextlib.redirect_stdout(io.StringIO()):
            left, began = [[run()], [run()], []], self.now
            t.apply(
                call,
                ME,
                lambda: left.pop(0) if len(left) > 1 else left[0],
                later,
                lambda: self.now,
            )
        self.assertLess(self.now - began, t.AGAIN)
        self.assertIsNone(locked.doc)
        self.assertIsNotNone(board.doc)

    def test_a_locked_document_does_not_stop_the_other_cards(self):
        locked, board = Board(), Board()
        locked.locked = True
        board.card["kvLabels"] = {"empire-task": "2", "empire-task-uuid": "u2"}
        self.cards({"1": ["c1", "u1", 5], "2": ["c2", "u2", 5]}, at=self.now)

        def call(method, path, body=None):
            return (locked if "/c1" in path else board)(method, path, body)

        self.go(call, [run(), {**run(), "task_number": 2}], [])
        self.assertIsNone(locked.doc)
        self.assertIn("ขั้นที่ 1", board.doc["body"])

    def test_a_card_claimed_between_two_writes_and_a_new_card(self):
        board = Board()

        def claimed(method, path, body=None):
            got = board(method, path, body)
            if method == "PUT":
                board.card["parentId"] = "p"
            return got

        self.go(claimed, [over()])
        self.assertEqual(len(board.writes), 1)
        first, second = Board(), Board()
        t.SEEN.unlink()
        self.go(first, [over()])
        self.cards({"1": ["c2", "u1", 5]}, at=self.now)
        self.go(second, [over()])
        self.assertEqual(second.doc["body"], first.doc["body"])

    def test_a_task_taken_off_the_list_during_the_look(self):
        board = Board()

        def private(method, path, body=None):
            if method == "GET" and path.endswith(t.DOCUMENT):
                self.cards({}, at=self.now)
            return board(method, path, body)

        self.go(private, [over()], [])
        self.assertEqual(board.writes, [])

    def test_the_list_does_not_change_during_a_write(self):
        board, free = Board(), []

        def call(method, path, body=None):
            if method != "GET":
                with (t.SEEN.with_name("agent.lock")).open("w") as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        free.append(path)
                    except BlockingIOError:
                        pass
            return board(method, path, body)

        self.go(call, [over()], [])
        self.assertEqual((len(board.writes), free), (2, []))

    def test_a_list_made_anew_during_the_look(self):
        board = Board()

        def refreshed(method, path, body=None):
            if method == "GET" and path.endswith(t.DOCUMENT):
                self.now += 1
                self.cards({"1": ["c1", "u1", 6]}, at=self.now)
            return board(method, path, body)

        self.go(refreshed, [over()], [])
        self.assertEqual(len(board.writes), 2)

    def test_an_imported_card_is_known_by_its_text(self):
        labels = {"empire-task": "1"}
        text = "สำเนาจาก Solo Empire งาน #{} (สถานะตอนนำเข้า: todo)"
        for number, written in ((2, 0), (None, 0), (1, 2)):
            words = text.format(number) if number else ""
            board = Board(kvLabels=labels, description=words)
            t.SEEN.unlink(missing_ok=True)
            self.cards({"1": ["c1", "u1", 5]}, at=self.now)
            self.go(board, [over()], [])
            self.assertEqual(len(board.writes), written)

    def test_the_sync_leaves_what_is_live(self):
        board, rows = Board(), [({"number": 1}, "c1")]
        with mock.patch.object(task_sync.time, "time", lambda: self.now):
            for owned in (True, False):
                self.go(board, [over()])
                self.now += 0 if owned else task_sync.LIVE_OWNS + 60
                old = [run(last_activity=START)]
                pr = mock.Mock(return_value=None)
                turn = task_sync.agent_turn
                task_links.sync_links(board, rows, old, pr, True, agent_turn=turn)
                [got] = [p for p in board.products if p["externalId"] == AGENT]
                self.assertEqual("AI working" in got["title"], not owned)

    def test_the_syncs_look_and_a_new_card_see_whose_title_it_is(self):
        board = Board()
        self.go(board, [over()])
        with mock.patch.object(task_sync.time, "time", lambda: self.now):
            for card, live in (("c1", True), ("c9", False)):
                with task_sync.agent_turn(1, card) as turn:
                    self.assertEqual(turn.live, live)
            later = self.now + task_sync.LIVE_OWNS + 1
            for began, live in ((START - 60, True), (START, False), (0, False)):
                with (
                    mock.patch.object(task_sync.time, "time", lambda: later),
                    task_sync.agent_turn(1, "c1", began) as turn,
                ):
                    self.assertEqual(turn.live, live)
            looked = task_links.sync_links(
                board,
                [({"number": 1}, "c1")],
                [run(last_activity=START)],
                mock.Mock(return_value=None),
                False,
                agent_turn=task_sync.agent_turn,
            )
        self.assertEqual(looked["written"], 0)

    def test_a_title_never_goes_back_to_an_older_run(self):
        board = Board()
        # by the sync; one that was not written holds nothing up
        for wrote in (False, True):
            with task_sync.agent_turn(1, "c1", START + 60) as turn:
                self.assertFalse(turn.live)
                turn.wrote = wrote
            with task_sync.agent_turn(1, "c1", START) as turn:
                self.assertEqual(turn.live, wrote)
        self.go(board, [over()])
        self.assertEqual(board.writes, [])  # neither the title nor the steps
        self.go(board, [over(created=START + 60)])
        self.assertEqual(len(board.products), 1)
        rows = {"1": [t.NO_CARD, self.now, "c1", START + 90]}  # tried in vain since
        task_sync.LIVE.write_text(json.dumps(rows))
        with task_sync.agent_turn(1, "c1", START + 60) as turn:
            self.assertTrue(turn.live)

    def test_a_write_whose_answer_was_lost_is_not_undone_by_an_older_run(self):
        for lost in ("PUT", "POST"):
            board = Board()
            t.SEEN.unlink(missing_ok=True)
            task_sync.LIVE.with_name("titles.json").unlink(missing_ok=True)

            def call(method, path, body=None, board=board, lost=lost):
                got = board(method, path, body)
                if method == lost:
                    raise SyncError(f"Paperclip did not answer ({method})")
                return got

            with self.assertRaises(SyncError):
                self.go(call, [over(created=START + 60)])
            made = len(board.writes)
            self.go(board, [over()])
            self.assertEqual(len(board.writes), made)
            self.go(board, [over(created=START + 60)])  # the same run goes on
            self.assertEqual(len(board.products), 1)

    def test_a_document_refused_for_the_key_leaves_the_state_as_it_was(self):
        for before in ({}, {"1": ["", 0, "c1", START - 60]}):
            board = Board()
            t.save(before)

            def call(method, path, body=None, board=board):
                if method == "PUT":
                    raise SyncError(
                        "Paperclip refused the key: run task_sync.py --login"
                    )
                return board(method, path, body)

            with self.assertRaises(SyncError):
                self.go(call, [over(created=START + 60)])
            self.assertEqual(t.load(), before)

    def test_a_card_moved_into_a_channel_gets_nothing_more(self):
        board = Board(channelId="ch1")
        self.go(board, [over()])
        self.assertEqual(board.writes, [])

    def test_a_document_that_failed_leaves_the_title_to_the_live_one(self):
        board = Board()
        self.go(board, [run()])
        at = self.now
        board.locked = True
        lines = [*run()["lines"], "\u25b6\ufe0f 2. x"]
        self.go(board, [run(lines=lines)], [])
        task_sync.titled("c1", START, at)  # (the last look let it go)
        t.save({"1": [t.NO_CARD, at, "c1", START]})
        for later, live in ((60, True), (2 * task_sync.LIVE_OWNS, False)):
            with (
                mock.patch.object(task_sync.time, "time", lambda late=later: at + late),
                task_sync.agent_turn(1, "c1", START) as turn,
            ):
                self.assertEqual(turn.live, live)

    def test_a_live_title_whose_answer_was_lost_is_the_live_ones(self):
        board = Board()

        def call(method, path, body=None):
            got = board(method, path, body)
            if method == "POST":
                raise SyncError("Paperclip did not answer (POST)")
            return got

        with self.assertRaises(SyncError):
            self.go(call, [run()])
        with (
            mock.patch.object(task_sync.time, "time", lambda: self.now + 5),
            task_sync.agent_turn(1, "c1", START) as turn,
        ):
            self.assertTrue(turn.live)
        task_sync.let_go("c1")
        with (
            mock.patch.object(task_sync.time, "time", lambda: self.now + 5),
            task_sync.agent_turn(1, "c1", START) as turn,
        ):
            self.assertFalse(turn.live)

    def test_one_that_only_waits_ends_no_title_of_the_one_that_writes(self):
        for alone in (False, True):
            t.save({"1": ["said", self.now, "c1", START]})
            task_sync.titled("c1", START, self.now)
            with contextlib.ExitStack() as stack:
                if not alone:
                    stack.enter_context(t.writing())
                self.wait([], [run(task_number=1)])
            at = task_sync.titles()["c1"][1]
            self.assertEqual(bool(at), not alone)

    def test_started_by_hand_the_file_is_known_as_it_is(self):
        task_sync.CONF.write_text("PAPERCLIP_SYNC_EXCLUDE='x'")
        with mock.patch.dict(os.environ):
            del os.environ["PAPERCLIP_SETTINGS"]
            task_sync.know_settings()
            self.assertTrue(task_sync.same_settings())
            task_sync.CONF.write_text("PAPERCLIP_SYNC_EXCLUDE='y'")
            self.assertFalse(task_sync.same_settings())

    def test_the_words_change_while_the_sync_reads_the_card(self):
        def ours(*_):
            task_sync.CONF.write_text("PAPERCLIP_SYNC_EXCLUDE='more'")
            return True

        board = Board()
        got = task_links.sync_links(
            board,
            [({"number": 1}, "c1")],
            [run()],
            mock.Mock(return_value=None),
            True,
            ours=lambda *_: True,
            agent_turn=task_sync.agent_turn,
        )
        self.assertEqual((got["written"], len(board.writes)), (1, 1))
        again = [run(headline="x")]
        links = {"agent_turn": task_sync.agent_turn, "ours": ours}
        task_links.sync_links(
            board, [({"number": 1}, "c1")], again, mock.Mock(), True, **links
        )
        self.assertEqual(len(board.writes), 1)

    def test_the_sync_writes_no_title_after_the_words_changed(self):
        with task_sync.agent_turn(1, "c1", START) as turn:
            self.assertFalse(turn.live)
        task_sync.CONF.write_text("PAPERCLIP_SYNC_EXCLUDE='more'")
        with task_sync.agent_turn(1, "c1", START) as turn:
            self.assertTrue(turn.live)

    def test_a_document_that_paperclip_refused_holds_no_older_run_up(self):
        board = Board()
        board.locked = True
        self.go(board, [over(created=START + 60)])
        self.assertEqual(t.load()["1"][3], 0)

    def test_a_lost_title_of_the_sync_counts_and_a_refused_one_does_not(self):
        for words, counts in (
            ("did not answer (PATCH)", True),
            ("answered 409 to PATCH", False),
            ("did not answer (GET)", False),
            ("answered 502 to POST", True),
        ):
            with (
                self.assertRaises(SyncError),
                task_sync.agent_turn(1, "c1", START + 60),
            ):
                raise SyncError(f"Paperclip {words}")
            self.assertEqual(task_sync.may_title("c1", START), not counts)
            task_sync.LIVE.with_name("titles.json").unlink(missing_ok=True)

    def test_the_look_names_a_title_that_only_gets_a_new_sign(self):
        tasks, cards = {1: [run()]}, {1: ("c1", "u1", 5)}
        seen = {"1": [t.digest(tasks[1], "c1"), self.now, "c1", START]}
        self.assertEqual(t.titles_due(tasks, seen, self.now, cards), [1])
        self.assertEqual(t.titles_due(tasks, {}, self.now, cards), [])  # with its steps

    def test_a_title_that_paperclip_refused_is_not_counted(self):
        def refuse(*_):
            raise SyncError("Paperclip answered 409 (PATCH)")

        with (
            mock.patch.object(t.task_links, "write_product", refuse),
            self.assertRaises(SyncError),
        ):
            t.write_sign(Board(), "c1", over(), lambda: True)
        self.assertTrue(task_sync.may_title("c1", START - 60))
        t.write_sign(Board(), "c1", over(), lambda: True)
        self.assertFalse(task_sync.may_title("c1", START - 60))

    def test_the_syncs_title_names_no_step_of_a_run_that_nobody_can_place(self):
        for bad, named in (
            ({}, True),
            ({"repo": None}, False),
            ({"branch": None}, False),
        ):
            title = task_links.agent_of([run(), run(**bad)])["title"]
            self.assertEqual("หาข้อมูล" in title, named)
            self.assertTrue(title.startswith("AI working"))

    def test_a_run_whose_place_is_not_known_keeps_the_task_out(self):
        place = {
            "run_id": "wsl-1",
            "task_number": 1,
            "repo": "",
            "branch": "",
            "pr": None,
        }
        for bad, shown in (({}, [1]), ({"repo": None}, []), ({"branch": None}, [])):
            rows = [{**over(), "places": [place, {**place, "run_id": "wsl-0", **bad}]}]
            self.assertEqual(list(t.by_task(rows)), shown)

    def test_what_the_agent_does_this_moment_makes_no_revision(self):
        board, lines = Board(), run()["lines"]
        self.go(board, *([run(lines=[*lines, f"💬 {k}"])] for k in range(4)), [])
        self.assertEqual(board.doc["latestRevisionId"], "1")
        self.assertIn("หาข้อมูลจากเว็บ", board.products[0]["title"])

    def test_waiting_ends_with_a_run_or_news(self):
        self.assertEqual(self.wait(None, [], [run()]), 3)
        self.assertEqual(self.wait([over()]), 1)
        self.go(Board(), [over()])
        self.assertEqual(self.wait([over()], [over()], [run()]), 3)

    def test_records_that_cannot_be_read_write_nothing(self):
        fake = mock.Mock(return_value=mock.Mock(stdout="usage: ..."))
        self.assertIsNone(t.read_runs(fake))
        for whole, got in ((True, []), (False, None)):
            fake.return_value.stdout = json.dumps(
                {"whole": whole, "runs": [], "places": []}
            )
            self.assertEqual(t.read_runs(fake), got)
        fake.return_value.stdout = json.dumps({"runs": []})  # an older hub
        self.assertIsNone(t.read_runs(fake))
        board = Board()
        self.go(board, None)
        self.assertEqual(board.writes, [])


if __name__ == "__main__":
    unittest.main()
