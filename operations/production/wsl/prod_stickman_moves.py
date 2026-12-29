"""How the stickman of prod ai stickman moves: plain numbers, no Blender (prod_stickman_blend.py
puts them on the body, prod_stickman_test.py checks them).

pose(acts, t, length) is the body at t seconds. Points are [forward, left, up] in metres from the
spot the character stands on; angles are radians. A new act fades in over FADE seconds."""

import math

FADE = 0.25
HIP, STAND = 0.82, [[0.02, 0.09, 0.05], [-0.02, -0.09, 0.05]]
SPEED = {"walk": 1.38, "run": 2.6}  # metres a second
HOLDS = ("none", "phone")
MOODS = {  # eye size, brow tilt (+ angry, - sad), brow height, mouth [wide, high]
    "calm": (1.0, 0.0, 0.0, [1.2, 0.2]),
    "happy": (1.0, 0.0, 0.02, [1.5, 0.6]),
    "sad": (0.85, -0.45, 0.02, [0.9, 0.16]),
    "angry": (0.9, 0.45, -0.02, [1.0, 0.2]),
    "worried": (1.1, -0.35, 0.03, [0.8, 0.2]),
    "shocked": (1.5, -0.3, 0.05, [0.75, 1.5]),
}


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def back(t):
    """Ease out that goes a little too far first."""
    t = max(0.0, min(1.0, t)) - 1
    return 1 + 2.7 * t**3 + 1.7 * t**2


def bump(t):
    """0 to 1 and back to 0 as t goes from 0 to 1."""
    return math.sin(max(0.0, min(1.0, t)) * math.pi)


def mix(a, b, k):
    if isinstance(a, list):
        return [mix(x, y, k) for x, y in zip(a, b)]
    return a + (b - a) * k


def body(**more):
    return {
        "hip": HIP, "lean": 0.04, "feet": STAND,
        "hands": [[0.06, 0.2, 0.8], [0.06, -0.2, 0.8]],
        "elbow": 0.0,  # 1: the elbows hang down, for a hand at the chin
        "nod": 0.04, "turn": 0.0, "tilt": 0.0, "stretch": 1.0, "flap": 0.0,
        "eye": 1.0, "brow": 0.0, "brow_up": 0.0, "mouth": [1.0, 1.0],
        **more,
    }  # fmt: skip


def lifted(p, up):
    """The whole body off the ground by up metres."""
    p["hip"] += up
    for k in ("feet", "hands"):
        p[k] = [[a, b, c + up] for a, b, c in p[k]]
    return p


def stride(t, rate, step, lift, lean, hip, swing):
    a0 = t * rate * 2 * math.pi
    feet, hands = [], []
    for k, side in enumerate((1, -1)):
        a = a0 + k * math.pi
        feet.append(
            [step * math.cos(a), 0.07 * side, 0.05 + max(0, -math.sin(a)) * lift]
        )
        s = -math.cos(a)
        hands.append([swing * s, 0.16 * side, 0.86 + 0.13 * abs(s)])
    return body(
        hip=hip - 0.035 * math.cos(2 * a0), lean=lean, feet=feet, hands=hands,
        nod=-0.05 + 0.05 * math.cos(2 * a0 + 0.6), tilt=0.07 * math.sin(a0), flap=0.3 + 0.2 * math.sin(2 * a0),
    )  # fmt: skip


def stand(t):
    b = 0.008 * math.sin(t * 2.2)
    return body(hip=HIP + b, nod=0.04 + b, turn=0.06 * math.sin(t * 0.9))


def walk(t):
    return stride(t, 1.0, 0.34, 0.2, 0.07, 0.80, 0.34)


def run(t):
    p = stride(t, 1.7, 0.42, 0.36, 0.26, 0.79, 0.36)
    return lifted(p, 0.05 * abs(math.sin(t * 1.7 * 2 * math.pi)))


def wave(t):
    k = ease(t / 0.35)
    s = 0.13 * math.sin(t * 11) * k
    return body(hands=[[0.08, mix(0.2, 0.46 + s, k), mix(0.8, 1.7, k)], [0.06, -0.2, 0.8]],
                tilt=0.08 * k, nod=-0.04)  # fmt: skip


def cheer(t):
    beat = (t % 0.62) / 0.62
    k = ease(t / 0.2)
    up = 0.2 * bump((beat - 0.25) / 0.75) if beat > 0.25 else 0.0
    dip = 0.07 * bump(beat / 0.25) if beat < 0.25 else 0.0
    p = body(hands=[[0.05, mix(0.2, 0.43, k) * s, mix(0.8, 1.76, k)] for s in (1, -1)], hip=HIP - dip * k, nod=-0.12 * k,
             stretch=1 - 0.6 * dip + 0.25 * up, flap=2 * up)  # fmt: skip
    return lifted(p, up * k)


def shock(t):
    squash = ease(t / 0.18) - ease((t - 0.2) / 0.08)
    hit = back((t - 0.22) / 0.3) if t > 0.22 else 0.0
    settle = ease((t - 0.7) / 0.4)
    p = body(
        hip=HIP - 0.09 * squash, lean=0.05 - 0.14 * hit, nod=0.05 - 0.1 * hit,
        hands=[[mix(0.05, 0.12, hit), mix(0.2, 0.42, hit) * s, mix(0.8, 1.52, hit)] for s in (1, -1)],
        tilt=0.012 * math.sin(t * 58) * (hit if t > 0.55 else 0),
        stretch=1 - 0.16 * squash + 0.16 * hit * (1 - settle),
    )  # fmt: skip
    return lifted(p, 0.17 * bump((t - 0.22) / 0.42))


def sit(t):
    d = ease((t - 0.1) / 0.5)
    sigh = 0.02 * math.sin(max(t - 1.05, 0) * 3)
    fwd = mix(0.0, 0.52, d)
    return body(
        hip=mix(HIP, 0.27, d) + 0.05 * bump((t - 0.6) / 0.3), lean=mix(0.1, 0.42, d) + sigh,
        feet=[[fwd, 0.12, 0.05], [fwd - 0.05 * d, -0.12, 0.05]],
        hands=[[mix(0.1, 0.46, d), 0.17, mix(0.8, 0.5, d)], [mix(0.1, 0.42, d), -0.17, mix(0.8, 0.48, d)]],
        nod=mix(0.1, 0.38, d) + 2 * sigh, turn=0.1 * math.sin(t * 1.4),
    )  # fmt: skip


def point(t):
    k = back(t / 0.3)
    return body(hands=[[mix(0.06, 0.5, k), mix(0.2, 0.26, k), mix(0.8, 1.3, k)], [0.02, -0.24, 0.92]],
                lean=0.04 + 0.08 * k, nod=-0.02)  # fmt: skip


def think(t):
    k = ease(t / 0.4)
    return body(hands=[[mix(0.06, 0.27, k), mix(0.2, 0.06, k), mix(0.8, 1.33, k)], [mix(0.06, 0.2, k), mix(-0.2, 0.0, k), mix(0.8, 1.02, k)]],
                elbow=k, tilt=0.14 * k + 0.02 * math.sin(t * 2), nod=-0.12 * k, turn=0.2 * k)  # fmt: skip


def talk(t):
    s = math.sin(t * 5.2)
    return body(hands=[[0.27 + 0.05 * s, 0.2, 1.08 + 0.1 * s], [0.25 - 0.05 * s, -0.2, 1.02 - 0.08 * s]],
                nod=0.03 + 0.05 * math.sin(t * 7), tilt=0.04 * math.sin(t * 2.6),
                mouth=[1.0, 0.7 + 1.6 * abs(math.sin(t * 9) * math.cos(t * 3.7))])  # fmt: skip


def lip_track(shapes, fps):
    """[open, wide, on] for each frame. shapes: (open, wide) of the mouth on each frame, open 0 when
    it is shut. on: 1 while there is speech, 0 in a pause, when the face has its mood's mouth again."""
    said = [i for i, (o, _w) in enumerate(shapes) if o > 0]
    out, k = [], 0
    for i in range(len(shapes)):
        near = [shapes[max(0, min(len(shapes) - 1, j))] for j in (i - 1, i, i, i + 1)]
        while k + 1 < len(said) and abs(said[k + 1] - i) <= abs(said[k] - i):
            k += 1
        away = abs(said[k] - i) / fps if said else math.inf
        on = 1 - ease((away - 0.2) / 0.15) if said else 0.0
        out.append([round(sum(s[0] for s in near) / 4, 2), round(sum(s[1] for s in near) / 4, 2), round(on, 2)])  # fmt: skip
    return out


def spoken(mouth, lips):
    """The mouth [wide, high] of a face that says something: a mood keeps some of its width."""
    opened, wide, on = lips
    says = [(1 + 0.35 * wide) * mix(1.0, mouth[0], 0.35), 0.18 + 1.25 * opened]
    return mix(mouth, says, on)


MOVES = {
    f.__name__: f
    for f in (stand, walk, run, wave, cheer, shock, sit, point, think, talk)
}


def one(act, t):
    """One act t seconds after it began, with its mood on the face."""
    p = MOVES[act["move"]](t)
    if act.get("voiced"):  # the voice opens the mouth, not the move
        p["mouth"] = [1.0, 1.0]
    eye, brow, brow_up, mouth = MOODS[act["mood"]]
    k = (
        ease((t - 0.2) / 0.1) if act["move"] == "shock" else 1.0
    )  # the face goes with the jump
    p["eye"] *= mix(1.0, eye, k)
    p["brow"] += brow * k
    p["brow_up"] += brow_up * k
    p["mouth"] = [a * b for a, b in zip(p["mouth"], mix([1.2, 0.25], mouth, k))]
    if act["hold"] == "phone":
        r = ease(t / 0.5) if act.get("first", True) else 1.0
        up = p["feet"][1][2] - 0.05 if act["move"] in ("shock", "cheer") else 0.0
        p["hands"][1] = mix(p["hands"][1], [0.36, -0.24, p["hip"] - up + 0.22 + up], r)
        if act["move"] in ("stand", "think"):
            p["nod"] += 0.24 * r
    return p


def travelled(acts, t):
    """Metres walked by t."""
    total = 0.0
    for i, a in enumerate(acts):
        end = acts[i + 1]["at"] if i + 1 < len(acts) else math.inf
        total += SPEED.get(a["move"], 0.0) * max(0.0, min(t, end) - a["at"])
    return total


def blended(acts, i, t):
    """Act i at t, still fading from whatever the body did before it, a fade of its own included."""
    first = i == 0 or acts[i - 1]["hold"] != acts[i]["hold"]
    since = t - acts[i]["at"]
    p = one({**acts[i], "first": first}, since)
    if i and since < FADE:
        q = blended(acts, i - 1, t)
        k = ease(since / FADE)
        p = {n: mix(q[n], p[n], k) for n in p}
    return p


def pose(acts, t):
    """acts: [{at, move, mood, hold}], the first at 0. A held thing stays in a hand that had it."""
    i = max(k for k, a in enumerate(acts) if a["at"] <= t + 1e-9)
    p = blended(acts, i, t)
    p["go"] = travelled(acts, t)
    p["hold"] = acts[i]["hold"]
    return p
