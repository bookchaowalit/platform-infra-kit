"""The character library: who there is, what they look like, their files, and what is still missing.

  prod character                                   everybody; also list [words] [--tag species=robot] [--project p]
                                                   [--universe u] [--collection c] [--status approved] [--archived]
  prod character show <who> [--project p] [--work game-2d]      the record in short, the 13 steps, what is missing
  prod character get <who> [--variant v] [--project p] [--version 3]    the record as YAML, to change it
  prod character new <file.yaml> [--template mascot] [--slug s] [--twin]
  prod character edit <who> <changes.yaml> [--if-version 3] [--note why]     only what is different
  prod character history|archive|unarchive|alike <who>; restore <who> <version>
  prod character draft <slug> "brief"              an AI on our own machine writes the record and draws it (a job)
  prod character make <who> [KINDS=a,b] [VARIANT=v] [FOR=project] [WORK=game-3d] [STYLE=clay] [IDEAS=4]
                                                   draws all that is missing and keeps it (a job, no cost)
  prod character files <who>; add <who> <kind> <file> [--label l] [--variant v] [--project p] [--tool t]
                 [--licence l] [--made-by who] [--ai yes --model m] [--commercial yes|no] [--fixed yes]
  prod character share <file number> <who>..       a rig, a prop or a texture that others use as it is
  prod character tags <who> [--yes]                tags that the texts speak of; check <who>|--all  looks at the files
  prod character tasks <who> [--project p] [--work w] [--goal 22] [--yes]     a task for each open step
  prod character review <who> concept|final approved|changes|rejected ["what to change"]; file <number> <verdict>
  prod character project|universe <id> [--name n] [--work short] [--universe u] [--about a]; projects
  prod character join <who> <project> [--work w] [--role hero]; leave <who> <project>
  prod character collect <name> <who>.. [--out yes]; collections
  prod character export <who> [--project p]        a folder with the record, the files and their licences
  prod character pack <who>..; unpack <file.zip>   to another library and back
  prod character page                              the gallery with filters, pictures, moves and models
  prod character terms [dimension]; kinds; works; templates; dictionary; samples --yes; twins; health

--json gives any answer as JSON. The library is on WSL in ~/art/characters."""

import json
import os
import pathlib
import shutil
import sys
import tempfile

import yaml

import prod_character_rules as rules
import prod_character_store as cs
import prod_character_terms as words
from prod_character_terms import Wrong

HERE = pathlib.Path(__file__).resolve().parent
FLAGS = {"json", "yes", "twin", "archived", "all"}  # those without a value


def samples():
    return yaml.safe_load((HERE / "prod_character_samples.yaml").read_text("utf-8"))


def options(argv):
    """(words, {option: value}): --tag may be there more than once."""
    out, opt, it = [], {"tag": []}, iter(argv)
    for a in it:
        if not a.startswith("--") or a == "--":
            out.append(a)
            continue
        k, eq, v = a[2:].partition("=")
        k = k.replace("-", "_")
        if k in FLAGS:
            opt[k] = True
            continue
        if not eq:
            v = next(it, None)
            if v is None:
                raise Wrong(f"--{k}: needs a value")
        if k == "tag":
            opt["tag"].append(v)
        else:
            opt[k] = v
    return out, opt


def only(opt, *names):
    odd = set(opt) - {"json", "tag", *names} - set()
    if odd or (opt["tag"] and "tag" not in names):
        raise Wrong(f"no option {', '.join('--' + o for o in sorted(odd)) or '--tag'} here (prod character help)")  # fmt: skip
    return {k: opt[k] for k in names if k in opt and k != "tag"}


def table(file):
    text = sys.stdin.read() if file == "-" else pathlib.Path(file).read_text("utf-8-sig")  # fmt: skip
    try:
        got = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise Wrong(f"{file}: {e}") from None
    if not isinstance(got, dict):
        raise Wrong(f"{file}: a table: name:, about:, tags: ..")
    return got


def asked_tags(rows):
    out = {}
    for r in rows:
        d, eq, t = r.partition("=")
        if not eq:
            got = words.find(d)
            if not got:
                raise Wrong(f"--tag {r}: dimension=term, or a term that there is")
            d, t = got[0]
        out.setdefault(d, []).extend(t.split(","))
    return out


def from_template(name):
    there = samples()["templates"]
    if name not in there:
        raise Wrong(f"no template {name!r}: {', '.join(there)}")
    return there[name]["record"]


def row(c):
    t = c.get("tags", {})
    return f"{c['id']}  {c['slug']:<20} {c['name']}  v{c['version']} {c['status']}  {', '.join([*t.get('species', [])[:2], *t.get('style', [])[:1], *t.get('role', [])[:1]])}"  # fmt: skip


MARK = {"done": "✔", "open": "○", "not needed": "–"}


def shown(c, p, files):
    out = [f"{c['name']} ({c['slug']}, {c['id']}) v{c['version']} {c['status']}: {p['readiness']}, {p['done']}/{p['of']}", c.get("about", "")]  # fmt: skip
    dims = words.terms()["dimensions"]
    out += [f"  {dims[d]['th']}: {', '.join(dims[d]['terms'][t]['th'] for t in ts)}" for d, ts in c["tags"].items()]  # fmt: skip
    if c.get("variants"):
        out.append("  variants: " + ", ".join(f"{n} ({v['kind']})" for n, v in c["variants"].items()))  # fmt: skip
    if c.get("projects"):
        out.append("  projects: " + ", ".join(x["project"] for x in c["projects"]))
    out += [f"  made with: {', '.join(f'{t}: {by}' for t, by in rules.how_made(c, p['work']))}", ""]  # fmt: skip
    for i, s in enumerate(p["steps"], 1):
        out.append(f"  {MARK[s['state']]} {i:>2}. {s['th']}" + (f": {'; '.join(s['open'][:4])}" if s["open"] else ""))  # fmt: skip
    out += ["", f"  files: {len(files)}; missing: {', '.join(p['missing']) or 'none'}" + (f"; of an older look: {', '.join(p['old_look'])}" if p["old_look"] else "")]  # fmt: skip
    return "\n".join(out)


def export(store, ref, to, project=""):
    """A folder that a person or a game takes: the record, every file, and whose it all is."""
    c = store.get(ref, project=project or None)
    to = pathlib.Path(to).resolve() / (c["slug"] + (f"_{project}" if project else ""))
    files = [a for a in store.assets(ref) if a["status"] != "rejected" and a["project"] in ("", project)]  # fmt: skip
    if not files:
        raise Wrong(f"{c['slug']}: no files yet: prod character make {c['slug']}")
    if to.exists() and not (to / "files.json").is_file() and any(to.iterdir()):
        raise Wrong(f"{to}: there is something else in it: take another folder")
    end = to
    end.parent.mkdir(parents=True, exist_ok=True)
    to = pathlib.Path(tempfile.mkdtemp(prefix=f".{end.name}.", dir=end.parent))
    to.chmod(0o755)
    names = {}
    for (
        a
    ) in files:  # two of the same name (made by hand, or by an older program) stay two
        if names.setdefault(a["name"], a["asset"]) != a["asset"]:
            a["name"] = f"{a['asset']}_{a['name']}"
    rights = [f"# {c['name']} ({c['slug']} v{c['version']})", "", *(f"- {k}: {v}" for k, v in c.get("rights", {}).items()), "", "| file | from | licence | AI | commercial |", "|---|---|---|---|---|"]  # fmt: skip
    for a in files:
        shutil.copyfile(a["path"], to / a["name"])
        s = a["source"]
        rights.append(f"| {a['name']} | {s.get('tool') or s.get('made_by') or '?'} | {s.get('licence') or '?'} | {s.get('model', 'yes') if s.get('ai') else 'no'} | {'no' if s.get('commercial') is False else 'yes' if s.get('commercial') else '?'} |")  # fmt: skip
    gaps = rules.rights_gaps(c, files)
    rights += ["", "## Open before it is sold or posted", "", *(f"- {g}" for g in gaps)] if gaps else []  # fmt: skip
    (to / "RIGHTS.md").write_text("\n".join(rights) + "\n", "utf-8")
    (to / "character.yaml").write_text(yaml.safe_dump(c, allow_unicode=True, sort_keys=False), "utf-8")  # fmt: skip
    (to / "files.json").write_text(json.dumps([{k: v for k, v in a.items() if k != "path"} for a in files], ensure_ascii=False, indent=1), "utf-8")  # fmt: skip
    old = to.with_name(to.name + ".old")
    if end.exists():
        was = {f["name"] for f in json.loads((end / "files.json").read_text("utf-8"))} if (end / "files.json").is_file() else set()  # fmt: skip
        for x in list(end.iterdir()):  # what somebody else put there stays
            if x.name not in was | {"files.json", "RIGHTS.md", "character.yaml"} and not (to / x.name).exists():  # fmt: skip
                x.rename(to / x.name)
        end.rename(old)
    to.rename(end)
    shutil.rmtree(old, ignore_errors=True)
    store.note(ref, "exported", project=project, files=len(files), seen=rules.seen(files, c), version=c["version"])  # fmt: skip
    return {"folder": str(end), "files": len(files), "open_rights": gaps}


def dictionary():
    """The data dictionary: every field, word, kind of file and kind of work, as Markdown."""
    b, dims = rules.book(), words.terms()["dimensions"]
    out = ["# Character library: data dictionary", "", "Written by `prod character dictionary` from `prod_character_*.yaml`; a test compares the two. How it all fits together: [CHARACTERS.md](CHARACTERS.md).", "", "## Fields of a record", "", "| field | kind | Thai | what it holds |", "|---|---|---|---|"]  # fmt: skip
    out += [f"| `{k}` | {f['kind']} | {f['th']} | {f.get('about', '')} |" for k, f in words.fields().items()]  # fmt: skip
    out += ["", "## Kinds of files", "", "| kind | Thai | endings | made by |", "|---|---|---|---|"]  # fmt: skip
    out += [f"| `{k}` | {v['th']} | {' '.join(rules.endings()[k])} | {v['by']} |" for k, v in b["kinds"].items()]  # fmt: skip
    out += ["", "## Kinds of work and what each needs", "", "For a person with two legs who speaks, wears clothes and holds something; who has no hands or no face needs less.", "", "| work | medium | method | files |", "|---|---|---|---|"]  # fmt: skip
    who = {"tags": {"structure": ["bipedal"], "species": ["human"]}, "look": {"build": "person", "outfit": "casual"}, "clothing": "x", "props": ["x"]}  # fmt: skip
    out += [f"| `{k}` {w['th']} | {w['medium']} | {w['method']} | {', '.join(rules.needed(who, work=k))} |" for k, w in b["works"].items()]  # fmt: skip
    out += ["", "## Steps of the production", "", *(f"{i}. {s['name']} ({s['th']})" for i, s in enumerate(b["steps"], 1))]  # fmt: skip
    for d, s in dims.items():
        out += ["", f"## `{d}` {s['th']}{': only one' if s['one'] else ''}", "", "| term | Thai | group | meaning |", "|---|---|---|---|"]  # fmt: skip
        out += [f"| `{t}` | {x['th']} | {x['group']} | {x['about']} |" for t, x in s["terms"].items()]  # fmt: skip
    return "\n".join(out)


def known_work(work):
    if work and work not in rules.book()["works"]:
        raise Wrong(f"--work: {', '.join(rules.book()['works'])}")


def by_ai(changes, new):
    """What an AI may not write by itself: whose it is and whether it may be sold is a person's word."""
    r = changes.get("rights")
    if not cs.who().startswith("ai") or not r:
        return
    if not new:
        raise Wrong("rights: a person writes these down: prod character edit <who> <changes.yaml>")  # fmt: skip
    if isinstance(r, dict) and r.get("commercial", "ask") not in ("ask", "no", False):
        raise Wrong("rights.commercial: a person says yes: leave it at ask")


def seed(store):
    """The original sample characters, with their universe, projects and collections; who is there already stays."""
    d, made = samples(), []
    for kind, there in (("universe", d["universes"]), ("project", d["projects"])):
        for k, v in there.items():
            if not store.one("select 1 from place where id=?", k):
                store.place(kind, k, **v)
    rights = {"owner": "owner of this library", "made_by": "written for this library, drawn by program", "basis": "original design", "licence": "own work", "commercial": "ask", "ai": {"used": True, "tools": ["Claude: names, texts and design data"], "human": "not yet approved"}}  # fmt: skip
    for k, c in d["characters"].items():
        if not store.one("select 1 from character where slug=?", k):
            store.create({**c, "rights": rights}, k, "original sample")
            made.append(k)
    for a, b, kind in d["relations"]:
        c = store.get(a)
        if not any(x["to"] == b for x in c.get("relations", [])):
            store.edit(a, {"relations": [*c.get("relations", []), {"to": b, "kind": kind}]})  # fmt: skip
    for n, who in d["collections"].items():
        store.collect(n, who)
    return made


def answer(store, argv):
    """(what a program gets, the same for people)."""
    import prod_character_ai as ai

    args, opt = options(argv)
    cmd, *rest = args or ["list"]

    def lines(got, how=str):
        return got, "\n".join(how(x) for x in got) or "none"

    match cmd, rest:
        case "list", _:
            o = only(opt, "tag", "project", "universe", "collection", "status", "archived", "relation")  # fmt: skip
            return lines(store.search(" ".join(rest), asked_tags(opt["tag"]), **o), row)
        case "show", [who]:
            o = only(opt, "project", "work")
            c = store.get(who, project=o.get("project"))
            p, files = rules.progress(store, who, **o), store.assets(who)
            return {"character": c, "progress": p, "files": files}, shown(c, p, files)
        case "get", [who]:
            c = store.get(who, **only(opt, "variant", "project", "version"))
            return c, yaml.safe_dump(c, allow_unicode=True, sort_keys=False, width=100)
        case "new", [file]:
            o = only(opt, "template", "slug", "twin", "note")
            data = table(file)
            if t := o.get("template"):
                data = cs._over(from_template(t), data)
            by_ai(data, True)
            for p in data.get("projects") or []:
                known_work(p.get("work") if isinstance(p, dict) else None)
            c = store.create(data, o.get("slug"), o.get("note", "created"), o.get("twin", False))  # fmt: skip
            return c, f"made: {row(c)}"
        case "edit", [who, file]:
            o = only(opt, "if_version", "note")
            data = table(file)
            by_ai({"rights": data["rights"] or {"": ""}} if "rights" in data else {}, False)  # fmt: skip
            for p in data.get("projects") or []:
                known_work(p.get("work") if isinstance(p, dict) else None)
            c = store.edit(who, data, o.get("if_version"), o.get("note", ""))
            return c, f"kept: {row(c)}"
        case "history", [who]:
            only(opt)
            return lines(store.history(who), lambda h: f"v{h['version']}  {h['at']}  {h['by']}  {h['note']}  ({', '.join(h['changed'])})")  # fmt: skip
        case "restore", [who, version]:
            only(opt)
            c = store.restore(who, version)
            return c, f"kept: {row(c)}"
        case (("archive" | "unarchive"), [who]):
            only(opt)
            c = store.archive(who, cmd == "archive")
            return c, f"{'put away' if c['archived'] else 'back'}: {c['slug']}"
        case "alike", [who]:
            only(opt)
            return lines(store.alike(store.get(who), store.get(who)["id"], 0.3), lambda x: f"{x['slug']}  {x['score']:.0%}  {x['why']}")  # fmt: skip
        case "files", [who]:
            only(opt)
            return lines(store.assets(who), lambda a: f"{a['asset']:>4}  {a['name']}  {a['size'] // 1024 or 1} KB  {a['status']}{'  shared by ' + a['character'] if a['shared'] else ''}")  # fmt: skip
        case "add", [who, kind, file]:
            o = only(opt, "label", "variant", "project", "note", "tool", "licence", "made_by", "ai", "model", "commercial", "fixed", "prompt")  # fmt: skip
            source = {k: o[k] for k in ("tool", "licence", "made_by", "model", "prompt") if k in o}  # fmt: skip
            for k in ("ai", "commercial", "fixed"):
                if k in o:
                    if o[k] not in ("yes", "no"):
                        raise Wrong(f"--{k}: yes or no")
                    source[k] = o[k] == "yes"
            a = store.add(who, kind, file, o.get("variant", ""), o.get("project", ""), o.get("label", ""), source, o.get("note", ""), rules.endings())  # fmt: skip
            return a, f"kept: {a['name']} (file {a['asset']})"
        case "share", [number, *who] if who:
            only(opt)
            a = store.share(number, who)
            return a, f"{a['name']}: used by {', '.join(who)}"
        case "tags", [who]:
            o = only(opt, "yes")
            got = ai.tag_ideas(store.get(who))
            if o.get("yes") and got:
                c = store.get(who)
                store.edit(who, {"tags": {d: list(dict.fromkeys([*c["tags"].get(d, []), *t])) for d, t in got.items()}}, note="tags from its texts")  # fmt: skip
            return got, "\n".join(f"{d}: {', '.join(t)}" for d, t in got.items()) + ("" if o.get("yes") else "\nto keep them: --yes") if got else "nothing new"  # fmt: skip
        case "check", _ if rest or opt.get("all"):
            o = only(opt, "all")
            got = [ai.check(store, w) for w in ([c["slug"] for c in store.search()] if o else rest)]  # fmt: skip
            return lines(got, lambda x: "\n".join([f"{x['character']}: {x['files']} files, {len(x['bad']) or 'nothing'} wrong", *(f"  {b}" for b in x["bad"])]))  # fmt: skip
        case "tasks", [who]:
            o = only(opt, "project", "work", "goal", "yes")
            got = ai.tasks(store, who, o.get("project"), o.get("work"), o.get("goal", ""), o.get("yes", False))  # fmt: skip
            return got, "\n".join(f"{MARK[r['state']]} {r['title']}: {r['do']}{' #' + str(r['task']) if r['task'] else ''}" for r in got) + ("" if o.get("yes") else "\nto make them: --yes")  # fmt: skip
        case "review", [who, "file", number, verdict, *note]:
            only(opt)
            r = store.review(who, "file", verdict, " ".join(note), int(number))
            return r, f"written down: file {number} {verdict}"
        case "review", [who, stage, verdict, *note]:
            only(opt)
            r = store.review(who, stage, verdict, " ".join(note))
            return r, f"written down: {stage} {verdict} (version {r['version']})"
        case (("project" | "universe"), [pid]):
            o = only(opt, "name", "work", "universe", "about", "task")
            known_work(o.get("work"))
            p = store.place(cmd, pid, **o)
            return p, f"kept: {cmd} {pid}"
        case "projects", []:
            only(opt)
            return lines([*store.places("universe"), *store.places("project")], lambda p: f"{p['kind']:<9} {p['id']}  {p['name']}  {p['work'] or ''}  {p['universe'] or ''}")  # fmt: skip
        case "join", [who, project]:
            o = only(opt, "work", "role")
            known_work(o.get("work"))
            c = store.join(who, project, o.get("work"), {"role": o["role"].split(",")} if "role" in o else None)  # fmt: skip
            return c, f"{c['slug']} is in {project}"
        case "leave", [who, project]:
            only(opt)
            return store.leave(who, project), f"{who} is out of {project}"
        case "collect", [name, *who] if who:
            got = store.collect(name, who, "out" in only(opt, "out"))
            return got, f"{name}: {', '.join(got) or 'empty'}"
        case "collections", []:
            only(opt)
            got = store.collections()
            return got, "\n".join(f"{k}: {', '.join(v)}" for k, v in got.items()) or "none"  # fmt: skip
        case "export", [who]:
            o = only(opt, "project", "to")
            got = export(store, who, o.get("to") or store.root / "export", o.get("project", ""))  # fmt: skip
            return got, f"{got['files']} files in {got['folder']}" + "".join(f"\n  open: {g}" for g in got["open_rights"][:8])  # fmt: skip
        case "pack", who if who:
            o = only(opt, "to")
            to = pathlib.Path(o.get("to") or store.root / "export" / f"{who[0]}{'-and-more' if who[1:] else ''}.zip")  # fmt: skip
            to = to.resolve()
            to.parent.mkdir(parents=True, exist_ok=True)
            got = cs.pack(store, who, to)
            return got, f"{got['characters']} characters, {got['files']} files in {got['file']}"  # fmt: skip
        case "unpack", [file]:
            only(opt)
            got = cs.unpack(store, file)
            return got, json.dumps(got, ensure_ascii=False)
        case "page", []:
            import prod_character_page

            got = prod_character_page.make(store, only(opt, "to").get("to") or store.root / "page")  # fmt: skip
            return got, f"{got['characters']} characters in {got['file']}"
        case "terms", _:
            only(opt)
            dims = words.terms()["dimensions"]
            if rest and rest[0] not in dims:
                raise Wrong(f"no dimension {rest[0]!r}: {', '.join(dims)}")
            if not rest:
                return dims, "\n".join(f"{d:<12} {s['th']}: {len(s['terms'])} terms{', only one' if s['one'] else ''}" for d, s in dims.items())  # fmt: skip
            return dims[rest[0]], "\n".join(f"{t:<24} {x['th']}: {x['about']}" for t, x in dims[rest[0]]["terms"].items())  # fmt: skip
        case (("kinds" | "works"), []):
            only(opt)
            got = rules.book()[cmd]
            return got, "\n".join(f"{k:<14} {v['th']}" for k, v in got.items())
        case "dictionary", []:
            only(opt)
            text = dictionary()
            return {"markdown": text}, text
        case "templates", []:
            only(opt)
            got = samples()["templates"]
            return got, "\n".join(f"{k:<14} {v['about']}" for k, v in got.items())
        case "samples", []:
            if not only(opt, "yes").get("yes"):
                there = samples()["characters"]
                return list(there), "\n".join(f"{k:<14} {v['about']}" for k, v in there.items()) + "\nto put them into the library: --yes"  # fmt: skip
            got = seed(store)
            return got, f"made: {', '.join(got) or 'none, all are there'}"
        case "twins", []:
            only(opt)
            return lines(store.twins(), lambda t: f"{t['score']:.0%}  {', '.join(t['names'])}")  # fmt: skip
        case "health", []:
            only(opt)
            bad = [*store.check(), *rules.lint()]
            n = len(store.search(most=100000))
            return {"characters": n, "bad": bad}, "\n".join(bad) or f"{n} characters: whole"  # fmt: skip
        case ("events", []) | ("events", [_]):
            only(opt)
            return lines(store.events(*rest), lambda e: f"{e['at']}  {e['by']}  {e['what']}  {json.dumps(e['detail'], ensure_ascii=False)}")  # fmt: skip
    raise Wrong(f"{' '.join(args)}: prod character help lists what there is")


# ---------- the job: prod ai character <project> ----------


def character(src, out):
    """Draws a character of the library and keeps the files there. CHARACTER=<who>; without it brief.txt in the
    project is made into a new one by the language model (offline, GPU; SLUG=name-of-it, TEXT_LANG=th).
    KINDS=concept,sprites (else all that is missing for WORK= or FOR=<project>) VARIANT=winter STYLE=clay IDEAS=4
    Output: every file, character.yaml and what is still missing in missing.txt; all of it is in the library too."""
    from prod_3d import fail

    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    store = cs.Store()
    try:
        _job(store, pathlib.Path(src), out, os.environ)
    except Wrong as e:
        fail(f"character: {e}")
    finally:
        store.close()


def _job(store, src, out, env):
    import prod_character_ai as ai
    import prod_character_build as build

    ref, work = env.get("CHARACTER", "").strip(), env.get("WORK", "").strip() or None
    project, variant, style = (env.get(k, "").strip() for k in ("FOR", "VARIANT", "STYLE"))  # fmt: skip
    kinds = [k for k in env.get("KINDS", "").replace(" ", "").split(",") if k] or None
    if not ref:
        folder = src if src.is_dir() else src.parent
        brief = folder / pathlib.PurePath(env.get("BRIEF_FILE") or "brief.txt").name
        if not brief.is_file():
            raise Wrong("CHARACTER=<who>, or push a brief.txt for a new one")
        lang = {"th": "Thai", "en": "English"}.get(env.get("TEXT_LANG", "th"), "Thai")
        data, odd = ai.draft(brief.read_text("utf-8-sig"), ai.model(), lang)  # fmt: skip
        _let_go()
        slug = env.get("SLUG", "").strip() or None
        c = store.create(data, slug, "drafted from a brief")
        ref = c["slug"]
        print(f"new: {row(c)}")
        if odd:
            print("left out, not in the library's words: " + "; ".join(odd))
        kinds = kinds or ["concept", "model_sheet", "turnaround", "silhouette", "palette", "style_guide"]  # fmt: skip
    variants = [variant]
    if n := env.get("IDEAS", "").strip():
        c = store.get(ref)
        if not n.isdigit():
            raise Wrong("IDEAS: a number from 1 to 12")
        new = ai.ideas(c, int(n))
        store.edit(ref, {"variants": new}, note=f"{n} other looks to choose from")
        variants, kinds = list(new), kinds or ["concept"]
    got = {"made": [], "skipped": []}
    for v in variants:
        g = build.build(store, ref, kinds, v, project, work, style or None)
        got["made"] += g["made"]
        got["skipped"] += g["skipped"]
    for a in got["made"]:
        shutil.copyfile(a["path"], out / a["name"])
    checked = ai.check(store, ref)
    c, p = store.get(ref), rules.progress(store, ref, project or None, work)
    (out / "character.yaml").write_text(yaml.safe_dump(c, allow_unicode=True, sort_keys=False, width=100), "utf-8")  # fmt: skip
    (out / "missing.txt").write_text(shown(c, p, store.assets(ref)) + "\n", "utf-8")
    print(f"{ref}: {len(got['made'])} files kept in the library; {len(checked['bad']) or 'nothing'} wrong; missing: {', '.join(p['missing']) or 'none'}")  # fmt: skip
    for k, why in got["skipped"]:
        print(f"  {k}: not made: {why}")


def _let_go():
    """The language model leaves the GPU to Blender."""
    import gc

    gc.collect()
    try:
        import torch

        torch.cuda.empty_cache()
    except ImportError:
        pass


def main(argv):
    if argv[:1] in (["help"], ["--help"], ["-h"]):
        print(__doc__)
        return 0
    store = cs.Store()
    try:
        got, said = answer(store, argv)
        print(json.dumps(got, ensure_ascii=False, indent=1) if "--json" in argv else said)  # fmt: skip
        return 0
    except (Wrong, OSError, ValueError) as e:  # a number that is none
        print(f"character: {e}", file=sys.stderr)
        return 2
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
