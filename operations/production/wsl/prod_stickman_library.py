"""Moves of prod ai stickman that are written as key poses, and the shapes of its fingers: plain numbers,
no Blender (a part of prod_stickman_moves.py; prod_stickman_test.py checks it).

A move is {keys: [{at, ...}, ...], again: s}. A key says what is not as in standing: left and right (a hand:
metres forward, to the left, up), left_foot and right_foot (the same), lean, nod, tilt, turn (radians), down
(the hips, metres), up (all of it off the ground), sway, flare (elbows out), hang (elbows down), stretch,
shut (the eyes, 0 to 1), open (the mouth, 0 to 1). It eases from key to key and stays in the last one;
again: from there to the last key it is repeated, and the last key is then only {at: s}.
A story or a series can have moves of its own like that: moves: {name: {keys: [...]}}."""

import math

POINTS = {"left": ("hands", 0), "right": ("hands", 1), "left_foot": ("feet", 0), "right_foot": ("feet", 1)}  # fmt: skip
NUMBERS = {  # the least and the most
    "lean": (-0.9, 1.2), "nod": (-0.8, 0.9), "tilt": (-0.7, 0.7), "turn": (-1.4, 1.4), "down": (0, 0.7), "up": (0, 0.28),
    "sway": (-0.12, 0.12), "flare": (0, 1), "hang": (0, 1), "stretch": (0.8, 1.2), "shut": (0, 1), "open": (0, 1),
}  # fmt: skip
SAME = {"flare": "flare", "hang": "elbow", "shut": "lid"}  # other names in the body

D = {"left": [0.06, 0.2, 0.82], "right": [0.06, -0.2, 0.82]}  # the arms hang down


def both(x, y, z):
    return {"left": [x, y, z], "right": [x, -y, z]}


LIBRARY = {
    "wai": {"keys": [{"at": 0}, {"at": 0.35, **both(0.25, 0.03, 1.26), "nod": 0.05}, {"at": 0.75, **both(0.27, 0.03, 1.3), "lean": 0.24, "nod": 0.42, "shut": 0.8},
                     {"at": 1.3, **both(0.27, 0.03, 1.3), "lean": 0.24, "nod": 0.42, "shut": 0.8}, {"at": 1.7, **both(0.25, 0.03, 1.24), "nod": 0.05}]},
    "bow": {"keys": [{"at": 0}, {"at": 0.5, **both(0.3, 0.12, 0.66), "lean": 0.8, "nod": 0.3, "shut": 0.7}, {"at": 1.2, **both(0.3, 0.12, 0.66), "lean": 0.8, "nod": 0.3, "shut": 0.7}, {"at": 1.7}]},
    "clap": {"again": 0.25, "keys": [{"at": 0}, {"at": 0.25, **both(0.33, 0.17, 1.16)}, {"at": 0.37, **both(0.33, 0.035, 1.18), "nod": 0.09}, {"at": 0.5}]},
    "jump": {"again": 0.0, "keys": [{"at": 0}, {"at": 0.22, "left": [-0.18, 0.24, 0.72], "right": [-0.18, -0.24, 0.72], "down": 0.17, "lean": 0.25, "stretch": 0.93},
                                    {"at": 0.42, **both(0.12, 0.38, 1.6), "up": 0.26, "stretch": 1.08, "nod": -0.12}, {"at": 0.62, **both(0.1, 0.36, 1.15), "down": 0.14, "lean": 0.12, "stretch": 0.93}, {"at": 1.0}]},
    "shrug": {"keys": [{"at": 0}, {"at": 0.25, **both(0.26, 0.36, 1.14), "tilt": 0.18, "stretch": 0.97}, {"at": 0.95, **both(0.26, 0.36, 1.1), "tilt": 0.2}, {"at": 1.3}]},
    "facepalm": {"keys": [{"at": 0}, {"at": 0.3, "left": D["left"], "right": [0.36, -0.1, 1.45]}, {"at": 0.45, "left": D["left"], "right": [0.34, -0.03, 1.66], "nod": 0.34, "shut": 1, "hang": 0.4},
                          {"at": 1.4, "left": D["left"], "right": [0.34, -0.03, 1.62], "nod": 0.42, "shut": 1, "hang": 0.4}]},
    "salute": {"keys": [{"at": 0}, {"at": 0.28, "left": D["left"], "right": [0.24, -0.25, 1.7], "lean": -0.03, "nod": -0.05, "stretch": 1.02}]},
    "crossed": {"keys": [{"at": 0}, {"at": 0.35, "left": [0.25, -0.1, 1.12], "right": [0.21, 0.1, 1.07], "lean": -0.05, "nod": -0.03, "flare": 0.5}]},
    "hips": {"keys": [{"at": 0}, {"at": 0.3, **both(0.0, 0.17, 0.98), "flare": 1, "lean": -0.04}]},
    "kneel": {"keys": [{"at": 0}, {"at": 0.5, "left": [0.36, 0.1, 0.66], "right": [0.12, -0.2, 0.5], "down": 0.42, "left_foot": [0.32, 0.1, 0.05], "right_foot": [-0.3, -0.1, 0.05], "lean": 0.1}]},
    "yawn": {"keys": [{"at": 0}, {"at": 0.5, **both(0.02, 0.36, 1.72), "lean": -0.14, "nod": -0.24, "shut": 1, "open": 0.9, "stretch": 1.05},
                      {"at": 1.4, **both(0.0, 0.4, 1.76), "lean": -0.16, "nod": -0.28, "shut": 1, "open": 1, "stretch": 1.06}, {"at": 2.0}]},
    "show": {"keys": [{"at": 0}, {"at": 0.3, "left": D["left"], "right": [0.22, -0.4, 1.5], "tilt": -0.06, "nod": -0.03}]},
    "punch": {"again": 0.2, "keys": [{"at": 0}, {"at": 0.2, "left": [0.27, 0.12, 1.3], "right": [0.12, -0.18, 1.22], "lean": 0.02, "down": 0.05},
                                     {"at": 0.3, "left": [0.24, 0.14, 1.3], "right": [0.62, -0.02, 1.34], "lean": 0.16, "turn": 0.2, "down": 0.06}, {"at": 0.55, "left": [0.27, 0.12, 1.3], "right": [0.12, -0.18, 1.22], "down": 0.05},
                                     {"at": 0.65, "left": [0.62, 0.02, 1.34], "right": [0.24, -0.14, 1.3], "lean": 0.16, "turn": -0.2, "down": 0.06}, {"at": 0.95}]},
    "kick": {"again": 0.0, "keys": [{"at": 0}, {"at": 0.25, "left": [-0.1, 0.26, 0.95], "right": [0.25, -0.2, 1.05], "left_foot": [-0.25, 0.09, 0.14], "lean": 0.12, "down": 0.03},
                                    {"at": 0.42, "left": [0.2, 0.3, 1.0], "right": [-0.15, -0.28, 1.0], "left_foot": [0.62, 0.09, 0.62], "lean": -0.24, "nod": 0.12, "down": 0.03}, {"at": 0.8}, {"at": 1.2}]},
    "squat": {"again": 0.0, "keys": [{"at": 0}, {"at": 0.55, **both(0.46, 0.14, 1.0), "down": 0.36, "lean": 0.38, "nod": -0.12, "left_foot": [0.02, 0.15, 0.05], "right_foot": [0.02, -0.15, 0.05]}, {"at": 1.2}]},
    "agree": {"again": 0.0, "keys": [{"at": 0}, {"at": 0.16, "nod": 0.36}, {"at": 0.34, "nod": -0.04}, {"at": 0.5, "nod": 0.32}, {"at": 0.7}, {"at": 1.3}]},
    "refuse": {"again": 0.0, "keys": [{"at": 0}, {"at": 0.16, "turn": 0.5}, {"at": 0.42, "turn": -0.5}, {"at": 0.68, "turn": 0.42}, {"at": 0.9}, {"at": 1.5}]},
    "look": {"again": 0.0, "keys": [{"at": 0}, {"at": 0.4, "turn": 0.85, "lean": 0.08}, {"at": 0.95, "turn": 0.85, "lean": 0.08}, {"at": 1.45, "turn": -0.85, "lean": 0.08}, {"at": 2.0, "turn": -0.85, "lean": 0.08}, {"at": 2.4}]},
    # for who is to be afraid of
    "lurk": {"again": 0.9, "keys": [{"at": 0}, {"at": 0.9, **both(0.07, 0.19, 0.78), "lean": 0.16, "nod": 0.16, "tilt": 0.42}, {"at": 2.6, **both(0.1, 0.18, 0.77), "lean": 0.2, "nod": 0.18, "tilt": 0.5, "sway": 0.03}, {"at": 4.3}]},
    "reach": {"again": 0.7, "keys": [{"at": 0}, {"at": 0.7, "left": [0.56, 0.13, 1.22], "right": [0.62, -0.15, 1.34], "lean": 0.2, "nod": 0.06, "tilt": 0.22}, {"at": 1.5, "left": [0.62, 0.15, 1.34], "right": [0.55, -0.13, 1.2], "lean": 0.24, "nod": 0.08, "tilt": -0.12}, {"at": 2.3}]},
    "twitch": {"again": 0.2, "keys": [{"at": 0}, {"at": 0.2, **both(0.05, 0.22, 0.8), "lean": 0.12, "nod": 0.14, "tilt": 0.2}, {"at": 0.9, **both(0.05, 0.22, 0.8), "lean": 0.12, "nod": 0.14, "tilt": 0.2}, {"at": 0.97, "left": [0.2, 0.3, 1.0], "right": [0.02, -0.24, 0.8], "lean": 0.1, "tilt": -0.5, "turn": 0.4},
                                      {"at": 1.06, **both(0.05, 0.22, 0.8), "lean": 0.14, "nod": 0.12, "tilt": 0.36, "turn": -0.12}, {"at": 1.14, "left": [0.04, 0.22, 0.8], "right": [0.24, -0.3, 1.06], "tilt": -0.2, "turn": 0.2, "lean": 0.1}, {"at": 1.24}]},
    "crawl": {"again": 0.6, "keys": [{"at": 0}, {"at": 0.6, "left": [0.8, 0.24, 0.07], "right": [0.5, -0.24, 0.07], "down": 0.46, "lean": 1.0, "nod": -0.62, "tilt": 0.18, "left_foot": [-0.5, 0.16, 0.05], "right_foot": [-0.3, -0.16, 0.05]},
                                     {"at": 1.2, "left": [0.5, 0.24, 0.07], "right": [0.8, -0.24, 0.07], "down": 0.46, "lean": 1.0, "nod": -0.62, "tilt": -0.18, "left_foot": [-0.3, 0.16, 0.05], "right_foot": [-0.5, -0.16, 0.05]}, {"at": 1.8}]},
}  # fmt: skip
FITS = {"wai": "happy", "clap": "happy", "jump": "excited", "shrug": "confused", "facepalm": "annoyed", "crossed": "annoyed", "yawn": "sleepy", "punch": "angry",
        "kick": "angry", "refuse": "annoyed", "agree": "happy", "look": "worried", "show": "happy", "lurk": "evil", "reach": "evil", "twitch": "evil", "crawl": "evil"}  # fmt: skip
OWN_HANDS = ("wai", "clap", "facepalm", "crossed", "yawn", "punch", "reach", "crawl")


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def filled(key, usual):
    """A key pose with everything it does not say as it is in standing."""
    out = {k: list(key.get(k, usual[part][i])) for k, (part, i) in POINTS.items()}
    return out | {k: key.get(k, 1.0 if k == "stretch" else 0.0) for k in NUMBERS}


def between(a, b, k):
    return {n: [x + (y - x) * k for x, y in zip(v, b[n])] if isinstance(v, list) else v + (b[n] - v) * k for n, v in a.items()}  # fmt: skip


def keyed(move, t, usual):
    """What the body does at t, in the words of prod_stickman_moves.body(). usual: the body that stands."""
    keys, again = move["keys"], move.get("again")
    end = keys[-1]["at"]
    if again is not None and t > again and end > again:
        t = again + (t - again) % (end - again)

    def at(t, rows):
        i = max(k for k, x in enumerate(rows) if x["at"] <= t + 1e-9)
        if i + 1 == len(rows):
            return filled(rows[i], usual)
        a, b = rows[i], rows[i + 1]
        return between(filled(a, usual), filled(b, usual), ease((t - a["at"]) / (b["at"] - a["at"])))  # fmt: skip

    if again is None:
        x = at(t, keys)
    else:  # the last key is the pose it begins again with
        x = at(t, [*keys[:-1], {**at(again, keys[:-1]), "at": end}])
    up = x["up"]
    out = {part: [[a, b, c + up] for a, b, c in (x[n] for n, (p, _i) in POINTS.items() if p == part)] for part in ("hands", "feet")}  # fmt: skip
    out |= {"hip": usual["hip"] - x["down"] + up, "lean": usual["lean"] + x["lean"], "nod": usual["nod"] + x["nod"]}  # fmt: skip
    out |= {k: x[k] for k in ("tilt", "turn", "sway", "stretch")} | {to: x[k] for k, to in SAME.items()}  # fmt: skip
    if x["open"]:
        out["mouth"] = [1.0, 1.0 + 4.0 * x["open"]]
    return out


def check(move, wrong):
    """A move of a story as it is used. wrong(text) stops with what is not right about it."""
    if not isinstance(move, dict) or set(move) - {"keys", "again", "about"}:
        wrong("{keys: [{at: 0}, {at: 0.4, right: [0.3, -0.2, 1.5]}], again: 0.4}")
    keys = move.get("keys")
    if not isinstance(keys, list) or not 2 <= len(keys) <= 24:
        wrong("keys: a list of 2 to 24 poses")

    def number(v, low, high, what):
        if (
            isinstance(v, bool)
            or not isinstance(v, int | float)
            or not low <= v <= high
        ):
            wrong(f"{what}: a number from {low:g} to {high:g}, not {v!r}")
        return float(v)

    out = []
    for i, k in enumerate(keys):
        w = f"key {i + 1}"
        if not isinstance(k, dict) or "at" not in k:
            wrong(f"{w}: at: its second, and what is not as in standing")
        if more := sorted(set(map(str, k)) - {"at", *POINTS, *NUMBERS}):
            wrong(f"{w}: not known: {', '.join(more)} (known: at, {', '.join([*POINTS, *NUMBERS])})")  # fmt: skip
        row = {"at": number(k["at"], 0, 20, f"{w}.at")}
        if (not i and row["at"]) or (i and row["at"] < out[-1]["at"] + 0.03 - 1e-6):
            wrong(f"{w}.at: the first is at 0, each next one at least 0.03 s later")
        for n in POINTS:
            if n in k:
                v = k[n]
                if not isinstance(v, list) or len(v) != 3:
                    wrong(f"{w}.{n}: [metres forward, to the left, up]")
                low = 0.05 if n.endswith("foot") else 0.02
                row[n] = [number(v[0], -0.8, 0.8, f"{w}.{n}"), number(v[1], -0.8, 0.8, f"{w}.{n}"), number(v[2], low, 2.1, f"{w}.{n}")]  # fmt: skip
        row |= {n: number(k[n], *NUMBERS[n], f"{w}.{n}") for n in NUMBERS if n in k}
        out.append(row)
    done = {"keys": out}
    if move.get("again") is not None:
        done["again"] = number(move["again"], 0, out[-1]["at"] - 0.1, "again")
        if set(out[-1]) != {"at"}:
            wrong("again: the last key is only {at: ..}: there it is as at again:")
        if done["again"] >= out[-1]["at"] or len(out) < 3:
            wrong("again: a second before the last of at least three keys")
    return done


# ---------- fingers ----------

A = math.radians
# index, middle, ring, little finger and thumb: [angle from the arm to the thumb's side, how long]
SHAPES = {
    "mitten": [[A(16), 0.0], [A(5), 0.0], [A(-6), 0.0], [A(-17), 0.0], [A(70), 0.0]],
    "fist": [[A(16), 0.0], [A(5), 0.0], [A(-6), 0.0], [A(-17), 0.0], [A(58), 0.42]],
    "open": [[A(30), 1.0], [A(9), 1.12], [A(-12), 1.05], [A(-34), 0.86], [A(78), 0.9]],
    "together": [[A(9), 1.15], [A(3), 1.25], [A(-3), 1.2], [A(-9), 1.05], [A(40), 0.5]],
    "point": [[A(4), 1.3], [A(-10), 0.0], [A(-20), 0.0], [A(-28), 0.0], [A(66), 0.42]],
    "peace": [
        [A(20), 1.18],
        [A(-12), 1.24],
        [A(-20), 0.0],
        [A(-28), 0.0],
        [A(66), 0.0],
    ],
    "three": [[A(24), 1.12], [A(0), 1.2], [A(-24), 1.1], [A(-30), 0.0], [A(66), 0.0]],
    "four": [[A(27), 1.05], [A(9), 1.15], [A(-9), 1.1], [A(-28), 0.9], [A(66), 0.0]],
    "thumb": [[A(16), 0.0], [A(5), 0.0], [A(-6), 0.0], [A(-17), 0.0], [A(90), 1.3]],
}
COUNTED = {0: "fist", 1: "point", 2: "peace", 3: "three", 4: "four", 5: "open"}
OF_MOVE = {"point": "point", "wave": "open", "cheer": "open", "shock": "open", "shrug": "open", "clap": "open", "wai": "together", "facepalm": "open",
           "salute": "open", "show": "open", "punch": "fist", "talk": "open", "yawn": "fist", "dance": "open", "laugh": "open", "think": "fist", "reach": "open", "crawl": "open"}  # fmt: skip


def fingers(shape):
    """The five of a shape, and how far its thumb, and all of them, point up."""
    return [*SHAPES[shape], [float(shape == "thumb"), float(shape == "together")]]
