"""Our works and the fields they belong to, beside the accounts they are shown on.
Commands of `prod-ai presence` (prod_presence.py):

  disciplines [--json]        every field: the places for it, whether we use them, and the works in it
  discipline <profile>[,<profile>] <field>[,<field>]|none   what an account shows
  works [discipline=..] [collection=..] [made=..] [--json]  the works: credit, set and where each is shown

The works, the fields and the sets are kept in the private business catalog (ip/README.md there), whose
script writes them to data/ip-register.json. This only reads that file. A place that is not used is never
something missing, and no number of viewers is read or shown.
"""

import json
import os
import pathlib

import prod_presence as pr
import prod_presence_map as pm

EXPORT = "data/ip-register.json"
MADE = {
    "human": "ทำเอง",
    "ai-assisted": "ทำร่วมกับ AI",
    "code-generated": "สร้างด้วยโค้ดของเรา",
    "ai-generated": "สร้างด้วย AI",
    "third-party": "งานของผู้อื่น",
}
STAGE = {
    "draft": "ร่าง",
    "ready": "พร้อม",
    "published": "เผยแพร่แล้ว",
    "retired": "เลิกใช้",
}
CHANNEL = {
    "using": "ใช้อยู่",
    "account": "มีบัญชี ยังไม่ได้บอกว่าใช้กับแขนงนี้",
    "personal": "มีบัญชี แต่เป็นบัญชีส่วนตัว",
    "paused": "มีบัญชี พักไว้",
    "planned": "วางแผน",
    "known": "รู้จัก ยังไม่ใช้",
    "not-used": "ตั้งใจไม่ใช้",
    "unassessed": "ยังไม่ประเมิน",
}
# Places that are a kind of shop in the records, so their name is the profile's own.
NAMES = {"cults3d": "Cults3D", "play-console": "Google Play"}


def export_file():
    root = os.environ.get("SOLO_BUSINESS_CATALOG_ROOT")
    home = pr.REPOS / "bookchaowalit/private/business-catalog"
    return (pathlib.Path(root) if root else home) / EXPORT


def load():
    """{disciplines, collections, works}, all empty and `why` said when the file is not there or too old."""
    empty = {"disciplines": [], "collections": [], "works": [], "why": ""}
    try:
        got = json.loads(export_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {**empty, "why": "ยังไม่มีทะเบียนผลงานในเครื่องนี้"}
    if not isinstance(got, dict) or not got.get("disciplines"):
        return {**empty, "why": "ทะเบียนผลงานในเครื่องนี้เป็นรุ่นเก่า ยังไม่มีรายชื่อแขนง"}
    return {
        **empty,
        **{k: got.get(k) or [] for k in ("disciplines", "collections", "works")},
    }


def place(key):
    return pr.PLATFORMS[key][0] if key in pr.PLATFORMS else NAMES.get(key, key)


def channel(data, field, key, at=()):
    """How one place stands for one field: (state, the profiles there). `at`: profiles that show such a work."""
    here = {
        n: p
        for n, p in data["profiles"].items()
        if key in (p["platform"], n)
        and pm.ownership(p) != "not-ours"
        and p.get("exists") != "no"
        and not p.get("duplicate_of")
    }
    live = {n: p for n, p in here.items() if pm.life(data, p) == "live"}
    work = sorted(n for n, p in live.items() if p.get("purpose") != "personal")
    shown = [n for n in work if n in at or field in live[n].get("disciplines", [])]
    if shown:
        return "using", shown
    if work:
        return "account", work
    if live:
        return "personal", sorted(live)
    paused = sorted(n for n, p in here.items() if pm.life(data, p) == "paused")
    if paused:
        return "paused", paused
    if any(pm.life(data, p) == "planned" for p in here.values()):
        return "planned", sorted(here)
    state = data["opportunities"].get(key, {}).get("state")
    return {
        "using": "using",
        "approval": "planned",
        "planned": "planned",
        "new": "known",
        "later": "known",
        "rejected": "not-used",
    }.get(state, "unassessed"), []


def place_of(url, known):
    """The platform of an address: one with a rule of its own, else the one its site is named after."""
    site = pm.host_of(url).split(".")[-2:][0]
    return pm.platform_of(url) or (
        site if site in pr.PLATFORMS or site in known else ""
    )


def fields(data, book):
    """One row a field: its places and its works. Works by others are counted apart."""
    out = []
    for d in book["disciplines"]:
        mine = [w for w in book["works"] if d["id"] in (w.get("disciplines") or [])]
        ours = [w for w in mine if w.get("made_by") != "third-party"]
        at = {p.get("profile") for w in ours for p in w.get("publications") or []}
        places = []
        # A work shown at an account the registry does not have is still shown there.
        elsewhere = {
            place_of(p.get("url") or "", d.get("platforms") or [])
            for w in ours
            for p in w.get("publications") or []
            if p.get("profile") not in data["profiles"]
        } - {""}
        extra = (elsewhere - set(d.get("platforms") or [])) | {
            p["platform"]
            for n, p in data["profiles"].items()
            if (n in at or d["id"] in p.get("disciplines", []))
            and pm.life(data, p) != "retired"
            and pm.ownership(p) != "not-ours"
            and not {n, p["platform"]} & set(d.get("platforms") or [])
        }
        for key in [*(d.get("platforms") or []), *sorted(extra)]:
            state, who = channel(data, d["id"], key, at)
            if key in elsewhere:
                state = "using"
            places.append(
                {"platform": key, "title": place(key), "state": state, "profiles": who}
            )
        out.append(
            {
                "id": d["id"],
                "th": d["th"],
                "en": d["en"],
                "sub": d.get("sub") or [],
                "own_site": bool(d.get("own_site")),
                "places": places,
                "works": len(ours),
                "titles": {w["id"]: w.get("title") or w["id"] for w in ours},
                "by_hand": sum(w.get("made_by") == "human" for w in ours),
                "by_others": len(mine) - len(ours),
            }
        )
    return out


def works(data, book, discipline="", collection="", made=""):
    """Our works that match, each with its credit and where it is shown. Works by others only when asked for."""
    sets = {c["id"]: c.get("th") or c["title"] for c in book["collections"]}
    names = {d["id"]: d["th"] for d in book["disciplines"]}
    out = []
    for w in book["works"]:
        mine = w.get("disciplines") or []
        if (
            (discipline and discipline not in mine)
            or (collection and w.get("collection") != collection)
            or (made and w.get("made_by") != made)
            or (w.get("made_by") == "third-party" != made)
        ):
            continue
        how = MADE.get(w.get("made_by"), "ไม่ได้บอกวิธีทำ")
        credit = (w.get("credits") or {}).get("line_th", "")
        if how not in credit:  # a name alone would say it was made by hand
            credit = f"{credit} · {how}" if credit else how
        out.append(
            {
                "id": w["id"],
                "title": w.get("title") or w["id"],
                "disciplines": [names.get(d, d) for d in mine],
                "collection": sets.get(w.get("collection"), ""),
                "made": how,
                "credit": credit,
                "stage": STAGE.get(w.get("stage"), str(w.get("stage") or "–")),
                "shown": [
                    {**p, "known": p.get("profile") in data["profiles"]}
                    for p in w.get("publications") or []
                ],
            }
        )
    return out


def known(want):
    """Stops on a discipline the catalog does not have."""
    book = load()
    if book["why"]:
        pr.fail(book["why"])
    ids = [d["id"] for d in book["disciplines"]]
    if any(w not in ids for w in want):
        pr.fail(f"discipline: one or more of {', '.join(ids)}, or none")


def set_disciplines(names, words):
    want = [] if words == "none" else list(dict.fromkeys(words.split(",")))
    if want:  # nothing to look up when they are taken off
        known(want)

    def work(data):
        for n in names.split(","):
            p = pr.profile_of(data, n)
            if want:
                p["disciplines"] = want
            else:
                p.pop("disciplines", None)
        return f"{names}: {words}"

    return pm.change("discipline", work)


def run(cmd, rest, as_json=False):
    if cmd == "discipline":
        print(set_disciplines(rest[0], rest[1]))
        return
    book, data = load(), pm.load()
    if book["why"]:
        pr.fail(book["why"])
    if cmd == "disciplines":
        rows = fields(data, book)
        if as_json:
            pm.dump(rows)
            return
        for r in rows:
            print(f"{r['th']} ({r['id']})  ผลงาน {r['works']} ทำเองล้วน {r['by_hand']}")
            for p in r["places"]:
                print(f"    {p['title']}: {CHANNEL[p['state']]}")
            if r["own_site"]:
                print("    ใช้เว็บของเราเอง")
            for title in r["titles"].values():
                print(f"    - {title}")
        return
    v = pr.pairs(rest, ("discipline", "collection", "made"))
    for key, known in (
        ("discipline", [d["id"] for d in book["disciplines"]]),
        ("collection", [c["id"] for c in book["collections"]]),
        ("made", list(MADE)),
    ):
        if v.get(key) and v[key] not in known:
            pr.fail(f"{key}= one of {', '.join(known)}")
    rows = works(data, book, **v)
    if as_json:
        pm.dump(rows)
        return
    for r in rows:
        print(f"{r['title']} ({r['id']})  {r['stage']}")
        print(f"    {r['credit'] or r['made']}")
        print(
            f"    {', '.join(r['disciplines'])}"
            + (f" · ชุด {r['collection']}" if r["collection"] else "")
        )
        for p in r["shown"]:
            print(f"    {p['url']}" + ("" if p["known"] else "  (บัญชีนี้ไม่อยู่ในทะเบียน)"))
    print(f"{len(rows)} ชิ้น")
