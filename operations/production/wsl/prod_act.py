"""Acting for prod_anime.py: one drawing that bends at its joints and changes its face.

A cel says where its joints and its face are (pixels of the drawing); a shot says how far each
goes and when. Everything is a number of its own, so one can be changed and the rest stays:

  joints:  each one turns what lies along it (at -> to), and carries the joints that name it in `of`
  face:    brows, eyes and mouth are moved in the drawing itself; a shut eye, an open mouth,
           blush, tears and sweat are drawn over it

A value over time is a track: "0:0 1.2:-60 2:-60" (second:value), eased from one to the next.
"""

import itertools
import csv
import math
import pathlib
import re

from prod_3d import fail
from prod_scene import colour, number, table

JOINT = {"at", "to", "width", "of", "under", "fill", "soft", "bone", "area"}
FACE = {"eyes", "brows", "mouth", "tilt", "skin", "line", "inside"}
# a factor: (as drawn, least, most); those of SIDES also have _l and _r, as seen in the picture
FACTORS = {
    "brow": (0, -1, 1),  # down - up
    "brow_tilt": (0, -1, 1),  # worried - cross
    "eyes": (1, 0, 1.4),  # shut - as drawn - wide
    "smile": (0, -1, 1),  # the corners of the mouth: down - up
    "mouth": (0, 0, 1),  # open
    "mouth_wide": (0, -1, 1),  # round - wide
    "look_x": (0, -1, 1),  # left - right in the picture
    "look_y": (0, -1, 1),  # down - up
    "blush": (0, 0, 1),
    "tears": (0, 0, 1),
    "sweat": (0, 0, 1),
}
SIDES = ("brow", "brow_tilt", "eyes")
MOODS = {
    "calm": {},
    "joy": {"smile": 1, "mouth": 0.35, "mouth_wide": 0.5, "brow": 0.4, "eyes": 0.8, "blush": 0.4},
    "smile": {"smile": 0.8, "brow": 0.15, "blush": 0.25},
    "sad": {"smile": -0.7, "brow_tilt": -0.8, "eyes": 0.6, "look_y": -0.4},
    "crying": {"smile": -1, "mouth": 0.3, "brow_tilt": -1, "eyes": 0.35, "tears": 1, "blush": 0.4},
    "angry": {"smile": -0.6, "brow_tilt": 1, "brow": -0.6, "eyes": 0.8},
    "shout": {"smile": -0.3, "mouth": 1, "mouth_wide": 0.3, "brow_tilt": 1, "brow": -0.5, "eyes": 1.15},
    "surprised": {"brow": 1, "eyes": 1.35, "mouth": 0.6, "mouth_wide": -0.6},
    "afraid": {"brow": 0.6, "brow_tilt": -1, "eyes": 1.25, "mouth": 0.2, "smile": -0.5, "sweat": 1},
    "shy": {"smile": 0.35, "brow_tilt": -0.5, "eyes": 0.7, "blush": 1, "look_x": 0.6, "look_y": -0.4},
    "sleepy": {"eyes": 0.3, "brow": 0.2},
    "smug": {"smile": 0.6, "brow_l": -0.3, "brow_r": 0.7, "eyes": 0.7},
}  # fmt: skip
# the mouth of each drawing of talk: words (shut, a, i, u, e, o): open, wide
VOWELS = ((0, 0), (0.9, 0.1), (0.25, 0.6), (0.3, -0.9), (0.5, 0.4), (0.7, -0.5))


# ---------- reading ----------


def track(v, where, lo, hi, much=1):
    """A number, or "second:value ..." (value: a,b when much is 2), as [[second, value], ...]."""
    if much == 1 and isinstance(v, int | float) and not isinstance(v, bool):
        return [[0.0, number(v, where, lo, hi)]]
    out = []
    for w in str(v).split() if isinstance(v, str) else []:
        t, colon, x = w.partition(":")
        try:
            t, xs = float(t), [float(n) for n in x.split(",")]
        except ValueError:
            t, xs = -1, []
        if not colon or not 0 <= t <= 3600 or len(xs) != much:
            fail(f'{where}: second:value like "0:0 1.5:30", not {w!r}')
        xs = [number(n, where, lo, hi) for n in xs]
        out.append([t, xs if much > 1 else xs[0]])
    if not out:
        fail(f'{where}: a number, or second:value like "0:0 1.5:30"')
    if any(b[0] <= a[0] for a, b in itertools.pairwise(out)):
        fail(f"{where}: the seconds must go up")
    return out


KEYED = {
    "at": (-100000, 100000, 2),
    "turn": (-36000, 36000, 1),
    "scale": (0.001, 1000, 1),
    "opacity": (0, 1, 1),
}


def read_keys(v, where):
    """What else of a layer can have a track: keys: {turn: "0:0 1:20", at: "0:900,500 1:960,480"}."""
    return {
        k: track(x, f"{where}.{k}", *KEYED[k])
        for k, x in table(v, where, set(KEYED)).items()
    }


def value(tr, sec):
    """A track at a time: eased between its points, still before the first and after the last."""
    if sec <= tr[0][0]:
        return tr[0][1]
    for (a, x), (b, y) in itertools.pairwise(tr):
        if sec < b:
            t = (sec - a) / (b - a)
            t = t * t * (3 - 2 * t)
            if isinstance(x, list):
                return [p + (q - p) * t for p, q in zip(x, y)]
            return x + (y - x) * t
    return tr[-1][1]


def spot(v, where, long=2):
    if not isinstance(v, list) or len(v) != long:
        names = {2: "[x, y]", 3: "[x, y, width]", 4: "[x, y, width, height]"}[long]
        fail(f"{where}: {names} in pixels of the drawing, not {v!r}")
    lo = [-16000, -16000, 1, 1]
    return [number(x, where, a, 16000) for x, a in zip(v, lo)]


def read_joints(v, where):
    out = {}
    for name, j in table(v, where).items():
        here = f"{where}.{name}"
        j = table(j, here, JOINT)
        if bad := {"at", "to"} - set(j):
            fail(f"{here}: {' and '.join(sorted(bad))} missing (pixels of the drawing)")
        one = {"at": spot(j["at"], f"{here}.at"), "to": spot(j["to"], f"{here}.to")}
        long = math.dist(one["at"], one["to"])
        if long < 2:
            fail(f"{here}: at and to are the same place")
        one["width"] = number(
            j.get("width", round(long * 0.6)), f"{here}.width", 2, 16000
        )
        one["soft"] = number(j.get("soft", 0.35), f"{here}.soft", 0.02, 2)
        for k in ("under", "fill"):
            if isinstance(j.get(k, False), bool):
                one[k] = j.get(k, False)
            elif k == "under":
                fail(f"{here}.under: true or false")
        for k in ("area", "fill"):
            if k in j and k not in one:
                if not isinstance(j[k], list) or len(j[k]) < 3:
                    fail(f"{here}.{k}: three or more corners [[x, y], ...]")
                one[k] = [spot(p, f"{here}.{k}") for p in j[k]]
        if "bone" in j:
            one["bone"] = str(j["bone"])
        one["of"] = j.get("of")
        out[name] = one
    for name, j in out.items():
        seen, up = {name}, j["of"]
        while up is not None:
            if not isinstance(up, str) or up not in out:
                fail(f"{where}.{name}.of: another joint, not {up!r}")
            if up in seen:
                fail(f"{where}.{name}: of goes round in a circle")
            seen.add(up)
            up = out[up]["of"]
    if not 1 <= len(out) <= 40:
        fail(f"{where}: 1 to 40 joints")
    return out


def read_face(v, where):
    v = table(v, where, FACE)
    out = {"tilt": number(v.get("tilt", 0), f"{where}.tilt", -180, 180)}
    for k, long in (("eyes", 4), ("brows", 3)):
        rows = v.get(k, [])
        if not isinstance(rows, list) or len(rows) > 2:
            fail(f"{where}.{k}: a list of one or two places")
        out[k] = sorted(spot(x, f"{where}.{k}", long) for x in rows)  # left one first
    if "mouth" in v:
        out["mouth"] = spot(v["mouth"], f"{where}.mouth", 3)
    if not out["eyes"] and "mouth" not in out:
        fail(f"{where}: say where eyes or mouth are")
    for k, d in (("skin", "#f3d3bf"), ("line", "#4a2a2a"), ("inside", "#8c2f3a")):
        out[k] = colour(v.get(k, d), f"{where}.{k}")
    return out


def names_of():
    return [
        n for k in FACTORS for n in ([k, f"{k}_l", f"{k}_r"] if k in SIDES else [k])
    ]


def limits(name):
    return FACTORS[re.sub(r"_[lr]$", "", name) if name not in FACTORS else name][1:]


def read_acting(v, where, cel, src):
    """What a layer does: {"bend": {joint: track}, "face": {factor: track}, "mood", "strength"...}."""
    out = {}
    if "bend" in v:
        if not (joints := cel.get("joints")):
            fail(f"{where}.bend: its cel has no joints")
        rows = table(v["bend"], f"{where}.bend")
        if bad := set(rows) - set(joints):
            fail(f"{where}.bend: no joint {min(bad)!r} ({', '.join(joints)})")
        out["bend"] = {
            k: track(x, f"{where}.bend.{k}", -3600, 3600) for k, x in rows.items()
        }
    if "motion" in v:
        if not any("bone" in j for j in cel.get("joints", {}).values()):
            fail(
                f"{where}.motion: say which bone each joint follows (joints: {{arm: {{bone: LeftArm, ...}}}})"
            )
        out["motion"] = pushed(v["motion"], f"{where}.motion", ".bvh", src)
        out["motion_at"] = number(v.get("motion_at", 0), f"{where}.motion_at", 0, 3600)
    elif "motion_at" in v:
        fail(f"{where}: motion_at needs motion")
    if "acting" in v:
        if "face" not in cel and "joints" not in cel:
            fail(f"{where}.acting: its cel has no face and no joints")
        out["acting"] = pushed(v["acting"], f"{where}.acting", ".csv", src)
        if "face" in cel:
            v = {"face": {}, **v}
    if "face" in v:
        if "face" not in cel:
            fail(f"{where}.face: its cel does not say where its face is")
        f = table(v["face"], f"{where}.face", {"mood", "strength", "fade", *names_of()})
        out["face"] = {k: track(x, f"{where}.face.{k}", *limits(k)) for k, x in f.items()
                       if k in names_of()}  # fmt: skip
        out["strength"] = track(f.get("strength", 1), f"{where}.face.strength", 0, 1.5)
        out["fade"] = number(f.get("fade", 0.25), f"{where}.face.fade", 0, 10)
        out["mood"] = read_moods(f.get("mood", "calm"), f"{where}.face.mood")
    return out


def pushed(v, where, kind, src):
    f = str(v)
    if pathlib.PurePath(f).name != f or not f.lower().endswith(kind):
        fail(f"{where}: the name of a pushed {kind} file, not {f!r}")
    if not (src / f).is_file():
        fail(f"{where}: {f} is not in the project (prod push it)")
    return f


def read_moods(v, where):
    """ "joy", or "0:calm 1.2:joy" as [[second, mood], ...]."""
    out = []
    for w in str(v).split():
        t, colon, m = w.rpartition(":")
        try:
            t = float(t) if colon else 0.0
        except ValueError:
            t = -1
        if m not in MOODS or not 0 <= t <= 3600:
            fail(
                f'{where}: a mood, or second:mood like "0:calm 1.5:joy" ({", ".join(MOODS)})'
            )
        out.append([t, m])
    if not out or any(b[0] <= a[0] for a, b in itertools.pairwise(out)):
        fail(f'{where}: second:mood like "0:calm 1.5:joy", the seconds going up')
    return out


# ---------- acting taken from elsewhere ----------


def from_arkit(row):
    """The factors of a row of face capture (52 ARKit names; its left is the person's own, which is
    on the right of the picture)."""

    def g(name):
        return row.get(name, 0.0)

    out = {}
    for ours, theirs in (("l", "Right"), ("r", "Left")):
        out[f"brow_{ours}"] = (
            0.6 * g("browInnerUp")
            + 0.6 * g(f"browOuterUp{theirs}")
            - g(f"browDown{theirs}")
        )
        out[f"brow_tilt_{ours}"] = g(f"browDown{theirs}") - 0.8 * g("browInnerUp")
        out[f"eyes_{ours}"] = (1 - 1.15 * g(f"eyeBlink{theirs}") + 0.5 * g(f"eyeWide{theirs}")
                               - 0.3 * g(f"eyeSquint{theirs}"))  # fmt: skip
    both = lambda k: (g(f"{k}Left") + g(f"{k}Right")) / 2  # noqa: E731
    out["smile"] = 1.3 * both("mouthSmile") - 1.3 * both("mouthFrown")
    out["mouth"] = 1.4 * g("jawOpen") - 0.7 * g("mouthClose")
    out["mouth_wide"] = (
        both("mouthStretch")
        + 0.4 * both("mouthSmile")
        - g("mouthPucker")
        - 0.6 * g("mouthFunnel")
    )
    out["look_x"] = (
        g("eyeLookOutLeft")
        - g("eyeLookInLeft")
        + g("eyeLookInRight")
        - g("eyeLookOutRight")
    ) / 2
    out["look_y"] = both("eyeLookUp") - both("eyeLookDown")
    return {k: min(limits(k)[1], max(limits(k)[0], v)) for k, v in out.items()}


def read_table(path):
    """(rows, ours): a pushed .csv over time: `time` and either ARKit's names (prod ai mocap FACE=1),
    or the factors here and "bend <joint>" (acting/<shot>/<layer>.csv of an earlier job)."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    head = set(rows[0]) if rows else set()
    bends = {k for k in head if k and k.startswith("bend ")}
    ours = (head & set(names_of())) | bends
    if "time" not in head or not (ours or "jawOpen" in head):
        fail(
            f"{path.name}: a table with time and jawOpen ... (prod ai mocap FACE=1) or {', '.join(FACTORS)}"
        )
    out = []
    for i, r in enumerate(rows, 2):
        try:
            x = {k: float(v) for k, v in r.items() if k and v not in (None, "")
                 and (k == "time" or k in ours or not ours)}  # fmt: skip
            at = x.pop("time")
        except (ValueError, KeyError):
            fail(f"{path.name}, line {i}: a number is missing or not a number")
        if not all(map(math.isfinite, [at, *x.values()])) or (out and at <= out[-1][0]):
            fail(f"{path.name}, line {i}: the times must go up, and be numbers")
        if ours:
            x = {
                k: v if k in bends else min(limits(k)[1], max(limits(k)[0], v))
                for k, v in x.items()
            }
        out.append((at, both_sides(x) if ours else from_arkit(x)))
    return out, bool(ours)


def in_table(rows, sec):
    import bisect

    i = bisect.bisect_right([t for t, _x in rows], sec)
    if i in (0, len(rows)):
        return dict(rows[0 if i == 0 else -1][1])
    (a, x), (b, y) = rows[i - 1], rows[i]
    t = (sec - a) / (b - a)
    return {k: x[k] + (y[k] - x[k]) * t for k in x if k in y}


def bone_turns(path, joints, late, fps, frames):
    """{joint: [degrees, a frame]}: how far each joint with a bone turns so that it points where the
    bone does, seen from the front. A drawing is flat: what comes towards us is not told."""
    import numpy as np
    import prod_retarget as rt

    try:
        got = rt.read_bvh(path.read_text(encoding="utf-8", errors="replace"))
    except ValueError as e:
        fail(f"{path.name}: {e}")
    names = {b["name"].split(":")[-1].lower(): i for i, b in enumerate(got["bones"])}
    at = np.clip(
        np.round((np.arange(frames) / fps + late) * got["fps"]).astype(int),
        0,
        len(got["turns"]) - 1,
    )
    points = {}
    for name, j in joints.items():
        if "bone" not in j:
            continue
        i = names.get(j["bone"].split(":")[-1].lower())
        if i is None:
            fail(
                f"{path.name}: no bone {j['bone']!r} for {name} ({', '.join(b['name'] for b in got['bones'])})"
            )
        b = got["bones"][i]
        way = got["turns"][at, i] @ (b["tail"] - b["head"])
        flat = np.hypot(way[:, 0], way[:, 2]) / max(
            1e-9, np.linalg.norm(b["tail"] - b["head"])
        )
        angle = np.unwrap(np.degrees(np.arctan2(-way[:, 2], way[:, 0])), period=360)
        # pointing at the viewer it has no direction in the picture: the last clear one stays
        clear = flat > 0.25
        if clear.any():
            angle = np.interp(np.arange(frames), np.nonzero(clear)[0], angle[clear])
        drawn = math.degrees(
            math.atan2(j["to"][1] - j["at"][1], j["to"][0] - j["at"][0])
        )
        turn = angle - drawn
        points[name] = turn - 360 * round(float(np.median(turn)) / 360)
    out = {}
    for name, turn in points.items():
        up = joints[name]["of"]
        while up is not None and up not in points:
            up = joints[up]["of"]
        out[name] = [float(x) for x in turn - (points[up] if up else 0)]
    return out


# ---------- what is done on a frame ----------


def split_sides(x):
    """Factors by name with `brow` said for both sides, one side's own value winning."""
    out = {}
    for k, v in x.items():
        if k in SIDES:
            out.setdefault(f"{k}_l", v)
            out.setdefault(f"{k}_r", v)
        else:
            out[k] = v
    return out


def both_sides(x):
    """The same, a side named by itself winning over the pair in any order."""
    return split_sides({k: v for k, v in x.items() if not k.endswith(("_l", "_r"))}) | {
        k: v for k, v in x.items() if k.endswith(("_l", "_r"))}  # fmt: skip


def usual():
    return split_sides({k: v[0] for k, v in FACTORS.items()})


def mood_at(moods, sec, fade, strength):
    base = usual()

    def full(m):
        return base | both_sides(MOODS[m])

    now = full(moods[0][1])
    for t, m in moods[1:]:
        if sec < t:
            break
        k = min(1.0, (sec - t) / fade) if fade else 1.0
        k = k * k * (3 - 2 * k)
        new = full(m)
        now = {n: now[n] + (new[n] - now[n]) * k for n in now}
    return {n: base[n] + (v - base[n]) * strength for n, v in now.items()}


def plan(u, joints, table_, turns, fps, frames, mouth=None, blink=None):
    """[{"face": {factor: value}, "bend": {joint: degrees}}] a frame: the mood, then the captured
    face, then the voice and the blinks, then the factors named in the shot. A table this tool wrote
    is what was done, corrected by hand: it has the last word, frame by frame."""
    out, act = [], u["act"]
    rows, ours = table_ or (None, False)
    for f in range(frames):
        sec = f // u["hold"] * u["hold"] / fps
        one, last = {}, in_table(rows, f / fps) if ours else {}
        if "mood" in act:
            x = mood_at(act["mood"], sec, act["fade"], value(act["strength"], sec))
            if rows and not ours:
                x |= in_table(rows, sec)
            if mouth:
                x["mouth"], x["mouth_wide"] = max(0, mouth[f][0]), mouth[f][1]
            if blink:
                for k in ("eyes_l", "eyes_r"):
                    x[k] *= 1 - blink[f]
            x |= both_sides({k: value(tr, sec) for k, tr in act["face"].items()})
            x |= {k: v for k, v in last.items() if k in x}
            one["face"] = {
                k: round(min(limits(k)[1], max(limits(k)[0], v)), 4)
                for k, v in x.items()
            }
        bend = {k: turns[k][f // u["hold"] * u["hold"]] for k in turns}
        for k, tr in act.get("bend", {}).items():
            bend[k] = bend.get(k, 0) + value(tr, sec)
        bend |= {k[5:]: v for k, v in last.items() if k.startswith("bend ")}
        if bend or joints:
            one["bend"] = {k: round(v, 3) for k, v in bend.items()}
        out.append(one)
    return out


def write_plan(path, rows, fps):
    """What was done, as a table: change numbers and push it back as acting: <file>."""
    heads = [*rows[0].get("face", {})]
    bends = [*rows[0].get("bend", {})]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["time", *heads, *(f"bend {k}" for k in bends)])
        for i, r in enumerate(rows):
            w.writerow(
                [
                    round(i / fps, 4),
                    *(r["face"][k] for k in heads),
                    *(r["bend"][k] for k in bends),
                ]
            )


# ---------- joints ----------


def turned(p, at, deg):
    """Points turned about a place, each by its own angle (clockwise in a picture)."""
    import numpy as np

    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    x, y = p[..., 0] - at[0], p[..., 1] - at[1]
    return np.stack([at[0] + c * x - s * y, at[1] + s * x + c * y], -1)


def share(j, x, y, k=1.0):
    """How much of a joint's turn the places x, y take: none before it, all of it past its bend."""
    import numpy as np

    (ax, ay), (bx, by), width = (
        (j["at"][0] * k, j["at"][1] * k),
        (j["to"][0] * k, j["to"][1] * k),
        j["width"] * k,
    )
    long, r = math.hypot(bx - ax, by - ay), max(1.0, j["soft"] * width)
    t = np.clip(
        (((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / long + r) / (2 * r), 0, 1
    )
    return t * t * (3 - 2 * t)


def carried(joints, name, angles, k, point):
    """3x3: where a joint takes what is fixed to it at a place, in the drawing's pixels (times k)."""
    import numpy as np

    m = np.eye(3)
    while name is not None:
        j = joints[name]
        a = math.radians(angles.get(name, 0) * float(share(j, *point, k)))
        x, y = j["at"][0] * k, j["at"][1] * k
        c, s = math.cos(a), math.sin(a)
        m = (
            np.array([[c, -s, x - c * x + s * y], [s, c, y - s * x - c * y], [0, 0, 1]])
            @ m
        )
        name = j["of"]
    return m


class Bender:
    """A drawing cut at its joints once, put together again on every frame."""

    def __init__(self, pic, joints, k):
        import cv2
        import numpy as np
        from scipy.ndimage import distance_transform_edt

        self.joints = {
            n: {
                **j,
                "at": [v * k for v in j["at"]],
                "to": [v * k for v in j["to"]],
                "width": j["width"] * k,
            }
            for n, j in joints.items()
        }
        h, w = pic.shape[:2]
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)

        def inside(corners):
            m = np.zeros((h, w), np.uint8)
            cv2.fillPoly(m, [np.int32(np.round(np.array(corners) * k))], 1)
            return m > 0

        near, core, strip, ahead, within = {}, {}, {}, {}, {}
        for n, j in self.joints.items():
            (ax, ay), (bx, by) = j["at"], j["to"]
            long = math.hypot(bx - ax, by - ay)
            dx, dy = (bx - ax) / long, (by - ay) / long
            along, off = (
                (x - ax) * dx + (y - ay) * dy,
                np.abs((y - ay) * dx - (x - ax) * dy),
            )
            r = max(1.0, j["soft"] * j["width"])
            if "area" in j:
                mine = inside(j["area"])
            else:  # a strip with a round end
                past = np.maximum(0, along - long)
                mine = off**2 + past**2 <= (j["width"] / 2) ** 2
            strip[n], ahead[n], within[n] = mine, along, r
        for n in sorted(joints, key=lambda n: -len(list(self.line(n)))):
            if up := self.joints[n][
                "of"
            ]:  # an elbow, up to where the forearm begins, is the arm's
                strip[up] = strip[up] | (strip[n] & (ahead[n] <= within[n]))
        for n in joints:
            near[n], core[n] = (
                strip[n] & (ahead[n] > -within[n]),
                strip[n] & (ahead[n] > 0),
            )
        kids = {n: [] for n in joints}
        for n, j in self.joints.items():
            up = j["of"]
            while up is not None:
                kids[up].append(n)
                up = self.joints[up]["of"]

        def soft(mask):  # an edge that is not a staircase
            return cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 0.7)[..., None]

        def without(mask, names):
            for n in names:
                mask = mask & ~core[n]
            return mask

        solid = pic[..., 3] > 0.5

        def hidden(mask, over):
            """What the limbs over a layer covered, painted in from the colours around: as far as
            `fill` says, or (true) where the outline closes over it by itself."""
            under = None
            for n in over:
                j = self.joints[n]
                if not j["fill"]:
                    continue
                if j["fill"] is True:
                    size = max(3, round(j["width"])) | 1
                    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
                    rest = np.pad((mask & solid).astype(np.uint8), size)
                    shape = (
                        cv2.morphologyEx(rest, cv2.MORPH_CLOSE, disk)[
                            size:-size, size:-size
                        ]
                        > 0
                    )
                else:
                    shape = inside(j["fill"])
                hole = shape & ~(mask & solid)
                if not hole.any():
                    continue
                # outside the shape nothing is known: the nearest drawn colour stands in for it
                near_ = distance_transform_edt(
                    ~(mask & solid), return_distances=False, return_indices=True
                )
                rgb = pic[near_[0], near_[1], :3]
                rgb = np.where(hole[..., None], cv2.GaussianBlur(rgb, (0, 0), 3), rgb)
                paint = np.dstack([rgb, np.ones((h, w), np.float32)]) * soft(hole)
                under = paint if under is None else paint * (1 - under[..., 3:]) + under
            return under

        full = np.ones((h, w), bool)
        top = [n for n, j in self.joints.items() if j["of"] is None]
        mask = without(full, joints)
        self.shape = (h, w)
        # what of the drawing is whose: (its left and top, its share of each pixel, what is under that)
        self.cuts = {None: (0, 0, soft(mask), hidden(mask, top))}
        self.under = [n for n, j in self.joints.items() if j["under"]]
        self.over = [n for n, j in self.joints.items() if not j["under"]]
        self.spots, self.turns = {}, {}
        for n in joints:
            mask = without(near[n], kids[n])
            if not (mask & (pic[..., 3] > 0)).any():
                fail(f"joints.{n}: nothing is drawn along it")
            wide = cv2.dilate(mask.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
            under = hidden(mask, [x for x, j in self.joints.items() if j["of"] == n])
            if under is not None:
                wide |= under[..., 3] > 0
            ys, xs = np.nonzero(wide)
            box = slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1)
            self.cuts[n] = (int(xs.min()), int(ys.min()), soft(mask)[box].copy(),
                            None if under is None else under[box].copy())  # fmt: skip
            self.spots[n] = (xs.astype(np.float32), ys.astype(np.float32))
            self.turns[n] = {
                m: share(self.joints[m], *self.spots[n]) for m in self.line(n)
            }
        self.layers = {n: self.layer(n, pic) for n in self.cuts}
        reach = max(
            math.dist(j["at"], j["to"]) + j["width"] for j in self.joints.values()
        )
        chain = max(
            sum(
                math.dist(self.joints[a]["at"], self.joints[a]["to"])
                for a in self.line(n)
            )
            for n in joints
        )
        self.pad = math.ceil(max(reach, chain) * 1.1)

    def line(self, name):
        while name is not None:
            yield name
            name = self.joints[name]["of"]

    def layer(self, name, pic):
        x, y, mask, under = self.cuts[name]
        own = pic[y : y + mask.shape[0], x : x + mask.shape[1]] * mask
        return own if under is None else own + under * (1 - own[..., 3:])

    def draw(self, angles, pic=None):
        """(the drawing bent, how many pixels were added on each side). pic: the same drawing with
        another face; it is cut as the first one was."""
        import cv2
        import numpy as np

        pad = self.pad
        h, w = (v + 2 * pad for v in self.shape)
        layers = (
            self.layers if pic is None else {n: self.layer(n, pic) for n in self.cuts}
        )
        done = np.zeros((h, w, 4), np.float32)

        def lay(pic, y=0, x=0):
            part = done[y : y + pic.shape[0], x : x + pic.shape[1]]
            part *= 1 - pic[..., 3:]
            part += pic

        def limb(name):
            pic, (xs, ys) = layers[name], self.spots[name]
            p = np.stack([xs, ys], -1)
            for n in self.line(name):
                if angles.get(n):
                    p = turned(p, self.joints[n]["at"], angles[n] * self.turns[name][n])
            p += pad
            x0, y0 = np.floor(p.min(0)).astype(int) - 2
            x1, y1 = np.ceil(p.max(0)).astype(int) + 3
            x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
            W, H = x1 - x0, y1 - y0
            if W < 2 or H < 2:
                return
            q = p - [x0, y0]
            i = np.floor(q).astype(np.int64)
            t = q - i
            weight, mx, my = (np.zeros(W * H) for _ in range(3))
            for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
                k = (t[:, 0] if a else 1 - t[:, 0]) * (t[:, 1] if b else 1 - t[:, 1])
                u, v = i[:, 0] + a, i[:, 1] + b
                ok = (u >= 0) & (v >= 0) & (u < W) & (v < H)
                at = v[ok] * W + u[ok]
                weight += np.bincount(at, k[ok], W * H)
                mx += np.bincount(at, k[ok] * xs[ok], W * H)
                my += np.bincount(at, k[ok] * ys[ok], W * H)
            some = np.stack([weight, mx, my], -1).reshape(H, W, 3).astype(np.float32)
            # the outside of a bend is stretched: the gaps between its pixels take their neighbours
            for size in (3, 5, 9):
                gap = some[..., 0] < 0.05
                if not gap.any():
                    break
                near = cv2.blur(some, (size, size))
                some[gap] = near[gap]
            good = some[..., 0] > 1e-4
            at = np.where(
                good[..., None], some[..., 1:] / np.maximum(some[..., :1], 1e-4), -10
            ).astype(np.float32)
            left, top = self.cuts[name][:2]
            lay(cv2.remap(pic, at[..., 0] - left, at[..., 1] - top, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                          borderValue=(0, 0, 0, 0)), y0, x0)  # fmt: skip

        for n in self.under:
            limb(n)
        lay(layers[None], pad, pad)
        for n in self.over:
            limb(n)
        return done, pad


# ---------- faces ----------


def bump(d):
    """1 in the middle, 0 from 1 on, soft."""
    import numpy as np

    t = np.clip(1 - np.abs(d), 0, 1)
    return t * t * (3 - 2 * t)


def near_skin(pic, face):
    """1 where the drawing has the colour of the skin."""
    import numpy as np

    skin = pic[..., :3] / np.maximum(pic[..., 3:], 1e-3)
    far = np.abs(skin - np.float32(face["skin"]) / 255).max(-1)
    return np.clip(1.6 - far / 0.13, 0, 1).astype(np.float32)


def draw_face(pic, face, x, k, sec=0.0):
    """The drawing (colour multiplied by alpha) with its face as the factors x say."""
    import cv2
    import numpy as np

    if all(abs(x[n] - v) < 1e-3 for n, v in usual().items()):
        return pic
    h, w = pic.shape[:2]
    spots = [p[:2] for p in [*face["eyes"], *face["brows"]]] + (
        [face["mouth"][:2]] if "mouth" in face else []
    )
    size = (
        max(p[2] for p in [*face["eyes"], *face["brows"], face.get("mouth", [0, 0, 1])])
        * k
    )
    cx, cy = np.mean(spots, 0) * k
    r = max(math.dist(p, np.mean(spots, 0)) for p in spots) * k + 3 * size
    x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
    x1, y1 = min(w, int(cx + r) + 1), min(h, int(cy + r) + 1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return pic
    a = math.radians(face["tilt"])
    c, s = math.cos(a), math.sin(a)
    gy, gx = np.mgrid[y0:y1, x0:x1].astype(np.float32)

    def about(p):
        """Pixels from a place, along the face and down it."""
        dx, dy = at[0] - p[0] * k, at[1] - p[1] * k
        return c * dx + s * dy, -s * dx + c * dy

    def look_back(along, down):
        """Each pixel takes its colour from further along the face and down it, after what is done."""
        at[0], at[1] = at[0] + c * along - s * down, at[1] + s * along + c * down

    at, lids = [gx, gy], []
    eyes = [
        (e, "l" if len(face["eyes"]) == 1 or i == 0 else "r")
        for i, e in enumerate(face["eyes"])
    ]
    brows = [
        (b, "l" if len(face["brows"]) == 1 or i == 0 else "r")
        for i, b in enumerate(face["brows"])
    ]
    for b, side in brows:
        u, v = about(b)
        W = b[2] * k
        out = np.clip(u / (W / 2), -1.3, 1.3) * (
            -1 if side == "l" else 1
        )  # -1 by the nose, 1 outside
        lift = x[f"brow_{side}"] * 0.24 * W + x[f"brow_tilt_{side}"] * 0.2 * W * out
        lift = lift * bump(np.maximum(0, np.abs(u) / (W / 2) - 0.75) / 0.9)
        under = min(
            [W * 0.62]
            + [
                math.dist(e[:2], b[:2]) * k - e[3] * k * 0.5
                for e, x_ in eyes
                if x_ == side
            ]
        )
        half = (
            W * 0.1
        )  # of the brow's own height: it moves whole, what is above and below gives way
        under = max(under, half + 2)
        lift = np.clip(
            lift, -(under - half) * 0.8, max(half * 0.6, (under - half) * 1.2)
        )
        far = W * 0.75 + np.abs(lift)
        up = -far + (v + far) * (far - half) / np.maximum(far - lift - half, 1e-3)
        down = half + (v + lift - half) * (under - half) / (under + lift - half)
        back = np.where(v < -lift - half, up, np.where(v < half - lift, v + lift, down))
        look_back(0, np.where((v > -far) & (v < under), back - v, 0))
    for e, side in eyes:
        u, v = about(e)
        W, H, open_ = e[2] * k, e[3] * k, x[f"eyes_{side}"]
        open_ = min(
            open_, 1 + (open_ - 1) * 0.5
        )  # a wide eye is a little taller, not stretched
        across = np.clip(1.35 - np.abs(u) / (W / 2) * 0.75, 0, 1)
        across = across * across * (3 - 2 * across)
        # the upper lid comes down over the eye, the lower one a little up
        low, top = H * 0.5, -H * 0.5
        lid = low - (low - top) * max(0.1, open_)
        over = [
            math.dist(e[:2], b[:2]) * k - H / 2 - b[2] * k * 0.1
            for b, x_ in brows
            if x_ == side
        ]
        lash = H * 0.16  # drawn above the eye's own edge: it comes along whole
        above = (
            top - lash - max(1.5, min([H * 0.9, *(g * 0.6 for g in over)]))
        )  # not into the brow
        lid = max(lid, above + lash + 1)
        back = np.interp(
            v,
            [above, lid - lash, min(lid, low - 1), low, low + H],
            [above, top - lash, top, low, low + H],
        ).astype(np.float32)
        look_back(0, np.where((v > above) & (v < low + H), back - v, 0) * across)
        drop = lid - top
        if drop > 1:  # what the lid uncovers as it comes down is the lid itself
            soft = max(1.0, lash * 0.6)
            m = np.clip((v - top) / (2 * soft) + 0.5, 0, 1) * np.clip(
                (lid - lash * 1.3 - v) / soft, 0, 1
            )
            lids.append(
                (
                    m
                    * np.clip((0.5 - np.abs(u) / W) / 0.14, 0, 1)
                    * min(1, drop / (2 * soft)),
                    e,
                    side,
                )
            )
        u, v = about(e)
        inside = bump(u / (W * 0.62)) * bump(v / (H * 0.75))
        look_back(-x["look_x"] * W * 0.16 * inside, x["look_y"] * H * 0.16 * inside)
    if "mouth" in face:
        u, v = about(face["mouth"])
        W = face["mouth"][2] * k
        t = np.clip(np.abs(u) / (W / 2), 0, 1.4)
        lift = x["smile"] * 0.24 * W * (t * t - 0.3)
        look_back(-x["mouth_wide"] * 0.12 * u * bump(u / W) * bump(v / (W * 0.75)),
                  lift * bump(np.maximum(0, np.abs(u) / (W / 2) - 1) / 0.9) * bump(v / (W * 0.75)))  # fmt: skip
    out = pic.copy()
    part = cv2.remap(
        pic,
        *(v.astype(np.float32) for v in at),
        cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    part = np.clip(part, 0, 1)
    part[..., :3] = np.minimum(part[..., :3], part[..., 3:])

    def lay(mask, rgb):
        m = (
            np.clip(mask, 0, 1)[..., None] * part[..., 3:]
        )  # only where something is drawn
        part[..., :3] = part[..., :3] * (1 - m) + np.float32(rgb) / 255 * m

    def curve(points, wide, closed=False):
        """A line, or a filled shape, through points along and down from the face's own place."""
        big = 4
        m = np.zeros((part.shape[0], part.shape[1]), np.uint8)
        dots = np.array([[c * p - s * q - x0, s * p + c * q - y0] for p, q in points])
        dots = np.int32(np.round(dots * 2**big))
        if closed:
            cv2.fillPoly(m, [dots], 255, cv2.LINE_AA, big)
        else:
            cv2.polylines(m, [dots], False, 255, max(1, round(wide)), cv2.LINE_AA, big)
        return m.astype(np.float32) / 255

    def own(
        p, points
    ):  # points from a place, as points from the picture's corner along the face
        px, py = p[0] * k, p[1] * k
        ox, oy = c * px + s * py, -s * px + c * py
        return [(ox + a, oy + b) for a, b in points]

    at = [gx, gy]  # from here on things are drawn where they are
    skins = {}
    for e, side in eyes:  # the skin around an eye is often in the shade of the hair
        u, v = about(e)
        near = (np.abs(u) < e[2] * k * 0.6) & (
            np.abs(v + e[3] * k * 0.6) < e[3] * k * 0.5
        )
        rgb = pic[y0:y1, x0:x1][near & (pic[y0:y1, x0:x1, 3] > 0.9)][:, :3] * 255
        rgb = rgb[np.abs(rgb - np.float32(face["skin"])).max(-1) < 80]
        skins[side] = np.median(rgb, 0) if len(rgb) > 8 else face["skin"]
    for m, _e, side in lids:
        lay(m, skins[side])
    ramp = np.linspace(-1, 1, 25)
    for e, side in eyes:
        W, H = e[2] * k, e[3] * k
        shut = np.clip((0.22 - x[f"eyes_{side}"]) / 0.12, 0, 1)
        if shut > 0:
            u, v = about(e)
            lay(
                np.clip(
                    (1 - np.hypot(u / (W * 0.62), (v - H * 0.2) / (H * 0.42))) / 0.25,
                    0,
                    1,
                )
                * shut,
                skins[side],
            )
            bow = 0.20 * (1 if x["smile"] < 0.55 else -1.1)  # a happy eye shuts upwards
            line = [(t * W * 0.52, H * 0.32 + bow * H * (1 - t * t)) for t in ramp]
            lay(curve(own(e, line), W * 0.075) * shut, face["line"])
    if "mouth" in face and x["mouth"] > 0.04:
        W = face["mouth"][2] * k
        wide = W * (0.44 + 0.16 * x["mouth_wide"]) * (0.8 + 0.2 * x["mouth"])
        tall, corner = W * 0.55 * x["mouth"], -x["smile"] * 0.12 * W
        grow = min(1.0, x["mouth"] / 0.12)
        u, v = about(face["mouth"])
        cover = np.hypot(u / (W * 0.66), (v - tall * 0.3) / (W * 0.2 + tall * 0.75))
        chin = cv2.morphologyEx(
            near_skin(part, face),
            cv2.MORPH_CLOSE,
            np.ones((max(3, round(W * 0.2)),) * 2, np.uint8),
        )
        lay(
            np.clip((1 - cover) / 0.3, 0, 1) * grow * chin, face["skin"]
        )  # not past the edge of the face
        flat = 0.35 + 0.35 * max(0, x["smile"])  # a laughing mouth is flat above
        up = [
            (t * wide, corner * t * t - tall * (1 - flat) * 0.5 * (1 - t * t) ** 0.5)
            for t in ramp
        ]
        down = [
            (t * wide, corner * t * t + tall * (0.5 + flat * 0.5) * (1 - t * t) ** 0.5)
            for t in ramp[::-1]
        ]
        hole = curve(own(face["mouth"], up + down), 0, closed=True) * grow
        lay(hole, face["inside"])
        tongue = [(t * wide * 0.7, tall * (0.62 + flat * 0.4) + tall * 0.32 * math.sin(q))
                  for q in np.linspace(0, 2 * math.pi, 30) for t in (math.cos(q),)]  # fmt: skip
        pink = np.float32(face["inside"]) * 0.45 + np.float32([242, 140, 140]) * 0.55
        lay(np.minimum(curve(own(face["mouth"], tongue), 0, closed=True), hole), pink)
        lay(
            curve(own(face["mouth"], [*up, *down, up[0]]), W * 0.045) * grow,
            face["line"],
        )
    like = near_skin(part, face)
    for e, side in eyes:
        W, H = e[2] * k, e[3] * k
        u, v = about(e)
        out_ = -1 if side == "l" else 1
        if x["blush"]:  # on the skin only, not on hair over the cheek
            m = np.exp(
                -(((u - out_ * W * 0.1) / (W * 0.42)) ** 2)
                - ((v - H * 1.35) / (H * 0.42)) ** 2
            )
            lay(m * 0.55 * x["blush"] * like, (240, 110, 110))
        if x["tears"]:
            long = H * (0.5 + 2.6 * x["tears"])
            mid = out_ * W * 0.12 + W * 0.02 * np.sin(v / (H * 0.5))
            run = np.clip((W * 0.085 - np.abs(u - mid)) / (W * 0.03), 0, 1)
            run *= np.clip((v - H * 0.45) / (H * 0.1), 0, 1) * np.clip(
                (H * 0.45 + long - v) / (H * 0.3), 0, 1
            )
            glint = 0.65 + 0.2 * np.sin(v / (H * 0.35) - sec * 9)  # it runs down
            lay(run * glint, (190, 226, 250))
    if x["sweat"] and eyes:
        e, side = eyes[-1]
        W, out_ = e[2] * k, -1 if side == "l" else 1
        q = np.linspace(0, 2 * math.pi, 40)
        slide = W * 0.25 * ((sec * 0.6) % 1)
        drop = [(out_ * W * 0.72 + W * 0.13 * math.sin(t) * math.sin(t / 2) ** 1.5,
                 -W * 0.35 + slide - W * 0.2 * math.cos(t)) for t in q]  # fmt: skip
        full = curve(own(e, drop), 0, closed=True) * x["sweat"]
        lay(full * 0.85, (196, 228, 248))
        lay(curve(own(e, drop), W * 0.03) * x["sweat"], (96, 140, 180))
    out[y0:y1, x0:x1] = part
    return out


def mood_sheet(pic, face):
    """Every mood of a face, side by side, to choose from (8-bit RGB)."""
    import cv2
    import numpy as np

    spots = [p[:2] for p in [*face["eyes"], *face["brows"]]] + (
        [face["mouth"][:2]] if "mouth" in face else []
    )
    size = max(
        p[2] for p in [*face["eyes"], *face["brows"], face.get("mouth", [0, 0, 1])]
    )
    mid = np.mean(spots, 0)
    r = max(math.dist(p, mid) for p in spots) + 2.2 * size
    h, w = pic.shape[:2]
    x0, y0, x1, y1 = (
        int(v)
        for v in (
            max(0, mid[0] - r),
            max(0, mid[1] - r),
            min(w, mid[0] + r),
            min(h, mid[1] + r),
        )
    )
    multiplied = pic.copy()
    multiplied[..., :3] *= pic[..., 3:]
    cells = []
    for name in MOODS:
        x = mood_at([[0, name]], 0, 0, 1)
        done = draw_face(multiplied, face, x, 1.0)[y0:y1, x0:x1]
        done = done[..., :3] + (1 - done[..., 3:]) * 0.93
        cell = cv2.resize(
            done,
            (320, round(320 * (y1 - y0) / max(1, x1 - x0))),
            interpolation=cv2.INTER_AREA,
        )
        cell = np.vstack([cell, np.ones((34, 320, 3), np.float32)])
        cell = (np.clip(cell, 0, 1) * 255).astype(np.uint8)
        cv2.putText(
            cell,
            name,
            (10, cell.shape[0] - 11),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (25, 25, 25),
            2,
            cv2.LINE_AA,
        )
        cells.append(cell)
    rows = [np.hstack(cells[i : i + 4]) for i in range(0, len(cells), 4)]
    return np.vstack(rows)
