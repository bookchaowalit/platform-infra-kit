"""The words that characters are sorted by, and the fields of a record (a part of prod_character.py).

They are read from prod_character_terms.yaml and prod_character_fields.yaml. Files of the same shape in the
folder terms/ of the library add dimensions, groups, terms, other words and fields: no code changes.
"""

import difflib
import functools
import os
import pathlib
import re

import yaml

HERE = pathlib.Path(__file__).resolve().parent
KINDS = {"text": str, "list": list, "number": (int, float), "table": dict, "rows": list, "yes": bool}  # fmt: skip


class Wrong(ValueError):
    """What the caller has to change; the text says it."""


def root():
    """The library: private data, never in a repository."""
    return pathlib.Path(os.environ.get("CHARACTER_ROOT") or pathlib.Path.home() / "art/characters")  # fmt: skip


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).strip().lower()).strip("-")


def _row(text, least=2):
    parts = [p.strip().strip('"') for p in str(text).split("|")]
    if len(parts) < least or not all(parts[:least]):
        raise Wrong(f"a row needs {least} parts between |: {text!r}")
    return parts


def _read(file):
    try:
        data = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise Wrong(f"{file.name}: not YAML: {e}") from None
    if not isinstance(data, dict):
        raise Wrong(f"{file.name}: a table of dimensions:, more: and fields:")
    return data


def _files():
    own = root() / "terms"
    return sorted(own.glob("*.yaml")) if own.is_dir() else []


def _stamp():
    return tuple((str(f), f.stat().st_mtime_ns) for f in _files())


def terms():
    """{dimension: {name, th, one, scope, terms: {id: {name, th, about, group}}}} and every other word."""
    return _terms(_stamp())


@functools.lru_cache(maxsize=4)
def _terms(_when):
    dims, more = {}, {}
    for file in (HERE / "prod_character_terms.yaml", *_files()):
        data = _read(file)
        for d, spec in (data.get("dimensions") or {}).items():
            if not re.fullmatch(r"[a-z][a-z0-9_]{1,29}", str(d)) or not isinstance(spec, dict):  # fmt: skip
                raise Wrong(f"{file.name}: {d}: a dimension is a word in small letters with a table")  # fmt: skip
            if d not in dims:
                name, th = _row(spec.get("name") or d.title() + "|" + d)[:2]
                dims[d] = {"name": name, "th": th, "one": bool(spec.get("one")), "scope": spec.get("scope", "character"), "terms": {}}  # fmt: skip
            for group, rows in (spec.get("groups") or {}).items():
                for row in rows or []:
                    p = _row(row)
                    dims[d]["terms"][slug(p[0])] = {"name": p[0], "th": p[1], "about": p[2] if len(p) > 2 else "", "group": str(group)}  # fmt: skip
        for t, words in (data.get("more") or {}).items():
            more.setdefault(str(t), []).extend(str(w) for w in words)
    known = {t for d in dims.values() for t in d["terms"]}
    if lost := sorted(set(more) - known):
        raise Wrong(f"more: no such term: {', '.join(lost)}")
    return {"dimensions": dims, "more": more}


def fields():
    """{field: {name, th, kind, about, section, own}}"""
    return _fields(_stamp())


@functools.lru_cache(maxsize=4)
def _fields(_when):
    out = {}
    for section, rows in _read(HERE / "prod_character_fields.yaml")["sections"].items():
        for f, row in rows.items():
            name, th, kind, about = _row(row, 4)[:4]
            out[f] = {"name": name, "th": th, "kind": kind, "about": about, "section": section, "own": False}  # fmt: skip
    for file in _files():
        for f, spec in (_read(file).get("fields") or {}).items():
            if f in out and not out[f]["own"]:
                raise Wrong(f"{file.name}: {f}: there already is such a field")
            spec = {"name": spec} if isinstance(spec, str) else spec
            if not isinstance(spec, dict) or spec.get("kind", "text") not in KINDS:
                raise Wrong(f"{file.name}: {f}: kind: {', '.join(KINDS)}")
            out[f] = {"name": spec.get("name", f), "th": spec.get("th", spec.get("name", f)), "kind": spec.get("kind", "text"), "about": spec.get("about", ""), "choices": spec.get("choices"), "section": "Custom", "own": True}  # fmt: skip
    return out


def find(word, dimension=None):
    """[(dimension, term)] that a word means, in English or Thai."""
    book, w = terms(), str(word).strip().lower()
    s, out = slug(w), []
    for d, spec in book["dimensions"].items():
        if dimension and d != dimension:
            continue
        for t, row in spec["terms"].items():
            same = {t, row["name"].lower(), row["th"].lower(), *(x.lower() for x in book["more"].get(t, []))}  # fmt: skip
            if w in same or (s and s in same):
                out.append((d, t))
    return out


def term(word, dimension):
    """The id of a term of this dimension; Wrong says the nearest ones."""
    book = terms()["dimensions"]
    if dimension not in book:
        raise Wrong(f"tags: no dimension {dimension!r}: {', '.join(book)}")
    got = find(word, dimension)
    if got:
        exact = [t for _d, t in got if t == slug(word)]
        return (exact or [got[0][1]])[0]
    near = difflib.get_close_matches(slug(word), list(book[dimension]["terms"]), 3, 0.5)
    hint = f": did you mean {', '.join(near)}?" if near else ""
    raise Wrong(f"tags: {dimension}: no term {word!r}{hint} (prod character terms {dimension})")  # fmt: skip


def tags(data, where="tags"):
    """{dimension: [ids]}, checked, in the order given and once each."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise Wrong(f"{where}: a table of dimensions, each with its terms")
    out, book = {}, terms()["dimensions"]
    for d, words in data.items():
        words = [words] if isinstance(words, str | int) else words or []
        if not isinstance(words, list):
            raise Wrong(f"{where}: {d}: a term or a list of them")
        ids = list(dict.fromkeys(term(w, d) for w in words))
        if book[d]["one"] and len(ids) > 1:
            raise Wrong(f"{where}: {d}: only one of them: {', '.join(ids)}")
        if ids:
            out[d] = ids
    return out
