"""Show on a task's card what its AI is doing now: the steps of the run, a line each, within about ten seconds.

  python3 task_live.py --wait    until there is something to show (exit code 10); reads files on this machine, no key
  python3 task_live.py --apply   write it to the cards, and go on until no run has been going for QUIET seconds
  python3 task_live.py           what would be written now

The steps come from the hub's run records (`run_records.py progress`: this machine's, and the Mac's as it last sent them).
They are the second part of the card's one document, "empire-progress" (the first, the facts of the task, is
task_facts.py's), changed in place only when a step changed; the time of the last
sign stands in the title of the "agent" work product, at most once a minute. The tasks database is never asked.

Only a card that the last task_sync.py --apply found safe is touched (its list, live-cards.json, at most two hours old): the
task's own, not private, held by nobody else. A run whose repository, branch or pull request has one of the words of
PAPERCLIP_SYNC_EXCLUDE is not shown, and nothing is without that pattern. A task without a card gets none here. No agent is
assigned, woken or started. Environment for --apply: also PAPERCLIP_SYNC_KEY, PAPERCLIP_PORT.
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time

import task_facts
import task_links
from task_facts import DOCUMENT, TITLE
from task_projection import IMPORT_MARKER
from task_sync import (
    CARDS,
    KEY_NAME,
    LIVE,
    NO_CARD,
    STATE,
    SyncError,
    card_lock,
    free,
    in_sight,
    know_settings,
    let_go,
    may_title,
    maybe_written,
    number_of,
    owner_file,
    paperclip,
    same_settings,
    version_of,
    words_mark,
    titled,
)

EVERY = 10  # seconds between looks at the records
QUIET = 60  # seconds without a run before the key and the tunnel are given back
SIGN = 60  # seconds between two writes of the last sign
AGAIN = 600  # seconds before a card that could not be written is tried again
CARDS_AGE = 7200  # the sync comes every hour, and at once when a run begins
HOURS = 24  # runs shown, also those before the newest: they are the history of retries
WAITING = 10  # exit code: there is something to show
RELOAD = 11  # exit code: nothing yet; the settings are read again
SETTINGS = 300  # seconds one wait goes on with the settings it began with
SEEN = LIVE


def read_runs(run=subprocess.run):
    """The runs with their steps, newest first; None when they cannot be read, when a newer one may be missing (the Mac's
    report is damaged), or when the hub is older than its steps."""
    asked = [
        "python3",
        str(task_links.RECORDS),
        "progress",
        "--hours",
        str(HOURS),
    ]
    try:
        got = run(asked, capture_output=True, text=True, timeout=60)
        said = json.loads(got.stdout)
        if said["whole"] is not True:
            return None
        places = {}  # where all its runs worked, from the same reading: the sync looks for the words that stay out there too
        for place in said["places"]:
            places.setdefault(place["task_number"], []).append(place)
        rows = [{**r, "places": places[r["task_number"]]} for r in said["runs"]]
        known = {place["run_id"] for place in said["places"]}
        if not all(r["run_id"] in known for r in rows):
            return None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    return rows


def everywhere(rows):
    """All runs of a task, also the ones that are not shown, each once and in the order the sync has them."""
    return rows[0].get("places") or rows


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
        if line.startswith("💬"):
            continue  # what the agent does this very moment: a new revision each time would bury the steps
        out.append(f"{'  ' if line.startswith(' ') else ''}- {line.strip()}")
    pr = str(row.get("pr") or "")
    if task_links.PR.fullmatch(pr):
        out.append(f"- PR: {pr}")
    if rows[1:]:
        out += ["", "รอบก่อนหน้า", ""]
        for old in rows[1:6]:
            out.append(f"- {task_links.clock(old.get('created'))} · {old['headline']}")
    return "\n".join(out) + "\n"


def exclude():
    pattern = os.environ.get("PAPERCLIP_SYNC_EXCLUDE")
    return re.compile(pattern, re.IGNORECASE) if pattern else None


def by_task(runs):
    """The runs of each task that may be shown, newest first. One word that must stay out hides the whole task. A pattern for
    the whole list is looked for in cards_of, which knows the task's own link too."""
    found = {}
    if (stay_out := exclude()) is None:
        return {}
    for row in runs or ():
        if isinstance(row, dict) and isinstance(row.get("task_number"), int):
            number = row["task_number"]
            found.setdefault(number, []).append(row)
    return {
        n: rows
        for n, rows in found.items()
        if all(task_links.placed(row) for row in (*rows, *everywhere(rows)))
        and not any(
            stay_out.search(str(row[k]))
            for row in everywhere(rows)
            for k in ("repo", "branch", "pr")
            if row.get(k) is not None
        )
    }


def digest(rows, card_id):
    """What was written, and where: a new card for the same task has none of it yet. With the state: a run that went silent
    may have the same text, but it has another title."""
    what = f"{card_id}\n{rows[0].get('state')}\n{text_of(rows)}"
    return hashlib.sha256(what.encode()).hexdigest()[:16]


def load():
    try:
        got = json.loads(SEEN.read_text())
    except (FileNotFoundError, ValueError):
        return {}  # everything is compared with the cards again
    if not isinstance(got, dict):
        return {}
    return {n: v for n, v in got.items() if isinstance(v, list) and len(v) == 4}


def save(seen):
    part = SEEN.with_suffix(".tmp")
    with owner_file(part) as out:
        json.dump(seen, out)
    os.replace(part, SEEN)


def missing(seen, number, now, cards, rows):
    """Could this very card not be written a moment ago, or does it show a newer run than these (the Mac's report is not
    there for now)? Another card for the same task is tried at once."""
    here = (cards.get(number) or [""])[0]
    if here and not may_title(here, began(rows)):
        return True  # (the sync wrote of a newer one)
    said, at, card, created = seen.get(str(number)) or ["", 0, "", 0]
    if card != here:
        return False
    return said == NO_CARD and now - at < AGAIN or began(rows) < created


def began(rows):
    return float(rows[0].get("created") or 0)


def due(tasks, seen, now, cards):
    """The tasks whose steps are not on their card yet."""
    return [
        n
        for n, rows in tasks.items()
        if not missing(seen, n, now, cards, rows)
        and (seen.get(str(n)) or [""])[0] != digest(rows, (cards.get(n) or [""])[0])
    ]


def titles_due(tasks, seen, now, cards):
    """The tasks whose steps are on their card, but whose title gets the last sign of the run each minute."""
    steps = due(tasks, seen, now, cards)
    return [
        n
        for n, rows in tasks.items()
        if n not in steps and going(rows[0]) and not missing(seen, n, now, cards, rows)
    ]


def active(tasks, seen, now, cards):
    """Is a run going whose card can be written?"""
    return any(
        n in cards and going(r[0]) and not missing(seen, n, now, cards, r)
        for n, r in tasks.items()
    )


def cards_of(now, tasks):
    """{task number: (card id, task id, version)} as the last sync left them: it knows the tasks, so it says which cards are safe.
    Of these `tasks` only, and not where a run that began since has, with the task's own link, a word that stays out."""
    try:
        got = json.loads(CARDS.read_text())
        if not 0 <= now - got["at"] < CARDS_AGE or got["words"] != words_mark():
            return {}
        return {
            int(n): (card, uuid, int(version))
            for n, (card, uuid, version, url) in got["cards"].items()
            if (rows := tasks.get(int(n)))
            and not task_links.stays_out(
                {"external_url": url}, everywhere(rows), exclude()
            )
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def ours(call, me, card_id, uuid, version, number):
    """Read right before a write: still this very task's card, nobody else's, and neither private nor hidden by now."""
    card = call("GET", f"/issues/{card_id}")
    known = (card.get("kvLabels") or {}).get("empire-task-uuid")
    if known is None:
        # an imported card, before its first change: its text says whose it is
        marker = IMPORT_MARKER.search(card.get("description") or "")
        known = uuid if marker and int(marker[1]) == number else None
    return (
        number_of(card) == number
        and known == uuid
        and version_of(card) <= version
        and free(card, me)
        and in_sight(card)
        and not (card.get("parentId") or card.get("blocks"))
    )


def write_steps(call, card_id, text, allowed, sending=lambda: True):
    """Put the text into the document, unless it is there already. False when the document or the card is somebody else's.
    `sending` is called right before the write, which is left out when it says no."""
    try:  # (the list would bring the text of every document of the card)
        old = call("GET", f"/issues/{card_id}/documents/{DOCUMENT}")
    except SyncError as error:
        if "answered 404 " not in str(error):
            raise
        old = None  # not made yet; `allowed` finds out whether the card is there
    if old:
        if not task_facts.readable(old):
            return False
        if task_facts.split(old)[1] == text.strip():
            return True
    if not allowed():
        return False
    body = {
        "title": TITLE,
        "format": "markdown",
        "body": task_facts.join(task_facts.split(old)[0], text),
        # Paperclip refuses the write when somebody changed it since it was read
        "baseRevisionId": old["latestRevisionId"] if old else None,
    }
    if not sending():
        return False
    call("PUT", f"/issues/{card_id}/documents/{DOCUMENT}", body)
    return True


def write_sign(call, card_id, row, allowed, now=0):
    """Change the title of the card's "agent" work product in place, or make it. False when the card is not ours now. Nothing
    is left to do when the sync wrote of a newer run since these were read."""
    if not may_title(card_id, began([row])):
        return True
    want, old = task_links.agent_of([row]), task_links.product(call, card_id, "agent")
    if old and all(old.get(k) == v for k, v in want.items()):
        titled(card_id, began([row]), now)
        return True
    if not allowed():
        return False
    try:
        task_links.write_product(call, card_id, "agent", want, old)
    except SyncError as error:
        if maybe_written(error):
            titled(card_id, began([row]), now)
        raise
    titled(card_id, began([row]), now)
    return True


def look(call, me, cards, tasks, seen, signs, now, clock=time.time):
    """Write what is due; the task numbers written. `seen` and `signs` are changed in place."""
    wrote, changed = [], due(tasks, seen, now, cards)
    for number, rows in tasks.items():
        # the title: at once when it says something new, else once a minute for the last sign
        what = [rows[0].get(k) for k in ("run_id", "state", "headline")]
        what.append((cards.get(number) or [""])[0])
        at, before = signs.get(number) or (0, None)
        sign = now - at >= SIGN or what != before or not going(rows[0])
        if number not in changed and not (going(rows[0]) and sign):
            continue
        if number not in cards or missing(seen, number, now, cards, rows):
            continue  # (asked again at each look: the sync names a new card within a minute or two)
        card_id, uuid, _ = cards[number]
        said = [digest(rows, card_id), now, card_id, began(rows)]
        _, _, shown, newest = seen.get(str(number)) or ["", 0, "", 0]
        failed = [NO_CARD, now, card_id, newest if shown == card_id else 0]
        prior = seen.get(str(number))

        def allowed(card_id=card_id, uuid=uuid, number=number, rows=rows):
            """Asked right before each write: the sync may have taken the task off its list meanwhile."""
            listed = cards_of(clock(), {number: rows}).get(number)
            return bool(listed) and (
                listed[:2] == (card_id, uuid)
                and ours(call, me, *listed, number)
                and same_settings()
            )

        def shows(card_id=card_id, number=number, rows=rows):
            """The document is about this run from here on: kept before the write too, whose answer may be lost."""
            seen[str(number)] = ["", 0, card_id, began(rows)]
            save(seen)

        def take_back(number=number, prior=prior):
            """The document shows what it did before."""
            seen.pop(str(number), None)
            seen.update({str(number): prior} if prior else {})
            save(seen)

        def sending(shows=shows, take_back=take_back):
            shows()
            if same_settings():  # (they may have changed while that was kept)
                return True
            take_back()
            return False

        try:
            # the sync takes nothing off its list, and writes no title, from the last look at the card to the write
            with card_lock():
                if not may_title(card_id, began(rows)):
                    continue  # the sync wrote of a newer run meanwhile: the steps stay with the title
                done = number not in changed or write_steps(
                    call, card_id, text_of(rows), allowed, sending
                )
                if done and number in changed:
                    # the document shows this run now, whatever becomes of the title
                    failed[3] = began(rows)
                    shows()
                if done and sign:
                    done = write_sign(call, card_id, rows[0], allowed, now)
                if done:
                    seen[str(number)] = said
                    save(seen)  # before the lock goes: the sync leaves it alone now
        except SyncError as error:
            if not task_facts.THIS_CARD.search(str(error)):
                # the key, or Paperclip itself; a document that it did not take shows what it did before
                if failed[3] != began(rows) and not maybe_written(error):
                    take_back()
                raise
            done = (
                False  # this card only: locked, gone, too big, or changed by somebody
            )
        if not done and not same_settings():
            break  # (the card is not at fault: it is tried with the new settings)
        seen[str(number)] = said if done else failed
        if done and number in changed:
            wrote.append(number)
        if done and sign:
            signs[number] = (now, what)
    freed = []
    if release(seen, tasks, now, freed):
        save(seen)
        for card in freed:
            let_go(card)
    return wrote


def release(seen, tasks, now, freed):
    """A task that is shown no more: the sync writes its title again, and only when its newest run began stays known (the Mac's
    report may be away for a moment). True when something changed; `freed` gets the cards to let_go(), once that is saved."""
    changed = False
    for number in [n for n in seen if int(n) not in tasks]:
        _, at, card, created = seen[number]
        if now - created > 2 * HOURS * 3600:
            del seen[number]
        elif at:
            seen[number] = ["", 0, card, created]
            freed.append(card)
        else:
            continue
        changed = True
    return changed


@contextlib.contextmanager
def writing():
    """False when another one keeps the state file now."""
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "live.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def wait(reader=read_runs, sleep=time.sleep, clock=time.time):
    end = clock() + SETTINGS
    while (now := clock()) < end:
        before = load()
        seen = {**before}  # (release() puts other lists in it, it changes none)
        runs = reader()
        tasks = by_task(runs)
        cards = cards_of(now, tasks)
        freed = []
        if runs is not None and release(seen, tasks, now, freed):
            with writing() as alone:
                # (else the one that writes does it; what it wrote after these runs were read is looked at the next time)
                if alone and load() == before:
                    save(seen)
                    for card in freed:
                        let_go(card)
        tasks = {n: rows for n, rows in tasks.items() if n in cards}
        if due(tasks, seen, now, cards) or active(tasks, seen, now, cards):
            return WAITING
        sleep(EVERY)
        if not same_settings():
            break
    return RELOAD


def apply(call, me, reader=read_runs, sleep=time.sleep, clock=time.time):
    seen, signs, last = load(), {}, clock()
    while True:
        now, runs = clock(), reader()
        if not same_settings():
            return
        if runs is not None:
            tasks = by_task(runs)
            cards = cards_of(now, tasks)
            for number in look(call, me, cards, tasks, seen, signs, now, clock):
                print(f"#{number} written", flush=True)
            save(seen)
            if active(tasks, seen, now, cards):
                last = now
        if now - last >= QUIET:
            return
        sleep(EVERY)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    know_settings()
    if args.wait:
        sys.exit(wait())
    if not args.apply:
        now = time.time()
        tasks = by_task(read_runs())
        cards = cards_of(now, tasks)
        tasks = {n: r for n, r in tasks.items() if n in cards}
        for number in due(tasks, load(), now, cards):
            print(f"#{number}\n{text_of(tasks[number])}")
        for number in titles_due(tasks, load(), now, cards):
            title = task_links.agent_of(tasks[number][:1])["title"]
            print(f"#{number} (the title only, unless it says so already): {title}")
        return
    key = os.environ.get(KEY_NAME)
    if not key:
        raise SyncError(f"{KEY_NAME} is needed")
    with writing() as alone:
        if not alone:
            # (no quiet end: task_sync.sh waits before it opens a tunnel again)
            raise SyncError("another run is going")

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
