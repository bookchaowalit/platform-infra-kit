"""The animals of prod ai stickman, how big they are and how they move: plain numbers, no Blender
(prod_stickman_animals.py has the shapes, prod_stickman_test.py checks this).

pose(kind, do, t) is the body at t seconds: points are [forward, left, up] in metres from the spot
the animal stands on, pitch is how far the chest is up, in radians."""

import math

import prod_stickman_moves as moves

KINDS = {  # body: half its length, width and height; leg: how long; head: its radius; neck: forward, up
    "dog": {"body": (0.27, 0.13, 0.145), "leg": 0.24, "thick": 0.042, "head": 0.155, "neck": (0.1, 0.2), "color": "#c98a4b", "sound": "bark", "far": 0.78},
    "cat": {"body": (0.22, 0.1, 0.115), "leg": 0.19, "thick": 0.032, "head": 0.135, "neck": (0.08, 0.15), "color": "#8b8f98", "sound": "meow", "far": 0.72},
    "rabbit": {"body": (0.15, 0.11, 0.12), "leg": 0.09, "thick": 0.036, "head": 0.11, "neck": (0.05, 0.13), "color": "#f1ece4", "sound": None, "far": 0.66},
    "chicken": {"body": (0.16, 0.11, 0.13), "leg": 0.15, "thick": 0.014, "head": 0.07, "neck": (0.02, 0.17), "color": "#f4f1ea", "sound": "cluck", "far": 0.66},
    "buffalo": {"body": (0.56, 0.27, 0.3), "leg": 0.42, "thick": 0.075, "head": 0.2, "neck": (0.2, 0.1), "color": "#4a4d57", "sound": "moo", "far": 1.15},
    "elephant": {"body": (0.5, 0.32, 0.36), "leg": 0.42, "thick": 0.11, "head": 0.29, "neck": (0.2, 0.18), "color": "#8d97a8", "sound": "trumpet", "far": 1.15},
}  # fmt: skip
DOES = ("stand", "sit", "sleep", "walk", "run", "jump", "call")
LOUD = {"moo": 1.1, "trumpet": 0.9}  # seconds that a long call takes
MOST = 4  # in a shot
SITS = ("dog", "cat", "rabbit")  # the others stand, or lie down


def reach(kind):
    """From the middle to the nose, with some room."""
    b = KINDS[kind]
    return b["body"][0] + b["neck"][0] + 2 * b["head"]


def going(kind, do, t, k):
    """The pose of one that goes along with who walks: it stands still when they do.
    k: their speed now, 1 at full speed."""
    if k >= 1:
        return pose(kind, do, t)
    a, b = pose(kind, "stand", t), pose(kind, do, t)
    return {n: moves.mix(a[n], b[n], k) for n in b}


def turned(x, z, a):
    return x * math.cos(a) - z * math.sin(a), x * math.sin(a) + z * math.cos(a)


def pose(kind, do, t):
    k = KINDS[kind]
    long, wide, high = k["body"]
    leg = k["leg"]
    two = kind == "chicken"
    rate = {"walk": 1.35, "run": 2.5}.get(do, 0) * (0.8 if leg > 0.3 else 1.25)
    p = {
        "up": leg + high * 0.75, "pitch": 0.0, "nod": 0.05 * math.sin(t * 1.7), "turn": 0.3 * math.sin(t * 0.8),
        "wag": 0.5 * math.sin(t * (13 if kind == "dog" else 2.4)), "flap": 0.12 * math.sin(t * 2.1),
        "lid": moves.blink(t + 0.7), "mouth": 0.0,
    }  # fmt: skip
    hips = [(0.62 * long, 0.62 * wide), (0.62 * long, -0.62 * wide), (-0.62 * long, 0.62 * wide), (-0.62 * long, -0.62 * wide)]  # fmt: skip
    if two:
        hips = [(0.0, 0.5 * wide), (0.0, -0.5 * wide)]
    feet = [[x, y, 0.0] for x, y in hips]
    if do in ("walk", "run"):
        a = t * rate * 2 * math.pi
        if kind == "rabbit":  # it hops
            hop = abs(math.sin(a / 2))
            p["up"] += 0.16 * hop
            p["pitch"] = 0.25 * math.cos(a / 2) * (1 if math.sin(a / 2) > 0 else -1)
            feet = [[x + (0.05 if x > 0 else -0.05) * hop, y, 0.13 * hop] for x, y, _z in feet]  # fmt: skip
        else:
            step = min(0.5 * leg + 0.02, 0.2)
            for i, f in enumerate(feet):
                b = a + (0 if i in (0, 3) else math.pi)  # a trot
                f[0] += step * math.cos(b)
                f[2] = max(0.0, -math.sin(b)) * leg * 0.4
            p["up"] += 0.02 * math.cos(2 * a) * (leg / 0.24)
            p["nod"] = (0.12 if two else 0.05) * math.cos(2 * a)
        p["turn"] = 0.0
    elif do == "jump":
        c = (t % 0.8) / 0.8
        up = 0.3 * moves.bump((c - 0.2) / 0.8) if c > 0.2 else 0.0
        dip = 0.25 * leg * moves.bump(c / 0.2) if c < 0.2 else 0.0
        p["up"] += up - dip
        p["pitch"] = 0.35 * math.cos(math.pi * max(0.0, (c - 0.2) / 0.8)) * (up > 0)
        feet = [[x, y, up] for x, y, _z in feet]
        p["wag"] *= 1.4
    elif do == "sleep":
        breath = 0.012 * math.sin(t * 1.9)
        p |= {"up": high * 0.92 + breath, "nod": 0.35, "turn": 0.0, "lid": 1.0, "wag": 0.3, "flap": 0.0}  # fmt: skip
        feet = [[x + (0.1 if x > 0 else 0.06), y * 1.25, 0.0] for x, y, _z in feet]
    elif do == "sit" and kind in SITS:
        a = 0.75
        p |= {"pitch": a, "up": long * math.sin(a) * 0.82 + high * 0.55}
        rear, _z = turned(-0.62 * long, 0, a)
        front, _z = turned(0.62 * long, -0.5 * high, a)
        feet = [[front + 0.02, y * 0.75, 0.0] if i < 2 else [rear + 0.12, y * 1.5, 0.0] for i, (_x, y) in enumerate(hips)]  # fmt: skip
    elif do == "call":
        c = t % 1.3
        open_ = moves.bump((c - 0.1) / LOUD.get(k["sound"], 0.45))
        p |= {"nod": -0.28 * open_, "mouth": open_, "turn": 0.1 * math.sin(t)}
    p["feet"] = [[round(v, 5) for v in f] for f in feet]
    p["hips"] = []
    for x, y in hips:
        a, z = turned(x, -0.35 * high, p["pitch"])
        p["hips"].append([a, y, max(p["up"] + z, 0.03)])
    neck = turned(long * 0.72 + k["neck"][0], k["neck"][1], p["pitch"])
    down = high * 0.7 if do == "sleep" else 0.0
    p["head"] = [neck[0], 0.0, max(p["up"] + neck[1] - down, k["head"] * 0.96)]
    back, up = turned(-long * 0.92, high * 0.3, p["pitch"])
    p["tail"] = [back, 0.0, p["up"] + up]
    return p


LATE = 0.37  # seconds that each animal is ahead of the one before it, so that they do not move as one


def cues(rows, seconds):
    """[(second, sound, dB)] of who calls."""
    out = []
    for n, r in enumerate(rows):
        sound, t = KINDS[r["kind"]]["sound"], 0.12 - LATE * n
        t += 1.3 if t < 0 else 0
        while r["do"] == "call" and sound and t < seconds - 0.2:
            out.append((round(t, 3), sound, -7))
            t += 1.3
    return out
