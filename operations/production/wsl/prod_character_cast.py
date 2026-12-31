"""Characters of the library in a story of prod ai stickman (a part of prod_character.py):

  character: {from: amber-fox}
  friend: {from: amber-fox, variant: winter, skin: "#ffffff"}      # variant:, project: and any line laid over it
  shots: {a: {morph: {into: {from: red-dragon}}}}

The same in the look: of a person of a series. What the clip used is written down in the library when it is done."""

import copy

USED = []  # (slug, version, variant) of the story that is read now
ROLES = ("character", "friend", "third")
OWN = {"from", "variant", "project"}


def look(v, where):
    """The table without from:, with what the library says about that one."""
    if not isinstance(v, dict) or "from" not in v:
        return v
    import prod_character_look as looks
    from prod_3d import fail
    from prod_character_store import Store
    from prod_character_terms import Wrong

    try:
        store = Store()
        try:
            c = store.get(v["from"], variant=v.get("variant"), project=v.get("project"))
        finally:
            store.close()
        base = looks.story_look(c)
    except Wrong as e:
        fail(f"{where}.from: {e}")
    row = (c["slug"], c["version"], v.get("variant") or "")
    if row not in USED:
        USED.append(row)
    out = {**copy.deepcopy(base), **{k: x for k, x in v.items() if k not in OWN}}
    if (
        v.get("skin") and base.get("being") and "being" not in v
    ):  # the skin of a being is its colour
        b = out["being"]
        out["being"] = {**(b if isinstance(b, dict) else {"kind": b}), "color": v["skin"]}  # fmt: skip
    return out


def bring(data):
    """The story with everybody of the library in it as they are drawn."""
    USED.clear()
    data = dict(data)
    for k in ROLES:
        if k in data:
            data[k] = look(data[k], k)
    shots = data.get("shots")
    if isinstance(shots, dict):
        data["shots"] = {n: changed(s, f"shots.{n}") for n, s in shots.items()}
    if USED and "style" not in data and not data.get("series"):
        data["style"] = "chibi"  # how the library draws them
    return data


def changed(s, where):
    if not isinstance(s, dict) or not s.get("morph"):
        return s
    m = s["morph"]
    rows = m if isinstance(m, list) else [m]
    # {from: ..} by itself is what they turn into
    rows = [{"into": r} if isinstance(r, dict) and "from" in r else r for r in rows]
    out = [{**r, "into": look(r["into"], f"{where}.morph.into")} if isinstance(r, dict) and "into" in r else r for r in rows]  # fmt: skip
    # nothing of the old look stays when they turn into somebody else; a voice does not turn
    whole = {"outfit": None, "being": None, "body": "adult", "scarf": "none", "hair": "none"}  # fmt: skip
    for r, o in zip(rows, out):
        if isinstance(r, dict) and isinstance(r.get("into"), dict) and "from" in r["into"]:  # fmt: skip
            o["into"] = {k: x for k, x in {**whole, **o["into"]}.items() if k != "pitch"}  # fmt: skip
    return {**s, "morph": out if isinstance(m, list) else out[0]}


def remember(project, clip):
    """After the clip is made: these characters are in this project. A library that does not answer never spoils
    a finished clip."""
    if not USED:
        return
    from prod_character_store import Store
    from prod_character_terms import Wrong, slug

    name = slug(project)
    try:
        store = Store()
        try:
            if not store.one("select 1 from place where id=? and kind='project'", name):
                store.place("project", name, project, work="short")
            for s, v, variant in USED:
                if not store.one("select 1 from link where character=(select id from character where slug=?) and project=?", s, name):  # fmt: skip
                    store.join(s, name)
                store.note(s, "in a clip", project=name, clip=clip, version=v, variant=variant)  # fmt: skip
        finally:
            store.close()
    except (Wrong, OSError) as e:
        print(f"NOTE the character library was not told: {e}")
