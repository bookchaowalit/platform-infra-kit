"""The crowd of prod ai stickman: who stands or walks where, in what clothes, and from where the
camera sees them all. Plain numbers, no Blender (prod_stickman_test.py checks this).

A crowd is a few bodies, each moved like a character, and many people who are copies of them: two
hundred cost little more than twenty. The same seed gives the same crowd."""

import math
import random

import prod_stickman_body as bodies
import prod_stickman_looks as wardrobe
import prod_stickman_moves as moves

KINDS = ("street", "queue", "around", "grid")
MOST, BODIES = 300, 24  # people in a shot; bodies they are copies of
DOES = {
    "street": ("walk",),
    "queue": ("stand", "listen"),
    "around": ("stand", "listen"),
    "grid": ("stand",),
}
USUAL = {
    "casual": 4,
    "hoodie": 3,
    "office": 3,
    "sport": 2,
    "suit": 1,
    "student": 1,
    "schoolgirl": 1,
    "party": 1,
    "doctor": 1,
    "rider": 1,
    "chef": 1,
}  # how often each outfit is seen when none is asked for
MAY = tuple(m for m in moves.MOVES if m not in (*moves.SEATS, "fall"))  # no furniture
SKINS = ("#f3f3f0", "#ffd98a", "#f0c39a", "#d99a6c", "#a8714a")
HAIRS = ("#2b1d16", "#1b1512", "#5a3a22", "#8a8a8e")
CLOTH = ("#3b82c4", "#2f8f5b", "#6b5bd2", "#e2574c", "#f2b632", "#e59aa8", "#3f8f9b", "#f2f4f7")  # fmt: skip
DEPTH = {
    "street": 3.4,
    "room": 2.6,
    "office": 2.2,
    "cafe": 1.7,
    "studio": 3.8,
    "classroom": 1.7,
    "hospital": 1.6,
    "market": 1.5,
    "shop": 2.4,
    "train": 2.0,
    "beach": 1.5,
    "park": 1.8,
    "road": 3.0,
    "temple": 2.8,
    "curve": 2.0,
    "kitchen": 2.0,
    "gym": 1.5,
    "bank": 1.5,
    "airport": 1.8,
    "forest": 1.6,
    "ruin_yard": 1.8,
    "bus_stop": 1.8,
    "ruin": 1.6,
    "doorstep": 1.6,
}  # metres behind the middle that are free
LEAD = 0.6  # where the character stands in the depth of a place
LANE, SPACE = 0.6, 0.8  # between two rows of people, and between two in a row
REACH = 9.0  # metres to the left and right of the middle that a street of people fills
KERB = (2.7, 0.1)  # the pavement of the street begins here and is so high


def look(rnd, outfit, body=None):
    """What one of them wears, as character: is written in stickman.yaml."""
    out = {"outfit": outfit, "skin": rnd.choice(SKINS), "scarf": "none"}
    hair = rnd.choice(("short", "long", "bob", "ponytail", "bun", "spiky", "curly"))
    out["hair"] = {"kind": hair, "color": rnd.choice(HAIRS)}
    if body and body != "adult":
        out["body"] = body
        if body == "elder":
            out["hair"]["color"] = bodies.GREY
    if outfit in ("casual", "hoodie", "sport", "party"):
        top = wardrobe.OUTFITS[outfit]["top"]
        kind = top if isinstance(top, str) else top["kind"]
        out["top"] = {"kind": kind, "color": rnd.choice(CLOTH)}
    if "wear" not in wardrobe.OUTFITS[outfit] and rnd.random() < 0.25:
        out["wear"] = rnd.choice(("glasses", "cap", "headphones"))
    return out


def held(crowd, move):
    """What is asked for, or what the move brings along (a cup, a burger)."""
    return crowd["hold"] or moves.HOLD_OF.get(move, "none")


def shares(sizes, most):
    """How many bodies each group gets of most: by its size, never more than it has people."""
    total, least = sum(sizes), 3 if len(sizes) < 5 else 2
    return [min(n, max(1, min(least, n), round(most * n / total))) for n in sizes]


def ground(place, y):
    return KERB[1] if place == "street" and y > KERB[0] else 0.0


def rows_of(count, wide):
    return [min(wide, count - k) for k in range(0, count, wide)]


def spots(crowd, place, seconds, two, rnd):
    """[(x, y, yaw, metres walked a second)] from the middle of the shot."""
    kind, count = crowd["as"], crowd["count"]
    out = []
    if kind == "grid":  # from the front on, so that a share of them is easy to see
        for r, n in enumerate(rows_of(count, crowd["columns"])):
            for i in range(n):
                x = (i - (crowd["columns"] - 1) / 2) * 0.95
                out.append((x, LEAD + 1.7 + r * 1.05, -math.pi / 2, 0.0))
        return out
    if kind == "queue":  # the character is one of them
        first = 1.6 if two else SPACE
        for i in range(count):
            side = 1 if i % 2 else -1
            x = side * (first + (i // 2) * SPACE)
            out.append((x + rnd.uniform(-0.06, 0.06), LEAD + rnd.uniform(-0.05, 0.05), 0.0, 0.0))  # fmt: skip
        return out
    if kind == "around":  # open to the camera
        for x, y in ring_of(place, two)[:count]:
            x, y = x + rnd.uniform(-0.08, 0.08), y + rnd.uniform(-0.06, 0.06)
            out.append((x, y, math.atan2(LEAD - y, -x), 0.0))
        return out
    fast = max(moves.SPEED.get(m, 0.0) for m in crowd["do"])
    lanes = lanes_of(crowd, place)
    long = 2 * REACH + fast * seconds
    for k, y in enumerate(lanes):
        way = 1 if k % 2 else -1
        n = count // len(lanes) + (k < count % len(lanes))
        for i in range(n):
            x = -REACH - fast * seconds + (i + 0.5) * long / n
            x = way * (x + rnd.uniform(-0.12, 0.12))
            out.append((x, y + rnd.uniform(-0.08, 0.08), 0.0 if way > 0 else math.pi, way * fast))  # fmt: skip
    return out


def ring_of(place, two):
    """The places around the character, the nearest first: at the sides and behind, not in front."""
    out, clear = [], 2.0 if two else 1.15
    for k in range(int((DEPTH[place] - LEAD) / LANE) + 1):
        for i in range(-6, 7):
            x, y = (i + 0.5 * (k % 2)) * SPACE, k * LANE
            if math.hypot(x, y * 1.2) >= clear:
                out.append((x, LEAD + y))
    return sorted(
        out, key=lambda p: (round(math.hypot(p[0], 1.6 * (p[1] - LEAD)), 3), p)
    )


def lanes_of(crowd, place):
    """The rows people walk in: behind the character, and in front too when the camera is high."""
    back = [LEAD + 0.85 + k * LANE for k in range(9)]
    front = [LEAD - 1.75 - k * LANE for k in range(3)] if crowd["high"] else []
    return [y for y in back if y <= DEPTH[place]] + front


def room_for(crowd, place, seconds, two):
    """How many can be in it without walking into each other."""
    if crowd["as"] == "queue":
        return 24
    if crowd["as"] == "around":
        return len(ring_of(place, two))
    if crowd["as"] == "grid":
        return min(MOST, 40 * crowd["columns"])  # as deep as the studio is lit
    fast = max(moves.SPEED.get(m, 0.0) for m in crowd["do"])
    one = int((2 * REACH + fast * seconds) / SPACE)
    return min(MOST, one * len(lanes_of(crowd, place)))


def made(crowd, place, seconds, two):
    """{bodies: [{look, do, phase, paint}], people: [[body, x, y, z, yaw, size, speed]]} for Blender.
    paint: [second, colour] when a body turns into one colour; look is as written in the yaml."""
    rnd = random.Random(crowd["seed"])
    where = spots(crowd, place, seconds, two, rnd)
    groups = crowd["groups"]
    rest = crowd["count"] - sum(g["count"] for g in groups)
    sizes = [g["count"] for g in groups] + ([rest] if rest else [])
    first = min((g["at"] for g in groups), default=0)
    bodies, own = [], []
    for g, n in enumerate(shares(sizes, BODIES)):
        mine = groups[g] if g < len(groups) else None
        paint = None
        if mine:
            paint = [mine["at"], mine["color"]]
        elif crowd["rest"]:
            paint = [first, crowd["rest"]]
        ids = []
        for _ in range(n):
            phase = round(rnd.uniform(0.6, 3.6), 3)
            act, move = (
                {"mood": crowd["mood"], "fx": "none"},
                crowd["do"][len(bodies) % len(crowd["do"])],
            )
            do = [{**act, "at": 0, "move": move, "hold": held(crowd, move)}]
            if mine and mine["do"]:
                at = round(
                    phase
                    + mine["at"]
                    + rnd.uniform(0, max(0, min(0.25, seconds - mine["at"] - 0.3))),
                    3,
                )
                do.append(
                    {
                        **act,
                        "at": at,
                        "move": mine["do"],
                        "mood": mine["mood"],
                        "hold": held(crowd, mine["do"]),
                    }
                )
            ids.append(len(bodies))
            bodies.append({"look": look(rnd, rnd.choice(crowd["outfit"]), rnd.choice(crowd["body"]) if crowd.get("body") else None), "do": do, "phase": phase, "paint": paint})  # fmt: skip
        own.append(ids)
    order = list(range(len(where)))
    if crowd["as"] != "grid":
        rnd.shuffle(order)
    people, at = [], 0
    for ids, n in zip(own, sizes):
        last = None
        for k in order[at : at + n]:
            free = [i for i in ids if i != last] or ids
            last = rnd.choice(free)
            x, y, yaw, speed = where[k]
            row = (x, y, ground(place, y), yaw, rnd.uniform(0.92, 1.06), speed)
            people.append([last, *(round(v, 3) for v in row)])
        at += n
    return {"bodies": bodies, "people": people}


def seen_from(points, size, up=0.5):
    """(where the camera stands, what it looks at) to have every point (x, y, z) in a picture of
    size w x h, up radians above them, with a lens of 35 on a sensor of 36."""
    w, h = size
    wide, tall = (18 / 35 * min(1, w / h), 18 / 35 * min(1, h / w))
    low = [min(p[k] for p in points) for k in range(3)]
    top = [max(p[k] for p in points) for k in range(3)]
    to = [(a + b) / 2 for a, b in zip(low, top)]
    ahead = (0.0, math.cos(up), -math.sin(up))
    above = (0.0, math.sin(up), math.cos(up))
    far = 0.0
    for p in points:
        d = [a - b for a, b in zip(p, to)]
        deep = sum(a * b for a, b in zip(d, ahead))
        high = sum(a * b for a, b in zip(d, above))
        far = max(
            far, abs(d[0]) / (wide * 0.92) - deep, abs(high) / (tall * 0.8) - deep
        )
    return [a - b * far for a, b in zip(to, ahead)], to
