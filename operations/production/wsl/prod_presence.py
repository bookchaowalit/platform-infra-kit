"""Every profile and page of ours: what each one needs, what is missing, and where to get it.

  prod-ai presence [audit] [--json]              score of each profile and what is missing
  prod-ai presence show <profile>                every item of one profile
  prod-ai presence brand <name> [title=..] [kit=..] [repos=a,b]
  prod-ai presence add <profile> platform=<p> brand=<b> [url=..] [account=ACC-0001] [title=..]
  prod-ai presence mark <profile> <item>=have|missing|skip|unknown [note=..]
  prod-ai presence check [profile]               read what a public page shows by itself (sites, GitHub)
  prod-ai presence find <profile> [item]         where a missing item can come from, nearest first
  prod-ai presence asset add <file|https link|drive:ID> type=<t> brand=<b> [visibility=..] [rights=..]
                  [from=<asset>] [title=..]
  prod-ai presence asset approve <asset> [visibility=public] | list [--json]
  prod-ai presence platforms                     the items each platform is checked for
  prod-ai presence disciplines|discipline|works  the fields we make things in, the places for each, and our
                                                 works with their credit (prod_works.py explains each)
  prod-ai presence sync|own|purpose|connect|links|graph|map|opps|gaps|task|metrics|watch ...
                                                 whose it is, what links to what, places not used yet,
                                                 the work to do (prod_presence_map.py explains each)

An item nobody has looked at is "unknown", never "missing": the score counts only what was looked at,
and says how much that is. `find` looks in this order: approved assets of the brand, assets not yet
approved, the brand's kit, its finished jobs, its own repositories, then the prod command that makes
it. It never looks into another brand's files. Google Drive is not read from this machine: an agent
with the Drive connector adds what it finds as `asset add drive:<id>`.
Only an approved asset marked public counts as ready for a profile. Nothing here changes a profile or
posts anything: that stays the owner's step.

Records: ~/.local/state/prod/presence.json (this repository is public, so no account goes in it).
An asset's id is the sha256 of its file, the same as in content-production's Production Hub.
"""

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import html.parser
import http.client
import ipaddress
import json
import os
import pathlib
import posixpath
import re
import shlex
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

import prod_hub as hub

STATES = ("have", "missing", "skip", "unknown")
MARK = {"have": "✓", "missing": "✗", "skip": "–", "unknown": "?"}
VISIBILITY = ("public", "internal", "private", "restricted")
STALE_DAYS = 90
# What an account is for decides what may be called missing on it. An account without a purpose is
# judged by every item of its platform, as before there were purposes.
PURPOSES = {
    "personal": "ส่วนตัว",
    "artistic": "ศิลปะ",
    "academic": "วิชาการ",
    "professional": "อาชีพ",
    "commercial": "การค้า",
}
# Kept for the owner's own life or work: nothing on them is a target to reach.
UNSCORED = ("personal", "artistic", "academic")
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,59}$")
REPOS = pathlib.Path(
    os.environ.get(
        "PROD_REPOS",
        str(pathlib.Path.home() / "code/bookchaowalit-empire/repositories/github"),
    )
)
SKIP_DIRS = {
    "node_modules",
    ".git",
    ".next",
    ".venv",
    "venv",
    "dist",
    "build",
    "out",
    "coverage",
    "test",
    "tests",
    "fixtures",
    "__pycache__",
    "vendor",
}
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".svg")

# type: (Thai name, words in a file's name, endings, how it is made)
# "make" is a prod command; {p} is the profile's project. "" : only the owner can supply it.
TYPES = {
    "avatar": ("รูปโปรไฟล์", ("profile", "avatar", "portrait"), PICTURES, ""),
    "logo": (
        "โลโก้",
        ("logo", "icon-512"),
        PICTURES,
        "prod gen {p} 'simple flat logo ...' COUNT=4 แล้ว prod vector {p} แล้ว prod ai iconset {p}",
    ),
    "banner": (
        "ภาพปก",
        ("banner", "cover"),
        PICTURES,
        "prod layout {p} TITLE='..|..' SIZE={size} STYLE=split",
    ),
    "share": (
        "ภาพตอนแชร์ลิงก์",
        ("og", "og-image", "opengraph"),
        PICTURES,
        "prod layout {p} TITLE='..|..' SIZE={size} STYLE=split",
    ),
    "gig": (
        "ภาพบริการ",
        ("gig", "service"),
        PICTURES,
        "prod layout {p} TITLE='..|..' CTA='..'",
    ),
    "case": (
        "ผลงาน / case study",
        ("case", "portfolio", "showcase"),
        (*PICTURES, ".pdf"),
        "prod ai slides {p}",
    ),
    "screenshot": (
        "ภาพหน้าจอ",
        ("screenshot", "screen"),
        PICTURES,
        "prod mockup {p} ON=phone",
    ),
    "demo": (
        "วิดีโอสาธิต",
        ("demo", "walkthrough"),
        (".mp4", ".mov", ".webm"),
        "prod factory demo {p}",
    ),
    "intro": (
        "วิดีโอแนะนำตัว",
        ("intro",),
        (".mp4", ".mov", ".webm"),
        "prod ai autoedit {p}",
    ),
    "resume": ("เรซูเม่", ("resume", "cv"), (".pdf", ".docx"), ""),
    "brandkit": (
        "ชุดแบรนด์",
        ("brand-guide", "brandguide"),
        (".pdf",),
        "prod ai brandguide {p}",
    ),
    "text": ("ข้อความ", (), (), ""),
}

# item: (Thai name, asset type, weight, smallest size in pixels or None)
PERSON = {
    "avatar": ("รูปโปรไฟล์", "avatar", 3, (400, 400)),
    "headline": ("หัวข้อแนะนำตัว", "text", 2, None),
    "bio": ("คำแนะนำตัว", "text", 3, None),
}
FREELANCE = {
    **PERSON,
    "services": ("รายการบริการ", "text", 3, None),
    "service_images": ("ภาพของทุกบริการ", "gig", 3, None),
    "portfolio": ("ผลงานตัวอย่าง", "case", 3, None),
    "experience": ("ประสบการณ์ล่าสุด", "text", 2, None),
    "skills": ("ทักษะ", "text", 1, None),
    "intro_video": ("วิดีโอแนะนำตัว", "intro", 1, None),
}
SOCIAL = {
    "avatar": ("รูปโปรไฟล์", "avatar", 3, (400, 400)),
    "bio": ("คำแนะนำตัว", "text", 3, None),
    "link": ("ลิงก์ไปเว็บหลัก", "text", 2, None),
    "recent_post": ("โพสต์ใน 30 วัน", "text", 1, None),
}
SITE = {
    "title": ("ชื่อหน้าเว็บ", "text", 2, None),
    "description": ("คำอธิบายสำหรับ Google", "text", 2, None),
    "icon": ("ไอคอนเว็บ", "logo", 1, None),
    "share_image": ("ภาพตอนแชร์ลิงก์", "share", 2, (1200, 630)),
}
OWN_SITE = {
    **SITE,
    "seo": ("การตั้งค่าให้ Google เจอหน้า", "text", 2, None),
    "contact": ("ช่องทางติดต่อ", "text", 2, None),
    "cta": ("ปุ่มชวนทำต่อ", "text", 2, None),
    "social": ("ลิงก์โซเชียล", "text", 1, None),
    "privacy": ("นโยบายความเป็นส่วนตัว", "text", 1, None),
    "analytics": ("ตัวนับผู้เข้าชม", "text", 2, None),
}
WORK = {
    "avatar": ("รูปโปรไฟล์", "avatar", 2, (400, 400)),
    "bio": ("คำแนะนำตัว", "text", 2, None),
    "link": ("ลิงก์ไปเว็บหลัก", "text", 2, None),
    "work": ("ผลงานที่ลงไว้", "text", 3, None),
}
SHOP = {
    "avatar": ("รูปหรือโลโก้ร้าน", "logo", 2, (500, 500)),
    "banner": ("ภาพปกร้าน", "banner", 2, (1200, 300)),
    "bio": ("คำแนะนำร้าน", "text", 2, None),
    "listings": ("สินค้าที่วางขาย", "text", 3, None),
    "policies": ("เงื่อนไขร้าน", "text", 1, None),
}
SITES = ("website", "saas")
PLATFORMS = {
    "fastwork": ("Fastwork", FREELANCE),
    "upwork": ("Upwork", FREELANCE),
    "fiverr": ("Fiverr", FREELANCE),
    "contra": ("Contra", FREELANCE),
    "linkedin": (
        "LinkedIn",
        {
            **PERSON,
            "banner": ("ภาพปก", "banner", 2, (1584, 396)),
            "featured": ("ผลงานเด่น", "case", 2, None),
            "experience": ("ประสบการณ์ล่าสุด", "text", 3, None),
            "skills": ("ทักษะ", "text", 1, None),
            "link": ("ลิงก์ไปเว็บหลัก", "text", 1, None),
        },
    ),
    "github": (
        "GitHub",
        {
            "avatar": ("รูปโปรไฟล์", "avatar", 2, (400, 400)),
            "bio": ("คำแนะนำตัว", "text", 3, None),
            "link": ("ลิงก์ไปเว็บหลัก", "text", 2, None),
            "readme": ("หน้าแนะนำตัว (README)", "text", 3, None),
            "pinned": ("โปรเจกต์ที่ปักหมุด", "text", 3, None),
        },
    ),
    "website": ("เว็บไซต์", OWN_SITE),
    "saas": (
        "หน้าขาย SaaS",
        {
            **OWN_SITE,
            "pricing": ("ราคา", "text", 3, None),
            "screenshots": ("ภาพหน้าจอสินค้า", "screenshot", 3, None),
            "demo_video": ("วิดีโอสาธิต", "demo", 2, None),
            "brand_kit": ("ชุดแบรนด์", "brandkit", 2, None),
            "docs": ("คู่มือการใช้", "text", 2, None),
            "support": ("ช่องทางช่วยเหลือ", "text", 2, None),
            "terms": ("ข้อกำหนดการใช้", "text", 1, None),
        },
    ),
    "facebook": (
        "Facebook Page",
        {**SOCIAL, "banner": ("ภาพปก", "banner", 2, (820, 312))},
    ),
    "instagram": ("Instagram", SOCIAL),
    "tiktok": ("TikTok", SOCIAL),
    "threads": ("Threads", SOCIAL),
    "x": ("X", {**SOCIAL, "banner": ("ภาพปก", "banner", 2, (1500, 500))}),
    "youtube": ("YouTube", {**SOCIAL, "banner": ("ภาพปก", "banner", 2, (2560, 1440))}),
    "pinterest": ("Pinterest", SOCIAL),
    "line": (
        "LINE OA",
        {
            "avatar": ("รูปโปรไฟล์", "avatar", 3, (640, 640)),
            "banner": ("ภาพปก", "banner", 1, (1080, 878)),
            "bio": ("คำแนะนำตัว", "text", 2, None),
            "greeting": ("ข้อความต้อนรับ", "text", 2, None),
            "menu": ("เมนูด้านล่าง (rich menu)", "text", 2, None),
            "link": ("ลิงก์ไปเว็บหลัก", "text", 1, None),
        },
    ),
    "devto": ("DEV", WORK),
    "medium": ("Medium", WORK),
    "huggingface": ("Hugging Face", WORK),
    "dockerhub": ("Docker Hub", WORK),
    "gitlab": ("GitLab", WORK),
    "npm": ("npm", WORK),
    # Where art, books, music, games and research are shown (the fields: prod_works.py).
    "behance": ("Behance", WORK),
    "dribbble": ("Dribbble", WORK),
    "artstation": ("ArtStation", WORK),
    "cara": ("Cara", WORK),
    "webtoon": ("WEBTOON", WORK),
    "pixiv": ("Pixiv", WORK),
    "tapas": ("Tapas", WORK),
    "flickr": ("Flickr", WORK),
    "500px": ("500px", WORK),
    "vimeo": ("Vimeo", WORK),
    "bandcamp": ("Bandcamp", WORK),
    "soundcloud": ("SoundCloud", WORK),
    "apple-music": ("Apple Music", WORK),
    "readawrite": ("ReadAWrite", WORK),
    "dek-d": ("Dek-D", WORK),
    "substack": ("Substack", WORK),
    "world-anvil": ("World Anvil", WORK),
    "figma-community": ("Figma Community", WORK),
    "sketchfab": ("Sketchfab", WORK),
    "itch": ("itch.io", WORK),
    "steam": ("Steam", WORK),
    "openprocessing": ("OpenProcessing", WORK),
    "orcid": ("ORCID", WORK),
    "researchgate": ("ResearchGate", WORK),
    "google-scholar": ("Google Scholar", WORK),
    "kaggle": ("Kaggle", WORK),
    "etsy": ("Etsy", SHOP),
    "shop": ("ร้านค้าออนไลน์", SHOP),
    "github-org": (
        "GitHub organization",
        {
            "bio": ("คำอธิบาย", "text", 2, None),
            "link": ("ลิงก์ไปเว็บหลัก", "text", 2, None),
            "work": ("repo สาธารณะ", "text", 1, None),
        },
    ),
    "directory": (
        "เว็บรวมสินค้า",
        {
            "bio": ("คำอธิบายสินค้า", "text", 3, None),
            "avatar": ("โลโก้", "logo", 2, (240, 240)),
            "screenshots": ("ภาพหน้าจอสินค้า", "screenshot", 2, None),
            "link": ("ลิงก์ไปหน้าขาย", "text", 3, None),
            "pricing": ("ราคา", "text", 1, None),
        },
    ),
}

fail = hub.fail


def path():
    return hub.STATE / "presence.json"


def load():
    data = hub.load_projects(path())
    for key in ("brands", "profiles", "assets"):
        data.setdefault(key, {})
    return data


def save(data):
    if both := half_private(data):
        fail(
            f"{', '.join(both)}: at the address of a personal account; give them all the same purpose at once"
        )
    hub.save_projects(data, path())


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def pairs(words, allowed):
    out = {}
    for w in words:
        key, eq, value = w.partition("=")
        if not eq or key not in allowed:
            fail(f"expected {', '.join(a + '=' for a in allowed)}, got {w!r}")
        out[key] = value.strip()
    return out


def web_link(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        fail(f"not an https link: {url!r}")
    return url


def profile_of(data, name):
    if name not in data["profiles"]:
        fail(
            f"no profile {name!r}; there are: {', '.join(sorted(data['profiles'])) or 'none'}"
        )
    return data["profiles"][name]


def items_of(p):
    return PLATFORMS[p["platform"]][1]


def asked(p):
    """The items this account is judged by: none on a personal or art account, and only an account that
    sells is asked to post often."""
    purpose = p.get("purpose", "")
    if purpose in UNSCORED:
        return {}
    skip = ("recent_post",) if purpose == "professional" else ()
    return {k: v for k, v in items_of(p).items() if k not in skip}


# ---------- score ----------


def audit(p, today=None):
    """What is known of one profile. score is None while nothing was looked at."""
    today = today or dt.datetime.now().astimezone()
    got = total = seen = 0
    items, missing, unknown, dates = [], [], [], []
    judged = asked(p)
    for key, (label, kind, weight, size) in items_of(p).items():
        rec = p.get("items", {}).get(key, {})
        state = rec.get("state", "unknown")
        items.append(
            {
                "item": key,
                "label": label,
                "type": kind,
                "state": state if key in judged else "not-asked",
                "size": size,
                **{
                    k: rec.get(k, "") if key in judged else ""
                    for k in ("note", "at", "by")
                },
                "asked": key in judged,
            }
        )
        if key not in judged:
            continue
        if state == "unknown":
            unknown.append(key)
            continue
        seen += 1
        dates.append(rec["at"])
        if state == "skip":
            continue
        total += weight
        if state == "have":
            got += weight
        else:
            missing.append(key)
    oldest = min(dates) if dates else ""
    stale = (
        bool(oldest) and (today - dt.datetime.fromisoformat(oldest)).days > STALE_DAYS
    )
    return {
        "platform": p["platform"],
        "brand": p["brand"],
        "purpose": p.get("purpose", ""),
        "disciplines": p.get("disciplines", []),
        "url": p.get("url", ""),
        "title": p.get("title") or PLATFORMS[p["platform"]][0],
        "score": round(100 * got / total) if total else None,
        "seen": seen,
        "of": len(judged),
        "missing": missing,
        "unknown": unknown,
        "oldest": oldest,
        "stale": stale,
        "items": items,
    }


def audits(data):
    """Every profile, the lowest score first; those nobody looked at last."""
    rows = [{"profile": k, **audit(p)} for k, p in data["profiles"].items()]
    return sorted(
        rows, key=lambda r: (r["score"] is None, r["score"] or 0, r["profile"])
    )


def labels(row, keys):
    names = {i["item"]: i["label"] for i in row["items"]}
    return ", ".join(names[k] for k in keys)


# ---------- what a public page shows ----------


class Head(html.parser.HTMLParser):
    """Title, meta tags, icon, links, buttons and words of a page."""

    def __init__(self):
        super().__init__()
        self.title, self.meta, self.icon, self.inside = "", {}, "", False
        self.links, self.scripts, self.canonical, self.data = [], [], "", False
        self.text, self.hidden, self.press = [], "", None
        self.base = ""

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "style", "template"):
            self.hidden = tag
            if a.get("src"):
                self.scripts.append(a["src"])
            self.data = self.data or a.get("type") == "application/ld+json"
        elif tag in ("a", "button"):
            self.press = [a.get("href", ""), a.get("aria-label", "")]
            self.links.append(self.press)
        elif tag == "link" and a.get("rel", "").lower() == "canonical":
            self.canonical = a.get("href", "")
        elif tag == "base":
            self.base = self.base or a.get("href", "")
        if tag == "title" and not self.title:
            self.inside = True
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key:
                self.meta.setdefault(key, a.get("content", "").strip())
        elif tag == "link" and "icon" in a.get("rel", "").lower().split():
            self.icon = self.icon or a.get("href", "")

    def handle_endtag(self, tag):
        if tag == "title":
            self.inside = False
        elif tag == self.hidden:
            self.hidden = ""
        elif tag in ("a", "button"):
            self.press = None

    def handle_data(self, text):
        if self.inside:
            self.title += text
        elif not self.hidden and text.strip():
            self.text.append(text.strip())
            if self.press:
                self.press[1] += " " + text.strip()

    def drawn(self):
        """Almost no words: its scripts draw it, so what is not in it may still be on the screen."""
        return len(" ".join(self.text)) < 200


SAME_HOST = {
    "twitter.com": "x.com",
    "threads.net": "threads.com",
    "fb.com": "facebook.com",
    "lin.ee": "line.me",
}


def norm(url):
    """One spelling of an address: no www., no trailing slash, no query except the part that names a
    Facebook page or a Google Scholar profile."""
    u = urllib.parse.urlsplit(url)
    host = urllib.parse.unquote(u.hostname or "").lower().rstrip(".")
    for start in ("www.", "m.", "th."):
        host = host.removeprefix(start)
    host = SAME_HOST.get(host, host)
    who = {"facebook.com": "id", "scholar.google.com": "user"}.get(host)
    page = urllib.parse.parse_qs(u.query).get(who, [""])[0] if who else ""
    return (
        host
        + posixpath.normpath("/" + urllib.parse.unquote(u.path).lstrip("/"))
        .rstrip("/")
        .lower()
        + (f"?{page}" if page else "")
    )


class Private(OSError):
    """The address is a personal account of ours. An OSError: what is there stays not known."""


PRIVATE = (
    set()
)  # set before pages are read, so no link and no redirect opens one of these


def private_of(data):
    """The addresses of the personal accounts, their other addresses included."""
    return {
        norm(u)
        for p in data["profiles"].values()
        if p.get("purpose") == "personal"
        for u in (p.get("url"), *(p.get("also") or []))
        if u
    }


def is_private(url, private):
    """A personal account or a page of it, as the videos of a channel or an album of a site."""
    at = norm(url)
    return at in private or any(at.startswith(p + "/") for p in private)


def half_private(data):
    """Two profiles at one personal address, but only one says so: the other would still be judged."""
    private = private_of(data)
    return sorted(
        n
        for n, p in data["profiles"].items()
        if p.get("purpose") != "personal"
        and any(
            is_private(u, private) for u in (p.get("url"), *(p.get("also") or [])) if u
        )
    )


def accounts(data, among=None):
    """The profiles (only those in `among`), one for each account: records that share an address, also
    another one, are one account."""
    groups = []  # (addresses, names); a record that knows two of them joins them
    for n, p in data["profiles"].items():
        at = {norm(u) for u in (p.get("url"), *(p.get("also") or [])) if u}
        same = [g for g in groups if g[0] & at]
        groups = [g for g in groups if g not in same]
        groups.append(
            (at.union(*(g[0] for g in same)), [x for g in same for x in g[1]] + [n])
        )
    among = data["profiles"] if among is None else among
    kept = [[n for n in names if n in among] for _, names in groups]
    return {names[0]: data["profiles"][names[0]] for names in kept if names}


def keep_private(data):
    PRIVATE.clear()
    PRIVATE.update(private_of(data))


def to_private(at, href):
    try:
        return is_private(urllib.parse.urljoin(at, href or ""), PRIVATE)
    except ValueError:
        return False


def to_private_in(url, private):
    try:
        return is_private(url, private)
    except ValueError:
        return False


def outside(url):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("not an https address")
    PRIVATE.update(private_of(load()))  # one may be made personal during the check
    if is_private(url, PRIVATE):
        stop = Private("a personal account: not opened")
        stop.url = url
        raise stop
    return url


def on_the_internet(ip):
    """Not this machine or a network of ours: is_global alone passes old IPv6 site addresses."""
    ip = ipaddress.ip_address(ip)
    wide = ipaddress.ip_network("2000::/3")
    return ip.is_global and not ip.is_multicast and (ip.version == 4 or ip in wide)


def connect_outside(address, *args, **kw):
    """Connects to the very address it checked. A page names its own pictures: it may not make this
    machine open a service at home."""
    found = socket.getaddrinfo(*address, type=socket.SOCK_STREAM)
    ips = [info[4][0] for info in found]
    if not all(on_the_internet(ip.split("%")[0]) for ip in ips):
        raise ValueError("not an address on the internet")
    problem = OSError("the name has no address")
    for ip in ips:
        try:
            return socket.create_connection((ip, address[1]), *args, **kw)
        except OSError as e:
            problem = e
    raise problem


class Connection(http.client.HTTPSConnection):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._create_connection = connect_outside


class Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(Connection, req)


class Outside(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow=None):
        self.allow = allow

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.allow:
            self.allow(newurl)
        return super().redirect_request(req, fp, code, msg, headers, outside(newurl))


PAGE = 3_000_000  # bytes read of one page
SLOW = 60  # seconds for one page, however steadily it trickles in


def fetch(url, limit=PAGE, allow=None):
    """(content type, bytes, the address it ended at). allow(address) may stop a redirect before it is followed."""
    url = urllib.parse.quote(outside(url), safe="%/:=&?~#+!$,;'@()*[]")
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; prod-presence)"}
    )
    # ProxyHandler({}): a proxy would look the name up again, on its own network.
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), Https, Outside(allow)
    )
    with opener.open(req, timeout=25) as r:
        body, stop = b"", time.monotonic() + SLOW
        while len(body) < limit and (part := r.read1(min(limit - len(body), 65536))):
            body += part
            if time.monotonic() > stop:
                raise TimeoutError("the page came too slowly")
        if len(body) < limit and r.length:  # closed before all of it came
            raise http.client.IncompleteRead(body, r.length)
        return r.headers.get_content_type(), body, r.geturl()


def reads(url):
    """The content type of a picture's address; "" when it is not there; None when that is not known
    now (a timeout, a busy server)."""
    try:
        return fetch(url)[0]
    except urllib.error.HTTPError as e:
        return "" if e.code in (404, 410) else None
    except ValueError:
        return ""
    except (OSError, http.client.HTTPException):
        return None


# What the address or the words of a link say it is for.
LEADS = {
    "contact": r"contact|mailto:|email-protection|tel:|line\.me|lin\.ee|ติดต่อ",
    "support": r"support|\bhelp\b|\bfaq|ช่วยเหลือ|คำถามที่พบบ่อย|line\.me|lin\.ee",
    "docs": r"\bdocs?\b|documentation|\bguide|api-reference|คู่มือ|วิธีใช้",
    "privacy": r"privacy|ความเป็นส่วนตัว|\bpdpa\b",
    "terms": r"\bterms\b|\btos\b|ข้อกำหนด|เงื่อนไข",
    "pricing": r"pricing|\bprices?\b|ราคา|แพ็กเกจ",
    "cta": r"\bstart|sign.?up|register|\btry\b|\bbuy\b|\border\b|\bbook\b|\bhire|download|get started|contact"
    r"|เริ่ม|สมัคร|ทดลอง|ซื้อ|จอง|ดาวน์โหลด|ติดต่อ|ปรึกษา",
    "social": r"(?:linkedin|facebook|instagram|tiktok|threads|youtube|twitter|github)\.(?:com|net)/|//x\.com/",
}
COUNTERS = {
    "Google Analytics": r"googletagmanager\.com|google-analytics\.com",
    "Vercel Analytics": r"/_vercel/insights",
    "PostHog": r"posthog\.(?:com|init)",
    "Plausible": r"plausible\.io",
    "Umami": r"umami\.(?:is|js)",
    "Cloudflare": r"cloudflareinsights\.com",
    "Clarity": r"clarity\.ms",
    "Meta Pixel": r"connect\.facebook\.net",
}


def same_site(url, at):
    return urllib.parse.urlsplit(url).netloc == urllib.parse.urlsplit(at).netloc


def counter(html_text, scripts, at):
    """Which visitor counter a page loads: named in the page, or in its own scripts."""
    for name, words in COUNTERS.items():
        if re.search(words, html_text):
            return ("have", name)
    failed = False
    for src in [
        s for s in (urllib.parse.urljoin(at, x) for x in scripts) if same_site(s, at)
    ][:40]:
        try:
            code = fetch(src)[1].decode("utf-8", "replace")
        except (OSError, ValueError, http.client.HTTPException):
            failed = True
            continue
        for name, words in COUNTERS.items():
            if re.search(words, code):
                return ("have", name)
    return None if failed else ("missing", "ไม่พบโค้ดนับผู้เข้าชมในหน้าแรก")


def site_leads(items, page, html_text, at):
    """What the page's links and words show. A page drawn by its scripts says nothing about what it lacks."""
    out, drawn = {}, page.drawn()
    no = (
        ("unknown", "หน้านี้วาดด้วยสคริปต์ ต้องเปิดดูเอง")
        if drawn
        else ("missing", "ไม่พบในหน้าแรก")
    )
    for item, words in LEADS.items():
        if item not in items:
            continue
        hits = [
            x
            for x in page.links
            if re.search(words, f"{x[0]} {x[1]}", re.IGNORECASE)
            and not to_private(at, x[0])  # a personal account speaks for no site
        ]
        out[item] = no
        for href, text in hits[:4]:
            out[item] = ("have", " ".join((text.strip() or href).split())[:80])
            if item not in ("privacy", "terms") or not href or href.startswith("#"):
                break
            there = reads(urllib.parse.urljoin(at, href))
            if there:
                break
            out[item] = (
                None if there is None else ("missing", f"ลิงก์ {href[:80]} เปิดไม่ได้")
            )
    price = re.search(
        r"(?:฿|THB|\$)\s?\d[\d,]*|\d[\d,]*\s?(?:บาท|฿)", " ".join(page.text)
    )
    if out.get("pricing", ("have",))[0] != "have" and price:
        out["pricing"] = ("have", price[0])
    if "analytics" in items:
        out["analytics"] = counter(html_text, page.scripts, at)
    if "seo" in items:
        lacks = [] if page.canonical else ["canonical"]
        lacks += [] if page.data else ["ข้อมูลโครงสร้าง (JSON-LD)"]
        there = reads(urllib.parse.urljoin(at, "/sitemap.xml"))
        lacks += ["sitemap.xml"] if there is not None and "xml" not in there else []
        if "noindex" in page.meta.get("robots", ""):
            out["seo"] = ("missing", "ตั้งค่าไม่ให้ Google เก็บหน้านี้ (noindex)")
        else:
            out["seo"] = (
                ("missing", "ยังไม่มี " + ", ".join(lacks)) if lacks else ("have", "ครบ")
            )
    return out


def shown_links(page, at):
    """The https links of a page to other addresses, and to its own pages that a visitor can open."""
    out = {}
    for href, _ in page.links:
        try:
            url = urllib.parse.urldefrag(urllib.parse.urljoin(at, href))[0]
        except ValueError:
            continue
        # /cdn-cgi/: Cloudflare's own addresses, which open only from the page
        if (
            href
            and not href.startswith("#")
            and url.startswith("https://")
            and "/cdn-cgi/" not in url
        ):
            out[url] = 1
    return list(out)


def is_address(url):
    try:
        return bool(urllib.parse.urlsplit(url).hostname)
    except ValueError:
        return False


def check_site(p):
    kind, body, at = fetch(web_link(p["url"]))
    if kind != "text/html":
        raise ValueError(f"the page answers with {kind}")
    if len(body) >= PAGE:  # what is not in this part may be in the rest
        raise ValueError("the page is too long to read whole")
    head = Head()
    html_text = body.decode("utf-8", "replace")
    head.feed(html_text)
    at = urllib.parse.urljoin(at, head.base)
    links, drawn = shown_links(head, at), head.drawn()
    whole = True
    for more in p.get("pages", []):  # pages that list our other sites
        try:
            _, body, where = fetch(urllib.parse.urljoin(at, more))
        except Private:
            continue  # left out on purpose; the list of the others is still whole
        except (OSError, ValueError, http.client.HTTPException) as e:
            if getattr(e, "code", 0) not in (404, 410):
                whole = False
            continue
        whole = whole and len(body) < PAGE
        second = Head()
        second.feed(body.decode("utf-8", "replace"))
        where = urllib.parse.urljoin(where, second.base)
        drawn = drawn or second.drawn()
        links += [x for x in shown_links(second, where) if x not in links]
    out = {
        "title": ("have", head.title.strip()[:120])
        if head.title.strip()
        else ("missing", ""),
        "description": ("have", head.meta["description"][:160])
        if head.meta.get("description")
        else ("missing", ""),
        **site_leads(items_of(p), head, html_text, at),
        # Half a list would call the other half missing. A page its scripts draw says nothing.
        **({} if drawn and whole else {LINKS: links if whole else None}),
    }
    icon = urllib.parse.urljoin(at, head.icon or "/favicon.ico")
    if icon.startswith("data:image/"):
        out["icon"] = ("have", "อยู่ในหน้าเว็บเอง")
    else:
        kind = reads(icon)
        out["icon"] = (
            None
            if kind is None
            else ("have", icon)
            if kind.startswith("image/")
            else ("missing", "")
        )
    share = head.meta.get("og:image", "")
    if not share:
        out["share_image"] = ("missing", "ไม่มี og:image")
        return out
    share = urllib.parse.urljoin(at, share)
    kind = reads(share)
    if kind is None:
        out["share_image"] = None
    elif kind == "image/svg+xml":
        out["share_image"] = (
            "missing",
            "เป็น SVG ซึ่ง Facebook, LINE และ X ไม่แสดง ต้องเป็น PNG หรือ JPG",
        )
    elif kind.startswith("image/"):
        out["share_image"] = ("have", share)
    else:
        out["share_image"] = ("missing", "ลิงก์ภาพเปิดไม่ได้")
    return out


GITHUB = """query($u:String!){user(login:$u){bio websiteUrl pinnedItems(first:6){totalCount}
repository(name:$u){isPrivate object(expression:"HEAD:README.md"){... on Blob{byteSize text}}}}}"""
LINKS = "links"  # not an item: the addresses a page shows, for prod_presence_map


def check_github(p):
    user = norm(p["url"]).removeprefix("github.com/")  # another host keeps its dots
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user):
        raise ValueError("url: a user's page, https://github.com/<user>")
    r = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={GITHUB}", "-f", f"u={user}"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    # Without a profile repository gh exits 1, with the rest of the answer in its output.
    u = (json.loads(r.stdout or "{}").get("data") or {}).get("user")
    if not u:
        raise ValueError("gh could not read the profile")
    site = u["websiteUrl"]
    if to_private(p["url"], site):  # no way to our work
        site = ""
    repo = u["repository"] or {}
    size = (repo.get("object") or {}).get("byteSize") or 0
    if repo.get("isPrivate"):  # GitHub does not show it on the profile
        size = 0
    pins = u["pinnedItems"]["totalCount"]
    text = (repo.get("object") or {}).get("text") or "" if size else ""
    # An address may hold a pair of brackets: .../Thing_(product)
    shown = [
        x.rstrip(".,;:")
        for x in re.findall(r"https://(?:[^\s()\"'<>\]]|\([^\s()\"'<>]*\))+", text)
    ]
    return {
        LINKS: list(
            dict.fromkeys(([u["websiteUrl"]] if u["websiteUrl"] else []) + shown)
        ),
        "bio": ("have", u["bio"][:160]) if u["bio"] else ("missing", ""),
        "link": ("have", site) if site else ("missing", ""),
        "readme": ("have", f"{size} bytes") if size else ("missing", ""),
        "pinned": ("have", f"{pins} โปรเจกต์")
        if pins
        else ("missing", "ปักหมุดได้ 6 โปรเจกต์"),
    }


def check_org(p):
    name = norm(p["url"]).removeprefix("github.com/")
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", name):
        raise ValueError("url: an organization's page, https://github.com/<name>")
    r = subprocess.run(
        ["gh", "api", f"orgs/{name}"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if r.returncode:
        raise ValueError("gh could not read the organization")
    o = json.loads(r.stdout)
    site = "" if to_private(p["url"], o.get("blog")) else o.get("blog")
    return {
        "bio": ("have", o["description"][:160])
        if o.get("description")
        else ("missing", ""),
        "link": ("have", site) if site else ("missing", ""),
        "work": ("have", f"{o['public_repos']} repo")
        if o.get("public_repos")
        else ("missing", ""),
        LINKS: [o["blog"]] if str(o.get("blog") or "").startswith("https://") else [],
    }


CHECKS = {
    "website": check_site,
    "saas": check_site,
    "github": check_github,
    "github-org": check_org,
}


def check(names=()):
    """Reads each page first, then writes: a slow page never holds the records."""
    data = load()
    keep_private(data)
    for n in names:
        if profile_of(data, n)["platform"] not in CHECKS:
            fail(f"{n}: its page needs a sign-in or a look; use presence mark")
        if data["profiles"][n].get("purpose") == "personal":
            fail(f"{n} is a personal account: its page is not read")
    todo = {
        n: p
        for n, p in data["profiles"].items()
        if (
            n in names
            if names
            else p["platform"] in CHECKS
            and p.get("url")
            and p.get("purpose") != "personal"
            and p.get("life", data["brands"].get(p["brand"], {}).get("status", "live"))
            == "live"
        )
    }
    found, problems = {}, []

    def read(p):
        try:
            if not p.get("url"):
                raise ValueError("it has no url")
            PRIVATE.update(private_of(load()))  # one may be made personal meanwhile
            if is_private(p["url"], PRIVATE):
                raise Private("a personal account: not opened")
            return CHECKS[p["platform"]](p), ""
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            http.client.HTTPException,
            subprocess.SubprocessError,
        ) as e:
            return None, str(e)[:120]

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for n, (got, why) in zip(todo, pool.map(read, todo.values()), strict=True):
            if got is None:
                problems.append(f"{n}: could not be read, left as it was ({why})")
            else:
                found[n] = (todo[n]["url"], got)
    with hub.locked("presence.lock"):
        data = load()
        for n, (url, got) in found.items():
            p = data["profiles"].get(n)
            if not p or p.get("url") != url or is_private(url, private_of(data)):
                # changed, or made personal, meanwhile
                continue
            links = got.pop(LINKS, ())
            if links == ():
                pass
            elif links is None:
                problems.append(
                    f"{n}: not every page could be read, its links stay as they were"
                )
            else:
                p["out"] = [x for x in links if is_address(x)]
            wanted = asked(p)
            for item, result in got.items():
                if item in items_of(p) and item not in wanted:
                    continue  # not judged on an account of this purpose
                if result is None:
                    problems.append(f"{n}: {item} could not be read, left as it was")
                    continue
                state, note = result
                old = p["items"].get(item, {})
                if old.get("state") == "skip":
                    continue  # the owner said this one is not wanted
                if state == "unknown" and old.get("by") == "look":
                    continue  # the program cannot tell; what somebody saw says more
                looked = old.get("state") == "have" and old.get("by") == "look"
                # Somebody saw it. The program looks for these by their words, so it may only not
                # have found it, unless it says why.
                words = item in LEADS or item in ("analytics", "seo")
                known = state == "missing" and re.search("เปิดไม่ได้|noindex", note)
                if looked and words and not known:
                    continue
                p["items"][item] = {
                    "state": state,
                    "note": note,
                    "at": now(),
                    "by": "check",
                }
        save(data)
    return list(found), problems


# ---------- where an item can come from ----------


def pixels(file):
    try:
        from PIL import Image
    except (
        ImportError
    ):  # prod studio's Python: prod's pictures say their size in the name
        m = re.search(r"_(\d{3,5})x(\d{3,5})$", file.stem)
        return [int(m[1]), int(m[2])] if m else None
    try:
        with Image.open(file) as im:
            return list(im.size)
    except (OSError, ValueError):
        return None


def fits(size, need):
    """ok, small (would be blurry), or "" when the size is not known."""
    if not size or not need:
        return ""
    return "ok" if size[0] >= need[0] and size[1] >= need[1] else "small"


def named(file, kind):
    _, words, endings, _ = TYPES[kind]
    if file.suffix.lower() not in endings:
        return False
    parts = re.split(r"[^a-z0-9]+", file.stem.lower())
    return any(w in parts or file.stem.lower() == w for w in words)


def walk(root, kind, need=None, limit=20):
    """Pictures and files named like this type; with need, also pictures of exactly that size."""
    out = []
    for here, dirs, files in os.walk(root):
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
        )
        for f in sorted(files):
            file = pathlib.Path(here) / f
            if file.is_symlink() or file.suffix.lower() not in TYPES[kind][2]:
                continue
            if named(file, kind) or (need and pixels(file) == list(need)):
                out.append(file)
                if len(out) >= limit:
                    return out
    return out


def is_clone(repo):
    parts = repo.split("/")
    good = all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", x) for x in parts)
    return good and (REPOS / repo / ".git").exists()


def finished_jobs(*projects):
    """The newest finished run of each job of these projects."""
    out = []
    for project in projects:
        for job in hub.project_jobs(project):
            runs = sorted(job.glob("v[0-9][0-9][0-9]*"), reverse=True) or [job]
            for run in runs:
                log = run / "_job.log"
                if log.is_file() and "\ndone in " in "\n" + log.read_text(
                    errors="replace"
                ):
                    out.append(run)
                    break
    return out


def find(data, name, item):
    """Places an item can come from, nearest first; the last one is how to make it."""
    p = profile_of(data, name)
    if item not in items_of(p):
        fail(f"{name} has no item {item!r}: {', '.join(items_of(p))}")
    _, kind, _, need = items_of(p)[item]
    if kind == "text":
        return [
            {"where": "write", "what": "ข้อความ: ร่างให้เจ้าของตรวจ แล้วเจ้าของใส่ในหน้าโปรไฟล์"}
        ]
    brand = data["brands"].get(p["brand"], {})
    # A registered file is offered by its own record only, whatever type or brand that has.
    out, known = [], {a["source"] for a in data["assets"].values()}
    mine = [
        (i, a)
        for i, a in data["assets"].items()
        if a["brand"] == p["brand"] and a["type"] == kind
    ]
    for i, a in sorted(mine, key=lambda x: (not ready(x[1]), x[0])):
        now_is = file_state(i, a)
        if a["visibility"] in ("private", "restricted") or now_is == "gone":
            continue
        if now_is and any(
            b["source"] == a["source"] and not file_state(j, b) for j, b in mine
        ):
            continue  # registered again since
        out.append(
            {
                "where": now_is or ("ready" if ready(a) else "asset"),
                "what": a["source"],
                "asset": i[:12],
                "size": a.get("size"),
                "fit": fits(a.get("size"), need),
            }
        )
    places = []
    if brand.get("kit"):
        places.append(("kit", hub.ROOT / "brand" / brand["kit"]))
    # The brand is in it, so that a profile given to another brand leaves its old pictures behind.
    tag = hashlib.sha256(f"{p['brand']}/{name}".encode()).hexdigest()[:6]
    project = f"presence-{name}-{tag}".replace("_", "-")
    places += [("job", j) for j in finished_jobs(p["brand"], project)]
    places += [("repo", REPOS / r) for r in brand.get("repos", []) if is_clone(r)]
    for where, root in places:
        # A job names its files after what went in. A size alone does not make a picture a portrait.
        exact = need if where == "job" and TYPES[kind][3] else None
        for f in walk(root, kind, exact) if root.is_dir() else []:
            try:
                registered = digest(f) in data["assets"]
            except OSError:  # not ours to read
                continue
            if str(f.resolve()) not in known and not registered:
                size = pixels(f)
                out.append(
                    {
                        "where": where,
                        "what": str(f),
                        "size": size,
                        "fit": fits(size, need),
                    }
                )
    make = TYPES[kind][3]
    if not make:
        out.append({"where": "owner", "what": "ต้องได้ไฟล์จริงจากเจ้าของ ไม่ให้ AI สร้างแทน"})
        return out
    make = make.format(p=project, size=f"{need[0]}x{need[1]}" if need else "post")
    if not (hub.ROOT / "inbox" / project).is_dir():
        make = f"prod push {project} <ไฟล์ตั้งต้น> แล้ว {make}"
    out.append({"where": "make", "what": make})
    return out


WHERE = {
    "ready": "พร้อมใช้",
    "asset": "มีในทะเบียน รออนุมัติ",
    "changed": "ไฟล์ถูกแก้หลังลงทะเบียน ต้องลงใหม่",
    "kit": "ชุดแบรนด์",
    "job": "งานที่ผลิตแล้ว",
    "repo": "ใน repo",
    "make": "สร้างใหม่",
    "owner": "ขอจากเจ้าของ",
    "write": "เขียน",
}


def place_line(c):
    size = f" {c['size'][0]}x{c['size'][1]}" if c.get("size") else ""
    small = " (เล็กเกินไป)" if c.get("fit") == "small" else ""
    asset = f" [{c['asset']}]" if c.get("asset") else ""
    return f"{WHERE[c['where']]}: {c['what']}{size}{small}{asset}"


# ---------- assets ----------


def ready(a):
    return a.get("approved") and a["visibility"] == "public"


def digest(file):
    with open(file, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def file_state(key, a):
    """ "" while a local file is the one registered (its id is its sha256), else changed or gone."""
    if not a["source"].startswith("/"):
        return ""
    try:
        return "" if digest(a["source"]) == key else "changed"
    except OSError:
        return "gone"


def asset_id(data, start):
    hits = [i for i in data["assets"] if i.startswith(start)] if len(start) >= 6 else []
    if len(hits) != 1:
        fail(
            f"{'no' if not hits else 'more than one'} asset starts with {start!r} (6 characters or more)"
        )
    return hits[0]


def asset_add(source, words):
    v = pairs(words, ("type", "brand", "visibility", "rights", "from", "title"))
    if v.get("type") not in TYPES or v.get("type") == "text":
        fail(f"type= one of {', '.join(t for t in TYPES if t != 'text')}")
    if v.setdefault("visibility", "internal") not in VISIBILITY:
        fail(f"visibility= one of {', '.join(VISIBILITY)}")
    size = None
    if re.fullmatch(r"drive:[A-Za-z0-9_-]{10,100}", source):
        key = hashlib.sha256(source.encode()).hexdigest()
    elif source.startswith("https://"):
        key = hashlib.sha256(web_link(source).encode()).hexdigest()
    else:
        file = pathlib.Path(source).expanduser().resolve()
        if not file.is_file():
            fail(f"no file {source}")
        key = digest(file)
        source, size = str(file), pixels(file)
    with hub.locked("presence.lock"):
        data = load()
        if v.get("brand") not in data["brands"]:
            fail(
                f"brand= one of {', '.join(sorted(data['brands'])) or '(none yet: presence brand <name>)'}"
            )
        if key in data["assets"]:
            fail(f"already there as {key[:12]}")
        parent = asset_id(data, v["from"]) if v.get("from") else ""
        if parent and data["assets"][parent]["brand"] != v["brand"]:
            fail("from= is an asset of another brand")
        data["assets"][key] = {
            "source": source,
            "type": v["type"],
            "brand": v["brand"],
            "visibility": v["visibility"],
            "rights": v.get("rights", ""),
            "title": v.get("title", ""),
            "from": parent,
            "size": size,
            "approved": "",
            "added": now(),
        }
        save(data)
    return key


def asset_approve(start, words):
    v = pairs(words, ("visibility", "rights"))
    with hub.locked("presence.lock"):
        data = load()
        key = asset_id(data, start)
        a = data["assets"][key]
        if file_state(key, a):
            fail(
                "the file is not the one registered any more: presence asset add it again"
            )
        a.update(v)
        if a["visibility"] not in VISIBILITY:
            fail(f"visibility= one of {', '.join(VISIBILITY)}")
        if a["visibility"] == "public" and not a["rights"]:
            fail(
                "rights= first: who made it and may we use it (own, client-approved, licence name ...)"
            )
        a["approved"] = now()
        save(data)
    hub.audit("asset", asset=key[:12], brand=a["brand"], visibility=a["visibility"])
    return key


# ---------- the command ----------


def change_brand(name, words):
    if not NAME.fullmatch(name):
        fail("brand: small letters, digits, . _ -")
    v = pairs(
        words, ("title", "kit", "repos", "kind", "status", "parent", "site", "group")
    )
    import prod_presence_map as whole

    if v.get("kind", "brand") not in whole.KINDS:
        fail(f"kind= one of {', '.join(whole.KINDS)}")
    if v.get("status", "live") not in whole.LIFE:
        fail(f"status= one of {', '.join(whole.LIFE)}")
    if v.get("kit") and not NAME.fullmatch(v["kit"]):
        fail("kit= a name from prod brand")
    if "repos" in v:
        v["repos"] = [r for r in v["repos"].split(",") if r]
        for r in v["repos"]:
            if not is_clone(r):
                fail(f"repos: a repository's own folder under {REPOS}, not {r!r}")
    with hub.locked("presence.lock"):
        data = load()
        data["brands"].setdefault(name, {"title": name}).update(v)
        save(data)


def add_profile(name, words):
    if not NAME.fullmatch(name):
        fail("profile: small letters, digits, . _ -")
    v = pairs(words, ("platform", "brand", "url", "account", "title", "life", "pages"))
    if "pages" in v:
        v["pages"] = [x for x in v["pages"].split(",") if x.startswith("/")]
    if v.get("url"):
        web_link(v["url"])
    with hub.locked("presence.lock"):
        data = load()
        p = data["profiles"].get(name, {"items": {}})
        if p.get("platform") and v.get("platform", p["platform"]) != p["platform"]:
            fail(f"{name} is on {p['platform']}; add another profile instead")
        if p.get("url") and v.get("url", p["url"]) != p["url"]:
            p["items"] = {}  # what was seen on the old page says nothing of the new one
            p.pop("own", None)
            p.pop("out", None)
        p.update(v)
        if "life" in v:
            p.pop(
                "life_by", None
            )  # a person set it; prod_presence_map's sync leaves it
        if p.get("platform") not in PLATFORMS:
            fail(f"platform= one of {', '.join(PLATFORMS)}")
        if p.get("brand") not in data["brands"]:
            fail(
                f"brand= one of {', '.join(sorted(data['brands'])) or '(none yet: presence brand <name>)'}"
            )
        data["profiles"][name] = p
        save(data)


def mark(name, words):
    notes = [w[5:] for w in words if w.startswith("note=")]
    with hub.locked("presence.lock"):
        data = load()
        p = profile_of(data, name)
        v = pairs([w for w in words if not w.startswith("note=")], tuple(items_of(p)))
        if not v:
            fail("nothing to mark: <item>=have|missing|skip|unknown")
        for item, state in v.items():
            if state not in STATES:
                fail(f"{item}= one of {', '.join(STATES)}")
            p["items"][item] = {
                "state": state,
                "note": notes[-1] if notes else "",
                "at": now(),
                "by": "look",
            }
        save(data)


def print_audit(rows):
    if not rows:
        print("no profiles yet: presence brand <name>, then presence add <profile> ...")
    for r in rows:
        if r["purpose"] in UNSCORED:
            print(f"{r['profile']}  {PURPOSES[r['purpose']]}: ไม่ให้คะแนน")
            continue
        score = "ยังไม่ได้ตรวจ" if r["score"] is None else f"{r['score']}%"
        old = "  ผลเก่าเกิน 90 วัน" if r["stale"] else ""
        print(f"{r['profile']}  {score}  (ตรวจแล้ว {r['seen']}/{r['of']}){old}")
        if r["missing"]:
            print(f"    ขาด: {labels(r, r['missing'])}")
        if r["unknown"] and r["seen"]:
            print(f"    ยังไม่ได้ดู: {labels(r, r['unknown'])}")


def cli(argv):
    import prod_presence_map as whole

    ap = argparse.ArgumentParser(
        prog="prod-ai presence",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "cmd",
        nargs="?",
        default="audit",
        choices=(
            "audit",
            "show",
            "brand",
            "add",
            "mark",
            "check",
            "find",
            "asset",
            "platforms",
            *whole.COMMANDS,
        ),
    )
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)
    rest, least = (
        a.rest,
        {
            "show": 1,
            "brand": 1,
            "add": 1,
            "mark": 2,
            "find": 1,
            "asset": 1,
            **whole.COMMANDS,
        },
    )
    if len(rest) < least.get(a.cmd, 0):
        fail(f"presence {a.cmd}: more words needed, see prod-ai presence --help")
    if a.cmd in whole.COMMANDS:
        whole.run(a.cmd, rest, a.json, a.dry_run, a.all)
    elif a.cmd == "audit":
        rows = audits(load())
        print(
            json.dumps(rows, ensure_ascii=False, indent=1)
        ) if a.json else print_audit(rows)
    elif a.cmd == "show":
        r = audit(profile_of(load(), rest[0]))
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
            return
        print_audit([{"profile": rest[0], **r}])
        for i in r["items"]:
            print(
                f"  {MARK[i['state'] if i['asked'] else 'skip']} {i['item']:<15} {i['label']}{'  ' + i['note'] if i['note'] else ''}"
            )
    elif a.cmd == "brand":
        change_brand(rest[0], rest[1:])
        print(f"brand {rest[0]} saved")
    elif a.cmd == "add":
        add_profile(rest[0], rest[1:])
        print(f"profile {rest[0]} saved")
    elif a.cmd == "mark":
        mark(rest[0], rest[1:])
        print(f"{rest[0]} marked")
    elif a.cmd == "check":
        done, problems = check(tuple(rest))
        print(f"read: {', '.join(done) or 'nothing'}")
        for x in problems:
            print(x)
        if problems:
            raise SystemExit(1)
    elif a.cmd == "find":
        data = load()
        items = rest[1:] or audit(profile_of(data, rest[0]))["missing"]
        got = {i: find(data, rest[0], i) for i in items}
        if a.json:
            print(json.dumps(got, ensure_ascii=False, indent=1))
            return
        for i, places in got.items():
            print(f"{i}:")
            for c in places:
                print(f"  {place_line(c)}")
        if not got:
            print("nothing is marked missing")
    elif a.cmd == "platforms":
        for k, (title, items) in PLATFORMS.items():
            print(f"{k}  {title}: {', '.join(items)}")
    elif rest[0] == "add" and len(rest) >= 2:
        key = asset_add(rest[1], rest[2:])
        print(
            f"asset {key[:12]} added; not used anywhere until: presence asset approve {key[:12]} "
            f"visibility=public rights={shlex.quote('...')}"
        )
    elif rest[0] == "approve" and len(rest) >= 2:
        print(f"asset {asset_approve(rest[1], rest[2:])[:12]} approved")
    elif rest[0] == "list":
        data = load()
        if a.json:
            print(json.dumps(data["assets"], ensure_ascii=False, indent=1))
            return
        for i, x in data["assets"].items():
            size = f" {x['size'][0]}x{x['size'][1]}" if x.get("size") else ""
            print(
                f"{i[:12]}  {x['brand']}  {x['type']}  {x['visibility']}"
                f"  {'approved' if x['approved'] else 'not approved'}{size}  {x['source']}"
            )
        if not data["assets"]:
            print("no assets yet")
    else:
        fail("presence asset add <file|link|drive:ID> ... | approve <asset> ... | list")
