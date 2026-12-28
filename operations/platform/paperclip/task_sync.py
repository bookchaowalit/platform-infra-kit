"""Keep the task cards in Paperclip in step with the Tasks API (one way: Tasks API -> Paperclip).

  python3 task_sync.py              what would change; sends nothing but reads
  python3 task_sync.py --apply      change the cards
  python3 task_sync.py --login      make the key: the signed-in owner approves it in the browser (30 days)

A card is found by the label empire-task=<number> that import_tasks.py gave it, never by its title. Only its status is
changed, plus labels that say what it was copied from; title and text stay as they are. No agent is ever assigned, so
nothing starts: Paperclip wakes agents only, and a card that an agent or another person holds, that has a parent, or
that other cards wait for is left alone.

Paperclip's API cannot check a card and change it in one step. So each card is read again right before its change, and
the answer is checked after it. If somebody assigned the card in between, the run stops and says so.

Paperclip has two rules of its own (tried on the installed version): "in progress" needs a holder, so the owner of the
key holds those cards (label empire-held=sync, given back later); "blocked" needs to say who unblocks it: the board.

Each card also gets, as Paperclip's own work products, the task's pull request, the Claude session of its newest agent
run, whether that run is still alive, and the chat in OpenBot (task_links.py), so that the board leads to the proof.

The other way, the owner's commands in comments, is task_commands.py.

The kind of work stands in the label empire-type, from the task's own tags, so that the board can be filtered by it. What a
task waits for, what waits for it, why it is stuck, its pull request and its run stand in words in the card's document
(task_facts.py). A new card made by hand gets one comment, once, on how to order work with it.

The tasks it waits for stand in the label empire-waits-for. They are never Paperclip's own blockers: those can wake
agents, and a card that has them is left alone here.

Environment: PAPERCLIP_SYNC_KEY, EMPIRE_AUTOMATION_TOKEN_CLAUDE_TASK_READER; PAPERCLIP_PORT (3100).
PAPERCLIP_SYNC_OPENBOT_URL: the link of the OpenBot chat ("Copy link" there); without it cards get no such link.
New tasks get a card only when PAPERCLIP_SYNC_EXCLUDE is set: a pattern of words that must never be copied.
"""

import argparse
import contextlib
import fcntl
import hashlib
import http.client
import json
import os
import re
import sys
import time
import types
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import NAMESPACE_URL, uuid5

import task_facts
import task_links
from import_tasks import COMPANY, priority
from task_projection import (
    ASSIGNMENT_FIELDS,
    IMPORT_MARKER,
    tagged_private,
    STATUSES,
    canonical_uuid,
    iso,
)
from task_projection_live import (
    TASKS_HOST,
    RejectRedirects,
    decode_response,
    tasks_lookup,
)

STATE = Path.home() / ".local/state/paperclip-task-sync"
KEY_NAME = "PAPERCLIP_SYNC_KEY"
CARDS = STATE / "live-cards.json"
LIVE = STATE / "live.json"  # {task number: [what task_live.py wrote, when]}
NO_CARD = "no card"  # there: it could not be written
TITLES_MAX = 500  # cards whose newest titled run is kept
LIVE_OWNS = 900  # seconds: longer than one run here, so what it read before cannot undo what is live
TASKS_NAME = "EMPIRE_AUTOMATION_TOKEN_CLAUDE_TASK_READER"
HELD = "empire-held"
WAITS = "empire-waits-for"
TYPE = "empire-type"
ORDER = "empire-order"  # what became of the owner's order on a card made by hand: hint, pending, linked, error...
HINT = (
    "ℹ️ การ์ดนี้ยังไม่เป็นงานในระบบ และยังไม่มีใครเริ่มทำ ถ้าต้องการให้เป็นงาน ให้คอมเมนต์ว่า `สั่ง: สร้างงาน` "
    "แล้วรอราวหนึ่งนาที (กลางคืนสิบนาที) เลขงานจะขึ้นที่การ์ดนี้ ถ้าแค่จดไว้ ไม่ต้องทำอะไร ข้อความนี้ขึ้นครั้งเดียว"
)
HINT_AFTER = timedelta(
    minutes=15
)  # an order that is already there is carried out first
HINT_UNTIL = timedelta(days=2)  # older cards were left as they are on purpose
MAX_HINTS = 5
MAX_HINT_READS = 20
WAITS_SHOWN = 12  # Paperclip takes 256 bytes in a label
PAGE = 100
MAX_CHANGES = 60  # more than this in one run looks like a fault, not a day's work
OPEN = ("todo", "in_progress", "blocked")


class SyncError(RuntimeError):
    """A message that is safe to print: no key, no card text."""


def paperclip(method, path, body=None, key=None, port=None):
    port = port or int(os.environ.get("PAPERCLIP_PORT", "3100"))
    headers = {"Content-Type": "application/json", "Host": "localhost:3100"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(4):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            conn.request(method, "/api" + path, data, headers)
            response = conn.getresponse()
            status = response.status
            answer = decode_response(response) if status < 300 else None
        except (OSError, http.client.HTTPException, ValueError):
            # after a lost answer to a write nobody knows if it was done: the next run reads and sees
            raise SyncError(f"Paperclip did not answer ({method})") from None
        finally:
            conn.close()
        # a write is not sent again: the card may have changed during the wait
        if status == 429 and attempt < 3 and method == "GET":
            time.sleep(5 * (attempt + 1))
            continue
        if status in (401, 403):
            raise SyncError("Paperclip refused the key: run task_sync.py --login again")
        if status >= 300:
            raise SyncError(f"Paperclip answered {status} to {method}")
        return answer
    raise SyncError("Paperclip is busy (429)")


def open_tasks(token):
    """Every task that is not finished."""
    opener = build_opener(ProxyHandler({}), RejectRedirects(), HTTPSHandler())
    found, after = [], 0
    for _ in range(20):
        query = urlencode(
            [("after", after), ("limit", 200)] + [("status", s) for s in OPEN]
        )
        read = Request(
            f"https://{TASKS_HOST}/v1/empire-platform/v1/tasks?{query}",
            headers={
                "Authorization": "Bearer " + token,
                "Accept": "application/json",
                "X-Empire-Channel": "cli",
                "X-Correlation-Id": "paperclip-task-sync",
            },
        )
        try:
            with opener.open(read, timeout=20) as response:
                page = decode_response(response)
        except HTTPError as exc:
            exc.close()
            raise SyncError(f"Tasks API answered {exc.code} to the list") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise SyncError("Tasks API did not answer the list") from None
        found += page["items"]
        after = page["next_cursor"]
        if after is None:
            return found
    raise SyncError("Tasks API list did not end")


def all_cards(call):
    cards, after = [], None
    for _ in range(100):
        params = {"limit": PAGE, "sortField": "id", "sortDir": "asc"}
        if after:
            params["afterId"] = after
        rows = call("GET", f"/companies/{COMPANY}/issues?{urlencode(params)}")
        if not isinstance(rows, list):
            raise SyncError("Paperclip list has an unknown shape")
        # a page that does not move on would be read for ever, or hide cards
        if rows and after and min(r["id"] for r in rows) <= after:
            raise SyncError("Paperclip list did not move on")
        cards += rows
        if len(rows) < PAGE:
            return cards
        after = rows[-1]["id"]
    raise SyncError("Paperclip list did not end")


def number_of(card):
    value = (card.get("kvLabels") or {}).get("empire-task", "")
    return int(value) if re.fullmatch(r"[1-9][0-9]{0,9}", value) else None


def version_of(card):
    """The task version the card was copied from; one that is no number is newer than any: such a card is left alone."""
    value = str((card.get("kvLabels") or {}).get("empire-version", "0"))
    return int(value) if re.fullmatch(r"[0-9]{1,15}", value) else float("inf")


def held_by_us(card, me):
    return (
        card.get("assigneeUserId") == me
        and (card.get("kvLabels") or {}).get(HELD) == "sync"
    )


CONF = Path.home() / ".config" / "paperclip-task-sync.conf"


def settings_mark():
    try:
        return hashlib.sha256(CONF.read_bytes()).hexdigest()
    except OSError:
        return ""


def same_settings():
    """Is the file with the words that stay out still the one task_sync.sh read? After a change nothing more is written."""
    return settings_mark() == os.environ.get("PAPERCLIP_SETTINGS", "")


def know_settings():
    """Started without task_sync.sh: the file as it is now is what a change is seen against."""
    os.environ.setdefault("PAPERCLIP_SETTINGS", settings_mark())


def open_itself(card):
    """Neither private nor hidden, as far as a card in a list says it. One in a channel stays out: the card does not say who
    is in there."""
    # (one with a harnessKind is Paperclip's own work: it hides that from the lists)
    names = ("hiddenAt", "harnessKind", "channelId", "externalChannelBinding")
    closed = [card.get(k) for k in names]
    return card.get("visibility") in (None, "open") and not any(closed)


def in_sight(card):
    """The same of a card read by itself, which names its project too. A project that this key may not read is private: only
    what is open to all gets told what the AI does."""
    project = card.get("project") or {}
    return open_itself(card) and (
        not (project or card.get("projectId")) or project.get("visibility") == "open"
    )


def free(card, me):
    """Nobody but this sync holds the card. A field that is missing counts as held."""
    for field in ASSIGNMENT_FIELDS:
        if field not in card:
            return False
        if card[field] is not None and not (
            field == "assigneeUserId" and held_by_us(card, me)
        ):
            return False
    return True


def usable(card, me):
    """False for a card that an agent works on inside Paperclip: its comments are for that agent, and wake it."""
    return all(
        field in card
        and (card[field] is None or (field == "assigneeUserId" and card[field] == me))
        for field in ASSIGNMENT_FIELDS
    )


def needs_hint(card, me, now):
    """A new card that the owner made by hand and gave no order on. A field that is missing counts as no."""
    try:
        age = now - datetime.fromisoformat(card["createdAt"])
        return (
            HINT_AFTER <= age <= HINT_UNTIL
            and card["createdByUserId"] == me
            and card["createdByAgentId"] is None
            and card["originKind"] == "manual"
            and card.get("scope") != "chat"
            and card["status"] not in ("done", "cancelled")
            and number_of(card) is None
            and ORDER not in (card.get("kvLabels") or {})
            and not (card.get("parentId") or card.get("blocks"))
            and open_itself(card)
            and usable(card, me)
        )
    except (KeyError, TypeError, ValueError):
        return False


def give_hints(call, cards, me, now, apply):
    """{given, problem}. The request id of the hint is made from the card's, so Paperclip keeps one also after a lost answer."""
    out = {"given": 0, "problem": ""}
    for card in [c for c in cards if needs_hint(c, me, now)][:MAX_HINT_READS]:
        if out["given"] >= MAX_HINTS:
            break
        try:
            if apply:
                card = call("GET", f"/issues/{card['id']}")
                # (a comment on a card that an agent took meanwhile would wake it)
                if not (needs_hint(card, me, now) and in_sight(card)):
                    continue
                once = str(uuid5(NAMESPACE_URL, f"empire-hint:{card['id']}"))
                hint = {"body": HINT, "clientRequestId": once}
                call("POST", f"/issues/{card['id']}/comments", hint)
                label = {"kvLabels": {ORDER: "hint"}}
                call("PATCH", f"/issues/{card['id']}", label)
            out["given"] += 1
        except SyncError as why:
            out["problem"] = f"the hint on a card made by hand: {why}"
            if not task_facts.THIS_CARD.search(str(why)):
                break
    return out


def waits_of(item):
    """What the label says of the tasks this one waits for: "" when there are none, None when that is not known."""
    numbers = item.get("blocked_by")
    if not isinstance(numbers, list) or item.get("dependencies_truncated") is not False:
        return None
    numbers = sorted(set(numbers))
    more = f" +{len(numbers) - WAITS_SHOWN}" if len(numbers) > WAITS_SHOWN else ""
    return " ".join(f"#{n}" for n in numbers[:WAITS_SHOWN]) + more


def change_for(card, task, me, now, waits=None, kind=None):
    """(change, None), (None, reason it is left alone) or (None, None) when it is right already."""
    labels = card.get("kvLabels") or {}
    known = labels.get("empire-task-uuid")
    if known is None:
        marker = IMPORT_MARKER.search(card.get("description") or "")
        if not marker or int(marker[1]) != task["number"]:
            return None, "card_not_ours"
    elif known != task["id"]:
        return None, "other_task"
    if task.get("archived_at") or tagged_private(task.get("tags")):
        return None, "excluded"
    if task["status"] not in STATUSES:
        return None, "unknown_status"
    want, have = STATUSES[task["status"]], card["status"]
    relabel = {}
    if waits is not None and waits != labels.get(WAITS, ""):
        relabel = {WAITS: waits or None}
    if kind is not None and kind != labels.get(TYPE):
        relabel[TYPE] = kind
    usable = (
        free(card, me)
        and not (card.get("parentId") or card.get("blocks"))
        and int(labels.get("empire-version", "0")) <= task["version"]
    )
    # the owner may have moved an open card from backlog to todo: both mean "not started"
    if have == want or (want == "backlog" and have == "todo"):
        if want == "in_progress" or not held_by_us(card, me):
            # only the label: the status is not sent, so a card moved meanwhile is not moved back
            return ({"kvLabels": relabel} if relabel and usable else None), None
        want = have  # somebody moved it by hand: only let go of it
    if not free(card, me):
        return None, "held_in_paperclip"
    if card.get("parentId") or card.get("blocks"):
        return None, "linked_in_paperclip"
    if int(labels.get("empire-version", "0")) > task["version"]:
        return None, "older_than_the_card"
    change = {
        "status": want,
        "kvLabels": {
            "empire-task-uuid": task["id"],
            "empire-version": str(task["version"]),
            "empire-status": task["status"],
            "empire-synced-at": iso(now.replace(microsecond=0)),
            **relabel,
        },
    }
    if want == "in_progress":
        change["assigneeUserId"] = me
        change["kvLabels"][HELD] = "sync"
    elif held_by_us(card, me):
        change["assigneeUserId"] = None
        change["kvLabels"][HELD] = None
    if want == "blocked":
        change["unblockDescriptor"] = {
            "owner": "board",
            "action": f'Solo Empire #{task["number"]}: comment "สั่ง: พร้อมทำ" here, or change it in the Tasks API.',
        }
    return change, None


def is_private(task, exclude):
    """Words that must stay out of Paperclip; without the pattern nothing is known to be free of them."""
    if exclude is None or not isinstance(task.get("tags"), list):
        return True
    # a field the answer left out stops the run (KeyError): it may be the one with the word
    words = [task[k] for k in ("title", "description", "project", "tags")]
    return bool(
        tagged_private(task["tags"])
        or exclude.search(json.dumps(words, ensure_ascii=False))
        or task_links.named(exclude, words[:3] + task["tags"])
    )


def check(answer, change):
    """Stop the run when the card is not what was asked for."""
    labels = answer.get("kvLabels") or {}
    if any(answer.get(f) for f in ASSIGNMENT_FIELDS if f != "assigneeUserId"):
        raise SyncError(
            f"{answer.get('identifier')} got an agent while it was changed: look at it in Paperclip"
        )
    if (
        "status" in change
        and (
            answer.get("status") != change["status"]
            or answer.get("assigneeUserId") != change.get("assigneeUserId")
        )
        or any(labels.get(k) != v for k, v in change["kvLabels"].items())
    ):
        raise SyncError(f"{answer.get('identifier')} did not take the change")


def card_for(task, projects, me, now):
    status = STATUSES[task["status"]]
    body = {
        "title": task["title"],
        "description": f"สำเนาจาก Solo Empire งาน #{task['number']} (สถานะตอนนำเข้า: {task['status']}) "
        "แก้ตัวจริงที่ Tasks API หรือคอมเมนต์ว่า สั่ง: ช่วย",
        "status": status,
        "priority": priority(task),
        "kvLabels": {
            "empire-task": str(task["number"]),
            "empire-task-uuid": task["id"],
            "empire-version": str(task["version"]),
            "empire-status": task["status"],
            "empire-synced-at": iso(now.replace(microsecond=0)),
            TYPE: task_facts.kind_of(task["tags"]),
        },
        "idempotencyKey": str(
            uuid5(NAMESPACE_URL, f"solo-empire-paperclip:{COMPANY}:{task['id']}")
        ),
    }
    if project := projects.get(task.get("project")):
        body["projectId"] = project
    if status == "in_progress":
        body["assigneeUserId"] = me
        body["kvLabels"][HELD] = "sync"
    if status == "blocked":
        body["unblockDescriptor"] = {
            "owner": "board",
            "action": f'Solo Empire #{task["number"]}: comment "สั่ง: พร้อมทำ" here, or change it in the Tasks API.',
        }
    return body


def sync(
    call,
    lookup,
    listing,
    me,
    exclude,
    apply,
    limit=MAX_CHANGES,
    runs=None,
    pr=None,
    openbot=None,
    keep=None,
    agent_turn=None,
    drop=None,
    facts_turn=None,
):
    counts, changed, skipped = Counter(), [], []
    by_number, titles = {}, set()
    cards = all_cards(call)
    for card in cards:
        titles.add(card["title"])
        if (number := number_of(card)) is not None:
            by_number.setdefault(number, []).append(card)
    if not by_number:
        raise SyncError("no task cards found: wrong company or key")
    numbers = sorted(by_number)
    tasks, waits, items, kinds, answered = {}, {}, {}, {}, set()
    # whatever stops this run later, task_live.py writes nothing more on a card that must not have it
    drop = drop or (lambda numbers: None)
    drop({n for n, found in by_number.items() if len(found) > 1})
    by_task = task_links.runs_by_task(runs)
    for start in range(0, len(numbers), 100):
        batch = numbers[start : start + 100]
        for item in lookup(batch)["items"]:
            answered.add(item["number"])
            if item.get("outcome") == "found":
                tasks[item["number"]] = item["task"]
                waits[item["number"]] = waits_of(item)
                items[item["number"]] = item
                if not is_private(item["task"], exclude):
                    kinds[item["number"]] = task_facts.kind_of(item["task"]["tags"])
        drop(
            {
                n
                for n in batch
                if n not in tasks
                or tasks[n].get("archived_at")
                or is_private(tasks[n], exclude)
                or task_links.stays_out(tasks[n], by_task.get(n, []), exclude)
            }
        )

    def skip(number, reason):
        counts[reason] += 1
        skipped.append({"task": number, "reason": reason})

    plan, types_only = [], []
    for number in numbers:
        if len(by_number[number]) > 1:
            skip(number, "two_cards")
            continue
        if number not in tasks:
            skip(number, "task_not_found")
            continue
        card = by_number[number][0]
        change, reason = change_for(
            card, tasks[number], me, datetime.now(UTC), waits[number], kinds.get(number)
        )
        if reason == "card_not_ours":
            # the list cuts long texts, and the importer's line is at the end
            card = call("GET", f"/issues/{card['id']}")
            change, reason = change_for(
                card,
                tasks[number],
                me,
                datetime.now(UTC),
                waits[number],
                kinds.get(number),
            )
        if reason:
            skip(number, reason)
        elif change is None:
            counts["right"] += 1
        elif "status" not in change and set(change["kvLabels"]) == {TYPE}:
            types_only.append((number, card))
        else:
            plan.append((number, card))

    # the import made one card for many copies of the same alert: a title that has a card gets no second one
    fresh = []
    if exclude is not None:
        for task in listing():
            if task["number"] in by_number:
                continue
            if is_private(task, exclude):
                skip(task["number"], "excluded")
            elif task["title"] in titles:
                skip(task["number"], "same_title_as_a_card")
            elif not canonical_uuid(task["id"]):
                raise SyncError("Tasks API list has an invalid id")
            else:
                fresh.append(task)
                titles.add(task["title"])
    if len(plan) + len(fresh) > limit:
        raise SyncError(
            f"{len(plan) + len(fresh)} changes in one run (limit {limit}): look first, then --limit"
        )

    def carry_out(plan):
        for number, card in plan:
            task = tasks[number]
            if apply:
                card = call("GET", f"/issues/{card['id']}")
                if number_of(card) != number:
                    skip(number, "card_not_ours")
                    continue
            change, reason = change_for(
                card, task, me, datetime.now(UTC), waits[number], kinds.get(number)
            )
            if change is None:
                skip(number, reason or "changed_meanwhile")
                continue
            if apply:
                check(call("PATCH", f"/issues/{card['id']}", change), change)
            counts["updated" if apply else "to_update"] += 1
            changed.append(
                {
                    "task": number,
                    "card": card.get("identifier"),
                    "from": card["status"],
                    "to": change.get("status", card["status"]),
                }
            )

    carry_out(plan)
    homes = {
        old["id"]: old.get("projectId") for olds in by_number.values() for old in olds
    }
    project_rows, made_now = [], []
    if fresh or ((keep or facts_turn) and any(homes.values())):
        project_rows = call("GET", f"/companies/{COMPANY}/projects")
        if not isinstance(project_rows, list):
            project_rows = project_rows["projects"]
    projects = {p["name"]: p["id"] for p in project_rows}
    for task in fresh:
        body = card_for(task, projects, me, datetime.now(UTC))
        identifier = None
        if apply:
            made = call("POST", f"/companies/{COMPANY}/issues", body)
            check(made, body)
            identifier = made.get("identifier")
            made_now.append((task, made["id"]))
            homes[made["id"]] = body.get("projectId")
        counts["added" if apply else "to_add"] += 1
        changed.append(
            {
                "task": task["number"],
                "card": identifier,
                "from": None,
                "to": body["status"],
            }
        )
    links, facts = None, None
    if pr is not None:
        # only cards that are this task's own: never a private task, never a card somebody works on in Paperclip
        left = {row["task"] for row in skipped}
        rows = [
            (tasks[n], by_number[n][0]["id"])
            for n in numbers
            if n in tasks and n not in left and not is_private(tasks[n], exclude)
        ]

        def ours(task, card_id):
            """Read again right before its links: a card with the right status was not asked who holds it."""
            card = call("GET", f"/issues/{card_id}")
            return (
                number_of(card) == task["number"]
                and change_for(card, task, me, datetime.now(UTC))[1] is None
                and free(card, me)
                and in_sight(card)
                and version_of(card) <= task["version"]
                and not (card.get("parentId") or card.get("blocks"))
            )

        rows += made_now
        # (a project that is not listed, or not as open, is private: see in_sight)
        projects_open = {None} | {
            p["id"] for p in project_rows if p.get("visibility") == "open"
        }
        shut = {c["id"] for c in cards if not open_itself(c)}
        open_to_all = {
            card
            for _, card in rows
            if card not in shut and homes.get(card) in projects_open
        }
        if keep:  # the cards task_live.py may write to until the next run
            late = {
                task["number"]
                for task, card in rows
                for old in by_number.get(task["number"], ())
                if not (free(old, me) and version_of(old) <= task["version"])
                or old.get("parentId")
                or old.get("blocks")
            }
            keep(
                {
                    str(task["number"]): [
                        card,
                        task["id"],
                        task["version"],
                        task.get("external_url"),
                    ]
                    for task, card in rows
                    # without the records nobody knows which repository a task is about
                    if runs is not None
                    and task["number"] not in late
                    and card in open_to_all
                    and not task_links.stays_out(
                        task, by_task.get(task["number"], []), exclude
                    )
                }
            )
        turn, states = int(datetime.now(UTC).timestamp() // 600), {}
        links = task_links.sync_links(
            call,
            rows,
            runs,
            pr,
            apply,
            ours,
            turn,
            exclude,
            limit,
            openbot,
            agent_turn,
            states,
        )
        if facts_turn:
            told = [
                (task, card)
                for task, card in rows
                if task["number"] in items
                and card in open_to_all
                # without the records nobody knows which repository a task is about: the documents stay as they are
                and runs is not None
                and not task_links.stays_out(
                    task, by_task.get(task["number"], []), exclude
                )
            ]
            whole = answered >= set(numbers)
            facts = task_facts.write(
                call,
                COMPANY,
                facts_of(told, items, whole, by_task, states, openbot, exclude),
                apply,
                ours,
                facts_turn,
                SyncError,
                turn,
            )
    hints = give_hints(call, cards, me, datetime.now(UTC), apply)

    # last, and never in the way of the rest: the kind alone. Open tasks first, what is too much for one run in the next
    types_only.sort(key=lambda row: tasks[row[0]]["status"] not in OPEN)
    room, types = limit - len(plan) - len(fresh), {"problem": ""}
    if types_only[room:]:
        counts["type_later"] = len(types_only[room:])
    try:
        carry_out(types_only[:room])
    except SyncError as why:
        types["problem"] = f"the kind of work on the cards: {why}"

    return {
        "at": iso(datetime.now(UTC).replace(microsecond=0)),
        "applied": apply,
        "cards": sum(map(len, by_number.values())),
        "counts": dict(counts),
        "changed": changed,
        "skipped": skipped,
        **({"links": links} if links is not None else {}),
        **({"facts": facts} if facts is not None else {}),
        **({"hints": hints} if any(hints.values()) else {}),
        **({"types": types} if types["problem"] else {}),
    }


def facts_of(rows, items, whole, by_task, states, openbot, exclude):
    """(task, card id, what its card says of it) of these cards, which are open to all: only these tasks are named to others.
    `whole`: was every task that has a card asked about?"""
    shown, waiting = {task["number"]: task for task, _ in rows}, {}
    for number, item in items.items():
        for other in item.get("blocked_by") or ():
            waiting.setdefault(other, set()).add(number)
    whole = whole and all(waits_of(item) is not None for item in items.values())
    out, now = [], time.time()
    for task, card in rows:
        number = task["number"]
        item = items[number]
        text = task_facts.text_of(
            task,
            None if waits_of(item) is None else set(item["blocked_by"]),
            item.get("dependencies_truncated") is True,
            waiting.get(number, set()),
            whole,
            shown,
            by_task.get(number, []),
            states.get(number),
            openbot,
            exclude,
            now,
        )
        out.append((task, card, text))
    return out


def words_mark():
    """Which words stayed out when the list was made: with others it says nothing."""
    pattern = os.environ.get("PAPERCLIP_SYNC_EXCLUDE") or ""
    return hashlib.sha256(pattern.encode()).hexdigest()[:16]


def keep_cards(cards):
    """{task number: [card id, task id, version, its own link]} of the cards that passed every rule here, for task_live.py."""
    part = CARDS.with_suffix(".tmp")
    with owner_file(part) as out:
        json.dump({"at": time.time(), "words": words_mark(), "cards": cards}, out)
    with card_lock():  # a card that is being written now was still on the list
        os.replace(part, CARDS)


def drop_cards(numbers):
    """Take these tasks off that list at once. A list that cannot be read lets task_live.py write nothing anyway."""
    with card_lock():
        try:
            got = json.loads(CARDS.read_text())
            left = {n: row for n, row in got["cards"].items() if int(n) not in numbers}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return
        if left != got["cards"]:
            part = CARDS.with_suffix(".tmp")
            with owner_file(part) as out:
                json.dump({**got, "cards": left}, out)
            os.replace(part, CARDS)


@contextlib.contextmanager
def card_lock():
    with owner_file(LIVE.with_name("agent.lock")) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def titles():
    """{card id: (when the newest run that its "agent" title was about began, when task_live.py last wrote it)}"""
    try:
        got = json.loads(LIVE.with_name("titles.json").read_text())
        return {k: (float(began), float(at)) for k, (began, at) in got.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def titled(card, began, live_at=0):
    """Under card_lock(), after the title was written: keep which run it is about, and when it was the live one's."""
    got = titles()
    if began < got.get(card, (0, 0))[0] or (began, live_at) == got.get(card):
        return
    newest = sorted({**got, card: (began, live_at)}.items(), key=lambda row: -row[1][0])
    path = LIVE.with_name("titles.json")
    part = path.with_suffix(".tmp")
    with owner_file(part) as out:
        json.dump(dict(newest[:TITLES_MAX]), out)
    os.replace(part, path)


def let_go(card):
    """The title of this card is not the live one's any more."""
    with card_lock():
        titled(card, titles().get(card, (0, 0))[0])


def may_title(card, began):
    """Under card_lock(): False when the "agent" title of this card is about a newer run than the one that `began` then, by
    whichever of the two writers."""
    return not 0 < began < titles().get(card, (0, 0))[0]


def maybe_written(error):
    """Paperclip may have done a write whose answer was lost; one that it refused it did not, and a read is none."""
    lost = r"Paperclip (did not answer \(|answered 5\d\d to )(?!GET)"
    return bool(re.search(lost, str(error)))


@contextlib.contextmanager
def facts_turn():
    """One writer at a time for the card's document; False when the words that stay out have changed."""
    with card_lock():
        yield same_settings()


@contextlib.contextmanager
def agent_turn(number, card, began=0):
    """One writer at a time for the "agent" product. `live` when task_live.py wrote this very card's a moment ago, or when it
    is about a newer run than the one that `began` then (the Mac's report is away for now)."""
    with card_lock():
        try:
            said, at, its, newest = json.loads(LIVE.read_text())[str(number)]
            # also when its last try failed, or nobody knows whether the title got through
            at = max(0 if said == NO_CARD else at, titles().get(card, (0, 0))[1])
            lease = 0 <= time.time() - at < LIVE_OWNS
            live = its == card and (lease or 0 < began < newest)
        except (OSError, ValueError, KeyError, TypeError):
            live = False
        # nothing more is written either once the file with the words that stay out has changed
        live = live or not may_title(card, began) or not same_settings()
        # `may`: asked once more right before the write, after what is read for it
        known = titles().get(card, (0, 0))[0] == began
        turn = types.SimpleNamespace(
            live=live, wrote=False, may=same_settings, known=known
        )
        try:
            yield turn
        except SyncError as error:
            turn.wrote = maybe_written(error)
            raise
        finally:
            if turn.wrote:  # not a title that Paperclip refused
                titled(card, began)


def owner_file(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w")


def login():
    """Ask for a key; it is saved in an owner-only file for `secret put`, never printed."""
    asked = paperclip(
        "POST",
        "/cli-auth/challenges",
        {
            "command": "keep the task cards in step with the Tasks API",
            "clientName": "Solo Empire task sync",
            "requestedAccess": "board",
            "requestedCompanyId": COMPANY,
        },
    )
    print("Open and approve within 10 minutes:", asked["approvalPath"], flush=True)
    poll = asked["pollPath"].removeprefix("/api") + "?"
    poll += urlencode({"token": asked["token"]})
    while (status := paperclip("GET", poll)["status"]) == "pending":
        time.sleep(3)
    if status != "approved":
        raise SyncError("not approved: " + status)
    with owner_file(STATE / "new-key") as out:
        out.write(asked["boardApiToken"])
    print("approved; saved in", STATE / "new-key")


def problems_of(result):
    """What went wrong beside the cards' status: the run went on, and says so at its end."""
    parts = [result.get(name) or {} for name in ("links", "facts", "hints", "types")]
    return [part["problem"] for part in parts if part.get("problem")]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--login", action="store_true")
    parser.add_argument("--limit", type=int, default=MAX_CHANGES)
    args = parser.parse_args()
    know_settings()
    if args.login:
        login()
        return
    key, token = os.environ.get(KEY_NAME), os.environ.get(TASKS_NAME)
    if not key or not token:
        raise SyncError(f"{KEY_NAME} and {TASKS_NAME} are needed")
    pattern = os.environ.get("PAPERCLIP_SYNC_EXCLUDE")
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("another run is going")
            return

        def call(method, path, body=None):
            return paperclip(method, path, body, key)

        me = call("GET", "/cli-auth/me").get("userId")
        if not me:
            raise SyncError("the key has no owner")
        result = sync(
            call,
            lambda numbers: tasks_lookup(numbers, token),
            lambda: open_tasks(token),
            me,
            re.compile(pattern, re.IGNORECASE) if pattern else None,
            args.apply,
            args.limit,
            task_links.read_runs(),
            task_links.pull_request,
            os.environ.get("PAPERCLIP_SYNC_OPENBOT_URL") or None,
            keep_cards if args.apply else None,
            agent_turn,
            drop_cards if args.apply else None,
            facts_turn,
        )
        print(json.dumps(result, ensure_ascii=False))
        if args.apply:
            with owner_file(STATE / "last.json") as out:
                json.dump(result, out, ensure_ascii=False)
        if problems := problems_of(result):
            raise SyncError("; ".join(problems))


if __name__ == "__main__":
    try:
        main()
    except (SyncError, ValueError) as error:
        # ProjectionError is a ValueError with a safe message; any other is named by its type only
        safe = isinstance(error, SyncError) or type(error).__name__ == "ProjectionError"
        sys.exit("sync stopped: " + (str(error) if safe else type(error).__name__))
