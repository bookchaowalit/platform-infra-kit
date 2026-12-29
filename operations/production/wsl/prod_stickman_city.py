"""The small city of prod ai stickman: where its houses, streets, cars and trees are. Plain numbers,
no Blender (prod_stickman_test.py checks this).

A model of a city by a river, in which the character is as high as a house of six floors. The same
seed gives the same city."""

import math
import random

BLOCK, ROAD = 2.6, 0.8  # a block of houses, and the street between two of them
STEP = BLOCK + ROAD
WIDE = 11  # blocks to the left and to the right of the middle
BACK, FRONT = (
    14,
    4,
)  # rows of blocks behind the character, and on the other side of the river
NEAR = 1.7  # the first row begins here; the character stands on the quay before it
RIVER = (
    -9.6,
    -1.1,
)  # from and to (y): wide enough for every camera that stands in front
FLOOR = 0.28  # one floor of a house
WALLS = ((0.8, 0.74, 0.64), (0.72, 0.42, 0.3), (0.45, 0.58, 0.66), (0.86, 0.66, 0.36), (0.62, 0.66, 0.6), (0.78, 0.55, 0.5), (0.5, 0.52, 0.6), (0.88, 0.86, 0.82))  # fmt: skip
CARS = ((0.8, 0.08, 0.06), (0.9, 0.9, 0.88), (0.08, 0.2, 0.5), (0.95, 0.6, 0.05), (0.05, 0.05, 0.06), (0.1, 0.45, 0.3))  # fmt: skip


def rows():
    """The front edge (y) of every row of blocks."""
    back = [NEAR + k * STEP for k in range(BACK)]
    return back + [RIVER[0] - ROAD - BLOCK - k * STEP for k in range(FRONT)]


def blocks():
    return [(i * STEP - BLOCK / 2, y) for y in rows() for i in range(-WIDE, WIDE + 1)]


def floors(x, y, rnd):
    """Low by the river, high in the middle of the town behind it."""
    if y < 0:
        return rnd.randint(2, 5)
    centre = math.exp(-((x / 13) ** 2) - ((y - 17) / 9) ** 2)
    high = 2 + 4 * min(1, y / 9) + 17 * centre
    return max(2, round(high * rnd.uniform(0.55, 1.15)))


def made(seed, seconds):
    """{houses: [[x, y, wide, deep, high, wall]], parks: [[x, y]], trees: [[x, y, size]],
    cars: [[x, y, along x, metres a second, colour]], lamps: [[x, y]]}; x and y are middles."""
    rnd = random.Random(seed)
    out = {"houses": [], "parks": [], "trees": [], "cars": [], "lamps": []}
    for x, y in blocks():
        middle = (x + BLOCK / 2, y + BLOCK / 2)
        if rnd.random() < 0.09:
            out["parks"].append([*middle])
            for _ in range(11):
                at = [m + rnd.uniform(-1.1, 1.1) for m in middle]
                out["trees"].append([*at, rnd.uniform(0.17, 0.3)])
            continue
        parts = rnd.choice(((1, 1), (2, 1), (1, 2), (2, 2), (2, 2)))
        w, d = (BLOCK - 0.2) / parts[0], (BLOCK - 0.2) / parts[1]
        for i in range(parts[0]):
            for j in range(parts[1]):
                at = (x + 0.1 + (i + 0.5) * w, y + 0.1 + (j + 0.5) * d)
                size = (w - rnd.uniform(0.08, 0.3), d - rnd.uniform(0.08, 0.3))
                high = floors(*at, rnd) * FLOOR
                out["houses"].append([*at, *size, high, rnd.randrange(len(WALLS))])
    for k in range(-2 * WIDE, 2 * WIDE + 1):
        out["trees"].append([k * STEP / 2 + 0.6, NEAR - 0.42, 0.17])
        out["lamps"].append([k * STEP / 2 - 0.3, RIVER[1] + 0.12])
    long = (WIDE + 0.5) * STEP
    for y in rows():
        # cars keep to the left, as in Thailand
        for way in (1, -1):
            for k in range(5):
                at = -long + (k + rnd.uniform(0.2, 0.8)) * 2 * long / 5
                lane = y - ROAD / 2 + way * 0.17
                out["cars"].append([at, lane, way, rnd.uniform(0.9, 1.3), rnd.randrange(len(CARS))])  # fmt: skip
    for i in range(-WIDE, WIDE):
        x, over = (i + 0.5) * STEP, i in bridges()
        low = rows()[-1] if over else NEAR
        top = NEAR + BACK * STEP
        for way in (1, -1):
            for k in range(3):
                fast = rnd.uniform(0.9, 1.3)
                spare = fast * seconds + 0.3
                if top - low <= 2 * spare:
                    continue
                at = rnd.uniform(low + spare, top - spare)
                out["cars"].append([x - way * 0.17, at, 2 * way, fast, rnd.randrange(len(CARS))])  # fmt: skip
    return out


def bridges():
    """The streets (counted from the middle) that go over the river: none before the character."""
    return (-6, 5)


def painted(houses, groups, rest, seed):
    """[[second, colour] or None] for every house: each group takes its share of them all."""
    order = list(range(len(houses)))
    random.Random(seed + 1).shuffle(order)
    first = min((g["at"] for g in groups), default=0)
    out, at = [[first, rest] if rest else None for _ in houses], 0
    for g in groups:
        n = round(len(houses) * g["share"] / 100)
        for k in order[at : at + n]:
            out[k] = [g["at"], g["color"]]
        at += n
    return out


def seen():
    """Points that a picture of the city has in it: the character and the middle of the town."""
    return [(x, y, z) for x in (-5.5, 5.5) for y in (-4.5, 16.0) for z in (0.0, 2.0)]
