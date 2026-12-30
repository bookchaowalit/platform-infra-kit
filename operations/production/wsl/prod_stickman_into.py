"""INTO=en of prod ai stickman: the same story in another language (a part of prod_stickman.py; plain
Python, prod_stickman_test.py checks it).

The first run writes words.en.yaml: everything that is read on the screen, as {words: ""}. Translate it, push
it to the project and run the same again. The voices: a1.en.wav beside a1.wav, all of them or none; without
them the voices stay as they are and only the words on the screen change."""

import pathlib
import re
import unicodedata

import prod_stickman_talk as talk
import prod_stickman_words as writing

SHOWN = ("say", "text", "title", "sub", "before", "after", "unit", "headline", "sign", "tag", "label", "button", "intro", "outro", "channel", "words", "big", "lines")  # fmt: skip
SPOKEN = ("th", "en", "ja")  # the languages whose words the mouths can follow
EMPTY = ("", "none")


def is_code(v):
    return bool(re.fullmatch(r"[a-z]{2,3}", v))


def is_shown(key, v):
    """Whether v is read on the screen: headline: none and tag: none are no words, a caption "none" is one."""
    return key in SHOWN and (key in ("say", "text", "sign") or v.strip() not in EMPTY)


def walk(v, do, key=None):
    """The same tables with do(key, words) in place of every text."""
    if isinstance(v, dict):
        shown = key in ("intro", "outro", "channel")  # the name on a card is read too
        return {k: walk(x, do, "title" if shown and k == "name" else k) for k, x in v.items()}  # fmt: skip
    if isinstance(v, list):
        return [walk(x, do, key) for x in v]
    return do(key, v) if isinstance(v, str) else v


def words(data):
    """Everything that is read on the screen, once each, as it comes in the story."""
    out = {}

    def see(key, v):
        if is_shown(key, v) and any(
            c.isalpha() or unicodedata.category(c) == "Sc" for c in v
        ):
            out[v] = None
        return v

    walk(data, see)
    return list(out)


def voice_of(name, lang):
    p = pathlib.PurePosixPath(name)
    return str(p.with_name(f"{p.stem}.{lang}{p.suffix}"))


def voices(data):
    out = {}
    walk(data, lambda k, v: out.setdefault(v) if k == "voice" else None)
    return list(out)


def translated(data, table, lang, spoken):
    """The story with the words of table. spoken: its voices are in that language too."""

    def change(key, v):
        if key == "voice" and spoken:
            return voice_of(v, lang)
        return table.get(v, v) if is_shown(key, v) else v

    out = walk(data, change)
    shots = out["shots"].values() if isinstance(out.get("shots"), dict) else ()
    if spoken and lang in SPOKEN:
        out["language"] = lang
    elif spoken:
        for s in shots:  # nobody here hears its words
            if isinstance(s, dict) and not s.get("split") and voices(s) and s.get("lips") not in ("off", False):  # fmt: skip
                s["lips"] = "loud"
    for s, old in zip(shots, data["shots"].values() if shots else ()):
        rows = s.get("talk") if isinstance(s, dict) else None
        for line, was in zip(rows if isinstance(rows, list) else (), old.get("talk") or ()):  # fmt: skip
            if isinstance(line, dict) and isinstance(was.get("text"), str) and not line.get("voice"):  # fmt: skip
                # the mouth goes on as long as before: the pictures stay
                line.setdefault("seconds", talk.reading_time(writing.plain(was["text"].strip())))  # fmt: skip
    return out


def sheet(asked, table, lang):
    """words.<lang>.yaml, with what is translated already."""
    import json

    head = f'# the words of the clip in "{lang}": write each translation between the quotes after the colon\n'
    return head + "".join(f"{json.dumps(w, ensure_ascii=False)}: {json.dumps(table.get(w) or '', ensure_ascii=False)}\n" for w in asked)  # fmt: skip


def ready(data, src, lang, load, fail):
    """(the story in that language, or None; [what is not translated yet], the sheet, are the voices in it too)"""
    if not is_code(lang):
        fail(f"INTO: a language in two or three small letters, like en, not {lang!r}")
    name = f"words.{lang}.yaml"
    table = load((src / name).read_text("utf-8-sig"), name) if (src / name).is_file() else {}  # fmt: skip
    table = {} if table is None else table
    if not isinstance(table, dict):
        fail(f'{name}: lines like "words": "translation"')
    table = {str(k): str(v).strip() for k, v in table.items() if v is not None}
    asked = words(data)
    left = [w for w in asked if not table.get(w)]
    own = voices(data)
    there = [v for v in own if (src / voice_of(v, lang)).is_file()]
    if there and len(there) < len(own):
        gone = ", ".join(voice_of(v, lang) for v in own if v not in there)
        fail(f"some voices are in {lang} and some are not: push {gone} too, or none of them")  # fmt: skip
    if left:
        return None, left, sheet(asked, table, lang), bool(there)
    return translated(data, table, lang, bool(there)), [], "", bool(there)
