"""What the platforms we use announce: status, changes, terms, fees, end of service, who may join.
Commands of `prod-ai presence` (prod_presence.py); `presence watch` runs it every morning:

  updates [--json]            the state of every platform in the registry, and the latest notices
  updates run [--dry-run]     read the pages that are due now; --dry-run only lists them
  updates matrix              the same as a Markdown table, for a report

Which platforms there are comes from the account registry, and their official pages from the source list;
both are private documents, read from the copy of the knowledge store on this machine. Only public official
pages are read, a few a day, and never one whose terms or robots.txt refuse a program: those are "by hand".
A platform counts as working only after one of its pages was really read. What an account shows is another
question (presence check); nothing here opens an account, and nothing is posted.

The first look at a page is its starting point and tells nothing. Later only a sentence that was never there
before and speaks of an end, a price, new terms or a date they start is news. Off: PROD_UPDATES=off.
"""

import concurrent.futures
import datetime as dt
import hashlib
import html.parser
import http.client
import json
import os
import pathlib
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET

import prod_hub as hub
import prod_presence as pr

KNOWLEDGE = pathlib.Path(
    os.environ.get("SOLO_KNOWLEDGE_ROOT")
    or pathlib.Path.home() / ".cache/solo-empire/knowledge-base"
)
REGISTRY = "opportunities/inventory/ACCOUNT-REGISTRY.md"
SOURCES = "work/results/t1150.md"
AGENT = "prod-presence"
KINDS = ("status", "changelog", "terms", "fees", "deprecations", "eligibility")
KIND_TH = {
    "status": "สถานะระบบ",
    "changelog": "การเปลี่ยนแปลง",
    "terms": "ข้อกำหนด",
    "fees": "ค่าใช้จ่าย",
    "deprecations": "สิ่งที่จะเลิก",
    "eligibility": "เงื่อนไขการใช้",
}
STATES = {
    "verified": "อ่านได้จริง",
    "waiting": "รออ่านครั้งแรก",
    "failing": "อ่านไม่สำเร็จ",
    "manual": "ต้องดูเอง",
    "unsupported": "ไม่มีหน้าทางการ",
    "not-searched": "ยังไม่ได้ค้น",
}
EVERY = {
    "hourly": 1,
    "daily": 1,
    "weekly": 7,
    "biweekly": 14,
    "monthly": 30,
    "quarterly": 90,
    "yearly": 365,
}
A_RUN = 90  # pages read in one run
A_HOST = 3  # of them from one host
GAP = 5  # seconds between two pages of one host
BUDGET = 480  # seconds for one run
A_MESSAGE = 4  # pages in one message to the phone
MESSAGES = 3  # a run
RULE = 1  # raise it when NEWS changes: every page then gets a new starting point, without news
KEPT = 3000  # sentences remembered of one page
BUSY = 3  # "slow down" answers in a row: from then on the page is one to read by hand
# What the registry calls a platform, where that is not the name presence has for it.
CALLED = {"devto": "DEV Community"}

# The terms refuse a program that reads pages. Bans on misuse (harmful bots, fake accounts) do not.
MISUSE = re.compile(
    r"(harmful|abusive|disruptive|abusive or disruptive) bots|bot (manipulation|accounts)|bot-registered accounts"
    r"|\b(no|not|without)( \w+)? restrict\w*|\brate[- ]restrict\w*",
    re.IGNORECASE,
)
# The site wants to know who calls: "send a contact URL", "contact email required".
CONTACT = re.compile(
    r"(?<!not )\b(send|provide|include|give) (an? |your )?((?!no )\w+ )?contact (url|email)"
    r"|(?<!no )\bcontact (url|email)( is)? required",
    re.IGNORECASE,
)
REFUSED = re.compile(
    r"bars bots|prior permission|written (approval|consent|permission)|no bots"
    r"|(\bbots?\b|scrap\w*|crawl\w*|spider\w*|automat\w*|data mining|monitoring)[^.;]{0,60}(ban|prohibit|not allowed|forbid)"
    r"|((ban|prohibit|forbid)\w*|\brestricts?\b)[^.;]{0,40}(\bbots?\b|scrap|crawl|automat)",
    re.IGNORECASE,
)
# Only in the column of the access rule: in a note on the schedule it must not close the whole site.
RESTRICTED = re.compile(
    r"(\bbots?\b|scrap\w*|crawl\w*|spider\w*|automat\w*|data mining|monitoring)[^.;]{0,60}\brestricted\b",
    re.IGNORECASE,
)
NEWS = re.compile(
    r"deprecat|sunset|\bretir(e|es|ed|ing|ement)\b|shut(ting)? ?down|discontinu|end[- ]of[- ](life|support|sale|service)"
    r"|no longer (be )?(support|availab|offer)|will (be removed|be disabled|stop|end|close)|breaking change"
    r"|pric(e|es|ing)\b.{0,40}(chang|increas|updat)|(new|updated|increased) (pric|fee|terms)"
    r"|\bfees?\b.{0,40}(chang|increas|updat)|(terms|policy|policies|agreement)\b.{0,60}(updat|chang|effective|revis)"
    r"|(effective|in effect) (as of|date|from|on|until|\w+ \d)|migrate (by|before)"
    r"|ยกเลิกบริการ|หยุดให้บริการ|ปิดให้บริการ|สิ้นสุดการให้บริการ|ปรับ(ราคา|ค่า)"
    r"|เปลี่ยนแปลง(ข้อกำหนด|เงื่อนไข|นโยบาย|ค่า)|มีผล(บังคับ)?ใช้",
    re.IGNORECASE,
)
# On a page of rules this line is all that says they changed; a status page shows it every minute.
DATED = re.compile(
    r"last (updated|modified|revised)|ปรับปรุงล่าสุด|อัปเดตล่าสุด", re.IGNORECASE
)
RULES = frozenset(("terms", "fees", "eligibility"))
MONEY = re.compile(
    r"[$€£฿]\s?\d|\d\s?(%|บาท|เปอร์เซ็นต์|usd\b|thb\b|eur\b)", re.IGNORECASE
)
AGO = re.compile(
    r"\b(an?|\d+)\s+(second|minute|hour|day|week|month)s?\s+ago\b", re.IGNORECASE
)


class Refused(Exception):
    """The site does not want a program there."""


def path():
    return hub.STATE / "platform-updates.json"


def load():
    data = hub.load_projects(path())
    data.setdefault("pages", {})
    data.setdefault("notices", [])
    return data


# ---------- the registry and the source list ----------


def rows_of(text, head):
    """The cells of the table whose heading starts with these words."""
    lines = text.splitlines()
    start = next((n for n, x in enumerate(lines) if x.startswith(f"| {head} |")), None)
    out = []
    for line in lines[start + 2 :] if start is not None else ():
        if not line.startswith("|"):
            break
        out.append([c.strip() for c in line.strip().strip("|").split("|")])
    return out


def norm(name):
    return re.sub(r"\W+", "", name.lower())


def registered(platforms, name):
    """The registry's row of a name in the source list: "Acme" is also "Acme (acme.org)", when only one row is."""
    names = {norm(p["platform"]): norm(p["platform"].split("(")[0]) for p in platforms}
    if norm(name) in names:
        return norm(name)
    near = [k for k, plain in names.items() if plain == norm(name.split("(")[0])]
    return near[0] if len(near) == 1 else ""


def site(url):
    """example.co.th of https://help.example.co.th/x: what one set of terms covers."""
    parts = (urllib.parse.urlsplit(url).hostname or "").split(".")
    short = len(parts) > 2 and len(parts[-1]) == 2 and len(parts[-2]) <= 3
    return ".".join(parts[-3 if short else -2 :])


def refused(text, rule=False):
    text = MISUSE.sub("", text)
    return bool(REFUSED.search(text) or (rule and RESTRICTED.search(text)))


def days_of(text):
    word = re.match(r"\w*", text.lower())[0]
    return EVERY.get(word)


def source(cells):
    """One row of the source list: {platform, kind, url, days, state, why}."""
    _, platform, kind, found, form, access, every = cells[:7]
    link = re.search(r"https://[^\s|<>()\[\]`,;]+", found)
    said = found[: link.start()] if link else found
    row = {
        "platform": platform,
        "kind": kind.lower(),
        "url": link[0].rstrip(".") if link else "",
        "days": days_of(every),
        "state": "",
        "why": "",
    }
    if said.lower().startswith("refused"):
        row.update(state="manual", why="เว็บไม่ให้โปรแกรมอ่าน")
    elif not link:
        none = said.lower().startswith("searched, none")
        old = said.lower().startswith("not-searched") or said in ("", "-")
        row.update(
            state="unsupported" if none else "not-searched" if old else "manual",
            why="ค้นแล้วไม่พบหน้าทางการ" if none else "ยังไม่ได้ค้น" if old else short(said),
        )
    elif CONTACT.search(access):
        row.update(state="manual", why="เว็บขอช่องทางติดต่อของผู้เรียก เจ้าของยังไม่ได้เลือก")
    elif (
        refused(access, rule=True)
        or refused(every)
        or re.search(r"\bhand\b", f"{access} {every}")
        or not row["days"]
    ):
        row.update(state="manual", why="เงื่อนไขของเว็บให้คนอ่านเอง")
    row["feed"] = bool(
        re.search(r"\b(rss|atom|feed)\b", form, re.IGNORECASE)
    ) and not re.search(r"no (rss|atom|feed)|offered", form, re.IGNORECASE)
    row["banned"] = bool(link) and (refused(access, rule=True) or refused(every))
    return row


def short(text, limit=140):
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def read_doc(name):
    file = KNOWLEDGE / name
    if not file.is_file():
        hub.fail(f"{file} is not there; the copy of the knowledge store is missing")
    return file.read_text(encoding="utf-8")


def closed_sites(rows):
    return {site(r["url"]) for r in rows if r["banned"]}


def details(text, platform, kind):
    """The rows of the source list's section 4 for one platform and kind, in the form source() reads."""
    out, before = [], ""
    part = re.search(r"^## 4\b.*?(?=^## |\Z)", text, re.DOTALL | re.MULTILINE)
    for line in part[0].splitlines() if part else ():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 7 or cells[0] != platform:
            continue
        _, kinds, link, form, _, access, every = cells
        # "Same": the rule of the row above it
        before = access = before if access.lower() == "same" else access
        if kind in re.sub(r"\(.*?\)", "", kinds).lower().replace(",", " ").split():
            # The first words are the link's own form; what follows may speak of a feed elsewhere.
            form = re.split(r"[,.;(]", form)[0]
            out.append(["", platform, kind, link, form, access, every])
    return out


def plan():
    """(platforms of the registry in its order, the rows of the source list)."""
    platforms = [
        {"platform": c[0], "group": c[1], "record": c[2]}
        for c in rows_of(read_doc(REGISTRY), "Platform / service")
        if len(c) >= 3
    ]
    rows, text = [], read_doc(SOURCES)
    for c in rows_of(text, "No."):
        if len(c) != 7:
            continue
        for kind in KINDS if c[2].lower() == "all six" else c[2].split(","):
            kind = kind.strip().lower()
            if kind in KINDS:
                there = c[3].lower() == "see section 4" and details(text, c[1], kind)
                rows += map(source, there or [[*c[:2], kind, *c[3:]]])
    if not platforms or not rows:
        hub.fail("the registry or the source list has no table that can be read")
    # What one page's terms refuse, they refuse for the whole site; a feed is made for programs.
    closed = closed_sites(rows)
    for r in rows:
        if not r["state"] and site(r["url"]) in closed and not r["feed"]:
            r.update(state="manual", why="ข้อกำหนดของเว็บนี้ห้ามโปรแกรมอ่าน")
    return platforms, rows


# ---------- reading one page ----------


class Text(html.parser.HTMLParser):
    """The sentences a reader sees, one per block."""

    SKIP = frozenset(
        ("script", "style", "noscript", "svg", "template", "nav", "footer", "head")
    )
    BLOCK = frozenset(
        (
            "p",
            "div",
            "li",
            "tr",
            "br",
            "section",
            "article",
            "dt",
            "dd",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
        )
    )

    HIDES = frozenset(("div", "section", "article", "span", "ul", "table"))

    def __init__(self):
        super().__init__()
        self.out, self.line, self.skip = [], [], []

    def cut(self):
        text = " ".join("".join(self.line).split())
        self.line = []
        if text:
            self.out.append(text)

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.skip = []  # a <head> may be left open
        elif self.skip:
            if tag == self.skip[-1]:
                self.skip.append(tag)
        elif tag in self.SKIP or (tag in self.HIDES and "hidden" in dict(attrs)):
            self.skip.append(tag)
        elif tag in self.BLOCK:
            self.cut()
        elif tag in ("td", "th"):  # a price stays with the name in its row
            self.line.append(" ")

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
        elif tag in self.BLOCK:
            self.cut()

    def handle_data(self, data):
        if not self.skip:
            self.line.append(data)


def feed_lines(text):
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ValueError("a feed with its own definitions")
    out = []
    for e in ET.fromstring(text.lstrip()).iter():
        if e.tag.rsplit("}")[-1] not in ("item", "entry"):
            continue
        part = {c.tag.rsplit("}")[-1]: "".join(c.itertext()) for c in e}
        body = part.get("description") or part.get("summary") or part.get("content")
        inner = Text()
        inner.feed(body or "")
        inner.cut()
        title = " ".join(part.get("title", "").split())
        out.append(f"{title}: {' '.join(inner.out)[:400]}" if inner.out else title)
    return out


def lines_of(kind, body):
    text = body.decode("utf-8-sig", "replace")
    if re.match(
        r"\s*(<\?xml[^>]*>\s*)?(<!--.*?-->\s*)*<(rss|feed|rdf:RDF)\b", text, re.DOTALL
    ):
        return feed_lines(text)
    if kind in ("text/plain", "text/markdown"):
        return [" ".join(x.split()) for x in text.splitlines() if x.strip()]
    if kind not in ("text/html", "application/xhtml+xml"):
        raise ValueError(f"not a page to read ({kind})")
    page = Text()
    page.feed(text)
    page.close()
    page.cut()
    if sum(map(len, page.out)) < 400:
        raise ValueError("the page shows its text only in a browser")
    return page.out


def mark(line):
    return hashlib.sha256(AGO.sub("", line).lower().encode()).hexdigest()[:16]


def notable(line, kinds):
    """A sentence worth telling: an end, new terms, a date; on a page of prices also any amount."""
    return bool(
        NEWS.search(line)
        or ("fees" in kinds and MONEY.search(line))
        or (RULES.issuperset(kinds) and DATED.search(line))
    )


def rules_for(text):
    """[(allowed, pattern)] of a robots.txt that are meant for us, else those for everybody (RFC 9309)."""
    groups, names, open_group = {}, [], False
    for line in text.splitlines():
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            names = [*names, value.lower()] if open_group else [value.lower()]
            open_group = True
            groups.setdefault(value.lower(), [])
        elif key in ("allow", "disallow"):
            open_group = False
            for name in names if value else ():
                groups[name].append((key == "allow", value))
    return groups.get(AGENT, groups.get("*", []))


def allowed(rules, url):
    """The longest pattern that fits decides; * stands for anything and $ for the end; a tie allows."""
    parts = urllib.parse.urlsplit(url)
    plain = urllib.parse.unquote
    where = plain((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
    best = (0, True)
    for yes, pattern in rules:
        end = pattern.endswith("$")
        fits = ".*".join(
            re.escape(plain(x)) for x in re.split(r"\*+", pattern.removesuffix("$"))
        )
        if re.match(fits + (r"\Z" if end else ""), where):
            best = max(best, (len(pattern), yes))
    return best[1]


def robots(host, books, fetch):
    """May a program read this host? A robots.txt that is not there allows it; one that is kept from us does not."""
    if host not in books:
        try:
            _, body, _ = fetch(f"https://{host}/robots.txt", 500_000)
            books[host] = rules_for(body.decode("utf-8-sig", "replace"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                books[host] = [(False, "/")]
            elif 400 <= e.code < 500 and e.code != 429:
                books[host] = []
            else:
                raise
    return books[host]


def look(url, books, fetch):

    def allow(to):
        """Asked for the page itself and for every address it sends us on to, before that is opened."""
        parts = urllib.parse.urlsplit(to)
        if site(to) != site(
            url
        ):  # its words are not this platform's until a person says so
            raise Refused(f"ย้ายไปเว็บอื่น ({short(site(to), 60)})")
        if parts.port not in (None, 443):
            raise Refused("ไม่ใช่ที่อยู่เว็บปกติ")
        if re.search(r"/(login|signin|sign-in|auth)\b", parts.path):
            raise Refused("ต้องเข้าสู่ระบบก่อน")
        if not allowed(robots(parts.hostname, books, fetch), to):
            raise Refused("robots.txt ไม่ให้โปรแกรมอ่าน")

    allow(url)
    try:
        kind, body, _ = fetch(url, allow=allow)
    except urllib.error.HTTPError as e:
        if e.code in (401, 402, 403, 451):
            raise Refused(f"เว็บไม่ให้โปรแกรมอ่าน ({e.code})") from None
        raise
    lines = lines_of(kind, body)
    if not lines:
        raise ValueError("an empty page")
    return lines


# ---------- a run ----------


def due(rows, pages, today):
    """[(url, kinds, days)] that should be read now, the longest waiting first."""
    want = {}
    for r in rows:
        if r["state"]:
            continue
        one = want.setdefault(r["url"], {"kinds": set(), "days": r["days"], "who": []})
        one["kinds"].add(r["kind"])
        one["days"] = min(one["days"], r["days"])
        if r["platform"] not in one["who"]:
            one["who"].append(r["platform"])
    ready = [
        (pages.get(u, {}).get("due", ""), u, w)
        for u, w in want.items()
        if pages.get(u, {}).get("due", "") <= today
    ]
    return [(u, w) for _, u, w in sorted(ready, key=lambda x: x[:2])]


def later(today, days):
    return (dt.date.fromisoformat(today) + dt.timedelta(days=days)).isoformat()


def judge(old, want, lines, at):
    """(the page's new record, the sentences that are news)."""
    today = at[:10]
    if (
        "fees" in want["kinds"]
    ):  # an amount alone on its line says nothing: it goes with the line before it
        lines = [
            f"{before} {x}" if len(x) < 40 and MONEY.search(x) else x
            for before, x in zip(["", *lines], lines, strict=False)
        ]
    kept = {}
    for line in lines:
        if notable(line, want["kinds"]):
            kept.setdefault(mark(line), line)
    seen = old.get("seen", [])
    first = "seen" not in old or old.get("rule") != RULE
    fresh = [] if first else [x for k, x in kept.items() if k not in set(seen)]
    body = hashlib.sha256("\n".join(AGO.sub("", x) for x in lines).encode()).hexdigest()
    same = body[:16] == old.get("body")
    return {
        "checked": at,
        "read": at,
        "due": later(today, want["days"]),
        "outcome": "first"
        if first
        else "news"
        if fresh
        else "same"
        if same
        else "changed",
        "changed": old.get("changed", "") if same or first else at,
        "fails": 0,
        "why": "",
        "rule": RULE,
        "body": body[:16],
        "seen": [
            *([] if first else seen),
            *(k for k in kept if first or k not in set(seen)),
        ][-KEPT:],
    }, fresh


def missed(old, error, at):
    """The record of a page that was not read: it waits longer each time, and a refusal is not asked again soon."""
    today, fails = at[:10], old.get("fails", 0) + 1
    code = getattr(error, "code", None)
    if isinstance(error, Refused):
        outcome, wait, why = "refused", 90, str(error)
    elif code in (404, 410):
        outcome, wait, why = "gone", 14, f"ไม่มีหน้านี้แล้ว ({code})"
    elif isinstance(error, (ValueError, ET.ParseError)):
        outcome, wait, why = "unreadable", 30, short(str(error), 90)
    elif code == 429:
        outcome, wait, why = "busy", min(7 * fails, 30), "เว็บขอให้ช้าลง (429)"
    else:
        why = f"HTTP {code}" if code else type(error).__name__
        outcome, wait = "error", min(2 ** (fails - 1), 14)
    return {
        **old,
        "checked": at,
        "due": later(today, wait),
        "outcome": outcome,
        "fails": fails,
        "busy": old.get("busy", 0) + 1 if outcome == "busy" else 0,
        "why": why,
    }


def run(*args, **kw):
    """Reads what is due, one run at a time. Returns the notices that are new."""
    with hub.locked("platform-updates-run.lock"):
        return run_alone(*args, **kw)


def run_alone(dry=False, fetch=None, tell=None, nap=time.sleep, clock=time.monotonic):
    fetch, tell = fetch or pr.fetch, tell or notify
    _, rows = plan()
    at = pr.now()
    data = load()
    hosts, count = {}, 0
    for url, want in due(rows, data["pages"], at[:10]):
        same = hosts.setdefault(urllib.parse.urlsplit(url).hostname, [])
        if len(same) < A_HOST and count < A_RUN:
            same.append((url, want))
            count += 1
    if dry:
        for same in hosts.values():
            for url, want in same:
                print(
                    f"{', '.join(want['who'])}: {', '.join(sorted(want['kinds']))}  {url}"
                )
        print(f"{count} page(s) due")
        return []
    stop = clock() + BUDGET

    def one_host(same):
        books, out = {}, []
        for n, (url, want) in enumerate(same):
            if clock() > stop:
                break
            if n:
                nap(GAP)
            old = data["pages"].get(url, {})
            try:
                got, fresh = judge(old, want, look(url, books, fetch), at)
            except (
                Refused,
                ValueError,
                ET.ParseError,
                OSError,
                http.client.HTTPException,
            ) as e:
                got, fresh = missed(old, e, at), []
                if (
                    got["outcome"] == "busy"
                ):  # nothing more from a host that asked for less
                    out.append((url, want, got, fresh))
                    break
            out.append((url, want, got, fresh))
        return out

    def host_and_keep(same):
        """Saved host by host: what was read is not lost when another host never ends."""
        out = one_host(same)
        with lock, hub.locked("platform-updates.lock"):
            keep(out, at)
        return out

    lock = threading.Lock()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        work = [pool.submit(host_and_keep, same) for same in hosts.values()]
    done = [
        x for w in work for x in w.result()
    ]  # all have ended: one that broke stops no other
    data = load()
    waiting = [n for n in data["notices"] if not n["told"]]
    pages = {}
    for n in waiting:
        pages.setdefault(n["url"], []).append(n)
    pages = list(pages.values())
    # Only what was in a message that went out counts as told; the rest comes tomorrow.
    for some in (
        pages[k : k + A_MESSAGE] for k in range(0, MESSAGES * A_MESSAGE, A_MESSAGE)
    ):
        if not some or not tell(message(some)):
            break
        sent = {(n["url"], n["mark"]) for x in some for n in x}
        with hub.locked("platform-updates.lock"):
            data = load()
            for n in data["notices"]:
                n["told"] = n["told"] or (n["url"], n["mark"]) in sent
            hub.save_projects(data, path())
    good = sum(not g["fails"] for _, _, g, _ in done)
    hub.audit(
        "presence",
        action="updates",
        what=f"{good}/{len(done)} pages read, {len(waiting)} notices",
    )
    print(
        f"platform updates: {good} of {len(done)} pages read, {len(waiting)} new notice(s)"
    )
    return waiting


def keep(done, at):
    data = load()
    known = {(n["platform"], n["mark"]) for n in data["notices"]}
    for url, want, got, fresh in done:
        data["pages"][url] = got
        who = ", ".join(want["who"])
        new = [x for x in fresh if (who, mark(x)) not in known]
        known |= {(who, mark(x)) for x in new}
        data["notices"] += [
            {
                "mark": mark(x),
                "at": at,
                "platform": who,
                "kind": min(want["kinds"]),
                "text": short(x, 300),
                "url": url,
                "told": False,
            }
            for x in new
        ]
    old = [n for n in data["notices"] if n["told"]][:-300]
    data["notices"] = [n for n in data["notices"] if n not in old]
    data["ran"] = at
    hub.save_projects(data, path())


def message(pages):
    """One line for the phone. A page with many notices shows two; all are in `presence updates`."""
    said = [
        f"{x[0]['platform']} ({KIND_TH[x[0]['kind']]}): {' / '.join(short(n['text'], 110) for n in x[:2])}"
        + (f" (+{len(x) - 2})" if len(x) > 2 else "")
        for x in pages
    ]
    return f"ประกาศจากแพลตฟอร์ม: {'; '.join(said)} (ดูทั้งหมด: prod presence updates)"


def notify(text):
    tool = pathlib.Path(__file__).parent.parent.parent / "bin/prod-notify"
    if not tool.exists():
        return True
    return subprocess.run([str(tool), text], timeout=60, check=False).returncode == 0


# ---------- the picture ----------


def state_of(row, page):
    """(state, why) of one official page of one platform."""
    if row["state"]:
        return row["state"], row["why"]
    if not page:
        return "waiting", ""
    if page["outcome"] in ("refused", "unreadable"):
        return "manual", page["why"]
    if page.get("busy", 0) >= BUSY:  # still asked, ever less
        return "manual", page["why"]
    if page["fails"]:
        return "failing", page["why"]
    return "verified", ""


def row_of(platforms, p):
    """The name of the one registry row a profile of ours belongs to, or "": a site by its address; an account
    by its own title first (a shop, or a platform presence has no kind for, is named only there), unless the
    title is the name of another kind."""
    kind, rows = p["platform"], [x["platform"] for x in platforms]
    if kind in pr.SITES:  # whole address: a-b.com is not ab.com
        url = p.get("url") or ""  # as written first, then without www., m. or th.
        hosts = [urllib.parse.urlsplit(url).hostname, pr.norm(url).split("/")[0]]
        return next((x for h in hosts for x in rows if h and x.lower() == h), "")
    if kind == "line":  # these are LINE OA; the row "LINE" is the personal one
        names = [pr.PLATFORMS[kind][0]]
    else:
        title = p.get("title") or ""
        others = {norm(v[0]) for k, v in pr.PLATFORMS.items() if k != kind}
        names = [
            "" if norm(title.split("(")[0]) in others else title,
            pr.PLATFORMS[kind][0],
            CALLED.get(kind, ""),
            kind,
        ]
    key = next(filter(None, (registered(platforms, n) for n in names)), "")
    return next((x for x in rows if key and norm(x) == key), "")


def matrix():
    """One row for each platform of the registry, also those nothing can be read for."""
    platforms, rows = plan()
    pages, by = load()["pages"], {}
    for r in rows:
        by.setdefault(registered(platforms, r["platform"]), []).append(r)
    mine = pr.load()["profiles"]
    accounts = {}
    for p in mine.values():
        accounts.setdefault(row_of(platforms, p), []).append(p)
    out, rank = [], list(STATES)
    for p in platforms:
        kinds = {}
        for r in by.get(norm(p["platform"]), ()):
            page = pages.get(r["url"], {}) if not r["state"] else {}
            state, why = state_of(r, page)
            had = kinds.get(
                r["kind"]
            )  # of two links for one kind the better one is shown
            if had and rank.index(had["state"]) < rank.index(state):
                continue
            kinds[r["kind"]] = {
                "state": state,
                "why": why,
                "url": r["url"],
                "read": page.get("read", ""),
                "checked": page.get("checked", ""),
                "due": page.get("due", ""),
            }
        have = {k["state"] for k in kinds.values()}
        state = next((s for s in STATES if s in have), "not-searched")
        out.append(
            {
                **p,
                "state": state,
                "kinds": kinds,
                "account": account(accounts.get(p["platform"], ())),
            }
        )
    lost = sorted({r["platform"] for r in by.get("", ())})
    return out, lost


def account(profiles):
    """Whether our own page there was looked at; a personal account is never opened."""
    open_ones = [p for p in profiles if p.get("purpose") != "personal"]
    if not open_ones:
        return "ไม่ตรวจ (บัญชีส่วนตัว)" if profiles else "ไม่มีโปรไฟล์ในทะเบียน"
    seen = [
        i["at"] for p in open_ones for i in p.get("items", {}).values() if i.get("at")
    ]
    return f"ดูล่าสุด {max(seen)[:10]}" if seen else "ยังไม่ได้ดู"


def counts(rows):
    return {s: sum(r["state"] == s for r in rows) for s in STATES}


def table(rows):
    """Markdown, for a report."""
    out = [
        "| Platform | Record | Updates | "
        + " | ".join(KINDS)
        + " | Last read | Next due | Our account | Reason |",
        "|" + "---|" * (len(KINDS) + 7),
    ]
    for r in rows:
        k = r["kinds"]
        cells = [
            f"[{k[x]['state']}]({k[x]['url']})"
            if x in k and k[x]["url"]
            else k[x]["state"]
            if x in k
            else "–"
            for x in KINDS
        ]
        read = max((v["read"] for v in k.values()), default="")[:10]
        # of what is not read by a program there is no next time
        next_due = min((v["due"] for v in k.values() if v["due"]), default="")
        why = (
            sorted({v["why"] for v in k.values() if v["why"]})
            if r["state"] != "verified"
            else []
        )
        out.append(
            f"| {r['platform']} | {r['record']} | {r['state']} | {' | '.join(cells)} | {read or '–'} | "
            f"{next_due or '–'} | {r['account']} | {short('; '.join(why), 200) or '–'} |"
        )
    return "\n".join(out)


def command(rest, as_json=False, dry=False):
    if rest not in ([], ["run"], ["matrix"]):
        hub.fail("presence updates [run [--dry-run] | matrix] [--json]")
    if rest == ["run"]:
        run(dry)
        return
    rows, lost = matrix()
    if rest == ["matrix"]:
        print(table(rows))
        return
    notices = load()["notices"][-100:]
    if as_json:
        print(
            json.dumps(
                {"platforms": rows, "notices": notices, "not_in_registry": lost},
                ensure_ascii=False,
                indent=1,
            )
        )
        return
    for s, n in counts(rows).items():
        print(f"{STATES[s]:<18} {n}")
    for n in notices:
        print(
            f"{n['at'][:10]}  {n['platform']}  {KIND_TH[n['kind']]}: {n['text']}\n    {n['url']}"
        )
    if lost:
        print(f"in the source list but not in the registry: {', '.join(lost)}")
