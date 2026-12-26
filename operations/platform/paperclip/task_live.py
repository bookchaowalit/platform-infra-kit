"""Show on a task's card what its AI is doing now: the steps of the run, a line each, within about ten seconds.

  python3 task_live.py --wait    until there is something to show (exit code 10); reads files on this machine, no key
  python3 task_live.py --apply   write it to the cards, and go on until no run has been going for QUIET seconds
  python3 task_live.py           what would be written now

The steps come from the hub's run records (`run_records.py progress`: this machine's, and the Mac's as it last sent them).
They stand in one document of the card, "empire-progress", changed in place only when a step changed; the time of the last
sign stands in the title of the "agent" work product, at most once a minute. The tasks database is never asked.

Only a card that task_sync.py would write itself is touched: the task's own, held by nobody else. A task without a card
gets none here. No agent is assigned, woken or started. Environment for --apply: PAPERCLIP_SYNC_KEY, PAPERCLIP_PORT.
"""

import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time

import task_links
from task_sync import (
    KEY_NAME,
    STATE,
    SyncError,
    all_cards,
    free,
    number_of,
    owner_file,
    paperclip,
)

DOCUMENT, TITLE = "empire-progress", "ความคืบหน้าของ AI (สด)"
EVERY = 10  # seconds between looks at the records
QUIET = 60  # seconds without a run before the key and the tunnel are given back
SIGN = 60  # seconds between two writes of the last sign
AGAIN = 600  # seconds before a card that was not there, or was not ours, is looked for again
HOURS = 24  # runs shown, also those before the newest: they are the history of retries
WAITING = 10  # exit code: there is something to show
NO_CARD = "no card"
SEEN = STATE / "live.json"  # {task number: [what was written last, when]}


def read_runs(run=subprocess.run):
    """The runs with their steps, newest first; None when they cannot be read (or the hub is older than its steps)."""
    asked = [
        "python3",
        str(task_links.RECORDS),
        "progress",
        "--hours",
        str(HOURS),
    ]
    try:
        got = run(asked, capture_output=True, text=True, timeout=60)
        rows = json.loads(got.stdout)["runs"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    return rows if isinstance(rows, list) else None


def going(row):
    return row.get("phase") != "ended" and row.get("state") in task_links.ACTIVE


def text_of(rows):
    """The document of one task: its newest run step by step, and how the ones before it ended."""
    row = rows[0]
    turn = f"ครั้งที่ {row.get('attempt') or 1}"
    who = " · ".join(
        (
            "แก้ PR" if row.get("kind") == "fix" else turn,
            str(row.get("provider") or "AI ยังไม่เริ่ม"),
            str(row.get("host_label") or row.get("host")),
            f"เริ่ม {task_links.clock(row.get('created'))}",
        )
    )
    out = [f"**{row['headline']}**", "", who, ""]
    for line in row["lines"]:
        out.append(f"{'  ' if line.startswith(' ') else ''}- {line.strip()}")
    pr = str(row.get("pr") or "")
    if task_links.PR.fullmatch(pr):
        out.append(f"- PR: {pr}")
    if rows[1:]:
        out += ["", "รอบก่อนหน้า", ""]
        for old in rows[1:6]:
            out.append(f"- {task_links.clock(old.get('created'))} · {old['headline']}")
    return "\n".join(out) + "\n"


def by_task(runs):
    found = {}
    for row in runs or ():
        if isinstance(row, dict) and isinstance(row.get("task_number"), int):
            found.setdefault(row["task_number"], []).append(row)
    return found


def digest(rows):
    return hashlib.sha256(text_of(rows).encode()).hexdigest()[:16]


def load():
    try:
        got = json.loads(SEEN.read_text())
    except (FileNotFoundError, ValueError):
        return {}  # everything is compared with the cards again
    return got if isinstance(got, dict) else {}


def save(seen):
    part = SEEN.with_suffix(".tmp")
    with owner_file(part) as out:
        json.dump(seen, out)
    os.replace(part, SEEN)


def missing(seen, number, now):
    said, at = seen.get(str(number)) or ["", 0]
    return said == NO_CARD and now - at < AGAIN


def due(tasks, seen, now):
    """The tasks whose steps are not on their card yet."""
    return [
        n
        for n, rows in tasks.items()
        if not missing(seen, n, now)
        and (seen.get(str(n)) or [""])[0] != digest(rows)
    ]


def active(tasks, seen, now):
    """Is a run going whose card can be written?"""
    return any(going(r[0]) and not missing(seen, n, now) for n, r in tasks.items())


class Cards:
    """The card of a task number. The whole list is read once, and again when one is missing."""

    def __init__(self, call, me):
        self.call, self.me, self.ids, self.at = call, me, {}, None

    def find(self, number, now):
        if number not in self.ids and (self.at is None or now - self.at >= SIGN):
            found = {}
            for card in all_cards(self.call):
                if (n := number_of(card)) is not None:
                    found.setdefault(n, []).append(card["id"])
            self.ids = {n: c[0] for n, c in found.items() if len(c) == 1}
            self.at = now
        return self.ids.get(number)

    def ours(self, card_id, number):
        """Read right before a write: still this task's own card, and nobody else's."""
        card = self.call("GET", f"/issues/{card_id}")
        return (
            number_of(card) == number
            and bool((card.get("kvLabels") or {}).get("empire-task-uuid"))
            and free(card, self.me)
            and not (card.get("parentId") or card.get("blocks"))
        )


def write_steps(call, card_id, text):
    """Put the text into the document, unless it is there already. False when the document is somebody else's."""
    docs = call("GET", f"/issues/{card_id}/documents")
    old = None
    if any(d.get("key") == DOCUMENT for d in docs):
        old = call("GET", f"/issues/{card_id}/documents/{DOCUMENT}")
        if old.get("title") != TITLE:
            return False
        if old.get("body") == text:
            return True
    body = {
        "title": TITLE,
        "format": "markdown",
        "body": text,
        # Paperclip refuses the write when somebody changed it since it was read
        "baseRevisionId": old["latestRevisionId"] if old else None,
    }
    call("PUT", f"/issues/{card_id}/documents/{DOCUMENT}", body)
    return True


def write_sign(call, card_id, row):
    """Change the title of the card's "agent" work product in place, or make it."""
    want = task_links.agent_of([row])
    sort, name, provider = task_links.KINDS["agent"]
    old = None
    for product in call("GET", f"/issues/{card_id}/work-products"):
        if (product.get("type"), product.get("externalId")) == (sort, name):
            old = product
            break
    if old and all(old.get(k) == v for k, v in want.items()):
        return
    if old:
        call("PATCH", f"/work-products/{old['id']}", want)
        return
    made = {**want, "type": sort, "provider": provider, "externalId": name}
    call("POST", f"/issues/{card_id}/work-products", made)


def look(call, cards, tasks, seen, signs, now):
    """Write what is due; the task numbers written. `seen` and `signs` are changed in place."""
    wrote, changed = [], due(tasks, seen, now)
    for number, rows in tasks.items():
        sign = going(rows[0]) and now - signs.get(number, 0) >= SIGN
        if number not in changed and (not sign or missing(seen, number, now)):
            continue
        card_id = cards.find(number, now)
        if not card_id or not cards.ours(card_id, number):
            seen[str(number)] = [NO_CARD, now]
            continue
        if number in changed:
            if not write_steps(call, card_id, text_of(rows)):
                seen[str(number)] = [NO_CARD, now]
                continue
            seen[str(number)] = [digest(rows), now]
            wrote.append(number)
        write_sign(call, card_id, rows[0])
        signs[number] = now
    for number in [n for n in seen if int(n) not in tasks]:
        del seen[number]
    return wrote


def wait(reader=read_runs, sleep=time.sleep, clock=time.time):
    while True:
        tasks, seen, now = by_task(reader()), load(), clock()
        if due(tasks, seen, now) or active(tasks, seen, now):
            return WAITING
        sleep(EVERY)


def apply(call, me, reader=read_runs, sleep=time.sleep, clock=time.time):
    cards, seen, signs, last = Cards(call, me), load(), {}, clock()
    while True:
        now, runs = clock(), reader()
        if runs is not None:
            tasks = by_task(runs)
            for number in look(call, cards, tasks, seen, signs, now):
                print(f"#{number} written", flush=True)
            save(seen)
            if active(tasks, seen, now):
                last = now
        if now - last >= QUIET:
            return
        sleep(EVERY)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.wait:
        sys.exit(wait())
    if not args.apply:
        tasks = by_task(read_runs())
        for number in due(tasks, load(), time.time()):
            print(f"#{number}\n{text_of(tasks[number])}")
        return
    key = os.environ.get(KEY_NAME)
    if not key:
        raise SyncError(f"{KEY_NAME} is needed")
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "live.lock").open("w") as lock:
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
        apply(call, me)


if __name__ == "__main__":
    try:
        main()
    except (SyncError, ValueError) as error:
        safe = isinstance(error, SyncError)
        sys.exit("live stopped: " + (str(error) if safe else type(error).__name__))
