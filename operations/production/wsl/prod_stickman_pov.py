"""camera: pov of prod ai stickman: the picture is what the character me sees. Nobody sees me, only the two hands and
what they hold. Plain numbers, no Blender (prod_stickman.py reads the story, prod_stickman_pov_blend.py builds it,
prod_stickman_pov_test.py checks this).

Places are of the one who looks, in metres: ahead, to the left, up from the eyes."""

import math

import prod_scene as ps
import prod_stickman_moves as moves

DOES = ("none", "hold", "give", "take", "drink", "point", "press", "wave", "open", "thumb", "wai")  # fmt: skip
WITH = ("hold", "give", "take", "drink")  # these have a thing in the hand
PRINTED = {  # what has words on it: (how wide, how high in metres, the size of its picture)
    "paper": (0.3, 0.42, (900, 1260)),
    "ticket": (0.36, 0.2, (1080, 600)),
    "phone": (0.21, 0.4, (756, 1440)),
}
THINGS = {  # of prod_stickman_things.py and _stage.py, the bowl (of food) is only here: (half as wide, how far below its middle it is held, size)
    "money": (0.05, 0.02, 1.0),
    "cup": (0.06, 0.0, 1.0),
    "burger": (0.1, 0.0, 0.9),
    "box": (0.17, 0.02, 0.75),
    "gift": (0.13, 0.0, 0.85),
    "key": (0.02, 0.0, 1.1),
    "flower": (0.02, 0.06, 1.0),
    "trophy": (0.05, 0.02, 0.9),
    "bowl": (0.15, 0.0, 1.0),
    "shoes": (0.1, 0.03, 0.8),
    "bolt": (0.1, 0.13, 0.85),
}
HOLDS = (*PRINTED, *THINGS)
LOOKS = {  # (turned to the left, up) in radians
    "ahead": (0.0, 0.0),
    "hands": (0.0, -0.16),
    "down": (0.0, -0.75),
    "feet": (0.0, -1.15),
    "up": (0.0, 0.5),
    "left": (0.6, 0.0),
    "right": (-0.6, 0.0),
}
THROUGH = ("peephole", "keyhole")
GOODS = ("fruit", "bottle", "jar", "box", "bowl", "candle", "garland", "basket")
WORDS = {"title": 40, "big": 24, "sub": 40}  # letters at most
KEYS = {
    "pov": {"hands", "look", "come", "near", "low", "through", "counter", "shelf"},
    "hand": {"at", "do", "hold", "side", "words"},
    "words": {"title", "big", "sub", "lines", "color", "torn", "wet"},
    "look": {"at", "to"},
    "counter": {"color", "goods"},
    "shelf": {"goods", "color"},
}
NOT = ("do", "mood", "hold", "gaze", "hand", "fx", "who", "touch", "pet", "ride", "traffic", "crowd", "city", "map",
       "chart", "split")  # fmt: skip
TWO = 0.4  # metres further away from two of them
FAR, NEAR = (
    3.4,
    1.72,
)  # metres from the eyes to who stands there: when it begins to come closer, and there
LENS = 21.0  # wide, as eyes see
CLOSE = 4.5  # metres that near: takes the eyes further into the place, at most
LOW = 1.0  # metres that the eyes go down, at most
UNDER = 0.34  # metres under the face that the eyes rest on: the hands are seen too
EASE = 0.32  # seconds from one thing the hands do to the next
MOST = 40  # things the hands do, or places the eyes look at, in one shot
GIVEN = 0.75  # seconds after which what is given is gone, and what is taken is there
AWAY = (
    (0.34, -0.3, -0.72),
    (1.0, 0.1, 0.35),
)  # a hand that is not seen: where it is, where it points


# ---------- reading ----------


def _one(v, where, names, fail):
    if v not in names:
        fail(f"{where}: {', '.join(names)}, not {v!r}")
    return v


def _rows(v, where, key, seconds, fail):
    """A word, a table or a list of tables that begin one after another."""
    rows = v if isinstance(v, list) else [v]
    if len(rows) > MOST:
        fail(f"{where}: at most {MOST} in one shot")
    if not rows:
        fail(f"{where}: an empty list: leave it out, or write what comes")
    out, last = [], -1.0
    for i, r in enumerate(rows):
        w = f"{where} {i + 1}" if len(rows) > 1 else where
        r = ps.table({"do" if key == "hand" else "to": r} if isinstance(r, str) else r, w, KEYS[key])  # fmt: skip
        at = ps.number(r.get("at", 0), f"{w}.at", 0, seconds)
        if at <= last:
            fail(f"{w}.at: later than the one before it")
        last = at
        out.append((w, at, r))
    return out


def _words(v, where, fail):
    v = ps.table({"big": v} if isinstance(v, str) else v, where, KEYS["words"])
    out = {"color": ps.colour(v.get("color", "#2f6fd0"), f"{where}.color")}
    for k, most in WORDS.items():
        x = v.get(k)
        if x is not None and (not isinstance(x, str | int) or isinstance(x, bool) or not 0 < len(str(x).strip()) <= most):  # fmt: skip
            fail(f"{where}.{k}: words in quotes, at most {most} letters")
        out[k] = str(x).strip() if x is not None else None
    lines = v.get("lines", [])
    if not isinstance(lines, list) or len(lines) > 5 or any(not isinstance(x, str) or not 0 < len(x.strip()) <= 40 for x in lines):  # fmt: skip
        fail(f"{where}.lines: a list of at most 5 rows, each at most 40 letters")
    out["lines"] = [x.strip() for x in lines]
    if v.get("torn") not in (None, False, True):
        fail(f"{where}.torn: true: a strip is torn out of it, under the title")
    if v.get("torn"):
        out["torn"] = True
    if not isinstance(v.get("wet"), bool | None):
        fail(f"{where}.wet: true: drops of rain are on it")
    if v.get("wet"):
        out["wet"] = True
    if not any(out[k] for k in (*WORDS, "lines")):
        fail(f"{where}: title, big, sub or lines: what is written on it")
    return out


words_of = _words  # the timetable of a bus stop has words too


def _goods(v, where, fail):
    rows = v if isinstance(v, list) else [v]
    if not rows or len(rows) > len(GOODS):
        fail(f"{where}: one or more of {', '.join(GOODS)}")
    return [_one(x, where, GOODS, fail) for x in rows]


def read(v, shot, where, seconds, fail):
    """pov: of a shot with camera: pov. shot: all of the shot, for what does not go with it."""
    for k in NOT:
        if k in shot:
            more = ": pov: {hands: ..} says what my hands do, friend: what the other one does" if k in ("do", "hold", "mood", "hand") else ""  # fmt: skip
            fail(f"{where}.{k}: not with camera: pov, which nobody sees me in{more}")
    v = ps.table(v, f"{where}.pov", KEYS["pov"])
    hands, was = [], None
    for w, at, r in _rows(v.get("hands", "none"), f"{where}.pov.hands", "hand", seconds, fail):  # fmt: skip
        do = _one(r.get("do", "hold" if r.get("hold") is not None else "none"), f"{w}.do", DOES, fail)  # fmt: skip
        # what was in the hand stays there
        same = (
            was if do in ("hold", "give", "drink") and r.get("hold") is None else None
        )
        thing, words = r.get("hold"), r.get("words")
        if do in WITH:
            if thing is None and not same:
                fail(f"{w}.hold: what is in the hand: {', '.join(HOLDS)}")
            thing = (
                _one(thing, f"{w}.hold", HOLDS, fail)
                if thing is not None
                else same["hold"]
            )
            last = hands[-1] if hands else {"do": "none"}
            if last["do"] == "take" != do and last["hold"] == thing and at < last["at"] + GIVEN - 1e-6:  # fmt: skip
                fail(
                    f"{w}.at: what is taken is in the hand {GIVEN} seconds after it began"
                )
            if isinstance(words, dict) and words.get("torn") and thing != "paper":
                fail(f"{w}.words.torn: only paper tears")
            if words is not None and thing not in PRINTED:
                fail(f"{w}.words: only on {', '.join(PRINTED)}")
            words = _words(words, f"{w}.words", fail) if words is not None else same["words"] if same and same["hold"] == thing else None  # fmt: skip
            if thing in ("paper", "ticket") and words is None:
                fail(f"{w}.words: what is written on the {thing}")
        elif thing is not None or words is not None:
            fail(f"{w}: hold and words go with do: {', '.join(WITH)}")
        side = _one(r.get("side", same["side"] if same else "both" if thing in ("box", "gift", "trophy", "bowl") else "right"), f"{w}.side", ("right", "left", "both"), fail)  # fmt: skip
        was = {"at": at, "do": do, "hold": thing if do in WITH else "none", "side": side, "words": words}  # fmt: skip
        hands.append(was)
        if do == "give" or do not in WITH:  # there is nothing in the hand any more
            was = None
    if hands[0]["at"] > 0:
        hands.insert(0, {"at": 0, "do": "none", "hold": "none", "side": "right", "words": None})  # fmt: skip
    look = [{"at": at, "to": _one(r.get("to"), f"{w}.to", tuple(LOOKS), fail)}
            for w, at, r in _rows(v.get("look", "ahead"), f"{where}.pov.look", "look", seconds, fail)]  # fmt: skip
    if look[0]["at"] > 0:
        look.insert(0, {"at": 0, "to": "ahead"})
    out = {"hands": hands, "look": look, "come": ps.number(v.get("come", 0), f"{where}.pov.come", 0, seconds), "version": 2}  # fmt: skip
    start, near = None, v.get("near", 0)
    if isinstance(near, list):  # [from, to]: walked in the seconds of come
        if len(near) != 2 or not out["come"]:
            fail(f"{where}.pov.near: [from, to] in metres, with come: the seconds it takes")  # fmt: skip
        start, near = (ps.number(x, f"{where}.pov.near", 0, CLOSE) for x in near)
    near = ps.number(near, f"{where}.pov.near", 0, CLOSE)
    if start is not None:
        out["from"] = start
    if near or start:
        if (
            any(shot.get(k) for k in ("friend", "third"))
            or v.get("counter")
            or v.get("shelf")
        ):
            fail(
                f"{where}.pov.near: only when nobody and no stall stands in front of the eyes"
            )
        out["near"] = near
    low = ps.number(v.get("low", 0), f"{where}.pov.low", 0, LOW)
    if low:  # who looks bends down
        out["low"] = low
    if v.get("through") not in (None, False):
        out["through"] = _one(v["through"], f"{where}.pov.through", THROUGH, fail)
        if any(h["do"] != "none" for h in hands):
            fail(f"{where}.pov.through: no hands are seen through a {out['through']}: leave hands out")  # fmt: skip
    if v.get("counter") not in (None, False):
        c = ps.table({} if v["counter"] is True else v["counter"], f"{where}.pov.counter", KEYS["counter"])  # fmt: skip
        out["counter"] = {"color": ps.colour(c.get("color", "#d8402f"), f"{where}.pov.counter.color"),
                          "goods": _goods(c["goods"], f"{where}.pov.counter.goods", fail) if c.get("goods") else []}  # fmt: skip
    if v.get("shelf") is not None:
        c = v["shelf"] if isinstance(v["shelf"], dict) else {"goods": v["shelf"]}
        c = ps.table(c, f"{where}.pov.shelf", KEYS["shelf"])
        out["shelf"] = {"color": ps.colour(c.get("color", "#d8402f"), f"{where}.pov.shelf.color"),
                        "goods": _goods(c.get("goods"), f"{where}.pov.shelf.goods", fail)}  # fmt: skip
    return out


def lens(v):
    """What the eyes look through, as prod_stickman_optics.py wants it: None when it is nothing."""
    return {"views": [], "through": v["through"]} if v and v.get("through") else None


# ---------- moving ----------


def now(rows, t):
    """The row at t seconds, and the one before it."""
    n = max((i for i, r in enumerate(rows) if r["at"] <= t + 1e-9), default=0)
    return rows[n], rows[n - 1] if n else None


def mix(a, b, k):
    if isinstance(a, tuple | list):
        return tuple(mix(x, y, k) for x, y in zip(a, b))
    return a + (b - a) * k


def look_at(rows, n, t):
    """Where row n looks, coming from where the eyes were when it began."""
    way = LOOKS[rows[n]["to"]]
    k = moves.ease((t - rows[n]["at"]) / 0.45)
    return mix(look_at(rows, n - 1, rows[n]["at"]), way, k) if n and k < 1 else way


def eyes(pov, t, seconds, people=1):
    """(turned to the left, up, metres to who stands there, a little up and down)"""
    way = look_at(pov["look"], pov["look"].index(now(pov["look"], t)[0]), t)
    come = pov["come"]
    k = min(1.0, t / come) if come else 1.0
    far = mix(FAR, NEAR, k * k * (3 - 2 * k)) if come and "from" not in pov else NEAR - 0.05 * moves.ease(t / max(seconds, 3))  # fmt: skip
    far += TWO if people > 1 else 0.0
    steps = (
        math.sin(math.pi * k) if come and k < 1 else 0.0
    )  # they go softer at both ends
    bob = 0.022 * steps * abs(math.sin(t * 6.2)) + 0.004 * math.sin(t * 1.7)
    turn = 0.008 * math.sin(t * 0.9) + 0.012 * steps * math.sin(t * 6.2)
    return way[0] + turn, way[1] + 0.006 * math.sin(t * 1.3), far, bob


def nearer(pov, t):
    """Metres further into the place than usual; with come: they are walked."""
    k = min(1.0, t / pov["come"]) if pov["come"] else 1.0
    return mix(pov.get("from", 0.0), pov.get("near", 0.0), k * k * (3 - 2 * k))


SHAPES = {  # how much is seen of the thumb and of four fingers, is the hand seen from its edge, is its thumb on top
    "grip": (1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    "fist": (0.35, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    "point": (0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    "open": (1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0),
    "thumb": (1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0),
    "flat": (0.8, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0),
}


def across(way, side, top):
    """Where the thumb is on a hand that points along way (a unit vector): to the other hand, or on top of it. In
    between it goes round by the side of the eyes, so that it never turns over at once."""
    v = (-3.2 * top * (1 - top), side * (1 - top), top)
    along = sum(a * b for a, b in zip(v, way))
    v = [a - along * b for a, b in zip(v, way)]
    long = math.sqrt(sum(a * a for a in v))
    return tuple(a / long for a in v)


def of(row, t):
    """What the right hand does t seconds into a row: {hand: (place, where it points, shape), thing: (place, turned,
    is it there)}. The left one is its mirror image."""
    do, since = row["do"], t - row["at"]
    if do == "none":
        return {"hand": (*AWAY, "fist"), "thing": None}
    if do in WITH:
        thing = row["hold"]
        both = row["side"] == "both"
        if thing in PRINTED:
            wide, high, _size = PRINTED[thing]
            half, low, deep = wide / 2, high * 0.4, 0.075
            at = (0.6, 0.0, -0.17)
        else:
            half, low, _size = THINGS[thing]
            deep = -0.02
            at = (0.56, 0.0 if both else -0.05, -0.2)
        there, gone = True, 0.0
        if do in ("give", "take"):
            k = since / GIVEN
            if do == "give":
                there = k < 1
                out = moves.ease(k)
                gone = moves.ease((k - 1.25) / 0.8)  # the empty hand goes down
            else:
                there = k >= 1 - 1e-6
                out = moves.ease(k) if k < 1 else 1 - moves.ease((k - 1) / 0.8)
            at = mix(at, (0.95, at[1] * 0.6, -0.2), out)
        tip = 0.0
        if do == "drink":
            k = moves.ease(since / 0.5) * (1 - moves.ease((since - 1.4) / 0.4))
            at, tip = mix(at, (0.27, 0.0, -0.13), k), 0.9 * k
        at = (at[0], at[1], at[2] + 0.004 * math.sin(t * 2.1))
        # beside its lower edge; the thumb lies over the front
        hand = (at[0] + deep, at[1] - half - 0.03, at[2] - low)
        hand, way = mix(hand, AWAY[0], gone), mix((0.35, 0.3, 1.0), AWAY[1], gone)
        return {"hand": (hand, way, "grip"), "thing": (at, tip, there)}
    if do in ("point", "press"):
        k = 0.5 - 0.5 * math.cos(min(since, 1.2) * 5.2) if do == "press" else 0.12 * math.sin(since * 5)  # fmt: skip
        return {"hand": ((0.5 + 0.13 * k, -0.12 + 0.02 * k, -0.22 + 0.03 * k), (1.0, 0.16, 0.42), "point"), "thing": None}  # fmt: skip
    if do == "wave":
        way = 0.42 * math.sin(since * 9)
        return {"hand": ((0.6, -0.19 - 0.05 * way, -0.14), (0.05, -way, 1.0), "open"), "thing": None}  # fmt: skip
    if do == "open":
        return {"hand": ((0.52, -0.09, -0.27), (1.0, 0.12, 0.42), "open"), "thing": None}  # fmt: skip
    if do == "thumb":
        return {"hand": ((0.55, -0.13, -0.2), (0.35, 1.0, 0.1), "thumb"), "thing": None}  # fmt: skip
    bow = 0.05 * math.sin(math.pi * min(1.0, since / 1.4))
    return {
        "hand": ((0.52, -0.034, -0.27 + bow), (0.1, 0.12, 1.0), "flat"),
        "thing": None,
    }  # wai


CUES = {"give": "whoosh", "take": "whoosh", "drink": "sip", "press": "pop", "wave": "whoosh"}  # fmt: skip


def cues(pov, seconds):
    """[(second, sound, dB)] of what the hands do; money that changes hands rings."""
    out = []
    for r in pov["hands"]:
        if r["do"] in CUES:
            out.append((r["at"] + (0.45 if r["do"] == "drink" else 0.05), CUES[r["do"]], -14))  # fmt: skip
        if r["do"] in ("give", "take") and r["hold"] == "money":
            out.append((r["at"] + GIVEN, "cash", -10))
    return [c for c in out if c[0] < seconds]


def hand_at(rows, n, own, t):
    """The hand on one side in row n, as the right one. It comes from where it was when that row began."""
    r = rows[n]
    got = of(r, t)
    both = r["side"] == "both" or r["do"] == "wai"
    place, way, shape = got["hand"] if both or r["side"] == own else (*AWAY, "fist")
    hand = place, way, SHAPES[shape]
    k = moves.ease((t - r["at"]) / EASE)
    return mix(hand_at(rows, n - 1, own, r["at"]), hand, k) if n and k < 1 else hand


def thing_at(rows, n, t):
    """(where the thing in the hand is, how far it is tipped), or None."""
    r = rows[n]
    thing = of(r, t)["thing"]
    if not thing or not thing[2]:
        return None
    (x, y, z), tip, _there = thing
    new = (x, -y if r["side"] == "left" else y, z), tip
    k = moves.ease((t - r["at"]) / EASE)
    if not n or k >= 1:
        return new
    before = rows[n - 1]
    # new words on a phone in the hand: the same phone; after one that was given, or in the other hand: another one
    stays = before["do"] != "give" and before["side"] == r["side"]
    same = before["hold"] == r["hold"] and (before["words"] == r["words"] or stays)
    old = thing_at(rows, n - 1, r["at"]) if same else None
    return mix(old or ((x, new[0][1], z - 0.75), tip), new, k)  # or from below


def pose(rows, t):
    """{right, left: (place, where it points, [five fingers, is it seen from its edge]), thing: name, at, tip, row}"""
    n = rows.index(now(rows, t)[0])
    out = {"right": hand_at(rows, n, "right", t), "thing": None, "row": n}
    (a, b, c), (d, e, f), shape = hand_at(rows, n, "left", t)
    out["left"] = (a, -b, c), (d, -e, f), shape
    if thing := thing_at(rows, n, t):
        out |= {"thing": rows[n]["hold"], "at": thing[0], "tip": thing[1]}
    return out


# ---------- what is written on a thing ----------


def _rows_of(words, w, sizes, colors):
    """([pictures of the words below the title], the first that does not fit or None)"""
    import prod_stickman_cards as cards

    big, sub, small = sizes
    ink, second, soft = colors
    want = [("big", words["big"], big, 2, ink), ("sub", words["sub"], sub, 2, second)]
    want += [("lines", x, small, 1, soft if n % 2 else ink) for n, x in enumerate(words["lines"])]  # fmt: skip
    rows = []
    for k, text, size, most, color in want:
        if text:
            made = cards.text_picture(text, w * 0.88, size, most, color)
            if made is None:
                return rows, k
            rows.append(made)
    return rows, None


def tear(d, w, top, bottom):
    """A strip that somebody tore out of a sheet, from its right edge to close to the left one."""
    left, n = round(w * 0.07), 15
    # how far each corner goes into the paper
    steps = (0.0, 0.5, 0.2, 0.9, 0.35, 0.75, 0.1, 0.6)
    deep = (bottom - top) * 0.16
    across = [left + (w - left) * k / n for k in range(n + 1)]
    upper = [(x, top + deep * steps[k % 8]) for k, x in enumerate(across)]
    lower = [(x, bottom - deep * steps[(k * 3 + 2) % 8]) for k, x in enumerate(across)][::-1]  # fmt: skip
    edge = round(w * 0.012)
    frayed = [(x - edge, y - edge) for x, y in upper] + [(x - edge, y + edge) for x, y in lower]  # fmt: skip
    d.polygon(frayed, fill=(205, 198, 180))
    d.polygon(upper + lower, fill=(30, 27, 30))


def rained(im):
    """Drops of rain on a sheet: the paper is darker where they fell, and the ink has run a little."""
    from PIL import Image, ImageDraw, ImageFilter

    w, h = im.size
    mask = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(mask)
    for k in range(34):
        x, y = (
            w * ((k * 0.381966 + 0.07) % 1),
            h * ((k * 0.6180339 + 0.13 * (k % 3)) % 1),
        )
        r = w * (0.011 + 0.03 * ((k * 7) % 11) / 11)
        d.ellipse((x - r, y - r * 1.15, x + r, y + r * 1.15), fill=255)
    wet = im.filter(ImageFilter.GaussianBlur(w * 0.006)).point(
        lambda v: round(v * 0.74)
    )
    im.paste(wet, (0, 0), mask.filter(ImageFilter.GaussianBlur(2)))


def draw(words, kind, dest=None):
    """The words of a sheet, a ticket or the screen of a phone as a picture (None: a screen without words).
    Returns the first part that does not fit, or None."""
    from PIL import Image, ImageDraw

    import prod_stickman_cards as cards

    w, h = PRINTED[kind][2]
    dark, tall = kind == "phone", h > w
    im = Image.new("RGB", (w, h), (24, 28, 40) if dark else (252, 251, 246))
    d = ImageDraw.Draw(im)
    if words is None:
        d.rounded_rectangle((60, 200, w - 60, h - 200), 50, fill=(90, 170, 240))
        if dest:
            im.save(dest)
        return None
    ink, soft = ((255, 255, 255), (150, 160, 180)) if dark else ((22, 26, 44), (110, 115, 130))  # fmt: skip
    color = tuple(words["color"])
    # a colour that is hard to read on the sheet is only behind the title
    light = sum(c * k for c, k in zip(color, (0.3, 0.59, 0.11)))
    second = color if (light > 95 if dark else light < 165) else ink
    y, band = round(h * 0.06) if dark else 0, round(h * (0.13 if tall else 0.24))
    if words["title"]:
        d.rectangle((0, y, w, y + band), fill=color)
        made = cards.text_picture(words["title"], w * 0.88, round(band * 0.6), 1, cards.ink_on(color))  # fmt: skip
        if made is None:
            return "title"
        im.paste(made, ((w - made.width) // 2, y + (band - made.height) // 2), made)
        y += band
    if words.get("torn"):
        tear(d, w, y + round(h * 0.07), y + round(h * 0.3))
        y += round(h * 0.31)
    sizes = (0.4, 0.17, 0.088) if tall else (0.24, 0.1, 0.062)
    for k in (1.0, 0.85, 0.72, 0.6, 0.5):
        rows, wrong = _rows_of(words, w, [round(w * x * k) for x in sizes], (ink, second, soft))  # fmt: skip
        gap = round(h * 0.02 * k)
        need = sum(m.height + gap for m in rows)
        if not wrong and need <= h - y - gap:
            break
        wrong = wrong or ("lines" if words["lines"] else "big")
    else:
        return wrong
    y += round((h - y - need) * 0.42)
    for made in rows:
        im.paste(made, ((w - made.width) // 2, y), made)
        y += made.height + gap
    if words.get("wet"):
        rained(im)
    if dest:
        im.save(dest)
    return None
