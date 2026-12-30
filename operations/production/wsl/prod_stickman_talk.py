"""Who says what, and when, in a shot of prod ai stickman with two or three characters: plain numbers, no
Blender (prod_stickman.py reads the lines, prod_stickman_test.py checks this).

A line is {who, at, end, ...}: seconds of the shot. From the lines alone come the moves of both (one
talks, the other listens), the cuts of the camera and the mouth of a line that has no voice."""

import math

WHO = ("me", "friend", "third")
FIRST, GAP, LAST = 0.3, 0.2, 0.5  # before the first line, between two, after the last
STAYS = (
    "sit",
    "type",
    "sleep",
    "fall",
    "cry",
    "dance",
    "walk",
    "run",
)  # goes on after the line


def reading_time(text):
    """How long a line without a voice takes to say."""
    return round(max(0.8, 0.35 + 0.075 * len(text)), 2)


def acts(lines, who):
    """The rows of do: of one of the two, who talks in the own lines and listens in between."""
    out, own = [], [x for x in lines if x["who"] == who]
    if not own or own[0]["at"] >= 0.1:
        out.append({"at": 0, "move": "listen"})
    for i, x in enumerate(own):
        said = {
            k: x[k]
            for k in ("mood", "hold", "fx", "gaze", "hand")
            if x.get(k) is not None
        }
        move = x.get("do") or "talk"
        out.append({"at": x["at"] if out else 0, "move": move, **said})
        rest = own[i + 1]["at"] - x["end"] if i + 1 < len(own) else math.inf
        if move not in STAYS and rest >= 0.35:
            for k in (
                "fx",
                "gaze",
                "hand",
            ):  # of the line, not of the listening after it
                said.pop(k, None)
            out.append({"at": x["end"], "move": "listen", **said})
    return out


def cuts(lines, camera):
    """[[second, both or me or friend or third]]: whom the camera shows from then on. talk: both for the first
    line, then each speaker; close: always the speaker; any other camera: always both."""
    out = [[0, "both"]]
    for i, x in enumerate(lines):
        on = x.get("camera")
        if on is None:
            alone = camera == "close" or (camera == "talk" and i)
            on = x["who"] if alone else "both"
        at = max(0, round(x["at"] - 0.1, 3)) if i else 0
        if out[-1][0] == at:
            out[-1][1] = on
        elif out[-1][1] != on:
            out.append([at, on])
    return out


def speaker_at(lines, t):
    """Who speaks at t (who began last, of two), or spoke last."""
    begun = [x for x in lines if x["at"] <= t]
    if not begun:
        return "me"
    return max(
        begun, key=lambda x: (x["end"] > t, x["at"] if x["end"] > t else x["end"])
    )["who"]


def chatter(frames, fps):
    """(open, wide) of a mouth that talks without a voice: about five syllables a second."""
    out = []
    for i in range(frames):
        t = i / fps
        opened = abs(math.sin(t * 15.7)) * (0.6 + 0.4 * math.cos(t * 5.3))
        out.append((max(0.05, opened), 0.5 * math.sin(t * 4.1)))
    return out
