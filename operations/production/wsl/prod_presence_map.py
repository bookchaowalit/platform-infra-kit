"""The whole of our presence: which brands, products and sites there are, whose each account is, what
links to what, which places we do not use yet, and which piece of work closes each gap.
Commands of `prod-ai presence` (prod_presence.py):

  sync [--dry-run]            register what the hub registry lists: every live site and customer-facing system
  import <file.json>          brands, profiles, opportunities; adds only, what is there stays as it is
  system <id> product=<brand>|internal   say what a system in the registry is
  own <profile> status=verified|claimed|unverified|not-ours evidence=.. [connection=..] [responsible=..]
  purpose <profile>[,<profile>] personal|artistic|academic|professional|commercial|none
                              what an account is for: a personal one is left alone, an art or academic
                              one is never asked for posts, a full profile or links; none takes it off
  connect <brand>[,<brand>] <part>=have|missing|skip     crm, funnel, revenue, support ...
  links [--all]               open every link our pages show; says which are dead
  graph [<brand>] [--json]    what should link to what, and whether it does
  map <brand> [--json]        everything about one brand: pages, owner, gaps, links
  opps [--json] | opp <id> state=.. [note=..]            places we do not use yet, best first
  gaps [--json] | task <group> <number>                  work to do, by group, and the task of each group
  metrics [--json]            completeness, connectivity, ownership, opportunity and task coverage
  updates [run|matrix] [--json]   what the platforms announce, from their own pages (prod_updates.py)
  watch                       sync, check, links, gaps, updates; tells the phone only what is new

An account is never called ours because a name matches: status says verified (signed in, our own domain,
or links both ways), claimed (only our side says so) or unverified. A link that a site refuses to show
to a program (403, 429, 999) is unknown, never dead.
"""

import collections
import concurrent.futures
import datetime as dt
import http.client
import json
import os
import pathlib
import re
import socket
import subprocess
import threading
import urllib.error
import urllib.parse

import prod_hub as hub
import prod_presence as pr

fail = hub.fail
HUB = pathlib.Path(
    os.environ.get("PROD_HUB", str(pathlib.Path.home() / "code/bookchaowalit-empire"))
)
REGISTRIES = "repository-catalog/registries"
KINDS = {
    "person": "ตัวบุคคล",
    "organization": "องค์กร",
    "brand": "แบรนด์",
    "saas": "SaaS",
    "product": "เว็บ/เครื่องมือ",
    "service": "บริการ",
    "agency": "เว็บเอเจนซี",
    "goods": "สินค้าดิจิทัล",
}
LIFE = {
    "live": "ใช้งาน",
    "planned": "ยังไม่เปิด",
    "paused": "พักไว้",
    "retired": "เลิกแล้ว",
}
OWN = {
    "verified": "ยืนยันแล้วว่าเป็นของเรา",
    "claimed": "ฝั่งเราอ้างว่าเป็นของเรา",
    "unverified": "ยังไม่ยืนยัน",
    "not-ours": "ไม่ใช่ของเรา",
}
CONNECTION = {
    "connected": "เชื่อมแล้ว",
    "not-connected": "ยังไม่เชื่อม",
    "none": "ไม่ต้องเชื่อม",
}
STATUS = {
    "complete": "ครบ",
    "incomplete": "ไม่ครบ",
    "missing": "ไม่มี",
    "not-connected": "ไม่เชื่อมต่อ",
    "outdated": "ข้อมูลเก่า",
    "duplicate": "ซ้ำ",
    "unverified": "ยังไม่ยืนยันเจ้าของ",
    "not-applicable": "ไม่ใช้",
}
# What a brand is joined to beyond its own pages: (Thai name, kinds that need it)
PARTS = {
    "platform": (
        "ทะเบียนกลาง",
        (
            "person",
            "organization",
            "brand",
            "saas",
            "product",
            "service",
            "agency",
            "goods",
        ),
    ),
    "monitoring": ("ระบบเฝ้าดู", ("person", "saas", "product", "agency")),
    "crm": ("CRM", ("person", "saas", "service", "agency")),
    "funnel": ("เส้นทางจากคอนเทนต์ไปหาลูกค้า", ("person", "saas", "service")),
    "revenue": ("ช่องทางรับเงิน", ("person", "saas", "service", "goods")),
}
OPP_STATES = {
    "new": "ยังไม่ตัดสิน",
    "approval": "รอเจ้าของอนุมัติ",
    "planned": "จะทำ",
    "using": "ใช้แล้ว",
    "later": "ไว้ก่อน",
    "rejected": "ไม่เอา",
}
# 5 is the good end of every column: cheap, easy and safe score high.
OPP_WEIGHTS = {
    "revenue": 30,
    "audience": 20,
    "impact": 20,
    "cost": 10,
    "effort": 10,
    "risk": 10,
}
EDGE = {
    "ok": "เชื่อมแล้ว",
    "missing": "ยังไม่เชื่อม",
    "broken": "ลิงก์เสีย",
    "unknown": "ยังไม่รู้",
}
LINKS_A_RUN = 250
LINK_DAYS = 6
LINK_WAIT = 30
# The name does not exist, or has no address. EAI_AGAIN (no answer now) is not one of them.
NO_NAME = {socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME)}


# ---------- addresses ----------

HOSTS = {
    "linkedin.com": "linkedin",
    "github.com": "github",
    "facebook.com": "facebook",
    "instagram.com": "instagram",
    "tiktok.com": "tiktok",
    "threads.com": "threads",
    "x.com": "x",
    "youtube.com": "youtube",
    "fastwork.co": "fastwork",
    "upwork.com": "upwork",
    "fiverr.com": "fiverr",
    "contra.com": "contra",
    "dev.to": "devto",
    "medium.com": "medium",
    "huggingface.co": "huggingface",
    "line.me": "line",
    "etsy.com": "etsy",
    "pinterest.com": "pinterest",
    "hub.docker.com": "dockerhub",
    "gitlab.com": "gitlab",
}
norm = pr.norm


def host_of(url):
    return norm(url).split("/")[0].split("?")[0]


def platform_of(url):
    host = host_of(url)
    if host.endswith(".line.me"):
        host = "line.me"
    return HOSTS.get(host, "")


def account_like(url):
    """An address of a profile, not a share button, a post or a repository."""
    path = urllib.parse.urlsplit(url).path.strip("/")
    first = path.split("/")[0].lower()
    if not path or first in (
        "sharer",
        "sharer.php",
        "share",
        "sharearticle",
        "intent",
        "dialog",
        "home",
        "login",
        "signup",
        "hashtag",
        "search",
        "watch",
        "embed",
        "features",
        "pricing",
        "about",
    ):
        return False
    where = platform_of(url)
    if where in (
        "github",
        "gitlab",
        "huggingface",
        "devto",
        "medium",
        "x",
        "instagram",
    ):
        return path.count("/") == 0
    return where != "youtube" or first.startswith("@") or first in ("channel", "c")


# ---------- the records ----------


def load():
    data = pr.load()
    for key in ("opportunities", "links", "systems", "tasks"):
        data.setdefault(key, {})
    return data


def life(data, p):
    """live, planned, paused or retired: the profile's own word, else its brand's."""
    return p.get("life") or data["brands"].get(p["brand"], {}).get("status", "live")


def live(data):
    """Profiles that count: in use, ours or not known not to be, and not the owner's private life."""
    private = pr.private_of(data)  # also of a second profile with the same address
    return {
        n: p
        for n, p in data["profiles"].items()
        if life(data, p) == "live"
        and not (p.get("url") and pr.is_private(p["url"], private))
        and p.get("own", {}).get("status") != "not-ours"
        and not p.get("duplicate_of")
        and p.get("purpose") != "personal"
    }


def ownership(p):
    return p.get("own", {}).get("status", "unverified")


def connection(p):
    if p["platform"] in pr.SITES:
        return "none"
    return p.get("own", {}).get("connection", "not-connected")


def main_site(data, brand):
    """The page a brand's other pages should point to."""
    mine = {
        n: p
        for n, p in live(data).items()
        if p["brand"] == brand and p["platform"] in pr.SITES and p.get("url")
    }
    want = data["brands"].get(brand, {}).get("site") or brand
    return want if want in mine else next(iter(sorted(mine)), "")


def item_status(state, stale=False):
    if state == "have":
        return "outdated" if stale else "complete"
    return {"missing": "missing", "skip": "not-applicable"}.get(state, "unverified")


def status(data, name, edges=None):
    """One word for a profile, the first that applies."""
    p = data["profiles"][name]
    row = pr.audit(p)
    if (
        life(data, p) != "live"
        or ownership(p) == "not-ours"
        or p.get("purpose") == "personal"
    ):
        return "not-applicable"
    if p.get("duplicate_of"):
        return "duplicate"
    if p.get("exists") == "no":
        return "missing"
    if ownership(p) == "unverified":
        return "unverified"
    if row["stale"]:
        return "outdated"
    if row["missing"] or row["unknown"]:
        return "incomplete"
    mine = [
        e
        for e in (graph(data) if edges is None else edges)
        if e["from"] == name and e["state"] in ("missing", "broken")
    ]
    return "not-connected" if mine else "complete"


# ---------- what the registry lists ----------


def registry(name):
    """A registry of the hub as its main branch has it, whatever branch the folder is on."""
    import yaml

    r = subprocess.run(
        ["git", "-C", str(HUB), "show", f"origin/main:{REGISTRIES}/{name}"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if r.returncode:
        fail(f"cannot read {name} of the hub at {HUB}: {r.stderr.strip()[:200]}")
    return yaml.safe_load(r.stdout)


def slug(host, root):
    """shop.example.com -> shop; law.agency.example.com -> agency-law; the root itself -> website."""
    if host == root:
        return "website"
    left = (
        host.removesuffix("." + root)
        if host.endswith("." + root)
        else host.split(".")[0]
    )
    return "-".join(reversed(left.split(".")))


def clone_of(repo):
    """The folder of owner/name below repositories/github, or ""."""
    owner, _, name = (repo or "").partition("/")
    base = pr.REPOS / owner
    if not name or not base.is_dir():
        return ""
    for at in (
        sorted(base.glob(f"*/*/{name}"))
        + sorted(base.glob(f"*/{name}"))
        + sorted(base.glob(f"*/*/*/{name}"))
    ):
        rel = str(at.relative_to(pr.REPOS))
        if pr.is_clone(rel):
            return rel
    return ""


def addresses(entry):
    """The https addresses of a coverage entry, its website before its backend."""
    both = [*(entry.get("frontend_urls") or []), entry.get("url") or ""]
    return list(dict.fromkeys(u for u in both if u.startswith("https://")))


def listed(data, sites, systems, coverage=()):
    """(brands, profiles, systems nobody has classified) the registry says there are."""
    root = data.get("root", "")
    owner = data.get("owner", "")
    known = {norm(p["url"]): n for n, p in data["profiles"].items() if p.get("url")}
    brands, profiles, open_ = {}, {}, []

    def add(url, repo, name="", kind="product", title=""):
        host = host_of(url)
        ours = bool(root) and (host == root or host.endswith("." + root))
        n = known.get(norm(url)) or name or slug(host, root)
        old = data["profiles"].get(n) or profiles.get(n, {})
        same = not old.get("url") or norm(old["url"]) == norm(url)
        if not same and not name:  # another site has this short name
            n, old, same = host.replace(".", "-"), {}, True
        brand = old.get("brand") or (owner if n == "website" else n)
        if brand not in data["brands"] and brand not in brands:
            sector = n.startswith("agency-")
            brands[brand] = {
                "title": title or n,
                "kind": "agency" if sector or n == "agency" else kind,
                "status": "live",
                "parent": "agency" if sector else owner,
                "repos": [c] if (c := clone_of(repo)) else [],
                "group": repo,
                "connect": {
                    "platform": {"state": "have", "note": "ทะเบียนระบบ", "at": pr.now()}
                },
            }
        if not old:
            profiles[n] = {
                "platform": "saas" if kind == "saas" else "website",
                "brand": brand,
                "url": url,
                "items": {},
            }
        if not same:  # one more address of a product whose page we have
            profiles.setdefault(n, {}).setdefault("also", []).append(url)
        elif old.get("own", {}).get("by") != "look":
            where = "โดเมนของเรา" if ours else "ที่อยู่ที่ทะเบียนระบุ"
            profiles.setdefault(n, {})["own"] = {
                "status": "verified",
                "evidence": f"อยู่ในทะเบียนระบบ ({repo}) และรันบน{where}",
                "by": "sync",
            }

    for s in sites:
        if not switched_off(s) and s.get("url"):
            add(s["url"], s.get("repository", ""))
    for s in systems:
        if s.get("status") != "online" or not str(s.get("url") or "").startswith(
            "https://"
        ):
            continue
        said = data["systems"].get(s["id"], "")
        if said.startswith("product:"):
            repo = (s.get("repo") or {}).get("name", "")
            add(s["url"], repo, said.split(":", 1)[1], "saas", s.get("name", ""))
        elif not said and s.get("kind") in ("service", "web"):
            open_.append(s["id"])
    # A site with no Vercel line and no system of its own is still in the coverage registry.
    seen = {norm(s["url"]) for s in sites if s.get("url")} | {
        norm(u)
        for p in (*data["profiles"].values(), *profiles.values())
        for u in (p.get("url"), *(p.get("also") or []))
        if u
    }
    built = {s["repository"] for s in sites if s.get("repository")}
    for c in coverage:
        places = addresses(c)
        if (
            c.get("status") != "live"
            or c.get("kind") not in ("product", "lab", "showcase")
            or not places
            or c.get("repo") in built
            or norm(places[0]) in seen
        ):
            continue
        seen.add(norm(places[0]))
        said = data["systems"].get(c["id"], "")
        if said.startswith("product:"):
            n = said.split(":", 1)[1]
            kind = data["brands"].get(n, {}).get("kind", "product")
            add(places[0], c.get("repo", ""), n, kind, c.get("name", ""))
        elif not said and c["id"] not in open_:
            open_.append(c["id"])
    return brands, profiles, open_


def merge(data, brands, profiles, opportunities=None, renew=False):
    before = pr.private_of(data)
    new = merged(data, brands, profiles, opportunities, renew)
    settle(data, before)
    return new


def merged(data, brands, profiles, opportunities, renew):
    """Adds what is not there. A value somebody set stays; only `sync` renews its own evidence."""
    new = []
    for n, b in brands.items():
        if not pr.NAME.fullmatch(n):
            fail(f"brand {n!r}: small letters, digits, . _ -")
        if b.get("kind", "brand") not in KINDS or b.get("status", "live") not in LIFE:
            fail(f"brand {n}: kind= {', '.join(KINDS)}; status= {', '.join(LIFE)}")
        old = data["brands"].get(n)
        if old is None:
            new.append(f"brand {n}")
        data["brands"][n] = {"title": n, **b, **(old or {})}
    for n, p in profiles.items():
        if not pr.NAME.fullmatch(n):
            fail(f"profile {n!r}: small letters, digits, . _ -")
        old = data["profiles"].get(n)
        if old is None:
            if (
                p.get("platform") not in pr.PLATFORMS
                or p.get("brand") not in data["brands"]
            ):
                fail(f"profile {n}: unknown platform or brand")
            if p.get("url"):
                pr.web_link(p["url"])
            new.append(f"profile {n}")
            data["profiles"][n] = {"items": {}, **p}
        else:
            for k, v in p.items():
                if k == "own" and renew and old.get("own", {}).get("by") == "sync":
                    if {**v, "at": ""} != {**old["own"], "at": ""}:
                        old["own"] = v
                elif k == "also":
                    old["also"] = sorted({*(old.get("also") or []), *v})
                elif k != "items":
                    old.setdefault(k, v)
        if (
            "purpose" in p
        ):  # what the file says, also when the value kept is another one
            allowed(n, data["profiles"][n], p["purpose"])
        fields = p.get("disciplines", [])
        if not isinstance(fields, list) or not all(isinstance(x, str) for x in fields):
            fail(f"profile {n}: disciplines is a list of names")
        if fields:
            import prod_works

            prod_works.known(fields)
        own = data["profiles"][n].get("own")
        if own is not None:
            if own.get("status") not in OWN or not own.get("evidence"):
                fail(f"profile {n}: own needs a status ({', '.join(OWN)}) and evidence")
            own.setdefault("at", pr.now())
            own.setdefault("by", "look")
    for n, o in (opportunities or {}).items():
        if n not in data["opportunities"]:
            new.append(f"opportunity {n}")
            data["opportunities"][n] = {"state": "new", **o}
    return new


def change(action, work):
    """Runs work(data) on the records under the lock and leaves a line in the audit trail."""
    with hub.locked("presence.lock"):
        data = load()
        said = work(data)
        pr.save(data)
    if said:
        hub.audit("presence", action=action, what=str(said)[:300])
    return said


def switched_off(site):
    """The hub writes a sentence there; a note that a site is active or answers again is not an end."""
    return bool(
        re.match(r"archived|paused|redirect only", str(site.get("status") or ""))
    )


def sync(dry=False):
    subprocess.run(
        ["git", "-C", str(HUB), "fetch", "-q", "origin", "main"],
        timeout=120,
        check=False,
        capture_output=True,
    )
    sites = registry("vercel-projects.yaml")["projects"]
    systems = registry("online-systems.yaml")["systems"]
    book = registry("interface-coverage.yaml") or {}
    extra = (book.get("authored") or {}).get("static_sweep_extra") or []
    coverage = [
        *book.get("inventory", []),
        *(  # sites it knows by address only
            {
                "id": host_of(e["url"]).replace(".", "-"),
                "url": e["url"],
                "status": "live",
                "kind": "product",
            }
            for e in extra
        ),
    ]
    if not load().get("root"):
        fail(
            "first say which domain is ours: presence import a file with root and owner"
        )
    left = []

    def work(data):
        brands, profiles, open_ = listed(data, sites, systems, coverage)
        left.extend(open_)
        data["unclassified"] = open_
        gone = {norm(s["url"]) for s in sites if switched_off(s) and s.get("url")}
        ended = {
            norm(u)
            for c in coverage
            if str(c.get("status")) in ("archived", "retired")
            for u in addresses(c)
        }
        on = [s for s in systems if s.get("status") == "online"]
        running = {norm(s["url"]) for s in (*sites, *on) if s.get("url")}
        alive = {
            norm(u) for c in coverage if c.get("status") == "live" for u in addresses(c)
        }
        gone |= ended - running - alive
        for p in data["profiles"].values():
            places = [p["url"], *(p.get("also") or [])] if p.get("url") else []
            is_gone = bool(places) and all(norm(u) in gone for u in places)
            if is_gone and "life" not in p:
                p.update(life="retired", life_by="sync")
            elif (
                not is_gone and p.get("life_by") == "sync" and p["life"] == "retired"
            ):  # it came back
                p.pop("life")
                p.pop("life_by")
        return merge(data, brands, profiles, renew=True)

    if dry:
        return work(load()), left
    return change("sync", work), left


def import_file(file):
    got = json.loads(pathlib.Path(file).read_text())

    def work(data):
        for key in ("root", "owner"):
            if got.get(key):
                data.setdefault(key, got[key])
        for k, v in got.get("systems", {}).items():
            data["systems"].setdefault(k, v)
        return merge(
            data,
            got.get("brands", {}),
            got.get("profiles", {}),
            got.get("opportunities"),
        )

    return change("import", work)


def own(name, words):
    v = pr.pairs(
        words,
        (
            "status",
            "evidence",
            "connection",
            "responsible",
            "type",
            "product",
            "exists",
        ),
    )

    def work(data):
        p = pr.profile_of(data, name)
        o = dict(p.get("own", {}))
        for k in ("status", "evidence", "connection"):
            if k in v:
                o[k] = v[k]
        if o.get("status") not in OWN:
            fail(f"status= one of {', '.join(OWN)}")
        if o.get("connection", "none") not in CONNECTION:
            fail(f"connection= one of {', '.join(CONNECTION)}")
        if not o.get("evidence"):
            fail("evidence= what shows it; the same name is not evidence")
        p["own"] = {**o, "at": pr.now(), "by": "look"}
        for k in ("responsible", "type", "product", "exists"):
            if k in v:
                p[k] = v[k]
        return f"{name}: {o['status']} ({o['evidence']})"

    return change("own", work)


def allowed(name, p, purpose):
    if not isinstance(purpose, str) or purpose not in pr.PURPOSES:
        fail(f"{name}: purpose is one of {', '.join(pr.PURPOSES)}, or none")
    if purpose in pr.UNSCORED and p["platform"] in pr.SITES:
        fail(f"{name} is a site of ours, which is judged as a site")


def settle(data, before):
    """After purposes changed: what was found because of a personal account, or in spite of it, is not known."""
    private = pr.private_of(data)
    new, gone = private - before, before - private

    def about(url, those):
        return str(url).startswith("https://") and pr.to_private_in(url, those)

    if gone:  # where a link led to such an account is looked at again
        data["links"] = {
            u: x for u, x in data["links"].items() if not about(x.get("to", ""), gone)
        }
    for p in data["profiles"].values() if new else ():
        shows = any(about(u, new) for u in p.get("out", []))
        # A check may have written the words of the link in place of its address.
        p["items"] = {
            k: x
            for k, x in p.get("items", {}).items()
            if not about(x.get("note", ""), new)
            and not (
                shows and x.get("by") == "check" and (k == "link" or k in pr.LEADS)
            )
        }


def set_purpose(names, purpose):

    def work(data):
        before = pr.private_of(data)
        for n in names.split(","):
            p = pr.profile_of(data, n)
            if purpose == "none":
                p.pop("purpose", None)
            else:
                allowed(n, p, purpose)
                p["purpose"] = purpose
        settle(data, before)
        return f"{names}: {purpose}"

    return change("purpose", work)


def connect(names, words):
    """names: one brand, or several with commas between them."""
    notes = [w[5:] for w in words if w.startswith("note=")]
    v = pr.pairs([w for w in words if not w.startswith("note=")], tuple(PARTS))

    def work(data):
        for brand in names.split(","):
            if brand not in data["brands"]:
                fail(f"no brand {brand!r}")
            for k, state in v.items():
                if state not in ("have", "missing", "skip"):
                    fail(f"{k}= have, missing or skip")
                data["brands"][brand].setdefault("connect", {})[k] = {
                    "state": state,
                    "note": notes[-1] if notes else "",
                    "at": pr.now(),
                }
        return f"{names}: {v}"

    return change("connect", work)


# ---------- links ----------


PRIVATE_END = "ไปที่บัญชีส่วนตัว ไม่ได้เปิดดู"


def open_link(url):
    """ok, broken or unknown, why, and the personal account it led to. Only an answer that says "not here"
    makes a link broken."""
    try:
        pr.PRIVATE.update(pr.private_of(load()))  # one may be made personal meanwhile
        pr.fetch(url, 20_000)
        return "ok", ""
    except pr.Private as e:  # it answered, by sending us on to a personal account
        return "ok", PRIVATE_END, getattr(e, "url", "")
    except urllib.error.HTTPError as e:
        e.close()
        return ("broken" if e.code in (404, 410) else "unknown"), f"ตอบ {e.code}"
    except ValueError as e:
        return "unknown", str(e)[:80]
    except (OSError, http.client.HTTPException) as e:
        why = getattr(e, "reason", e)
        if isinstance(why, socket.gaierror) and why.errno in NO_NAME:
            return "broken", "ไม่มีชื่อเว็บนี้แล้ว"
        return "unknown", str(why)[:80]


def shown(data):
    """{address: profiles that show it} over the pages that are in use. A personal page is not opened from here."""
    private = pr.private_of(data)
    out = collections.defaultdict(list)
    for n, p in live(data).items():
        if p.get("exists") == "no":
            continue  # a page that is gone shows nothing
        for url in p.get("out", []):
            if not pr.is_private(url, private):
                out[url].append(n)
    return out


def open_in_time(url):
    """open_link, at most LINK_WAIT seconds: a site that keeps sending a byte at a time holds nobody."""
    got = []
    t = threading.Thread(target=lambda: got.append(open_link(url)), daemon=True)
    t.start()
    t.join(LINK_WAIT)
    return got[0] if got else ("unknown", "ตอบช้าเกินไป")


def save_links(got):
    with hub.locked("presence.lock"):
        data = load()
        for url, (state, why, *to) in got.items():
            old = data["links"].get(url, {})
            if state == "unknown" and old.get("state") == "broken":
                state, why = "broken", old["why"]  # no clear answer now; it was dead
            data["links"][url] = {"state": state, "why": why, "at": pr.now()}
            if to and to[0]:
                data["links"][url]["to"] = to[0]
        pr.save(data)


def check_links(everything=False):
    data = load()
    now = dt.datetime.now().astimezone()

    def old(url):
        rec = data["links"].get(url)
        if not rec or rec["state"] != "ok" or everything:
            return True
        return (now - dt.datetime.fromisoformat(rec["at"])).days >= LINK_DAYS

    pr.keep_private(data)
    there = shown(data)
    todo = [u for u in there if u.startswith("https://") and old(u)]
    if (
        not everything
    ):  # those that waited longest first; the timer has 20 minutes for all it does
        todo.sort(key=lambda u: data["links"].get(u, {}).get("at", ""))
        todo = todo[:LINKS_A_RUN]
    # Saved in small parts: a run that is stopped goes on from there the next day.
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for i in range(0, len(todo), 40):
            part = todo[i : i + 40]
            save_links(dict(zip(part, pool.map(open_in_time, part), strict=True)))
    with hub.locked("presence.lock"):
        data = load()
        # What was found stays while any page names the link, also a paused one.
        kept = {u for p in data["profiles"].values() for u in p.get("out", [])}
        data["links"] = {u: v for u, v in data["links"].items() if u in kept}
        pr.save(data)
    there = shown(data)  # an account may have become personal meanwhile
    return [
        (u, data["links"][u]["why"], there[u])
        for u in sorted(there)
        if data["links"].get(u, {}).get("state") == "broken"
    ]


def strangers(data):
    """Accounts our pages link to that no profile has: a forgotten account, or two that disagree."""
    known = {
        norm(u)
        for p in data["profiles"].values()
        for u in (p.get("url"), *(p.get("also") or []))
        if u
    }
    out = []
    for url, where in shown(data).items():
        at = platform_of(url)
        where = [
            n for n in where if data["profiles"][n].get("purpose") not in pr.UNSCORED
        ]
        if data["links"].get(url, {}).get("why") == PRIVATE_END:
            continue  # it is that personal account, under an older address
        if where and at and norm(url) not in known and account_like(url):
            same = [
                n
                for n, p in live(data).items()
                if p["platform"] == at
                and p.get("url")
                and p["brand"] == data["profiles"][where[0]]["brand"]
            ]
            out.append(
                {"url": url, "platform": at, "shown_by": where, "registered": same}
            )
    return sorted(out, key=lambda x: (x["platform"], x["url"]))


# ---------- the graph ----------

NO_LINK = (
    "fastwork",
    "upwork",
    "fiverr",
    "contra",
    "etsy",
)  # they do not allow a link out
ITEM_EDGES = {
    "docs": "คู่มือ",
    "support": "ช่องทางช่วยเหลือ",
    "analytics": "ตัวนับผู้เข้าชม",
    "contact": "ช่องทางติดต่อ",
}


def goes_to(data, a, b):
    """Does a page of profile a show a link to profile b? ok, broken, missing or unknown.

    A link whose address refuses programs is still shown, so it counts; only a dead one does not."""
    p, url = data["profiles"][a], data["profiles"][b].get("url", "")
    if not url or "out" not in p:
        return "unknown"
    want, dead, private = norm(url), False, pr.private_of(data)
    for x in p["out"]:
        if (
            pr.is_private(x, private)
            or data["links"].get(x, {}).get("why") == PRIVATE_END
        ):
            continue
        at = norm(x)
        if at == want or (
            data["profiles"][b]["platform"] in pr.SITES
            and at.split("/")[0] == want.split("/")[0]
        ):
            if data["links"].get(x, {}).get("state") != "broken":
                return "ok"
            dead = True
    return "broken" if dead else "missing"


def from_item(p, item):
    state = p.get("items", {}).get(item, {}).get("state", "unknown")
    return {"have": "ok", "missing": "missing", "unknown": "unknown"}.get(state, "")


def graph(data):
    """Every link that should be there, with its state. What nobody expects is not in it."""
    ours, out = live(data), []

    def edge(a, b, kind, state):
        if state:
            out.append({"from": a, "to": b, "kind": kind, "state": state})

    for name, brand in data["brands"].items():
        if brand.get("status", "live") != "live":
            continue
        site = main_site(data, name)
        for n, p in ours.items():
            if p["brand"] != name or p["platform"] in pr.SITES:
                continue
            if p.get("exists") == "no" or ownership(p) == "unverified":
                continue
            if p.get("purpose") in pr.UNSCORED:
                continue  # left unlinked on purpose is not a fault
            if site:
                back = goes_to(data, n, site)
                if back == "unknown":
                    back = from_item(p, "link")
                if p["platform"] not in NO_LINK:
                    edge(n, site, "โปรไฟล์ → เว็บ", back)
                if p["platform"] != "github-org":
                    edge(site, n, "เว็บ → โปรไฟล์", goes_to(data, site, n))
        parent = main_site(data, brand.get("parent", "")) if brand.get("parent") else ""
        if site and parent and parent != site:
            edge(site, parent, "เว็บ → เว็บหลัก", goes_to(data, site, parent))
            edge(parent, site, "เว็บหลัก → เว็บ", goes_to(data, parent, site))
        if site:
            items = pr.items_of(ours[site])
            for item, label in ITEM_EDGES.items():
                if item in items:
                    edge(site, "x:" + item, label, from_item(ours[site], item))
        for part, (label, kinds) in PARTS.items():
            if brand.get("kind", "brand") in kinds:
                rec = brand.get("connect", {}).get(part, {})
                state = {"have": "ok", "missing": "missing", "skip": ""}.get(
                    rec.get("state"), "unknown"
                )
                edge("b:" + name, "x:" + part, label, state)
    return out


def node_name(data, key):
    if key.startswith("x:"):
        part = key[2:]
        return PARTS[part][0] if part in PARTS else ITEM_EDGES[part]
    if key.startswith("b:"):
        return data["brands"][key[2:]].get("title") or key[2:]
    p = data["profiles"][key]
    return p.get("title") or (
        key if p["platform"] in pr.SITES else pr.PLATFORMS[p["platform"]][0]
    )


def brand_edges(data, brand, edges):
    mine = {n for n, p in data["profiles"].items() if p["brand"] == brand} | {
        "b:" + brand
    }
    return [e for e in edges if e["from"] in mine or e["to"] in mine]


def brand_map(data, brand):
    if brand not in data["brands"]:
        fail(f"no brand {brand!r}; there are: {', '.join(sorted(data['brands']))}")
    edges = graph(data)
    b = data["brands"][brand]
    return {
        "brand": brand,
        "title": b.get("title", brand),
        "kind": b.get("kind", "brand"),
        "status": b.get("status", "live"),
        "parent": b.get("parent", ""),
        "site": main_site(data, brand),
        "profiles": [
            {
                "profile": n,
                "status": status(data, n, edges),
                "ownership": ownership(p),
                "evidence": p.get("own", {}).get("evidence", ""),
                "connection": connection(p),
                "also": p.get("also", []),
                **{k: v for k, v in pr.audit(p).items() if k != "items"},
            }
            for n, p in sorted(data["profiles"].items())
            if p["brand"] == brand
        ],
        "children": sorted(
            n for n, x in data["brands"].items() if x.get("parent") == brand
        ),
        "edges": brand_edges(data, brand, edges),
    }


def svg(data, brand, edges):
    """The brand's graph: what points at it on the left, what it points at on the right."""
    import html

    color = {
        "ok": "var(--good,#1a7f37)",
        "missing": "var(--bad,#b42318)",
        "broken": "var(--bad,#b42318)",
    }
    seen = {}
    for e in brand_edges(data, brand, edges):
        mine = (
            e["from"] == "b:" + brand
            or data["profiles"].get(e["from"], {}).get("brand") == brand
        )
        other = e["to"] if mine else e["from"]
        if e["from"] in data["profiles"] and e["to"] in data["profiles"]:
            site = main_site(data, brand)
            other = e["to"] if e["from"] == site else e["from"]
            mine = e["from"] == site
        seen.setdefault(other, {})["out" if mine else "in"] = e["state"]
    if not seen:
        return ""
    names = sorted(seen, key=lambda k: (k[:2] == "x:", k))[:40]
    half = (len(names) + 1) // 2
    height, mid = max(120, half * 34 + 20), 400
    out = [f"<svg viewBox='0 0 800 {height}' role='img' aria-label='แผนผังการเชื่อมต่อ'>"]
    for i, k in enumerate(names):
        left = i < half
        y = 26 + (i if left else i - half) * 34
        x = 205 if left else 595
        for way, shift in (("out", -3), ("in", 3)):
            state = seen[k].get(way)
            if state:
                dash = "" if state == "ok" else " stroke-dasharray='5 4'"
                line = color.get(state, "var(--ink2,#666)")
                out.append(
                    f"<line x1='{mid}' y1='{height / 2 + shift}' x2='{x}' y2='{y + shift - 4}' stroke='{line}' stroke-width='1.5'{dash}/>"
                )
        anchor, tx = ("end", x - 6) if left else ("start", x + 6)
        text = html.escape(node_name(data, k)[:30])
        out.append(f"<text x='{tx}' y='{y}' text-anchor='{anchor}'>{text}</text>")
    title = html.escape(str(data["brands"][brand].get("title", brand))[:26])
    out.append(
        f"<rect x='310' y='{height / 2 - 18}' width='180' height='36' rx='8' fill='var(--card,#fff)' stroke='var(--ink2,#666)'/>"
        f"<text x='{mid}' y='{height / 2 + 5}' text-anchor='middle'>{title}</text></svg>"
    )
    return "".join(out)


# ---------- places we do not use yet ----------


def opp_score(o):
    if any(not isinstance(o.get(k), int) for k in OPP_WEIGHTS):
        return None
    return round(sum(o[k] * w for k, w in OPP_WEIGHTS.items()) / 5)


def opps(data):
    rows = [
        {"id": n, "score": opp_score(o), **o} for n, o in data["opportunities"].items()
    ]
    order = list(OPP_STATES)
    return sorted(
        rows, key=lambda r: (order.index(r["state"]) > 2, -(r["score"] or 0), r["id"])
    )


def opp_change(name, words):
    v = pr.pairs(words, ("state", "note", "task", *OPP_WEIGHTS))

    def work(data):
        o = data["opportunities"].get(name)
        if o is None:
            fail(f"no opportunity {name!r}")
        if v.get("state", "new") not in OPP_STATES:
            fail(f"state= one of {', '.join(OPP_STATES)}")
        for k in OPP_WEIGHTS:
            if k in v:
                if v[k] not in "12345":
                    fail(f"{k}= 1 to 5, 5 is the good end")
                v[k] = int(v[k])
        o.update(v, at=pr.now())
        return f"{name}: {v}"

    return change("opportunity", work)


# ---------- gaps and their tasks ----------

MEDIA = (
    "avatar",
    "logo",
    "banner",
    "share",
    "gig",
    "case",
    "screenshot",
    "demo",
    "intro",
    "brandkit",
)


def gaps(data):
    """Everything to put right: {key, group, brand, what, approval, task}. approval: only the owner can do it,
    because it changes a public account; a page of our own is changed by a pull request."""
    edges, ours, out, had = graph(data), live(data), [], set()

    def gap(key, group, what, approval):
        if key not in had:
            had.add(key)
            at = key.split(":", 1)[1] if key.startswith(("link:", "dead:")) else key
            at = at.removeprefix("b:").split(">")[0].split(":")[0]
            brand = data["profiles"].get(at, {}).get("brand") or (
                at if at in data["brands"] else ""
            )
            out.append(
                {
                    "key": key,
                    "group": group,
                    "brand": brand,
                    "what": what,
                    "approval": approval,
                    "task": data["tasks"].get(group),
                }
            )

    def group_of(name):
        """Sites of one repository or family are one piece of work; an outside account is its own."""
        p = ours[name]
        if p["platform"] not in pr.SITES:
            return "orgs" if p["platform"] == "github-org" else "profile-" + name
        b = data["brands"][p["brand"]]
        kind = b.get("kind", "brand")
        if kind == "agency":
            return "sites-agency"
        return "sites-tools" if kind == "product" else "site-" + p["brand"]

    for n, p in ours.items():
        site = p["platform"] in pr.SITES
        name = node_name(data, n)
        if p.get("exists") == "no":
            gap(f"{n}:account", "accounts-dead", f"{name}: ลิงก์หรือบัญชีเปิดไม่ได้", True)
            continue
        if ownership(p) == "unverified":
            gap(f"{n}:own", "own", f"{name}: ยังไม่มีหลักฐานว่าเป็นของเรา", True)
            continue
        row = pr.audit(p)
        for i in row["items"]:
            made = site and i["type"] in MEDIA
            if i["asked"] and i["state"] == "missing":
                g = (
                    "assets-" + p["brand"]
                    if made and group_of(n).startswith("site-")
                    else group_of(n)
                )
                gap(f"{n}:{i['item']}", g, f"{name}: ขาด{i['label']}", not site)
        if row["unknown"]:
            gap(
                f"{n}:look",
                "look" if not site else group_of(n),
                f"{name}: ยังไม่ได้ดู {pr.labels(row, row['unknown'])}",
                not site,
            )
    for e in edges:
        if e["state"] not in ("missing", "broken") or e["to"] in (
            "x:" + i for i in ITEM_EDGES
        ):
            continue
        at = e["from"]
        what = f"{node_name(data, at)} → {node_name(data, e['to'])}: {EDGE[e['state']]}"
        if at.startswith("b:"):
            gap(f"link:{at}>{e['to']}", "connect-" + e["to"][2:], what, False)
        elif at in ours and not (
            ours[at]["platform"] not in pr.SITES and f"{at}:link" in had
        ):
            gap(
                f"link:{at}>{e['to']}",
                group_of(at),
                what,
                ours[at]["platform"] not in pr.SITES,
            )
    for url, where in shown(data).items():
        if data["links"].get(url, {}).get("state") == "broken":
            for n in where:
                gap(
                    f"dead:{n}>{norm(url)}",
                    group_of(n),
                    f"{node_name(data, n)}: ลิงก์เสีย {url}",
                    ours[n]["platform"] not in pr.SITES,
                )
    for s in strangers(data):
        gap(
            f"stranger:{norm(s['url'])}",
            "own",
            f"{', '.join(s['shown_by'])} ลิงก์ไป {s['url']} ซึ่งไม่ตรงกับทะเบียน",
            False,
        )
    for s in data.get("unclassified", []):
        gap(f"system:{s}", "sync", f"ระบบ {s}: ยังไม่ได้บอกว่าเป็นสินค้าหรือระบบภายใน", False)
    return out


def groups(data):
    out = {}
    for g in gaps(data):
        row = out.setdefault(
            g["group"],
            {"group": g["group"], "task": g["task"], "do": [], "approval": []},
        )
        row["approval" if g["approval"] else "do"].append(g["what"])
    return sorted(out.values(), key=lambda r: -len(r["do"]) - len(r["approval"]))


def set_task(group, number):
    if not re.fullmatch(r"#?\d{1,6}", number):
        fail("the number of a task, like 938")

    def work(data):
        if group not in {g["group"] for g in gaps(data)}:
            fail(f"no group {group!r} with a gap in it")
        data["tasks"][group] = int(number.lstrip("#"))
        return f"{group}: #{number.lstrip('#')}"

    return change("task", work)


# ---------- the numbers ----------


def share(part, whole):
    return round(100 * part / whole) if whole else None


def metrics(data):
    ours, edges = pr.accounts(data, live(data)), graph(data)
    got = total = seen = items = 0
    for p in ours.values():
        if p.get("exists") == "no":
            continue
        for key, (_, _, weight, _) in pr.asked(p).items():
            state = p.get("items", {}).get(key, {}).get("state", "unknown")
            items += 1
            seen += state != "unknown"
            if state in ("have", "missing"):
                total += weight
                got += weight * (state == "have")
    count = collections.Counter(e["state"] for e in edges)
    known = count["ok"] + count["missing"] + count["broken"]
    o = list(data["opportunities"].values())
    judged = [x for x in o if opp_score(x) is not None and x["state"] != "new"]
    todo = gaps(data)
    accounts = pr.accounts(data).values()
    outside = [p for p in accounts if p["platform"] not in pr.SITES]
    return {
        "purposes": dict(
            collections.Counter(p.get("purpose", "") or "none" for p in outside)
        ),
        "brands": len(data["brands"]),
        "brands_live": sum(
            b.get("status", "live") == "live" for b in data["brands"].values()
        ),
        "profiles": sum(p.get("purpose") != "personal" for p in accounts),
        "profiles_live": len(ours),
        "completeness": share(got, total),
        "looked_at": share(seen, items),
        "connectivity": share(count["ok"], known),
        "links_ok": count["ok"],
        "links_missing": count["missing"],
        "links_broken": count["broken"],
        "links_unknown": count["unknown"],
        "dead_links": sum(
            data["links"].get(u, {}).get("state") == "broken" for u in shown(data)
        ),
        "verified": share(
            sum(ownership(p) == "verified" for p in ours.values()), len(ours)
        ),
        "opportunities": len(o),
        "opportunity_coverage": share(len(judged), len(o)),
        "opportunities_used": sum(x["state"] == "using" for x in o),
        "gaps": len(todo),
        "gaps_with_task": share(sum(bool(g["task"]) for g in todo), len(todo)),
        "gaps_for_owner": sum(g["approval"] for g in todo),
    }


def history():
    return hub.STATE / "presence-history.jsonl"


def remember(row):
    """One line a day, so that the numbers can be compared with last month's."""
    day = pr.now()[:10]
    f = history()
    lines = f.read_text().splitlines() if f.exists() else []
    lines = [x for x in lines if json.loads(x)["day"] != day]
    lines.append(json.dumps({"day": day, **row}))
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text("\n".join(lines[-800:]) + "\n")
    tmp.replace(f)


def news(before, todo):
    """Gaps that were not there at the last look; nothing on the very first look."""
    return [] if before is None else [g for g in todo if g["key"] not in set(before)]


def watch():
    """What the timer runs. A page that cannot be read now changes nothing and is not news."""
    new, _left = sync()
    _, problems = pr.check()
    check_links()
    data = load()
    todo = gaps(data)
    fresh = news(data.get("watch"), todo)
    row = metrics(data)
    remember(row)
    hub.audit(
        "presence",
        action="watch",
        what=f"{len(new)} new, {len(fresh)} new gaps, {row['gaps']} gaps",
    )
    print(f"new in the registry: {', '.join(new) or 'nothing'}")
    for x in problems:
        print(x)
    print_metrics(row)
    told = True
    if fresh:
        lines = "; ".join(g["what"] for g in fresh[:4])
        more = f" และอีก {len(fresh) - 4}" if len(fresh) > 4 else ""
        print(f"new gaps: {lines}{more}")
        tell = pathlib.Path(__file__).parent.parent.parent / "bin/prod-notify"
        if tell.exists():
            r = subprocess.run(
                [
                    str(tell),
                    f"โปรไฟล์และเว็บ: พบเรื่องใหม่ {len(fresh)} เรื่อง: {lines}{more} (prod presence gaps)",
                ],
                timeout=60,
                check=False,
            )
            told = r.returncode == 0
    late = set() if told else {g["key"] for g in fresh}  # tell them tomorrow
    with hub.locked("presence.lock"):
        now = load()
        now["watch"] = sorted({g["key"] for g in todo} - late)
        pr.save(now)
    if os.environ.get("PROD_UPDATES") != "off":
        import prod_updates

        prod_updates.run()  # last: when it fails, the unit fails, and all the rest is saved
    return fresh


# ---------- the command ----------

NAMES = {
    "completeness": "ความครบของโปรไฟล์",
    "looked_at": "ตรวจแล้ว",
    "connectivity": "การเชื่อมต่อ",
    "verified": "ยืนยันเจ้าของแล้ว",
    "opportunity_coverage": "โอกาสที่ประเมินแล้ว",
    "gaps_with_task": "ช่องว่างที่มีงานรองรับ",
}


def print_metrics(m):
    print(
        f"แบรนด์/สินค้า {m['brands']} (ใช้งาน {m['brands_live']}), โปรไฟล์/เว็บ {m['profiles']} (ใช้งาน {m['profiles_live']})"
    )
    for k, label in NAMES.items():
        print(f"  {label}: {'–' if m[k] is None else str(m[k]) + '%'}")
    print(
        f"  ลิงก์: เชื่อม {m['links_ok']}, ขาด {m['links_missing']}, เสีย {m['links_broken']}, ยังไม่รู้ {m['links_unknown']}"
    )
    print(f"  ช่องว่าง {m['gaps']} ข้อ, รอเจ้าของ {m['gaps_for_owner']}")
    names = {**pr.PURPOSES, "none": "ยังไม่ระบุ"}
    kinds = [f"{v} {m['purposes'][k]}" for k, v in names.items() if k in m["purposes"]]
    if kinds:
        print(f"  บัญชีแยกตามประเภท: {', '.join(kinds)}")


COMMANDS = {
    "sync": 0,
    "import": 1,
    "system": 2,
    "own": 2,
    "purpose": 2,
    "disciplines": 0,
    "discipline": 2,
    "works": 0,
    "connect": 2,
    "links": 0,
    "graph": 0,
    "map": 1,
    "opps": 0,
    "opp": 2,
    "gaps": 0,
    "task": 2,
    "metrics": 0,
    "updates": 0,
    "watch": 0,
}


def dump(value):
    print(json.dumps(value, ensure_ascii=False, indent=1))


def run(cmd, rest, as_json=False, dry=False, everything=False):
    if cmd == "sync":
        new, left = sync(dry)
        print(f"{'would add' if dry else 'added'}: {', '.join(new) or 'nothing'}")
        if left:
            print(
                f"say what these are (presence system <id> product=<brand>|internal): {', '.join(left)}"
            )
    elif cmd == "import":
        print(f"added: {', '.join(import_file(rest[0])) or 'nothing'}")
    elif cmd == "system":
        said = rest[1].replace("product=", "product:")
        if said != "internal" and not re.fullmatch(
            r"product:[a-z0-9][a-z0-9._-]*", said
        ):
            fail("product=<brand> or internal")
        change(
            "system",
            lambda d: d["systems"].update({rest[0]: said}) or f"{rest[0]}: {said}",
        )
        print(f"{rest[0]}: {said}")
    elif cmd == "own":
        print(own(rest[0], rest[1:]))
    elif cmd == "purpose":
        print(set_purpose(rest[0], rest[1]))
    elif cmd in ("disciplines", "discipline", "works"):
        import prod_works

        prod_works.run(cmd, rest, as_json)
    elif cmd == "connect":
        print(connect(rest[0], rest[1:]))
    elif cmd == "links":
        dead = check_links(everything)
        for url, why, where in dead:
            print(f"{url}  {why}  ({', '.join(where)})")
        print(f"{len(dead)} dead link(s)")
    elif cmd == "graph":
        data = load()
        edges = graph(data)
        if rest:
            brand_map(data, rest[0])
            edges = brand_edges(data, rest[0], edges)
        if as_json:
            dump(edges)
            return
        for e in edges:
            print(f"{EDGE[e['state']]:<12} {e['from']} → {e['to']}  {e['kind']}")
    elif cmd == "map":
        m = brand_map(load(), rest[0])
        if as_json:
            dump(m)
            return
        print(f"{m['title']} · {KINDS[m['kind']]} · {LIFE[m['status']]}")
        for p in m["profiles"]:
            score = "–" if p["score"] is None else f"{p['score']}%"
            print(
                f"  {p['profile']}  {STATUS[p['status']]}  {score}  {OWN[p['ownership']]}"
            )
        for e in m["edges"]:
            print(f"    {EDGE[e['state']]:<12} {e['from']} → {e['to']}")
    elif cmd == "opps":
        rows = opps(load())
        if as_json:
            dump(rows)
            return
        for r in rows:
            print(
                f"{r['score'] or '–':>3}  {r['id']:<26} {OPP_STATES[r['state']]}  {r.get('why', '')}"
            )
    elif cmd == "opp":
        print(opp_change(rest[0], rest[1:]))
    elif cmd == "gaps":
        data = load()
        if as_json:
            dump(gaps(data))
            return
        for g in groups(data):
            print(f"{g['group']}  {'#' + str(g['task']) if g['task'] else 'ยังไม่มีงาน'}")
            for w in g["do"]:
                print(f"    ทำได้เลย: {w}")
            for w in g["approval"]:
                print(f"    รอเจ้าของ: {w}")
    elif cmd == "task":
        print(set_task(rest[0], rest[1]))
    elif cmd == "metrics":
        m = metrics(load())
        dump(m) if as_json else print_metrics(m)
    elif cmd == "updates":
        import prod_updates

        prod_updates.command(rest, as_json, dry)
    elif cmd == "watch":
        watch()
