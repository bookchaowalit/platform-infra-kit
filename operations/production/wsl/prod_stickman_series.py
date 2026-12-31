"""A series for prod ai stickman: one file with who is in it, where it plays and what holds in every
episode (a part of prod_stickman.py). It is kept on WSL in ~/art/series/<name>/series.yaml:

  title: ก้านเล่าเรื่อง
  about: what it is about; also tone:, rules: [..] (for who writes, they are not checked)
  avoid: [words that no episode says]
  usual: {style: chibi, look: 2.5d, channel: {name: ก้านเล่าเรื่อง}}      # any line of a stickman.yaml
  cast:
    ton:
      name: ต้น                      # the tag over the head; tag_color: "#2f7de1"
      about: who that is; also speaks: how that one talks
      look: {skin: "#ffe3c8", hair: short, outfit: casual, pitch: 0}   # as character: in a story
      outfits: {gym: {outfit: sport}}                                  # clothes with a name
  places:
    ton_room: {kind: room, seed: 5, about: a small rented room}
  moves:                              # moves of its own for every episode, written as in a story (moves:)
    fan: {about: fans the face, keys: [{at: 0}, {at: 0.3, right: [0.3, -0.12, 1.5]}, {at: 0.5, right: [0.3, 0.05, 1.5]}, {at: 0.7}], again: 0.3}

A story then says series: kan and cast: [ton, fah] (the first is character, then friend, then third),
and uses the names: who: fah, friend: .., outfit: gym, place: ton_room, place: {is: ton_room, time: night}.
episode: {number: 3, title: "..", happened: "what the next episodes must know"} is kept with the series.

  prod series                    the series there are
  prod series show <name>        its people, places and episodes
  prod series put <file.yaml>    checks a series file and keeps it (its name: series: in the file); the one before
                                 stays in history/
  prod series get <name>         prints the file, to change it
"""

import contextlib
import copy
import datetime
import fcntl
import json
import os
import pathlib
import re
import sys

import prod_character_cast as people
import prod_scene as ps
import prod_stickman_talk as talk
from prod_3d import fail

FILE = "series.yaml"
# the plates of the names, for who has no tag_color: by the place in the series, not in the episode
PLATES = ("#2f7de1", "#d9467a", "#168a5b", "#b4570d", "#7a4bd1", "#0f7f8f", "#a8323a", "#4a5568")  # fmt: skip
KEYS = {
    "top": {"series", "title", "about", "tone", "rules", "avoid", "usual", "cast", "places", "moves"},
    "person": {"name", "tag_color", "about", "speaks", "look", "outfits"},
    "episode": {"number", "title", "happened"},
}  # fmt: skip
ROLES = {"me": "character", "friend": "friend", "third": "third"}
NOT_USUAL = {"series", "cast", "episode", "shots", "character", "friend", "third"}


def root():
    return pathlib.Path(os.environ.get("SERIES_ROOT") or pathlib.Path.home() / "art/series")  # fmt: skip


def named(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", name):
        fail(f"series: a name in small letters, digits, - and _, not {name!r}")
    return name


def told(p, where, keys):
    """A table without the lines left blank; the others are words."""
    p = {k: v for k, v in p.items() if k not in keys or v is not None}
    for k in keys:
        if not isinstance(p.get(k, ""), str):
            fail(f"{where}.{k}: words")
    return p


def words(v, where):
    """A list of short texts; one text is a list of one."""
    v = [v] if isinstance(v, str) else v or []
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        fail(f"{where}: words in quotes, or a list of them")
    return v


def check(data, where=FILE):
    """The series as it was read, every part a table."""
    data = ps.table(data, where, KEYS["top"])
    for k in ("title", "about", "tone"):
        if not isinstance(data.get(k, ""), str):
            fail(f"{where}: {k}: words")
    out = {**data, "rules": words(data.get("rules"), f"{where}: rules"), "avoid": words(data.get("avoid"), f"{where}: avoid")}  # fmt: skip
    out["usual"] = ps.table(data.get("usual"), f"{where}: usual")
    if wrong := sorted(set(out["usual"]) & NOT_USUAL):
        fail(f"{where}: usual: {', '.join(wrong)} belongs to the story or to cast")
    out["cast"], out["places"] = {}, {}
    out["moves"] = ps.table(data.get("moves"), f"{where}: moves")
    for i, (n, p) in enumerate(ps.table(data.get("cast"), f"{where}: cast").items()):
        if n in ("me", "friend", "third", "both", "ahead", "camera", "up", "down", "left", "right"):  # fmt: skip
            fail(f"{where}: cast.{n}: that name has a meaning of its own: take another")
        p = told(ps.table(p, f"{where}: cast.{n}", KEYS["person"]), f"{where}: cast.{n}", ("name", "about", "speaks"))  # fmt: skip
        if p.get("tag_color") is None:
            p["tag_color"] = PLATES[i % len(PLATES)]
        look = ps.table(p.get("look"), f"{where}: cast.{n}.look")
        if "tag" in look:
            fail(f"{where}: cast.{n}: name: and tag_color: make the tag")
        out["cast"][n] = {**p, "look": look, "outfits": ps.table(p.get("outfits"), f"{where}: cast.{n}.outfits")}  # fmt: skip
    if not out["cast"]:
        fail(f"{where}: cast: at least one person")
    for n, p in ps.table(data.get("places"), f"{where}: places").items():
        p = told(ps.table(p, f"{where}: places.{n}"), f"{where}: places.{n}", ("about",))  # fmt: skip
        if "kind" not in p:
            fail(f"{where}: places.{n}: kind: what kind of place it is")
        out["places"][n] = p
    return out


def load(name):
    file = root() / named(name) / FILE
    if not file.is_file():
        there = ", ".join(all_names()) or "none yet: prod series put <file.yaml>"
        fail(f"series: no {name} (there: {there})")
    text = file.read_text(encoding="utf-8")
    return {**check(ps.load_yaml(text, f"series {name}")), "text": text}


def all_names():
    return sorted(d.name for d in root().iterdir() if (d / FILE).is_file()) if root().is_dir() else []  # fmt: skip


def person(p):
    """character:, friend: or third: of a story, from who is in the series."""
    out = people.look(copy.deepcopy(p["look"]), "cast.look")
    if p.get("name"):
        out["tag"] = {"text": p["name"], **({"color": p["tag_color"]} if p.get("tag_color") else {})}  # fmt: skip
    return out


def expand(data):
    """(the story with the names of its series put in, the series or None)."""
    data = people.bring(data)
    if data.get("series") is None:
        if data.get("cast") is not None or data.get("episode") is not None:
            fail("cast and episode go with series: the name of the series")
        return data, None
    series = {**load(data["series"]), "name": data["series"]}
    data = {**copy.deepcopy(series["usual"]), **copy.deepcopy(data)}
    if series["moves"]:
        data["moves"] = {**copy.deepcopy(series["moves"]), **ps.table(data.get("moves"), "moves")}  # fmt: skip
    names = [data["cast"]] if isinstance(data.get("cast"), str) else data.get("cast")
    if not isinstance(names, list) or not 1 <= len(names) <= 3 or len({str(n) for n in names}) < len(names):  # fmt: skip
        fail(f"cast: one to three of {', '.join(series['cast'])}")
    roles = {}
    for who, n in zip(talk.WHO, names):
        if n not in series["cast"]:
            fail(f"cast: no {n} in the series (there: {', '.join(series['cast'])})")
        roles[n] = who
        k = ROLES[who]
        data[k] = {**person(series["cast"][n]), **ps.table(data.get(k), k)}
    series["roles"] = {who: n for n, who in roles.items()}
    e = ps.table(data.get("episode"), "episode", KEYS["episode"])
    if "number" in e:
        ps.number(e["number"], "episode.number", 0, 9999)
    for k in ("title", "happened"):
        if not isinstance(e.get(k, ""), str):
            fail(f"episode.{k}: words")
    if "place" in data:
        data["place"] = place(data["place"], series, "place")
    shots = ps.table(data.get("shots"), "shots")
    data["shots"] = {n: shot(s, f"shots.{n}", series, roles) for n, s in shots.items()}
    return data, series


def place(v, series, where):
    """A place of the series by its name, with what the shot changes of it."""
    if isinstance(v, str):
        v = {"is": v}
    if not isinstance(v, dict) or "is" not in v:
        return v
    if v["is"] not in series["places"]:
        fail(f"{where}: no place {v['is']!r} in the series (there: {', '.join(series['places']) or 'none'})")  # fmt: skip
    base = {k: x for k, x in series["places"][v["is"]].items() if k != "about"}
    return {**base, **{k: x for k, x in v.items() if k != "is"}}


def dressed(v, who, series):
    """An outfit of that person by its name."""
    n = series["roles"].get(who)
    own = series["cast"][n]["outfits"] if n else {}
    return copy.deepcopy(own[v]) if isinstance(v, str) and v in own else v


def changes(v, alone, series, role):
    """morph: with roles in the place of names, and the outfits of that person by their names."""
    out = []
    for r in v if isinstance(v, list) else [v]:
        r = dict(r) if isinstance(r, dict) else {"into": r}
        if "who" in r:
            r["who"] = role(r["who"])
        if isinstance(into := r.get("into"), str):
            one = r.get("who", "me")
            one = alone if one == "me" or not isinstance(one, str) else one
            r["into"] = role(into) if role(into) != into else dressed(into, one, series)
        out.append(r)
    return out


def shot(s, where, series, roles, me="me", talking=False):
    """A shot, a half or a line of it with roles in the place of names."""
    if not isinstance(s, dict):
        return s
    s = dict(s)

    def role(v):
        return roles.get(v, v) if isinstance(v, str) else v

    if "who" in s:
        s["who"] = [role(x) for x in s["who"]] if isinstance(s["who"], list) else role(s["who"])  # fmt: skip
    # outside of talk a camera is a kind of picture, whoever has that name
    for k in ("gaze", "by", *(["camera"] if talking else [])):
        if k in s:
            s[k] = role(s[k])
    if isinstance(s.get("ride"), dict) and "driver" in s["ride"]:
        s["ride"] = {**s["ride"], "driver": role(s["ride"]["driver"])}
    if "place" in s:
        s["place"] = place(s["place"], series, f"{where}.place")
    if "outfit" in s:
        one = s["who"] if isinstance(s.get("who"), str) else me
        s["outfit"] = dressed(s["outfit"], one, series)
    if s.get("morph") is not None:
        s["morph"] = changes(s["morph"], s["who"] if isinstance(s.get("who"), str) else me, series, role)  # fmt: skip
    for k in ("friend", "third"):
        if isinstance(s.get(k), dict):
            s[k] = shot(s[k], f"{where}.{k}", series, roles, k)
    for k in ("do", "talk", "split", "touch"):
        if isinstance(s.get(k), list):
            rows = s[k]
            if (
                k == "split"
            ):  # the left half shows the first one, the right one the second
                rows = [{"who": who, **({"do": x} if isinstance(x, str) else x)} if isinstance(x, (str, dict)) else x for who, x in zip(("me", "friend"), rows)] + rows[2:]  # fmt: skip
            s[k] = [shot(x, f"{where}.{k} {i + 1}", series, roles, talking=k == "talk") for i, x in enumerate(rows)]  # fmt: skip
        elif isinstance(s.get(k), dict):
            s[k] = shot(s[k], f"{where}.{k}", series, roles)
    return s


# ---------- what the episodes were ----------


def episodes(name):
    """{project: what is known of it}, in the order they were first made."""
    try:
        got = json.loads((root() / named(name) / "episodes.json").read_text("utf-8"))
        return {k: v for k, v in got.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


@contextlib.contextmanager
def alone(name):
    """One at a time changes the files of a series: two clips can be ready together."""
    folder = root() / named(name)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".lock").open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield folder


def save(path, text):
    part = path.with_name(f".{path.name}.part")
    part.write_text(text, encoding="utf-8")
    part.replace(path)


def remember(series, data, spec, project, version, seconds):
    """Writes down what this episode was, after its clip is made; made again, it takes its own place."""
    e = data.get("episode") or {}
    row = {
        "first": datetime.date.today().isoformat(),
        "version": version,
        "seconds": round(seconds, 1),
        **{k: e[k] for k in ("number", "title", "happened") if k in e},
        "cast": [series["roles"][w] for w in talk.WHO if w in series["roles"]],
        "looks": {
            series["roles"][w]: spec[ROLES[w]] for w in talk.WHO if w in series["roles"]
        },
    }
    with alone(series["name"]) as folder:
        rows = episodes(series["name"])
        rows[project] = {**row, "first": rows.get(project, {}).get("first", row["first"])}  # fmt: skip
        save(folder / "episodes.json", json.dumps(rows, ensure_ascii=False, indent=1) + "\n")  # fmt: skip


# ---------- prod series ----------


def show(name):
    s = load(name)
    out = [f"{name}: {s.get('title', '')}".rstrip(": ")]
    out += [f"  {k}: {s[k]}" for k in ("about", "tone") if s.get(k)]
    out += [f"  rule: {x}" for x in s["rules"]]
    out += [f"  never said: {', '.join(s['avoid'])}"] if s["avoid"] else []
    out.append("cast")
    for n, p in s["cast"].items():
        out.append(f"  {n} ({p.get('name', '-')}): {p.get('about', '')}")
        out += [f"      speaks: {p['speaks']}"] if p.get("speaks") else []
        out += [f"      outfits: {', '.join(p['outfits'])}"] if p["outfits"] else []
    out.append("places")
    out += [f"  {n} ({p['kind']}): {p.get('about', '')}" for n, p in s["places"].items()]  # fmt: skip
    if s["moves"]:
        out.append("moves")
        out += [f"  {n}: {(m or {}).get('about', '')}" for n, m in s["moves"].items()]
    out.append("episodes")
    for project, e in episodes(name).items():
        number = f"{e['number']}. " if "number" in e else ""
        out.append(f"  {number}{e.get('title', project)} ({project}, {e.get('first')}, {e.get('seconds')} s, {' '.join(e.get('cast', []))})")  # fmt: skip
        out += [f"      then: {e['happened']}"] if e.get("happened") else []
    return "\n".join(out)


def try_out(data):
    """A story with everybody, every outfit and every place in it is read: a mistake shows now."""
    import tempfile

    import prod_stickman as sm

    with tempfile.TemporaryDirectory() as tmp:
        files = (
            "music",
            "intro",
            "outro",
        )  # these can name files that only a project has
        usual = {"moves": data["moves"], **{k: v for k, v in data["usual"].items() if k not in files}}  # fmt: skip
        if "place" in usual:
            usual["place"] = place(usual["place"], data, "usual.place")
        for k in files:
            v = data["usual"].get(k)
            tries = [v]
            if (
                isinstance(v, dict) and k != "music"
            ):  # the rest of a card is looked at without its files
                bare = {x: y for x, y in v.items() if x not in ("voice", "logo")}
                if bare.get("title") in (None, "none", False):
                    bare["title"] = "-"  # a card of only a logo
                tries.append({**bare, "logo": "none"})
            for one in tries:
                try:
                    sm.read_story({**usual, k: one, "shots": {"a": {"seconds": 1}}}, pathlib.Path(tmp))  # fmt: skip
                except SystemExit as e:
                    if "not in the project" not in str(e):
                        fail(f"usual: {e}")
        for n, p in data["cast"].items():
            for name, look in [("look", None), *p["outfits"].items()]:
                shot = {"seconds": 1, **({"outfit": look} if look is not None else {})}
                try:
                    sm.read_story({**usual, "character": person(p), "shots": {"a": shot}}, pathlib.Path(tmp))  # fmt: skip
                except SystemExit as e:
                    fail(f"cast.{n}, {name}: {e}")
        sm.read_moves(data["moves"])
        for n in data["places"]:
            sm.read_place(place(n, data, n), f"places.{n}")


def put(text):
    data = check(ps.load_yaml(text, FILE))
    name = named(data.get("series"))
    try_out(data)
    with alone(name) as folder:
        file = folder / FILE
        if file.is_file():
            old = file.read_text(encoding="utf-8")
            if old == text:
                return f"{name}: as it was"
            (folder / "history").mkdir(exist_ok=True)
            when = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            save(folder / "history" / f"{when}.yaml", old)
        save(file, text)
    return f"{name}: kept, {len(data['cast'])} people, {len(data['places'])} places"


def main(argv):
    match argv:
        case []:
            for n in all_names():
                print(f"{n}: {load(n).get('title', '')} ({len(episodes(n))} episodes)")
        case ["show", name]:
            print(show(name))
        case ["get", name]:
            load(name)
            sys.stdout.write((root() / name / FILE).read_text(encoding="utf-8"))
        case ["put", "-"]:
            print(put(sys.stdin.buffer.read().decode("utf-8-sig")))
        case ["put", file]:
            print(put(pathlib.Path(file).read_text(encoding="utf-8-sig")))
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
