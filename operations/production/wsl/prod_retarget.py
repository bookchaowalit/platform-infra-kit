"""Motion from one skeleton to another, in plain numpy (prod_mocap.py writes it, prod_scene.py's
motion: puts it on a model).

BVH files in and out, which bone is what (by its name, else by where it is), and the turn each
bone of the target needs. World axes here: z up, a body facing -y has its left hand at +x.
"""

import math
import re

import numpy as np

ROLES = ("hips", "chest", "neck", "head", *(f"{s}_{p}" for s in ("l", "r") for p in (
    "clavicle", "upperarm", "forearm", "hand", "thigh", "shin", "foot", "toe")))  # fmt: skip
LIMBS = ("upperarm", "forearm", "hand", "thigh", "shin")
NEEDED = ("hips", "l_thigh", "l_shin", "r_thigh", "r_shin")


# ---------- rotations ----------


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def axis_turn(axis, angle):
    """The matrix that turns by `angle` about a unit axis."""
    x, y, z = axis
    c, s = math.cos(angle), math.sin(angle)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * (k @ k)


def align(a, b):
    """The shortest turn that takes direction a to direction b."""
    a, b = unit(np.asarray(a, float)), unit(np.asarray(b, float))
    c, v = float(np.clip(a @ b, -1, 1)), np.cross(a, b)
    if c > 1 - 1e-9:
        return np.eye(3)
    if c < -1 + 1e-9:
        other = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
        return axis_turn(unit(np.cross(a, other)), math.pi)
    return axis_turn(unit(v), math.acos(c))


def frame(x, up):
    """Turns whose columns are: x as near as can be, y behind, z along up."""
    z = unit(up)
    y = unit(np.cross(z, x))
    return np.stack([np.cross(y, z), y, z], -1)


def blend(a, b, t):
    """Between two turns."""
    m = a * (1 - t) + b * t
    u, _s, v = np.linalg.svd(m)
    fix = np.eye(3)
    fix[2, 2] = np.sign(np.linalg.det(u @ v))
    return u @ fix @ v


# ---------- BVH ----------


def turn_of(channels, values):
    m, at = np.eye(3), np.zeros(3)
    for c, v in zip(channels, values):
        i = "XYZ".index(c[0].upper())
        if c.lower().endswith("position"):
            at[i] = v
        else:
            m = m @ axis_turn(np.eye(3)[i], math.radians(v))
    return m, at


def read_bvh(text):
    """{"bones": [{name, parent, head, tail}], "fps", "turns": [frame, bone, 3, 3],
    "at": [frame, bone, 3]} (where each bone starts) in the file's units, turned to z up."""
    up = np.array(
        [[1.0, 0, 0], [0, 0, -1], [0, 1, 0]]
    )  # BVH has y up, and faces +z: that is -y here
    words = text.replace("\r", "").split("MOTION")
    if len(words) != 2 or "HIERARCHY" not in words[0]:
        raise ValueError("not a BVH file")
    bones, stack, ends = [], [], {}
    lines = [x.strip() for x in words[0].splitlines() if x.strip()]
    for i, line in enumerate(lines):
        w = line.split()
        if w[0] in ("ROOT", "JOINT"):
            bones.append(
                {
                    "name": " ".join(w[1:]),
                    "parent": stack[-1] if stack else None,
                    "channels": [],
                }
            )
            stack.append(len(bones) - 1)
        elif line.startswith("End"):
            stack.append(None)
        elif w[0] == "OFFSET":
            v = np.array([float(x) for x in w[1:4]])
            if stack[-1] is None:
                ends[stack[-2]] = v
            else:
                bones[stack[-1]]["offset"] = v
        elif w[0] == "CHANNELS":
            bones[stack[-1]]["channels"] = w[2:]
        elif w[0] == "}":
            stack.pop()
        elif w[0] not in ("{", "HIERARCHY"):
            raise ValueError(f"BVH line {i + 1}: {line[:60]}")
    if not bones:
        raise ValueError("the BVH has no joints")
    head = re.search(r"Frames:\s*(\d+)\s*Frame Time:\s*([\d.eE+-]+)", words[1])
    if not head or float(head[2]) <= 0:
        raise ValueError("the BVH does not say its frames")
    size = sum(len(b["channels"]) for b in bones)
    data = np.array(words[1][head.end() :].split(), float)
    if size == 0 or len(data) == 0 or len(data) % size:
        raise ValueError("the BVH's frames do not fit its joints")
    data = data.reshape(-1, size)
    heads = []
    for b in bones:
        heads.append(
            b["offset"] + (heads[b["parent"]] if b["parent"] is not None else 0)
        )
    kids = {
        i: [k for k, b in enumerate(bones) if b["parent"] == i]
        for i in range(len(bones))
    }
    out = []
    for i, b in enumerate(bones):
        if len(kids[i]) == 1:
            tail = heads[kids[i][0]]
        elif kids[i]:
            tail = np.mean([heads[k] for k in kids[i]], 0)
        else:
            tail = heads[i] + ends.get(i, np.array([0, 1e-3, 0]))
        out.append(
            {
                "name": b["name"],
                "parent": b["parent"],
                "head": up @ heads[i],
                "tail": up @ tail,
            }
        )
    turns, places = (
        np.empty((len(data), len(bones), 3, 3)),
        np.empty((len(data), len(bones), 3)),
    )
    for f, row in enumerate(data):
        at = 0
        for i, b in enumerate(bones):
            n = len(b["channels"])
            m, move = turn_of(b["channels"], row[at : at + n])
            at += n
            p, moved = b["parent"], any("osition" in c for c in b["channels"])
            here = move if moved else b["offset"]
            turns[f, i] = m if p is None else turns[f, p] @ m
            places[f, i] = here if p is None else places[f, p] + turns[f, p] @ here
    return {
        "bones": out,
        "fps": 1 / float(head[2]),
        "turns": up @ turns @ up.T,
        "at": places @ up.T,
    }


def write_bvh(bones, turns, root, fps):
    """The text of a BVH: bones as read_bvh gives them (their turns at rest are none), centimetres."""
    down = np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]])
    kids = {
        i: [k for k, b in enumerate(bones) if b["parent"] == i]
        for i in range(len(bones))
    }
    order, lines = [], ["HIERARCHY"]

    def num(v):
        return " ".join(f"{x:.5f}" for x in v)

    def write(i, deep):
        order.append(i)
        pad, b = "\t" * deep, bones[i]
        base = bones[b["parent"]]["head"] if b["parent"] is not None else np.zeros(3)
        lines.extend([f"{pad}{'ROOT' if not deep else 'JOINT'} {b['name']}", f"{pad}{{",
                      f"{pad}\tOFFSET {num(down @ (b['head'] - base) * 100)}"])  # fmt: skip
        move = "6 Xposition Yposition Zposition" if not deep else "3"
        lines.append(f"{pad}\tCHANNELS {move} Zrotation Xrotation Yrotation")
        for k in kids[i]:
            write(k, deep + 1)
        if not kids[i]:
            lines.extend([f"{pad}\tEnd Site", f"{pad}\t{{", f"{pad}\t\tOFFSET {num(down @ (b['tail'] - b['head']) * 100)}",
                          f"{pad}\t}}"])  # fmt: skip
        lines.append(f"{pad}}}")

    write(next(i for i, b in enumerate(bones) if b["parent"] is None), 0)
    lines += ["MOTION", f"Frames: {len(turns)}", f"Frame Time: {1 / fps:.8f}"]
    for f in range(len(turns)):
        row = list(down @ root[f] * 100)
        for i in order:
            p = bones[i]["parent"]
            m = turns[f, i] if p is None else turns[f, p].T @ turns[f, i]
            m = down @ m @ down.T
            x = math.asin(float(np.clip(m[2, 1], -1, 1)))  # m = Rz Rx Ry
            row += [
                math.degrees(a)
                for a in (
                    math.atan2(-m[0, 1], m[1, 1]),
                    x,
                    math.atan2(-m[2, 0], m[2, 2]),
                )
            ]
        lines.append(num(row))
    return "\n".join(lines) + "\n"


# ---------- which bone is what ----------

WORDS = [  # (role, how it is called), the first that fits
    ("toe", r"toe|ball"),
    ("foot", r"foot|ankle"),
    ("shin", r"shin|calf|knee|lower_?leg|leg_?lower"),
    ("thigh", r"thigh|up(per)?_?leg|leg_?up|hip(?!s)"),
    ("clavicle", r"clavicle|collar|shoulder"),
    ("forearm", r"fore_?arm|lower_?arm|elbow|arm_?lower"),
    ("hand", r"hand|wrist"),
    ("upperarm", r"upper_?arm|arm_?upper|arm$|bicep"),
    ("shin", r"leg$"),
]
FINGERS = (
    r"thumb|index|middle|ring|pinky|finger|twist|roll|end$|nub|_ik|ik_|pole|eye|jaw"
)


def by_name(bones):
    """{role: bone} from the names Mixamo, VRM, Unreal, Rokoko, CMU and most others use."""
    got, middle = {}, []
    for i, b in enumerate(bones):
        raw = b["name"].split(":")[-1]
        name = re.sub(r"([a-z])([A-Z])", r"\1_\2", raw).lower()
        name = (
            re.sub(r"[\s.\-]+", "_", name)
            .removeprefix("mixamorig_")
            .removeprefix("j_bip_")
            .removeprefix("bip01_")
        )
        if re.search(FINGERS, name):
            continue
        side = None
        if m := re.search(r"(^|_)(left|right|l|r)(_|$|\d)", name) or re.match(
            r"()(left|right)", name
        ):
            side = m[2][0]
            name = (name[: m.start()] + "_" + name[m.end() :]).strip("_")
        name = re.sub(r"_?\d+$", "", name)
        if side:
            for role, words in WORDS:
                if re.search(words, name):
                    if role == "shin" and f"{side}_thigh" not in got and name == "leg" and not any(
                        re.search(r"up|thigh", x["name"].lower()) for x in bones):  # fmt: skip
                        role = "thigh"
                    got.setdefault(f"{side}_{role}", i)
                    break
        elif re.search(r"^(hips?|pelvis|root_hips?)$", name):
            got.setdefault("hips", i)
        elif re.search(r"head", name):
            got.setdefault("head", i)
        elif re.search(r"neck", name):
            got.setdefault("neck", i)
        elif re.search(r"chest|spine|torso|abdomen", name):
            middle.append(i)
    if middle:  # the highest one the arms or the neck come from
        got["chest"] = max(middle, key=lambda i: bones[i]["head"][2])
        if got["chest"] == got.get("hips") or ("hips" in got and len(middle) == 0):
            got.pop("chest")
    return got


def fingers(bones):
    """{"l_index1": bone ...}: up to three bones a finger, from the hand out, by their names."""
    found = {}
    for i, b in enumerate(bones):
        name = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", b["name"].split(":")[-1]).lower()
        name = re.sub(r"[\s.\-]+", "_", name)
        kind = re.search(r"thumb|index|middle|ring(?![a-z])|pinky|little", name)
        side = re.search(r"(^|_)(left|right|l|r)(_|$)", name)
        if (
            not kind
            or not side
            or re.search(r"tip|end$|nub|twist|ik(_|$)|toe|foot", name)
        ):
            continue
        if "carpal" in name and kind[0] != "thumb":  # in the palm
            continue
        word = "pinky" if kind[0] == "little" else kind[0]
        found.setdefault(f"{side[2][0]}_{word}", []).append(i)
    out = {}
    for name, own in found.items():
        chain = []
        for i in sorted(own, key=lambda i: len(path_up(bones, i))):
            if len(chain) < 3 and (not chain or chain[-1] in path_up(bones, i)):
                chain.append(i)
        out.update({f"{name}{k + 1}": i for k, i in enumerate(chain)})
    return out


def palm_frame(bones, got, name, hand=None):
    """How a finger bone (or the hand) lies at rest: along it, and across the palm to the little
    finger. None without the two fingers that show the palm."""
    s = name[0]
    a, b = got.get(f"{s}_index1"), got.get(f"{s}_pinky1", got.get(f"{s}_ring1"))
    if a is None or b is None:
        return None
    if hand is not None:
        mid = got.get(f"{s}_middle1")
        end = bones[mid]["head"] if mid is not None else (bones[a]["head"] + bones[b]["head"]) / 2  # fmt: skip
        along = end - bones[hand]["head"]
    else:
        then = got.get(f"{name[:-1]}{int(name[-1]) + 1}")
        end = bones[then]["head"] if then is not None else bones[got[name]]["tail"]
        along = end - bones[got[name]]["head"]
    x = unit(along)
    y = bones[b]["head"] - bones[a]["head"]
    y = unit(y - x * (x @ y))
    return np.stack([x, y, np.cross(x, y)], -1)


def path_up(bones, i):
    out = [i]
    while bones[out[-1]]["parent"] is not None:
        out.append(bones[out[-1]]["parent"])
    return out


def by_place(bones):
    """{role: bone} from the shape alone: two legs that reach the floor, two arms, a head."""
    pts = np.array([b["tail"] for b in bones] + [b["head"] for b in bones])
    low, tall = pts[:, 2].min(), max(1e-9, np.ptp(pts[:, 2]))
    leaves = [i for i in range(len(bones)) if not any(b["parent"] == i for b in bones)]
    floor = [i for i in leaves if bones[i]["tail"][2] < low + 0.15 * tall]
    if len(floor) < 2:
        return {}
    ups = {i: path_up(bones, i) for i in leaves}
    # two legs: the two floor ends whose ways up part the highest
    best = None
    for n, a in enumerate(floor):
        for b in floor[n + 1 :]:
            join = next((x for x in ups[a] if x in ups[b]), None)
            if join is None:
                continue
            apart = min(ups[a].index(join), ups[b].index(join))
            if apart >= 2 and (
                best is None or bones[join]["head"][2] > bones[best[2]]["head"][2]
            ):
                best = (a, b, join)
    if best is None:
        return {}
    a, b, hips = best
    got = {"hips": hips}
    legs = [list(reversed(ups[x][: ups[x].index(hips)])) for x in (a, b)]
    high = [i for i in leaves if i not in floor and hips in ups[i]]
    middle = bones[hips]["head"]
    head = max((i for i in high if bones[i]["tail"][2] > middle[2]), default=None,
               key=lambda i: bones[i]["tail"][2] - 1.5 * np.linalg.norm((bones[i]["tail"] - middle)[:2]))  # fmt: skip
    # which way is the side: from one leg to the other
    across = unit(
        ((bones[legs[0][0]]["head"] - bones[legs[1][0]]["head"]) * [1, 1, 0])[None]
    )[0]
    if not np.linalg.norm(across):
        return {}
    front = facing(bones, legs, across)
    left = np.cross(front, [0, 0, -1.0])
    legs.sort(key=lambda c: -float(bones[c[0]]["head"] @ left))
    for s, chain in zip("lr", legs):
        down = [i for i in chain if (bones[i]["tail"] - bones[i]["head"])[2] < -0.5 * np.linalg.norm(
            bones[i]["tail"] - bones[i]["head"])]  # fmt: skip
        if len(down) < 2:
            return {}
        down = sorted(
            down, key=lambda i: -np.linalg.norm(bones[i]["tail"] - bones[i]["head"])
        )[:2]
        thigh, shin = sorted(down, key=chain.index)
        got[f"{s}_thigh"], got[f"{s}_shin"] = thigh, shin
        for role, i in zip(("foot", "toe"), chain[chain.index(shin) + 1 :]):
            got[f"{s}_{role}"] = i
    if head is None:
        return got
    spine = list(reversed(ups[head][: ups[head].index(hips)]))
    arms = {}
    for i in high:
        if i == head:
            continue
        off = float((bones[i]["tail"] - middle) @ left)
        s = "l" if off > 0 else "r"
        if abs(off) > 0.08 * tall and (s not in arms or abs(off) > arms[s][0]):
            arms[s] = (abs(off), i)
    forks = []
    for s, (_off, i) in arms.items():
        fork = next(x for x in ups[i] if x in spine or x == hips)
        chain = list(reversed(ups[i][: ups[i].index(fork)]))
        long = [np.linalg.norm(bones[k]["tail"] - bones[k]["head"]) for k in chain]
        if len(chain) < 2:
            continue
        # the upper arm and the forearm: the two in a row that are the longest together
        k = max(range(len(chain) - 1), key=lambda k: long[k] + long[k + 1])
        got[f"{s}_upperarm"], got[f"{s}_forearm"] = chain[k], chain[k + 1]
        if k:
            got[f"{s}_clavicle"] = chain[k - 1]
        if k + 2 < len(chain):
            got[f"{s}_hand"] = chain[k + 2]
        forks.append(fork)
    chest = next((i for i in reversed(spine) if i in forks), None)
    if chest is not None:
        got["chest"] = chest
    above = spine[spine.index(chest) + 1 :] if chest in spine else spine[1:]
    if above:
        got["head"] = above[-1]
        if len(above) > 1:
            got["neck"] = above[0]
    return got


def facing(bones, legs, across):
    """The way a body looks: where its feet point, else -y."""
    feet = np.zeros(3)
    for chain in legs:
        v = (bones[chain[-1]]["tail"] - bones[chain[-1]]["head"]) * [1, 1, 0]
        whole = np.linalg.norm(bones[chain[-1]]["tail"] - bones[chain[-1]]["head"])
        if np.linalg.norm(v) > 0.5 * whole > 0:
            feet += unit(v[None])[0]
    way = np.cross(across, [0, 0, 1.0])
    ref = feet if np.linalg.norm(feet) > 0.5 else np.array([0, -1.0, 0])
    return way if way @ ref >= 0 else -way


def roles(bones):
    """({role: bone}, the way the body looks). Names first; a skeleton without them by its shape."""
    got = by_name(bones)
    if any(r not in got for r in NEEDED):
        got = by_place(bones)
    if any(r not in got for r in NEEDED):
        raise ValueError("the skeleton has no hips with two legs of two bones each")
    left = (bones[got["l_thigh"]]["head"] - bones[got["r_thigh"]]["head"]) * [1, 1, 0]
    return got, np.cross(unit(left[None])[0], [0, 0, 1.0])


# ---------- from one to the other ----------


def reach(bones, got, role):
    """A limb's direction at rest: to the next part of it, else its own bone's."""
    s, p = role.split("_")
    then = {
        "upperarm": "forearm",
        "forearm": "hand",
        "thigh": "shin",
        "shin": "foot",
    }.get(p)
    b = bones[got[role]]
    end = (
        bones[got[f"{s}_{then}"]]["head"]
        if then and f"{s}_{then}" in got
        else b["tail"]
    )
    return end - b["head"]


def leg(bones, got):
    out = 0
    for s in "lr":
        end = (
            bones[got[f"{s}_foot"]]["head"]
            if f"{s}_foot" in got
            else bones[got[f"{s}_shin"]]["tail"]
        )
        knee = bones[got[f"{s}_shin"]]["head"]
        out += np.linalg.norm(knee - bones[got[f"{s}_thigh"]]["head"]) + np.linalg.norm(
            end - knee
        )
    return out / 2


def hips_rest(source, hips):
    """How high the hips are when the source stands, in the numbers its motion uses: as the skeleton
    is drawn, or over the floor (files drawn with the hips at 0 often do that). The motion
    says which."""
    bones = source["bones"]
    drawn = bones[hips]["head"][2]
    tall = drawn - min(min(b["head"][2], b["tail"][2]) for b in bones)
    if (
        drawn <= tall / 2
    ):  # drawn with the hips at 0: whether the motion ever stands up from there
        return tall if source["at"][:, hips, 2].max() > tall / 2 else drawn
    first = source["at"][0, hips, 2]
    return drawn if abs(first - drawn) <= abs(first - tall) else tall


def retarget(source, target, times):
    """What each target bone is turned by from its rest, in the world: ([time, bone, 3, 3], where
    the hips go from their rest [time, 3], {role: target bone name}, the
    fingers that turn too). source: read_bvh's; target:
    bones like its; times in seconds."""
    sg, sf = roles(source["bones"])
    tg, tf = roles(target)
    yaw = axis_turn(
        np.array([0, 0, 1.0]), math.atan2(*tf[1::-1]) - math.atan2(*sf[1::-1])
    )
    sb, turns = source["bones"], source["turns"]
    last = len(turns) - 1
    size = leg(target, tg) / leg(sb, sg)
    role_of = {}
    for r in ROLES:
        if r in tg:
            role_of.setdefault(tg[r], r)

    def source_role(r):
        if r in sg:
            return sg[r]
        near = {"neck": "chest", "head": "neck", "chest": "hips"}.get(r)
        if near is None:
            s, p = r.split("_")
            near = {"clavicle": "chest", "upperarm": f"{s}_clavicle", "forearm": f"{s}_upperarm", "hand": f"{s}_forearm",
                    "foot": f"{s}_shin", "toe": f"{s}_foot"}.get(p, "hips")  # fmt: skip
        return source_role(near)

    first = {}  # the target's limbs as the source holds them at rest (a T against an A)
    for i, r in role_of.items():
        part = r.split("_")[-1]
        first[i] = np.eye(3)
        if part in LIMBS and r in sg:
            if part == "hand":
                fore = tg.get(r.replace("hand", "forearm"))
                first[i] = first.get(fore, np.eye(3))
            else:
                first[i] = align(reach(target, tg, r), yaw @ reach(sb, sg, r))
    order = sorted(range(len(target)), key=lambda i: len(path_up(target, i)))
    # limbs that hang from others need theirs first
    for i in order:
        r = role_of.get(i)
        if r and r.endswith("hand"):
            first[i] = first.get(tg.get(r.replace("hand", "forearm")), np.eye(3))
    s_fingers, t_fingers = fingers(sb), fingers(target)
    finger = {}  # the target's finger bone -> the source's
    for name, i in t_fingers.items():
        frames = palm_frame(target, t_fingers, name), palm_frame(sb, s_fingers, name) if name in s_fingers else None  # fmt: skip
        if i not in role_of and not any(m is None for m in frames):
            finger[i] = s_fingers[name]
            first[i] = yaw @ frames[1] @ frames[0].T
    for s in "lr":  # with fingers on both, the palm is known too
        hand = f"{s}_hand"
        if hand in tg and hand in sg:
            frames = palm_frame(target, t_fingers, hand, tg[hand]), palm_frame(sb, s_fingers, hand, sg[hand])  # fmt: skip
            if not any(m is None for m in frames):
                first[tg[hand]] = yaw @ frames[1] @ frames[0].T
    hips, chest = tg["hips"], tg.get("chest")
    between = []
    if chest is not None:
        up = path_up(target, chest)
        if hips in up:
            between = list(reversed(up[1 : up.index(hips)]))
    out = np.empty((len(times), len(target), 3, 3))
    move = np.empty((len(times), 3))
    root = source["at"][:, sg["hips"]]
    start = root[0] * [1, 1, 0]
    rest = np.array([0, 0, hips_rest(source, sg["hips"])])
    for n, t in enumerate(times):
        x = min(max(t * source["fps"], 0), last)
        a, b, k = int(x), min(int(x) + 1, last), x - int(x)

        def now(j, a=a, b=b, k=k):
            m = turns[a, j] if k < 1e-6 else blend(turns[a, j], turns[b, j], k)
            return yaw @ m @ yaw.T

        for i in order:
            p = target[i]["parent"]
            if i in role_of:
                out[n, i] = now(source_role(role_of[i])) @ first[i]
            elif i in finger:
                out[n, i] = now(finger[i]) @ first[i]
            elif i in between:
                out[n, i] = blend(
                    now(sg["hips"]),
                    now(source_role("chest")),
                    (between.index(i) + 1) / (len(between) + 1),
                )
            else:
                out[n, i] = out[n, p] if p is not None else np.eye(3)
        move[n] = yaw @ (root[a] * (1 - k) + root[b] * k - start - rest) * size
    names = {r: target[i]["name"] for i, r in role_of.items()}
    names |= {r: target[i]["name"] for r, i in t_fingers.items() if i in finger}
    return out, move, names
