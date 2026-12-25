"""The proof behind a task card: its pull request and the Claude session of its newest agent run.

Both are kept as Paperclip work products, one of each per card, found again by their external id and changed in place.
The runs come from the hub's run records on this machine and the state of a pull request from GitHub; what could not be
read is left as it is on the card, never guessed. Nothing here starts, assigns or closes anything.
"""

import json
import re
import subprocess
import time
from pathlib import Path

RECORDS = (
    Path.home() / ".local/share/bookchaowalit/hub/infra/scripts/agent/run_records.py"
)
PR = re.compile(r"https://github\.com/(bookchaowalit[\w-]*/[\w.-]+)/pull/([1-9][0-9]*)")
SESSION = re.compile(r"https://claude\.ai/code/session_[A-Za-z0-9]+")
BRANCH = re.compile(r"agents/task-t([1-9][0-9]*)")
OURS = {"pull_request": "empire-task-pr", "preview_url": "empire-task-session"}
FINAL = ("merged", "closed")
# one record that cannot be read, or is damaged, may be the newest one: an older session must not pass for it
READ = """
import json, sys
sys.path.insert(0, sys.argv[1])
import run_records
rows = run_records.listing(30, "", False, strict=True)
names = [p.stem for p in run_records.root().glob("*.json") if run_records.RUN_ID.fullmatch(p.stem)]
if any(run_records.read(n) is None and (run_records.root() / f"{n}.json").exists() for n in names):
    sys.exit("a damaged run record")
print(json.dumps(rows))
"""
MAX_WRITES = 80  # a first run fills the board over a few rounds
MAX_ASKED = 40  # pull requests asked about in one run
MAX_SECONDS = (
    90  # and the time for that: the timer's service is stopped after eight minutes
)
ACTIVE = ("queued", "starting", "working")


def read_runs(run=subprocess.run):
    """This machine's agent runs of 30 days, newest first; None when they cannot be read."""
    try:
        got = run(
            ["python3", "-c", READ, str(RECORDS.parent)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        rows = json.loads(got.stdout)["runs"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    return rows if isinstance(rows, list) else None


def pull_request(url, run=subprocess.run):
    """The pull request's state in Paperclip's words, or None when GitHub gave no answer."""
    try:
        got = run(
            ["gh", "pr", "view", url, "--json", "state,isDraft"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        now = json.loads(got.stdout)
        state, draft = now["state"], now["isDraft"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    if state == "OPEN":
        return "draft" if draft else "ready_for_review"
    return {"MERGED": "merged", "CLOSED": "closed"}.get(state)


def runs_by_task(runs):
    """The runs of each task number, newest first: a fix run is found by the branch of the task."""
    found = {}
    for row in runs or ():
        if not isinstance(row, dict) or row.get("host") != "wsl":
            continue
        number = row.get("task_number")
        if not isinstance(number, int):
            branch = BRANCH.fullmatch(str(row.get("branch") or ""))
            number = int(branch[1]) if branch else None
        if number:
            found.setdefault(number, []).append(row)
    return found


def session_of(runs):
    """The session of the newest run. When that run has none (print mode, or not there yet), the link of an older run
    is only marked as past: it must not pass for the present one."""
    if not runs:
        return None
    row = runs[0]
    url = str((row.get("remote") or {}).get("url") or "")
    if not SESSION.fullmatch(url):
        return {"status": "archived"}
    ended, outcome = row.get("phase") == "ended", row.get("outcome")
    # the reader's own state: a run whose process is gone says stale or unknown, never active
    status = "active" if row.get("state") in ACTIVE else "archived"
    if ended:
        failed = outcome in ("failed", "cannot", "stopped", "not_started")
        status = "failed" if failed else "closed"
    return {
        "title": f"Claude session ({row.get('kind') or 'run'}, {row.get('host_label') or row.get('host')})",
        "url": url,
        "status": status,
        "summary": f"run {row.get('run_id')}: {outcome if ended and outcome else row.get('state')}",
    }


def pr_url(task, runs):
    """The task's own link first: it is what the owner sees in the Tasks API."""
    for url in (task.get("external_url"), *(row.get("pr") for row in runs)):
        if url and PR.fullmatch(str(url)):
            return str(url)
    return None


def sync_links(
    call,
    rows,
    runs,
    pr,
    apply,
    ours=lambda task, card: True,
    turn=0,
    exclude=None,
    limit=MAX_WRITES,
):
    """`rows`: (task, card id). Writes only what differs, so a second run right after writes nothing.
    `ours`: may this card be written now? `turn`: each run starts at another card, so that no pull request waits for ever."""
    out = {"right": 0, "written": 0, "later": 0, "unread": 0, "left": 0, "problem": ""}
    if runs is None:
        out["problem"] = (
            "the agent run records could not be read: session links are not updated"
        )
    by_task, asked, spent = runs_by_task(runs), 0, 0.0
    rows = [
        (task, card)
        for task, card in rows
        if by_task.get(task["number"]) or pr_url(task, [])
    ]
    # five further each run: also with GitHub at its slowest, one run asks about more than that
    start = turn * 5 % len(rows) if rows else 0
    rows = rows[start:] + rows[:start]
    for task, card in rows:
        mine = by_task.get(task["number"], [])
        url, want = pr_url(task, mine), {}
        words = [url, *(row.get(k) for row in mine for k in ("repo", "branch", "pr"))]
        if exclude is not None and exclude.search(json.dumps(words)):
            continue  # it is about a repository whose name is one of the words that stay out
        session = session_of(mine)
        if session:
            want["preview_url"] = session
        if not url and not want:
            continue
        have = {}
        for row in call("GET", f"/issues/{card}/work-products"):
            if OURS.get(row.get("type")) == row.get("externalId"):
                have.setdefault(row["type"], row)
        if url:
            old = have.get("pull_request") or {}
            state = old.get("status") if old.get("url") == url else None
            if state not in FINAL:  # a merged one is not asked about again
                state = None
                if asked >= MAX_ASKED or spent >= MAX_SECONDS:
                    out["later"] += 1
                else:
                    asked, began = asked + 1, time.monotonic()
                    if (state := pr(url)) is None:  # what is on the card stays
                        out["unread"] += 1
                    spent += time.monotonic() - began
            if state:
                repo, number = PR.fullmatch(url).groups()
                want["pull_request"] = {
                    "title": f"{repo}#{number}",
                    "url": url,
                    "status": state,
                }
        for kind, body in want.items():
            old = have.get(kind)
            if not old and "url" not in body:
                continue  # nothing to mark as past
            if old and all(old.get(k) == v for k, v in body.items()):
                out["right"] += 1
            elif out["written"] >= min(limit, MAX_WRITES):
                out["later"] += 1
            elif not ours(task, card):
                out["left"] += 1
            else:
                if apply and old:
                    call("PATCH", f"/work-products/{old['id']}", body)
                elif apply:
                    provider = "github" if kind == "pull_request" else "claude"
                    call(
                        "POST",
                        f"/issues/{card}/work-products",
                        {
                            **body,
                            "type": kind,
                            "provider": provider,
                            "externalId": OURS[kind],
                        },
                    )
                out["written"] += 1
    return out
