"""The proof behind a task card: its pull request, the Claude session of its newest agent run, whether that run is still
alive, and the way to the chat in OpenBot.

Each is kept as a Paperclip work product, one of each per card, found again by its external id and changed in place.
The runs come from the hub's run records (this machine's, and the Mac's as it last sent them) and the state of a pull
request from GitHub; what could not be read is left as it is on the card, never guessed. Nothing here starts, assigns or
closes anything.
"""

import json
import re
import subprocess
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

RECORDS = (
    Path.home() / ".local/share/bookchaowalit/hub/infra/scripts/agent/run_records.py"
)
PR = re.compile(r"https://github\.com/(bookchaowalit[\w-]*/[\w.-]+)/pull/([1-9][0-9]*)")
SESSION = re.compile(r"https://claude\.ai/code/session_[A-Za-z0-9]+")
BRANCH = re.compile(r"agents/task-t([1-9][0-9]*)")
# what the card shows: (Paperclip's type, our external id, provider)
KINDS = {
    "pull_request": ("pull_request", "empire-task-pr", "github"),
    "session": ("preview_url", "empire-task-session", "claude"),
    "agent": ("runtime_service", "empire-task-agent", "claude"),
    "openbot": ("preview_url", "empire-task-openbot", "openbot"),
}
# Paperclip opens http(s) links only, and OpenBot links lead to the chat with one bot: rooms and tasks have none
OPENBOT = re.compile(
    r"https://openbot\.run/app\?chat=[\w.:-]{1,128}&chatAgent=[\w.:-]{1,128}"
)
BANGKOK = timezone(timedelta(hours=7))
FINAL = ("merged", "closed")
OPEN_TASK = ("todo", "in_progress", "blocked")
# GitHub's review decision: (the card's review state, the words). The AI review of the merge job is not one of these.
REVIEWS = {
    "APPROVED": ("approved", "approved"),
    "CHANGES_REQUESTED": ("changes_requested", "changes requested"),
    "REVIEW_REQUIRED": ("none", "review required"),
}
RUNNING = "checks running"
OPEN = {"approved": "approved", "changes_requested": "changes_requested"}
# one record that cannot be read, or is damaged, may be the newest one: an older session must not pass for it
READ = """
import json, sys
sys.path.insert(0, sys.argv[1])
import run_records
rows = run_records.listing(30, "", False, strict=True)
names = [p.stem for p in run_records.root().glob("*.json") if run_records.RUN_ID.fullmatch(p.stem)]
if any(run_records.read(n) is None and (run_records.root() / f"{n}.json").exists() for n in names):
    sys.exit("a damaged run record")
if hasattr(run_records, "mac_runs"):
    far = run_records.mac_runs()
    steps = getattr(run_records, "st", None)
    for r in far:  # (the Mac sends what happened, not the line that says where the run is)
        p = steps.progress(r, r["state"]) if steps else None
        if p:
            r.update(progress={"last_seen": p["last_seen"]}, headline=steps.headline(r, p))
    rows["runs"] = sorted(rows["runs"] + far, key=lambda r: -float(r.get("created") or 0))
print(json.dumps(rows))
"""
MAX_WRITES = 80  # a first run fills the board over a few rounds
MAX_ASKED = 40  # pull requests asked about in one run
MAX_SECONDS = (
    90  # and the time for that: the timer's service is stopped after eight minutes
)
ACTIVE = ("queued", "starting", "working")
HOSTS = ("wsl", "mac")


def read_runs(run=subprocess.run):
    """The agent runs of 30 days on this machine and the Mac, newest first; None when they cannot be read."""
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


def checks(rollup):
    """(words, health) of the checks on the newest commit, counted the way the hub's run records count them."""
    failing, running, seen = [], 0, 0
    for row in rollup or ():
        if not isinstance(row, dict):
            continue
        seen += 1
        result = str(row.get("conclusion") or row.get("state") or "").upper()
        unfinished = (
            "status" in row and str(row.get("status") or "").upper() != "COMPLETED"
        )
        if unfinished or result in ("PENDING", "EXPECTED"):
            running += 1
        elif result not in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            name = " ".join(
                str(row.get("name") or row.get("context") or "check").split()
            )
            failing.append(name[:60])
    if failing:
        more = f" and {len(failing) - 3} more" if len(failing) > 3 else ""
        return "checks failed: " + ", ".join(sorted(failing)[:3]) + more, "unhealthy"
    if running:
        return RUNNING, "unknown"
    return ("checks passed", "healthy") if seen else ("no checks", "unknown")


def pull_request(url, run=subprocess.run):
    """What the card says of the pull request (state, checks, review, newest commit), or None when GitHub gave no answer."""
    try:
        got = run(
            [
                "gh",
                "pr",
                "view",
                url,
                "--json",
                "state,isDraft,reviewDecision,headRefOid,statusCheckRollup",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        now = json.loads(got.stdout)
        state, draft = now["state"], now["isDraft"]
        decision, head = now["reviewDecision"], str(now["headRefOid"])
        ci, health = checks(now["statusCheckRollup"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    review, words = REVIEWS.get(decision, ("none", "no review on GitHub"))
    if state == "OPEN":
        status = "draft" if draft else OPEN.get(review, "ready_for_review")
    else:
        status = {"MERGED": "merged", "CLOSED": "closed"}.get(state)
    if not status:
        return None
    return {
        "status": status,
        "reviewState": review,
        "healthStatus": health,
        "words": f"{ci} · {words} · commit {head[:7]}",
    }


def runs_by_task(runs):
    """The runs of each task number, newest first: a fix run is found by the branch of the task."""
    found = {}
    for row in runs or ():
        if not isinstance(row, dict) or row.get("host") not in HOSTS:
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


def clock(seconds):
    """The time in Bangkok, as the owner reads it."""
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool):
        return "?"
    return (
        datetime.fromtimestamp(seconds, UTC).astimezone(BANGKOK).strftime("%d %b %H:%M")
    )


def placed(row):
    """Does the record say where the run worked? "" is a job without a repository (a document); without the words, or with
    null, nobody knows whether it may be shown."""
    return isinstance(row.get("repo"), str) and isinstance(row.get("branch"), str)


def agent_of(runs):
    """Is the AI of the newest run still at work, and when was it last seen? The time stands in the title: a card can be
    as old as the last sync, so "working" alone would say too much."""
    if not runs:
        return None
    row = runs[0]
    where = row.get("host_label") or row.get("host")
    if row.get("phase") == "ended":
        failed = row.get("outcome") in ("failed", "cannot", "stopped", "not_started")
        return {
            "title": f"AI finished: {row.get('outcome') or 'no outcome'} · {clock(row.get('ended'))} · {where}",
            # not "closed": the board shows that as a red "Stopped", also after good work
            "status": "failed" if failed else "archived",
            "healthStatus": "unknown",
        }
    state = row.get("state")
    steps = row.get("progress") if isinstance(row.get("progress"), dict) else {}
    # (last_seen is also the job around the AI: a quiet one shows when the AI itself did something)
    quiet = row.get("last_activity") if state == "stale" else None
    seen = clock(
        quiet
        or steps.get("last_seen")
        or row.get("last_activity")
        or row.get("created")
    )
    # (the live reader has the line beside the steps, the list has it in them)
    now = steps.get("now") or (row.get("headline") if steps else None)
    # (the words that stay out are looked for in where the runs worked: without that no step is named)
    now = f" · {now}" if now and all(placed(r) for r in runs) else ""
    words, health = {
        "stale": ("AI is quiet", "unhealthy"),
        **{s: (f"AI {s}", "healthy") for s in ACTIVE},
    }.get(state, ("AI: not known if it still works", "unknown"))
    return {
        "title": f"{words}{now} · last sign {seen} · {where}",
        "status": "active" if state in (*ACTIVE, "stale") else "archived",
        "healthStatus": health,
    }


def openbot_of(task, runs, url):
    """The chat where the owner asks about the work, on the cards of work that is given to agents."""
    given = (
        "agent:claude" in (task.get("tags") or []) and task.get("status") in OPEN_TASK
    )
    if not url or not (runs or given):
        return None
    # (it must not promise the task itself: the link opens the chat)
    title = "เปิดแชตใน OpenBot (ไม่ได้เปิดตรงไปที่งานนี้)"
    return {"title": title, "url": url, "status": "active"}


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
    openbot=None,
    agent_turn=None,
    states=None,
):
    """`rows`: (task, card id). Writes only what differs, so a second run right after writes nothing.
    `agent_turn`: a lock for the "agent" product of a task, which says whether task_live.py is writing it.
    `states`: gets, by task number, the state of its pull request; "unread" when GitHub gave no answer, "later" when not asked.
    `ours`: may this card be written now? `turn`: each run starts at another card, so that no pull request waits for ever."""
    out = {"right": 0, "written": 0, "later": 0, "unread": 0, "left": 0, "problem": ""}
    if runs is None:
        out["problem"] = (
            "the agent run records could not be read: session links are not updated"
        )
    if openbot and not OPENBOT.fullmatch(openbot):
        openbot = None
        out["problem"] = (
            out["problem"] or "PAPERCLIP_SYNC_OPENBOT_URL is no OpenBot chat link"
        )
    by_task, asked, spent = runs_by_task(runs), 0, 0.0
    states = {} if states is None else states
    rows = [
        (task, card)
        for task, card in rows
        if by_task.get(task["number"])
        or pr_url(task, [])
        or openbot_of(task, [], openbot)
    ]
    # five further each run: also with GitHub at its slowest, one run asks about more than that
    start = turn * 5 % len(rows) if rows else 0
    rows = rows[start:] + rows[:start]
    for task, card in rows:
        mine = by_task.get(task["number"], [])
        url, want = pr_url(task, mine), {}
        if stays_out(task, mine, exclude):
            continue  # it is about a repository whose name is one of the words that stay out
        for kind, body in (
            ("session", session_of(mine)),
            ("agent", agent_of(mine)),
            ("openbot", openbot_of(task, mine, openbot)),
        ):
            if body:
                want[kind] = body
        if not url and not want:
            continue
        have = {}
        for row in call("GET", f"/issues/{card}/work-products"):
            for kind, (sort, name, _) in KINDS.items():
                if (row.get("type"), row.get("externalId")) == (sort, name):
                    have.setdefault(kind, row)
        if url:
            old = have.get("pull_request") or {}
            now, title = None, str(old.get("title"))
            done = old.get("url") == url and old.get("status") in FINAL
            # a merged one is not asked about again, once its card has the end of its checks
            if done and " · commit " in title and RUNNING not in title:
                now = {"status": old["status"]}
                states[task["number"]] = old["status"]
            else:
                if asked >= MAX_ASKED or spent >= MAX_SECONDS:
                    out["later"] += 1
                    known = old.get("status") if old.get("url") == url else None
                    states[task["number"]] = known or "later"
                else:
                    asked, began = asked + 1, time.monotonic()
                    if (now := pr(url)) is None:  # what is on the card stays
                        out["unread"] += 1
                    states[task["number"]] = now["status"] if now else "unread"
                    spent += time.monotonic() - began
            if now:
                repo, number = PR.fullmatch(url).groups()
                want["pull_request"] = {"url": url, **now}
                # in the title, which is ours: the summary may hold somebody's own note
                if words := want["pull_request"].pop("words", None):
                    want["pull_request"]["title"] = f"{repo}#{number} · {words}"
        began = float(mine[0].get("created") or 0) if mine else 0
        for kind, body in want.items():
            old = have.get(kind)
            if not old and kind == "session" and "url" not in body:
                continue  # nothing to mark as past
            if old and all(old.get(k) == v for k, v in body.items()):
                out["right"] += 1
                if kind == "agent" and agent_turn and apply and began:
                    with agent_turn(task["number"], card, began) as title:
                        if not title.live and not title.known:
                            # which run it shows is kept too: an older one must not take its place
                            old = product(call, card, kind) or {}
                            title.wrote = all(old.get(k) == v for k, v in body.items())
            elif out["written"] >= min(limit, MAX_WRITES):
                out["later"] += 1
            elif not ours(task, card):
                out["left"] += 1
            elif kind == "agent" and agent_turn:
                with agent_turn(task["number"], card, began) as title:
                    # read again: the live service may have made it since, or somebody taken the card
                    old = None if title.live else product(call, card, kind)
                    mine = not title.live and ours(task, card) and title.may()
                    if mine and apply:
                        write_product(call, card, kind, body, old)
                        title.wrote = True
                out["written" if mine else "right" if title.live else "left"] += 1
            else:
                if apply:
                    write_product(call, card, kind, body, old)
                out["written"] += 1
    return out


def stays_out(task, runs, exclude):
    """Is the task about a repository whose name has one of the words of `exclude`?"""
    if exclude is None:
        return False
    names = [row.get(k) for row in runs for k in ("repo", "branch", "pr")]
    names.insert(0, pr_url(task, runs))
    # also as one text, empty places too: a pattern that was written for that goes on working
    whole = json.dumps(names)
    return named(exclude, [task.get("external_url"), *names]) or bool(
        exclude.search(whole)
    )


def named(exclude, values):
    """Does one of the values, each as it is (^ and $ mean its own ends), or all of them together, match what stays out?"""
    values = [str(v) for v in values if v is not None]
    together = json.dumps(values, ensure_ascii=False)
    return any(exclude.search(v) for v in (*values, together))


def product(call, card, kind):
    sort, name, _ = KINDS[kind]
    for row in call("GET", f"/issues/{card}/work-products"):
        if (row.get("type"), row.get("externalId")) == (sort, name):
            return row
    return None


def write_product(call, card, kind, body, old):
    if old:
        call("PATCH", f"/work-products/{old['id']}", body)
        return
    sort, name, provider = KINDS[kind]
    made = {**body, "type": sort, "provider": provider, "externalId": name}
    call("POST", f"/issues/{card}/work-products", made)
