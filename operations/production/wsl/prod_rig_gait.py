"""Walking and running for any skeleton prod rig made (used by prod_rig_blend.py).

UniRig names its bones bone_0, bone_1 ...: nothing says which is a leg. So the
skeleton is split into chains (runs of bones with one child each, from a fork
to a tip), and the chains read from their shape:

  legs   chains whose tip reaches the floor (within 15% of the height)
  head   with four or more legs, the other chain that moves the most of the
         mesh (a tail can stand higher than the head, but it is thin);
         otherwise the other chain whose tip is highest
  arms   (two legs only) other chains starting in the upper body, off to a side
  tails  other chains starting behind the body

Forward is FACE= when given, else the way the feet point, else away from the
tail, else towards the head, else the file's own front (prod_rig.py works it
out: +Y in Blender for prod model3d files, -Y for other glTF). Legs step in turn: two legs left, right; four or more in
the order a dog walks (back left, front left, back right, front right), or
diagonal pairs when running. The model walks on the spot: the clip loops, and
game engines move the character themselves.
"""

import math

from mathutils import Quaternion, Vector

# FACE= turns the file's front by this many degrees (left: anticlockwise from above)
FACES = {"front": 0, "back": 180, "left": 90, "right": -90}


def facing(front, face):
    """The file's front turned as FACE= says."""
    a = math.radians(FACES[face])
    return Vector(
        (
            front.x * math.cos(a) - front.y * math.sin(a),
            front.x * math.sin(a) + front.y * math.cos(a),
            0,
        )
    )


GAITS = {
    # degrees and fractions of the height; cycles per second
    "walk": {
        "hip": 24,
        "knee": 34,
        "foot": 14,
        "arm": 20,
        "tail": 10,
        "head": 3,
        "bob": 0.012,
        "rate": 0.9,
    },
    "run": {
        "hip": 38,
        "knee": 60,
        "foot": 20,
        "arm": 34,
        "tail": 16,
        "head": 5,
        "bob": 0.035,
        "rate": 1.5,
    },
}


class NoLegs(Exception):
    pass


def chains(arm):
    """Runs of bones from a fork (or the root) to a tip, top first."""
    out = []
    for b in arm.data.bones:
        if b.children:
            continue
        run = [b]
        while (
            run[-1].parent
            and len(run[-1].parent.children) == 1
            and run[-1].parent.parent
        ):
            run.append(run[-1].parent)
        out.append(list(reversed(run)))
    return out


def world(arm, v):
    return arm.matrix_world @ v


def flat(v):
    return Vector((v.x, v.y, 0))


def read(arm, floor, height, front, face="", thick=None):
    """Legs, arms, tails and head of the skeleton, and which way is forward.
    thick(bones) is how thick the body is around the end of those bones."""
    parts = []
    for c in chains(arm):
        root = world(arm, c[0].head_local)
        tip = world(arm, c[-1].tail_local)
        parts.append({"bones": c, "root": root, "tip": tip})
    legs = [p for p in parts if p["tip"].z - floor < 0.15 * height]
    if len(legs) < 2:
        raise NoLegs(f"{len(legs)} chain(s) reach the floor")
    rest = [p for p in parts if p not in legs]
    centre = sum((p["root"] for p in legs), Vector()) / len(legs)
    head = max(rest, key=lambda p: p["tip"].z) if rest else None
    by_thick = bool(thick and rest and len(legs) >= 4)
    if by_thick:
        head = max(rest, key=lambda p: thick(p["bones"]))

    forward = None
    if face:
        forward = facing(front, face)
    if forward is None:
        # the last bone of a leg that lies flat is a foot: it points forward
        feet = Vector()
        for p in legs:
            last = p["bones"][-1]
            v = world(arm, last.tail_local) - world(arm, last.head_local)
            if v.length and abs(v.z) < 0.6 * v.length:
                feet += flat(v).normalized()
        if feet.length > 0.5 * len(legs) * 0.5:
            forward = feet.normalized()
    if forward is None and len(legs) >= 4:
        # four legs: the body runs between the front and back pairs
        pts = [flat(p["root"] - centre) for p in legs]
        xx = sum(p.x * p.x for p in pts)
        yy = sum(p.y * p.y for p in pts)
        xy = sum(p.x * p.y for p in pts)
        ang = 0.5 * math.atan2(2 * xy, xx - yy)
        axis = Vector((math.cos(ang), math.sin(ang), 0))
        ref = head["tip"] if head else None
        tails = [p for p in rest if p is not head]
        if tails and not by_thick:
            back = min(tails, key=lambda p: p["tip"].z)
            ref = centre - (flat(back["root"] - centre))
        if ref is not None and flat(ref - centre).dot(axis) < 0:
            axis = -axis
        forward = axis
    if forward is None and head and flat(head["tip"] - centre).length > 0.05 * height:
        forward = flat(head["tip"] - centre).normalized()
    if forward is None:
        forward = front.copy()
    forward = flat(forward).normalized()
    side = forward.cross(Vector((0, 0, 1))).normalized()  # to the model's right

    for p in legs:
        p["side"] = flat(p["root"] - centre).dot(side)
        p["ahead"] = flat(p["root"] - centre).dot(forward)
    arms, tails = [], []
    for p in rest:
        if p is head:
            continue
        off = flat(p["root"] - centre)
        if (
            len(legs) == 2
            and p["root"].z - floor > 0.45 * height
            and abs(off.dot(side)) > 0.04 * height
        ):
            p["side"] = off.dot(side)
            arms.append(p)
        elif off.dot(forward) < -0.05 * height:
            tails.append(p)
    return {
        "legs": legs,
        "arms": arms,
        "tails": tails,
        "head": head,
        "forward": forward,
        "side": side,
    }


def phases(legs, gait):
    """When in the cycle (0-1) each leg swings forward."""
    if len(legs) == 2:
        return {id(p): (0.0 if p["side"] < 0 else 0.5) for p in legs}
    out = {}
    for p in legs:
        left = p["side"] < 0
        front = p["ahead"] > 0
        if gait == "run":  # trot: diagonal pairs together
            out[id(p)] = 0.0 if left != front else 0.5
        else:  # walk: back left, front left, back right, front right
            out[id(p)] = {
                (True, False): 0.0,
                (True, True): 0.25,
                (False, False): 0.5,
                (False, True): 0.75,
            }[(left, front)]
    return out


def turn(arm, pb, axis, angle):
    """Rotate a pose bone about a world axis (from its rest pose)."""
    m = (arm.matrix_world.to_3x3() @ pb.bone.matrix_local.to_3x3()).inverted()
    local = (m @ axis).normalized()
    pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion(local, angle)


def leg_parts(arm, bones):
    """Hip (the first bone pointing down), knee after it, foot last."""
    hip = 0
    for i, b in enumerate(bones):
        v = world(arm, b.tail_local) - world(arm, b.head_local)
        if v.length and v.z < -0.5 * v.length:
            hip = i
            break
    knee = hip + 1 if hip + 1 < len(bones) else None
    foot = len(bones) - 1 if len(bones) - 1 > (knee or hip) else None
    return hip, knee, foot


def pose(arm, body, gait, t, cycles, strength, height):
    """Pose every moving bone for time t (0-1 over the clip). Returns the body lift."""
    g = GAITS[gait]
    w = 2 * math.pi * cycles * t
    lat = body["side"]  # rotating +angle about it swings a leg forward
    rad = math.radians
    pb = arm.pose.bones
    ph = body["phases"]
    for p in body["legs"]:
        bones = [pb[b.name] for b in p["bones"]]
        hip, knee, foot = p["parts"]
        a = w - 2 * math.pi * ph[id(p)]
        swing = math.sin(a)
        lift = max(
            0.0, math.cos(a)
        )  # the foot is off the floor while it swings forward
        turn(arm, bones[hip], lat, rad(g["hip"]) * strength * swing)
        if knee is not None:
            turn(arm, bones[knee], lat, -rad(g["knee"]) * strength * lift)
        if foot is not None:
            turn(
                arm,
                bones[foot],
                lat,
                -rad(g["foot"]) * strength * (swing * 0.5 - lift * 0.3),
            )
    for p in body["arms"]:
        a = w - 2 * math.pi * (
            0.5 if p["side"] < 0 else 0.0
        )  # opposite to the leg on its side
        turn(arm, pb[p["bones"][0].name], lat, rad(g["arm"]) * strength * math.sin(a))
    up = Vector((0, 0, 1))
    for p in body["tails"]:
        for i, b in enumerate(p["bones"]):
            k = (i + 1) / len(p["bones"])
            turn(
                arm,
                pb[b.name],
                up,
                rad(g["tail"]) * strength * k * math.sin(w - 0.6 * i),
            )
    if body["head"]:
        turn(
            arm,
            pb[body["head"]["bones"][0].name],
            lat,
            -rad(g["head"]) * strength * math.sin(2 * w),
        )
    # the body is highest when a leg passes under it: twice a cycle
    return g["bob"] * height * strength * (0.5 + 0.5 * math.cos(2 * w))


def setup(arm, floor, height, gait, front, face="", thick=None):
    body = read(arm, floor, height, front, face, thick)
    body["phases"] = phases(body["legs"], gait)
    for p in body["legs"]:
        p["parts"] = leg_parts(arm, p["bones"])
    return body


def describe(body):
    n = len(body["legs"])
    kind = {2: "two legs", 4: "four legs"}.get(n, f"{n} legs")
    extra = []
    if body["arms"]:
        extra.append(f"{len(body['arms'])} arm(s)")
    if body["tails"]:
        extra.append(f"{len(body['tails'])} tail(s)")
    f = body["forward"]
    facing = f"facing ({f.x:+.2f}, {f.y:+.2f})"
    return ", ".join([kind, *extra, facing])
