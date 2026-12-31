"""How a mood shows in the body of the stickman of prod ai stickman: how it holds itself, where its hands
rest and which gestures go with its words. Plain numbers, no Blender (prod_stickman_moves.py uses them,
prod_stickman_test.py checks this).

A gesture is where the hands go and how the body goes along. Who talks takes one, stays in it for a
moment and goes to the next: the head first, then the body, then one hand and the other, each a little
too far before it rests. Points are [forward, left, up] in metres, angles radians."""

import math

REST = ([0.05, 0.19, 0.82], [0.05, -0.19, 0.82])  # the arms hang down
LAG = {
    "head": 0.0,
    "body": 0.05,
    "first": 0.09,
    "second": 0.16,
}  # seconds behind the head
HELD = (0.75, 1.05, 0.62, 0.9, 1.2)  # how long the gestures stay, in turn


def spring(t):
    """0 to 1 with a slow start, a tenth too far at 0.3 s and at rest after 0.6 s."""
    if t <= 0:
        return 0.0
    return 1 - math.exp(-8.5 * t) * (math.cos(11 * t) + 8.5 / 11 * math.sin(11 * t))


def g(left, right, lean=0.0, nod=0.0, tilt=0.0, turn=0.0, sway=0.0, flare=0.0):
    return {"left": left, "right": right, "lean": lean, "nod": nod, "tilt": tilt, "turn": turn,
            "sway": sway, "flare": flare}  # fmt: skip


def mirrored(x):
    (a, b, c), (d, e, f) = x["left"], x["right"]
    return {**x, "left": [d, -e, f], "right": [a, -b, c], **{k: -x[k] for k in ("tilt", "turn", "sway")}}  # fmt: skip


DOWN = g(*REST)
ONE = g([0.08, 0.2, 0.86], [0.38, -0.2, 1.2], 0.03, 0.02, 0.04, 0.05, -0.02)
OTHER = mirrored(ONE)
OPEN = g([0.32, 0.27, 1.1], [0.32, -0.27, 1.1], 0.03, -0.03)
JOINED = g([0.29, 0.06, 1.08], [0.29, -0.06, 1.06], 0.03, 0.05)
HEART = g([0.08, 0.2, 0.86], [0.17, -0.03, 1.17], -0.02, 0.0, 0.07, 0.0, 0.02)
UP = g([0.24, 0.32, 1.5], [0.24, -0.32, 1.5], -0.05, -0.12)
WIDE = g([0.24, 0.4, 1.16], [0.24, -0.4, 1.16], -0.03, -0.05)
JAB = g([0.02, 0.25, 0.92], [0.52, -0.14, 1.27], 0.1, 0.05, 0.0, 0.0, 0.0)
FISTS = g([0.14, 0.27, 0.98], [0.14, -0.27, 0.98], 0.08, 0.06, flare=0.6)
GUARD = g([0.27, 0.11, 1.24], [0.29, -0.09, 1.18], -0.05, 0.02, 0.0, 0.05)
SHIELD = g([0.32, 0.2, 1.38], [0.3, -0.18, 1.32], -0.09, -0.03, 0.05, -0.08)
SHRUG = g([0.24, 0.35, 1.1], [0.24, -0.35, 1.1], -0.02, 0.0, 0.15)
SCRATCH = g([0.08, 0.2, 0.86], [0.2, -0.24, 1.56], 0.0, 0.03, -0.12, 0.08, 0.02)
HIPS = g([0.0, 0.17, 0.98], [0.0, -0.17, 0.98], -0.02, 0.0, 0.05, 0.0, 0.03, 1.0)
HAND_ON_HIP = g(
    [0.0, 0.17, 0.98], [0.36, -0.22, 1.18], -0.05, -0.04, 0.08, 0.06, 0.04, 0.7
)
FOLDED = g([0.23, 0.05, 0.96], [0.23, -0.05, 0.94], 0.02, 0.06, 0.08, -0.06, 0.03)
FIDGET = g([0.2, 0.04, 1.04], [0.25, -0.07, 1.0], 0.03, 0.04, -0.06, 0.06, -0.03)
CLASPED = g([0.21, 0.05, 1.22], [0.21, -0.05, 1.2], -0.03, -0.03, 0.1, 0.0, 0.03)
STEEPLE = g(
    [0.27, 0.035, 1.16], [0.27, -0.035, 1.16], 0.03, 0.05, 0.05
)  # finger on finger
LIMP = g([0.16, 0.18, 0.88], [0.24, -0.18, 0.96], 0.04, 0.05, 0.05)

MANNERS = {  # how the body is held, how lively it is, where the hands rest, the gestures in turn
    "calm": (g(*REST), 0.8, DOWN, (ONE, JOINED, OTHER, OPEN)),
    "happy": (g(*REST, lean=-0.02, nod=-0.04), 1.1, DOWN, (OPEN, ONE, WIDE, OTHER)),
    "sad": (g(*REST, lean=0.22, nod=0.2), 0.45, DOWN, (LIMP, DOWN, HEART)),
    "angry": (g(*REST, lean=0.08, nod=0.03), 1.3, FISTS, (JAB, FISTS, mirrored(JAB), JAB)),
    "worried": (g(*REST, lean=0.03, nod=0.04), 0.9, FIDGET, (JOINED, GUARD, FIDGET, OPEN)),
    "shocked": (g(*REST, lean=-0.07, nod=-0.05), 1.2, GUARD, (SHIELD, WIDE, GUARD)),
    "sleepy": (g(*REST, lean=0.07, nod=0.14, tilt=0.06), 0.35, DOWN, (LIMP, DOWN)),
    "excited": (g(*REST, lean=-0.03, nod=-0.06), 1.6, JOINED, (UP, OPEN, WIDE, ONE, UP)),
    "scared": (g(*REST, lean=-0.06, nod=0.02), 1.1, GUARD, (SHIELD, GUARD, FIDGET)),
    "confused": (g(*REST), 0.8, DOWN, (SHRUG, SCRATCH, mirrored(SHRUG), ONE)),
    "annoyed": (g(*REST, lean=-0.02), 0.9, HIPS, (HAND_ON_HIP, SHRUG, HIPS, JAB)),
    "smug": (g(*REST, lean=-0.05, nod=-0.05), 0.8, HAND_ON_HIP, (HAND_ON_HIP, HEART, WIDE, HIPS)),
    "shy": (g(*REST, lean=0.05, nod=0.1), 0.6, FOLDED, (FOLDED, SCRATCH, FIDGET)),
    "bored": (g(*REST, lean=0.15, nod=0.08, tilt=0.08), 0.35, DOWN, (LIMP, DOWN, mirrored(LIMP))),
    "love": (g(*REST, lean=-0.02, nod=-0.03), 1.0, CLASPED, (CLASPED, HEART, OPEN, CLASPED)),
    "evil": (g(*REST, lean=0.07, nod=0.13, tilt=0.06), 0.6, STEEPLE, (STEEPLE, HAND_ON_HIP, WIDE, STEEPLE)),
}  # fmt: skip


def idle(mood, t):
    """Who stands: the weight goes from one leg to the other, the arms and the head follow later."""
    held, lively, hands, _all = MANNERS[mood]
    s, late = math.sin(t * 1.15), math.sin(t * 1.15 - 0.7)
    x = dict(hands)
    for k in ("lean", "nod", "tilt"):
        x[k] = 0.6 * x[k] + held[k]
    x["sway"] += 0.028 * s
    x["tilt"] += 0.03 * late
    x["turn"] += 0.05 * math.sin(t * 0.8)
    breath = 0.008 * math.sin(t * 2.4)
    for k in ("left", "right"):
        a, b, c = x[k]
        x[k] = [a + 0.012 * late, b + 0.022 * late, c + breath]
    x["hop"] = 0.0
    if mood in ("excited", "love"):
        x["hop"] = 0.014 * lively * (abs(math.sin(t * 5)) - 0.5)
    if mood == "scared":  # it trembles
        x["sway"] += 0.004 * math.sin(t * 47)
    x["breath"] = breath
    return x


def gestures(mood, t, first=0):
    """Who talks, t seconds after it began: from one gesture to the next. first: which one it begins with."""
    _held, lively, hands, all_ = MANNERS[mood]
    x = {
        k: (list(v) if isinstance(v, (list, tuple)) else v)
        for k, v in idle(mood, t).items()
    }
    was, at, n = hands, 0.0, 0
    lag = {
        "left": "second",
        "right": "first",
        "nod": "head",
        "tilt": "head",
        "turn": "head",
    }
    while at <= t:
        to = all_[(first + n) % len(all_)]
        near = {**lag, "left": "first", "right": "second"} if n % 2 else lag
        for k in to:
            s = spring(t - at - LAG[near.get(k, "body")])
            if k in ("left", "right"):
                x[k] = [v + (b - a) * s for v, a, b in zip(x[k], was[k], to[k])]
            else:
                x[k] += (
                    (to[k] - was[k])
                    * s
                    * (1.0 if k == "flare" else min(1.0, 0.5 + 0.5 * lively))
                )
        was = to
        at += HELD[(first + n) % len(HELD)] / (0.55 + 0.45 * lively)
        n += 1
    # small beats of the hands and the head in between
    beat = math.sin(t * 6.3) * math.sin(t * 2.1 + first)
    x["nod"] += 0.035 * lively * beat
    x["right"][2] += 0.022 * lively * beat
    x["left"][2] += 0.018 * lively * math.sin(t * 5.7 + 1) * math.sin(t * 1.7)
    x["hop"] += 0.01 * lively * beat
    return x
