"""Copy the open tasks of the Tasks API into Paperclip as unassigned backlog items.

The Tasks API stays the owner of every task; this makes a copy. A copy carries the label empire-task=<number>, so
running it again adds only what is missing. Nothing is assigned, so no agent starts. The access key exists only in this
process: Paperclip asks its signed-in owner to approve it, and it is revoked at the end.

  python3 import_tasks.py <tasks.json> --dry-run | --apply
  python3 import_tasks.py --plan-projection <fixture.json>
  python3 import_tasks.py --inspect-projection <approved-scope.json> [<flow-export.json>]
"""

import http.client
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from task_projection import PRIVATE_TAGS

BASE = "http://localhost:3100"
COMPANY = "a06c261e-f9ed-4193-b51e-85ce221c1db5"
ROOT = "/companies/" + COMPANY
OPEN = ("todo", "in_progress", "blocked")
PRIORITY = {1: "critical", 2: "high", 3: "medium", 4: "low", 5: "low"}


def say(*a):
    print(*a, flush=True)


def call(method, path, body=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = json.dumps(body).encode() if body is not None else None
    host = urllib.parse.urlsplit(BASE)
    for attempt in range(5):
        # only the path varies: no other scheme or host can be reached
        conn = http.client.HTTPConnection(host.hostname, host.port, timeout=60)
        try:
            conn.request(method, "/api" + path, data, headers)
            r = conn.getresponse()
            raw = r.read()
        finally:
            conn.close()
        if r.status == 429 and attempt < 4:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status >= 300:
            where = path.split("?")[0]
            detail = raw[:300].decode(errors="replace")
            raise RuntimeError(f"{method} {where}: {r.status} {detail}")
        return json.loads(raw) if raw else None


def priority(task):
    # the label in the title wins: some numbers were entered upside down
    m = re.search(r"\bP([0-3])\b", task["title"])
    return PRIORITY[int(m.group(1)) + 1 if m else task["priority"] or 3]


def body(task, project_id):
    number, status = task["id"], task["status"]
    lines = [
        task["description"] or "",
        "",
        "---",
        f"สำเนาจาก Solo Empire งาน #{number} (สถานะตอนนำเข้า: {status}) แก้ตัวจริงที่ Tasks API",
    ]
    if "agent:claude" in task["tags"]:
        lines.append("ระบบเดิม (agent-tasks) ทำงานนี้อยู่ ห้ามเริ่มที่นี่ จะทำซ้ำกัน")
    if task["due_date"]:
        lines.append("กำหนด: " + str(task["due_date"]))
    if task["external_url"]:
        lines.append("ลิงก์: " + str(task["external_url"]))
    if task["tags"]:
        lines.append("ป้าย: " + ", ".join(task["tags"]))
    return {
        "title": task["title"],
        "description": "\n".join(lines).strip(),
        "status": "backlog",
        "priority": priority(task),
        "projectId": project_id,
        "kvLabels": {"empire-task": str(number)},
        # two runs at once make one card
        "idempotencyKey": str(
            uuid5(NAMESPACE_URL, f"solo-empire-import:{COMPANY}:{number}")
        ),
    }


def approved_key():
    c = call(
        "POST",
        "/cli-auth/challenges",
        {
            "command": "copy open tasks from Solo Empire into Paperclip",
            "clientName": "Claude Code (Mac mini)",
            "requestedAccess": "board",
            "requestedCompanyId": COMPANY,
        },
    )
    say("APPROVE:", c["approvalUrl"] or BASE + c["approvalPath"])
    say("expires:", c["expiresAt"])
    query = urllib.parse.urlencode({"token": c["token"]})
    poll = c["pollPath"].removeprefix("/api") + "?" + query
    while True:
        status = call("GET", poll)["status"]
        if status == "approved":
            return c["boardApiToken"]
        if status != "pending":
            say("not approved:", status)
            sys.exit(3)
        time.sleep(3)


def main():
    if sys.argv[1:2] == ["--inspect-projection"]:
        from task_projection_live import inspect_from_file

        if len(sys.argv) not in (3, 4):
            sys.exit(
                "usage: import_tasks.py --inspect-projection <approved-scope.json> [<flow-export.json>]"
            )
        evidence = Path(sys.argv[3]) if len(sys.argv) == 4 else None
        inspect_from_file(Path(sys.argv[2]), PRIORITY, evidence)
        return
    if sys.argv[1:2] == ["--plan-projection"]:
        from task_projection import print_projection

        if len(sys.argv) != 3:
            sys.exit("usage: import_tasks.py --plan-projection <fixture.json>")
        print_projection(Path(sys.argv[2]), PRIORITY)
        return
    loaded = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    tasks = [
        t
        for t in loaded
        if t["status"] in OPEN and not PRIVATE_TAGS.intersection(t["tags"] or [])
    ]
    if len(tasks) < len(loaded):
        say(f"left out: {len(loaded) - len(tasks)} finished or private tasks")
    tasks.sort(key=lambda t: t["id"])
    names = sorted({t["project"] for t in tasks})
    if sys.argv[2:] != ["--apply"]:
        say(f"would copy {len(tasks)} tasks into {len(names)} projects")
        for t in tasks[:2] + tasks[-2:]:
            say(json.dumps(body(t, "<project>"), ensure_ascii=False)[:420])
        return
    key = approved_key()
    say("approved")
    try:
        found = call("GET", ROOT + "/projects", key=key)
        if not isinstance(found, list):
            found = found["projects"]
        projects = {p["name"]: p["id"] for p in found}
        added = skipped = 0
        failed = []
        for t in tasks:
            number, name = t["id"], t["project"]
            try:
                query = urllib.parse.urlencode({"kvLabel": f"empire-task={number}"})
                have = call("GET", ROOT + "/issues?" + query, key=key)
                if have:
                    skipped += 1
                    continue
                if name not in projects:
                    new = call("POST", ROOT + "/projects", {"name": name}, key)
                    projects[name] = new["id"]
                made = call("POST", ROOT + "/issues", body(t, projects[name]), key)
                if made.get("assigneeAgentId") or made.get("status") != "backlog":
                    state = (made.get("status"), made.get("assigneeAgentId"))
                    say("STOP: task", number, "came out as", *state)
                    sys.exit(4)
                added += 1
                if added == 1:
                    say("first one is in, unassigned, backlog")
            except RuntimeError as e:
                failed.append(number)
                say("failed", number, e)
                if len(failed) >= 5:
                    say("STOP: too many failures")
                    break
        say(f"added {added}, already there {skipped}, failed {failed}")
        if failed:
            sys.exit(1)
    finally:
        call("POST", "/cli-auth/revoke-current", {}, key)
        say("key revoked")


if __name__ == "__main__":
    main()
