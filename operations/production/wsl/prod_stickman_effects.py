"""Fire, smoke, water, blasts, confetti and things that break, for prod ai stickman: where every piece is at
every moment, plain numbers without Blender (prod_stickman_effects_blend.py draws them, prod_stickman_test.py
checks this).

pieces(row) is a list of {shape, tint, move}: move(t) is ([x, y, z], [wide, deep, tall], [turns]) t seconds
after the effect began, in metres from where it is, or None while the piece is not there."""

import math
import random
from itertools import pairwise

KINDS = {  # goes on until the end of the shot, how far aside it is seen, usual spot {x, up, back}, colours
    "fire": (True, 0.35, {"x": 0.95}, ("#f2571d", "#ff9d1e", "#ffe27a")),
    "smoke": (True, 0.45, {"x": 0.95}, ("#989ba1", "#a3a6ac", "#8c8f95")),
    "steam": (True, 0.2, {"x": 0.95, "up": 0.95}, ("#f4f6f8", "#e6ecf1", "#ffffff")),
    "fountain": (True, 0.5, {"x": 1.0}, ("#57b4e8", "#8fd2f5", "#c9ecfb")),
    "splash": (False, 0.6, {"x": 0.0}, ("#57b4e8", "#8fd2f5", "#c9ecfb")),
    "explosion": (False, 0.8, {"x": 1.1, "up": 0.5}, ("#f2571d", "#ffb52e", "#fff0a8")),
    "sparks": (False, 0.4, {"x": 0.8, "up": 1.0}, ("#ffd23a", "#fff3b0", "#ff9d1e")),
    "dust": (False, 0.6, {"x": 0.0}, ("#cbb89a", "#ddcdb4", "#b9a587")),
    "confetti": (True, 0.0, {"x": 0.0}, ("#e2453c", "#2f7de1", "#ffcf33")),
    "magic": (True, 0.5, {"x": 0.0}, ("#ffe45c", "#ff9bd2", "#9be7ff")),
    "fireworks": (True, 0.0, {"x": 0.0, "up": 2.65, "back": 2.2}, ("#ffcf33", "#ff5d7a", "#6bd5ff")),
    "break": (False, 0.35, {"x": 0.9, "up": 0.0}, ("#3f7fae", "#5d9cc9", "#e8f1f7")),
}  # fmt: skip
THINGS = {  # and its colours
    "vase": ("#3f7fae", "#5d9cc9"), "glass": ("#bfe3f2", "#d9f0f8"), "plate": ("#f4f1ea", "#e4dfd3"),
    "egg": ("#f6e3c8", "#fff4e0"), "heart": ("#e2453c", "#c8322b"),
}  # fmt: skip
GRAVITY = 9.8
STEP = 0.9  # seconds between two of the fireworks


def arc(p, v, t, floor=0.02, bounce=0.3):
    """Where something thrown from p with speed v is: it falls, bounces once and lies there."""
    x, y, z = p
    down = (v[2] + math.sqrt(max(0.0, v[2] ** 2 + 2 * GRAVITY * (z - floor)))) / GRAVITY
    if t < down:
        return [x + v[0] * t, y + v[1] * t, z + v[2] * t - GRAVITY * t * t / 2], t
    hop = 2 * bounce * abs(v[2] - GRAVITY * down) / GRAVITY
    u = min(t - down, hop)
    go = down + 0.5 * u
    up = bounce * abs(v[2] - GRAVITY * down) * u - GRAVITY * u * u / 2
    return [x + v[0] * go, y + v[1] * go, floor + max(0.0, up)], down + u


def swell(k, up=0.25, away=0.35):
    """0 to 1 and back to 0 as k goes from 0 to 1, long at 1."""
    return max(0.0, min(1.0, k / up, (1 - k) / away))


def looped(born, life, draw):
    """A piece that is born again and again. draw(share of its life, which life it is)."""

    def move(t):
        if t < born:
            return None
        n, since = divmod(t - born, life)
        return draw(since / life, int(n))

    return move


def once(born, life, draw):
    return lambda t: draw((t - born) / life, 0) if born <= t < born + life else None


def turned(rnd):
    return [rnd.uniform(0, 6.28) for _ in range(3)]


def fire(rnd):
    out = []
    for i in range(20):
        tint = 0 if i < 9 else 1 if i < 16 else 2
        wide, tall = (0.17, 0.62) if tint == 0 else (0.13, 0.46) if tint == 1 else (0.085, 0.28)  # fmt: skip
        x, y = rnd.uniform(-0.2, 0.2) * (1 - 0.3 * tint), 0.1 * (1 - tint) + rnd.uniform(-0.03, 0.03)  # fmt: skip
        a, life = rnd.uniform(0, 6.28), rnd.uniform(0.5, 0.75)

        def draw(k, n, x=x, y=y, a=a, wide=wide, tall=tall):
            s = swell(k, 0.35, 0.6)
            lean = 0.05 * math.sin(a + 9 * k + n) * k
            return [x * (1 - 0.6 * k) + lean, y, 0.04 + 0.42 * k * tall / 0.6 + tall * s / 2], [wide * s * (1 - 0.35 * k), wide * s * 0.8, tall * (0.45 + 0.55 * s) * s], [0, 0.16 * math.sin(a + 7 * k), 0]  # fmt: skip

        out.append({"shape": "flame", "tint": tint, "move": looped(-rnd.uniform(0, 0.7), life, draw)})  # fmt: skip
    return out


def puffs(rnd, count, rise, wide, small, big, life):
    out = []
    for i in range(count):
        a, far, size = rnd.uniform(0, 6.28), rnd.uniform(0, wide), rnd.uniform(0.75, 1.15)  # fmt: skip

        def draw(k, n, a=a, far=far, size=size):
            r = size * (small + (big - small) * k**0.7) * swell(k, 0.12, 0.45)
            x = far * math.cos(a + n) + 0.16 * rise * k * math.sin(a + 3.2 * k)
            return [x, 0.6 * far * math.sin(a + n), rise * k + small], [r, r, r * 0.92], [0, 0, 0]  # fmt: skip

        out.append({"shape": "puff", "tint": i % 3, "move": looped(life * (i / count - 1), life, draw)})  # fmt: skip
    return out


def drops(rnd, count, speed, spread, size, again=None):
    """Thrown up and out; again: seconds after which a drop is thrown once more."""
    out = []
    for i in range(count):
        a, v = rnd.uniform(0, 6.28), speed * rnd.uniform(0.7, 1.1)
        side, r = spread * rnd.uniform(0.35, 1.0), size * rnd.uniform(0.6, 1.2)
        way = (side * math.cos(a), 0.5 * side * math.sin(a), v)
        life = 2 * v / GRAVITY

        def draw(k, _n, way=way, r=r, life=life):
            t = k * life
            z = way[2] * t - GRAVITY * t * t / 2
            up = way[2] - GRAVITY * t
            lean = math.atan2(way[0], up) if abs(up) + abs(way[0]) > 1e-6 else 0.0
            s = r * min(1.0, 6 * k + 0.2)
            return [way[0] * t, way[1] * t, z + 0.03], [s, s, s * (1 + 0.16 * math.hypot(up, side_of(way)))], [0, lean, 0]  # fmt: skip

        if again:
            out.append({"shape": "drop", "tint": i % 3, "move": looped(-life * i / count, life, draw)})  # fmt: skip
        else:
            out.append({"shape": "drop", "tint": i % 3, "move": once(rnd.uniform(0, 0.06), life, draw)})  # fmt: skip
    return out


def side_of(way):
    return math.hypot(way[0], way[1])


def pool(grown, last):
    def move(t):
        r = grown * (1 - math.exp(-5 * t)) if last is None else grown * min(1.0, 4 * t) * max(0.0, 1 - t / last)  # fmt: skip
        return [0, 0, 0.012], [max(r, 1e-3), max(0.45 * r, 1e-3), 0.012], [0, 0, 0]

    return {"shape": "disc", "tint": 0, "move": move}


def explosion(rnd):
    out = []
    for tint, big, life in ((0, 0.68, 0.46), (1, 0.48, 0.4), (2, 0.28, 0.32)):

        def draw(k, _n, big=big, tint=tint):
            r = big * (1 - (1 - min(1.0, k / 0.35)) ** 3) * (1 - max(0.0, (k - 0.45) / 0.55) ** 2)  # fmt: skip
            return [0, -0.05 * tint, 0.1 * k], [r, r, r], [0, 0.4 * k + 0.2 * tint, 0]

        out.append({"shape": "burst", "tint": tint, "move": once(0, life, draw)})
    for i in range(18):
        a, far, size = i * 6.28 / 18 + rnd.uniform(-0.2, 0.2), rnd.uniform(0.3, 0.7), rnd.uniform(0.2, 0.34)  # fmt: skip

        def draw(k, _n, a=a, far=far, size=size):
            go = far * (1 - (1 - k) ** 3)
            r = size * min(1.0, 0.4 + 2 * k) * swell(k, 0.05, 0.6)
            return [go * math.cos(a), 0.4 + 0.15 * math.sin(3 * a), go * math.sin(a) * 0.8 + 0.35 * k], [r, r, r], [0, 0, 0]  # fmt: skip

        out.append({"shape": "puff", "tint": "smoke" if i % 6 else 1, "move": once(0.2, rnd.uniform(1.0, 1.5), draw)})  # fmt: skip
    return out + sparks(rnd, 12, 3.4)


def sparks(rnd, count=26, speed=2.6):
    out = []
    for i in range(count):
        a, v = rnd.uniform(0, 6.28), speed * rnd.uniform(0.5, 1.0)
        way = (v * math.cos(a), 0.3 * v * math.sin(2 * a), v * math.sin(a) + 0.8)
        life = rnd.uniform(0.35, 0.65)

        def draw(k, _n, way=way, life=life):
            t = k * life
            up = way[2] - GRAVITY * 0.55 * t
            s = 1 - k
            return [way[0] * t, way[1] * t, way[2] * t - GRAVITY * 0.55 * t * t / 2], [0.012 * s, 0.012 * s, 0.075 * s], [0, math.atan2(way[0], up), 0]  # fmt: skip

        out.append({"shape": "drop", "tint": i % 3, "move": once(rnd.uniform(0, 0.12), life, draw)})  # fmt: skip
    return out


def dust(rnd):
    out = []
    for i in range(16):
        a, far, size = i * 6.28 / 16, rnd.uniform(0.45, 0.8), rnd.uniform(0.09, 0.16)

        def draw(k, _n, a=a, far=far, size=size):
            go = 0.12 + far * (1 - (1 - k) ** 2.5)
            r = size * swell(k, 0.12, 0.65)
            return [go * math.cos(a), 0.45 * go * math.sin(a), 0.05 + 0.2 * k], [r, r, r * 0.85], [0, 0, 0]  # fmt: skip

        out.append({"shape": "puff", "tint": i % 3, "move": once(0, rnd.uniform(0.6, 0.95), draw)})  # fmt: skip
    return out


def confetti(rnd):
    out = []
    for i in range(130):
        x, y, a = rnd.uniform(-1.5, 1.5), rnd.uniform(-0.7, 1.0), rnd.uniform(0, 6.28)
        life, spin = rnd.uniform(2.2, 3.4), rnd.uniform(5, 11)

        def draw(k, n, x=x, y=y, a=a, spin=spin):
            s = min(1.0, (1 - k) * 12)
            return [x + 0.14 * math.sin(a + 7 * k), y, 3.0 * (1 - k) + 0.01], [0.06 * s, 0.042 * s, 0.004], [a + spin * k, a + 0.8 * spin * k + n, a]  # fmt: skip

        out.append({"shape": "paper", "tint": i % 5, "move": looped(rnd.uniform(0, 1.6), life, draw)})  # fmt: skip
    return out


def magic(rnd):
    out = []
    for i in range(26):
        a, size, life = i * 2.4, rnd.uniform(0.035, 0.075), rnd.uniform(1.3, 1.9)
        far = rnd.uniform(0.42, 0.6)

        def draw(k, n, a=a, size=size, far=far):
            s = size * swell(k, 0.2, 0.4) * (0.75 + 0.25 * math.sin(20 * k + a))
            turn = a + n + 4.2 * k
            return [far * math.cos(turn), 0.6 * far * math.sin(turn), 0.1 + 1.9 * k], [s, s, s], [0, 0.8 * math.sin(a + 5 * k), 0]  # fmt: skip

        out.append({"shape": "star", "tint": i % 3, "move": looped(life * (i / 26 - 0.15), life, draw)})  # fmt: skip
    return out


def fireworks(rnd):
    """One goes up and opens every STEP seconds, each at a place of its own."""
    out, count = [], 26
    for which in range(3):
        long = 3 * STEP
        spots = [(rnd.uniform(-0.75, 0.75), rnd.uniform(-0.3, 0.45)) for _ in range(7)]

        def rocket(k, n, spots=spots):
            x, z = spots[n % 7]
            if k > 0.2:
                return None
            u = k / 0.2
            return [x, 0, z - 1.6 * (1 - u)], [0.02, 0.02, 0.14 * (1 - u * 0.5)], [0, 0, 0]  # fmt: skip

        out.append({"shape": "drop", "tint": 0, "move": looped(which * STEP, long, rocket)})  # fmt: skip
        for i in range(count):
            a, v = i * 6.28 / count, (1.0, 0.62)[i % 2] * rnd.uniform(0.9, 1.05)

            def draw(k, n, a=a, v=v, spots=spots):
                if k < 0.2:
                    return None
                u = (k - 0.2) / 0.62
                if u >= 1:
                    return None
                x, z = spots[n % 7]
                go, s = 0.8 * v * (1 - (1 - u) ** 3), 1 - u**2
                return [x + go * math.cos(a), 0, z + go * math.sin(a) - 0.28 * u * u], [0.02 * s, 0.02 * s, (0.05 + 0.09 * (1 - u)) * s], [0, math.pi / 2 - a, 0]  # fmt: skip

            out.append({"shape": "drop", "tint": (which + i % 2) % 3, "move": looped(which * STEP, long, draw)})  # fmt: skip
    return out


# ---------- things that break ----------

ROUND = {  # (how far from the middle, how high) from the bottom to the top
    "vase": [(0.0, 0.0), (0.09, 0.0), (0.16, 0.12), (0.17, 0.22), (0.1, 0.36), (0.07, 0.43), (0.11, 0.5)],
    "glass": [(0.0, 0.0), (0.075, 0.0), (0.085, 0.1), (0.095, 0.2), (0.1, 0.28)],
    "plate": [(0.0, 0.0), (0.09, 0.0), (0.18, 0.05), (0.23, 0.12)],
    "egg": [(0.0, 0.0), (0.075, 0.03), (0.11, 0.1), (0.1, 0.18), (0.06, 0.25), (0.0, 0.28)],
}  # fmt: skip
AROUND = 9  # pieces around


def heart(n=26):
    """The edge of a heart, standing, as [(x, z)]."""
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x = 16 * math.sin(a) ** 3
        z = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)  # fmt: skip
        out.append((x * 0.0165, z * 0.0165 + 0.3))
    return out


def shards(thing):
    """[[corner, corner, corner, ..]] of a thing that is whole: every piece, its corners in metres."""
    out = []
    if thing == "heart":
        edge, middle = heart(), (0.0, 0.31)
        zigzag = [(0.0, 0.44), (0.05, 0.36), (-0.045, 0.27), (0.03, 0.18), (0.0, 0.02)]
        for side in (1, -1):  # two halves along a crack, each in a few pieces
            rim = [p for p in edge if side * p[0] > 1e-6]
            rim.sort(key=lambda p: math.atan2(p[1] - middle[1], side * p[0]))
            crack = zigzag[::-1]
            parts = 4
            for k in range(parts):
                a, b = (
                    len(rim) * k // parts,
                    min(len(rim) - 1, len(rim) * (k + 1) // parts),
                )
                line = rim[a : b + 1]
                if not k:
                    line = [zigzag[-1], *line]
                if k == parts - 1:
                    line = [*line, zigzag[0]]
                inner = [crack[min(len(crack) - 1, round((len(crack) - 1) * j / parts))] for j in (k + 1, k)]  # fmt: skip
                corners = [(x, 0.0, z) for x, z in [*line, *inner]]
                seen = []
                for c in corners:
                    if c not in seen:
                        seen.append(c)
                out.append(seen)
        return out
    rows = ROUND[thing]
    for i, ((r0, z0), (r1, z1)) in enumerate(pairwise(rows)):
        for k in range(AROUND):
            a, b = (2 * math.pi * (k + j + 0.5 * (i % 2)) / AROUND for j in (0, 1))
            ring = [(r0, z0, a), (r0, z0, b), (r1, z1, b), (r1, z1, a)]
            corners = []
            for r, z, turn in ring:
                c = (r * math.cos(turn), r * math.sin(turn), z)
                if all(math.dist(c, x) > 1e-6 for x in corners):
                    corners.append(c)
            if len(corners) > 2:
                out.append(corners)
    return out


def broken(rnd, thing, up):
    """The pieces of a thing: it falls from up metres, or cracks where it stands."""
    out, drop = [], math.sqrt(2 * max(0.0, up) / GRAVITY)
    for i, corners in enumerate(shards(thing)):
        middle = [sum(c[k] for c in corners) / len(corners) for k in range(3)]
        a = math.atan2(middle[1], middle[0]) + rnd.uniform(-0.3, 0.3)
        v = rnd.uniform(0.25, 0.85)
        way = (v * math.cos(a), 0.6 * v * math.sin(a), rnd.uniform(0.6, 2.3))
        spin = [rnd.uniform(-9, 9) for _ in range(3)]

        def move(t, middle=middle, way=way, spin=spin):
            if t < 0:  # whole
                fallen = min(up, GRAVITY * min(t + drop, 1e9) ** 2 / 2) if t > -drop else 0.0  # fmt: skip
                return [middle[0], middle[1], middle[2] + up - fallen], [1, 1, 1], [0, 0, 0]  # fmt: skip
            p, turning = arc(middle, way, t, 0.012)
            return p, [1, 1, 1], [x * turning for x in spin]

        shard = [[c[k] - middle[k] for k in range(3)] for c in corners]
        out.append({"shape": "shard", "corners": shard, "tint": i % 2, "move": move})
    return out


def pieces(row):
    kind, rnd = row["kind"], random.Random(row["seed"])
    if kind == "smoke":
        return puffs(rnd, 18, 2.0, 0.12, 0.1, 0.3, 2.4)
    if kind == "steam":
        return puffs(rnd, 9, 0.6, 0.03, 0.025, 0.075, 1.5)
    if kind == "fountain":
        return [*drops(rnd, 70, 4.2, 0.55, 0.026, again=True), pool(0.6, None)]
    if kind == "splash":
        return [*drops(rnd, 34, 3.3, 1.0, 0.034), pool(0.55, None)]
    if kind == "break":
        return broken(rnd, row["thing"], row["up"])
    return {"fire": fire, "explosion": explosion, "sparks": sparks, "dust": dust, "confetti": confetti, "magic": magic, "fireworks": fireworks}[kind](rnd)  # fmt: skip


def near(far):
    """How much the camera cares for an effect that is far (metres) from who walks: 1 to 0."""
    return max(0.0, min(1.0, (1.9 - far) / 0.9))


def seen_at(row):
    """How far left and right of the middle the camera has to see for it, or None: it is behind."""
    far = KINDS[row["kind"]][1] * row["size"]
    return (row["x"] - far, row["x"] + far) if far and row["x"] else None


def fade(row, t):
    """How big all of it is: what goes on begins and ends softly."""
    if not KINDS[row["kind"]][0]:
        return 1.0
    end = row["at"] + row["seconds"]
    soft = 1.0 if row["at"] == 0 else min(1.0, (t - row["at"]) / 0.35)
    return max(0.0, min(soft, (end - t) / 0.35 if row["ends"] else 1.0))


def cues(rows, seconds):
    """[(second, sound, dB, the second it is over or None)] of the effects of a shot."""
    out = []
    for r in rows:
        at, end = r["at"], min(seconds, r["at"] + r["seconds"])

        def every(step, name, db, first=0.0, at=at, end=end):
            t = at + first
            while t < end - 0.1:
                out.append((round(t, 3), name, db, end))
                t += step

        match r["kind"]:
            case "fire":
                every(1.5, "crackle", -9)
            case "fountain":
                every(1.8, "rain", -17)
            case "magic":
                every(1.6, "shimmer", -9)
            case "fireworks":
                every(STEP, "whoosh", -13)
                every(STEP, "boom", -12, 0.6 * STEP)
                every(STEP, "crackle", -15, 0.6 * STEP + 0.1)
            case "confetti":
                out.append((at, "tada", -9, None))
            case "splash" | "sparks" | "dust" | "explosion" | "break":
                name, db = {"splash": ("splash", -4), "sparks": ("zap", -6), "dust": ("thud", -10), "explosion": ("boom", 0), "break": ("crash", -3)}[r["kind"]]  # fmt: skip
                out.append((at, name, db, None))
    return [c for c in out if c[0] < seconds - 0.02]
