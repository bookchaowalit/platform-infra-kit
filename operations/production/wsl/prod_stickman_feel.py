"""What the cartoon face of prod ai stickman feels: plain numbers, no Blender (prod_stickman_face.py
draws them, prod_stickman_test.py checks them). A face is a list, so that two of them can be mixed."""

import math

USUAL = {
    "open": 0.8,  # the upper lids: 0 shut, 1 wide open
    "low": 0.06,  # the lower lids: how far they are up
    "slant": 0.0,  # the lids: + angry, - sad
    "pupil": 1.0,
    "joy": 0.0,  # 1: eyes that shut are arches, as in a laugh
    "brow": 0.0,  # + angry, - sad
    "lift": 0.0,  # the brows, metres
    "odd": 0.0,  # one brow higher than the other
    "wide": 0.8,  # the mouth
    "curve": 0.25,  # + smile
    "gape": 0.0,  # how far it is open
    "teeth": 0.35,  # how much of the open mouth: 1 is teeth on teeth
    "tongue": 0.4,
    "skew": 0.0,  # one corner higher
    "blush": 0.0,
    "heart": 0.0,  # hearts for pupils
    "aside": 0.0,  # where the eyes go by themselves: + to the left of the face, 1 is as far as they can
    "up": 0.0,
}
NAMES = tuple(USUAL)
FEELS = {
    "calm": {},
    "happy": {"open": 0.9, "low": 0.24, "pupil": 1.1, "lift": 0.012, "wide": 1.1, "curve": 0.9, "gape": 0.3},
    "sad": {"open": 0.68, "slant": -0.38, "pupil": 1.15, "brow": -0.5, "lift": 0.012, "wide": 0.75, "curve": -0.75, "up": -0.3},
    "angry": {"open": 0.62, "low": 0.18, "slant": 0.42, "pupil": 0.8, "brow": 0.55, "lift": -0.028, "wide": 0.95, "curve": -0.6, "gape": 0.26, "teeth": 1.0},
    "worried": {"open": 0.92, "slant": -0.2, "pupil": 0.85, "brow": -0.42, "lift": 0.022, "wide": 0.7, "curve": -0.5},
    "shocked": {"open": 1.1, "low": 0.0, "pupil": 0.62, "brow": -0.15, "lift": 0.05, "wide": 0.6, "curve": -0.1, "gape": 0.8, "teeth": 0.15},
    "sleepy": {"open": 0.32, "low": 0.12, "slant": -0.1, "brow": -0.15, "wide": 0.55, "curve": -0.1, "gape": 0.1, "teeth": 0.0},
    "excited": {"open": 1.0, "low": 0.16, "pupil": 1.45, "lift": 0.035, "wide": 1.2, "curve": 1.0, "gape": 0.65, "tongue": 0.5},
    "scared": {"open": 1.08, "low": 0.0, "slant": -0.25, "pupil": 0.6, "brow": -0.6, "lift": 0.035, "wide": 1.05, "curve": -0.55, "gape": 0.4, "teeth": 1.0},
    "confused": {"open": 0.85, "pupil": 0.9, "brow": 0.05, "odd": 1.0, "wide": 0.6, "curve": -0.3, "skew": 0.8, "aside": 0.35, "up": 0.45},
    "annoyed": {"open": 0.46, "low": 0.1, "slant": 0.12, "pupil": 0.9, "brow": 0.22, "lift": -0.012, "odd": 0.3, "wide": 0.7, "curve": -0.4, "skew": 0.3, "aside": 0.7},
    "smug": {"open": 0.52, "low": 0.24, "brow": 0.12, "odd": 0.9, "wide": 0.9, "curve": 0.7, "skew": 0.9, "aside": 0.3},
    "shy": {"open": 0.74, "low": 0.14, "slant": -0.18, "pupil": 1.25, "brow": -0.35, "wide": 0.5, "curve": 0.6, "blush": 1.0, "aside": -0.5, "up": -0.5},
    "bored": {"open": 0.4, "low": 0.08, "pupil": 0.9, "wide": 0.75, "curve": -0.08, "aside": 0.5, "up": 0.15},
    "love": {"open": 0.95, "low": 0.16, "pupil": 1.35, "brow": -0.12, "lift": 0.025, "curve": 0.95, "wide": 1.0, "gape": 0.3, "blush": 0.8, "heart": 1.0},
    "evil": {"open": 0.6, "low": 0.2, "slant": 0.4, "pupil": 0.72, "brow": 0.6, "lift": -0.026, "wide": 1.25, "curve": 1.15, "gape": 0.22, "teeth": 1.0},
}  # fmt: skip
JOY = ("laugh", "cheer", "dance")  # moves that shut the eyes for joy
GAZES = ("ahead", "camera", "up", "down", "left", "right")  # and me, friend, third
SEES = {"think": (0.4, 0.7), "type": (0.0, -0.5), "sit": (0.0, -0.3)}  # moves whose eyes go somewhere  # fmt: skip
READS = ("phone", "book")  # held things that are looked at
LOWERED = ("stand", "sit", "listen", "think", "walk")  # while the body does this
MEET = (
    -0.5,
    0.5,
)  # where shut lids meet, radians over the middle of the eye: asleep, for joy


def of(act, k, moved):
    """The face of an act: k is how far its mood has come, moved the mouth [wide, high] of the move."""
    x = {**USUAL, **FEELS[act["mood"]]}
    x = {n: usual + (x[n] - usual) * k for n, usual in USUAL.items()}
    if act["move"] in JOY:
        x["joy"] = 1.0
    x["gape"] += max(0.0, 1 - x["gape"]) * (1 - math.exp(-0.5 * max(0.0, moved[1] - 1)))
    if act["move"] in SEES:
        x["aside"], x["up"] = SEES[act["move"]]
    if act.get("hold") in READS and act["move"] in LOWERED:
        x["aside"], x["up"] = 0.0, -0.7
    return list(x.values())


def speaking(face, lips):
    """The face of one who says something: the mood keeps its smile, the voice opens the mouth."""
    opened, wide, on = lips
    x = dict(zip(NAMES, face))
    x["gape"] += (0.05 + 0.75 * opened - x["gape"]) * on
    x["wide"] *= 1 + (0.22 * wide - 0.06) * on
    x["curve"] *= 1 - 0.3 * on
    x["teeth"] = min(x["teeth"], 1 - 0.6 * on)
    return list(x.values())


def lids(x, shut):
    """(upper, lower) edge of the lids of a face, radians over the middle of the eye."""
    upper, lower = -0.5 + 1.75 * x["open"], -1.35 + 0.95 * x["low"]
    meet = MEET[0] + (MEET[1] - MEET[0]) * x["joy"]
    k = max(0.0, min(1.0, shut))
    return upper + (meet - upper) * k, lower + (meet - lower) * k


def lively(t):
    """Eyes are never quite still: a small jump every second or so, the same in every run."""
    n, since = divmod(t, 1.3)
    k = min(1.0, since / 0.08)

    def spot(i):
        return math.sin(i * 12.9898) * 0.1, math.sin(i * 78.233) * 0.05

    a, b = spot(n), spot(n + 1)
    return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k


def eyes(x, seen, t):
    """(aside, up) of the pupils. seen: where the one or the thing is that is looked at, or None; the
    mood looks away from it as far as it wants to."""
    away = min(1.0, math.hypot(x["aside"], x["up"]))
    own, seen = (x["aside"], x["up"]), seen or (0, 0)
    out = [m + s * (1 - away) + j for m, s, j in zip(own, seen, lively(t))]
    return tuple(max(-1.0, min(1.0, v)) for v in out)


def mouth(x):
    """{part: (half width, curve, skew, upper edge, lower edge)} in metres, for the layers of a mouth."""
    gape = max(0.0, min(1.0, x["gape"]))
    w = 0.08 * x["wide"] * (1 - 0.15 * gape)
    c, s = 0.04 * x["curve"] * (1 - 0.35 * gape), 0.012 * x["skew"]
    smile = max(0.0, min(1.0, x["curve"]))
    top = 0.042 * gape * (1 - smile)
    low = -(0.068 + 0.03 * smile) * gape
    high = top - low
    grit = x["teeth"] > 0.8
    tongue = 0.0 if grit else min(0.75, x["tongue"])
    return {
        "line": (w + 0.007, c, s, top + 0.0068, low - 0.0068),
        "hole": (w, c, s, top, low),
        "tongue": (w * 0.7, c * 0.49, s * 0.7, low + tongue * high, low),
        "teeth": (w, c, s, top, top - min(1.0, x["teeth"]) * high),
        "gaps": (w, c, s, top, low)
        if grit and high > 0.008
        else (0.0, 0.0, 0.0, 0.0, 0.0),
    }
