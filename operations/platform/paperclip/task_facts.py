"""What a card says of its task: what it waits for and what waits for it, why it is stuck, its pull request, its newest run,
and where to ask who does the work.

It is the first part of the card's one document, "empire-progress"; the second part is the steps of a running AI
(task_live.py). Each writer keeps the part of the other. Read only: what is typed there is written over. Nothing here
comments, assigns or changes a status, so no agent of Paperclip wakes.

"None" and "could not be read" are different words everywhere. The title of another task is shown only when that task has a
card of its own that may be shown; else its number only.
"""

import re
from datetime import datetime

import task_links

# the title is from before the facts were there, and stays: an older task_live.py writes to a document with this title only
DOCUMENT, TITLE = "empire-progress", "ความคืบหน้าของ AI (สด)"
FACTS_HEAD = "## ข้อมูลงาน (อ่านอย่างเดียว)"
LIVE_HEAD = "## ความคืบหน้าของ AI (สด)"
STAMP = "เขียนลงการ์ดเมื่อ "  # this line alone is no reason to write again
SHOWN = 12  # tasks named in one line
AT_ONCE = 50  # documents asked for in one request
MAX_WRITES = 60  # cards tried in one run; the rest in the next ones
# Paperclip's answer is about this one card: locked, gone, changed by somebody, or not to its liking
THIS_CARD = re.compile(r"answered 4(00|04|09|13|22|23) ")
STATUS = {
    "todo": "รอทำ",
    "in_progress": "กำลังทำ",
    "blocked": "ติดอยู่",
    "done": "เสร็จแล้ว",
    "cancelled": "ยกเลิกแล้ว",
}
PR_STATES = {
    "draft": "ยังเป็นร่าง",
    "ready_for_review": "เปิดอยู่",
    "approved": "เปิดอยู่ มีคนอนุมัติแล้ว",
    "changes_requested": "เปิดอยู่ ถูกขอให้แก้",
    "merged": "รวมแล้ว",
    "closed": "ปิดโดยไม่รวม",
    "later": "ยังไม่ได้ถามสถานะในรอบนี้",
}
UNREAD = "อ่านไม่ได้ (ไม่ได้แปลว่าไม่มี)"
KIND = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
# the line that `สั่ง: ติด` on a card leaves in the task's notes (task_commands.stamped)
SAID = re.compile(r"\[owner ([\d-]+ [\d:]+) paperclip:\S+\] blocked: (.*\S.*)")


def kind_of(tags):
    """The kind of work as the tags say it, "none" when they do not. Never guessed from the title."""
    kinds = sorted(t[5:].lower() for t in tags if t.startswith("work:"))
    for kind in kinds:
        if KIND.fullmatch(kind):
            return kind
    return "code" if any(t.startswith("repo:") and t[5:] for t in tags) else "none"


def plain(text, most=120):
    """One line of somebody's text, with nothing in it that is a link or a heading."""
    line = " ".join(str(text).split())
    line = line[: most - 1] + "…" if len(line) > most else line
    return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", line)


def readable(document):
    """Is it ours, and all there? Without its text or its revision nothing is written: the other half would be lost."""
    return (
        isinstance(document, dict)
        and document.get("title") == TITLE
        and isinstance(document.get("body"), str)
        and bool(document.get("latestRevisionId"))
    )


def split(document):
    """(the facts, the steps of the AI) of the document as it is on the card. Without a heading it is the steps only."""
    body = str((document or {}).get("body") or "").strip()
    if not body.startswith(FACTS_HEAD):
        return "", body
    facts, _, steps = body.removeprefix(FACTS_HEAD).partition(f"\n{LIVE_HEAD}\n")
    return facts.strip(), steps.strip()


def join(facts, steps):
    if not facts.strip():
        return steps.strip() + "\n"
    parts = [f"{FACTS_HEAD}\n\n{facts.strip()}"]
    if steps.strip():
        parts.append(f"{LIVE_HEAD}\n\n{steps.strip()}")
    return "\n\n".join(parts) + "\n"


def same(one, other):
    """Do they say the same, whenever they were written?"""

    def bare(text):
        return [x for x in text.splitlines() if not x.startswith(STAMP)]

    return bare(one) == bare(other)


def names(numbers, shown):
    out = []
    for n in sorted(numbers)[:SHOWN]:
        if task := shown.get(n):
            state = STATUS.get(task["status"], "ไม่ทราบสถานะ")
            out.append(f"#{n} {plain(task['title'])} ({state})")
        else:
            out.append(f"#{n} (ไม่แสดงชื่อบนบอร์ดนี้)")
    more = len(numbers) - SHOWN
    return " · ".join(out) + (f" · และอีก {more} งาน" if more > 0 else "")


def blocker(task, waits, exclude):
    """Why it does not go on, in words. An agent's own notes are not copied: only the owner's reason, which was written on a
    card in the first place."""
    if task["status"] == "blocked":
        # (when any other dated note came after it, it may be about an older stop)
        dated = [
            line
            for x in str(task.get("notes") or "").splitlines()
            if (line := x.strip()).startswith("[")
        ]
        if dated and (said := SAID.fullmatch(dated[-1])):
            at, reason = said.groups()
            if exclude is not None and not exclude.search(reason):
                return f"เหตุผลล่าสุดที่เจ้าของบันทึก: {plain(reason, 200)} ({at})"
        if "agent:gate" in task["tags"]:
            return "รอเจ้าของตัดสินใจ (งานนี้เป็นด่านอนุมัติ)"
        if waits:
            return "รองานที่อยู่ในบรรทัด “รองาน”"
        return f"งานถูกตั้งว่าติดอยู่ แต่ไม่มีเหตุผลที่แสดงบนบอร์ดได้ ดูโน้ตของงาน #{task['number']} ในระบบงานกลาง"
    if waits:
        return "ยังไปต่อไม่ได้จนกว่างานในบรรทัด “รองาน” จะเสร็จ"
    return "ไม่มีที่บันทึกไว้" if waits is None else "ไม่มี"


def pull_requests(task, runs, state):
    first = task_links.pr_url(task, runs)
    if not first:
        if re.search(r"/pull/\d+", str(task.get("external_url") or "")):
            return "มีลิงก์ PR แต่ไม่ใช่ repo ที่บอร์ดนี้แสดง"
        return "ยังไม่มี PR"
    urls = [first, *(str(r.get("pr")) for r in runs if r.get("pr"))]
    out = []
    for url in dict.fromkeys(urls):
        if got := task_links.PR.fullmatch(url):
            words = PR_STATES.get(state, "อ่านสถานะจาก GitHub ไม่ได้")
            out.append(
                f"[{got[1]}#{got[2]}]({url})" + (f" {words}" if url == first else "")
            )
    return " · ".join(out)


def newest_run(runs):
    if not runs:
        return "ยังไม่มีใน 30 วันที่ผ่านมา"
    began = f"เริ่ม {task_links.clock(runs[0].get('created'))}"
    url = (task_links.session_of(runs) or {}).get("url")
    return f"[เปิดดู]({url}) {began}" if url else f"{began} (รอบนี้ไม่มีลิงก์ให้เปิด)"


def changed_at(task):
    try:
        at = datetime.fromisoformat(str(task.get("updated_at"))).timestamp()
    except ValueError:
        return "ไม่ทราบเวลา"
    return task_links.clock(at)


def text_of(
    task, waits, cut, waiting, whole, shown, runs, state, openbot, exclude, now
):
    """`waits`: the unfinished tasks it waits for, None when not known; `cut`: there are more than the answer had.
    `waiting`: the tasks on the board that wait for it; `whole`: were those of all cards read?"""
    number = task["number"]
    if waits is None:
        before = "อ่านได้ไม่ครบ มีมากเกินกว่าที่ระบบส่งให้" if cut else UNREAD
    else:
        before = names(waits, shown) if waits else "ไม่รองานอื่น"
    after = names(waiting, shown) if waiting else ("ไม่มีบนบอร์ดนี้" if whole else UNREAD)
    if waiting and not whole:
        after += " · อาจมีมากกว่านี้ อ่านได้ไม่ครบ"
    kind = kind_of(task["tags"])
    lines = [
        f"งานกลาง: #{number} · {STATUS.get(task['status'], 'ไม่ทราบสถานะ')} · ประเภท {'ไม่ระบุ' if kind == 'none' else kind}",
        f"รองาน: {before}",
        f"งานที่รองานนี้: {after}",
        f"ติดเพราะ: {blocker(task, waits, exclude)}",
        f"PR: {pull_requests(task, runs, state)}",
        f"รอบทำงานล่าสุดของ AI: {newest_run(runs)}",
    ]
    if openbot and task_links.OPENBOT.fullmatch(openbot):
        lines.append(
            f"ใครทำงานนี้: [เปิดแชตใน OpenBot]({openbot}) ลิงก์นี้ไม่ได้เปิดตรงไปที่งาน ให้ถามด้วยเลข #{number}"
        )
    lines.append(f"งานแก้ล่าสุด: {changed_at(task)}")
    return "\n".join(
        [*(f"- {line}" for line in lines), "", STAMP + task_links.clock(now)]
    )


def documents(call, company, cards):
    """{card id: its document or None}. A card that is not in the answer may not be read: it is left alone."""
    path = f"/companies/{company}/issue-documents?key={DOCUMENT}&issueIds="
    found, groups = (
        {},
        [cards[start : start + AT_ONCE] for start in range(0, len(cards), AT_ONCE)],
    )
    while groups:
        group = groups.pop(0)
        try:
            rows = call("GET", path + ",".join(group))["items"]
        except RuntimeError as why:
            if "answered 413 " not in str(why):
                raise
            # too much text for one answer: in halves, down to the one card that is left alone
            half = len(group) // 2
            groups += [group[:half], group[half:]] if half else []
            continue
        for row in rows:
            found[row["issueId"]] = row["document"]
    return found


def write(call, company, rows, apply, ours, lock, error, turn=0, limit=MAX_WRITES):
    """`rows`: (task, card id, text). Writes only what says something else than the card. A finished task gets no new document.
    `lock`: against task_live.py; it says whether the settings still hold. `error`: the caller's own error class.
    `turn`: each run starts at another card, so that none waits for ever."""
    out = {"right": 0, "written": 0, "later": 0, "left": 0, "problem": ""}
    start = turn * 5 % len(rows) if rows else 0
    rows, tried = rows[start:] + rows[:start], 0
    try:
        # this list only says which cards to look at: its texts may be missing or cut
        have = documents(call, company, [card for _, card, _ in rows])
        for task, card, text in rows:
            old = have.get(card)
            if not old and task["status"] not in task_links.OPEN_TASK:
                continue
            if card not in have or old and old.get("title") != TITLE:
                out["left"] += 1
            elif old and same(split(old)[0], text):
                out["right"] += 1
            elif tried >= limit:
                out["later"] += 1
            elif not apply:
                tried += 1
                out["written"] += 1
            else:
                tried += 1
                with lock() as may:
                    if not may:
                        break  # the words that stay out changed: the next run has them
                    out[put(call, task, card, text, ours, error)] += 1
    except error as why:
        out["problem"] = f"the facts on the cards: {why}"
    except (AttributeError, KeyError, TypeError, ValueError) as why:
        # (never its text: that may be what stands on a card)
        name = type(why).__name__
        out["problem"] = (
            f"the facts on the cards: an answer of an unknown shape ({name})"
        )
    return out


def put(call, task, card, text, ours, error):
    """Under the lock: the document read by itself, whole, so that the steps task_live.py wrote stay. What became of it."""
    path = f"/issues/{card}/documents/{DOCUMENT}"
    try:
        try:
            old = call("GET", path)
        except error as why:
            if "answered 404 " not in str(why):
                raise
            old = None  # not made yet; `ours` finds out whether the card is there
        if old is not None and not readable(old):
            return "left"
        facts, steps = split(old)
        if old and same(facts, text):
            return "right"
        if not ours(task, card):
            return "left"
        body = {
            "title": TITLE,
            "format": "markdown",
            "body": join(text, steps),
            # Paperclip refuses the write when somebody changed it since it was read
            "baseRevisionId": old["latestRevisionId"] if old else None,
        }
        call("PUT", path, body)
    except error as why:
        if THIS_CARD.search(str(why)):
            return "left"
        raise
    return "written"
