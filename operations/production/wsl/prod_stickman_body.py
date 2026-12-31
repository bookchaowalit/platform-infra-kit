"""How big the characters of prod ai stickman are, and what two of them do together: plain numbers, no
Blender (prod_stickman_blend.py puts them on the bodies, prod_stickman_test.py checks this).

A touch is {do, at, seconds, by}: the two come close until at, stay for seconds and go back. x runs
along the street, y away from the camera; who is on the left has side 1 and looks along x."""

import math

import prod_stickman_moves as moves

SIZES = {  # along and across, up, how big the head looks: it stays a ball
    "adult": (1.0, 1.0, 1.0),
    "child": (0.64, 0.64, 0.84),
    "teen": (0.84, 0.84, 0.93),
    "elder": (0.94, 0.94, 0.96),
    "big": (1.26, 1.0, 1.05),
    "tall": (1.04, 1.14, 1.05),
}
GREY = "#c4c4ca"  # the hair of an elder who has none asked for
SMALL = ("child", "teen")  # they do not drive

TOUCHES = {
    "hug": 1.6,
    "shake": 1.4,
    "highfive": 0.25,
    "push": 0.9,
}  # how long each stays
IN, OUT = 0.4, 0.45  # coming close, going back
STILL = ("stand", "wave", "cheer", "point", "think", "talk", "listen", "laugh", "shock", "cry", "dance",
         "wai", "clap", "shrug", "salute", "hips", "show", "agree", "refuse")  # fmt: skip
APART = {"hug": 0.56, "shake": 0.96, "highfive": 0.98, "push": 0.88}


def size_of(look):
    return SIZES[look.get("body", "adult")]


def grown(sizes, grows, t):
    """(the size of a body that changes, how much of an elder it is). sizes: of its kind of body; grows:
    [[second, how long, from, to]]."""
    a, b, k = grows[0][2], grows[0][2], 0.0
    for at, long, before, after in grows:
        if t >= at:
            a, b, k = before, after, moves.ease((t - at) / long)
    size = tuple(x + (y - x) * k for x, y in zip(sizes[a], sizes[b]))
    return size, (a == "elder") * (1 - k) + (b == "elder") * k


def largest(sizes, grows):
    """The tallest that it is on the way."""
    return max((sizes[x] for row in grows for x in row[2:]), key=lambda s: s[1])


def bent(p, body, old=1.0):
    """An elder stands and walks with a round back."""
    if body != "elder" or not old:
        return p
    k = (1 - p["side"]) * old
    return {**p, "lean": p["lean"] + 0.2 * k, "nod": p["nod"] - 0.14 * k, "hip": p["hip"] - 0.02 * k}  # fmt: skip


def sized(base, size, p):
    """(where the root of the body stands, its scale) so that the feet stay where they are. seat: a
    smaller body in a seat keeps its hip, not its feet, in place."""
    x, y = base
    wide, high, _head = size
    up = p["hip"] * (1 - high) if p.get("seated") else 0.0
    return (x * (1 - wide), y * (1 - wide), up), (wide, wide, high)


# ---------- what two do together ----------


def near(row, t):
    """0 apart, 1 together."""
    return moves.ease((t - row["at"] + IN) / IN) * (
        1 - moves.ease((t - row["at"] - row["seconds"]) / OUT)
    )


def now(rows, t):
    return next(
        (r for r in rows if r["at"] - IN < t < r["at"] + r["seconds"] + OUT), None
    )


def pushed(row, t):
    """How far who is pushed has slid (0 to 1), and how hard it was hit just now."""
    since = t - row["at"]
    if since <= 0:
        return 0.0, 0.0
    gone = 1 - moves.ease((since - row["seconds"]) / OUT)
    return moves.ease(since / 0.3) * gone, moves.bump(since / 0.6)


def step(p, row, t):
    """The feet leave the ground in turn while the body goes to the other one or back."""
    for begin, long in ((row["at"] - IN, IN), (row["at"] + row["seconds"], OUT)):
        k = (t - begin) / long
        if 0 < k < 1:
            p["feet"] = [[a, b, c + 0.09 * moves.bump(2 * k - i)] for i, (a, b, c) in enumerate(p["feet"])]  # fmt: skip
    return p


def posed(p, row, t, side, spot, sizes, by, far=APART):
    """(the body p of who is on side, metres to go along x and y, how sure the hands are) in a touch.
    spot: metres from the middle of the two; sizes: heights of this one and of the other."""
    k, do = near(row, t), row["do"]
    p = step({**p}, row, t)
    # arms too far apart in height: the tall one bends, and they stand closer
    apart = abs(sizes[0] - sizes[1]) if do in ("shake", "highfive") else 0.0
    more = max(0.0, apart - 0.3)
    p["lean"] += 1.25 * more * k * (sizes[0] > sizes[1])
    near_by = 1 - 1.25 * more
    go = (-side * far[do] * sizes[0] / 2 * near_by - spot) * k
    hands, across = k, 0.0
    if do == "hug":
        across = -0.2 * side * k
        p["lean"] += (0.1 + 0.4 * max(0.0, sizes[0] - sizes[1])) * k
        p["nod"] += 0.12 * k
        for n in ("lid", "shut"):
            p[n] = max(p[n], 0.95 * moves.ease((k - 0.6) / 0.4))
        p["lean"] += 0.02 * math.sin(t * 4) * k
    elif do == "push" and by:
        hands = moves.ease((t - row["at"] + 0.2) / 0.2) * (1 - moves.ease((t - row["at"] - 0.35) / 0.3))  # fmt: skip
        p["lean"] += 0.16 * hands
    elif do == "push":
        slid, hit = pushed(row, t)
        go -= side * 0.42 * slid
        p["lean"] -= 0.34 * hit
        p["nod"] -= 0.2 * hit
        p["feet"] = [[a + 0.1 * hit, b, c] for a, b, c in p["feet"]]
        p["hands"] = moves.mix(p["hands"], [[0.3, 0.42, 1.3], [0.26, -0.42, 1.36]], hit)  # fmt: skip
        hands = 0.0
    elif do == "highfive":
        p["lean"] += 0.05 * k
    return p, (go, across), hands


def hold_of(row, t, side, me, other, sizes):
    """Where the hands of who stands at me belong, in metres of the world: [left, right], None for a
    hand that is free. The right one is on the camera's side."""
    share = sizes[0] / sum(sizes)  # a short arm reaches less far
    middle, y = me[0] + (other[0] - me[0]) * share, (me[1] + other[1]) / 2
    mean = sum(sizes) / 2
    if row["do"] == "hug":  # on the back of the other one
        x, high = other[0] + 0.06 * side, sizes[1]
        return [(x, other[1] + 0.09, 1.14 * high), (x, other[1] - 0.11, 1.0 * high)]
    if row["do"] == "shake":
        pump = 0.05 * math.sin((t - row["at"]) * 13) * near(row, t)
        return [
            None,
            (
                middle - 0.035 * side,
                y - 0.1,
                1.02 * mean + pump,
            ),
        ]
    if row["do"] == "highfive":
        return [None, (middle - 0.05 * side, y - 0.2, 1.52 * min(sizes))]
    x, high = other[0] - 0.14 * side, sizes[1]  # a push on the chest
    return [(x, y + 0.08, 1.16 * high), (x, y - 0.1, 1.14 * high)]


def cues(rows):
    """[(second, sound, dB)]"""
    out = []
    for r in rows:
        out += {"hug": [(r["at"] - 0.1, "whoosh", -18)], "shake": [], "highfive": [(r["at"], "clap", -2)],
                "push": [(r["at"] - 0.15, "whoosh", -8), (r["at"], "thud", -5)]}[r["do"]]  # fmt: skip
    return out
