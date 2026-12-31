"""What a character needs, how far it is and what is missing (a part of prod_character.py).

Worked out from the record and the kept files each time, never typed in: see prod_character_rules.yaml.
"""

import functools
import json
import pathlib

import yaml

import prod_character_terms as words
from prod_character_terms import Wrong

FILE = pathlib.Path(__file__).resolve().parent / "prod_character_rules.yaml"


@functools.lru_cache(maxsize=1)
def book():
    b = yaml.safe_load(FILE.read_text(encoding="utf-8"))
    kinds = {}
    for k, row in b["kinds"].items():
        name, th, ends, by = (x.strip().strip('"') for x in row.split("|"))
        kinds[k] = {"name": name, "th": th, "ends": ends.split(), "by": by}
    b["kinds"] = kinds
    for s in b["steps"]:
        s["name"], s["th"] = (x.strip() for x in s["name"].split("|"))
    for w in b["works"].values():
        w["name"], w["th"] = (x.strip() for x in w["name"].split("|"))
    return b


def endings():
    return {k: v["ends"] for k, v in book()["kinds"].items()}


def traits(c):
    """What a rule asks about that is no tag."""
    look, tags = c.get("look", {}), c.get("tags", {})
    shape = set(tags.get("structure", []))
    being = look.get("being")
    extra = being.get("extra") if isinstance(being, dict) else None
    masked = isinstance(extra, list) and "mask" in extra  # nothing moves on a mask
    faceless = masked or ({"amorphous-body"} & shape and not c.get("eyes"))
    return {
        "speaks": not {"silent", "animal-sounds"} & set(tags.get("voice", [])),
        "face": bool(look.get("face", not faceless)),
        "hands": bool(look.get("hands", "bipedal" in shape)),
        "wears": bool(c.get("clothing") or c.get("accessories") or look.get("outfit")),
        "carries": bool(c.get("props")),
        "model": look.get("build", "person"),
    }


def fits(when, c, extra):
    """extra: {dimension: [terms]} that count as well: the medium and method of the work."""
    has, what = {**c.get("tags", {}), **extra}, traits(c)
    for k, v in (when or {}).items():
        if k == "not":
            if fits(v, c, extra):
                return False
        elif k in what:
            if what[k] != v:
                return False
        elif not set(v) & set(has.get(k, [])):
            return False
    return True


def work_of(c, project=None, work=None):
    """(the id of the kind of work or None, its medium and method as tags)."""
    row = next((p for p in c.get("projects", []) if p["project"] == project), None) if project else None  # fmt: skip
    work = work or (row or {}).get("work")
    if work and work not in book()["works"]:
        raise Wrong(f"no kind of work {work!r}: {', '.join(book()['works'])}")
    if not work:
        return None, {}
    w = book()["works"][work]
    return work, {"medium": [w["medium"]], "method": [w["method"]]}


def work_there(store, c, project=None, work=None):
    """The kind of work: as asked, as the character's own line of the project says, or as the project itself."""
    row = next((p for p in c.get("projects", []) if p["project"] == project), None) if project else None  # fmt: skip
    if work or not row or row.get("work"):
        return work or (row or {}).get("work")
    return store.one("select work from place where id=?", project)[0]


def needed(c, project=None, work=None):
    """The kinds of files that this one needs for this work, in the order of the standard."""
    work, extra = work_of(c, project, work)
    out = set()
    for rule in book()["needs"]:
        if fits(rule.get("when"), c, extra):
            out |= set(rule["need"])
    for rule in book()["skip"]:
        if fits(rule["when"], c, extra):
            out -= set(rule["kinds"])
    if work:
        for step in book()["works"][work].get("without", []):
            out -= set(book()["groups"][step])
    return [k for k in book()["kinds"] if k in out]


def _value(c, field):
    v = c
    for part in field.split("."):
        v = v.get(part) if isinstance(v, dict) else None
    return v


# the words that change what is drawn
SEEN = ("species", "structure", "body", "scale", "age", "style", "method")


def drawn(c):
    """All of a record that its pictures are made of."""
    tags = c.get("tags", {})
    return {**{k: c.get(k) or {} for k in ("look", "palette", "anatomy")}, **{d: tags[d] for d in SEEN if tags.get(d)}}  # fmt: skip


def shown_by(store, c, a):
    """What a file shows: the record as it was when it was made, with the look of its variant and its project."""
    old = json.loads(store.one("select data from revision where character=? and version=?", c["id"], a["made_from"])[0])  # fmt: skip
    try:
        if a["variant"]:
            old = store.varied(old, a["variant"])
        if a["project"]:
            old = store.placed(old, a["project"])
    except Wrong:  # it was not there yet
        pass
    return drawn(old)


def seen(files, c=None):
    """Files with their versions, to know later whether they are still the same. c: with what was said about them and
    about the character, for what goes out."""
    return sorted(f"{a['asset']}:{a['version']}" + (f":{a['status']}" if c else "") for a in files) + ([c["status"]] if c else [])  # fmt: skip


def rights_gaps(c, assets):
    """Why this may not go out yet, [] when nothing is open."""
    r, bad = c.get("rights", {}), []
    for k in ("owner", "made_by", "basis", "licence"):
        if not r.get(k):
            bad.append(f"rights.{k} is missing")
    if r.get("commercial", "ask") != "yes":
        bad.append(f"rights.commercial is {r.get('commercial', 'ask')}")
    if r.get("third_party"):
        bad.append(f"third party: {r['third_party']}")
    for a in assets:
        s = a["source"]
        if not s.get("tool") and not s.get("made_by"):
            bad.append(f"{a['name']}: nobody knows where it came from")
        if s.get("ai") and not s.get("model"):
            bad.append(f"{a['name']}: made by AI: which model?")
        if not s.get("licence"):
            bad.append(f"{a['name']}: licence is missing")
        elif s.get("commercial") is False:
            bad.append(f"{a['name']}: {s['licence']}: not for commercial work")
    return bad


def progress(store, ref, project=None, work=None):
    """Every step with what is done and what is open, the missing files, and one word for it all."""
    c = store.get(ref)
    now = store.get(ref, project=project) if project else c
    work, _extra = work_of(c, project, work_there(store, c, project, work))
    need = needed(now, project, work)
    # of another project does not count here
    whole = [a for a in store.assets(ref) if a["status"] != "rejected"]
    files = [a for a in whole if a["project"] in ("", project or "")]
    have = {}
    for a in (
        files
    ):  # another costume or another art style is no file of the character as it is
        mine = a["character"] == c["slug"]
        if not (a["variant"] or a["source"].get("restyled")):
            have.setdefault(a["kind"], []).append(a)
        # a file of an older look does not count, unless it was brought in by hand and said to hold
        a["old_look"] = mine and not a["source"].get("fixed") and shown_by(store, c, a) != drawn(now)  # fmt: skip
    good = {k: v for k, v in have.items() if any(not a.get("old_look") for a in v)}
    missing = [k for k in need if k not in have]
    stale = [k for k in need if k in have and k not in good]
    reviews = store.reviews(ref)
    without = set(book()["works"][work].get("without", [])) if work else set()
    rights = rights_gaps(c, files)
    steps = []
    for s in book()["steps"]:
        open_ = [f"{f}: is empty" for f in s.get("fields", []) if not _value(now, f)]
        kinds = s.get("kinds", [])
        if s.get("group"):
            kinds = [k for k in book()["groups"][s["group"]] if k in need]
            if s["id"] in without or not kinds:
                steps.append({"id": s["id"], "name": s["name"], "th": s["th"], "state": "not needed", "open": []})  # fmt: skip
                continue
        kinds = [k for k in kinds if k in need]
        open_ += [f"{k}: no file" for k in kinds if k not in have]
        open_ += [f"{k}: of an older look" for k in kinds if k in stale]
        if s.get("review"):
            last = next((r for r in reviews if r["stage"] == s["review"]), None)
            if not last:
                open_.append("nobody has looked at it")
            elif last["verdict"] != "approved":
                open_.append(f"{last['verdict']}: {last['note']}")
            elif shown_by(store, c, {"made_from": last["version"], "variant": "", "project": project}) != drawn(now):  # fmt: skip
                open_.append("the look has changed since the review")
        if s.get("check") == "quality":
            last = store.last(ref, "checked")
            if not last:
                open_.append("not checked: prod character check")
            elif last.get("version") != c["version"] or last.get("seen") != seen(whole):
                open_.append("changed since the check")
            else:
                open_ += last.get("bad", [])
        if s.get("check") == "exported":
            last = store.last(ref, "exported", project=project or "")
            if not last:
                open_.append("not exported")
            elif last.get("version") != c["version"] or last.get("seen") != seen(
                files, c
            ):
                open_.append("changed since the export")
        if s.get("check") == "registered":
            open_ += [*rights, *([] if c["status"] == "approved" else [f"status is {c['status']}"])]  # fmt: skip
        steps.append({"id": s["id"], "name": s["name"], "th": s["th"], "state": "open" if open_ else "done", "open": open_})  # fmt: skip
    count = [s for s in steps if s["state"] != "not needed"]
    done = [s for s in count if s["state"] == "done"]
    by = {s["id"]: s["state"] for s in steps}
    if len(done) == len(count) and not missing and not stale:
        word = "ready"
    elif not missing and not stale and by["design_review"] == "done":
        word = "needs review"
    elif by["concept"] == "done":
        word = "in production"
    else:
        word = "in design"
    return {"character": c["slug"], "version": c["version"], "project": project, "work": work, "readiness": word, "done": len(done), "of": len(count), "next": next((s for s in steps if s["state"] == "open"), None), "steps": steps, "needed": need, "missing": missing, "old_look": stale, "rights": rights}  # fmt: skip


def how_made(c, work=None):
    """What each style and method of this character is made with here."""
    out, made = [], book()["made"]
    _w, extra = work_of(c, None, work)
    has = {**c.get("tags", {}), **extra}
    for t in has.get("style", []):
        tool = made["style"]["painted"].get(t)
        out.append((t, f"prod ai {tool}" if tool else "prod ai character" if t in made["style"]["now"] else "by hand"))  # fmt: skip
    for t in has.get("method", []):
        tool, by = made["method"]["tools"].get(t), made["method"]["brought"].get(t)
        out.append((t, by or (f"prod ai {tool}" if tool else "prod ai character" if t in made["method"]["now"] else "by hand")))  # fmt: skip
    return out


def lint():
    """Mistakes in the rules themselves, for the tests."""
    b, dims, bad = book(), words.terms()["dimensions"], []
    kinds = set(b["kinds"])

    def when(w):
        for k, v in (w or {}).items():
            if k == "not":
                when(v)
            elif k in dims:
                bad.extend(f"{k}: {t}" for t in v if t not in dims[k]["terms"])
            elif k not in ("speaks", "face", "hands", "wears", "carries", "model"):
                bad.append(k)

    for r in b["needs"]:
        when(r.get("when"))
        bad.extend(k for k in r["need"] if k not in kinds)
    for r in b["skip"]:
        when(r["when"])
        bad.extend(k for k in r["kinds"] if k not in kinds)
    for g in b["groups"].values():
        bad.extend(k for k in g if k not in kinds)
    for w in b["works"].values():
        when({"medium": [w["medium"]], "method": [w["method"]]})
    # a kind that no step asks for would stay open for ever
    asked = {k for s in b["steps"] for k in [*s.get("kinds", []), *b["groups"].get(s.get("group"), [])]}  # fmt: skip
    bad.extend(f"{k}: of no step" for k in kinds - asked - {"other"})
    m = b["made"]
    when({"style": [*m["style"]["now"], *m["style"]["painted"]], "method": [*m["method"]["now"], *m["method"]["tools"], *m["method"]["brought"]]})  # fmt: skip
    for d, got in (("style", {*m["style"]["now"], *m["style"]["painted"]}), ("method", {*m["method"]["now"], *m["method"]["tools"], *m["method"]["brought"]})):  # fmt: skip
        bad.extend(
            f"{d}: {t}: how is it made?" for t in dims[d]["terms"] if t not in got
        )
    return bad
