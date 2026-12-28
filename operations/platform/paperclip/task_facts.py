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

DOCUMENT, TITLE = "empire-progress", "ข้อมูลงาน (อ่านอย่างเดียว)"
TITLES = (TITLE, "ความคืบหน้าของ AI (สด)")  # the second: from before the facts were there
LIVE_HEAD = "## ความคืบหน้าของ AI (สด)"
STAMP = "เขียนลงการ์ดเมื่อ "  # this line alone is no reason to write again
SHOWN = 12  # tasks named in one line
AT_ONCE = 50  # documents asked for in one request
MAX_WRITES = 60  # in one run; the rest in the next ones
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
# the line that a command on a card leaves in the task's notes (task_commands.stamped)
SAID = re.compile(r"\[owner ([\d-]+ [\d:]+) paperclip:\S+\] (blocked: |status -> )(.*)")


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


def split(document):
    """(the facts, the steps of the AI) of the document as it is on the card."""
    body = str((document or {}).get("body") or "")
    before, head, after = body.partition(LIVE_HEAD + "\n")
    if head:
        return before.strip(), after.strip()
    if document and document.get("title") != TITLE:
        return "", body.strip()
    return body.strip(), ""


def join(facts, steps):
    parts = [facts.strip(), f"{LIVE_HEAD}\n\n{steps.strip()}" if steps.strip() else ""]
    return "\n\n".join(filter(None, parts)) + "\n"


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
        said = [
            m
            for x in str(task.get("notes") or "").splitlines()
            if (m := SAID.fullmatch(x.strip()))
        ]
        if said and said[-1][2] == "blocked: " and said[-1][3].strip():
            at, _, reason = said[-1].groups()
            if exclude is not None and not exclude.search(reason):
                return f"{plain(reason, 200)} (เจ้าของเขียนไว้ {at})"
        if "agent:gate" in task["tags"]:
            return "รอเจ้าของตัดสินใจ (งานนี้เป็นด่านอนุมัติ)"
        if waits:
            return "รองานที่อยู่ในบรรทัด “รองาน”"
        return f"งานถูกตั้งว่าติดอยู่ แต่ไม่มีเหตุผลที่แสดงบนบอร์ดได้ ดูโน้ตของงาน #{task['number']} ในระบบงานกลาง"
    if waits:
        return "ยังไปต่อไม่ได้จนกว่างานในบรรทัด “รองาน” จะเสร็จ"
    return "ไม่มีที่บันทึกไว้" if waits is None else "ไม่มี"


def pull_requests(task, runs, state):
    """`runs`: None when the run records could not be read."""
    first = task_links.pr_url(task, runs or ())
    if not first:
        if runs is None:
            return UNREAD
        if re.search(r"/pull/\d+", str(task.get("external_url") or "")):
            return "มีลิงก์ PR แต่ไม่ใช่ repo ที่บอร์ดนี้แสดง"
        return "ยังไม่มี PR"
    urls = [first, *(str(r.get("pr")) for r in runs or () if r.get("pr"))]
    out = []
    for url in dict.fromkeys(urls):
        if got := task_links.PR.fullmatch(url):
            words = PR_STATES.get(state, "อ่านสถานะจาก GitHub ไม่ได้")
            out.append(
                f"[{got[1]}#{got[2]}]({url})" + (f" {words}" if url == first else "")
            )
    return " · ".join(out)


def newest_run(runs):
    if runs is None:
        return UNREAD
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
    found = {}
    for start in range(0, len(cards), AT_ONCE):
        ids = ",".join(cards[start : start + AT_ONCE])
        path = f"/companies/{company}/issue-documents?key={DOCUMENT}&issueIds={ids}"
        for row in call("GET", path)["items"]:
            found[row["issueId"]] = row["document"]
    return found


def write(call, company, rows, apply, ours, turn, error, limit=MAX_WRITES):
    """`rows`: (task, card id, text). Writes only what says something else than the card. A finished task gets no new document.
    `turn`: a lock against task_live.py that says whether the settings still hold; `error`: the caller's own error class."""
    out = {"right": 0, "written": 0, "later": 0, "left": 0, "problem": ""}
    try:
        have = documents(call, company, [card for _, card, _ in rows])
        for task, card, text in rows:
            old = have.get(card)
            if not old and task["status"] not in task_links.OPEN_TASK:
                continue
            if card not in have or old and old.get("title") not in TITLES:
                out["left"] += 1
            elif old and same(split(old)[0], text):
                out["right"] += 1
            elif out["written"] >= limit:
                out["later"] += 1
            elif not apply:
                out["written"] += 1
            else:
                with turn() as may:
                    if not may:
                        break  # the words that stay out changed: the next run has them
                    done = put(call, company, task, card, text, ours, error)
                out["written" if done else "left"] += 1
    except error as why:
        out["problem"] = f"the facts on the cards: {why}"
    return out


def put(call, company, task, card, text, ours, error):
    """Under the lock: read again, so that the steps task_live.py wrote meanwhile stay."""
    try:
        have = documents(call, company, [card])
        old = have.get(card)
        if card not in have or old and old.get("title") not in TITLES:
            return False
        if not ours(task, card):
            return False
        body = {
            "title": TITLE,
            "format": "markdown",
            "body": join(text, split(old)[1]),
            # Paperclip refuses the write when somebody changed it since it was read
            "baseRevisionId": old["latestRevisionId"] if old else None,
        }
        call("PUT", f"/issues/{card}/documents/{DOCUMENT}", body)
    except error as why:
        if re.search(r"answered 4(04|09|22|23) ", str(why)):
            return False  # this card only: locked, gone, or changed by somebody
        raise
    return True
