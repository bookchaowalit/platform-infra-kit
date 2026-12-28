"""python3 -m unittest task_commands_test   (made-up data only, no network)"""

import copy
import re
import unittest
from datetime import UTC, datetime, timedelta

import task_commands as c
from task_sync import ORDER, SyncError
from task_sync_test import UID, card, task

ME = "owner-1"
NOW = datetime(2027, 1, 5, 3, 0, tzinfo=UTC)
WORDS = re.compile("secretshop", re.IGNORECASE)


def at(minutes=0):
    return (NOW - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def comment(name, body, minutes=1, **more):
    return {
        "id": name,
        "body": body,
        "authorType": "user",
        "authorUserId": ME,
        "origin": "comment",
        "authorAgentId": None,
        "derivedAuthorAgentId": None,
        "createdByRunId": None,
        "onBehalfOfUserId": None,
        "deletedAt": None,
        "createdAt": at(minutes),
        **more,
    }


class World:
    """A board with comments and a Tasks API, both as strict as the real ones where it matters."""

    def __init__(self, cards, comments, tasks=()):
        self.cards = {x["id"]: x for x in cards}
        self.comments = comments  # [(card id, comment)], oldest first
        self.tasks = {
            x["number"]: {"notes": None, "due_date": None, **x} for x in tasks
        }
        self.answers, self.writes, self.outside, self.logged = {}, [], {}, []
        self.patches = []
        self.fail, self.meanwhile, self.woke = [], [], 0
        start = c.iso(NOW - timedelta(days=2))
        self.state = {"first": start, "since": start, "handled": {}, "tries": {}}

    def paperclip(self, method, path, body=None):
        if "/audit/agent-actions" in path:
            rows = [
                {
                    "entityId": card_id,
                    "details": {"commentId": x["id"]},
                    "createdAt": x["createdAt"],
                    "actorId": x["authorUserId"],
                    "runId": x["createdByRunId"],
                }
                for card_id, x in reversed(self.comments)
            ]
            return {"items": rows, "nextCursor": None}
        parts = path.split("/")
        if method == "GET" and "comments" in parts:
            return next(x for _, x in self.comments if x["id"] == parts[-1])
        if method == "GET":
            return copy.deepcopy(self.cards[parts[-1]])
        if method == "POST":
            if "reply" in self.fail:
                self.fail.remove("reply")
                raise SyncError("Paperclip did not answer (POST)")
            self.answers.setdefault(body["clientRequestId"], body["body"])
            return {}
        found = self.cards[parts[-1]]
        self.patches.append(copy.deepcopy(body))
        labels = {**found["kvLabels"], **body.get("kvLabels", {})}
        found["kvLabels"] = {k: v for k, v in labels.items() if v is not None}
        found.update({k: v for k, v in body.items() if k != "kvLabels"})
        return copy.deepcopy(found)

    def tasks_api(self, _comment):
        def call(method, path, body=None, version=None):
            if path.startswith("/external/"):
                if "create" in self.fail:
                    self.fail.remove("create")
                    raise SyncError("Tasks API did not answer (PUT)")
                if method == "PUT":
                    number = 900 + len(self.outside)
                    self.tasks[number] = {**task(number, version=1), **body}
                    self.outside[path] = number
                    self.writes.append((method, body))
                    return {"task": copy.deepcopy(self.tasks[number])}
                number = self.outside.get(path)
                return copy.deepcopy(self.tasks[number]) if number else None
            if method == "GET":
                return copy.deepcopy(self.tasks.get(int(path.split("/")[-1])))
            uid = path.split("/")[1]
            found = next(x for x in self.tasks.values() if x["id"] == uid)
            if method == "PATCH":
                if self.meanwhile:
                    self.meanwhile.pop()(found)
                if version != found["version"]:
                    raise c.Changed
                if body.get("status") == "done":
                    raise AssertionError("the real API refuses this")
                found.update(body)
            elif "complete" in self.fail:
                self.fail.remove("complete")
                raise SyncError("Tasks API did not answer (POST)")
            else:
                found["status"] = "done"
            found["version"] += 1
            self.writes.append((method, body))
            return copy.deepcopy(found)

        return call

    def run(self, apply=True, exclude=WORDS, now=NOW):
        def woken():
            self.woke += 1

        return c.run(
            self.paperclip,
            self.tasks_api,
            ME,
            exclude,
            self.state,
            now,
            apply,
            note=self.logged.append,
            wake_up=woken,
        )

    @property
    def said(self):
        return list(self.answers.values())


def one(body, a_task=None, a_card=None, **more):
    a_task = a_task or task(7)
    a_card = a_card or card(7)
    return World([a_card], [(a_card["id"], comment("c1", body, **more))], [a_task])


class Parse(unittest.TestCase):
    def test_words(self):
        for text, wanted in {
            "สั่ง: เสร็จ": ("status", "done"),
            "สั่ง : เสร็จ ": ("status", "done"),
            "**สั่ง: เสร็จ**": ("status", "done"),
            "`สั่ง: พร้อมทำ`": ("status", "todo"),
            "สั่ง: พร้อมท\u0e4d\u0e32": ("status", "todo"),
            "CMD: Done": ("status", "done"),
            "สั่ง\uff1a ยกเลิก": ("status", "cancelled"),
            "สั่ง: ติด รอไฟล์\nจากร้าน": ("blocked", "รอไฟล์\nจากร้าน"),
            "สั่ง: ติด": ("blocked", ""),
            "สั่ง: โน้ต สีน้ำเงิน": ("note", "สีน้ำเงิน"),
            "สั่ง: ด่วน": ("priority", 1),
            "สั่ง: ความสำคัญ ต่ำ": ("priority", 4),
            "สั่ง: กำหนด 2027-01-15": ("due", "2027-01-15"),
            "สั่ง: ให้ AI ทำ me/shop": ("agent", "me/shop"),
            "สั่ง: ให้AIทำ": ("agent", None),
            "สั่ง: สร้างงาน": ("create", None),
            "สั่ง:": ("help", None),
            "สั่ง: เสร็จ หรือยัง": ("unknown", None),
            "สั่ง: เสร็จ\nแต่รอก่อน": ("unknown", None),
            "สั่ง: ติดตาม": ("unknown", None),
        }.items():
            self.assertEqual(c.parse(text), wanted, text)

    def test_no_command(self):
        for text in ("", None, "เสร็จ", "> สั่ง: เสร็จ", "ลอง\nสั่ง: เสร็จ", "สั่งของแล้ว"):
            self.assertIsNone(c.parse(text), text)

    def test_own_answers_are_no_commands(self):
        self.assertIsNone(c.parse(c.HELP))
        self.assertIsNone(c.parse("⚠️ บอกเหตุผลด้วย เช่น `สั่ง: ติด รอ`"))


class Who(unittest.TestCase):
    def test_only_the_owner_by_hand(self):
        for more in (
            {"authorType": "agent"},
            {"authorUserId": "someone"},
            {"authorAgentId": "a"},
            {"derivedAuthorAgentId": "a"},
            {"createdByRunId": "r"},
            {"onBehalfOfUserId": ME},
            {"origin": "fast_response"},
            {"deletedAt": at()},
        ):
            world = one("สั่ง: เสร็จ", **more)
            world.run()
            self.assertEqual((world.writes, world.said), ([], []), more)

    def test_a_missing_field_is_not_the_owner(self):
        world = one("สั่ง: เสร็จ")
        del world.comments[0][1]["authorAgentId"]
        world.run()
        self.assertEqual(world.writes, [])

    def test_a_card_of_an_agent_is_left_alone(self):
        world = one("สั่ง: เสร็จ", a_card=card(7, assigneeAgentId="a"))
        world.run()
        self.assertEqual((world.writes, world.said), ([], []))

    def test_a_card_the_owner_holds_is_fine(self):
        world = one("สั่ง: เสร็จ", a_card=card(7, "in_progress", assigneeUserId=ME))
        self.assertEqual(world.run()["done"], 1)


class Commands(unittest.TestCase):
    def test_looking_changes_nothing_and_forgets_nothing(self):
        world = one("สั่ง: เสร็จ")
        self.assertEqual(world.run(apply=False)["waiting"], 1)
        self.assertEqual((world.writes, world.said), ([], []))
        self.assertEqual(world.run()["done"], 1)

    def test_done(self):
        world = one("สั่ง: เสร็จ")
        world.run()
        self.assertEqual(world.tasks[7]["status"], "done")
        self.assertIn("paperclip:c1] status -> done", world.tasks[7]["notes"])
        self.assertIn("✅ งาน #7", world.said[0])
        self.assertEqual(world.logged[0]["task"], 7)

    def test_once_only(self):
        world = one("สั่ง: โน้ต สีน้ำเงิน", task(7, notes="เดิม"))
        world.run()
        world.run()
        self.assertEqual(len(world.writes), 1)
        self.assertTrue(
            world.tasks[7]["notes"].startswith("เดิม\n[owner 2027-01-05 10:00")
        )

    def test_an_answer_that_failed_does_not_repeat_the_change(self):
        world = one("สั่ง: โน้ต สีน้ำเงิน")
        world.fail = ["reply"]
        with self.assertRaises(SyncError):
            world.run()
        world.run()
        self.assertEqual(world.tasks[7]["notes"].count("สีน้ำเงิน"), 1)
        self.assertEqual(len(world.said), 1)

    def test_a_close_that_stopped_half_way_goes_on(self):
        world = one("สั่ง: เสร็จ")
        world.fail = ["complete"]
        with self.assertRaises(SyncError):
            world.run()
        self.assertEqual(world.tasks[7]["status"], "todo")
        world.run()
        self.assertEqual(world.tasks[7]["status"], "done")
        self.assertEqual(world.tasks[7]["notes"].count("status -> done"), 1)

    def test_one_that_always_fails_does_not_hold_the_others(self):
        world = one("สั่ง: เสร็จ")
        world.comments.append(("0007", comment("c2", "สั่ง: ด่วน", 0)))
        world.fail = ["complete"] * c.MAX_TRIES
        for _ in range(c.MAX_TRIES - 1):
            with self.assertRaises(SyncError):
                world.run()
        world.run()
        self.assertIn("ไม่สำเร็จ", world.said[0])
        self.assertEqual(world.tasks[7]["priority"], 1)

    def test_a_change_from_elsewhere_is_kept(self):
        def other(found):
            found.update(version=found["version"] + 1, notes="จากที่อื่น")

        world = one("สั่ง: ติด รอไฟล์")
        world.meanwhile = [other]
        world.run()
        self.assertTrue(world.tasks[7]["notes"].startswith("จากที่อื่น"))
        self.assertEqual(world.tasks[7]["status"], "blocked")
        world = one("สั่ง: ติด รอไฟล์")
        world.meanwhile = [other, other]
        self.assertEqual(world.run()["refused"], 1)
        self.assertEqual(world.tasks[7]["status"], "todo")

    def test_refused(self):
        for text, a_task in (
            ("สั่ง: พร้อมทำ", task(7)),
            ("สั่ง: ติด", task(7)),
            ("สั่ง: ติด รอ", task(7, "done")),
            ("สั่ง: กำหนด พรุ่งนี้", task(7)),
            ("สั่ง: กำหนด 2570-01-15", task(7)),
            ("สั่ง: อะไรนะ", task(7)),
            ("สั่ง: สร้างงาน", task(7)),
            ("สั่ง: เสร็จ", task(7, tags=["agent:gate"])),
            ("สั่ง: เสร็จ", task(7, tags=["client"])),
            ("สั่ง: เสร็จ", task(7, tags=None)),
            ("สั่ง: เสร็จ", task(7, archived_at="x")),
            ("สั่ง: ให้ AI ทำ", task(7)),
            ("สั่ง: ให้ AI ทำ me/shop", task(7, "blocked")),
            ("สั่ง: ให้ AI ทำ me/secretshop", task(7)),
            ("สั่ง: ให้ AI ทำ me/shop", task(7, description="for SecretShop")),
        ):
            world = one(text, a_task)
            self.assertEqual(world.run()["refused"], 1, text)
            self.assertEqual(world.writes, [], text)
            self.assertTrue(world.said[0].startswith("⚠️"), text)

    def test_a_card_of_another_task(self):
        labels = {"empire-task": "7", "empire-task-uuid": UID % 8}
        world = one("สั่ง: เสร็จ", a_card=card(7, kvLabels=labels))
        world.run()
        self.assertEqual(world.writes, [])

    def test_too_old(self):
        world = one("สั่ง: เสร็จ", minutes=25 * 60)
        world.run()
        self.assertEqual(world.writes, [])
        self.assertIn("24 ชั่วโมง", world.said[0])

    def test_written_before_the_first_run(self):
        world = one("สั่ง: เสร็จ", minutes=60)
        world.state["first"] = world.state["since"] = c.iso(NOW)
        world.run()
        self.assertEqual((world.writes, world.said), ([], []))

    def test_priority_and_due(self):
        world = one("สั่ง: ความสำคัญ สูง")
        world.comments.append(("0007", comment("c2", "สั่ง: กำหนด 2027-01-15", 0)))
        world.run()
        self.assertEqual(world.tasks[7]["priority"], 2)
        self.assertEqual(world.cards["0007"]["priority"], "high")
        self.assertEqual(world.tasks[7]["due_date"], "2027-01-15")

    def test_to_the_ai(self):
        world = one("สั่ง: ให้ AI ทำ me/shop", task(7, tags=["web", "repo:me/old"]))
        world.run()
        self.assertEqual(
            world.tasks[7]["tags"], ["web", "agent:claude", "repo:me/shop"]
        )
        self.assertEqual(world.woke, 1)

    def test_ready_again_wakes_the_queue_only_for_an_ai_task(self):
        for tags, woke in (([], 0), (["agent:claude"], 1)):
            world = one("สั่ง: พร้อมทำ", task(7, "blocked", tags=tags))
            world.run()
            self.assertEqual((world.tasks[7]["status"], world.woke), ("todo", woke))


class Create(unittest.TestCase):
    def new(self, **more):
        made = card(5, "todo", title="ทำป้ายร้าน", description="ขนาด A3", **more)
        made["kvLabels"] = {}
        return World([made], [(made["id"], comment("c1", "สั่ง: สร้างงาน"))])

    def test_create_once(self):
        world = self.new()
        world.fail = ["reply"]
        with self.assertRaises(SyncError):
            world.run()
        world.run()
        self.assertEqual(len(world.writes), 1)
        self.assertEqual(world.writes[0][1]["title"], "ทำป้ายร้าน")
        self.assertEqual(world.cards["0005"]["kvLabels"]["empire-task"], "900")
        self.assertIn("สร้างงาน #900", world.said[0])

    def test_words_that_stay_out(self):
        for exclude in (re.compile("ป้าย"), None):
            world = self.new()
            world.run(exclude=exclude)
            self.assertEqual(world.writes, [])

    def order(self, world):
        return world.cards["0005"]["kvLabels"].get(ORDER)

    def test_the_card_shows_pending_until_it_is_linked(self):
        world = self.new()
        world.fail = ["create"]
        with self.assertRaises(SyncError):
            world.run()
        self.assertEqual((self.order(world), world.said), ("pending", []))
        world.run()
        self.assertNotIn(ORDER, world.cards["0005"]["kvLabels"])
        # the sync writes the kind of work by itself, never with the link
        self.assertFalse([p for p in world.patches if "empire-type" in p["kvLabels"]])
        self.assertEqual(len(world.writes), 1)

    def test_a_second_order_makes_no_second_task(self):
        world = self.new()
        world.comments.append(("0005", comment("c2", "สั่ง: สร้างงาน", 0)))
        world.run()
        self.assertEqual(len(world.writes), 1)
        self.assertIn("มีงาน #900 อยู่แล้ว", world.said[1])
        self.assertNotIn(ORDER, world.cards["0005"]["kvLabels"])

    def test_a_refusal_says_why_and_what_to_do(self):
        for more, words in (
            ({}, re.compile("ป้าย")),
            ({"parentId": "p"}, WORDS),
        ):
            world = self.new(**more)
            world.run(exclude=words)
            self.assertEqual((world.writes, self.order(world)), ([], "error"))
            self.assertTrue(world.said[0].startswith("⚠️"))
            self.assertTrue(world.said[0].endswith(c.NOT_MADE))

    def test_one_that_never_gets_through_ends_as_an_error(self):
        world = self.new()
        world.fail = ["create"] * c.MAX_TRIES
        for _ in range(c.MAX_TRIES - 1):
            with self.assertRaises(SyncError):
                world.run()
        world.run()
        self.assertEqual(self.order(world), "error")
        self.assertIn(c.NOT_MADE, world.said[0])

    def test_a_card_that_an_agent_holds_gets_a_label_and_no_comment(self):
        world = self.new(assigneeAgentId="a")
        self.assertEqual(world.run(apply=False)["waiting"], 1)
        self.assertEqual(world.patches, [])
        world.run()
        world.run()
        self.assertEqual((world.writes, world.said), ([], []))
        self.assertEqual(world.patches, [{"kvLabels": {ORDER: c.AGENT_HOLDS}}])
        self.assertEqual(world.cards["0005"]["assigneeAgentId"], "a")

    def test_a_card_with_steps_of_review_is_not_changed(self):
        """Paperclip could put the reviewer back and start it, also for a label."""
        for more in (
            {"executionPolicy": {"stages": [{"type": "review"}]}},
            {"executionState": {"status": "pending"}},
        ):
            for held in ({}, {"assigneeAgentId": "a"}):
                with self.subTest(more=more, held=held):
                    world = self.new(**more, **held)
                    world.run()
                    self.assertEqual((world.writes, world.patches), ([], []))
                    self.assertEqual(len(world.said), 0 if held else 1)
                    if not held:
                        self.assertIn("ขั้นรีวิว", world.said[0])
            world = one("สั่ง: ด่วน", a_card=card(7, **more))
            world.run()
            self.assertEqual(world.tasks[7]["priority"], 1)
            self.assertEqual(world.patches, [])

    def test_steps_of_review_that_come_after_the_first_read(self):
        def later(world):
            reads = []

            def call(method, path, body=None):
                if method == "GET" and path.startswith("/issues/"):
                    if "/comments/" not in path:
                        reads.append(path)
                    if len(reads) == 2:
                        for row in world.cards.values():
                            row["executionPolicy"] = {"stages": [{"type": "review"}]}
                return board(method, path, body)

            board, world.paperclip = world.paperclip, call
            return world

        world = later(self.new())
        world.run()
        self.assertEqual((world.writes, world.patches), ([], []))
        world = later(one("สั่ง: ด่วน"))
        world.run()
        self.assertEqual((world.tasks[7]["priority"], world.patches), (1, []))

    def test_steps_of_review_that_come_while_the_task_is_made(self):
        world = self.new()
        tasks_api = world.tasks_api

        def slow(*of):
            tasks = tasks_api(*of)

            def call(method, *rest):
                got = tasks(method, *rest)
                if method == "PUT":
                    for row in world.cards.values():
                        row["executionPolicy"] = {"stages": [{"type": "review"}]}
                return got

            return call

        world.tasks_api = slow
        world.run()
        self.assertEqual(
            len(world.writes), 1
        )  # the task is there, under the id of the card
        self.assertFalse([p for p in world.patches if "empire-task" in str(p)])
        self.assertIn("ยังไม่ได้ผูก", world.said[-1])

    def test_somebody_else_orders_nothing(self):
        world = self.new()
        world.comments[0][1]["authorUserId"] = "someone"
        world.run()
        self.assertEqual((world.writes, world.patches, world.said), ([], [], []))

    def test_nothing_is_assigned(self):
        world = self.new(assigneeUserId=ME)
        world.run()
        self.assertIsNone(world.writes[0][1].get("tags"))
        for body in world.patches:
            self.assertNotIn("assigneeAgentId", body)
            self.assertIsNone(body.get("assigneeUserId"))

    def test_other_commands_need_a_task(self):
        world = self.new()
        world.comments[0][1]["body"] = "สั่ง: เสร็จ"
        world.run()
        self.assertIn("สั่ง: สร้างงาน", world.said[0])


if __name__ == "__main__":
    unittest.main()
