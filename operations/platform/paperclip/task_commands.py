"""Carry out the owner's commands written as comments on Paperclip cards (Paperclip -> Tasks API).

  python3 task_commands.py            what is waiting; exit code 10 when something is. Changes no task and no card
  python3 task_commands.py --apply    do it, and answer under the comment

A command is a comment whose first line starts with "สั่ง:" (or "cmd:"). HELP below lists them. The Tasks API stays the
only truth: a command changes the task there, and task_sync.py then moves the card. Moving a card by hand is still no
command, because Paperclip cannot tell the owner's hand from the sync, which works with the owner's key.

Who may command: only the owner, by hand. A comment counts when Paperclip says that the user of the key wrote it, with
no agent and no agent run behind it.

Once only: the task's notes get a line with the comment's id in the same change (sent with the version that was read, so
nothing newer is overwritten), a new task has the card's id as its outside id, and the answer has a request id made from
the comment's id. So a run that stopped half way can simply be run again.

A card without a task shows in its label empire-order what became of the order: pending, error, or
error-agent-holds-card. The last one comes without an answer: a comment would wake the agent that holds the card.

Environment: PAPERCLIP_SYNC_KEY, PAPERCLIP_PORT; with --apply also EMPIRE_AUTOMATION_TOKEN_OWNER_CLI and
PAPERCLIP_SYNC_EXCLUDE (words that must never get into a new task or to an AI).
"""

import argparse
import fcntl
import http.client
import json
import os
import re
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import NAMESPACE_URL, uuid5

from import_tasks import COMPANY, PRIORITY
from task_projection import canonical_uuid, iso, tagged_private
from task_projection_live import TASKS_HOST, RejectRedirects, decode_response
from task_sync import (
    KEY_NAME,
    ORDER,
    STATE,
    SyncError,
    is_private,
    number_of,
    owner_file,
    paperclip,
    reviewed,
    usable,
)

WRITE_NAME = "EMPIRE_AUTOMATION_TOKEN_OWNER_CLI"
WAITING = 10  # exit code: there is something to do
AGENT, REPO, GATE = "agent:claude", "repo:", "agent:gate"
WAKE = Path.home() / ".local/state/agent-watch/wanted"  # hub agent_watch.py looks at it
OVERLAP = timedelta(minutes=5)  # an entry can appear a little after its own time
TOO_OLD = timedelta(hours=24)
KEEP = timedelta(days=7)
MAX_RUN = 20  # commands in one run
AGENT_HOLDS = "error-agent-holds-card"
NOT_MADE = "การ์ดนี้ยังไม่ผูกกับงาน แก้ตามข้างบนแล้วคอมเมนต์ `สั่ง: สร้างงาน` ใหม่ได้ จะไม่ได้งานซ้ำ"
MAX_TRIES = 5  # then a command that keeps failing is given up, so that it does not hold the others
THAI = timezone(timedelta(hours=7))

HELP = """คำสั่งที่ใช้ได้ (พิมพ์เป็นคอมเมนต์ บรรทัดแรกขึ้นต้นด้วย `สั่ง:`)
- `สั่ง: เสร็จ` ปิดงาน
- `สั่ง: พร้อมทำ` กลับไปรอทำ (ใช้ปลดงานที่ติดอยู่ด้วย)
- `สั่ง: กำลังทำ`
- `สั่ง: ติด <เหตุผล>` พักงานไว้
- `สั่ง: ยกเลิก`
- `สั่ง: ด่วน` หรือ `สั่ง: ความสำคัญ สูง` (ด่วน สูง กลาง ต่ำ)
- `สั่ง: กำหนด 2027-01-15` หรือ `สั่ง: กำหนด ไม่มี`
- `สั่ง: โน้ต <ข้อความ>`
- `สั่ง: ให้ AI ทำ owner/repo` ส่งงานเข้าคิวของ Claude
- `สั่ง: สร้างงาน` ใช้กับการ์ดใหม่ที่คุณสร้างเองใน Paperclip"""

LEVELS = {
    **dict.fromkeys(("ด่วน", "urgent", "critical"), 1),
    **dict.fromkeys(("สูง", "high"), 2),
    **dict.fromkeys(("กลาง", "medium"), 3),
    **dict.fromkeys(("ต่ำ", "low"), 4),
}
LEVEL_NAMES = {1: "ด่วน", 2: "สูง", 3: "กลาง", 4: "ต่ำ"}
STATUS_NAMES = {
    "todo": "รอทำ",
    "in_progress": "กำลังทำ",
    "blocked": "ติดอยู่",
    "done": "เสร็จแล้ว",
    "cancelled": "ยกเลิกแล้ว",
}
# words that take nothing after them: "เสร็จ หรือยัง" is a question, not a command
PLAIN = {
    **dict.fromkeys(("เสร็จ", "เสร็จแล้ว", "ปิดงาน", "done"), ("status", "done")),
    **dict.fromkeys(("พร้อมทำ", "เปิดใหม่", "todo"), ("status", "todo")),
    **dict.fromkeys(("กำลังทำ", "in progress"), ("status", "in_progress")),
    **dict.fromkeys(("ยกเลิก", "ยกเลิกงาน", "cancel"), ("status", "cancelled")),
    **dict.fromkeys(("ด่วน", "urgent"), ("priority", 1)),
    **dict.fromkeys(("สร้างงาน", "create"), ("create", None)),
    **dict.fromkeys(("ช่วย", "ช่วยเหลือ", "help", "?"), ("help", None)),
}


class Refused(Exception):
    """The command is not carried out; the text is the answer to the owner."""


class Changed(Exception):
    """Somebody changed the task meanwhile: read again and try once more."""


def parse(body):
    """None when the comment is no command, else (kind, value)."""
    text = re.sub("[\u00a0\u200b]", " ", body or "")
    text = text.replace("\u0e4d\u0e32", "\u0e33")  # the two ways to type "ำ"
    first, _, rest = text.strip().partition("\n")
    said = re.fullmatch(
        r"[*_`]*(?:สั่ง|cmd)\s*[:\uff1a]\s*(.*?)[*_`]*\s*", first, re.IGNORECASE
    )
    if not said:
        return None
    words, more = " ".join(said[1].split()), rest.strip()
    if not words:
        return "help", None
    if not more and words.lower() in PLAIN:
        return PLAIN[words.lower()]
    long = "\n".join(filter(None, (words, more)))
    if got := re.match(
        r"(?:ติด|พัก|หยุด|blocked)(?:\s+|$)(.*)", long, re.DOTALL | re.IGNORECASE
    ):
        return "blocked", got[1].strip()
    if got := re.match(r"(?:โน้ต|note)(?:\s+|$)(.*)", long, re.DOTALL | re.IGNORECASE):
        return "note", got[1].strip()
    if more:
        return "unknown", None
    if got := re.fullmatch(r"(?:ความสำคัญ|priority)\s+(\S+)", words, re.IGNORECASE):
        level = LEVELS.get(got[1].lower())
        return ("priority", level) if level else ("unknown", None)
    if got := re.fullmatch(r"(?:กำหนด|due)\s+(\S+)", words, re.IGNORECASE):
        return "due", got[1]
    if got := re.fullmatch(r"(?:ให้\s*AI\s*ทำ|ai)(?:\s+(\S+))?", words, re.IGNORECASE):
        return "agent", got[1]
    return "unknown", None


def by_the_owner(comment, me):
    """Written by the owner's own hand. A field that is missing counts as somebody else's."""
    return (
        comment.get("authorType") == "user"
        and comment.get("authorUserId") == me
        and comment.get("origin") == "comment"
        and all(
            field in comment and comment[field] is None
            for field in (
                "authorAgentId",
                "derivedAuthorAgentId",
                "createdByRunId",
                "onBehalfOfUserId",
                "deletedAt",
            )
        )
    )


def when(value):
    return datetime.fromisoformat(value)


def new_comments(call, since, me):
    """(card id, comment id, time) of the comments by the key's user since then, oldest first."""
    found, cursor = [], None
    for _ in range(25):
        query = {
            "actorScope": "all",
            "actorType": "user",
            "entityType": "issue",
            "action": "issue.comment_added",
            "from": since,
            "limit": 200,
            **({"cursor": cursor} if cursor else {}),
        }
        page = call(
            "GET", f"/companies/{COMPANY}/audit/agent-actions?{urlencode(query)}"
        )
        for row in page["items"]:
            comment = (row.get("details") or {}).get("commentId")
            if comment and row.get("actorId") == me and row.get("runId") is None:
                found.append((row["entityId"], comment, row["createdAt"]))
        cursor = page.get("nextCursor")
        if not cursor:
            return found[::-1]
    raise SyncError("Paperclip's list of comments did not end")


def tasks_api(key, comment):
    """call(method, path, body, version) on the Tasks API, marked with the comment it is for."""
    opener = build_opener(ProxyHandler({}), RejectRedirects(), HTTPSHandler())

    def call(method, path, body=None, version=None):
        headers = {
            "Authorization": "Bearer " + key,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Empire-Channel": "cli",
            "X-Correlation-Id": f"paperclip-{comment}",
        }
        if version is not None:
            headers["If-Match"] = str(version)
        request = Request(
            f"https://{TASKS_HOST}/v1/empire-platform/v1/tasks{path}",
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers=headers,
        )
        try:
            with opener.open(request, timeout=20) as response:
                return decode_response(response)
        except HTTPError as exc:
            exc.close()
            if exc.code == 404 and method == "GET":
                return None
            if exc.code == 412:
                raise Changed from None
            if exc.code == 422:
                raise Refused("ระบบงานกลางไม่รับค่านี้") from None
            raise SyncError(f"Tasks API answered {exc.code} to {method}") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise SyncError(f"Tasks API did not answer ({method})") from None

    return call


def mark(comment):
    return f"paperclip:{comment}"


def stamped(notes, comment, now, line):
    stamp = now.astimezone(THAI).strftime("%Y-%m-%d %H:%M")
    return f"{(notes or '').rstrip()}\n[owner {stamp} {mark(comment)}] {line}".strip()


def due_date(value):
    if value.lower() in ("ไม่มี", "none"):
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise Refused("วันที่ต้องเป็นแบบ 2027-01-15") from None
    if not 2020 <= day.year <= 2100:
        raise Refused("ปีต้องเป็น ค.ศ. เช่น 2027-01-15")
    return day.isoformat()


def change_of(task, kind, value, exclude):
    """(fields to change, line for the notes, answer to the owner, wake the AI queue)"""
    status, tags = task["status"], task["tags"]
    if kind == "status":
        if status == value:
            raise Refused(f"งานนี้{STATUS_NAMES[value]}อยู่แล้ว ไม่ได้เปลี่ยนอะไร")
        answer = f"เปลี่ยนจาก “{STATUS_NAMES[status]}” เป็น “{STATUS_NAMES[value]}” แล้ว"
        if AGENT in tags and value in ("cancelled", "done") and status == "in_progress":
            answer += " ถ้า AI ทำงานนี้อยู่ มันอาจทำต่อจนจบรอบ"
        fields = {} if value == "done" else {"status": value}
        return fields, f"status -> {value}", answer, value == "todo" and AGENT in tags
    if kind == "blocked":
        if not value:
            raise Refused("บอกเหตุผลด้วย เช่น `สั่ง: ติด รอลูกค้าส่งไฟล์`")
        if status in ("done", "cancelled"):
            raise Refused(f"งานนี้{STATUS_NAMES[status]} พักไว้ไม่ได้")
        return {"status": "blocked"}, f"blocked: {value}", "พักงานไว้แล้ว", False
    if kind == "note":
        if not value:
            raise Refused("ยังไม่มีข้อความ เช่น `สั่ง: โน้ต ลูกค้าขอสีน้ำเงิน`")
        return {}, value, "จดลงงานแล้ว", False
    if kind == "priority":
        answer = f"ตั้งความสำคัญเป็น “{LEVEL_NAMES[value]}” แล้ว"
        return {"priority": value}, f"priority -> {value}", answer, False
    if kind == "due":
        day = due_date(value)
        answer = f"ตั้งกำหนดเป็น {day} แล้ว" if day else "ลบกำหนดแล้ว"
        return {"due_date": day}, f"due -> {day or 'none'}", answer, False
    # agent: the queue has its own rules after this; here only what it needs to see the task
    if is_private(task, exclude):
        raise Refused("งานนี้มีคำที่ห้ามส่งให้ AI")
    if status != "todo":
        raise Refused(f"งานนี้{STATUS_NAMES[status]} ต้องสั่ง `สั่ง: พร้อมทำ` ก่อน")
    repos = [tag for tag in tags if tag.startswith(REPO)]
    if value:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", value, re.ASCII) or exclude.search(
            value
        ):
            raise Refused("ชื่อ repo ต้องเป็นแบบ owner/repo และเป็นของส่วนตัว")
        repos = [REPO + value]
    if len(repos) != 1:
        raise Refused("บอก repo ด้วย เช่น `สั่ง: ให้ AI ทำ bookchaowalit/my-repo`")
    others = [t for t in tags if t != AGENT and not t.startswith(REPO)]
    name = repos[0].removeprefix(REPO)
    return (
        {"tags": [*others, AGENT, repos[0]]},
        f"given to the AI queue ({name})",
        f"ส่งเข้าคิวของ Claude แล้ว (repo {name})",
        True,
    )


def carry_out(tasks, number, uid, kind, value, comment, exclude, now):
    """Change the task: (answer, wake)."""
    task = tasks("GET", f"/number/{number}")
    if task is None:
        raise Refused("ไม่พบงานนี้ในระบบงานกลาง")
    if uid is not None and task["id"] != uid:
        raise Refused("การ์ดนี้ชี้ไปงานอื่น เลยไม่ได้เปลี่ยนอะไร")
    tags = task.get("tags")
    if not isinstance(tags, list) or tagged_private(tags):
        raise Refused("งานนี้สั่งจาก Paperclip ไม่ได้")
    if task.get("archived_at"):
        raise Refused("งานนี้ถูกเก็บเข้าคลังแล้ว")
    if GATE in tags and kind != "note":
        raise Refused("งานนี้เป็นด่านอนุมัติ สั่งจาก Paperclip ไม่ได้")
    finish = kind == "status" and value == "done"
    if mark(comment) in (task.get("notes") or ""):
        # an earlier run stopped after its change: only what comes after it is left
        if finish and task["status"] != "done":
            tasks("POST", f"/{task['id']}/complete")
        wake = kind == "agent" or (kind, value) == ("status", "todo") and AGENT in tags
        return f"งาน #{number}: ทำตามคำสั่งนี้แล้ว", wake
    fields, line, answer, wake = change_of(task, kind, value, exclude)
    fields["notes"] = stamped(task.get("notes"), comment, now, line)
    after = tasks("PATCH", f"/{task['id']}", fields, task["version"])
    if any(after.get(name) != wanted for name, wanted in fields.items()):
        raise SyncError(f"task #{number} did not take the change")
    if finish and tasks("POST", f"/{task['id']}/complete").get("status") != "done":
        raise SyncError(f"task #{number} was not closed")
    return f"งาน #{number}: {answer}", wake


def create(call, tasks, card, comment, exclude, now):
    """A task from a card that the owner made by hand; the card then belongs to it."""
    card = call("GET", f"/issues/{card['id']}")
    if reviewed(card):
        raise Refused("การ์ดนี้มีขั้นรีวิวหรืออนุมัติอยู่ เลยสร้างงานจากมันไม่ได้")
    if card.get("parentId") or card.get("blocks"):
        raise Refused("การ์ดนี้ผูกกับการ์ดอื่น เลยสร้างงานจากมันไม่ได้")
    title, text = card["title"].strip(), (card.get("description") or "").strip()
    if exclude is None or exclude.search(f"{title}\n{text}"):
        raise Refused("ข้อความในการ์ดมีคำที่ห้ามคัดลอกออกไป")
    where = f"/external/paperclip/{quote(card['id'], safe='')}"
    task = tasks("GET", where)
    if task is None:
        made = {
            "title": title[:500],
            "description": text,
            "status": "todo",
            "notes": stamped("", comment, now, "created from a Paperclip card"),
        }
        task = tasks("PUT", where, made)["task"]
    if not canonical_uuid(task["id"]):
        raise SyncError("Tasks API gave an invalid id")
    labels = {
        "empire-task": str(task["number"]),
        "empire-task-uuid": task["id"],
        "empire-version": str(task["version"]),
        "empire-status": task["status"],
        "empire-synced-at": iso(now.replace(microsecond=0)),
        ORDER: None,  # empire-task shows that it is linked
    }
    body = {"kvLabels": labels, "status": "backlog", "assigneeUserId": None}
    # read again: the Tasks API took its time. The task stays under the card's id, so a later order links it
    if reviewed(call("GET", f"/issues/{card['id']}")):
        raise Refused(
            f"สร้างงาน #{task['number']} แล้ว แต่ยังไม่ได้ผูกกับการ์ดนี้ เพราะการ์ดมีขั้นรีวิวหรืออนุมัติอยู่"
        )
    after = call("PATCH", f"/issues/{card['id']}", body)
    if number_of(after) != task["number"]:
        raise SyncError(f"the card of task #{task['number']} did not take its number")
    return f"สร้างงาน #{task['number']} แล้ว การ์ดนี้ผูกกับงานนั้นจากนี้ไป ยังไม่มีใครเริ่มทำ", False


def act(call, tasks, card, comment, command, exclude, now):
    kind, value = command
    number = number_of(card)
    if kind == "create" and number is None:
        return create(call, tasks, card, comment, exclude, now)
    if number is None:
        raise Refused("การ์ดนี้ยังไม่ผูกกับงาน ถ้าจะให้เป็นงานจริง ใช้ `สั่ง: สร้างงาน`")
    if kind == "create":
        task = tasks("GET", f"/number/{number}") or {}
        if mark(comment) not in (task.get("notes") or ""):
            raise Refused(f"การ์ดนี้มีงาน #{number} อยู่แล้ว")
        return f"สร้างงาน #{number} แล้ว", False
    uid = (card.get("kvLabels") or {}).get("empire-task-uuid")
    done = carry_out(tasks, number, uid, kind, value, comment, exclude, now)
    # the sync moves a card's status only; any change of a card with steps of review can start the reviewer: there only the
    # task has the priority
    if kind == "priority" and not reviewed(call("GET", f"/issues/{card['id']}")):
        call("PATCH", f"/issues/{card['id']}", {"priority": PRIORITY[value]})
    return done


def answer_to(call, tasks_for, card, comment, command, exclude, now):
    """(text of the answer, wake the AI queue, was it done)"""
    if command[0] == "help":
        return HELP, False, True
    if command[0] == "unknown":
        return "⚠️ ไม่รู้จักคำสั่งนี้ ยังไม่ได้เปลี่ยนอะไร\n\n" + HELP, False, False
    if now - when(comment["createdAt"]) > TOO_OLD:
        text = "⚠️ คำสั่งนี้ค้างเกิน 24 ชั่วโมง เลยไม่ได้ทำ ถ้ายังต้องการ สั่งใหม่ได้เลย"
        return text, False, False
    tasks = tasks_for(comment["id"])
    for _ in range(2):
        try:
            said, wake = act(call, tasks, card, comment["id"], command, exclude, now)
            return "✅ " + said, wake, True
        except Refused as why:
            return "⚠️ " + str(why), False, False
        except Changed:
            continue
    text = "⚠️ งานนี้กำลังถูกแก้จากที่อื่นพอดี ยังไม่ได้เปลี่ยนอะไร ลองสั่งใหม่อีกครั้ง"
    return text, False, False


def read_state(now):
    try:
        state = json.loads((STATE / "commands.json").read_text())
    except FileNotFoundError:
        # the first run: what was written before it is no command
        start = iso(now.replace(microsecond=0))
        return {"first": start, "since": start, "handled": {}, "tries": {}}
    for name in ("first", "since"):
        when(state[name])
    return state


def save_state(state, now):
    old = iso((now - KEEP).replace(microsecond=0))
    state["handled"] = {k: v for k, v in state["handled"].items() if v >= old}
    path = STATE / "commands.json"
    with owner_file(path.with_suffix(".new")) as out:
        json.dump(state, out)
    path.with_suffix(".new").replace(path)


def log(row):
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    with os.fdopen(os.open(STATE / "commands.jsonl", flags, 0o600), "a") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")


def show_order(call, card_id, state):
    """Only a label: it does not wake the agent that holds the card. But on a card with steps of review or approval any
    change can make Paperclip put the reviewer back and start it, so such a card gets none."""
    if reviewed(call("GET", f"/issues/{card_id}")):
        return
    call("PATCH", f"/issues/{card_id}", {"kvLabels": {ORDER: state}})


def give_up(call, card_id, comment_id, me):
    """The answer to an order for a new task that failed again and again; the card may be linked or taken by now."""
    card = call("GET", f"/issues/{card_id}")
    text = f"⚠️ สร้างงาน #{number_of(card)} แล้ว แต่ระบบตอบช้า"
    if number_of(card) is None:
        text = "⚠️ ลองหลายครั้งแล้วระบบไม่ตอบ\n\n" + NOT_MADE
        show_order(call, card_id, "error" if usable(card, me) else AGENT_HOLDS)
    if usable(card, me):
        reply(call, card_id, comment_id, text)


def reply(call, card_id, comment_id, text):
    name = f"empire-command:{comment_id}"
    body = {"body": text, "clientRequestId": str(uuid5(NAMESPACE_URL, name))}
    call("POST", f"/issues/{card_id}/comments", body)


def run(
    call,
    tasks_for,
    me,
    exclude,
    state,
    now,
    apply,
    save=lambda: None,
    note=log,
    wake_up=lambda: None,
):
    """Work through the new comments; {waiting, done, refused}."""
    result = {"waiting": 0, "done": 0, "refused": 0}
    first, stamp = when(state["first"]), iso(now.replace(microsecond=0))
    asked = iso(when(state["since"]) - OVERLAP)
    for card_id, comment_id, at in new_comments(call, asked, me):
        if comment_id in state["handled"] or when(at) < first:
            continue
        comment = call("GET", f"/issues/{card_id}/comments/{comment_id}")
        command = parse(comment.get("body")) if by_the_owner(comment, me) else None
        card = call("GET", f"/issues/{card_id}") if command else None
        new = bool(command) and command[0] == "create" and number_of(card) is None
        ours = bool(command) and usable(card, me)
        if ours or new:
            result["waiting"] += 1
            if not apply:
                continue
            if result["done"] + result["refused"] >= MAX_RUN:
                break  # the rest in the next run
            done = False
            try:
                if not ours:
                    show_order(call, card_id, AGENT_HOLDS)
                else:
                    if new:
                        show_order(call, card_id, "pending")
                    text, wake, done = answer_to(
                        call, tasks_for, card, comment, command, exclude, now
                    )
                    if wake:  # at once: a later command may stop this run
                        wake_up()
                    if new and not done:
                        text += "\n\n" + NOT_MADE
                        show_order(call, card_id, "error")
                    reply(call, card_id, comment_id, text)
            except SyncError:
                tries = state["tries"].get(comment_id, 0) + 1
                state["tries"][comment_id] = tries
                save()
                if tries < MAX_TRIES:
                    raise
                done = False
                text = "⚠️ ลองหลายครั้งแล้วไม่สำเร็จ ดูที่งานก่อนสั่งใหม่"
                try:
                    if new:
                        give_up(call, card_id, comment_id, me)
                    else:
                        reply(call, card_id, comment_id, text)
                except SyncError:
                    pass  # it is in the log
            result["done" if done else "refused"] += 1
            note(
                {
                    "at": stamp,
                    "comment": comment_id,
                    "card": card.get("identifier"),
                    "task": number_of(card),
                    "command": command[0],
                    "done": done,
                }
            )
        state["handled"][comment_id] = stamp
        state["tries"].pop(comment_id, None)
        if apply or not result["waiting"]:  # never past one that still waits
            state["since"] = max(state["since"], iso(when(at).replace(microsecond=0)))
        save()
    return result


def work(key, token, pattern, apply):
    def call(method, path, body=None):
        return paperclip(method, path, body, key)

    me = call("GET", "/cli-auth/me").get("userId")
    if not me:
        raise SyncError("the key has no owner")
    now = datetime.now(UTC)
    state = read_state(now)
    save_state(state, now)
    result = run(
        call,
        lambda comment: tasks_api(token, comment),
        me,
        re.compile(pattern, re.IGNORECASE) if pattern else None,
        state,
        now,
        apply,
        lambda: save_state(state, now),
        wake_up=lambda: WAKE.parent.is_dir() and WAKE.touch(),
    )
    if result["waiting"]:
        print(json.dumps(result))
    return WAITING if result["waiting"] and not apply else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    apply = parser.parse_args().apply
    key, token = os.environ.get(KEY_NAME), os.environ.get(WRITE_NAME)
    pattern = os.environ.get("PAPERCLIP_SYNC_EXCLUDE")
    if not key or apply and not (token and pattern):
        raise SyncError(
            f"{KEY_NAME} is needed, with --apply also {WRITE_NAME} and PAPERCLIP_SYNC_EXCLUDE"
        )
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not apply:
        return work(key, token, pattern, False)
    with (STATE / "lock").open("w") as lock:  # the sync's own: never two writers
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("the card sync is going: next time")
            return 0
        return work(key, token, pattern, True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (SyncError, ValueError, KeyError) as error:
        safe = isinstance(error, SyncError)
        sys.exit("commands stopped: " + (str(error) if safe else type(error).__name__))
