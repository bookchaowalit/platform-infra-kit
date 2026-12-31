"""How the stickman of prod ai stickman moves: plain numbers, no Blender (prod_stickman_blend.py
puts them on the body, prod_stickman_test.py checks them).

pose(acts, t, length) is the body at t seconds. Points are [forward, left, up] in metres from the
spot the character stands on; angles are radians. A new act fades in over FADE seconds."""

import math
from itertools import pairwise

import prod_stickman_feel as feel
import prod_stickman_library as library
import prod_stickman_manner as manner

FADE = 0.25
DIP, REST = 0.15, 0.46  # seconds that a move is prepared, and until it has come to rest
CALM = {"walk", "run", "sleep", "fall", "sit", "type"}  # they have a way of their own to begin  # fmt: skip
LATER = {"hands": 0.38, "hip": 0.3, "lean": 0.3, "feet": 0.3, "sway": 0.34, "flare": 0.38, "nod": 0.2, "turn": 0.2}  # the head leads, the hands come last  # fmt: skip
HIP, STAND = (
    0.89,
    [[0.02, 0.09, 0.05], [-0.02, -0.09, 0.05]],
)  # the knees almost straight
SPEED = {"walk": 1.38, "run": 2.6}  # metres a second
HOLDS = ("none", "phone", "money", "cup", "burger", "bag", "box", "sign",
         "book", "key", "flower", "umbrella", "cane", "gift", "balloon", "microphone", "trophy", "clipboard")  # fmt: skip
BOTH = {
    "box": 0.2,
    "sign": 0.2,
    "burger": 0.1,
    "book": 0.16,
    "gift": 0.15,
    "trophy": 0.13,
}  # carried with two hands: metres from the middle
BUSY = ("type", "drink", "eat")  # moves that leave no two hands for a box or a sign
FX = ("none", "exclaim", "question", "sweat", "tears", "zzz")
FX_OF = {"cry": "tears", "sleep": "zzz"}  # what a move brings along
HOLD_OF = {"drink": "cup", "eat": "burger", "give": "money", "take": "money"}
OWN_HANDS = (
    "type",
    "drink",
    "eat",
    "give",
    "take",
    "sleep",
    "fall",
    "cry",
    "dance",
    *library.OWN_HANDS,
)  # a held thing goes where they go
SEATS = {"type": "desk", "sleep": "bed"}  # furniture a move needs
TAKEN = 0.45  # when a hand that takes something has it
LANDS = 0.42  # when who falls is on the ground
MOODS = {  # eye size, brow tilt (+ angry, - sad), brow height, mouth [wide, high]
    "calm": (1.0, 0.0, 0.0, [1.2, 0.2]),
    "happy": (1.0, 0.0, 0.02, [1.5, 0.6]),
    "sad": (0.85, -0.45, 0.02, [0.9, 0.16]),
    "angry": (0.9, 0.45, -0.02, [1.0, 0.2]),
    "worried": (1.1, -0.35, 0.03, [0.8, 0.2]),
    "shocked": (1.5, -0.3, 0.05, [0.75, 1.5]),
    "sleepy": (0.95, -0.15, 0.0, [0.7, 0.2]),
    "excited": (1.2, 0.0, 0.04, [1.5, 0.9]),
    "scared": (1.3, -0.5, 0.04, [1.1, 0.6]),
    "confused": (1.0, -0.2, 0.03, [0.7, 0.2]),
    "annoyed": (0.9, 0.25, -0.01, [0.9, 0.2]),
    "smug": (0.95, 0.15, 0.02, [1.3, 0.25]),
    "shy": (0.9, -0.3, 0.01, [0.6, 0.2]),
    "bored": (0.95, 0.0, 0.0, [1.0, 0.16]),
    "love": (1.2, -0.1, 0.03, [1.3, 0.5]),
    "evil": (0.9, 0.5, -0.02, [1.5, 0.4]),
}
LIDS = {
    "sleepy": 0.55,
    "annoyed": 0.35,
    "smug": 0.3,
    "bored": 0.45,
}  # how far the eyes are shut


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
        "hands": [[0.06, 0.2, 0.82], [0.06, -0.2, 0.82]],
        "sway": 0.0,  # metres that the hips are over the left foot
        "flare": 0.0,  # 1: the elbows point outward, for hands on the hips
        "elbow_r": 0.0,  # the same for the right one alone
        "elbow": 0.0,  # 1: the elbows hang down, for a hand at the chin
        "nod": 0.04, "turn": 0.0, "tilt": 0.0, "stretch": 1.0, "flap": 0.0,
        "lid": 0.0,  # 1: the eyes are shut
        "tip": 0.0,  # how far a cup is tipped to the mouth
        "side": 0.0,  # 1: turned along the street, for who lies down
        "aim": [0.0, 0.0],  # the camera follows the head: metres forward, metres down
        "fingers": [library.fingers("mitten")] * 2,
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
    """step: metres before and behind the body: 4 * step * rate is the speed, so no foot slides."""
    a0 = t * rate * 2 * math.pi
    feet, hands = [], []
    for k, side in enumerate((1, -1)):
        u = (t * rate + k / 2) % 1
        if u < 0.5:  # on the ground
            x, z = step * (1 - 4 * u), 0.0
        else:  # through the air
            v = 2 * u - 1
            x, z = -step * math.cos(v * math.pi), lift * math.sin(math.pi * v**0.8)
        feet.append([x, 0.07 * side, 0.05 + z])
        s = -math.cos(a0 + k * math.pi - 0.25)  # the arms come a little later
        hands.append([0.04 + swing * s, 0.17 * side, 0.85 + 0.12 * max(0.0, s) + 0.03 * abs(s)])  # fmt: skip
    return body(
        hip=hip - 0.025 * math.cos(2 * a0), lean=lean, feet=feet, hands=hands,
        nod=0.03 * math.cos(2 * a0 + 0.6), tilt=0.04 * math.sin(a0 - 0.4), sway=0.022 * math.sin(a0),
        flap=0.3 + 0.2 * math.sin(2 * a0),
    )  # fmt: skip


def stand(t):
    return body()  # the rest is in mannered()


def walk(t):
    return stride(t, 1.0, SPEED["walk"] / 4, 0.15, 0.05, 0.855, 0.3)


def run(t):
    p = stride(t, 1.7, SPEED["run"] / 6.8, 0.34, 0.24, 0.83, 0.36)
    return lifted(p, 0.05 * abs(math.sin(t * 1.7 * 2 * math.pi)))


def wave(t):
    k = ease(t / 0.35)
    s = 0.13 * math.sin(t * 11) * k
    return body(hands=[[0.08, mix(0.2, 0.46 + s, k), mix(0.8, 1.77, k)], [0.06, -0.2, 0.82]],
                tilt=0.08 * k, nod=-0.04)  # fmt: skip


def cheer(t):
    beat = (t % 0.62) / 0.62
    k = ease(t / 0.2)
    up = 0.2 * bump((beat - 0.25) / 0.75) if beat > 0.25 else 0.0
    dip = 0.07 * bump(beat / 0.25) if beat < 0.25 else 0.0
    p = body(hands=[[0.05, mix(0.2, 0.43, k) * s, mix(0.8, 1.83, k)] for s in (1, -1)], hip=HIP - dip * k, nod=-0.12 * k,
             stretch=1 - 0.6 * dip + 0.25 * up, flap=2 * up)  # fmt: skip
    return lifted(p, up * k)


def shock(t):
    squash = ease(t / 0.18) - ease((t - 0.2) / 0.08)
    hit = back((t - 0.22) / 0.3) if t > 0.22 else 0.0
    settle = ease((t - 0.7) / 0.4)
    p = body(
        hip=HIP - 0.09 * squash, lean=0.05 - 0.14 * hit, nod=0.05 - 0.1 * hit,
        hands=[[mix(0.05, 0.12, hit), mix(0.2, 0.42, hit) * s, mix(0.8, 1.58, hit)] for s in (1, -1)],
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
    return body(hands=[[mix(0.06, 0.5, k), mix(0.2, 0.26, k), mix(0.8, 1.37, k)], [0.02, -0.22, 0.92]],
                lean=0.04 + 0.08 * k, nod=-0.02)  # fmt: skip


def think(t):
    k = ease(t / 0.4)
    return body(hands=[[mix(0.06, 0.27, k), mix(0.2, 0.06, k), mix(0.8, 1.4, k)], [mix(0.06, 0.2, k), mix(-0.2, 0.0, k), mix(0.8, 1.08, k)]],
                elbow=k, tilt=0.14 * k + 0.02 * math.sin(t * 2), nod=-0.12 * k, turn=0.2 * k)  # fmt: skip


def talk(t):
    return body(mouth=[1.0, 0.7 + 1.6 * abs(math.sin(t * 9) * math.cos(t * 3.7))])


def listen(t):
    """Stands, looks at who talks and nods now and then."""
    return body()


def type_(t):
    k = ease(t / 0.3)
    tap = [0.03 * max(0.0, math.sin(t * 17 + a)) for a in (0.0, 2.1)]
    return body(hip=mix(HIP, 0.5, k), lean=mix(0.04, 0.14, k), side=0.35 * k, flare=0.7 * k,
                feet=[[mix(0.02, 0.44, k), 0.1, 0.05], [mix(-0.02, 0.38, k), -0.1, 0.05]],
                hands=[[mix(0.06, 0.43, k), mix(0.2, 0.1, k), 0.8 + 0.02 * k + tap[0]], [mix(0.06, 0.43, k), mix(-0.2, -0.1, k), 0.8 + 0.02 * k + tap[1]]],
                nod=0.04 + 0.14 * k + 0.02 * math.sin(t * 5), turn=0.05 * math.sin(t * 1.3))  # fmt: skip


def to_mouth(t, long, up, down):
    """1 while a hand is at the mouth, again and again: it goes up from second up, down from down."""
    t = t % long
    return ease((t - up) / 0.35) - ease((t - down) / 0.35)


def drink(t):
    r, k = ease(t / 0.3), to_mouth(t, 2.4, 0.3, 1.5)
    return body(hands=[[0.06, 0.2, 0.8], mix(mix([0.06, -0.2, 0.8], [0.34, -0.2, 1.08], r), [0.35, -0.03, 1.48], k)],
                elbow=0.3 * k, tip=k, nod=0.04 - 0.22 * k, lid=0.8 * k)  # fmt: skip


def eat(t):
    r, k = ease(t / 0.3), to_mouth(t, 1.7, 0.25, 0.7)
    chew = 0.0 if k > 0.5 or t < 0.9 else abs(math.sin(t * 11))
    held = [mix([0.06, 0.2 * s, 0.8], [0.34, 0.08 * s, 1.2], r) for s in (1, -1)]
    return body(hands=[mix(h, [0.335, 0.08 * s, 1.48], k) for h, s in zip(held, (1, -1))],
                nod=0.04 + 0.05 * k + 0.03 * chew, mouth=[1.0, 1.0 + 1.6 * bump((k - 0.2) / 0.8) + 0.9 * chew])  # fmt: skip


def give(t):
    k = back(t / 0.35)
    return body(hands=[[0.04, 0.22, 0.82], mix([0.12, -0.2, 0.95], [0.56, -0.16, 1.12], k)],
                lean=0.04 + 0.1 * k, nod=-0.02)  # fmt: skip


def take(t):
    out, back_ = ease(t / 0.4), ease((t - TAKEN - 0.1) / 0.4)
    reach = mix([0.06, -0.2, 0.8], [0.56, -0.12, 1.16], out)
    return body(hands=[[0.04, 0.22, 0.82], mix(reach, [0.36, -0.2, 1.12], back_)],
                lean=0.04 + 0.14 * (out - back_), nod=0.06 + 0.12 * back_)  # fmt: skip


def lying(z, k, **more):
    """On the back, z metres up: k 0 is standing."""
    flat = {"hip": z, "lean": -1.33, "feet": [[0.84, 0.09, z - 0.03], [0.84, -0.09, z - 0.03]],
            "hands": [[-0.12, 0.27, z - 0.02], [-0.12, -0.27, z - 0.02]], "nod": -0.8, "turn": -0.8}  # fmt: skip
    return body(**{**{n: mix(body()[n], v, k) for n, v in flat.items()}, "side": k, "aim": [-0.55 * k, 0.45 * k], **more})  # fmt: skip


def sleep(t):
    b = 0.012 * math.sin(t * 1.9)
    return lying(0.6 + b, 1.0, stretch=1 + b, tilt=0.12, lid=1.0)


def fall(t):
    """A slip: the feet go up in front, then flat on the back with a small bounce."""
    k = max(0.0, min(1.0, t / LANDS)) ** 1.6
    up, hop = bump(t / LANDS), 0.07 * bump((t - LANDS) / 0.22)
    p = lying(0.16, k, stretch=1 - 0.1 * bump((t - LANDS) / 0.2))
    p["feet"] = [[a, b, c + 0.55 * up * (1.0 if b > 0 else 0.75) + hop] for a, b, c in p["feet"]]  # fmt: skip
    p["hands"] = [[a, b * (1 + 0.6 * up), c + 0.6 * up + hop] for a, b, c in p["hands"]]
    p["hip"] += hop
    p["tilt"] = 0.06 * math.sin(t * 9) * ease((t - LANDS) / 0.2) * math.exp(-t)
    return p


def laugh(t):
    k = ease(t / 0.25)
    j = abs(math.sin(t * 13)) * k
    return body(hip=HIP - 0.03 * j, lean=0.04 - 0.16 * k, nod=-0.2 * k + 0.05 * j, stretch=1 - 0.03 * j, lid=0.9 * k,
                hands=[[mix(0.06, 0.18, k), mix(0.2, 0.06, k), mix(0.8, 1.06, k)], [mix(0.06, 0.2, k), mix(-0.2, -0.06, k), mix(0.8, 1.03, k)]],
                mouth=[1 + 0.1 * k, 1 + (0.6 + 0.8 * j) * k])  # fmt: skip


def cry(t):
    """Bent, the fists at the cheeks, and the shoulders go up and down in sobs."""
    k = ease(t / 0.35)
    j = max(0.0, math.sin(t * 11)) * (0.6 + 0.4 * math.sin(t * 2.3))
    rub = 0.02 * math.sin(t * 9)
    return body(
        lean=0.04 + 0.13 * k, nod=(0.12 - 0.1 * j) * k, hip=HIP + (0.018 * j - 0.03) * k, lid=0.85 * k,
        hands=[[mix(0.06, 0.4, k), mix(0.2, 0.17, k) * s, mix(0.82, 1.5 + rub * s + 0.02 * j, k)] for s in (1, -1)],
        tilt=0.06 * math.sin(t * 1.9) * k, sway=0.02 * math.sin(t * 1.9) * k, stretch=1 + 0.02 * j * k,
        mouth=[1.0, 1 + (4.0 + 1.2 * j) * k],
    )  # fmt: skip


def dance(t):
    a, k = t * 2 * math.pi * 1.05, ease(t / 0.3)
    s = math.sin(a) * k
    return body(hip=HIP - 0.05 * k * abs(math.cos(a)), tilt=0.16 * s, turn=0.25 * s, nod=0.03 + 0.05 * math.cos(2 * a), flap=0.3 * abs(s),
                hands=[[0.12, side * (0.36 + 0.08 * s), mix(0.8, 1.26 + 0.42 * side * math.sin(a), k)] for side in (1, -1)],
                feet=[[0.02, 0.13, 0.05 + 0.12 * max(0.0, s)], [-0.02, -0.13, 0.05 + 0.12 * max(0.0, -s)]])  # fmt: skip


def blink(t):
    """1 when the eyes are shut in a blink. When: every 2 to 4 seconds, the same in every run."""
    at, i = 1.1, 0
    while at + 0.16 < t:
        at += 2.0 + 2.0 * ((i * 0.618) % 1.0)
        i += 1
    return bump((t - at) / 0.16)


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
    for f in (stand, walk, run, wave, cheer, shock, sit, point, think, talk, listen)
}
MOVES |= {"type": type_, "drink": drink, "eat": eat, "give": give, "take": take, "sleep": sleep,
          "fall": fall, "laugh": laugh, "cry": cry, "dance": dance}  # fmt: skip


def keyed(move):
    return lambda t: body(**library.keyed(move, t, body()))


MOVES |= {n: keyed(x) for n, x in library.LIBRARY.items()}
MANNERED = ("stand", "talk", "listen")


def mannered(act, p, t):
    """The body p of who stands, talks or listens, held and moved as its mood asks for."""
    mood = act["mood"]
    if act["move"] == "talk":
        x = manner.gestures(mood, t, round(act["at"] * 7))
    else:
        x = manner.idle(mood, t)
    if act.get("close"):  # others stand right beside it
        for k in ("left", "right"):
            a, b, c = x[k]
            x[k] = [a, max(-0.2, min(0.2, b)), c]
    nod = 0.17 * bump(((t - 0.6) % 2.6) / 0.45) if act["move"] == "listen" else 0.0
    return {**p, "hands": [x["left"], x["right"]], "hip": HIP - 0.01 + x["hop"] + x["breath"] - 0.12 * abs(x["sway"]),
            "lean": 0.03 + x["lean"], "nod": 0.03 + x["nod"] + nod, "tilt": x["tilt"], "turn": x["turn"],
            "sway": x["sway"], "flare": x["flare"]}  # fmt: skip


def one(act, t):
    """One act t seconds after it began, with its mood on the face."""
    p = (keyed(act["own"]) if act.get("own") else MOVES[act["move"]])(t)
    if act["move"] in MANNERED:
        p = mannered(act, p, t)
    elif act["move"] in ("walk", "run", "think"):
        held = manner.MANNERS[act["mood"]][0]
        for k in ("lean", "nod"):
            p[k] += 0.8 * held[k]
    if act.get("voiced"):  # the voice opens the mouth, not the move
        p["mouth"] = [1.0, 1.0]
    eye, brow, brow_up, mouth = MOODS[act["mood"]]
    k = (
        ease((t - 0.2) / 0.1) if act["move"] == "shock" else 1.0
    )  # the face goes with the jump
    p["face"] = feel.of(
        act, k, p["mouth"]
    )  # the cartoon face; what follows is the one of dots
    p["shut"] = p["lid"]
    p["eye"] *= mix(1.0, eye, k)
    p["brow"] += brow * k
    p["brow_up"] += brow_up * k
    p["mouth"] = [a * b for a, b in zip(p["mouth"], mix([1.2, 0.25], mouth, k))]
    p["lid"] = max(p["lid"], LIDS.get(act["mood"], 0.0) * k)
    held, own = act["hold"], act["move"] in OWN_HANDS
    put = ()
    if keys := (act.get("own") or {}).get(
        "keys"
    ):  # the hand goes where the story puts it
        put = {n for k in keys for n in ("left", "right") if n in k}
        own = own or "right" in put or (held in BOTH and bool(put))
    if shape := act.get("hand"):  # the fingers of a hand that holds nothing
        full = [held in BOTH or (held != "none" and i == 1) for i in (0, 1)]
        p["fingers"] = [library.fingers("mitten" if x else shape) for x in full]
    r = ease(t / 0.5) if act.get("first", True) else 1.0
    z = p["hip"]
    if held in BOTH and act["move"] not in BUSY and not put:
        up = {"box": 0.22, "sign": 0.17, "burger": 0.27, "book": 0.34, "gift": 0.22, "trophy": 0.26}[held]  # fmt: skip
        if act["move"] in ("give", "take"):  # both hands go where the right one goes
            x, _y, z = p["hands"][1]
            at, r = [x, 0.0, z], 1.0
        else:  # in front of the body, which is above it for who lies down
            at = mix([0.34, 0.0, z + up], [-0.35, 0.0, z + 0.34], p["side"])
        grip = [[at[0], BOTH[held] * s, at[2]] for s in (1, -1)]
        p["hands"] = mix(p["hands"], grip, r)
    elif held in BOTH and len(put) == 1:  # the other hand goes along on its side of it
        k = 1 if "right" in put else 0
        x, y, z = p["hands"][k]
        p["hands"][1 - k] = mix(p["hands"][1 - k], [x, -y, z], r)
    elif held != "none" and not own:
        if held == "bag":
            p["hands"][1] = mix(p["hands"][1], [0.1, -0.27, z + 0.02], r)
        elif held == "cane":
            p["hands"][1] = mix(p["hands"][1], [0.24, -0.26, min(z - 0.02, 0.79)], r)
        elif held == "microphone":
            p["hands"][1] = mix(
                p["hands"][1],
                [0.36 + 0.5 * max(0.0, p["lean"] - 0.27), -0.06, z + 0.5],
                r,
            )
            p["elbow_r"] = r * (1 - p["elbow"])
        else:
            p["hands"][1] = mix(p["hands"][1], [0.36, -0.24, z + 0.22], r)
        if held == "phone" and act["move"] in ("stand", "listen", "think"):
            p["nod"] += 0.24 * r
    if held == "book" and act["move"] in ("stand", "listen", "think", "walk"):
        p["nod"] += 0.26 * r  # reads it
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
    if i and since < max(LATER.values()):
        q = blended(acts, i - 1, t)
        p = {n: mix(q[n], p[n], ease(since / LATER.get(n, FADE))) for n in p}
    return p


def in_hand(acts, i, t):
    """Whether the thing of act i is there at t: what is taken comes when the hand reaches it."""
    while acts[i]["move"] == "take" and t - acts[i]["at"] < TAKEN:
        if not i or acts[i - 1]["hold"] != acts[i]["hold"]:
            return False
        i, t = i - 1, acts[i]["at"]
    return True


def furniture(acts, i, t):
    """(what stands there, its size): it pops up with the move, is there from the start in a shot
    that begins with it, and goes when the body has got up from it."""
    seats = [SEATS.get(a["move"], "none") for a in acts[: i + 1]]
    if seats[i] != "none":
        kept = i == 0 or seats[i - 1] == seats[i]
        return seats[i], 1.0 if kept else back((t - acts[i]["at"]) / FADE)
    last = max((k for k, x in enumerate(seats) if x != "none"), default=None)
    gone = math.inf if last is None else t - acts[last + 1]["at"]
    return (
        (seats[last], 1 - ease((gone - 0.15) / 0.25)) if gone < 0.4 else ("none", 1.0)
    )


def springs(a, b):
    """The change from one act to the next has weight in it."""
    both = {a["move"], b["move"]}
    return len(both) == 2 and not both <= set(MANNERED) and not both & CALM


def springy(p, acts, t):
    """A bigger move is begun by going down a little, and ends a little too tall: there is weight in it."""
    if p["side"] > 0:
        return p
    for a, b in pairwise(acts):
        since = t - b["at"]
        if not -DIP < since < REST or not springs(a, b):
            continue
        dip = bump((since + DIP) / (DIP + 0.1)) if since < 0.1 else 0.0
        tall = bump((since - 0.1) / 0.16) - 0.4 * bump((since - 0.26) / 0.2) if since > 0.1 else 0.0  # fmt: skip
        p["hip"] -= 0.04 * dip
        p["lean"] += 0.05 * dip
        p["stretch"] += 0.05 * tall - 0.07 * dip
    return p


def pose(acts, t):
    """acts: [{at, move, mood, hold}], the first at 0. A held thing stays in a hand that had it."""
    i = max(k for k, a in enumerate(acts) if a["at"] <= t + 1e-9)
    p = blended(acts, i, t)
    p = springy(p, acts, t)
    p["go"] = travelled(acts, t)
    p["lid"], p["shut"] = max(p["lid"], blink(t)), max(p["shut"], blink(t))
    p["gaze"], then = acts[i].get("gaze"), acts[i].get("then")
    if then and t >= then[0]:  # the line that asked for it is over
        p["gaze"] = then[1]
    a, since = acts[i], t - acts[i]["at"]
    p["hold"] = a["hold"] if in_hand(acts, i, t) else "none"
    if p["hold"] != "none" and p.get(
        "fingers"
    ):  # they are around it as soon as it is there
        round_it = library.fingers("mitten")
        p["fingers"] = [round_it if k or p["hold"] in BOTH else f for k, f in enumerate(p["fingers"])]  # fmt: skip
    p["fx"], p["since"] = a.get("fx", "none"), since
    p["seat"], p["grown"] = furniture(acts, i, t)
    return p
