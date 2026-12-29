"""What the characters of prod ai stickman ride: sizes, seats, how far a vehicle has come and how a body
sits in it. Plain numbers, no Blender (prod_stickman_vehicles.py builds them, prod_stickman_test.py checks
this). x goes ahead, y to the left, z up, in metres from the ground under the middle of the vehicle."""

import math

import prod_stickman_moves as moves

LANE, FAR_LANE = (
    0.0,
    1.95,
)  # y of what the characters ride, and of what stands or passes behind them
RAMP = 1.2  # seconds to its full speed, and to a stop
PLACES = ("street", "road", "studio")
MOVES = ("stand", "wave", "cheer", "shock", "point", "think", "talk", "listen", "drink", "eat", "laugh", "cry")  # fmt: skip
CAMERAS = ("front", "side", "close", "wide", "talk")


def seat(x, y, hip, hands, feet, lean=0.04, drives=False):
    """hands and feet: [ahead, to the side, up] of one of the two, ahead from the body itself."""

    def pair(p):
        return [[p[0], p[1] * s, p[2]] for s in (1, -1)]

    return {"x": x, "y": y, "hip": hip, "hands": pair(hands), "feet": pair(feet), "lean": lean, "drives": drives}  # fmt: skip


# the first seat is the driver's, but in a bus, where both are passengers
KINDS = {
    "car": {"speed": 7, "size": (3.7, 1.6, 1.9), "wheel": 0.32, "color": "#d8392b", "sound": "engine", "closed": True,
            "seats": [seat(0.2, -0.36, 0.62, (0.42, 0.15, 1.08), (0.55, 0.1, 0.4), drives=True),
                      seat(-0.75, -0.36, 0.62, (0.3, 0.12, 0.98), (0.45, 0.1, 0.4))]},
    "taxi": {"speed": 7, "size": (3.7, 1.6, 2.05), "wheel": 0.32, "color": "#1f9d55", "sound": "engine", "closed": True,
             "seats": [seat(0.2, -0.36, 0.62, (0.42, 0.15, 1.08), (0.55, 0.1, 0.4), drives=True),
                       seat(-0.75, -0.36, 0.62, (0.3, 0.12, 0.98), (0.45, 0.1, 0.4))]},
    "pickup": {"speed": 7, "size": (4.4, 1.6, 1.9), "wheel": 0.36, "color": "#2f6fb5", "sound": "engine", "closed": True,
               "seats": [seat(0.42, -0.36, 0.62, (0.42, 0.15, 1.08), (0.55, 0.1, 0.4), drives=True),
                         seat(0.3, 0.38, 0.62, (0.3, 0.12, 0.98), (0.5, 0.1, 0.4))]},
    "motorbike": {"speed": 6, "size": (2.0, 0.7, 1.75), "wheel": 0.27, "color": "#e0423a", "sound": "motor", "helmet": True,
                  "seats": [seat(-0.02, 0, 0.9, (0.42, 0.28, 1.08), (0.2, 0.15, 0.43), 0.06, drives=True),
                            seat(-0.68, 0, 0.94, (0.44, 0.16, 1.1), (0.24, 0.2, 0.42), 0.06)]},
    "bicycle": {"speed": 3.5, "size": (1.8, 0.6, 1.8), "wheel": 0.33, "color": "#20a39e", "sound": "bell",
                "seats": [seat(-0.2, 0, 0.97, (0.6, 0.23, 1.04), (0.2, 0.09, 0.3), 0.22, drives=True)]},
    "tuktuk": {"speed": 5, "size": (2.9, 1.4, 2.15), "wheel": 0.26, "color": "#2456c9", "sound": "motor",
               "seats": [seat(0.2, 0, 0.74, (0.46, 0.28, 1.06), (0.4, 0.12, 0.53), 0.08, drives=True),
                         seat(-0.75, -0.25, 0.78, (0.3, 0.12, 0.95), (0.4, 0.1, 0.53))]},
    "bus": {"speed": 6, "size": (7.0, 1.8, 2.75), "wheel": 0.42, "color": "#e2552b", "sound": "engine", "closed": True,
            "seats": [seat(0.45, -0.48, 1.12, (0.42, 0.13, 1.42), (0.45, 0.1, 0.8)),
                      seat(-0.65, -0.48, 1.12, (0.42, 0.13, 1.42), (0.45, 0.1, 0.8))]},
}  # fmt: skip
PEDAL = (0.0, 0.3, 0.16)  # the crank of the bicycle: x, z and how long it is


def moved(ride, t):
    """Metres it has come by t. ride: {speed, start, stop}: it stands until start, and again from stop."""
    begin, end = ride.get("start"), ride.get("stop")
    if end is not None:
        t = min(t, end)
    way = t
    if begin is not None:
        since = max(0.0, t - begin)
        way = since * since / (2 * RAMP) if since < RAMP else since - RAMP / 2
    if end is not None:
        way -= max(0.0, t - (end - RAMP)) ** 2 / (2 * RAMP)
    return ride["speed"] * way


def going(ride, t):
    """Its speed at t as a share of its full speed, 0 to 1."""
    if not ride["speed"]:
        return 0.0
    return min(1.0, abs(moved(ride, t + 0.01) - moved(ride, t - 0.01)) / 0.02 / abs(ride["speed"]))  # fmt: skip


def shake(ride, t):
    """How much it goes up and down on the road."""
    return 0.006 * going(ride, t) * (math.sin(t * 23) + 0.6 * math.sin(t * 37 + 1))


def crank(ride, t):
    """The angle of the pedals: they turn half as fast as the wheels."""
    return 0.5 * moved(ride, t) / KINDS["bicycle"]["wheel"]


def seat_of(ride, who):
    """me is in the first seat, a driver's, unless driver: friend."""
    first = who == ride.get("driver", "me")
    return KINDS[ride["kind"]]["seats"][0 if first else 1]


def free(act, place, still):
    """How free (0 to 1) the left and the right hand are to do what the move asks for."""
    move, held = act["move"], act["hold"]
    left = 0.0 if move in ("stand", "listen", "shock", "drink") else 1.0
    if held in moves.BOTH or move == "eat":
        return [1.0, 1.0]
    right = 1.0 if held != "none" or move == "drink" else 0.0
    if not place["drives"] or still:  # no hand is needed to steer
        right = max(right, float(move not in ("stand", "listen")))
        left = max(left, float(move == "shock"))
    elif right:  # one hand stays on the wheel
        left = 0.0
    return [left, right]


def seated(p, acts, ride, who, t):
    """The body p of prod_stickman_moves.pose, sitting in its seat."""
    place = seat_of(ride, who)
    up = place["hip"] - moves.HIP
    i = max(k for k, a in enumerate(acts) if a["at"] <= t + 1e-9)
    still = going(ride, t) < 0.02 and moved(ride, 1e3) == 0
    loose = free(acts[i], place, still)
    since = t - acts[i]["at"]
    if i and since < moves.FADE:
        loose = moves.mix(free(acts[i - 1], place, still), loose, moves.ease(since / moves.FADE))  # fmt: skip
    p = {**p, "hip": place["hip"] + 0.35 * max(-0.1, min(0.1, p["hip"] - moves.HIP)), "seat": "none", "go": 0.0, "stretch": min(p["stretch"], 1.03),
         "lean": place["lean"] + 0.5 * (p["lean"] - 0.04), "feet": [list(f) for f in place["feet"]]}  # fmt: skip
    asked = [[a, b, c + up] for a, b, c in p["hands"]]
    p["hands"] = [moves.mix(list(rest), want, k) for rest, want, k in zip(place["hands"], asked, loose)]  # fmt: skip
    if ride["kind"] == "bicycle":
        x, z, long = PEDAL
        for k, foot in enumerate(p["feet"]):
            a = crank(ride, t) + k * math.pi
            foot[0], foot[2] = x - place["x"] + long * math.sin(a), z + 0.06 + long * math.cos(a)  # fmt: skip
    return p


def view(ride, camera, size):
    """(where the camera is from the middle of the vehicle, what it looks at, lens) for a picture."""
    long, wide, high = KINDS[ride["kind"]]["size"]
    turn = math.radians(
        {"side": 6, "wide": 28}.get(camera, 48)
    )  # from beside it to before it
    need = long * math.cos(turn) + wide * math.sin(turn) + 0.7
    if camera == "wide":
        need *= 1.5
    lens, (w, h) = 35, size
    across, along = 36 / lens * min(1, w / h), 36 / lens * min(1, h / w)
    far = max(need / across, (high * 1.15 + 0.9) / along) + 0.36 * (
        long * math.sin(turn) + wide * math.cos(turn)
    )
    at = (far * math.sin(turn), -far * math.cos(turn), 0.75 + 0.09 * far)
    return at, (0.0, 0.0, high * 0.52), lens


def meet(rows, seconds):
    """The first two of what is in the far lane that would drive through each other, or None."""
    for i, a in enumerate(rows):
        for j, b in enumerate(rows[:i]):
            room = (
                KINDS[a["kind"]]["size"][0] + KINDS[b["kind"]]["size"][0]
            ) / 2 + 0.2  # bumpers
            first = a["at"] - b["at"]
            last = first + (a["speed"] - b["speed"]) * seconds
            if first * last <= 0 or min(abs(first), abs(last)) < room:
                return j, i
    return None


def cues(ride, seconds):
    """[(second, sound, dB)]: the motor while it goes, the brakes at a stop, a bell for a bicycle."""
    kind, out = KINDS[ride["kind"]]["sound"], []
    if not ride["speed"]:
        return out
    begin = ride.get("start") or 0.0
    if kind == "bell":
        out.append((begin + 0.2, "bell", -8))
    else:
        t = begin
        while t < min(seconds, ride.get("stop") or seconds) - 0.1:
            out.append((round(t, 3), kind, -15))
            t += 0.9  # each piece is 1.2 s long and fades into the next
    if ride.get("stop") is not None and kind != "bell":
        out.append((max(0.0, ride["stop"] - 0.45), "brake", -14))
    return [c for c in out if c[0] < seconds - 0.05]
