"""The charts of prod ai stickman: where every bar, point, slice and word stands and when it comes.
Plain numbers, no Blender (prod_stickman_test.py checks this). x goes to the right, z up, in metres;
the character stands on the left of the chart."""

import itertools
import math

import prod_stickman_moves as moves

KINDS = ("bars", "line", "pie")
MOST = {"bars": 6, "line": 12, "pie": 6}
GROW = 0.9  # seconds that a bar or a slice takes to its full size
HOLD = 0.3  # seconds that all of it stands still before the cut, more than a frame
STEPS = 12  # pictures of a number on its way up
BACK = 1.1  # how far behind the middle of the floor the chart stands
FOOT = 0.46  # the height of the block under it, with the names on its front
PALETTE = ("#1f6fe0", "#f08c00", "#17975a", "#dd2e1a", "#7440d0", "#e84f8f")
SMALL = 0.11  # a slice with less than this share has its words outside


def room(tall):
    """(where the character stands, left and right end of the chart, its height without the block)."""
    return (-1.2, -0.5, 2.4, 2.9) if tall else (-1.2, -0.4, 4.8, 2.2)


def view(tall):
    """The points that the camera has in its picture: space under it for the words that are said."""
    stand, _left, right, high = room(tall)
    low, top = (-1.2, FOOT + high + 1.4) if tall else (-0.9, FOOT + high + 1.15)
    return [(x, BACK, z) for x in (stand - 0.55, right + 0.15) for z in (low, top)]


def places_of(v):
    """Decimals that a number needs, at most 2."""
    return next(d for d in (0, 1, 2) if d == 2 or abs(round(v, d) - v) < 1e-9)


def written(v, decimals, unit=""):
    return f"{v:,.{decimals}f}{unit}"


def count(start, end, at, long, decimals, unit="", steps=STEPS):
    """[(from second, to second or None, k from 0 to 1, text)] of a number that runs to its end."""
    out = []
    for i in range(steps + 1):
        k, last = moves.ease(i / steps), i == steps
        text = written(end if last else start + (end - start) * k, decimals, unit)
        to = None if last else round(at + long * (i + 1) / steps, 4)
        out.append((round(at + long * i / steps, 4), to, k, text))
    return out


def times(rows, at, seconds):
    """When each row starts: its own at, or one after another so that all are there in time."""
    last = seconds - GROW - HOLD
    gap = max(0.0, min(0.45, (last - at) / max(1, len(rows) - 1)))
    return [round(at + i * gap, 3) if r["at"] is None else r["at"] for i, r in enumerate(rows)]  # fmt: skip


def word(text, x, z, em, wide, at=0.0, to=None, on="back", rows=2):
    """Words with the middle at x, z: em is the size of the letters, wide the most they may take.
    on: what is behind them (back: the wall, foot, or a colour), which says how light they are."""
    return {"text": text, "x": round(x, 4), "z": round(z, 4), "em": em, "wide": round(wide, 4),
            "at": at, "to": to, "on": on, "rows": rows}  # fmt: skip


def made(chart, seconds, tall):
    """{"foot", "bars", "line", "slices", "words"}: what Blender builds. chart: as read by
    prod_stickman.py."""
    _stand, left, right, high = room(tall)
    out = {"foot": None, "bars": [], "line": None, "slices": [], "words": []}
    if chart["title"]:
        more = 0.7 if tall else 0  # it goes on over the character
        out["words"].append(word(chart["title"], (left + right - more) / 2, FOOT + high + 0.84, 0.33, right - left + more))  # fmt: skip
    kind = {"bars": bars, "line": line, "pie": pie}[chart["kind"]]
    kind(out, chart, times(chart["data"], chart["at"], seconds), left, right, high)
    return out


def names(out, rows, slot, first):
    """The names under a chart, on the front of its block; not all when there are many."""
    every = math.ceil(len(rows) / 6)
    for i, r in enumerate(rows):
        if r["label"] and (len(rows) - 1 - i) % every == 0:
            edge = (
                2 * (min(i, len(rows) - 1 - i) + 0.5) * slot
            )  # not past the end of the block
            wide = min(slot * every * 0.94, edge + 0.16, 1.6)
            out["words"].append(word(r["label"], first + i * slot, FOOT / 2, 0.23, wide, on="foot", rows=1))  # fmt: skip


def bars(out, chart, starts, left, right, high):
    rows = chart["data"]
    out["foot"] = [left - 0.1, right + 0.1]
    slot = (right - left) / len(rows)
    most = chart["most"] or max(r["value"] for r in rows)
    for i, (r, at) in enumerate(zip(rows, starts)):
        x, tall = left + (i + 0.5) * slot, high * r["value"] / most
        steps = count(0, r["value"], at, GROW, chart["decimals"], chart["unit"])
        out["bars"].append({"x": round(x, 4), "wide": round(min(slot * 0.72, 0.8), 4), "color": r["color"],
                            "keys": [(a, round(max(0.003 if tall else 0.0001, tall * k), 4)) for a, _b, k, _t in steps]})  # fmt: skip
        tops = [k for _a, _b, k, _t in steps[1:]] + [1.0]
        for (a, b, _k, text), k in zip(steps, tops):
            out["words"].append(word(text, x, FOOT + tall * k + 0.2, 0.28, slot * 0.98, a, b, rows=1))  # fmt: skip
    names(out, rows, slot, left + slot / 2)


def drawn(chart, starts):
    """When a line is at its last point, whose ball still has to grow: not later than 2 s, to look at it."""
    return min(starts[-1] + GROW - 0.7, chart["at"] + 2.0)


def line(out, chart, starts, left, right, high):
    """One line from point to point; the first and the last have their value, and the highest
    where it has room."""
    rows = chart["data"]
    out["foot"] = [left - 0.1, right + 0.1]
    slot, low = (right - left) / len(rows), chart["least"]
    most = chart["most"] or max(r["value"] for r in rows)
    points = []
    for i, r in enumerate(rows):
        up = (high - 0.12) * (r["value"] - low) / (most - low)
        points.append((round(left + (i + 0.5) * slot, 4), round(FOOT + 0.12 + up, 4)))
    long = [0.0]
    for a, b in itertools.pairwise(points):
        long.append(long[-1] + math.dist(a, b))
    end = drawn(chart, starts)
    at = [round(chart["at"] + (end - chart["at"]) * i / (len(rows) - 1), 3) for i in range(len(rows))]  # fmt: skip
    out["line"] = {"points": points, "color": chart["color"],
                   "keys": [(t, round(d / long[-1], 5)) for t, d in zip(at, long)]}  # fmt: skip
    top = max(range(len(rows)), key=lambda i: rows[i]["value"])
    few = len(rows) <= 4
    told = []
    for i in range(len(rows)) if few else dict.fromkeys((0, len(rows) - 1, top)):
        x, z = points[i]
        beside = [points[k][1] for k in (i - 1, i + 1) if 0 <= k < len(points)]
        dip = all(b > z for b in beside) and z > FOOT + 0.6  # below the line there
        text = written(rows[i]["value"], chart["decimals"], chart["unit"])
        wide = slot * 0.98 if few else max(slot * 1.7, 0.95)
        x = min(max(x, left + wide / 2 - 0.15), right - wide / 2 + 0.1)
        z += -0.29 if dip else 0.3
        if few or all(abs(x - a) > wide or abs(z - b) > 0.36 for a, b in told):
            told.append((x, z))
            out["words"].append(word(text, x, z, 0.26, wide, at[i], rows=1))
    names(out, rows, slot, left + slot / 2)


def pie(out, chart, starts, left, right, high):
    rows = chart["data"]
    total = sum(r["value"] for r in rows)
    aside = (
        0.4 if min(r["value"] for r in rows) / total < SMALL else 0.12
    )  # room for words
    r = min((right - left) / 2 - aside, high / 2 - 0.05)
    x, z, turn = (left + right) / 2, FOOT + high / 2, 0.0
    for row, at in zip(rows, starts):
        share = row["value"] / total
        a, b = turn, turn + share * math.tau  # clockwise from the top
        turn, mid, big = b, (a + b) / 2, share >= SMALL
        n = max(2, math.ceil((b - a) / 0.07))
        turns = [a + (b - a) * k / n for k in range(n + 1)]
        rim = [(round(r * math.sin(t), 4), round(r * math.cos(t), 4)) for t in turns]
        ring = rim[:-1] if len(rows) == 1 else [(0.0, 0.0), *rim]
        steps = count(0, share * 100, at, GROW, chart["decimals"], "%")
        out["slices"].append({"x": x, "z": z, "ring": ring, "color": row["color"],
                              "keys": [(t, round(max(0.004, k), 4)) for t, _b, k, _t in steps]})  # fmt: skip
        away = 0.0 if len(rows) == 1 else r * 0.56 if big else r + 0.24
        px, pz = x + away * math.sin(mid), z + away * math.cos(mid)
        wide = r * min(1.0, 0.45 + 1.6 * share) if big else 0.55
        on, half = row["color"] if big else "back", (0.13 if big else 0.11) if row["label"] else 0  # fmt: skip
        for t, to, _k, text in steps[8:]:  # not before there is a slice behind it
            out["words"].append(word(text, px, pz - half, 0.22 if big else 0.19, wide, t, to, on, 1))  # fmt: skip
        if row["label"]:
            out["words"].append(word(row["label"], px, pz + half, 0.18 if big else 0.17, wide, steps[8][0], on=on, rows=1))  # fmt: skip


def unseen(chart):
    """Whether a value over 0 would be written as 0."""
    total = sum(r["value"] for r in chart["data"])
    pie = chart["kind"] == "pie"
    zero = written(0, chart["decimals"])
    return any(r["value"] > 0 and written(r["value"] / total * 100 if pie else r["value"], chart["decimals"]) == zero for r in chart["data"])  # fmt: skip


def crowded(chart):
    """Whether small slices of a pie stand so close that their words would cover each other."""
    if chart["kind"] != "pie":
        return False
    total, turn, mids = sum(r["value"] for r in chart["data"]), 0.0, []
    for r in chart["data"]:
        share = r["value"] / total
        if share < SMALL:
            mids.append((turn + share / 2) * math.tau)
        turn += share
    return any(3 * math.sin(abs(a - b) / 2) < 0.4 for a, b in itertools.combinations(mids, 2))  # fmt: skip


def cues(chart, seconds):
    """[(second, sound, dB)]: each part comes with a pop, a line with one long whoosh."""
    at = times(chart["data"], chart["at"], seconds)
    if chart["kind"] == "line":
        return [
            (chart["at"], "whoosh", -8),
            (drawn(chart, at), "ding", -8),
        ]
    return [(t + 0.05, "pop", -8) for t in at]


def number_cues(n):
    ticks = max(1, int(n["seconds"] / 0.09))
    rows = [(round(n["at"] + i * 0.09, 3), "keys", -15) for i in range(ticks)]
    return [*rows, (n["at"] + n["seconds"], "ding", -7)]
