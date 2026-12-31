"""Does a stickman story hold together? What prod ai stickman looks at by itself, in PREVIEW=1,
ANIMATIC=1 and the full clip (a part of prod_stickman.py). It writes continuity.txt and never stops a job.

From the story: a body, hair or clothes that change between two shots for no reason, a thing in the hand
that is gone, the time of day that runs back, weather that changes, two who swap sides, one voice for two
people, words that differ from what the voice says, captions too fast to read, and with a series who
looks different from the series or the episode before, and words it never says.
From the pictures: a head cut off by the edge, two heads over each other, a caption over a face."""

import difflib
import json
import re

import prod_stickman_film as film
import prod_stickman_moves as moves
import prod_stickman_words as writing

FIX, LOOK = "ควรแก้", "ควรดู"
KEYS = {"me": "character", "friend": "friend", "third": "third"}
DAY = {"day": 0, "dusk": 1, "night": 2}
FAST = (
    19  # letters a second (no vowels and tones above or below) that can still be read
)
PASSES = {"give", "take", "eat", "drink", "fall", "shock"}  # what is in a hand can go
BODY = {"skin": "สีผิว", "body": "รูปร่าง"}
NUMBER = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
UNIT = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]


def spelled(n):
    """A number in Thai words: 10 is สิบ, 21 is ยี่สิบเอ็ด."""
    if n >= 1_000_000:
        return spelled(n // 1_000_000) + "ล้าน" + (spelled(n % 1_000_000) if n % 1_000_000 else "")  # fmt: skip
    if n == 0:
        return NUMBER[0]
    digits, out = str(n), ""
    for i, d in enumerate(map(int, digits)):
        at = len(digits) - 1 - i
        if not d:
            continue
        if at == 1:
            out += {1: "", 2: "ยี่"}.get(d, NUMBER[d]) + "สิบ"
        elif at == 0 and d == 1 and len(digits) > 1:
            out += "เอ็ด"
        else:
            out += NUMBER[d] + UNIT[at]
    return out


def sound(text):
    """What is said, to compare: numbers as words, no spaces or signs."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", writing.plain(text)).lower()
    text = re.sub(r"\d{1,12}", lambda m: spelled(int(m.group())), text)
    return re.sub(r"[^\w\u0e31-\u0e4e]|_", "", text)


def letters(text):
    """How many letters stand beside each other: vowels and tones above and below take no time."""
    return len(re.sub(r"[\s\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]", "", writing.plain(text)))


def scenes(spec):
    """[(shot, part, {role: (look, moves)}, place)]: what each picture shows; a shot with split has two."""
    out = []
    for n, s in spec["shots"].items():
        for half in s.get("split") or [None]:
            one = half or s
            who = one.get("who") or "me"
            there = {who: (one["looks"].get("character", spec[KEYS[who]]), one["do"])}
            if one.get("pov"):  # nobody sees who looks
                there = {}
            if half is None:
                there |= {w: (s["looks"].get(w, spec[w]), s[w]) for w in ("friend", "third") if s.get(w)}  # fmt: skip
            out.append((n, half, there, one["place"]))
    return out


def where(place):
    return tuple(place.get(k) for k in ("kind", "seed", "of"))


def clothes(look):
    """What somebody wears, without hair: that has a line of its own."""
    worn = {k: v for k, v in (look.get("clothes") or {}).items() if k != "hair"}
    return json.dumps([worn, look.get("scarf"), look.get("wear")], sort_keys=True)


def hair(look):
    return json.dumps((look.get("clothes") or {}).get("hair"), sort_keys=True)


def people(spec, name):
    """Between the shots: who looks different, or lost what was in the hand."""
    out, last = [], {}
    order = list(spec["shots"])
    for n, _half, there, place in scenes(spec):
        for who, (look, acts) in there.items():
            before = last.get(who)
            shot = spec["shots"][n]
            now = KEYS[who] if who != shot.get("who") else "character"
            end = (shot.get("turns") or [{}])[-1].get(now) or look
            if (shot.get("film") or {}).get("time") == "reverse":
                look, end = end, look
            last[who] = (n, end, acts, place)
            if not before or before[0] == n:
                continue
            m, old, did, was = before
            for k, thing in BODY.items():
                if look.get(k) != old.get(k):
                    out.append((FIX, n, f"{name(who)}: {thing}ไม่เหมือนช็อต {m}"))
            if hair(look) != hair(old):
                out.append((FIX, n, f"{name(who)}: ทรงผมหรือสีผมไม่เหมือนช็อต {m}"))
            if order.index(n) - order.index(m) != 1 or where(place) != where(was):
                continue
            if clothes(look) != clothes(old) and place["time"] == was["time"]:
                out.append((FIX, n, f"{name(who)}: ชุดไม่เหมือนช็อต {m} ทั้งที่อยู่ที่เดิมเวลาเดิม"))  # fmt: skip
            held, now = did[-1]["hold"], acts[0]["hold"]
            if held != "none" and now != held and did[-1]["move"] not in PASSES:
                out.append((LOOK, n, f"{name(who)}: ช็อต {m} ถือ {held} อยู่ แต่ช็อตนี้ไม่ได้ถือ"))  # fmt: skip
    return out


def times(spec):
    """Two shots after each other in one place: day, dusk, night, and the same weather."""
    out, before = [], None
    for n, half, _there, place in scenes(spec):
        if half is None and before and where(before[1]) == where(place):
            m, was = before
            if DAY[place["time"]] < DAY[was["time"]]:
                out.append((LOOK, n, f"เวลาย้อนจาก {was['time']} ในช็อต {m} เป็น {place['time']} ที่เดิม ถ้าเป็นวันใหม่ให้บอกคนดู"))  # fmt: skip
            if place.get("weather") != was.get("weather"):
                out.append((LOOK, n, f"อากาศเปลี่ยนจากช็อต {m} ทั้งที่อยู่ที่เดิม"))
        before = None if half else (n, place)
    return out


def sides(spec, name):
    """me stands on the left of friend everywhere: a split that has them the other way round."""
    both = any(s.get("friend") for s in spec["shots"].values())
    rows = [(n, [h["who"] for h in s["split"]]) for n, s in spec["shots"].items() if s.get("split")]  # fmt: skip
    ways = {tuple(r) for _n, r in rows}
    if not both and len(ways) < 2:
        return []
    return [(LOOK, n, f"{name('me')} กับ {name('friend')} สลับข้างกับช็อตอื่น") for n, r in rows if r == ["friend", "me"]]  # fmt: skip


def said_by(spec):
    """[(shot, voice, who, the words that are shown while it is heard)]"""
    out = []
    for n, s in spec["shots"].items():
        if s.get("lines"):
            out += [(n, x["voice"], x["who"], x.get("text") or "") for x in s["lines"] if x["voice"]]  # fmt: skip
        elif s["voice"]:
            who = "teller" if s.get("split") else s.get("who") or "me"
            out.append((n, s["voice"], who, "".join(c["text"] for c in s["say"])))
    out += [(k, spec[k]["voice"], "teller", "") for k in ("intro", "outro") if (spec.get(k) or {}).get("voice")]  # fmt: skip
    return out


def voices(spec, heard, name):
    """heard: {voice: what Whisper heard}."""
    out, owner = [], {}
    for n, f, who, text in said_by(spec):
        if who != "teller" and owner.setdefault(f, who) != who:
            out.append((FIX, n, f"{f} เป็นเสียงของทั้ง {name(owner[f])} และ {name(who)}"))
        want, got = sound(text), sound(heard.get(f, ""))
        if want and got:
            alike = difflib.SequenceMatcher(None, want, got, autojunk=False).ratio()
            if alike < 0.8:
                out.append((LOOK, n, f"ซับกับเสียงไม่ตรงกัน ({f}): ซับ \"{' '.join(writing.plain(text).split())}\" เสียง \"{heard[f].strip()}\""))  # fmt: skip
    return out


def reading(spec):
    out = []
    for n, s in spec["shots"].items():
        for c in s["say"]:
            long = c["to"] - c["at"]
            if long > 0 and letters(c["text"]) / long > FAST:
                out.append((LOOK, n, f"ซับ \"{' '.join(writing.plain(c['text']).split())}\" อ่านไม่ทัน: {long:.1f} วินาที"))  # fmt: skip
    return out


def earlier(before, project, data):
    """The episodes before this one, the last at the end: by their numbers, or as they were made."""
    number = (data.get("episode") or {}).get("number")
    if number is not None and any("number" in e for e in before.values()):
        rows = [(p, e) for p, e in before.items() if p != project and e.get("number", number) < number]  # fmt: skip
        return sorted(rows, key=lambda r: r[1]["number"])
    rows = list(before.items())
    at = list(before).index(project) if project in before else len(rows)
    return rows[:at]


def shows(texts, w):
    """Are the words in the texts? Signs, capitals and spaces do not matter, only that words stay apart;
    a break in a line can be inside a word or between two."""
    text = " ".join(re.sub(r"\s*[\n|]\s*", "\0", writing.plain(x)) for x in texts)
    letter = r"\w\u0e31-\u0e4e"
    parts = [r"\0?".join(map(re.escape, x)) for x in re.findall(f"[{letter}]+", w)]
    return bool(parts) and bool(re.search(f"[^{letter}]+".join(parts), text, re.IGNORECASE))  # fmt: skip


def in_series(spec, data, series, before, project, heard):
    """before: what is known of the episodes; the one made now does not count."""
    import prod_stickman_series as library

    out = []
    for who, n in series["roles"].items():
        given, own = data.get(KEYS[who]) or {}, library.person(series["cast"][n])
        if more := sorted(k for k in given if given[k] != own.get(k)):
            out.append((LOOK, "", f"{own.get('tag', {}).get('text', n)}: ตอนนี้ตั้ง {', '.join(more)} ไม่เหมือนในคลัง"))  # fmt: skip
        past = [(p, e["looks"][n]) for p, e in earlier(before, project, data) if n in e.get("looks", {})]  # fmt: skip
        if past and json.dumps(past[-1][1], sort_keys=True) != json.dumps(spec[KEYS[who]], sort_keys=True):  # fmt: skip
            out.append((LOOK, "", f"{own.get('tag', {}).get('text', n)}: หน้าตาหรือชุดไม่เหมือนตอน {past[-1][0]}"))  # fmt: skip
    for n, s in spec["shots"].items():
        shown = [c["text"] for c in s["say"]] + [(s.get("headline") or {}).get("text", "")]  # fmt: skip
        out += [(FIX, n, f"มีคำที่ซีรีส์นี้ไม่ใช้: {w}") for w in series["avoid"] if shows(shown, w)]  # fmt: skip
    for k in ("intro", "outro"):
        shown = [str(v) for x, v in (spec.get(k) or {}).items() if x in ("title", "sub", "button", "name") and v]  # fmt: skip
        out += [(FIX, k, f"มีคำที่ซีรีส์นี้ไม่ใช้: {w}") for w in series["avoid"] if shows(shown, w)]  # fmt: skip
    for n, f, _who, _text in said_by(spec):
        got = sound(heard.get(f, ""))
        out += [(FIX, n, f"ในเสียง {f} มีคำที่ซีรีส์นี้ไม่ใช้: {w}") for w in series["avoid"] if sound(w) and sound(w) in got]  # fmt: skip
    return out


def cameras(spec):
    """What a cutter would see in the shots with film: (prod_stickman_film.py)."""
    rows = []
    for n, s in spec["shots"].items():
        there = ["me", *(w for w in ("friend", "third") if s.get(w))]
        walks = bool(moves.travelled(s["do"], s["seconds"])) if s.get("film") else False
        rows.append((n, None if s.get("split") else s.get("film"), there, walks, where(s["place"])))  # fmt: skip
    return [(LOOK, n, text) for n, text in film.rules(rows, spec["size"])]


# ---------- what the pictures show ----------


def captions_top(spec, wrap, wide=None):
    """{shot: [(from, to, how far down a row of words begins, half as wide as it is; 0 to 1)]}"""
    w, h = spec["size"]
    big, out = round(min(w * 0.115, h * 0.075)), {}
    for n, s in spec["shots"].items():
        for c in s["say"]:
            if c.get("where") == "top":
                continue  # as high as a headline, which is not looked at either
            text = writing.plain(writing.safe(c["text"]))
            lines = [y for x in text.splitlines() for y in (wrap(x, big, w * 0.86) or [""])]  # fmt: skip
            # a font's line in libass is as high as its size; the first row has air over it
            for i, y in enumerate(lines):
                half = wide(y, big) / w / 2 if wide else 0.43
                out.setdefault(n, []).append((c["at"], c["to"], 1 - 0.156 - (len(lines) - i - 0.2) * big / h, half))  # fmt: skip
    return out


def in_picture(spec, seen, tops, name):
    """seen: {shot or shot.left or shot.right: [[frame, {who: [left, top, right, bottom]}]]}, all 0 to 1
    from the top left; only the worst of each kind in a shot is told."""
    out = []
    for part, rows in seen.items():
        n, _, side = part.partition(".")
        s = spec["shots"].get(n)
        if s is None:
            continue
        one = s["split"][side == "right"] if side else s
        first = one.get("who") or "me"
        worst = {}
        for frame, heads in rows:
            t = (frame - 1) / spec["fps"]
            if one.get("zoom") is not None and t > one["zoom"]:
                continue  # that comes close on purpose
            heads = {first if k == "me" else k: b for k, b in heads.items()}
            for who, (x0, y0, x1, y1) in heads.items():
                wide, high = max(1e-6, x1 - x0), max(1e-6, y1 - y0)
                if x1 < 0 or x0 > 1 or y1 < 0 or y0 > 1:
                    continue  # not in this picture
                cut = max(-x0 / wide, (x1 - 1) / wide, -y0 / high, (y1 - 1) / high)
                if cut > 0.06 and not one.get("film"):  # there the frame is chosen
                    note(worst, ("edge", who), cut, t)
                # where the head is in the whole picture: a half of a split is half as wide
                left, right = [x / 2 + 0.5 * (side == "right") for x in (x0, x1)] if side else (x0, x1)  # fmt: skip
                for a, b, top, half in tops.get(n, []):
                    if right < 0.5 - half or left > 0.5 + half:
                        continue  # beside the words
                    # the chin may touch the words, the mouth may not go under them
                    if a <= t <= b and (over := (y1 - top) / high) > 0.22:
                        note(worst, ("words", who), over, t)
            touching = any(r["at"] - 0.6 <= t <= r["at"] + r["seconds"] + 0.6 for r in one.get("touch") or [])  # fmt: skip
            pairs = [(a, b) for i, a in enumerate(heads) for b in list(heads)[i + 1 :]]
            for a, b in [] if touching else pairs:
                p, q = heads[a], heads[b]
                over = min(p[2], q[2], 1) - max(p[0], q[0], 0)
                if min(p[3], q[3], 1) > max(p[1], q[1], 0) and over > 0.2 * min(p[2] - p[0], q[2] - q[0]):  # fmt: skip
                    note(worst, ("heads", a, b), over, t)
        for (kind, *who), (_much, t) in worst.items():
            what = {"edge": "หัวเกินขอบภาพ", "words": "ซับทับหน้า", "heads": "หัวบังกัน"}[kind]
            half = {"left": " (จอซ้าย)", "right": " (จอขวา)"}.get(side, "")
            out.append((FIX if kind != "heads" else LOOK, n, f"{' กับ '.join(map(name, who))}: {what} ที่วินาที {t:.1f}{half}"))  # fmt: skip
    return out


def note(worst, key, much, t):
    if key not in worst or much > worst[key][0]:
        worst[key] = (much, t)


# ---------- all of it ----------


def names(spec, data):
    tags = {w: (data.get(k) or {}).get("tag") for w, k in KEYS.items()}
    tags = {w: v.get("text") if isinstance(v, dict) else v for w, v in tags.items()}
    usual = {"me": "ตัวที่ 1", "friend": "ตัวที่ 2", "third": "ตัวที่ 3"}
    return lambda who: str(tags.get(who) or usual.get(who, who))


def found(spec, data, series=None, before=None, project="", heard=None, seen=None, wrap=None, wide=None):  # fmt: skip
    """[(how bad, shot, what)], what should be changed first."""
    name = names(spec, data)
    out = people(spec, name) + times(spec) + sides(spec, name) + voices(spec, heard or {}, name) + reading(spec) + cameras(spec)  # fmt: skip
    if series:
        out += in_series(spec, data, series, before or {}, project, heard or {})  # fmt: skip
    if seen:
        out += in_picture(spec, seen, captions_top(spec, wrap, wide), name)
    order = {n: i for i, n in enumerate(spec["shots"])}
    return sorted(dict.fromkeys(out), key=lambda r: (r[0] != FIX, order.get(r[1], -1)))


def report(rows, seen=None, wrong=()):
    """continuity.txt"""
    fix = sum(r[0] == FIX for r in rows)
    out = [f"ตรวจความต่อเนื่อง: {FIX} {fix} จุด, {LOOK} {len(rows) - fix} จุด"]
    out += [f"[{bad}] {f'{n}: ' if n else ''}{what}" for bad, n, what in rows]
    out += [f"(ไม่ได้เทียบเสียงกับซับ: {x})" for x in wrong]
    if not seen or not any(seen.values()):
        out.append("(ยังไม่ได้ตรวจจากภาพ)")
    out += ["", "เครื่องตรวจได้เฉพาะที่วัดได้ เนื้อเรื่อง การแสดง และมุกยังต้องให้คนดู"]
    return "\n".join(out) + "\n"
