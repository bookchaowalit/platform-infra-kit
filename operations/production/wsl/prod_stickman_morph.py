"""morph: of a shot of prod ai stickman: somebody turns into another look while the camera runs. A child
grows up, work clothes become a suit, one person becomes the other (a part of prod_stickman.py).

    morph: suit                                            # me, in the middle of the shot
    morph: {who: friend, into: {body: elder}, at: 1.5, seconds: 1.2}
    morph: {into: friend, by: sweep}                       # a line of light goes up the body
    morph: {into: {body: adult}, stays: true}              # the shots after it have the new look too
    morph: [{into: {body: teen}}, {into: {body: adult, outfit: office}}, {into: {body: elder}}]

The scene is made once with each look. In all of them the body grows from the old size to the new one, so
two pictures of one moment lie exactly over each other, and only clothes, hair and skin go over."""

import copy

import prod_stickman_film as film

BY = ("melt", "sweep")
MOST = 5  # changes in one shot
SHAPE = {"skin", "scarf", "body", "being"}
NEXT_TO = ("trail", "exposure", "step")  # a picture made from the ones before


def read(v, where, seconds, there, number, table, fail, time=None):
    """[{who, into, at, seconds, by}], one after another. seconds: of the scene, as much as is played; there: who can
    change; time: of film:."""
    if v is None:
        return []
    rows = v if isinstance(v, list) else [v]
    if not 1 <= len(rows) <= MOST:
        fail(f"{where}: 1 to {MOST} changes in one shot")
    if time in NEXT_TO:
        fail(f"{where}: not with time: {time}, which lays moments over each other")
    out, free = [], seconds / (len(rows) + 1)
    for i, r in enumerate(rows):
        w = f"{where} {i + 1}" if len(rows) > 1 else where
        r = table({"into": r} if isinstance(r, str) else r, w)
        if r.get("into") is None:
            fail(f"{w}: into: what it turns into")
        who = r.get("who", "me")
        if who not in there:
            fail(f"{w}.who: {', '.join(there)}, not {who!r}")
        by = r.get("by", BY[0])
        if by not in BY:
            fail(f"{w}.by: {', '.join(BY)}, not {by!r}")
        long, middle = min(0.9, free * 0.8), free * (i + 1)
        if long < 0.1:  # a short shot: right after each other
            long, middle = 0.1, seconds / len(rows) * (i + 0.5)
        long = number(r.get("seconds", round(long, 2)), f"{w}.seconds", 0.1, 10)  # fmt: skip
        after = out[-1]["at"] + out[-1]["seconds"] if out else 0.0
        at = number(r.get("at", round(max(after, middle - long / 2), 2)), f"{w}.at", 0, 1440)  # fmt: skip
        if at + long > seconds + 1e-6:
            fail(f"{w}: it ends after the shot ({seconds:g} s)")
        if out and at < out[-1]["at"] + out[-1]["seconds"] - 1e-6:
            fail(f"{w}.at: one change after another, not two at once")
        if not isinstance(r.get("stays", False), bool):
            fail(f"{w}.stays: true or false")
        out.append({"who": who, "into": r["into"], "at": at, "seconds": long, "by": by, "stays": r.get("stays", False)})  # fmt: skip
    return out


def turned(given, into, clothes, fail, where):
    """What is written about somebody, after the change. An outfit replaces all that is worn, a single
    piece only that piece; the hair and the skin stay unless they are named."""
    if not isinstance(into, dict):
        into = {"outfit": into}
    if not into or set(into) - clothes - SHAPE:
        fail(f"{where}.into: the name of an outfit, me, friend, third, or a table with {', '.join(sorted(clothes | SHAPE))}")  # fmt: skip
    keep = SHAPE | {"hair"} if "outfit" in into else clothes | SHAPE
    out = {k: copy.deepcopy(x) for k, x in given.items() if k in keep}
    return {**out, **into}


def is_grey(before, into):
    """Did somebody grow old, without a word about the hair?"""
    if not isinstance(into, dict) or not {"hair", "body"} & set(into):
        return before
    return "hair" not in into and into["body"] == "elder"


def aged(given):
    """Who grew old has grey hair, whatever colour it had."""
    hair = given.get("hair")
    return {**given, "hair": hair["kind"]} if isinstance(hair, dict) and "kind" in hair else given  # fmt: skip


# ---------- which picture shows which look ----------


def seen(steps, t):
    """(the look before, how far it has become the next one) at a second of the scene."""
    for i, s in enumerate(steps):
        if t < s["at"]:
            return i, 0.0
        if t < s["at"] + s["seconds"]:
            return i, film.ease((t - s["at"]) / s["seconds"])
    return len(steps), 0.0


def plan(steps, plays, seconds, fps, frames):
    """[(look, how far to the next)] of every picture. plays: film: of the shot."""
    at = film.warped(plays, seconds, fps, frames) if plays else None
    return [seen(steps, t) for t in at or [i / fps for i in range(frames)]]


def wanted(rows, only):
    """{look: the pictures to make with it}, numbered from 1."""
    some = sorted(only) if only else range(1, len(rows) + 1)
    out = {}
    for n in some:
        look, k = rows[n - 1]
        for x in (look, look + 1) if k > 0 else (look,):
            out.setdefault(x, []).append(n)
    return out


# ---------- one picture out of two ----------


def mixed(a, b, k, by, light=1.0):
    """Two pictures of the same moment (0 to 1, high x wide x colours). light: how bright the line is."""
    import numpy as np

    if by == "melt":
        return a + (b - a) * k
    h, w = a.shape[:2]
    other = np.abs(a[..., :3] - b[..., :3]).max(2) > 0.09
    rows, cols = other.mean(1) > 0.004, other.mean(0) > 0.004
    if not rows.any() or not cols.any():
        return a + (b - a) * k
    top, low = np.flatnonzero(rows)[[0, -1]]
    left, right = np.flatnonzero(cols)[[0, -1]]
    edge = 0.012 * h
    line = low + 2 * edge - (low - top + 4 * edge) * k
    y, x = np.arange(h)[:, None], np.arange(w)[None, :]
    done = np.clip((y - line) / edge + 0.5, 0, 1)[..., None]
    out = a + (b - a) * done
    # the light is as wide as what changes, and gone where it begins and ends
    aside = np.clip(np.minimum(x - left, right - x) / (0.05 * w) + 1, 0, 1)
    wide = np.exp(-(((y - line) / (1.1 * edge)) ** 2)) + 0.35 * np.exp(-(((y - line) / (5 * edge)) ** 2))  # fmt: skip
    glow = (np.clip(wide, 0, 1) * aside * min(1.0, 8 * k, 8 * (1 - k)))[..., None]
    white = np.array([1.0, 0.97, 0.82]) * light
    out[..., :3] += (white - out[..., :3]) * glow
    return out


def lay(folders, folder, rows, steps, frames, deep=False):
    """The pictures of the shot in folder, from the ones with each look. deep: 16 bit, for HDR."""
    import shutil

    import numpy as np
    from PIL import Image

    if deep:
        import cv2

    def load(path):
        if deep:
            return cv2.imread(str(path), cv2.IMREAD_UNCHANGED)[..., 2::-1].astype(np.float32) / 65535  # fmt: skip
        with Image.open(path) as im:
            return np.asarray(im.convert("RGB"), dtype=np.float32) / 255

    for n in frames:
        look, k = rows[n - 1]
        name = f"{n:04d}.png"
        if not k:
            shutil.copy(folders[look] / name, folder / name)
            continue
        a, b = load(folders[look] / name), load(folders[look + 1] / name)
        out = np.clip(mixed(a, b, k, steps[look]["by"], 0.62 if deep else 1.0), 0, 1)
        if deep:
            cv2.imwrite(
                str(folder / name), (out[..., ::-1] * 65535 + 0.5).astype(np.uint16)
            )
        else:
            Image.fromarray((out * 255 + 0.5).astype(np.uint8)).convert("RGBA").save(folder / name)  # fmt: skip


def cues(steps):
    return [(s["at"], "shimmer", -7) for s in steps]
