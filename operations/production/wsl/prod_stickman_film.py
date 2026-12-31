"""The camera of a shot, composed as a director says it (a part of prod_stickman.py; no Blender, no Pillow:
only numbers). film: on a shot is a line of names, a table of parts, or a list of either:

  film: "Medium Close-up · Low Angle · Dolly In · 50mm · Shallow Focus · Low Key"
  film: {size: medium_close, angle: low, move: dolly_in, lens: 50, focus: shallow, light: low_key}
  film: ["Two Shot", {at: 2, use: "Over the Shoulder"}, {at: 4, blend: 0.8, use: "Close-up", on: friend}]

prod_stickman_film_names.py knows the names. A list cuts to another camera at at: seconds, or glides to it
in blend: seconds, while the scene goes on. What each part can be is in the tables below."""

import bisect
import functools
import math
import re

import prod_stickman_film_names as library
import itertools

VERSION = (
    1  # raise it when a film shot is made in another way: every one is rendered again
)
PEOPLE = ("me", "friend", "third")
ON = (*PEOPLE, "both", "hand", "feet", "place")

# how high above the eyes (degrees) or at which height the camera is, and the lens that goes with it
ANGLES = {
    "eye": (None, "eyes", None), "high": (34, None, 30), "low": (-30, None, 24), "bird": (89.4, None, 30),
    "worm": (-58, None, 18), "overhead": (70, None, 32), "shoulder": (None, "shoulder", None),
    "shoulder_high": (15, None, None), "chest": (None, "chest", None), "hip": (None, "hip", 30),
    "knee": (None, "knee", 28), "ground": (None, "ground", 26), "aerial": (48, None, 30),
    "oblique": (42, None, 45), "iso": (35.264, None, 50),
}  # fmt: skip
# from which height of the body up to over the head, and how many heads wide at least
SIZES = {
    "extreme_wide": ("feet", 0), "wide": ("feet", 0), "full": ("feet", 0), "medium_full": ("shin", 0),
    "medium_wide": ("knee", 0), "cowboy": ("thigh", 1.24), "medium": ("waist", 1.08), "medium_close": ("chest", 0.88),
    "close": ("shoulder", 0.77), "big_close": (None, 0.63), "choker": (None, 0.42), "extreme_close": (None, 0.26),
    "macro": (None, 0.18), "detail": (None, 0.8),
}  # fmt: skip
FAR = {"extreme_wide": 4.4, "wide": 2.1}  # how many bodies high the picture is
LENSES = {"macro": 100, "fisheye": 15, "ortho": 50}
MOVES = (
    "static", "track", "pan_left", "pan_right", "tilt_up", "tilt_down", "roll", "dolly_in", "dolly_out", "push_in", "pull_out",
    "truck_left", "truck_right", "pedestal_up", "pedestal_down", "arc", "orbit", "circle", "crane_up", "crane_down", "jib",
    "boom", "whip_pan", "whip_tilt", "handheld", "steadicam", "gimbal", "flyover", "fly_through", "dive", "rise", "spiral",
    "parallax", "shake", "reveal", "zoom_in", "zoom_out", "crash_zoom", "slow_zoom", "dolly_zoom", "breathing", "hyper",
    "free", "lag", "snorricam", "mounted", "documentary",
)  # fmt: skip
# how much of the picture's width the background is blurred, about, in millimetres of film
BLUR = {"shallow": 1.5, "selective": 2.6, "track": 1.2, "rack": 1.7, "reveal": 1.5, "diopter": 1.7, "defocus": 3.4,
        "deep": 0, "hyperfocal": 0, "soft": 0}  # fmt: skip
FRAMES = {  # where the one it is about is: from the middle (width, height), + is right and up
    "center": (0, 0), "symmetry": (0, 0), "thirds": (1 / 6, 0.04), "golden": (0.118, 0.03), "spiral": (0.118, 0.118),
    "negative": (0.29, -0.1), "headroom": (0, -0.17), "lead": (0.13, 0), "short": (-0.17, 0), "lines": (0.08, -0.04),
    "one_point": (0, 0), "two_point": (0.1, 0), "beside": (-0.22, -0.02), "s_curve": (1 / 6, -0.06),
}  # fmt: skip
ALONG = {"lines": 172, "one_point": 180, "two_point": -135}  # the way the street goes
THROUGH = (
    "window",
    "door",
    "leaves",
    "shelf",
    "pillar",
    "glass",
    "keyhole",
    "peephole",
    "fence",
)
GLASS = ("anamorphic", "tilt_shift", "digital_zoom", "flare", "whacking", "prism", "diffusion")  # fmt: skip
SPECIAL = ("mirror", "puddle", "shadow", "isolate", "forced", "cctv", "found", "double", "multiple", "superimpose", "underwater", "grid")  # fmt: skip
TIMES = ("slow", "fast", "lapse", "ramp", "freeze", "reverse", "bullet", "stop", "blur", "staccato", "exposure", "step", "trail", "loop", "jump")  # fmt: skip
COVERS = ("reverse", "master", "cross", "sitcom", "full")
PAST = ("shoulder", "hip", "head", "edge")


def _light(
    key, hard=0.4, fill=0.5, rim=0.25, back=1.0, tint=(1, 1, 1), shade=(1, 1, 1), **more
):
    return {"key": key, "hard": hard, "fill": fill, "rim": rim, "set": back, "tint": tint, "shade": shade, **more}  # fmt: skip


# key: where the light comes from, seen from the camera: degrees to the right, degrees up; hard: how sharp
# its edge; fill: how light the dark side is; rim: a bright edge; set: how light the place behind is
LIGHTS = {
    "three_point": _light((-38, 34), 0.5, 0.5, 0.6),
    "key": _light((-42, 36), 0.7, 0.24, 0.0, 0.8),
    "fill": _light((-38, 30), 0.2, 0.85, 0.1),
    "back": _light((165, 40), 0.7, 0.42, 1.0, 0.9),
    "rim": _light((150, 30), 0.8, 0.22, 1.0, 0.36),
    "top": _light((0, 86), 0.9, 0.2, 0.2, 0.4),
    "under": _light((8, -62), 0.8, 0.22, 0.0, 0.38, (1.0, 0.95, 0.8), (0.75, 0.85, 1.0)),
    "chin": _light((5, -79), 0.8, 0.05, 0.0, 0.2, (1.12, 1.0, 0.72), (0.5, 0.66, 1.0), held=True),
    "moon": _light((-128, 46), 0.3, 0.2, 0.75, 0.62, (0.8, 0.94, 1.1), (0.7, 0.85, 1.1)),
    "eyes": _light((170, 30), 0.3, 0.0, 0.14, 0.34, (0.2, 0.24, 0.34), (0.2, 0.24, 0.36), eyes=True),
    "side": _light((-88, 10), 0.8, 0.26, 0.1, 0.7),
    "front": _light((0, 8), 0.1, 0.9, 0.0),
    "high_key": _light((-20, 40), 0.1, 0.92, 0.0, 1.0, wash=0.45),
    "low_key": _light((-62, 34), 0.85, 0.12, 0.35, 0.26),
    "hard": _light((-48, 48), 1.0, 0.3, 0.1, 0.95),
    "soft": _light((-30, 34), 0.0, 0.72, 0.1),
    "rembrandt": _light((-48, 46), 0.9, 0.24, 0.1, 0.5),
    "butterfly": _light((0, 56), 0.75, 0.42, 0.25, 0.75),
    "loop": _light((-28, 32), 0.7, 0.45, 0.15, 0.85),
    "split": _light((-90, 0), 1.0, 0.1, 0.0, 0.5),
    "broad": _light((34, 26), 0.8, 0.32, 0.1, 0.75),
    "short": _light((-60, 26), 0.8, 0.28, 0.1, 0.65),
    "practical": _light((-70, 20), 0.6, 0.32, 0.2, 0.55, (1.0, 0.86, 0.64), (0.72, 0.78, 1.0), glow="lamp"),
    "motivated": _light((-80, 30), 0.7, 0.34, 0.15, 0.7, (1.0, 0.93, 0.76), (0.8, 0.86, 1.0), glow="shaft"),
    "bounce": _light((30, -20), 0.0, 0.78, 0.0, 0.95, (1.0, 0.98, 0.92)),
    "negative_fill": _light((-60, 28), 0.6, 0.14, 0.0, 0.9),
    "chiaroscuro": _light((-72, 40), 1.0, 0.05, 0.1, 0.16, (1.0, 0.92, 0.74)),
    "volumetric": _light((-60, 52), 0.6, 0.36, 0.5, 0.55, glow="shafts"),
    "silhouette": _light((180, 20), 0.2, 0.5, 0.0, 1.0, dark=True),
    "natural": _light((-35, 50), 0.3, 0.62, 0.05),
    "available": _light((-10, 60), 0.2, 0.42, 0.0, 0.7),
    "color_contrast": _light((-75, 20), 0.6, 0.6, 0.5, 0.45, (1.0, 0.72, 0.46), (0.3, 0.72, 1.0)),
    "high_contrast": _light((-50, 40), 1.0, 0.14, 0.4, 0.42),
    "day_for_night": _light((-120, 40), 0.6, 0.45, 0.3, 0.75, grade="night"),
    "night_for_day": _light((-40, 50), 0.4, 0.7, 0.1, 1.0, grade="day"),
}  # fmt: skip
ONE = (
    "light",
    "time",
    "through",
    "special",
    "glass",
    "cover",
)  # the same all through a shot
PARTS = ("size", "angle", "side", "roll", "on", "over", "past", "lens", "focus", "frame", "move", *ONE)  # fmt: skip
TABLES = {"size": SIZES, "angle": ANGLES, "light": LIGHTS, "focus": BLUR, "frame": FRAMES, "through": THROUGH, "glass": GLASS,
          "special": SPECIAL, "time": TIMES, "cover": COVERS, "past": PAST, "on": ON, "over": PEOPLE}  # fmt: skip


# ---------- words ----------


def plain(text):
    """A name as it is looked up: no capitals, no signs."""
    text = str(text).lower().replace("’", "'").replace("œ", "oe")
    return re.sub(r"\s+", " ", re.sub(r"[-_/']+", " ", text)).strip()


def parts_of(how):
    """'size=medium lens=50' as {size: medium, lens: 50}."""
    out = {}
    for x in how.split():
        k, v = x.split("=")
        out[k] = float(v) if re.fullmatch(r"-?[\d.]+", v) else v
    return out


@functools.cache
def known():
    """{name: row} of the library, with all its other names; the first row of two has the name."""
    out = {}
    for row in library.rows():
        for name in (row["name"], *row["also"], row["thai"]):
            out.setdefault(plain(name), row)
    for name in list(out):  # "medium close up shot", "low key lighting"
        for more in (" shot", " angle", " lens", " focus", " lighting", " light", " movement"):  # fmt: skip
            if name.endswith(more):
                out.setdefault(name.removesuffix(more), out[name])
            else:
                out.setdefault(name + more, out[name])
    return out


def split_names(text):
    return [x.strip() for x in re.split(r"[·•|,+;\n]+|\s/\s", text) if x.strip()]


def said(text, where, fail):
    """The parts of a line of names."""
    out, moves = {}, []
    for name in split_names(text):
        if m := re.fullmatch(r"(\d+(?:\.\d+)?)\s*mm", name.lower()):
            out["lens"] = float(m[1])
            continue
        row = known().get(plain(name))
        if not row:
            import difflib

            near = difflib.get_close_matches(plain(name), known(), 3, 0.6)
            fail(f"{where}: no {name!r}: " + (f"is it {' or '.join(near)}?" if near else "FILM=1 makes the book with all the names"))  # fmt: skip
        how = row["how"]
        if how[0] in "@>=-":
            say = {"@": "that is not in film: but", ">": "another tool makes that:", "=": "nothing to switch on:", "-": "not for a drawn character:"}  # fmt: skip
            fail(f"{where}: {row['name']}: {say[how[0]]} {how[2:]}")
        parts = parts_of(how)
        if "move" in parts:
            moves.append(parts.pop("move"))
        out |= parts
    if moves:
        out["move"] = moves
    return out


# ---------- reading ----------


def num(v, where, low, high, fail):
    if isinstance(v, bool) or not isinstance(v, int | float) or not low <= v <= high:
        fail(f"{where}: a number from {low:g} to {high:g}")
    return float(v)


def read_move(v, where, seconds, fail):
    v = {"kind": v} if isinstance(v, str) else v
    if not isinstance(v, dict) or set(v) - {"kind", "at", "seconds", "much"}:
        fail(f"{where}: a name, or {{kind, at, seconds, much}}")
    kind = str(v.get("kind", "")).lower().replace("-", "_").replace(" ", "_")
    if kind not in MOVES:
        row = known().get(plain(v.get("kind", "")))
        kind = parts_of(row["how"]).get("move") if row and row["how"][0] not in "@>=-" else None  # fmt: skip
        if not kind:
            fail(f"{where}: {', '.join(MOVES)}, not {v.get('kind')!r}")
    out = {"kind": kind}
    if "at" in v:
        out["at"] = num(v["at"], f"{where}.at", 0, seconds, fail)
    if "seconds" in v:
        out["seconds"] = num(v["seconds"], f"{where}.seconds", 0.05, 60, fail)
    if "much" in v:
        out["much"] = num(v["much"], f"{where}.much", 0.1, 4, fail)
    return out


def read_one(v, where, seconds, fail):
    """One camera: {part: value} of what is said about it."""
    if isinstance(v, str):
        v = {"use": v}
    if not isinstance(v, dict):
        fail(f"{where}: a line of names, or a table of {', '.join(PARTS)}")
    if more := sorted(set(v) - {"use", "at", "blend", "much", "rack", "when", *PARTS}):
        fail(f"{where}: no {', '.join(map(str, more))} in film: it has use, at, blend, much, rack, when, {', '.join(PARTS)}")  # fmt: skip
    out = said(v["use"], f"{where}.use", fail) if "use" in v else {}
    out |= {k: x for k, x in v.items() if k in PARTS}
    for k, table in TABLES.items():
        if k not in out:
            continue
        x = str(out[k]).lower().replace("-", "_").replace(" ", "_")
        if x not in table:
            row = known().get(plain(out[k]))
            x = parts_of(row["how"]).get(k) if row and row["how"][0] not in "@>=-" else x  # fmt: skip
        if x not in table:
            fail(f"{where}.{k}: {', '.join(table)}, not {out[k]!r}")
        out[k] = x
    if "lens" in out and out["lens"] not in LENSES:
        lens = out["lens"]
        if isinstance(lens, str) and re.fullmatch(r"[\d.]+ ?mm", lens.lower()):
            lens = float(lens.lower().removesuffix("mm"))
        out["lens"] = num(lens, f"{where}.lens (millimetres, macro, fisheye or ortho)", 8, 800, fail)  # fmt: skip
    if "side" in out:
        out["side"] = num(out["side"], f"{where}.side (degrees round them)", -360, 360, fail)  # fmt: skip
    if "roll" in out:
        out["roll"] = num(out["roll"], f"{where}.roll (degrees)", -180, 180, fail)
    if "move" in out:
        rows = out["move"] if isinstance(out["move"], list) else [out["move"]]
        if not 1 <= len(rows) <= 3:
            fail(f"{where}.move: one to three at a time")
        out["move"] = [read_move(x, f"{where}.move", seconds, fail) for x in rows]
    if "rack" in v:  # rack: [friend, me], when: the second it goes over
        rack = v["rack"]
        if not isinstance(rack, list) or len(rack) != 2 or set(rack) - set(PEOPLE):
            fail(f"{where}.rack: from whom to whom, like [friend, me]")
        out |= {"rack": rack, "focus": "rack"}
    if "when" in v:
        out["when"] = num(v["when"], f"{where}.when", 0, seconds, fail)
    if "much" in v:
        out["much"] = num(v["much"], f"{where}.much", 0.1, 20, fail)
    out["at"] = num(v.get("at", 0), f"{where}.at", 0, seconds, fail)
    out["blend"] = num(v.get("blend", 0), f"{where}.blend", 0, 30, fail)
    return out


def read(v, where, seconds, there, lines, fail):
    """film: of a shot: {views: [camera after camera], and what is the same all through it}. there: who is in it."""
    if v is None:
        return None
    rows = [read_one(x, where, seconds, fail) for x in (v if isinstance(v, list) else [v])]  # fmt: skip
    if not rows:
        fail(f"{where}: at least one camera")
    out = {}
    for k in (*ONE, "much"):
        found = {x[k] for x in rows if k in x}
        if len(found) > 1:
            fail(f"{where}.{k}: the same all through a shot, not {' and '.join(sorted(map(str, found)))}: make two shots")  # fmt: skip
        if found:
            out[k] = found.pop()
        rows = [{a: b for a, b in x.items() if a != k} for x in rows]
    if out.get("cover"):
        if "friend" not in there:
            fail(
                f"{where}.cover: it goes from one to the other: it needs friend: or talk:"
            )
        if len(rows) > 1:
            fail(
                f"{where}.cover: it makes the list of cameras by itself: leave the others out"
            )
        rows = covered(out.pop("cover"), lines, seconds, rows[0])
    if rows[0]["at"] or rows[0]["blend"]:
        fail(f"{where}: the first camera is there from the start: no at and no blend")
    for a, b in itertools.pairwise(rows):
        if b["at"] - a["at"] < 0.2:
            fail(f"{where}: one camera after another, at least 0.2 s each")
        if b["blend"] > b["at"] - a["at"] + 1e-9:
            fail(f"{where}: blend: {b['blend']:g} is longer than the camera before it is there")  # fmt: skip
    if seconds - rows[-1]["at"] < 0.2:
        fail(f"{where}: the last camera begins at the end of the shot")
    for x in rows:
        if x.get("on") == "third" and "third" not in there or x.get("on") == "friend" and "friend" not in there:  # fmt: skip
            fail(f"{where}: on: {x['on']} is not in this shot")
        if x.get("over"):
            other = x.get("on", "me")
            if x["over"] == other or not {x["over"], other} <= set(there) | {"me"}:
                fail(f"{where}.over: over the shoulder of one at the other: both have to be in the shot")  # fmt: skip
        for who in x.get("rack", ()):
            if who not in {"me", *there}:
                fail(f"{where}.rack: {who} is not in this shot")
        if x.get("lens") == "fisheye" and any(m["kind"].endswith("zoom") or m["kind"].startswith("zoom") for m in x.get("move", [])):  # fmt: skip
            fail(f"{where}: a fisheye does not zoom: move: dolly_in")
    if out.get("special") == "mirror":  # their back, and the glass beside them
        rows = [
            {"side": 150.0, "frame": "beside", "size": "medium_wide", **x} for x in rows
        ]
    if out.get("special") == "grid":
        if len(rows) > 4:
            fail(f"{where}: four cameras at once, not {len(rows)}")
        dark = LIGHTS.get(out.get("light"), {}).get("dark")
        if dark or out.get("time") in ("trail", "exposure", "step") or any(x.get("focus") == "diopter" for x in rows):  # fmt: skip
            fail(f"{where}: four cameras at once go without a silhouette, a split diopter and time: trail, exposure or step")  # fmt: skip
    if out.get("special") == "forced" and "friend" not in there:
        fail(f"{where}: forced perspective needs two: friend:")
    if (
        out.get("special") == "grid" and len(rows) == 1
    ):  # the same moment from four sides
        first = rows[0]
        rows = [{**first, **x, "at": 0.0, "blend": 0.0} for x in ({"size": "full"}, {"size": "medium", "side": 35.0}, {"size": "close"}, {"size": "medium", "angle": "high"})]  # fmt: skip
    return {**out, "views": rows}


def covered(kind, lines, seconds, base):
    """The cameras of a talk: both, then who speaks, never a cut for less than 0.8 s. All of them stay on one
    side of the line between the two."""
    other = {"me": "friend", "friend": "me", "third": "me"}
    turns = [(max(0.0, x["at"] - 0.1), x["who"]) for x in lines or []]
    if not turns:
        turns = [(seconds * k / 4, w) for k, w in enumerate(("me", "friend", "me", "friend"))]  # fmt: skip
    keep = {k: v for k, v in base.items() if k in ("lens", "focus", "move", "frame")}

    def one(who, n):
        over = {"on": who, "over": other[who]}
        alone = {"on": who, "size": "medium_close"}
        return {
            "reverse": over,
            "cross": alone,
            "master": {**alone, "size": "medium" if n < 3 else "close"},
            "sitcom": {"on": who, "size": "medium"},
            "full": over
            if n < 3
            else {
                **alone,
                "size": "close" if n % 3 == 0 else "medium_close",
            },
        }[kind]

    wide = {
        "on": "both",
        "size": "full" if kind in ("master", "sitcom") else "medium_wide",
    }
    out = [] if kind == "cross" else [{**keep, **wide, "at": 0.0, "blend": 0.0}]
    for n, (at, who) in enumerate(turns, 1):
        if out and (at - out[-1]["at"] < 0.8 or out[-1].get("on") == who):
            continue
        if out and seconds - at < 0.6:
            break
        out.append({**keep, **one(who, n), "at": round(at, 3) if out else 0.0, "blend": 0.0})  # fmt: skip
    return out


# ---------- time ----------


def warped(film, seconds, fps, frames):
    """The second of the scene that each picture shows, or None when time goes as usual."""
    kind = film.get("time")
    if kind in (None, "blur", "trail", "exposure"):
        return None
    much, step = film.get("much"), 1 / fps
    t = [i * step for i in range(frames)]
    if kind == "reverse":
        return t[::-1]
    if kind == "loop":
        n = max(0.4, seconds / (much or 3))
        return [x % n for x in t]
    if kind in ("stop", "staccato", "step"):
        hold = 1 / (much or {"stop": 8, "staccato": 12, "step": 8}[kind])
        return [int(x / hold + 1e-6) * hold for x in t]
    if kind == "jump":  # three times, a part of a second is gone
        gone = (much or 1) * 0.7
        return [x + gone * min(3, int(x / (seconds / 4) + 1e-6)) for x in t]
    if kind == "freeze":
        a, b = seconds * 0.4, min(seconds, seconds * 0.4 + (much or 1.2))
        return [x if x < a else a if x < b else x - (b - a) for x in t]
    if kind == "bullet":
        a, b = seconds * 0.25, seconds * 0.8
        return [x if x < a else a if x < b else a + x - b for x in t]
    if kind == "ramp":  # fast, slow in the middle, fast

        def speed(x):
            k = math.exp(-(((x / seconds - 0.5) / 0.17) ** 2))
            return 1.9 - (1.9 - 0.22) * k

    else:
        even = {"slow": 0.4, "fast": 2.5, "lapse": 8.0}[kind]
        even = min(0.95, much) if kind == "slow" and much else much or even

        def speed(_x):
            return even

    out, u = [], 0.0
    for x in t:
        out.append(u)
        u += speed(x) * step
    return out


def lasts(film, seconds, fps=30):
    """How many seconds of the scene a shot of so many seconds shows."""
    u = warped(film, seconds, fps, max(2, math.ceil(seconds * fps))) if film else None
    return max(u) + 1 / fps if u else seconds


def clock(film, seconds, fps=30):
    """What says at which second of the clip a second of the scene is reached, or None when time goes as usual."""
    u = warped(film, seconds, fps, max(2, math.ceil(seconds * fps))) if film else None
    if not u:
        return None
    if film["time"] in ("reverse", "loop", "lapse"):  # nothing goes on in them
        return lambda _at: seconds
    return lambda at: min(seconds, bisect.bisect_left(u, at) / fps)


def heard(cues, film, seconds, ends=False, fps=30):
    """[(second, sound, dB)] of the scene, at the second at which the clip shows them; what is not seen
    going forward is not heard. ends: the last thing of a cue is the second at which it ends, or None."""
    u = warped(film, seconds, fps, max(2, math.ceil(seconds * fps))) if film else None
    if not u:
        return cues
    if film["time"] in ("reverse", "loop", "lapse"):
        return []
    near = max(
        0.12, (1.1 if film["time"] == "jump" else 2.6) / fps
    )  # not what a jump left out
    out = []
    for at, *rest in cues:
        i = bisect.bisect_left(u, at)
        if i < len(u) and u[i] - at < near:
            if ends and rest[-1] is not None:
                k = bisect.bisect_left(u, rest[-1])
                rest = [*rest[:-1], round(min(seconds, k / fps), 3)]
            out.append((round(i / fps, 3), *rest))
    return out


# ---------- where the camera is ----------


def ease(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def heights(b):
    """The heights of the parts of a body b: {x, y, eye, big, hip, yaw}."""
    r, eye, hip = b["big"], b["eye"], max(0.12, b["hip"])
    chin = eye - 0.25 * r
    hip = min(hip, chin - 0.1)
    up = chin - hip
    return {"feet": -0.04, "ground": 0.1, "shin": 0.22 * hip, "knee": 0.5 * hip, "thigh": 0.74 * hip, "hip": hip,
            "waist": hip + 0.12 * up, "chest": hip + 0.42 * up, "shoulder": hip + 0.74 * up, "chin": chin, "eyes": eye,
            "top": eye + 0.36 * r}  # fmt: skip


def turn(a):
    return (a + 180) % 360 - 180


def group(view, bodies):
    """(those it is about, their middle x and y)."""
    on = view.get("on")
    if on in PEOPLE and on in bodies:
        names = [on]
    elif on == "both" or (on in (None, "place") and not view.get("over")):
        names = list(bodies)
    else:
        names = ["me" if "me" in bodies else next(iter(bodies))]
    rows = [bodies[n] for n in names]
    left, right = min(b["x"] for b in rows), max(b["x"] for b in rows)
    return rows, (left + right) / 2, sum(b["y"] for b in rows) / len(rows)


def azimuth(view, rows, walks):
    """The side the camera is on, in degrees: -90 is in front of the place, 0 is to the right."""
    along = ALONG.get(view.get("frame"))
    if along is not None:
        faces = 0 if walks and view["frame"] != "two_point" else along
        return faces + view.get("side", 0)
    if view.get("frame") == "s_curve":  # the road goes away from them, whatever they do
        return -90.0 + view.get("side", 0)
    faces = -90.0 if len(rows) > 1 else math.degrees(rows[0]["yaw"])
    side = view.get("side")
    if side is None:
        if walks:
            return -77.0
        return faces + max(-24, min(24, turn(-90 - faces))) if abs(turn(-90 - faces)) > 1 else -82.0  # fmt: skip
    way = 1 if math.sin(math.radians(faces + abs(side))) <= math.sin(math.radians(faces - abs(side))) + 1e-9 else -1  # fmt: skip
    return faces + way * side


def framed(view, bodies, size, lift=0):
    """(how high the picture is in metres, the height of its middle, how far aside it looks)."""
    rows, x, y = group(view, bodies)
    aspect, on = size[0] / size[1], view.get("on")
    name = view.get("size") or ("medium_close" if view.get("over") else "cowboy" if len(rows) == 1 else "medium_wide")  # fmt: skip
    r = max(b["big"] for b in rows)
    if on in ("hand", "feet"):
        spot = rows[0]["hand"] if on == "hand" else (rows[0]["x"], rows[0]["y"], 0.12)
        high = {"detail": 0.62, "macro": 0.3}.get(name, 0.75)
        return max(high, 0.42 / aspect), spot[2], spot[0], spot[1]
    low, heads = SIZES[name]
    parts = [heights(b) for b in rows]
    top, eye = max(p["top"] for p in parts), sum(p["eyes"] for p in parts) / len(parts)
    least = 0.72 * r * heads / aspect if heads else 0
    if name in FAR:
        high = top * FAR[name]
        middle = high * (0.5 - (0.2 if name == "wide" else 0.3))
    elif low:
        bottom = min(p[low] for p in parts)
        high = max((top - bottom) / 0.87, least)
        middle = top + 0.09 * high - high / 2
        if name == "close":
            middle = eye - 0.05 * high
    else:
        close = {"big_close": 0.62, "choker": 0.42, "extreme_close": 0.24, "macro": 0.12, "detail": 0.6}[name] * r  # fmt: skip
        high = max(close, least)
        middle = eye - {"big_close": 0.04, "choker": 0.05}.get(name, 0.0) * r
    if len(rows) == 1 and rows[0].get("flat") is not None and name in (*FAR, "full", "medium_wide", "cowboy"):  # fmt: skip
        # somebody in bed is long, not high
        x, middle = rows[0]["flat"], eye
        high = max(high, (2.1 + 0.4 * r) / aspect)
    if len(rows) > 1:  # all of them, from side to side
        wide = max(b["x"] for b in rows) - min(b["x"] for b in rows) + 1.05 * r
        need = wide / aspect
        if need > high:
            middle += (need - high) * 0.12
            high = need
    if lift:  # words are over them
        if low == "feet":
            high *= 1 + 0.07 * lift
        middle += 0.08 * lift * high
    return high, middle, x, y


def noise(t, seed):
    """A hand that holds a camera: -1 to 1, slow and never the same."""
    return sum(math.sin(t * f + seed * p) * a for f, p, a in ((1.7, 1.3, 0.5), (3.1, 2.9, 0.3), (6.3, 4.1, 0.2)))  # fmt: skip


def moved(view, t, long, high, wide, seen):
    """What the moves do at a second t of a camera that is there for long seconds."""
    m = {"az": 0.0, "el": 0.0, "far": 1.0, "zoom": 1.0, "pan": 0.0, "tilt": 0.0, "roll": 0.0, "lat": 0.0, "up": 0.0, "swing": 0.0, "climb": 0.0, "digital": 1.0}  # fmt: skip
    for row in view.get("move", []):
        kind, much = row["kind"], row.get("much", 1.0)
        at = row.get("at", {"crash_zoom": long * 0.4, "shake": min(0.5, long * 0.3)}.get(kind, 0.0))  # fmt: skip
        usual = {"whip_pan": 0.3, "whip_tilt": 0.3, "crash_zoom": 0.2, "shake": 0.7}.get(kind, max(0.1, long - at))  # fmt: skip
        k0 = (t - at) / max(1e-6, row.get("seconds", usual))
        k = ease(k0)
        left = 1 - k

        def between(a, b, k=k):
            return a * (b / a) ** k

        if kind in ("push_in", "dolly_in", "fly_through", "hyper"):
            a = {"push_in": 1.28, "dolly_in": 1.9, "fly_through": 3.6, "hyper": 3.0}[
                kind
            ]
            m["far"] *= between(1 + (a - 1) * much, 1)
            if kind == "hyper":
                m["lat"] += 0.012 * high * math.sin(t * 23)
        elif kind in ("pull_out", "dolly_out"):
            m["far"] *= between(1, 1 + (0.5 if kind == "pull_out" else 1.2) * much)
        elif kind in ("pan_left", "pan_right"):  # it ends on them
            m["pan"] += (
                (-1 if kind == "pan_right" else 1) * seen[0] * 0.95 * much * left
            )
        elif kind in ("tilt_up", "tilt_down"):
            m["tilt"] += (-1 if kind == "tilt_up" else 1) * seen[1] * 0.8 * much * left
        elif kind == "whip_pan":
            m["pan"] -= 80 * much * (1 - min(1, max(0, k0))) ** 2
        elif kind == "whip_tilt":
            m["tilt"] += 55 * much * (1 - min(1, max(0, k0))) ** 2
        elif kind == "roll":
            m["roll"] += 40 * much * left
        elif kind in ("truck_left", "truck_right", "reveal"):
            way = -1 if kind == "truck_right" else 1
            m["lat"] += way * wide * much * (1.15 * left if kind == "reveal" else 0.62 * left - 0.12 * k)  # fmt: skip
        elif kind == "parallax":
            m["swing"] += 0.55 * wide * much * (1 - 2 * k)
        elif kind in ("pedestal_up", "boom"):
            m["up"] -= (0.55 if kind == "pedestal_up" else 0.85) * high * much * left
        elif kind == "pedestal_down":
            m["up"] += 0.55 * high * much * left
        elif kind == "arc":
            m["az"] += 34 * much * (2 * k - 1)
        elif kind == "orbit":
            m["az"] += 180 * much * k
        elif kind == "circle":
            m["az"] += 360 * much * (0.7 * max(0, min(1, k0)) + 0.3 * k)
        elif kind in ("crane_up", "crane_down"):
            k = k if kind == "crane_up" else left
            m["el"] += 36 * much * k
            m["far"] *= 1 + 1.1 * much * k
        elif kind == "jib":
            m["el"] += (42 * k - 20) * much
        elif kind == "rise":
            m["el"] += 62 * much * k
            m["far"] *= 1 + 2.4 * much * k
        elif kind in ("dive", "flyover"):
            m["el"] += (72 if kind == "dive" else 30) * much * left + (0 if kind == "dive" else 26 * k)  # fmt: skip
            m["far"] *= between(1 + (3.2 if kind == "dive" else 5.0) * much, 1 if kind == "dive" else 1.3)  # fmt: skip
        elif kind == "spiral":
            m["az"] += 300 * much * k
            m["el"] += 52 * left
            m["far"] *= between(2.6, 1)
        elif kind in ("handheld", "documentary", "free"):
            hand = much * (0.6 if kind == "free" else 1.0)
            m["pan"] += 0.9 * hand * noise(t, 1)
            m["tilt"] += 0.8 * hand * noise(t, 2)
            m["roll"] += 0.7 * hand * noise(t, 3)
            m["lat"] += 0.012 * high * hand * noise(t, 4)
            m["up"] += 0.012 * high * hand * noise(t, 5)
            if kind == "documentary":  # it looks for the picture, then finds it
                m["zoom"] *= 1 + 0.28 * ease((t - long * 0.45) / 0.5)
                m["pan"] += 0.16 * seen[0] * (1 - ease((t - long * 0.4) / 0.6))
            if kind == "free":
                m["az"] += 45 * k - 25
                m["el"] += 14 * left
                m["far"] *= between(1.5, 1)
        elif kind == "steadicam":
            m["up"] += 0.008 * high * much * math.sin(t * 1.9)
            m["lat"] += 0.01 * high * much * math.sin(t * 1.1)
        elif kind == "shake" and 0 <= t - at:
            hard = much * math.exp(-(t - at) * 3 / row.get("seconds", 0.7))
            m["pan"] += 2.4 * hard * math.sin((t - at) * 61)
            m["tilt"] += 2.8 * hard * math.sin((t - at) * 47 + 1)
            m["roll"] += 1.6 * hard * math.sin((t - at) * 39 + 2)
        elif kind in ("zoom_in", "slow_zoom", "crash_zoom"):
            a = {"zoom_in": 0.55, "slow_zoom": 0.8, "crash_zoom": 0.42}[kind]
            m["zoom"] *= between(max(0.1, 1 - (1 - a) * much), 1)
        elif kind == "zoom_out":
            m["zoom"] *= between(1, max(0.1, 1 - 0.48 * much))
        elif kind == "dolly_zoom":  # the same size all the time, another lens
            far = between(1, max(0.2, 1 - 0.62 * min(1.2, much)))
            m["far"] *= far
            m["zoom"] *= far
        elif kind == "breathing":
            m["zoom"] *= 1 + 0.035 * much * ease((t - long * 0.4) / 0.5)
    return m


def direction(az, el):
    a, e = math.radians(az), math.radians(el)
    return (math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))


WALL = 2.95  # nothing goes further back than this: there are the walls and the things of a place
FLOOR = 0.07


def past_one(view, bodies, size, lift):
    """Over the shoulder, the hip or the head of one, at the other: (at, to, lens, aside)."""
    a, b = bodies[view.get("on", "me")], bodies[view["over"]]
    ux, uy = b["x"] - a["x"], b["y"] - a["y"]
    long = max(0.3, math.hypot(ux, uy))
    ux, uy = ux / long, uy / long
    nx, ny = (uy, -ux) if -ux < 0 else (-uy, ux)
    r, h = b["big"], heights(b)
    high, middle, *_ = framed({**view, "over": None, "on": view.get("on", "me"), "size": view.get("size") or "medium_close"}, bodies, size, lift)  # fmt: skip
    how = view.get("past", "shoulder")
    back, aside, z, more = {
        "shoulder": (2.0, 1.05, h["eyes"] + 0.04, 1.16),
        "edge": (2.0, 1.3, h["eyes"], 1.0),
        "hip": (1.5, 0.72, h["hip"] + 0.02, 1.5),
        "head": (2.4, 0.05, h["top"] + 1.9, 1.8),
    }[how]
    aside *= 1.3 if r < 1.2 else 1.0  # beside a small head there is more to see round
    back, aside, high = back * (0.6 + 0.4 * r), aside * r, high * more
    at = [b["x"] + ux * back + nx * aside, b["y"] + uy * back + ny * aside, z]
    to = [a["x"], a["y"], middle]
    # the one in front is on the side the camera went away from
    right = (to[1] - at[1], at[0] - to[0])
    way = 1 if right[0] * (b["x"] - at[0]) + right[1] * (b["y"] - at[1]) > 0 else -1
    return at, to, high, 0 if how == "head" else way


def look(
    view,
    bodies,
    size,
    t,
    long,
    walks=False,
    lift=0,
    inside=True,
    raw=None,
    mirrored=True,
):
    """The camera at a second t: {at, to, lens, roll, shift: [x, y], high, kind}. bodies: where they are now;
    raw: the same without smoothing, for a camera that is fixed to a body."""
    w, h = size
    tall_film = 36.0 if h >= w else 36.0 * h / w  # how much of the film is the height
    angle, el = view.get("angle"), 0.0
    level = None
    lens = view.get("lens")
    kind = {"fisheye": "fisheye", "ortho": "ortho"}.get(lens, "usual")
    if angle:
        el, level, usual = ANGLES[angle]
        lens = lens or usual
    lens = LENSES.get(lens, lens) or 40.0
    kinds = {m["kind"] for m in view.get("move", [])}
    if raw and kinds & {"snorricam", "mounted"}:
        bodies = raw
    rows, *_ = group(view, bodies)
    high, middle, x, y = framed(view, bodies, size, lift)
    aside = 0
    if view.get("over"):
        at, to, high, aside = past_one(view, bodies, size, lift)
        d = [p - q for p, q in zip(at, to)]
        far = math.dist(at, to)
        az, el = math.degrees(math.atan2(d[1], d[0])), math.degrees(math.asin(d[2] / far))  # fmt: skip
        x, y, middle, level = *to, None
        lens = far * tall_film / high
    else:
        az = azimuth(view, rows, walks)
        far = high * lens / tall_film
        if view.get("on") == "place":  # past them, at the place itself
            x, high, middle = x + 4.2, max(high, 2.6), 1.6
            far = high * lens / tall_film
    if kind == "fisheye":
        far = max(0.62, high * 0.24) * max(1, w / h)
    seen = (2 * math.degrees(math.atan(tall_film * w / h / 2 / lens)), 2 * math.degrees(math.atan(tall_film / 2 / lens)))  # fmt: skip
    m = moved(view, t, long, high, high * w / h, seen)
    if "snorricam" in kinds:  # it leans and hops with the body
        b = rows[0]
        m["roll"] += math.degrees(b.get("lean", 0)) * 0.8 + 5 * math.sin(b.get("beat", t * 5))  # fmt: skip
        m["lat"] += 0.03 * math.sin(b.get("beat", t * 5))
    az, far = az + m["az"], far * m["far"]
    if not SIZES.get(view.get("size"), (1,))[0] and view.get("on") not in ("hand", "feet", "place"):  # fmt: skip
        # so close, the face counts, not the middle of the head; in macro one eye
        a, r = math.radians(az), rows[0]["big"]
        aside_ = 0.1 * r if view["size"] == "macro" else 0
        x, y = x + 0.27 * r * math.cos(a) - aside_ * math.sin(a), y + 0.27 * r * math.sin(a) + aside_ * math.cos(a)  # fmt: skip
    if level is not None:  # as high as that part of the body, and turned to them
        z = max(FLOOR, heights(rows[0])[level]) - middle
        el = math.degrees(math.asin(max(-0.9, min(0.9, z / max(0.2, far)))))
    el = max(-80, min(89.4, el + m["el"]))
    d = direction(az, el)
    to = [x, y, middle]
    at = [p + q * far for p, q in zip(to, d)]
    right = (-math.sin(math.radians(az)), math.cos(math.radians(az)))
    for k in (0, 1):
        at[k] += right[k] * (m["lat"] + m["swing"])
        to[k] += right[k] * m["lat"]
    at[2] += m["up"]
    to[2] += m["up"]
    zoom = m["zoom"]
    if kind != "ortho" and inside:
        at, zoom = kept_in(at, to, zoom, mirrored)
    at[2] = max(FLOOR, at[2])
    lens *= zoom
    if m["pan"] or m["tilt"]:
        to = turned(at, to, m["pan"], m["tilt"])
    u, v = FRAMES.get(view.get("frame"), (0, 0))
    room = max(0.0, 1 - 0.74 * max(b["big"] for b in rows) / (high * w / h)) / 2 if view.get("on") not in ("hand", "feet", "place") else 0.5  # fmt: skip
    if u:
        # who looks to the right stands on the left; straight at the camera: on the left too
        faces = rows[0]["yaw"] if not walks else 0.0
        goes = math.cos(faces) * right[0] + math.sin(faces) * right[1]
        u = -u if goes > -0.12 and view["frame"] != "beside" else u
        u = max(-room, min(room, u))
    elif aside:
        u = -aside * min(0.21, room)
    big = max(w, h)
    return {"at": at, "to": to, "lens": lens, "roll": view.get("roll", 0) + m["roll"], "shift": [-u * w / big, -v * h / big],
            "high": high / (zoom or 1) * m["far"], "kind": kind}  # fmt: skip


def turned(at, to, pan, tilt):
    """What it looks at when it is turned to the right and up by degrees."""
    d = [b - a for a, b in zip(at, to)]
    far = math.hypot(*d)
    az = math.atan2(d[1], d[0]) - math.radians(pan)
    el = math.asin(max(-1, min(1, d[2] / max(1e-6, far)))) + math.radians(tilt)
    el = max(-1.55, min(1.55, el))
    return [at[0] + far * math.cos(el) * math.cos(az), at[1] + far * math.cos(el) * math.sin(az), at[2] + far * math.sin(el)]  # fmt: skip


def kept_in(at, to, zoom, mirrored=True):
    """A camera that would be behind a wall comes nearer and gets a wider lens: the size stays."""
    k = 1.0
    if at[1] > WALL and at[1] > to[1]:
        k = max(0.12, (WALL - to[1]) / (at[1] - to[1]))
    front = -(WALL + 2 * MIRROR)
    if mirrored and at[1] < front:
        k = min(k, (front - to[1]) / (at[1] - to[1]))
    if k >= 1:
        return at, zoom
    return [b + (a - b) * k for a, b in zip(at, to)], zoom * k


MIRROR = (
    4.5  # the place is there a second time in front of them, turned round at y = -this
)


def blended(a, b, k):
    """From one camera to the next. It goes round what they look at, not through it."""
    k = ease(k)
    out = {n: [x + (y - x) * k for x, y in zip(a[n], b[n])] for n in ("to", "shift")}
    pa, pb = ([p - q for p, q in zip(c["at"], c["to"])] for c in (a, b))
    fa, fb = math.hypot(*pa), math.hypot(*pb)
    aa, ab = (math.atan2(p[1], p[0]) for p in (pa, pb))
    ea, eb = (math.asin(max(-1, min(1, p[2] / f))) for p, f in ((pa, fa), (pb, fb)))
    way = (ab - aa + math.pi) % (2 * math.pi) - math.pi
    far, az, el = fa * (fb / fa) ** k, aa + way * k, ea + (eb - ea) * k
    out["at"] = [out["to"][0] + far * math.cos(el) * math.cos(az), out["to"][1] + far * math.cos(el) * math.sin(az), max(FLOOR, out["to"][2] + far * math.sin(el))]  # fmt: skip
    out["lens"] = a["lens"] * (b["lens"] / a["lens"]) ** k
    out["high"] = a["high"] * (b["high"] / a["high"]) ** k
    out["roll"] = a["roll"] + (b["roll"] - a["roll"]) * k
    out["kind"] = b["kind"] if k > 0.5 else a["kind"]
    return out


def smooth(rows, sigma, late=0.0):
    """A track (a list of lists of numbers) without its jumps. sigma, late: in pictures."""
    if sigma < 0.3 and not late:
        return rows
    n, reach = len(rows), max(1, math.ceil(sigma * 2.5))
    share = [math.exp(-0.5 * (k / max(0.3, sigma)) ** 2) for k in range(-reach, reach + 1)]  # fmt: skip
    out = []
    for i in range(n):
        c = i - late
        took = [rows[max(0, min(n - 1, round(c + k)))] for k in range(-reach, reach + 1)]  # fmt: skip
        out.append([sum(s * r[j] for s, r in zip(share, took)) / sum(share) for j in range(len(rows[0]))])  # fmt: skip
    return out


KEPT = ("x", "y", "eye", "hip", "hx", "hy", "hz")


def followed(track, fps, sigma, late=0.0):
    """[{who: body}] of every picture, smooth enough for a camera to follow."""
    out = [{} for _ in track]
    for who in track[0]:
        rows = []
        for t in track:
            b = t[who]
            rows.append([b["x"], b["y"], b["eye"], b["hip"], *b["hand"]])
        for i, r in enumerate(smooth(rows, sigma * fps, late * fps)):
            v = dict(zip(KEPT, r))
            out[i][who] = {**track[i][who], **{k: v[k] for k in ("x", "y", "eye", "hip")}, "hand": (v["hx"], v["hy"], v["hz"])}  # fmt: skip
    return out


def takes(
    film, track, size, fps, seconds, frames, walks=False, lift=0, only=None, inside=True
):
    """The camera of every picture of the shot. track: [{who: body}] of every one of them; only: of the grid,
    which of the cameras."""
    views = film["views"]
    grid = film.get("special") == "grid"
    out = []
    tracks = {}

    def body(view, i, first, last):
        kinds = {m["kind"] for m in view.get("move", [])}
        if kinds == {"static"}:  # it stays where it is while they go by
            return track[min(len(track) - 1, (first + last) // 2)]
        late = 0.3 if "lag" in kinds else 0.0
        sigma = 0.32 if kinds & {"steadicam", "lag", "free"} else 0.2 if "gimbal" in kinds else 0.13  # fmt: skip
        if film.get("time") in (
            "lapse",
            "loop",
            "jump",
        ):  # who leaps from place to place is not met half way
            late, sigma = 0.0, 0.0
        if (sigma, late) not in tracks:
            tracks[sigma, late] = followed(track, fps, sigma, late)
        return tracks[sigma, late][i]

    for i in range(frames):
        t = i / fps
        n = only if grid and only is not None else max(k for k, v in enumerate(views) if v["at"] <= t + 1e-6)  # fmt: skip

        def cam(n, i=i, t=t):
            v = views[n]
            end = seconds if grid or n + 1 == len(views) else views[n + 1]["at"]
            first, last = round(v["at"] * fps), round(end * fps)
            return look(v, body(v, i, first, last), size, t - v["at"], max(0.2, end - v["at"]), walks, lift, inside, track[i])  # fmt: skip

        c = cam(n)
        c["view"] = n
        # the next one is on its way: it is there at its at:
        if not grid and n + 1 < len(views) and views[n + 1]["blend"]:
            v = views[n + 1]
            k = (t - (v["at"] - v["blend"])) / v["blend"]
            if k > 0:
                c = {**blended(c, cam(n + 1), k), "view": n}
        out.append(c)
    return out


# ---------- what is sharp ----------


def sharp(view, cam, bodies, t, long, drawn):
    """[(how far away it is sharp in metres, the f-number)]: two of them for a split diopter; None: all sharp."""
    kind = view.get("focus")
    c = BLUR.get(kind, 0.0 if drawn else 0.35)
    if kind in (None, "deep", "hyperfocal", "soft") and (drawn or kind):
        return None
    lens, at = cam["lens"], cam["at"]
    # along the way it looks, not to the side
    d = [b - a for a, b in zip(at, cam["to"])]
    n = max(1e-6, math.hypot(*d))
    d = [x / n for x in d]

    def far(who):
        b = bodies.get(who) or next(iter(bodies.values()))
        spot = (b["x"], b["y"], b["eye"])
        return max(0.12, sum((p - q) * e for p, q, e in zip(spot, at, d)))

    def stop(s, c):
        return max(0.05, lens * lens / (c * max(1.0, s * 1000 - lens)))

    if view.get("on") in ("hand", "feet", "place"):
        s = n
        return [(s, stop(s, c))]
    on = view.get("on") if view.get("on") in PEOPLE else None
    if kind == "rack":
        a, b = view.get("rack") or ([view["over"], view.get("on", "me")] if view.get("over") else ["friend", "me"])  # fmt: skip
        k = ease((t - view.get("when", long * 0.4)) / 0.5)
        near, then = far(a), far(b)
        if a not in bodies or b not in bodies or abs(near - then) < 0.15:
            near = then * 0.45  # nobody else there: from what is in front
        s = near + (then - near) * k
        return [(s, stop(then, c))]
    if kind == "diopter":
        others = sorted(far(w) for w in bodies) if len(bodies) > 1 else [far(on), far(on) + 3.5]  # fmt: skip
        return [(s, stop(s, c)) for s in (others[0], others[-1])]
    s = far(on) if on or len(bodies) == 1 else sum(far(w) for w in bodies) / len(bodies)
    if kind == "reveal":
        k = ease((t - long * 0.15) / (long * 0.45))
        return [(0.2 + (s - 0.2) * k, stop(s, 1.5 + 1.6 * (1 - k)))]
    if kind == "defocus":
        return [(max(0.2, s * 0.3), stop(s, c))]
    return [(s, stop(s, c))]


# ---------- what the pictures go through afterwards ----------


def finishing(film, t, long):
    """What prod_stickman_optics.py does to a picture: {name: how much}."""
    out = {}
    if g := film.get("glass"):
        out[g] = film.get("much", 1.0) if not film.get("time") else 1.0
        if g == "digital_zoom":
            out[g] = 1 + 1.3 * ease((t - long * 0.25) / (long * 0.4))
    if any(v.get("focus") == "soft" for v in film["views"]):
        out["soft"] = 1.0
    light = LIGHTS.get(film.get("light"), {})
    for k in ("glow", "grade", "wash"):
        if light.get(k):
            out[k] = light[k]
    if light.get("dark"):
        out["dark"] = 1.0
    if (s := film.get("special")) and s not in ("forced", "grid"):
        out[s] = 1.0
    if (k := film.get("time")) in ("trail", "exposure", "step"):
        out[k] = 1.0
    if film.get("through") == "glass":
        out["pane"] = 1.0
    if film.get("through") in ("keyhole", "peephole"):
        out[film["through"]] = 1.0
    return out


def needs(film):
    """What else has to be rendered beside the picture: matte (only the people), second (another camera or
    another focus)."""
    out = set()
    special, dark = film.get("special"), LIGHTS.get(film.get("light"), {}).get("dark")
    if dark or special in ("shadow", "isolate", "double", "puddle") or film.get("time") in ("trail", "exposure"):  # fmt: skip
        out.add("matte")
    if special in ("mirror", "double", "multiple", "superimpose") or any(v.get("focus") == "diopter" for v in film["views"]):  # fmt: skip
        out.add("second")
    return out


def near_on_right(film):
    """Is the one who is close to the camera on the right side of the picture? (for a split diopter)"""
    view = film["views"][0]
    c = look(view, STAND if view.get("over") else {"me": ONLY}, (1080, 1920), 0.5, 1.0)
    if not view.get("over"):  # on the side where they stand
        return c["shift"][0] < 0
    right = (c["to"][1] - c["at"][1], c["at"][0] - c["to"][0])
    near = min(STAND.values(), key=lambda b: math.dist(c["at"][:2], (b["x"], b["y"])))
    return right[0] * (near["x"] - c["at"][0]) + right[1] * (near["y"] - c["at"][1]) > 0


def second_view(film):
    """The other camera of a picture that is made of two."""
    first = film["views"][0]
    base = {k: v for k, v in first.items() if k in ("on", "angle", "move", "lens")} | {"at": 0.0, "blend": 0.0}  # fmt: skip
    kind = film.get("special")
    if kind == "mirror":  # what the mirror shows: the face of who has the back to us
        return {**base, "size": "medium_close", "side": 12.0, "angle": "eye"}
    if kind == "double":
        return {"at": 0.0, "blend": 0.0, "on": "place", "size": "wide", "move": [{"kind": "truck_right"}]}  # fmt: skip
    return {**base, "size": "close", "side": 55.0}


# ---------- does it hold together ----------


STAND = {"me": {"x": -0.7, "y": 0.6, "eye": 1.3, "big": 1.0, "hip": 0.7, "yaw": -0.75, "hand": (-0.4, 0.4, 0.9)},
         "friend": {"x": 0.7, "y": 0.6, "eye": 1.3, "big": 1.0, "hip": 0.7, "yaw": math.pi + 0.75, "hand": (0.4, 0.4, 0.9)},
         "third": {"x": 0.0, "y": 0.9, "eye": 1.3, "big": 1.0, "hip": 0.7, "yaw": -math.pi / 2, "hand": (0.2, 0.7, 0.9)}}  # fmt: skip
ONLY = {"x": 0.0, "y": 0.6, "eye": 1.3, "big": 1.0, "hip": 0.7, "yaw": -math.pi / 2, "hand": (0.3, 0.4, 0.9)}  # fmt: skip


def stations(film, who, size, walks):
    """[(second, second it ends, camera, view)] of a shot, about."""
    bodies = {w: STAND[w] for w in who} if len(who) > 1 else {who[0] if who else "me": {**ONLY, **({"yaw": 0.0} if walks else {})}}  # fmt: skip
    out, views = [], film["views"]
    for i, v in enumerate(views):
        # how it begins and ends: a cut is between the end of one and the start of the next
        a, b = (look(v, bodies, size, t, 1.0, walks) for t in (0.0, 1.0))
        out.append((v["at"], a, b, v, bool(i and v["blend"])))
    return out


def side_of(cam):
    return 1 if cam["at"][1] > 0.6 else -1


def between_cuts(a, b):
    """(degrees between two cameras seen from what they look at, how much bigger the one picture is)."""
    p, q = ([x - y for x, y in zip(c["at"], c["to"])] for c in (a, b))
    dot = sum(x * y for x, y in zip(p, q)) / max(1e-9, math.hypot(*p) * math.hypot(*q))
    return math.degrees(math.acos(max(-1, min(1, dot)))), max(a["high"], b["high"]) / min(a["high"], b["high"])  # fmt: skip


def goes_right(cam):
    """Who walks along the street: to the right of the picture (1), to the left (-1) or neither (0)."""
    d = [b - a for a, b in zip(cam["at"], cam["to"])]
    x = d[1] / max(1e-9, math.hypot(d[0], d[1])) if math.hypot(d[0], d[1]) > 1e-6 else 0
    return 0 if abs(x) < 0.35 else 1 if x > 0 else -1


def rules(shots, size):
    """[(shot, words)] of what a cutter would see: the line between two crossed, a cut to nearly the same
    picture, somebody who walks the other way. shots: [(name, film, who is there, walks, place)]"""
    out, last = [], None
    for name, film, who, walks, place in shots:
        if not film or film.get("special") == "grid":
            last = None
            continue
        for i, (_at, a, b, view, glides) in enumerate(stations(film, who, size, walks)):
            if last and not glides:
                m, end, was, them, walked, spot = last
                near = f"ช็อต {m}" if m != name else "มุมก่อนหน้า"
                same = spot == place
                if same and len(who) > 1 and them == who and side_of(end) != side_of(a):
                    out.append((name, f"กล้องข้ามเส้นระหว่างสองคนจาก{near} (กฎ 180 องศา): คนจะสลับข้างกัน"))  # fmt: skip
                elif walks and walked and goes_right(end) * goes_right(a) < 0:
                    out.append((name, f"เดินคนละทางกับ{near}: คนดูจะคิดว่าหันกลับ"))
                turn_, more = between_cuts(end, a)
                skips = film.get("time") == "jump"
                if same and them == who and view.get("on") == was.get("on") and view.get("over") == was.get("over") and turn_ < 25 and more < 1.35 and not skips:  # fmt: skip
                    out.append((name, f"ภาพเกือบเหมือน{near} (กฎ 30 องศา): ตัดแล้วจะดูกระโดด เปลี่ยน side หรือ size"))  # fmt: skip
            last = (name, b, view, who, walks, place)
    return out


def describe(film):
    """In a few words, for lists and sheets."""
    out = []
    for v in film["views"]:
        row = [f"{k} {v[k]:g}" if isinstance(v[k], float) else str(v[k]) for k in ("size", "angle", "side", "over", "lens", "focus", "frame") if v.get(k) is not None]  # fmt: skip
        out.append(
            " · ".join([*row, *(m["kind"] for m in v.get("move", []))]) or "usual"
        )
    more = [str(film[k]) for k in ONE if film.get(k)]
    return " | ".join(out) + (f" [{', '.join(more)}]" if more else "")
