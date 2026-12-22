#!/usr/bin/env python3
"""Copy the open tasks of the Tasks API into Paperclip as unassigned backlog items.

The Tasks API stays the owner of every task; this makes a copy. A copy carries the label empire-task=<number>, so
running it again adds only what is missing. Nothing is assigned, so no agent starts. The access key exists only in this
process: Paperclip asks its signed-in owner to approve it, and it is revoked at the end.

  import_tasks.py <tasks.json> --dry-run | --apply
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://localhost:3100"
COMPANY = "a06c261e-f9ed-4193-b51e-85ce221c1db5"
PRIORITY = {1: "critical", 2: "high", 3: "medium", 4: "low", 5: "low"}


def say(*a):
    print(*a, flush=True)


def call(method, path, body=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(BASE + "/api" + path, json.dumps(body).encode() if body is not None else None,
                                 headers, method=method)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 4:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(f"{method} {path.split('?')[0]}: {e.code} {e.read()[:300].decode(errors='replace')}")


def priority(task):
    m = re.search(r"\bP([0-3])\b", task["title"])  # the label in the title wins: some numbers were entered upside down
    return PRIORITY[int(m.group(1)) + 1 if m else task["priority"] or 3]


def body(task, project_id):
    lines = [task["description"] or "", "", "---",
             f"สำเนาจาก Solo Empire งาน #{task['id']} (สถานะตอนนำเข้า: {task['status']}) แก้ตัวจริงที่ Tasks API"]
    if "agent:claude" in task["tags"]:
        lines.append("ระบบเดิม (agent-tasks) ทำงานนี้อยู่ ห้ามเริ่มที่นี่ จะทำซ้ำกัน")
    if task["due_date"]:
        lines.append(f"กำหนด: {task['due_date']}")
    if task["external_url"]:
        lines.append(f"ลิงก์: {task['external_url']}")
    if task["tags"]:
        lines.append("ป้าย: " + ", ".join(task["tags"]))
    return {"title": task["title"], "description": "\n".join(lines).strip(), "status": "backlog",
            "priority": priority(task), "projectId": project_id, "kvLabels": {"empire-task": str(task["id"])}}


def approved_key():
    c = call("POST", "/cli-auth/challenges", {"command": "copy open tasks from Solo Empire into Paperclip",
                                              "clientName": "Claude Code (Mac mini)", "requestedAccess": "board",
                                              "requestedCompanyId": COMPANY})
    say("APPROVE:", c["approvalUrl"] or BASE + c["approvalPath"])
    say("expires:", c["expiresAt"])
    poll = c["pollPath"].removeprefix("/api") + "?" + urllib.parse.urlencode({"token": c["token"]})
    while True:
        status = call("GET", poll)["status"]
        if status == "approved":
            return c["boardApiToken"]
        if status != "pending":
            say("not approved:", status)
            sys.exit(3)
        time.sleep(3)


def main():
    tasks = sorted(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), key=lambda t: t["id"])
    names = sorted({t["project"] for t in tasks})
    if sys.argv[2:] != ["--apply"]:
        say(f"would copy {len(tasks)} tasks into {len(names)} projects")
        for t in tasks[:2] + tasks[-2:]:
            say(json.dumps(body(t, "<project>"), ensure_ascii=False)[:420])
        return
    key = approved_key()
    say("approved")
    try:
        found = call("GET", f"/companies/{COMPANY}/projects", key=key)
        projects = {p["name"]: p["id"] for p in (found if isinstance(found, list) else found["projects"])}
        added = skipped = 0
        failed = []
        for t in tasks:
            try:
                have = call("GET", f"/companies/{COMPANY}/issues?" + urllib.parse.urlencode(
                    {"kvLabel": f"empire-task={t['id']}"}), key=key)
                if have:
                    skipped += 1
                    continue
                if t["project"] not in projects:
                    projects[t["project"]] = call("POST", f"/companies/{COMPANY}/projects",
                                                  {"name": t["project"]}, key)["id"]
                made = call("POST", f"/companies/{COMPANY}/issues", body(t, projects[t["project"]]), key)
                if made.get("assigneeAgentId") or made.get("status") != "backlog":
                    say("STOP: task", t["id"], "came out as", made.get("status"), made.get("assigneeAgentId"))
                    sys.exit(4)
                added += 1
                if added == 1:
                    say("first one is in, unassigned, backlog")
            except RuntimeError as e:
                failed.append(t["id"])
                say("failed", t["id"], e)
                if len(failed) >= 5:
                    say("STOP: too many failures")
                    break
        say(f"added {added}, already there {skipped}, failed {failed}")
    finally:
        call("POST", "/cli-auth/revoke-current", {}, key)
        say("key revoked")


main()
