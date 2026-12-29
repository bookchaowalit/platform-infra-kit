"""The map of prod ai stickman: a country in its provinces, or the world in its countries, as a
model the character stands on. Plain numbers, no Blender (prod_stickman_test.py checks this).

The borders are in prod_stickman_borders.json, made by prod_stickman_borders.py."""

import functools
import json
import math
import pathlib
import random

import prod_stickman_crowd as people
import prod_stickman_moves as moves

FILE = pathlib.Path(__file__).with_name("prod_stickman_borders.json")
OF = ("thailand", "world")
STAND = {
    "thailand": "TH-10",
    "world": "TH",
}  # where the character stands when nothing is said
SIZE = {
    "thailand": 30.0,
    "world": 44.0,
}  # metres from north to south, or from west to east
THICK = 0.25  # how high the land is over the sea; its top is the ground: 0
UP = 6.0  # the highest that an area can rise
SMALL = 0.36  # the size of the people in an area
MOST = 60  # people in one area


@functools.cache
def borders():
    """{map: {code: {"names": [...], "parts": [[ring, hole, ...], ...]}}}, in degrees."""
    return json.loads(FILE.read_text(encoding="utf-8"))


def plain(name):
    return "".join(c for c in str(name).casefold() if c.isalnum() or ord(c) > 0x300)


def find(of, name):
    """The code of an area from its code or one of its names; None: there is no such area."""
    want = plain(name)
    for code, a in borders()[of].items():
        if want and want in (plain(code), *map(plain, a["names"])):
            return code
    return None


def flat(of, lon, lat):
    """Degrees to a flat map: true shapes for a country, true areas for the world (Equal Earth)."""
    if of != "world":
        return lon * math.cos(math.radians(13)), lat
    a, b = math.radians(lat), math.radians(lon - 11)
    t = math.asin(math.sqrt(3) / 2 * math.sin(a))
    k = (1.340264, -0.081106, 0.000893, 0.003796)
    down = 9 * k[3] * t**8 + 7 * k[2] * t**6 + 3 * k[1] * t**2 + k[0]
    return 2 * math.sqrt(3) * b * math.cos(t) / (3 * down), k[3] * t**9 + k[2] * t**7 + k[1] * t**3 + k[0] * t  # fmt: skip


def whole(of, ring):
    """A ring of the world on one side of the cut in the Bering Strait."""
    if of == "world" and sum(p[0] for p in ring) / len(ring) < -169:
        return [(lon + 360, lat) for lon, lat in ring]
    return ring


def area_of(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def middle(ring):
    a = area_of(ring)
    if abs(a) < 1e-12:
        return [sum(p[k] for p in ring) / len(ring) for k in (0, 1)]
    rows = [
        (p, q, p[0] * q[1] - q[0] * p[1]) for p, q in zip(ring, ring[1:] + ring[:1])
    ]
    return [sum((p[k] + q[k]) * c for p, q, c in rows) / (6 * a) for k in (0, 1)]


def inside(p, ring):
    x, y, odd = *p, False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            odd = not odd
    return odd


def heart(ring):
    """A point well inside: the middle, or for a bent shape the point farthest from its border."""
    m = middle(ring)
    lows, tops = ([f(p[k] for p in ring) for k in (0, 1)] for f in (min, max))
    grid = [[lows[k] + (tops[k] - lows[k]) * n / 14 for k, n in enumerate((i, j))] for i in range(1, 14) for j in range(1, 14)]  # fmt: skip

    def room(p):
        return min(math.dist(p, q) for q in ring) if inside(p, ring) else -1.0

    best = max(grid, key=room)
    return m if room(m) > 0.6 * room(best) or room(best) < 0 else best


@functools.cache
def laid(of):
    """{code: {"parts", "heart"}} in metres, the middle of the map at 0, 0."""
    out = {c: [[[flat(of, *p) for p in whole(of, r)] for r in part] for part in a["parts"]] for c, a in borders()[of].items()}  # fmt: skip
    every = [p for parts in out.values() for part in parts for p in part[0]]
    low, top = ([f(p[k] for p in every) for k in (0, 1)] for f in (min, max))
    scale = SIZE[of] / (top[0] - low[0] if of == "world" else top[1] - low[1])
    mid = [(a + b) / 2 for a, b in zip(low, top)]
    done = {}
    for c, parts in out.items():
        parts = [[[[(p[k] - mid[k]) * scale for k in (0, 1)] for p in r] for r in part] for part in parts]  # fmt: skip
        big = max((part[0] for part in parts), key=lambda r: abs(area_of(r)))
        done[c] = {"parts": parts, "heart": heart(big)}
    return done


def made(of, spec):
    """What Blender builds: {areas: [{code, parts, heart, paint, up}], labels, crowd}, moved so that
    the character (0, LEAD) stands in its area. spec: as read by prod_stickman.py."""
    lay = laid(of)
    home = lay[spec["stand"]]["heart"]
    go = (-home[0], people.LEAD - home[1])

    def moved(p):
        return [round(p[0] + go[0], 4), round(p[1] + go[1], 4)]

    told = {a["code"]: a for a in spec["areas"]}
    first = min((a["at"] for a in spec["areas"]), default=0)
    out = {"areas": [], "labels": [], "crowd": None}
    for code, a in lay.items():
        t = told.get(code)
        paint = [t["at"], t["color"]] if t and t["color"] else None
        if not t and spec["rest"]:
            paint = [first, spec["rest"]]
        up = [t["at"], t["up"]] if t and t["up"] else None
        if up and t["people"]:  # who stands there does not wait for the land to rise
            up[0] = -1
        at = moved(a["heart"])
        out["areas"].append({"code": code, "parts": [[[moved(p) for p in r] for r in part] for part in a["parts"]],
                             "heart": at, "paint": paint, "up": up})  # fmt: skip
        if t and t["label"]:
            here = code == spec["stand"]  # over the head of the character
            out["labels"].append({"text": t["label"], "at": t["at"], "x": at[0], "y": at[1] + 0.5 * here,
                                  "z": t["up"], "pole": 2.1 if here else 0.9, "color": t["color"] or [40, 44, 54]})  # fmt: skip
    out["crowd"] = crowd(spec, {a["code"]: a for a in out["areas"]})
    return out


def on_land(lay, p):
    return any(inside(p, part[0]) for a in lay.values() for part in a["parts"])


def spots(area, stands, count):
    """Where people stand in an area, from its heart outwards like the seeds of a sunflower and not
    over its border: fewer than count when it is too small for them."""
    ring = max((part[0] for part in area["parts"]), key=lambda r: abs(area_of(r)))
    (x, y), out = area["heart"], []
    for k in range(3 if stands else 0, 600):  # room for the character
        far, turn = 0.38 * math.sqrt(k), k * 2.39996
        p = (x + far * math.cos(turn), y + far * math.sin(turn))
        if len(out) < count and inside(p, ring):
            out.append(p)
    return out


def crowd(spec, areas):
    """The people of the areas that have some, as prod_stickman_crowd.py describes a crowd."""
    rows = [a for a in spec["areas"] if a["people"]]
    if not rows:
        return None
    rnd = random.Random(spec["seed"])
    bodies, out = [], []
    names = [k for k, n in people.USUAL.items() for _ in range(n)]
    for a in rows:
        ids = range(
            len(bodies), len(bodies) + min(a["people"], max(2, 16 // len(rows)))
        )
        for _ in ids:
            do = {"at": 0, "move": a["do"], "mood": a["mood"], "fx": "none", "hold": moves.HOLD_OF.get(a["do"], "none")}  # fmt: skip
            bodies.append({"look": people.look(rnd, rnd.choice(names)), "do": [do], "phase": round(rnd.uniform(0.6, 3.6), 3), "paint": None})  # fmt: skip
        for x, y in spots(areas[a["code"]], a["code"] == spec["stand"], a["people"]):
            out.append([rnd.choice(ids), round(x, 3), round(y, 3), a["up"], round(-math.pi / 2 + rnd.uniform(-0.5, 0.5), 3), SMALL, 0.0])  # fmt: skip
    return {"bodies": bodies, "people": out, "as": "map"}


def seen(of, made, show):
    """Points that a picture from above has in it: the whole map, or the areas of show."""
    rows = [a for a in made["areas"] if a["code"] in show] or made["areas"]
    # the largest piece of an area that was asked for: no islands on the other side of the earth
    out = [p for a in rows for part in (a["parts"] if not show else [max(a["parts"], key=lambda q: abs(area_of(q[0])))]) for p in part[0]]  # fmt: skip
    if of == "world" and not show:  # the empty south is left out
        low = min(y for _x, y in out)
        out = [p for p in out if p[1] > low + 0.06 * SIZE[of]]
    tops = {tuple(a["heart"]): a["up"][1] for a in rows if a["up"]}
    return [(x, y, z) for x, y in out for z in (0.0, 1.0)] + [(x, y, up + 1.5) for (x, y), up in tops.items()]  # fmt: skip
