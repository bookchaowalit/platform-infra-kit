"""The character library: records, versions, variants, projects and files (a part of prod_character.py).

~/art/characters/library.db    SQLite: every record with every version of it, files, reviews, events
                 files/ab/..   the files, each kept once under its sha256, never changed
                 records/      each record as YAML, to read or to bring back
                 backup/       a copy of the database from the first change of each day, 30 of them
                 terms/        your own dimensions, terms and fields

A write names the version that it changes (if_version); an older one is refused, so nobody's work is lost.
Nothing is deleted: a character is put away (archive) and can come back.
"""

import contextlib
import copy
import datetime
import hashlib
import json
import mimetypes
import os
import pathlib
import re
import secrets
import shutil
import sqlite3
import tempfile
import unicodedata

import yaml

import prod_character_rules as rules
import prod_character_terms as words
from prod_character_terms import Wrong, slug

SCHEMA = 1
STATUS = ("draft", "in-review", "approved", "retired")
ASSET_STATUS = ("draft", "in-review", "approved", "rejected", "retired")
VARIANTS = ("costume", "age", "style", "form", "season", "other")
FILE_MOST = 2 * 1024**3
KEEP_DAYS = 30
TABLES = """
create table if not exists meta(key text primary key, value text not null);
create table if not exists character(id text primary key, slug text unique not null, name text not null,
  status text not null, version integer not null, data text not null, archived integer not null default 0,
  created text not null, updated text not null);
create table if not exists revision(character text not null references character(id), version integer not null,
  at text not null, by text not null, note text not null, data text not null, status text not null,
  primary key(character, version));
create table if not exists tag(character text not null references character(id), dimension text not null,
  term text not null, project text not null default '', primary key(character, dimension, term, project));
create index if not exists tag_term on tag(dimension, term);
create table if not exists place(id text primary key, kind text not null check(kind in ('project','universe')),
  name text not null, universe text, work text, about text not null default '', task text not null default '',
  created text not null);
create table if not exists link(character text not null references character(id), project text not null references place(id),
  primary key(character, project));
create table if not exists relation(a text not null references character(id), b text not null references character(id),
  kind text not null, primary key(a, b, kind));
create table if not exists collection(name text not null, character text not null references character(id),
  primary key(name, character));
create table if not exists asset(id integer primary key, character text references character(id), kind text not null,
  variant text not null default '', project text not null default '', label text not null default '',
  shared integer not null default 0, status text not null, version integer not null, created text not null,
  unique(character, kind, variant, project, label));
create table if not exists asset_version(asset integer not null references asset(id), version integer not null,
  sha256 text not null, name text not null, size integer not null, mime text not null, source text not null,
  made_from integer not null, at text not null, by text not null, note text not null, print text not null default '',
  primary key(asset, version));
create index if not exists asset_sha on asset_version(sha256);
create table if not exists asset_use(asset integer not null references asset(id),
  character text not null references character(id), primary key(asset, character));
create table if not exists review(id integer primary key, character text not null references character(id),
  asset integer, stage text not null, verdict text not null, by text not null, at text not null,
  note text not null, version integer not null);
create table if not exists event(id integer primary key, at text not null, by text not null, what text not null,
  character text, detail text not null);
create virtual table if not exists words using fts5(character unindexed, text, tokenize='trigram');
"""


def now():
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def who():
    return os.environ.get("CHARACTER_BY") or os.environ.get("USER") or "unknown"


def named(text, what="name"):
    s = str(text or "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", s):
        raise Wrong(f"{what}: small letters, digits and -, at most 48: not {s!r}")
    return s


def color(v):
    if not isinstance(v, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        raise Wrong(f"palette: a colour as #rrggbb, not {v!r}")
    return v.lower()


def rows(v, where, keys, must):
    if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
        raise Wrong(f"{where}: a list of tables with {', '.join(keys)}")
    for x in v:
        if odd := set(x) - set(keys):
            raise Wrong(f"{where}: unknown {', '.join(sorted(map(str, odd)))}: {', '.join(keys)}")  # fmt: skip
        for k in must:
            if not isinstance(x.get(k), str) or not x[k].strip():
                raise Wrong(f"{where}: {k}: is missing")
    return v


def tidy(data):
    """A record as it is kept: every field known and of its kind."""
    if not isinstance(data, dict):
        raise Wrong("a character is a table: name:, about:, tags: ..")
    spec, out = words.fields(), {}
    data = {k: copy.deepcopy(v) for k, v in data.items() if v is not None}
    for k in ("id", "slug", "status", "version", "created", "updated", "archived"):
        data.pop(k, None)  # kept beside the record
    out["tags"] = words.tags(data.pop("tags", None))
    for f, v in data.items():
        if f not in spec:
            raise Wrong(f"{f}: no such field: put it under custom:, or describe it in terms/ of the library")  # fmt: skip
        kind = spec[f]["kind"]
        if kind == "list" and isinstance(v, str):
            v = [v]
        if kind == "text" and isinstance(v, int | float) and not isinstance(v, bool):
            v = str(v)
        if not isinstance(v, words.KINDS[kind]) or (kind == "number" and isinstance(v, bool)):  # fmt: skip
            raise Wrong(f"{f}: a {kind}")
        if kind == "list" and not all(isinstance(x, str) and x.strip() for x in v):
            raise Wrong(f"{f}: a list of words")
        if spec[f].get("choices") and v not in spec[f]["choices"]:
            raise Wrong(f"{f}: one of {', '.join(map(str, spec[f]['choices']))}")
        v = v.strip() if isinstance(v, str) else v
        if v not in ("", [], {}):
            out[f] = v
    if not out.get("name"):
        raise Wrong("name: a character needs a name")
    if "palette" in out:
        if len(out["palette"]) > 12:
            raise Wrong("palette: 12 colours at most")
        out["palette"] = {str(k): color(v) for k, v in out["palette"].items()}
    a = out.get("anatomy", {})
    for k in ("height_cm", "heads", "legs", "arms", "wings"):
        if k in a and (not isinstance(a[k], int | float) or isinstance(a[k], bool) or a[k] < 0):  # fmt: skip
            raise Wrong(f"anatomy.{k}: a number")
    if a.get("height_cm") == 0:
        raise Wrong("anatomy.height_cm: more than 0")
    if "relations" in out:
        rows(out["relations"], "relations", ("to", "kind", "note"), ("to", "kind"))
    if "timeline" in out:
        rows(out["timeline"], "timeline", ("when", "what", "project"), ("when", "what"))
    if "projects" in out:
        rows(out["projects"], "projects", ("project", "work", "tags", "look", "note"), ("project",))  # fmt: skip
        ids = [p["project"] for p in out["projects"]]
        if len(set(ids)) < len(ids):
            raise Wrong("projects: the same one twice")
        for p in out["projects"]:
            p["tags"] = words.tags(p.get("tags"), f"projects: {p['project']}")
    for n, v in out.get("variants", {}).items():
        named(n, "variants")
        if not isinstance(v, dict) or set(v) - {"kind", "about", "changes"} or v.get("kind") not in VARIANTS:  # fmt: skip
            raise Wrong(
                f"variants: {n}: kind: ({', '.join(VARIANTS)}), about:, changes:"
            )
        if not isinstance(v.setdefault("changes", {}), dict) or set(v["changes"]) & {"variants", "projects", "rights", "relations"}:  # fmt: skip
            raise Wrong(f"variants: {n}: changes: a table of what is different: looks, clothes, tags ..")  # fmt: skip
        tidy({**{k: x for k, x in out.items() if k != "variants"}, **_over({k: x for k, x in out.items() if k != "variants"}, v["changes"])})  # fmt: skip
    r = out.get("rights", {})
    if r.get("commercial", "ask") not in ("yes", "no", "ask", True, False):
        raise Wrong("rights.commercial: yes, no or ask")
    if isinstance(r.get("commercial"), bool):  # yes and no without quotes in YAML
        r["commercial"] = "yes" if r["commercial"] else "no"
    return out


def _over(base, changes):
    """changes laid over base: tables join, everything else is replaced, null takes away."""
    out = copy.deepcopy(base)
    for k, v in changes.items():
        if v is None:
            out.pop(k, None)
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _over(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def text_of(v):
    if isinstance(v, dict):
        return " ".join(f"{text_of(x)}" for x in v.values())
    return " ".join(text_of(x) for x in v) if isinstance(v, list) else str(v)


def plain(text):
    return unicodedata.normalize("NFC", str(text)).lower()


class Store:
    def __init__(self, root=None):
        self.root = pathlib.Path(root) if root else words.root()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.root / "library.db", timeout=30, isolation_level=None)  # fmt: skip
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma foreign_keys=on")
        have = self.db.execute("select name from sqlite_master where name='meta'").fetchone()  # fmt: skip
        if not have:
            self.db.executescript(TABLES)
            self.db.execute("insert or ignore into meta values('schema', ?)", (str(SCHEMA),))  # fmt: skip
        got = int(self.db.execute("select value from meta where key='schema'").fetchone()[0])  # fmt: skip
        if got != SCHEMA:
            raise Wrong(f"the library is of version {got}, this program knows {SCHEMA}: update prod")  # fmt: skip

    def close(self):
        self.db.close()

    @contextlib.contextmanager
    def change(self):
        """All of it or nothing; the day's first change copies the database first."""
        self.daily()
        self.db.execute("begin immediate")
        try:
            yield
        except BaseException:
            self.db.execute("rollback")
            raise
        self.db.execute("commit")

    def daily(self):
        if not self.one("select 1 from character limit 1"):
            return
        folder = self.root / "backup"
        file = folder / f"library-{datetime.date.today():%Y%m%d}.db"
        if file.exists():
            return
        folder.mkdir(exist_ok=True)
        part = file.with_suffix(f".{secrets.token_hex(4)}.part")
        out = sqlite3.connect(part)
        with contextlib.closing(out):
            self.db.backup(out)
        part.replace(file)
        for old in sorted(folder.glob("library-*.db"))[:-KEEP_DAYS]:
            old.unlink()

    def one(self, sql, *a):
        return self.db.execute(sql, a).fetchone()

    def all(self, sql, *a):
        return self.db.execute(sql, a).fetchall()

    def event(self, what, character=None, **detail):
        self.db.execute("insert into event(at,by,what,character,detail) values(?,?,?,?,?)", (now(), who(), what, character, json.dumps(detail, ensure_ascii=False)))  # fmt: skip

    def note(self, ref, what, **detail):
        """An event of a character that something else saw: checked, exported, in a clip."""
        with self.change():
            self.event(what, self.row(ref)["id"], **detail)

    # ---------- characters ----------

    def row(self, ref):
        r = self.one("select * from character where id=? or slug=?", str(ref), str(ref))
        if not r:
            raise Wrong(f"no character {ref!r} (prod character list)")
        return r

    def get(self, ref, version=None, variant=None, project=None):
        r = self.row(ref)
        data, status, v, at = r["data"], r["status"], r["version"], r["updated"]
        if version and int(version) != v:
            old = self.one("select * from revision where character=? and version=?", r["id"], int(version))  # fmt: skip
            if not old:
                raise Wrong(f"{r['slug']}: no version {version} (1 to {v})")
            data, status, v, at = old["data"], old["status"], old["version"], old["at"]
        data = json.loads(data)
        if variant:
            data = self.varied(data, variant)
        if project:
            data = self.placed(data, project)
        return {"id": r["id"], "slug": r["slug"], "status": status, "version": v, "created": r["created"], "updated": at, "archived": bool(r["archived"]), **data}  # fmt: skip

    def varied(self, data, variant):
        there = data.get("variants", {})
        if variant not in there:
            raise Wrong(f"no variant {variant!r}: {', '.join(there) or 'none'}")
        out = _over(data, there[variant]["changes"])
        out["tags"] = words.tags(out.get("tags"))
        return out

    def placed(self, data, project):
        """As it is in one project: its role there, and what looks different there."""
        got = next((p for p in data.get("projects", []) if p["project"] == project), None)  # fmt: skip
        if not got:
            raise Wrong(f"{data['name']} is not in the project {project!r}")
        out = _over(data, {"look": got.get("look") or {}})
        out["tags"] = {**data["tags"], **got.get("tags", {})}
        return out

    def _check_links(self, me, data):
        for p in data.get("projects", []):
            if not self.one("select 1 from place where id=? and kind='project'", p["project"]):  # fmt: skip
                raise Wrong(f"projects: no project {p['project']!r}: prod character project {p['project']} --name ..")  # fmt: skip
        if data.get("universe") and not self.one("select 1 from place where id=? and kind='universe'", data["universe"]):  # fmt: skip
            raise Wrong(f"universe: no universe {data['universe']!r}: prod character universe {data['universe']} --name ..")  # fmt: skip
        for x in data.get("relations", []):
            x["to"] = self.row(x["to"])["slug"]
            if x["to"] == me:
                raise Wrong("relations: a character is not related to itself")

    def _index(self, cid, data):
        db = self.db
        db.execute("delete from tag where character=?", (cid,))
        db.execute("delete from link where character=?", (cid,))
        db.execute("delete from relation where a=?", (cid,))
        db.execute("delete from words where character=?", (cid,))
        sets = [("", data["tags"])] + [(p["project"], p.get("tags", {})) for p in data.get("projects", [])]  # fmt: skip
        for v in data.get("variants", {}).values():
            sets.append(("", words.tags(v["changes"].get("tags"))))
        book, more = words.terms()["dimensions"], words.terms()["more"]
        said = []
        for project, tags in sets:
            for d, ids in tags.items():
                for t in ids:
                    db.execute("insert or ignore into tag values(?,?,?,?)", (cid, d, t, project))  # fmt: skip
                    x = book[d]["terms"][t]
                    said += [t, x["name"], x["th"], *more.get(t, [])]
        for p in data.get("projects", []):
            db.execute("insert into link values(?,?)", (cid, p["project"]))
        for x in data.get("relations", []):
            db.execute("insert or ignore into relation values(?,?,?)", (cid, self.row(x["to"])["id"], x["kind"]))  # fmt: skip
        slug_ = self.one("select slug from character where id=?", cid)[0]
        body = text_of({k: v for k, v in data.items() if k not in ("tags", "look", "palette")})  # fmt: skip
        db.execute("insert into words values(?,?)", (cid, plain(" ".join([cid, slug_, body, *said]))))  # fmt: skip

    def _mirror(self, cid):
        """The record as a file of its own, after the write."""
        got = self.get(cid)
        folder = self.root / "records"
        folder.mkdir(exist_ok=True)
        part = folder / f".{got['slug']}.{secrets.token_hex(4)}.part"
        part.write_text(yaml.safe_dump(got, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8")  # fmt: skip
        part.replace(folder / f"{got['slug']}.yaml")
        return got

    def _next(self):
        n = self.one("select coalesce(max(cast(substr(id,4) as integer)),0) from character")[0]  # fmt: skip
        return f"CH-{int(n) + 1:04d}"

    def create(self, data, slug_=None, note="created", twin=False):
        data = tidy(data)
        s = named(slug_ or slug(data.get("name_en") or data["name"]), "slug: give --slug, the name has no Latin letters") if (slug_ or slug(data.get("name_en") or data["name"])) else None  # fmt: skip
        if not s:
            raise Wrong("slug: give one in small Latin letters (name_en: or --slug)")
        if self.one("select 1 from character where slug=?", s):
            raise Wrong(f"{s}: there already is one: edit it, or take another slug")
        if not twin:
            near = [x for x in self.alike(data) if x["score"] >= 0.8]
            if near:
                raise Wrong(f"looks like {near[0]['slug']} ({near[0]['score']:.0%}: {near[0]['why']}): make a variant of it, or say --twin")  # fmt: skip
        with self.change():
            self._check_links(s, data)
            cid, at, j = self._next(), now(), json.dumps(data, ensure_ascii=False)
            self.db.execute("insert into character values(?,?,?,?,1,?,0,?,?)", (cid, s, data["name"], "draft", j, at, at))  # fmt: skip
            self.db.execute("insert into revision values(?,1,?,?,?,?,'draft')", (cid, at, who(), note, j))  # fmt: skip
            self._index(cid, data)
            self.event("created", cid, slug=s)
        return self._mirror(cid)

    def save(self, ref, data, if_version, note="", status=None):
        """The whole record as it now is; if_version: the version that was read."""
        data = tidy(data)
        with self.change():
            r = self.row(ref)
            if if_version is None or int(if_version) != r["version"]:
                raise Wrong(f"{r['slug']}: is at version {r['version']}, you changed {if_version}: read it again")  # fmt: skip
            self._check_links(r["slug"], data)
            old = json.loads(r["data"])
            if data == old and status in (None, r["status"]):
                same = True
            else:
                same = False
                # what is changed has not been looked at yet
                there = lambda d: {p["project"]: p["look"] for p in d.get("projects", []) if p.get("look")}  # noqa: E731  # fmt: skip
                looks = rules.drawn(data) != rules.drawn(old) or there(data) != there(old) or any(data.get(k) != old.get(k) for k in ("name", "variants", "must_keep"))  # fmt: skip
                # what a person said yes to is not what an AI has made of it since
                state = status or ("draft" if r["status"] == "approved" and (looks or who().startswith("ai")) else r["status"])  # fmt: skip
                v, at, j = r["version"] + 1, now(), json.dumps(data, ensure_ascii=False)
                self.db.execute("update character set name=?, status=?, version=?, data=?, updated=? where id=?", (data["name"], state, v, j, at, r["id"]))  # fmt: skip
                self.db.execute("insert into revision values(?,?,?,?,?,?,?)", (r["id"], v, at, who(), note, j, state))  # fmt: skip
                self._index(r["id"], data)
                self.event("changed", r["id"], version=v, fields=sorted(k for k in {*data, *old} if data.get(k) != old.get(k)))  # fmt: skip
        return self.get(r["id"]) if same else self._mirror(r["id"])

    def edit(self, ref, changes, if_version=None, note=""):
        """Only what is different; tables join, null takes a field away."""
        r = self.row(ref)
        if not isinstance(changes, dict):
            raise Wrong("changes: a table")
        return self.save(r["id"], _over(json.loads(r["data"]), changes), if_version or r["version"], note)  # fmt: skip

    def history(self, ref):
        r = self.row(ref)
        out, before = [], {}
        for x in self.all("select * from revision where character=? order by version", r["id"]):  # fmt: skip
            d = json.loads(x["data"])
            out.append({"version": x["version"], "at": x["at"], "by": x["by"], "note": x["note"], "status": x["status"], "changed": sorted(k for k in {*d, *before} if d.get(k) != before.get(k))})  # fmt: skip
            before = d
        return out

    def restore(self, ref, version):
        """An old version comes back as the newest one."""
        r, old = self.row(ref), self.get(ref, version)
        return self.save(r["id"], old, r["version"], f"back to version {int(version)}")

    def archive(self, ref, away=True):
        with self.change():
            r = self.row(ref)
            self.db.execute("update character set archived=? where id=?", (int(away), r["id"]))  # fmt: skip
            self.event("put away" if away else "brought back", r["id"])
        return self._mirror(r["id"])

    def search(self, text="", tags=None, project=None, universe=None, collection=None, status=None, relation=None, archived=False, most=200):  # fmt: skip
        """Every word and every tag has to fit. tags: {dimension: [ids]}: any of one dimension, all dimensions."""
        sql, a = ["select c.* from character c where c.archived=?"], [int(archived)]
        for w in plain(text).split():
            if len(w) >= 3:
                sql.append("and c.id in (select character from words where words match ?)")  # fmt: skip
                a.append('"' + w.replace('"', '""') + '"')
            else:  # the index has no words this short
                sql.append("and c.id in (select character from words where instr(text, ?))")  # fmt: skip
                a.append(w)
        for d, ids in words.tags(tags).items():
            marks = ",".join("?" * len(ids))
            # in a project its own words count, and the others where it has none
            there = "(project='' and not exists (select 1 from tag o where o.character=t.character and o.dimension=t.dimension and o.project=?) or project=?)" if project else "? is ?"  # fmt: skip
            sql.append(f"and c.id in (select character from tag t where dimension=? and term in ({marks}) and {there})")  # fmt: skip
            a += [d, *ids, project, project]
        for value, part in ((project, "select character from link where project=?"), (collection, "select character from collection where name=?"), (relation, "select a from relation join character x on x.id=b where x.slug=?")):  # fmt: skip
            if value:
                sql.append(f"and c.id in ({part})")
                a.append(value)
        if universe:
            sql.append("and (json_extract(c.data,'$.universe')=? or c.id in (select character from link join place on place.id=project where universe=?))")  # fmt: skip
            a += [universe, universe]
        if status:
            sql.append("and c.status=?")
            a.append(status)
        got = self.all(" ".join(sql) + " order by c.updated desc, c.id limit ?", *a, int(most))  # fmt: skip
        return [{"id": r["id"], "slug": r["slug"], "status": r["status"], "version": r["version"], "updated": r["updated"], **json.loads(r["data"])} for r in got]  # fmt: skip

    def facets(self):
        """How many characters each term has."""
        out = {}
        for r in self.all("select dimension d, term t, count(distinct character) n from tag join character c on c.id=character where archived=0 group by d, t"):  # fmt: skip
            out.setdefault(r["d"], {})[r["t"]] = r["n"]
        return out

    def alike(self, data, skip=None, least=0.45):
        """Who is much like this one: by name, by tags and by what is drawn."""
        import difflib

        def flat(d, p=""):
            out = set()
            for k, v in d.items():
                out |= flat(v, f"{p}{k}.") if isinstance(v, dict) else {f"{p}{k}={v}"}
            return out

        out = []
        mine = {f"{d}:{t}" for d, ts in data.get("tags", {}).items() for t in ts}
        look = flat(data.get("look", {})) | flat({"palette": data.get("palette", {})})
        names = [plain(x) for x in (data["name"], data.get("name_en", "")) if x]
        for r in self.all("select * from character where archived=0"):
            if skip in (r["id"], r["slug"]):
                continue
            d = json.loads(r["data"])
            theirs = {f"{x}:{t}" for x, ts in d["tags"].items() for t in ts}
            their_look = flat(d.get("look", {})) | flat({"palette": d.get("palette", {})})  # fmt: skip
            name = max(difflib.SequenceMatcher(None, a, plain(b)).ratio() for a in names for b in (d["name"], d.get("name_en", "")) if b)  # fmt: skip
            t = len(mine & theirs) / len(mine | theirs) if mine | theirs else 0
            seen = len(look & their_look) / len(look | their_look) if look and their_look else 0  # fmt: skip
            score = max(0.35 * name + 0.35 * t + 0.3 * seen, 0.9 * (name == 1 and t > 0.5), 0.95 * (seen == 1 and len(look) >= 4))  # fmt: skip
            if score >= least:
                out.append({"id": r["id"], "slug": r["slug"], "score": round(score, 3), "why": f"name {name:.0%}, tags {t:.0%}, look {seen:.0%}"})  # fmt: skip
        return sorted(out, key=lambda x: -x["score"])

    # ---------- projects, universes, collections ----------

    def place(self, kind, pid, name=None, universe=None, work=None, about=None, task=None):  # fmt: skip
        named(pid, kind)
        with self.change():
            old = self.one("select * from place where id=?", pid)
            if old and old["kind"] != kind:
                raise Wrong(f"{pid} is a {old['kind']}")
            if universe and not self.one("select 1 from place where id=? and kind='universe'", universe):  # fmt: skip
                raise Wrong(f"no universe {universe!r}")
            new = {k: v if v is not None else (old[k] if old else d) for k, v, d in (("name", name, pid), ("universe", universe, None), ("work", work, None), ("about", about, ""), ("task", task, ""))}  # fmt: skip
            self.db.execute("insert into place values(?,?,?,?,?,?,?,?) on conflict(id) do update set name=excluded.name, universe=excluded.universe, work=excluded.work, about=excluded.about, task=excluded.task", (pid, kind, new["name"], new["universe"], new["work"], new["about"], new["task"], old["created"] if old else now()))  # fmt: skip
            self.event(f"{kind} kept", None, id=pid)
        return dict(self.one("select * from place where id=?", pid))

    def places(self, kind):
        return [dict(r) for r in self.all("select p.*, (select count(*) from link where project=p.id) characters from place p where kind=? order by id", kind)]  # fmt: skip

    def join(self, ref, project, work=None, tags=None, look=None, if_version=None):
        """The character is used in a project, with its role there."""
        r = self.row(ref)
        data = json.loads(r["data"])
        rows_ = [p for p in data.get("projects", []) if p["project"] != project]
        old = next((p for p in data.get("projects", []) if p["project"] == project), {})
        new = {**old, "project": project, **({"work": work} if work else {}), **({"tags": tags} if tags else {}), **({"look": look} if look else {})}  # fmt: skip
        data["projects"] = [*rows_, new]
        return self.save(r["id"], data, if_version or r["version"], f"in {project}")

    def leave(self, ref, project):
        r = self.row(ref)
        data = json.loads(r["data"])
        data["projects"] = [p for p in data.get("projects", []) if p["project"] != project]  # fmt: skip
        return self.save(r["id"], data, r["version"], f"out of {project}")

    def collect(self, name, refs, out=False):
        named(name, "collection")
        with self.change():
            for ref in refs:
                cid = self.row(ref)["id"]
                if out:
                    self.db.execute("delete from collection where name=? and character=?", (name, cid))  # fmt: skip
                else:
                    self.db.execute("insert or ignore into collection values(?,?)", (name, cid))  # fmt: skip
        return self.collections().get(name, [])

    def collections(self):
        out = {}
        for r in self.all("select k.name name, slug from collection k join character c on c.id=k.character order by k.name, slug"):  # fmt: skip
            out.setdefault(r["name"], []).append(r["slug"])
        return out

    # ---------- files ----------

    def path(self, sha):
        return self.root / "files" / sha[:2] / sha

    def keep(self, file):
        """The file, once, under its sha256."""
        file = pathlib.Path(file)
        if not file.is_file():
            raise Wrong(f"no file {file}")
        size = file.stat().st_size
        if not 0 < size <= FILE_MOST:
            raise Wrong(f"{file.name}: {size} bytes: 1 byte to 2 GB")
        folder = self.root / "files"
        folder.mkdir(exist_ok=True)
        h = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as t, file.open("rb") as f:  # fmt: skip
            try:
                while part := f.read(1 << 20):
                    h.update(part)
                    t.write(part)
            except BaseException:
                os.unlink(t.name)
                raise
        sha = h.hexdigest()
        to = self.path(sha)
        if to.exists():
            os.unlink(t.name)
        else:
            to.parent.mkdir(exist_ok=True)
            os.chmod(t.name, 0o400)
            os.replace(t.name, to)
        return sha, to.stat().st_size

    def add(self, ref, kind, file, variant="", project="", label="", source=None, note="", kinds=None, shared=False, if_new=False, made_from=None):  # fmt: skip
        """A new file, or a new version of the one that is there. source: {tool, ai, model, licence, prompt, made_by}.
        made_from: the version of the record that it shows, else the newest one.
        kinds: {kind: [endings]} that are allowed. if_new: the very same file again makes no version."""
        file = pathlib.Path(file)
        if kinds is not None:
            if kind not in kinds:
                raise Wrong(f"no kind of file {kind!r}: {', '.join(kinds)}")
            if "*" not in kinds[kind] and file.suffix.lower().lstrip(".") not in kinds[kind]:  # fmt: skip
                raise Wrong(f"{kind}: {', '.join(kinds[kind])}, not {file.name}")
        source = source or {}
        if not isinstance(source, dict):
            raise Wrong("source: a table")
        if label:
            named(label, "label")
        sha, size = self.keep(file)
        mark = fingerprint(file)
        with self.change():
            r = self.row(ref)
            data = json.loads(r["data"])
            made_from = r["version"] if made_from is None else int(made_from)
            if not 1 <= made_from <= r["version"]:
                raise Wrong(f"{r['slug']}: no version {made_from}")
            if variant and variant not in data.get("variants", {}):
                raise Wrong(f"{r['slug']}: no variant {variant!r}")
            if project and not self.one("select 1 from link where character=? and project=?", r["id"], project):  # fmt: skip
                raise Wrong(f"{r['slug']} is not in the project {project!r}")
            old = self.one("select * from asset where character=? and kind=? and variant=? and project=? and label=?", r["id"], kind, variant, project, label)  # fmt: skip
            if old and if_new:
                last = self.one("select * from asset_version where asset=? and version=?", old["id"], old["version"])  # fmt: skip
                if last["sha256"] == sha:  # it fits the newer record too
                    self.db.execute("update asset_version set made_from=max(made_from,?) where asset=? and version=?", (made_from, old["id"], old["version"]))  # fmt: skip
                    return self.asset(old["id"])
            v = old["version"] + 1 if old else 1
            if old:
                aid = old["id"]
                self.db.execute("update asset set version=?, status='draft', shared=max(shared,?) where id=?", (v, int(shared), aid))  # fmt: skip
            else:
                aid = self.db.execute("insert into asset(character,kind,variant,project,label,shared,status,version,created) values(?,?,?,?,?,?,'draft',1,?)", (r["id"], kind, variant, project, label, int(shared), now())).lastrowid  # fmt: skip
            mid = "_".join(
                x
                for x in (r["slug"], variant, project and f"@{project}", kind, label)
                if x
            )
            end = re.sub(r"[^a-z0-9]", "", file.suffix.lower())[:12]
            name = f"{mid}_v{v:03d}" + (f".{end}" if end else "")
            self.db.execute("insert into asset_version values(?,?,?,?,?,?,?,?,?,?,?,?)", (aid, v, sha, name, size, mimetypes.guess_type(name)[0] or "application/octet-stream", json.dumps(source, ensure_ascii=False), made_from, now(), who(), note, mark))  # fmt: skip
            self.event("file kept", r["id"], asset=aid, kind=kind, version=v)
        return self.asset(aid)

    def asset(self, aid, version=None):
        r = self.one("select a.*, c.slug from asset a join character c on c.id=a.character where a.id=?", int(aid))  # fmt: skip
        if not r:
            raise Wrong(f"no file {aid}")
        v = self.one("select * from asset_version where asset=? and version=?", r["id"], int(version or r["version"]))  # fmt: skip
        if not v:
            raise Wrong(f"file {aid}: no version {version}")
        return {"asset": r["id"], "character": r["slug"], "kind": r["kind"], "variant": r["variant"], "project": r["project"], "label": r["label"], "shared": bool(r["shared"]), "status": r["status"], "version": v["version"], "name": v["name"], "sha256": v["sha256"], "size": v["size"], "mime": v["mime"], "source": json.loads(v["source"]), "made_from": v["made_from"], "at": v["at"], "by": v["by"], "note": v["note"], "path": str(self.path(v["sha256"]))}  # fmt: skip

    def assets(self, ref, used=True):
        """The newest version of every file of a character, and the shared ones that it uses."""
        cid = self.row(ref)["id"]
        ids = [r[0] for r in self.all("select id from asset where character=? and status!='retired' order by kind, variant, label, id", cid)]  # fmt: skip
        if used:
            ids += [r[0] for r in self.all("select asset from asset_use where character=?", cid)]  # fmt: skip
        return [self.asset(i) for i in ids]

    def share(self, aid, refs):
        """A part of one character (a rig, a prop, a texture) that others use as it is."""
        a = self.asset(aid)
        with self.change():
            self.db.execute("update asset set shared=1 where id=?", (a["asset"],))
            for ref in refs:
                r = self.row(ref)
                if r["slug"] == a["character"]:
                    raise Wrong(f"{r['slug']}: it is its own already")
                self.db.execute("insert or ignore into asset_use values(?,?)", (a["asset"], r["id"]))  # fmt: skip
                self.event("uses a shared file", r["id"], asset=a["asset"])
        return self.asset(aid)

    def twins(self):
        """The same file with two characters, and pictures that look the same."""
        out = [{"sha256": r[0], "names": r[1].split("|"), "score": 1.0} for r in self.all("select sha256, group_concat(distinct v.name) || '' from asset_version v join asset a on a.id=v.asset group by sha256 having count(distinct a.character)>1")]  # fmt: skip
        for x in out:
            x["names"] = x["names"][0].split(",")
        seen = [r for r in self.all("select v.name, v.print, v.sha256, a.character c from asset a join asset_version v on v.asset=a.id and v.version=a.version where a.kind='concept' and v.print!=''")]  # fmt: skip
        for i, a in enumerate(seen):
            for b in seen[i + 1 :]:
                same = 1 - (int(a["print"], 16) ^ int(b["print"], 16)).bit_count() / 256
                if a["c"] != b["c"] and a["sha256"] != b["sha256"] and same >= 0.97:
                    out.append({"names": [a["name"], b["name"]], "score": round(same, 3)})  # fmt: skip
        return out

    # ---------- reviews ----------

    def review(self, ref, stage, verdict, note="", asset=None):
        """stage: concept, final or file; verdict: approved, changes or rejected. A person's word, with the
        version that it is about."""
        if verdict not in ("approved", "changes", "rejected"):
            raise Wrong("verdict: approved, changes or rejected")
        if stage not in ("concept", "final", "file"):
            raise Wrong("stage: concept, final or file")
        if verdict != "approved" and not note.strip():
            raise Wrong("note: say what has to change")
        with self.change():
            r = self.row(ref)
            version = r["version"]
            if stage == "file":
                a = self.asset(asset if asset is not None else -1)
                if a["character"] != r["slug"]:
                    raise Wrong(f"file {asset} is of {a['character']}")
                version = a["version"]
                state = {"approved": "approved", "changes": "draft", "rejected": "rejected"}[verdict]  # fmt: skip
                self.db.execute("update asset set status=? where id=?", (state, a["asset"]))  # fmt: skip
            self.db.execute("insert into review(character,asset,stage,verdict,by,at,note,version) values(?,?,?,?,?,?,?,?)", (r["id"], asset, stage, verdict, who(), now(), note, version))  # fmt: skip
            if stage == "final":
                state = "approved" if verdict == "approved" else "draft"
                self.db.execute("update character set status=? where id=?", (state, r["id"]))  # fmt: skip
                self.db.execute("update revision set status=? where character=? and version=?", (state, r["id"], r["version"]))  # fmt: skip
            self.event("reviewed", r["id"], stage=stage, verdict=verdict, asset=asset)
        self._mirror(r["id"])
        return self.reviews(ref)[0]

    def reviews(self, ref):
        return [dict(x) for x in self.all("select * from review where character=? order by id desc", self.row(ref)["id"])]  # fmt: skip

    def last(self, ref, what, **detail):
        """What was written down about the newest event of a kind, None when there is none."""
        for x in self.all("select detail from event where character=? and what=? order by id desc", self.row(ref)["id"], what):  # fmt: skip
            d = json.loads(x[0])
            if all(d.get(k, "") == v for k, v in detail.items()):
                return d
        return None

    def events(self, ref=None, most=50):
        cid = self.row(ref)["id"] if ref else None
        got = self.all("select * from event where ? is null or character=? order by id desc limit ?", cid, cid, int(most))  # fmt: skip
        return [{**dict(x), "detail": json.loads(x["detail"])} for x in got]

    # ---------- health ----------

    def check(self):
        """What is wrong with the library itself: [] when it is whole."""
        bad = [r[0] for r in self.all("pragma integrity_check") if r[0] != "ok"]
        bad += [f"{r[0]}: a row points to nothing" for r in self.all("pragma foreign_key_check")]  # fmt: skip
        for r in self.all("select * from character"):
            try:
                if tidy(json.loads(r["data"])) != json.loads(r["data"]):
                    bad.append(f"{r['slug']}: the record is not in its tidy form")
            except Wrong as e:
                bad.append(f"{r['slug']}: {e}")
            last = self.one("select data from revision where character=? and version=?", r["id"], r["version"])  # fmt: skip
            if not last or last[0] != r["data"]:
                bad.append(f"{r['slug']}: version {r['version']} is not in its history")
            n = self.one("select count(*) from revision where character=?", r["id"])[0]
            if n != r["version"]:
                bad.append(f"{r['slug']}: {n} versions kept of {r['version']}")
        for sha, size, name in self.all("select distinct sha256, size, min(name) from asset_version group by sha256"):  # fmt: skip
            p = self.path(sha)
            if not p.is_file():
                bad.append(f"{name}: the file is gone")
            elif hashlib.sha256(p.read_bytes()).hexdigest() != sha or p.stat().st_size != size:  # fmt: skip
                bad.append(f"{name}: the file has changed")
        return bad


def fingerprint(file):
    """256 bits of how a picture looks, '' for anything else."""
    if file.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
        return ""
    try:
        import numpy as np
        from PIL import Image

        with Image.open(file) as im:
            im = im.convert("RGBA")
            back = Image.new("RGBA", im.size, "white")
            back.alpha_composite(im)
            small = np.asarray(back.convert("L").resize((17, 16)), float)
        bits = (small[:, 1:] > small[:, :-1] + 1).flatten()
        return f"{int(''.join('1' if b else '0' for b in bits), 2):064x}"
    except OSError:
        raise Wrong(f"{file.name}: the picture does not open") from None


# ---------- in and out ----------


def pack(store, refs, out):
    """A zip with whole characters: every version of the record and of the files, who said what about them, and a
    list of sha256: another library reads it."""
    import zipfile

    out = pathlib.Path(out)
    book = {"format": "prod-character-pack.v1", "made": now(), "characters": [], "places": [], "uses": [], "collections": {}}  # fmt: skip
    need, places, ids = {}, set(), {}
    going = {store.row(ref)["id"] for ref in refs}
    for u in store.all("select u.character, a.character owner from asset_use u join asset a on a.id=u.asset"):  # fmt: skip
        if u["character"] in going and u["owner"] not in going:
            a, b = store.row(u["character"])["slug"], store.row(u["owner"])["slug"]
            raise Wrong(f"{a} uses a file of {b}: pack the two together")
    for ref in refs:
        c = store.row(ref)
        if c["id"] in ids:
            continue
        ids[c["id"]] = c["slug"]
        files = []
        for a in store.all("select * from asset where character=? order by id", c["id"]):  # fmt: skip
            old = [dict(v) for v in store.all("select * from asset_version where asset=? order by version", a["id"])]  # fmt: skip
            need.update({v["sha256"]: store.path(v["sha256"]) for v in old})
            files.append({**dict(a), "versions": old})
            places.add(a["project"])
        for r in store.all("select data from revision where character=?", c["id"]):
            data = json.loads(r[0])  # the older ones too, so that they can come back
            places |= {p["project"] for p in data.get("projects", [])} | {data.get("universe") or ""}  # fmt: skip
        book["characters"].append({
            "slug": c["slug"], "status": c["status"], "archived": c["archived"], "created": c["created"], "updated": c["updated"], "files": files,
            "revisions": [dict(r) for r in store.all("select * from revision where character=? order by version", c["id"])],
            "reviews": [dict(r) for r in store.all("select * from review where character=? order by id", c["id"])],
        })  # fmt: skip
    for use in store.all("select u.*, a.character owner from asset_use u join asset a on a.id=u.asset order by 1, 2"):  # fmt: skip
        if use["owner"] in ids and use["character"] in ids:
            book["uses"].append({"asset": use["asset"], "slug": ids[use["character"]]})
    for name, there in store.collections().items():
        if mine := [x for x in there if x in ids.values()]:
            book["collections"][name] = mine
    rows_ = {r["id"]: dict(r) for r in store.all("select * from place")}
    places |= {rows_[p]["universe"] for p in places if p in rows_}
    book["places"] = sorted((rows_[p] for p in places if p in rows_), key=lambda p: (p["kind"] != "universe", p["id"]))  # fmt: skip
    part = out.with_suffix(".part")
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("pack.json", json.dumps(book, ensure_ascii=False, indent=1))
        for sha, p in need.items():
            z.write(p, f"files/{sha}")
    part.replace(out)
    return {"file": str(out), "characters": len(ids), "files": len(need)}


def unpack(store, file):
    """The characters of a pack, all of them or none; one whose slug is taken is left alone and named."""
    import zipfile

    try:
        z = zipfile.ZipFile(file)
    except (OSError, zipfile.BadZipFile) as e:
        raise Wrong(f"{file}: not a pack: {e}") from None
    with z, tempfile.TemporaryDirectory() as tmp:
        try:
            book = json.loads(z.read("pack.json"))
        except (KeyError, ValueError):
            raise Wrong(f"{file}: no pack.json in it") from None
        if not isinstance(book, dict) or book.get("format") != "prod-character-pack.v1":
            raise Wrong(f"{file}: not a pack of this kind")
        try:
            taken = [c["slug"] for c in book["characters"] if store.one("select 1 from character where slug=?", c["slug"])]  # fmt: skip
            new = [c for c in book["characters"] if c["slug"] not in taken]
            for c in new:
                _sound(c)
            for sha in {v["sha256"] for c in new for f in c["files"] for v in f["versions"]}:  # fmt: skip
                p = pathlib.Path(tmp, sha)
                with z.open(f"files/{sha}") as src, p.open("wb") as to:
                    shutil.copyfileobj(src, to)
                with p.open("rb") as f:
                    if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                        raise Wrong(f"{file}: files/{sha[:12]}.. is damaged")
            for sha in {v["sha256"] for c in new for f in c["files"] for v in f["versions"]}:  # fmt: skip
                store.keep(pathlib.Path(tmp, sha))
            with store.change():
                _take_in(store, book, new)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError, sqlite3.Error, zipfile.BadZipFile) as e:  # fmt: skip
            if isinstance(e, Wrong):
                raise
            raise Wrong(f"{file}: a part of it is missing or damaged: {e!r}") from None
    for c in new:
        store._mirror(store.row(c["slug"])["id"])
    return {"added": [c["slug"] for c in new], "there_already": taken}


def _sound(c):
    """A character of a pack is what this library would have written itself."""
    named(c["slug"], "slug")
    n = len(c["revisions"])
    if not n or [r["version"] for r in c["revisions"]] != list(range(1, n + 1)):
        raise Wrong(f"{c['slug']}: versions are missing")
    if not all(isinstance(json.loads(r["data"]), dict) for r in c["revisions"]):
        raise Wrong(f"{c['slug']}: a version is no record")
    if c["status"] not in STATUS or any(r["status"] not in STATUS for r in c["revisions"]):  # fmt: skip
        raise Wrong(f"{c['slug']}: status {c['status']!r}")
    for f in c["files"]:
        if not re.fullmatch(r"[a-z0-9_]{1,40}", f["kind"]) or f["status"] not in ASSET_STATUS:  # fmt: skip
            raise Wrong(f"{c['slug']}: a file of kind {f['kind']!r}, {f['status']!r}")
        for k in ("variant", "project", "label"):
            if f[k]:
                named(f[k], k)
        if not f["versions"] or [v["version"] for v in f["versions"]] != list(range(1, len(f["versions"]) + 1)):  # fmt: skip
            raise Wrong(f"{c['slug']}: versions of a file are missing")
        for v in f["versions"]:
            if not re.fullmatch(r"[0-9a-f]{64}", v["sha256"]):
                raise Wrong(f"{v['sha256']!r} is not a sha256")
            if not re.fullmatch(r"[\w@-][\w@.-]{0,250}", v["name"]) or not 1 <= v["made_from"] <= n or not isinstance(json.loads(v["source"]), dict):  # fmt: skip
                raise Wrong(f"{c['slug']}: file {v['name']!r}")


def _take_in(store, book, new):
    """Writes characters of a pack with their whole history. Inside of one change()."""
    db = store.db
    for p in book["places"]:
        named(p["id"], p["kind"])
        old = store.one("select kind from place where id=?", p["id"])
        if old and old[0] != p["kind"]:
            raise Wrong(f"{p['id']} is a {old[0]} here, a {p['kind']} in the pack")
        if not old:
            db.execute("insert into place values(?,?,?,?,?,?,?,?)", [p[k] for k in ("id", "kind", "name", "universe", "work", "about", "task", "created")])  # fmt: skip
    ids, assets = {}, {}
    for c in new:
        ids[c["slug"]] = cid = store._next()
        last = c["revisions"][-1]
        db.execute("insert into character values(?,?,?,?,?,?,?,?,?)", (cid, c["slug"], json.loads(last["data"])["name"], c["status"], last["version"], last["data"], int(c["archived"]), c["created"], c["updated"]))  # fmt: skip
        for r in c["revisions"]:
            db.execute("insert into revision values(?,?,?,?,?,?,?)", (cid, *(r[k] for k in ("version", "at", "by", "note", "data", "status"))))  # fmt: skip
        for f in c["files"]:
            aid = db.execute("insert into asset(character,kind,variant,project,label,shared,status,version,created) values(?,?,?,?,?,?,?,?,?)", (cid, f["kind"], f["variant"], f["project"], f["label"], int(f["shared"]), f["status"], len(f["versions"]), f["created"])).lastrowid  # fmt: skip
            assets[f["id"]] = aid
            for v in f["versions"]:
                db.execute("insert into asset_version values(?,?,?,?,?,?,?,?,?,?,?,?)", (aid, v["version"], v["sha256"], v["name"], store.path(v["sha256"]).stat().st_size, *(v[k] for k in ("mime", "source", "made_from", "at", "by", "note", "print"))))  # fmt: skip
        for r in c["reviews"]:
            db.execute("insert into review(character,asset,stage,verdict,by,at,note,version) values(?,?,?,?,?,?,?,?)", (cid, assets.get(r["asset"]), *(r[k] for k in ("stage", "verdict", "by", "at", "note", "version"))))  # fmt: skip
    for c in new:  # now that everybody is there
        cid, last = ids[c["slug"]], c["revisions"][-1]
        data = json.loads(last["data"])
        if tidy(data) != data:
            raise Wrong(f"{c['slug']}: the record is not in its tidy form")
        there = [x for x in data.get("relations", []) if store.one("select 1 from character where slug=?", x["to"])]  # fmt: skip
        if there != data.get(
            "relations", []
        ):  # somebody whom this library does not have
            data = tidy({**data, "relations": there})
            v, at, j = last["version"] + 1, now(), json.dumps(data, ensure_ascii=False)
            db.execute("update character set version=?, data=?, updated=? where id=?", (v, j, at, cid))  # fmt: skip
            db.execute("insert into revision values(?,?,?,?,?,?,?)", (cid, v, at, who(), "without those who are not in this library", j, c["status"]))  # fmt: skip
        store._check_links(c["slug"], data)
        store._index(cid, data)
        store.event("from a pack", cid, made=book["made"])
    for c in book["characters"]:  # a shared part of somebody who is here already
        for f in c["files"] if c["slug"] not in ids else []:
            if not any(
                u["asset"] == f["id"] and u["slug"] in ids for u in book["uses"]
            ):
                continue
            here = store.one("select a.id, a.version from asset a join character c on c.id=a.character where c.slug=? and kind=? and variant=? and project=? and label=?", c["slug"], f["kind"], f["variant"], f["project"], f["label"])  # fmt: skip
            if not here or store.asset(here["id"])["sha256"] != f["versions"][-1]["sha256"]:  # fmt: skip
                raise Wrong(f"{c['slug']} is here already and has not the {f['kind']} that others of the pack use")  # fmt: skip
            assets[f["id"]] = here["id"]
            db.execute("update asset set shared=1 where id=?", (here["id"],))
    for u in book["uses"]:
        if u["asset"] in assets and u["slug"] in ids:
            db.execute("insert or ignore into asset_use values(?,?)", (assets[u["asset"]], ids[u["slug"]]))  # fmt: skip
    for name, there in book["collections"].items():
        named(name, "collection")
        for s in there:
            if s in ids:
                db.execute("insert or ignore into collection values(?,?)", (name, ids[s]))  # fmt: skip
