"""prod-ai anime: a hand-drawn (2D) shot made of parts that can be changed one at a time.

The way an animation studio splits a cut: drawings (cels), effects, a look (light and colour),
a time sheet and a camera. An anime.yaml (or the same text in anime.txt) names them:

  size: 1920x1080          # fps and background are optional too
  fps: 24
  cels:                    # pushed pictures; a character has a transparent background
    hill: {file: hill.png, fill: 1.2}      # fills the frame 1.2 times: room for the camera
    hero:
      files: [hero_01.png, hero_02.png]    # drawings 1, 2 ... of the time sheet
      height: 900                          # pixels; or width, scale
      colors: {"#b03030": "#2f6fd0"}       # this colour becomes that one, its shading kept
      line: "#4a2a20"                      # the colour of the lines
      shade: 0.6                           # how much the look's light and shadow draw on it
      pivot: [0.5, 1]                      # what it turns about: 0,0 top left - 1,1 bottom right
  effects:
    rain: {kind: rain, amount: 1}          # rain snow petals dust speedlines
  looks:
    dusk: {preset: sunset, light: 200}     # day sunset night cold; light: degrees, 90 = from above
  shots:
    c01:                   # no seconds: a picture
      seconds: 3
      look: dusk
      camera: {at: [960, 540], to: [1000, 500], zoom: 1, zoom_to: 1.15, shake: 0}
      use:                 # back to front
        hill: {depth: 3}                   # 0 moves with the camera, 3 far away, -0.5 close by
        hero: {at: [960, 620], sheet: "1*40 2*4", wave: 6, cast: 0.5}
        rain: {}

In use: at/to (the picture's middle, pixels), turn/turn_to (degrees), scale/scale_to,
opacity/opacity_to, depth, blur, flip, mode: normal|add|multiply, cel or effect (when the name
is not the part's own), with: <layer> (moves with that layer), sheet (drawing*frames, 0 = none,
it repeats), wave (pixels it sways in the wind; wave_from: bottom|top is the end that holds still),
sway (degrees it swings; sway_seconds: 3), hold (frames a wave or swing holds: 2),
cast (0-1: a shadow on the ground behind its feet, away from the light), talk: true (a mouth: drawing 1
shut, the last one wide open, by the loudness of the shot's sound) or talk: words (six drawings: shut,
a, i, u, e, o, by what is said: Whisper listens, language: th|en|ja in the shot; what it heard is in
words/<sound>.srt: correct it and push it to the project, and it is used instead), blink: true (shut eyes: shown now
and then).

A shot's sound: voice.wav (a pushed sound file; sound_at: 0.5 starts it later) goes into its video, and
the shot is as long as the sound when it has no seconds. A face that has no drawings for it: a cel
{shape: mouth, width: 60, skin: "#f3d3bf"} (three drawings), {shape: vowels, ...} (the six of
talk: words) or {shape: eyelid, width: 80, ...} (one)
covers what is there with skin and draws the mouth or the shut eye (line: its lines, inside: the
mouth); lay it on the face with: {with: hero, at: [x, y]}.

New poses from one drawing: a cel's joints (places in pixels of its picture)
      joints:
        chest: {at: [440, 520], to: [470, 200], width: 420}          # turns what lies from at to to
        head: {at: [470, 190], to: [470, 20], width: 220, of: chest}  # carried by the chest
        arm: {at: [565, 250], to: [600, 400], of: chest, bone: LeftArm, area: [[525, 215], ...], fill: [[...]]}
(width, or area: its outline as corners; soft: how gradual the bend is, 0.35; under: true is drawn
behind the rest; fill: true, or the corners of the body behind it, paints in what it covered), and in
use: bend: {head: 12, arm: "0:0 0.8:-60 2:-50"} (degrees, or second:degrees ...), motion: dance.bvh
(the joints with a bone point where that bone does, as in a video read by prod ai mocap; bend adds
to it; motion_at: seconds into it). joint: head beside with: hero fixes a layer to a joint.
keys: {turn: "0:0 1:20", at: "0:900,500 1:960,480", scale: .., opacity: ..} moves by a track.

Expressions from one drawing: a cel's face (in pixels of its picture)
      face: {eyes: [[447, 235, 62, 34], [527, 240, 46, 30]], brows: [[450, 205, 66], [533, 211, 34]],
             mouth: [488, 316, 50], tilt: 3, skin: "#fbe5da", line: "#2a1c2c"}  # middle, width, height
and in use: face: {mood: "0:calm 1.2:joy", strength: 0.8, blush: 1, look_x: "0:0 1:0.5"}. Moods: calm
joy smile sad crying angry shout surprised afraid shy sleepy smug (all drawn in cels/<name>/moods.jpg).
Factors, each on its own: brow, brow_tilt, eyes (with _l and _r for one side, as seen in the picture),
smile, mouth, mouth_wide, look_x, look_y, blush, tears, sweat. fade: 0.25 is how long a mood takes to
come. acting: talk_face.csv (in use, beside face) plays a captured face (prod ai mocap FACE=1). acting:
hero.csv plays acting/<shot>/<layer>.csv of an earlier job with numbers changed: face and joints of every
frame, and it has the last word (delete a column to leave that to the shot again). talk and blink then work on the drawing's own face, together.
What bends is what is drawn: the back of a head or a hidden hand still needs a drawing.

Without an anime.yaml the pushed pictures are stacked (full ones at the back, cut-out ones in
front) in a 4 s shot with a slow push-in, and the anime.yaml that says so is written.

Output: <shot>.png or <shot>.mp4, <project>_anime.mp4 when two or more shots move (and its
timeline), and every part to edit: cels/<name>/ (each drawing, and its lines and colours apart),
effects/<name>.mov, looks/<name>.cube, layers/<shot>/<nn>_<layer>.mov (transparent, stack them in
order; <layer>_cast and <layer>_shadow with blend mode Multiply, <layer>_light is the rim), psd/<shot>.psd (the middle frame in layers), sheets/<shot>.csv and .xdts (time sheet).
anime.json is the register: each part's version key and the shots that use it; anime.txt says it
in words. A part whose inputs did not change is taken from an earlier version of the job.

LAYERS=0: no layer videos; FORCE=1: make everything again.
"""

import json
import math
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import prod_act as act
import prod_scene as ps
from prod_3d import fail
from prod_scene import colour, number, table
import itertools

VERSION = 2  # part of every key: raise it when the same input would give another result
PICTURES = {".png", ".webp", ".jpg", ".jpeg", ".tif", ".tiff"}
EFFECTS = ("rain", "snow", "petals", "dust", "speedlines")
MODES = ("normal", "add", "multiply")
SHAPES = {"mouth": 3, "vowels": 6, "eyelid": 1}  # how many drawings each has
LANGUAGES = ("th", "en", "ja")
SOUNDS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".aif", ".aiff"}
EASES = ("soft", "linear", "in", "out")
TOP = {"size", "fps", "background", "cels", "effects", "looks", "shots"}
KEYS = {
    "cel": {"file", "files", "height", "width", "scale", "fill", "colors", "near", "line", "shade", "pivot", "shape", "skin", "inside",
            "joints", "face"},
    "effect": {"kind", "amount", "speed", "size", "color", "angle", "seed", "loop"},
    "look": {"preset", "light", "shadow", "rim", "rim_color", "tint", "brightness", "contrast", "saturation",
             "bloom", "vignette"},
    "camera": {"at", "to", "zoom", "zoom_to", "shake", "ease"},
    "shot": {"seconds", "look", "camera", "use", "sound", "sound_at", "language"},
    "use": {"cel", "effect", "at", "to", "turn", "turn_to", "scale", "scale_to", "opacity", "opacity_to", "depth",
            "blur", "flip", "mode", "with", "sheet", "wave", "wave_from", "sway", "sway_seconds", "hold", "ease",
            "cast", "talk", "blink", "bend", "motion", "motion_at", "face", "acting", "joint", "keys"},
}  # fmt: skip
LOOK = {"light": 120, "shadow": "#8f86b8", "rim": 0.0, "rim_color": "#ffffff", "tint": "#ffffff", "brightness": 1.0,
        "contrast": 1.0, "saturation": 1.0, "bloom": 0.15, "vignette": 0.0}  # fmt: skip
PRESETS = {
    "day": {},
    "sunset": {"light": 160, "shadow": "#7a4a78", "rim": 0.7, "rim_color": "#ffc480", "tint": "#ffd9b0",
               "saturation": 1.1, "bloom": 0.4, "vignette": 0.25},
    "night": {"light": 60, "shadow": "#3c4a86", "rim": 0.6, "rim_color": "#a8ccff", "tint": "#7f9ae0",
              "brightness": 0.72, "saturation": 0.8, "bloom": 0.35, "vignette": 0.4},
    "cold": {"shadow": "#6f88b4", "tint": "#dcebff", "saturation": 0.8, "contrast": 1.05, "vignette": 0.15},
}  # fmt: skip


# ---------- reading anime.yaml ----------


def pair(v, where, lo, hi):
    if not isinstance(v, list) or len(v) != 2:
        fail(f"{where}: two numbers [x, y], not {v!r}")
    return [number(x, where, lo, hi) for x in v]


def read_cel(v, where, src):
    v = table(v, where, KEYS["cel"])
    if len({"file", "files", "shape"} & set(v)) != 1:
        fail(f"{where}: give file, files or shape (one of them)")
    if "shape" in v:
        return read_shape(v, where)
    if bad := {"skin", "inside"} & set(v):
        fail(f"{where}: {', '.join(sorted(bad))} is for a shape")
    files = [v["file"]] if "file" in v else v["files"]
    if not isinstance(files, list) or not files:
        fail(f"{where}.files: a list of pictures [a.png, b.png]")
    for f in files:
        f = str(f)
        if (
            pathlib.PurePath(f).name != f
            or pathlib.PurePath(f).suffix.lower() not in PICTURES
        ):
            fail(f"{where}: the name of a pushed picture, not {f!r}")
        if not (src / f).is_file():
            fail(f"{where}: {f} is not in the project (prod push it)")
    out = {"files": [str(f) for f in files]}
    if len({"height", "width", "scale", "fill"} & set(v)) > 1:
        fail(f"{where}: one of height, width, scale and fill")
    for k, lo, hi in (
        ("height", 1, 20000),
        ("width", 1, 20000),
        ("scale", 0.001, 100),
        ("fill", 0.01, 20),
    ):
        if k in v:
            out[k] = number(v[k], f"{where}.{k}", lo, hi)
    swaps = v.get("colors") or {}
    if not isinstance(swaps, dict):
        fail(f'{where}.colors: {{"#from": "#to"}}')
    out["colors"] = [
        [colour(a, f"{where}.colors"), colour(b, f"{where}.colors")]
        for a, b in swaps.items()
    ]
    out["near"] = number(v.get("near", 22), f"{where}.near", 1, 100)
    if "line" in v:
        out["line"] = colour(v["line"], f"{where}.line")
    out["shade"] = number(v.get("shade", 0), f"{where}.shade", 0, 1)
    out["pivot"] = pair(v.get("pivot", [0.5, 0.5]), f"{where}.pivot", -5, 5)
    if "joints" in v:
        out["joints"] = act.read_joints(v["joints"], f"{where}.joints")
    if "face" in v:
        out["face"] = act.read_face(v["face"], f"{where}.face")
    return out


def read_shape(v, where):
    if not isinstance(v["shape"], str) or v["shape"] not in SHAPES:
        fail(f"{where}.shape: {', '.join(SHAPES)}")
    if bad := set(v) - {"shape", "width", "skin", "line", "inside", "shade", "pivot"}:
        fail(f"{where}: {', '.join(sorted(bad))} is not for a shape")
    return {
        "shape": v["shape"],
        "files": [],
        "width": number(v.get("width", 60), f"{where}.width", 2, 2000),
        "skin": colour(v.get("skin", "#f3d3bf"), f"{where}.skin"),
        "line": colour(v.get("line", "#4a2a2a"), f"{where}.line"),
        "inside": colour(v.get("inside", "#8c2f3a"), f"{where}.inside"),
        "colors": [],
        "shade": number(v.get("shade", 0), f"{where}.shade", 0, 1),
        "pivot": pair(v.get("pivot", [0.5, 0.5]), f"{where}.pivot", -5, 5),
    }


def drawings_of(cel):
    return SHAPES[cel["shape"]] if "shape" in cel else len(cel["files"])


def read_effect(v, where):
    v = table(v, where, KEYS["effect"])
    if v.get("kind") not in EFFECTS:
        fail(f"{where}.kind: {', '.join(EFFECTS)}")
    usual = {
        "rain": "#dfe8ff",
        "snow": "#ffffff",
        "petals": "#ffc4d6",
        "dust": "#fff2cc",
        "speedlines": "#ffffff",
    }
    out = {
        "kind": v["kind"],
        "color": colour(v.get("color", usual[v["kind"]]), f"{where}.color"),
    }
    for k, d, lo, hi in (("amount", 1, 0, 10), ("speed", 1, 0.05, 10), ("size", 1, 0.05, 20), ("angle", 0, -80, 80),
                         ("loop", 2, 0.25, 10)):  # fmt: skip
        out[k] = number(v.get(k, d), f"{where}.{k}", lo, hi)
    out["seed"] = int(number(v.get("seed", 1), f"{where}.seed", 0, 1e9))
    return out


def read_look(v, where):
    v = table(v, where, KEYS["look"])
    preset = v.get("preset", "day")
    if not isinstance(preset, str) or preset not in PRESETS:
        fail(f"{where}.preset: {', '.join(PRESETS)}")
    x = {**LOOK, **PRESETS[preset], **{k: w for k, w in v.items() if k != "preset"}}
    out = {k: colour(x[k], f"{where}.{k}") for k in ("shadow", "rim_color", "tint")}
    for k, lo, hi in (("light", -360, 720), ("rim", 0, 2), ("brightness", 0, 4), ("contrast", 0, 4),
                      ("saturation", 0, 4), ("bloom", 0, 2), ("vignette", 0, 1)):  # fmt: skip
        out[k] = number(x[k], f"{where}.{k}", lo, hi)
    return out


def read_sheet(text, where, drawings):
    """'1*8 2*4 0' as [[drawing, frames], ...]."""
    out = []
    for w in str(text).replace(",", " ").split():
        m = re.fullmatch(r"(\d{1,4})(?:\*(\d{1,5}))?", w)
        if not m or m[2] == "0" or (m[2] and int(m[2]) == 0):
            fail(f"{where}: drawing*frames like 1*8 2*4, not {w!r}")
        if int(m[1]) > drawings:
            fail(f"{where}: drawing {m[1]}, but the cel has {drawings}")
        out.append([int(m[1]), int(m[2] or 1)])
    if not out:
        fail(f"{where}: drawing*frames like 1*8 2*4")
    return out


def read_switch(v, k, where):
    if not isinstance(v.get(k, False), bool):
        fail(f"{where}.{k}: true or false")
    return v.get(k, False)


def read_use(name, v, where, spec, src=None):
    v = table(v, where, KEYS["use"])
    size = spec["size"]
    if "cel" in v and "effect" in v:
        fail(f"{where}: cel or effect, not both")
    if "cel" in v or "effect" in v:
        kind = "cel" if "cel" in v else "effect"
        part = v[kind]
    else:
        kind, part = ("cel" if name in spec["cels"] else "effect"), name
    what = kind if kind in v else "cel or effect"
    if not isinstance(part, str) or part not in spec[f"{kind}s"]:
        fail(
            f"{where}: no {what} {part!r} ({', '.join([*spec['cels'], *spec['effects']])})"
        )
    drawings = drawings_of(spec["cels"][part]) if kind == "cel" else 1
    out = {
        "part": f"{kind}s/{part}",
        "at": pair(
            v.get("at", [size[0] / 2, size[1] / 2]), f"{where}.at", -100000, 100000
        ),
        "sheet": read_sheet(v.get("sheet", "1"), f"{where}.sheet", drawings),
    }
    if "to" in v:
        out["to"] = pair(v["to"], f"{where}.to", -100000, 100000)
    for k, d, lo, hi in (
        ("turn", 0, -36000, 36000),
        ("scale", 1, 0.001, 1000),
        ("opacity", 1, 0, 1),
    ):
        out[k] = number(v.get(k, d), f"{where}.{k}", lo, hi)
        if f"{k}_to" in v:
            out[f"{k}_to"] = number(v[f"{k}_to"], f"{where}.{k}_to", lo, hi)
    for k, d, lo, hi in (("depth", 0, -0.9, 1000), ("blur", 0, 0, 200), ("wave", 0, -500, 500), ("sway", 0, -180, 180),
                         ("sway_seconds", 3, 0.1, 60), ("cast", 0, 0, 1)):  # fmt: skip
        out[k] = number(v.get(k, d), f"{where}.{k}", lo, hi)
    out["hold"] = int(number(v.get("hold", 2), f"{where}.hold", 1, 24))
    for k, d, allowed in (
        ("mode", "normal", MODES),
        ("ease", "soft", EASES),
        ("wave_from", "bottom", ("bottom", "top")),
    ):
        out[k] = v.get(k, d)
        if out[k] not in allowed:
            fail(f"{where}.{k}: {', '.join(allowed)}")
    out["flip"] = read_switch(v, "flip", where)
    if kind == "effect" and (
        bad := {
            "with",
            "wave",
            "sway",
            "sheet",
            "cast",
            "talk",
            "blink",
            "bend",
            "motion",
            "motion_at",
            "face",
            "acting",
            "joint",
        }
        & set(v)
    ):
        fail(f"{where}: {', '.join(sorted(bad))} is for a cel")
    if "keys" in v:
        out["keys"] = act.read_keys(v["keys"], f"{where}.keys")
        if bad := {"to" if k == "at" else f"{k}_to" for k in out["keys"]} & set(v):
            fail(f"{where}: {', '.join(sorted(bad))} or keys, not both")
    cel = spec["cels"][part] if kind == "cel" else {}
    if "face" in cel:
        if v.get("talk", False) not in (True, False, "words"):
            fail(f"{where}.talk: true, false or words")
        if v.get("talk") or read_switch(v, "blink", where):
            v = {"face": {}, **v}
    doing = act.read_acting(v, where, cel, src)
    if doing:
        out["act"] = doing
    if "face" in doing:
        how = []
        for k in ("talk", "blink"):
            if v.get(k):
                out[k] = v[k]
    elif v.get("talk") == "words":
        if drawings != 6:
            fail(
                f"{where}: talk: words needs six drawings (shut, a, i, u, e, o), or a cel {{shape: vowels}}"
            )
        how = ["talk"] + ["blink"] * read_switch(v, "blink", where)
    elif not isinstance(v.get("talk", False), bool):
        fail(f"{where}.talk: true, false or words")
    else:
        how = [k for k in ("talk", "blink") if read_switch(v, k, where)]
    if len(how) + ("sheet" in v) > 1:
        fail(f"{where}: one of sheet, talk and blink")
    for k in how:
        out[k] = v[k]
    if "with" in v:
        if "depth" in v:
            fail(f"{where}: a layer with another one has that one's depth")
        out["with"] = v["with"]
    if "joint" in v:
        if "with" not in v:
            fail(f"{where}: joint is one of the layer it goes with: give with too")
        out["joint"] = v["joint"]
    return out


def read_shot(v, where, spec, src):
    v = table(v, where, KEYS["shot"])
    size = spec["size"]
    out = {"seconds": number(v.get("seconds", 0), f"{where}.seconds", 0, 120)}
    if "sound" in v:
        f = str(v["sound"])
        if (
            pathlib.PurePath(f).name != f
            or pathlib.PurePath(f).suffix.lower() not in SOUNDS
        ):
            fail(f"{where}.sound: the name of a pushed sound file, not {f!r}")
        if not (src / f).is_file():
            fail(f"{where}: {f} is not in the project (prod push it)")
        if "seconds" in v and not out["seconds"]:
            fail(f"{where}: a picture has no sound")
        out["sound"] = f
        out["sound_at"] = number(v.get("sound_at", 0), f"{where}.sound_at", 0, 120)
        out["language"] = v.get("language", "th")
        if out["language"] not in LANGUAGES:
            fail(f"{where}.language: {', '.join(LANGUAGES)}")
    elif bad := {"sound_at", "language"} & set(v):
        fail(f"{where}: {', '.join(sorted(bad))} needs sound")
    out["look"] = v.get("look", next(iter(spec["looks"])))
    if not isinstance(out["look"], str) or out["look"] not in spec["looks"]:
        fail(f"{where}: no look {out['look']!r} ({', '.join(spec['looks'])})")
    c = table(v.get("camera"), f"{where}.camera", KEYS["camera"])
    cam = {
        "at": pair(
            c.get("at", [size[0] / 2, size[1] / 2]),
            f"{where}.camera.at",
            -100000,
            100000,
        )
    }
    cam["to"] = pair(c.get("to", cam["at"]), f"{where}.camera.to", -100000, 100000)
    cam["zoom"] = number(c.get("zoom", 1), f"{where}.camera.zoom", 0.05, 50)
    cam["zoom_to"] = number(
        c.get("zoom_to", cam["zoom"]), f"{where}.camera.zoom_to", 0.05, 50
    )
    cam["shake"] = number(c.get("shake", 0), f"{where}.camera.shake", 0, 500)
    cam["ease"] = c.get("ease", "soft")
    if cam["ease"] not in EASES:
        fail(f"{where}.camera.ease: {', '.join(EASES)}")
    out["camera"] = cam
    use = table(
        v.get("use", {n: {} for n in [*spec["cels"], *spec["effects"]]}), f"{where}.use"
    )
    if not 1 <= len(use) <= 200:
        fail(f"{where}: use 1 to 200 cels and effects")
    # a list, not a table: the order is the stack, and a new order is another picture
    out["use"] = [
        [n, read_use(n, x, f"{where}.use.{n}", spec, src)] for n, x in use.items()
    ]
    layers = dict(out["use"])
    for n, u in layers.items():
        if "talk" in u and "sound" not in out:
            fail(f"{where}.use.{n}: talk needs a sound in the shot")
        seen, up = {n}, u.get("with")
        if "joint" in u and isinstance(up, str) and up in layers:
            joints = (
                spec["cels"].get(layers[up]["part"].split("/")[1], {}).get("joints", {})
            )
            if not isinstance(u["joint"], str) or u["joint"] not in joints:
                fail(
                    f"{where}.use.{n}.joint: a joint of {up} ({', '.join(joints) or 'it has none'})"
                )
        while up is not None:
            if (
                not isinstance(up, str)
                or up not in layers
                or not layers[up]["part"].startswith("cels/")
            ):
                fail(f"{where}.use.{n}: with: another cel of this shot, not {up!r}")
            if up in seen:
                fail(f"{where}.use.{n}: with goes round in a circle")
            seen.add(up)
            up = layers[up].get("with")
    return out


def read_anime(text, src):
    data = table(ps.load_yaml(text, "anime.yaml"), "anime.yaml", TOP)
    out = {"size": ps.read_size(data), "fps": ps.read_fps(data)}
    out["background"] = colour(data.get("background", "#ffffff"), "background")
    out["cels"] = {
        k: read_cel(v, f"cels.{k}", src)
        for k, v in table(data.get("cels"), "cels").items()
    }
    out["effects"] = {
        k: read_effect(v, f"effects.{k}")
        for k, v in table(data.get("effects"), "effects").items()
    }
    if both := set(out["cels"]) & set(out["effects"]):
        fail(f"{', '.join(sorted(both))}: a cel and an effect with one name")
    if not out["cels"] and not out["effects"]:
        fail("anime.yaml names no cels")
    looks = table(data.get("looks"), "looks") or {"day": {}}
    out["looks"] = {k: read_look(v, f"looks.{k}") for k, v in looks.items()}
    shots = table(data.get("shots"), "shots") or {"c01": {}}
    out["shots"] = {k: read_shot(v, f"shots.{k}", out, src) for k, v in shots.items()}
    taken = set()  # XDTS: a cut is a number, the shot's own when it has one
    for k, v in out["shots"].items():
        n = (re.findall(r"[0-9]+", k) or [""])[-1][-4:]
        v["cut"] = n if n not in taken else ""
        taken.add(n)
    free = (
        str(i) for i in range(1, 10000) if str(i) not in {t.lstrip("0") for t in taken}
    )
    for v in out["shots"].values():
        v["cut"] = v["cut"] or next(free)
    return out


def see_through(path):
    """Whether a picture has a cut-out background."""
    from PIL import Image

    with Image.open(path) as im:
        if "A" not in im.getbands() and "transparency" not in im.info:
            return False
        h = im.convert("RGBA").getchannel("A").histogram()
    return sum(h[:16]) > 0.02 * sum(h)


def first_anime(src):
    """The anime.yaml for a project that has only pictures."""
    files = sorted(
        f
        for f in src.iterdir()
        if f.suffix.lower() in PICTURES and not f.name.startswith((".", "_"))
    )
    if not files:
        fail(
            "push pictures (a background, characters with a transparent background) or an anime.yaml"
        )
    files.sort(
        key=lambda f: [
            int(x) if i % 2 else x
            for i, x in enumerate(re.split(r"[ _-]*(\d+)", f.name))
        ]
    )
    groups = {}
    for f in files:  # hero_01.png, hero_02.png: the drawings of one cel
        m = re.fullmatch(r"(.+?)[ _-]?\d{1,4}", f.stem)
        cut = see_through(f)
        groups.setdefault((m[1] if m and cut else f.stem, cut), []).append(f.name)
    cels, use, taken = [], [], set()
    for (stem, cut), names in sorted(groups.items(), key=lambda x: x[0][1]):
        base = re.sub(r"[^a-z0-9_-]+", "-", stem.lower()).strip("-_")[:34] or "cel"
        name, k = base, 2
        while name in taken:
            name, k = f"{base}-{k}", k + 1
        taken.add(name)
        fit = "height: 900, shade: 0.5" if cut else "fill: 1.15"
        cels.append(
            f'  "{name}": {{files: {json.dumps(names, ensure_ascii=False)}, {fit}}}'
        )
        sheet = " ".join(f"{i}*3" for i in range(1, len(names) + 1))
        use.append(f'      "{name}": {{depth: {0 if cut else 3}, sheet: "{sheet}"}}')
    nl = "\n"
    return f"""size: 1920x1080
fps: 24
cels:
{nl.join(cels)}
looks:
  day: {{preset: day}}
shots:
  c01:
    seconds: 4
    look: day
    camera: {{zoom: 1, zoom_to: 1.08}}
    use:
{nl.join(use)}
"""


# ---------- keys: what a part is made from ----------


def parts_of(shot):
    return sorted({u["part"] for _n, u in shot["use"]} | {f"looks/{shot['look']}"})


def keys_of(spec, src, layers):
    keys, frame = {}, [spec["size"], spec["fps"]]
    for n, c in spec["cels"].items():
        keys[f"cels/{n}"] = ps.key(
            "cel", VERSION, c, [ps.file_hash(src / f) for f in c["files"]]
        )
    for n, e in spec["effects"].items():
        keys[f"effects/{n}"] = ps.key("effect", VERSION, e, frame)
    for n, v in spec["looks"].items():
        keys[f"looks/{n}"] = ps.key("look", VERSION, v)
    for n, s in spec["shots"].items():
        used = {p: keys[p] for p in parts_of(s)}
        keys[f"shots/{n}"] = ps.key(
            "cut",
            VERSION,
            s,
            frame,
            spec["background"],
            layers,
            used,
        )
    return keys


# ---------- time ----------


def ease(t, kind):
    t = min(1.0, max(0.0, t))
    return {"linear": t, "soft": t * t * (3 - 2 * t), "in": t * t, "out": t * (2 - t)}[
        kind
    ]


def between(u, k, t, sec=0.0):
    """A setting at t (0-1) on its way to <k>_to (at goes to `to`), or at a second of its track."""
    if k in u.get("keys", ()):
        return act.value(u["keys"][k], sec)
    a, b = u[k], u.get("to" if k == "at" else f"{k}_to", u[k])
    if isinstance(a, list):
        return [x + (y - x) * t for x, y in zip(a, b)]
    return a + (b - a) * t


def drawing(sheet, frame):
    """The drawing a frame shows (0: none); the sheet repeats."""
    f = frame % sum(n for _d, n in sheet)
    for d, n in sheet:
        if f < n:
            return d
        f -= n
    return 0


def loudness(path, fps, frames, late=0.0):
    """How loud the sound is on each frame, 0 to 1; it starts `late` seconds into the shot."""
    import numpy as np

    long = frames / fps - late
    if long <= 0:
        return np.zeros(frames)
    # both channels as they are: a voice out of phase would cancel itself in one
    raw = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-t", f"{long:.6f}", "-i", str(path), "-map", "0:a:0",
                          "-ac", "2", "-ar", "16000", "-f", "f32le", "-"], check=True, capture_output=True).stdout  # fmt: skip
    x = (np.frombuffer(raw, np.float32).reshape(-1, 2) ** 2).mean(1)
    cuts = [max(0, round((i / fps - late) * 16000)) for i in range(frames + 1)]
    rms = np.sqrt(
        [
            x[a:b].mean() if b > a and len(x) > a else 0.0
            for a, b in itertools.pairwise(cuts)
        ]
    )
    if rms.max() < 1e-3:  # silence: the mouth stays shut
        return np.zeros(frames)
    top = np.percentile(
        rms[rms > rms.max() * 0.1], 90
    )  # of the speech, not of the pauses
    return np.clip(rms / top, 0, 1)


def talk_sheet(loud, drawings, hold):
    """The sheet of a mouth: drawing 1 when it is quiet, the last one when it is loudest."""
    out = []
    for f in range(0, len(loud), hold):
        some = loud[f : f + hold]
        level = float(max(some))
        d = (
            1
            if level < 0.12
            else min(drawings, 2 + int((level - 0.12) / 0.88 * (drawings - 1)))
        )
        for (
            x
        ) in some:  # a drawing is held within the voice, not over the silence beside it
            now = d if x >= 0.02 else 1
            if out and out[-1][0] == now:
                out[-1][1] += 1
            else:
                out.append([now, 1])
    return out


def blink_sheet(name, drawings, frames, fps):
    """Nothing, and now and then the eyes shut: half shut drawings first when there are any. When
    and how long is the same for every eye of that name, however many drawings it has."""
    import random

    rng = random.Random(name)  # noqa: S311 - the same blinks every run
    long, out, f = max(3, round(fps * 7 / 24)), [], 0
    while f < frames:
        wait = round(rng.uniform(*((1.2, 4.0) if out else (0.5, 2.0))) * fps)
        near = [
            min(i + 1, long - i) / ((long + 1) // 2) for i in range(long)
        ]  # 1: shut
        row = [
            min(drawings, 1 + int(x * drawings)) if drawings > 1 else int(x > 0.4)
            for x in near
        ]
        for d in [0] * wait + row:
            if out and out[-1][0] == d:
                out[-1][1] += 1
            else:
                out.append([d, 1])
        f += wait + long
    return out


def said_in(spec, src, out):
    """{(sound, language): [(start, end, shape)]} of the shots with talk: words; what is said goes
    to words/<sound>.srt, to correct and push back."""
    import prod_lips as lips

    wanted = {
        (s["sound"], s["language"])
        for s in spec["shots"].values()
        if any(u.get("talk") == "words" for _n, u in s["use"])
    }
    owner = {}
    for f, lang in sorted(wanted):
        for name in lips.files_for(f, lang):
            if owner.setdefault(name, f) != f:
                fail(
                    f"{owner[name]} and {f}: {name} would be the words of both: rename one"
                )
    words = {}
    for lang in sorted({lang for _f, lang in wanted}):
        ask = []
        for f in sorted(f for f, x in wanted if x == lang):
            files = [src / n for n in lips.files_for(f, lang)]
            if fixed := next((x for x in files if x.is_file()), None):
                try:
                    words[f, lang] = lips.subtitle_words(fixed)
                except ValueError as e:
                    fail(str(e))
            else:
                ask.append(f)
        heard = lips.listen([src / f for f in ask], lang) if ask else {}
        for f in ask:
            words[f, lang] = heard[src / f][0]
    for (f, lang), ws in words.items():
        if not ws:
            print(f"{f}: no words heard: its mouth goes by the loudness", flush=True)
            continue
        (out / "words").mkdir(exist_ok=True)
        exact, plain = lips.files_for(f, lang)
        one = sum(x == f for x, _l in words) == 1
        lips.write_words(out / "words" / (plain if one else exact), ws)
    return {k: lips.words_to_spans(ws, k[1]) for k, ws in words.items()}


def hear(spec, src, out):
    """The sounds' part of the spec: how long a shot is, and the sheets of mouths and eyes."""
    from prod_audiofx import duration

    said = said_in(spec, src, out)
    for name, s in spec["shots"].items():
        fps = spec["fps"]
        if "sound" in s:
            path = src / s["sound"]
            s["sound_key"] = ps.file_hash(path)
            if not s["seconds"]:
                long = duration(path) + s["sound_at"]
                if not 0 < long <= 120:
                    fail(
                        f"shots.{name}: {s['sound']} is {long:.0f} s; a shot is at most 120 s: give seconds"
                    )
                s["seconds"] = math.ceil(long * fps) / fps
        frames, loud = ps.frames_of(s, fps), None
        for n, u in s["use"]:
            _kind, part = u["part"].split("/")
            mouth = blink = None
            faced = "mood" in u.get(
                "act", {}
            )  # the drawing's own face talks and blinks
            if "talk" in u:
                if loud is None:
                    loud = loudness(path, fps, frames, s["sound_at"])
                if u["talk"] == "words":
                    from prod_lips import lip_sheet

                    spans = said[s["sound"], s["language"]]
                    lips = lip_sheet(spans, loud, fps, u["hold"], s["sound_at"])
                    if faced:
                        mouth = [
                            act.VOWELS[drawing(lips, f) - 1] for f in range(frames)
                        ]
                    else:
                        u["sheet"] = lips
                elif faced:
                    lips = talk_sheet(loud, 6, u["hold"])
                    mouth = [((drawing(lips, f) - 1) / 5, 0) for f in range(frames)]
                else:
                    u["sheet"] = talk_sheet(
                        loud, drawings_of(spec["cels"][part]), u["hold"]
                    )
            if "blink" in u and faced:
                eyes = blink_sheet(f"{name} {n}", 3, frames, fps)
                blink = [drawing(eyes, f) / 3 for f in range(frames)]
            elif "blink" in u:  # both eyes of one face at the same time
                u["sheet"] = blink_sheet(
                    f"{name} {u.get('with', n)}",
                    drawings_of(spec["cels"][part]),
                    frames,
                    fps,
                )
            if "act" in u:  # every frame's own numbers: they are part of the shot's key
                doing, joints = u["act"], spec["cels"][part].get("joints", {})
                rows = (
                    act.read_table(src / doing["acting"]) if "acting" in doing else None
                )
                for k in (
                    {k[5:] for k in rows[0][0][1] if k.startswith("bend ")}
                    - set(joints)
                    if rows
                    else ()
                ):
                    fail(f"{doing['acting']}: its cel has no joint {k!r}")
                turns = {}
                if "motion" in doing:
                    turns = act.bone_turns(
                        src / doing["motion"], joints, doing["motion_at"], fps, frames
                    )
                u["plan"] = act.plan(u, joints, rows, turns, fps, frames, mouth, blink)
                del u["act"]
        s.pop("language", None)  # it is in the sheets now


def write_sheets(out, name, shot, frames, fps):
    """The time sheet: a table to read, and the XDTS that animation programs open."""
    cels = [(n, u) for n, u in shot["use"] if u["part"].startswith("cels/")]
    folder = out / "sheets"
    folder.mkdir(exist_ok=True)
    rows = [["frame", "seconds", *(n for n, _u in cels)]]
    tracks, last = [[] for _ in cels], [None] * len(cels)
    for f in range(frames):
        row = [str(f + 1), f"{f // fps}+{f % fps:02d}"]
        for i, (_n, u) in enumerate(cels):
            d = drawing(u["sheet"], f)
            row.append("" if d == last[i] else str(d or "x"))
            if d != last[i]:
                value = str(d) if d else "SYMBOL_NULL_CELL"
                tracks[i].append({"data": [{"id": 0, "values": [value]}], "frame": f})
            last[i] = d
        rows.append(row)
    for t in tracks:
        t.append({"data": [{"id": 0, "values": ["SYMBOL_NULL_CELL"]}], "frame": frames})
    (folder / f"{name}.csv").write_text(
        "".join(",".join(r) + "\n" for r in rows), encoding="utf-8"
    )
    sheet = {
        "header": {"cut": shot["cut"], "scene": "1"},
        "timeTables": [{
            "duration": frames,
            "fields": [{"fieldId": 0, "tracks": [{"frames": t, "trackNo": i} for i, t in enumerate(tracks)]}],
            "name": name,
            "timeTableHeaders": [{"fieldId": 0, "names": [n for n, _u in cels]}],
        }],
        "version": 5,
    }  # fmt: skip
    text = "exchangeDigitalTimeSheet Save Data\n" + json.dumps(
        sheet, ensure_ascii=False
    )
    (folder / f"{name}.xdts").write_text(text, encoding="utf-8")
    return [f"sheets/{name}.csv", f"sheets/{name}.xdts"]


# ---------- cels ----------


def read_picture(path):
    """RGBA, 0-1, as drawn (not premultiplied)."""
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
    return np.asarray(im, np.float32) / 255


def write_picture(path, rgba):
    import numpy as np
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(rgba, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(
        path
    )


def split_lines(rgba):
    """(lines, colours) of a drawing: the lines alone, and the flats with the lines filled in."""
    import cv2
    import numpy as np
    from scipy.ndimage import distance_transform_edt

    rgb, a = rgba[..., :3], rgba[..., 3]
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    solid = np.where(a > 0.5, lum, 1.0).astype(
        np.float32
    )  # an outline is dark against what is outside
    k = max(3, round(max(a.shape) * 0.01)) | 1
    # a line is thinner than k: closing it away and looking at what went keeps large dark areas whole
    closed = cv2.morphologyEx(
        solid, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    )
    ink = (
        np.clip((closed - solid - 0.10) / 0.20, 0, 1)
        * np.clip((0.62 - lum) / 0.15, 0, 1)
        * (a > 0.02)
    )
    solid = a > 0.5
    if (
        solid.any() and not solid.all()
    ):  # a soft edge pixel belongs to what it is the edge of
        away, near = distance_transform_edt(~solid, return_indices=True)
        soft = (a > 0) & (away > 0) & (away <= 3)
        ink[soft] = ink[near[0][soft], near[1][soft]]
    line = np.dstack([rgb, ink * a])
    flat = (ink < 0.05) & (a > 0.5)
    colours = rgba.copy()
    if flat.any():
        near = distance_transform_edt(
            ~flat, return_distances=False, return_indices=True
        )
        fill = ink >= 0.05
        colours[fill, :3] = rgb[near[0][fill], near[1][fill]]
    return line, colours


def swap_colours(rgba, swaps, near):
    """Each [from, to]: what is close to `from` moves by the same step, so light and dark stay."""
    import cv2
    import numpy as np

    lab = cv2.cvtColor(rgba[..., :3], cv2.COLOR_RGB2LAB)
    new = lab.copy()
    for a, b in swaps:
        one, two = (
            cv2.cvtColor(np.float32([[c]]) / 255, cv2.COLOR_RGB2LAB)[0, 0]
            for c in (a, b)
        )
        d = lab - one
        # a shadow of a colour differs in lightness first: that counts for less
        far = np.sqrt((d[..., 0] * 0.45) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)
        w = np.clip((near * 1.5 - far) / (near * 0.5), 0, 1)[..., None]
        new += w * (two - one)
    new[..., 0] = np.clip(new[..., 0], 0, 100)
    out = rgba.copy()
    out[..., :3] = np.clip(cv2.cvtColor(new, cv2.COLOR_LAB2RGB), 0, 1)
    return out


def draw_shape(cel):
    """The drawings of a mouth or a shut eye on a patch of skin."""
    import cv2
    import numpy as np

    w = max(64, min(1600, round(cel["width"] * 4)))
    h = round(w * (0.75 if cel["shape"] == "eyelid" else 0.8))
    big = 2
    W, H = w * big, h * big
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
    skin = np.dstack(
        [
            np.full((H, W, 3), np.float32(cel["skin"]) / 255),
            np.clip((1 - r) / 0.18, 0, 1),
        ]
    )
    line, inside = np.float32(cel["line"]) / 255, np.float32(cel["inside"]) / 255
    out = []

    def lay(pic, mask, rgb):
        m = mask.astype(np.float32)[..., None] / 255
        pic[..., :3] = pic[..., :3] * (1 - m) + rgb * m

    def arc(size, a, b, at, wide):
        m = np.zeros((H, W), np.uint8)
        cv2.ellipse(m, (W // 2, round(H * at)), (round(W * size[0]), round(H * size[1])), 0, a, b, 255,
                    max(1, round(W * wide)), cv2.LINE_AA)  # fmt: skip
        return m

    if cel["shape"] == "eyelid":
        pic = skin.copy()
        lay(pic, arc((0.36, 0.16), 15, 165, 0.42, 0.035), line)
        for side in (-1, 1):  # the lashes' ends
            m = np.zeros((H, W), np.uint8)
            a = (round(W * (0.5 + side * 0.345)), round(H * 0.46))
            cv2.line(
                m,
                a,
                (a[0] + side * round(W * 0.06), a[1] - round(H * 0.02)),
                255,
                max(1, round(W * 0.035)),
                cv2.LINE_AA,
            )
            lay(pic, m, line)
        lay(pic, arc((0.32, 0.12), 200, 340, 0.36, 0.012) // 2, line)
        out.append(pic)
    else:
        pic = skin.copy()
        lay(pic, arc((0.24, 0.07), 20, 160, 0.46, 0.018), line)
        out.append(pic)
        # half the width and the height of the open mouth: a i u e o, or half open and open
        vowels = (
            (0.19, 0.20),
            (0.22, 0.055),
            (0.07, 0.07),
            (0.20, 0.11),
            (0.115, 0.16),
        )
        for wide, tall in (
            vowels if cel["shape"] == "vowels" else ((0.16, 0.09), (0.19, 0.19))
        ):
            pic, at, thick = skin.copy(), 0.40 + tall * 0.55, 0.016
            hole = arc((wide, tall), 0, 360, at, 0.01)
            cv2.ellipse(
                hole,
                (W // 2, round(H * at)),
                (round(W * wide), round(H * tall)),
                0,
                0,
                360,
                255,
                -1,
                cv2.LINE_AA,
            )
            lay(pic, hole, inside)
            tongue = np.zeros((H, W), np.uint8)
            cv2.ellipse(tongue, (W // 2, round(H * (at + tall * 0.75))), (round(W * wide * 0.7), round(H * tall * 0.5)), 0, 0, 360,
                        255, -1, cv2.LINE_AA)  # fmt: skip
            lay(
                pic,
                np.minimum(tongue, hole),
                inside * 0.45 + np.float32([0.95, 0.55, 0.55]) * 0.55,
            )
            lay(pic, arc((wide, tall), 0, 360, at, thick), line)
            out.append(pic)
    return [cv2.resize(x, (w, h), interpolation=cv2.INTER_AREA) for x in out]


def make_cel(name, cel, src, out):
    import numpy as np

    folder = out / "cels" / name
    shutil.rmtree(folder, ignore_errors=True)
    files, size, first = [], None, None
    shapes = draw_shape(cel) if "shape" in cel else []
    for i, pic in enumerate(shapes, 1):
        write_picture(folder / f"{i:04d}.png", pic)
        files.append(f"cels/{name}/{i:04d}.png")
    if shapes:
        return files, {"source": cel["shape"], "drawings": len(shapes)}
    for i, f in enumerate(cel["files"], 1):
        pic = read_picture(src / f)
        if max(pic.shape) > 16000:
            fail(f"cels.{name}: {f} is larger than 16000 pixels")
        if size is None:
            size = pic.shape
        elif pic.shape != size:
            fail(f"cels.{name}: {f} is {pic.shape[1]}x{pic.shape[0]}, not {size[1]}x{size[0]}: "
                 "export every drawing at the full canvas size")  # fmt: skip
        cut = (pic[..., 3] < 0.06).mean() > 0.02
        done = pic
        if cut or "line" in cel or cel["colors"]:
            line, flats = split_lines(pic)
            if cel["colors"] or "line" in cel:
                if cel["colors"]:
                    flats = swap_colours(flats, cel["colors"], cel["near"])
                if "line" in cel:
                    line[..., :3] = np.float32(cel["line"]) / 255
                ink = line[..., 3:] / np.maximum(pic[..., 3:], 1e-6)
                done = np.dstack(
                    [flats[..., :3] * (1 - ink) + line[..., :3] * ink, pic[..., 3:]]
                )
            write_picture(folder / "line" / f"{i:04d}.png", line)
            write_picture(folder / "color" / f"{i:04d}.png", flats)
            files += [f"cels/{name}/line/{i:04d}.png", f"cels/{name}/color/{i:04d}.png"]
        write_picture(folder / f"{i:04d}.png", done)
        files.append(f"cels/{name}/{i:04d}.png")
        first = done if first is None else first
    if "face" in cel:
        from PIL import Image

        Image.fromarray(act.mood_sheet(first, cel["face"])).save(
            folder / "moods.jpg", quality=90
        )
        files.append(f"cels/{name}/moods.jpg")
    return files, {"source": ", ".join(cel["files"]), "drawings": len(cel["files"])}


# ---------- effects ----------


class Effect:
    """Particles or lines that come back to their first frame after `loop` seconds."""

    def __init__(self, e, size, fps):
        import numpy as np

        self.e, self.size = e, size
        self.frames = max(2, round(e["loop"] * fps))
        self.unit = size[1] / 1080 * e["size"]
        rng = np.random.default_rng(e["seed"])
        n = {"rain": 260, "snow": 220, "petals": 46, "dust": 90, "speedlines": 120}[
            e["kind"]
        ]
        self.n = round(n * e["amount"])
        self.r = rng.random((self.n, 8))

    def draw(self, frame):
        """RGBA with the colour already multiplied by the alpha."""
        import cv2
        import numpy as np

        w, h = self.size
        frame %= self.frames
        t = frame / self.frames
        mask = np.zeros((h, w), np.uint8)
        kind, e, u = self.e["kind"], self.e, self.unit
        two, sub = 2 * math.pi, 3  # sub: OpenCV draws in eighths of a pixel

        def p(x, y):
            return round(x * 2**sub), round(y * 2**sub)

        for k, r in enumerate(self.r):
            near = 0.35 + 0.65 * r[2]  # size, speed and strength go together: depth
            if kind == "speedlines":
                if (k + frame // 2 * 7) % 3 == 0:
                    continue  # they flicker, on twos
                a = two * r[0] + (frame // 2) * 2.4
                d = math.hypot(w, h) / 2
                inner = (
                    d
                    * (0.55 + 0.35 * ((r[1] + frame // 2 * 0.37) % 1))
                    / min(1.6, max(0.4, e["speed"]))
                )
                wide = (0.002 + 0.007 * r[2]) * e["size"]
                c, s = w / 2, h / 2
                pts = [p(c + math.cos(a) * inner, s + math.sin(a) * inner)]
                pts += [
                    p(c + math.cos(a + q) * d * 1.1, s + math.sin(a + q) * d * 1.1)
                    for q in (-wide, wide)
                ]
                cv2.fillPoly(mask, [np.int32(pts)], 255, cv2.LINE_AA, sub)
                continue
            long = 90 * u * near if kind == "rain" else 0
            edge = 60 * u + long
            rounds = (
                {"rain": 5, "snow": 1, "petals": 1, "dust": 0}[kind]
                * e["speed"]
                * e["loop"]
                / 2
            )
            # whole trips in a loop, or the last frame would not meet the first
            trips = max(1, round(rounds * (0.7 + 0.6 * near))) if kind != "dust" else 0
            fall = (r[1] + trips * t) % 1
            y = -edge + fall * (h + 2 * edge)
            slope = math.tan(
                math.radians(
                    e["angle"]
                    + (0 if kind in ("rain", "dust") else 18 if kind == "petals" else 5)
                )
            )
            x = (r[0] * (w + 2 * edge) + slope * y) % (w + 2 * edge) - edge
            if kind == "rain":
                cv2.line(mask, p(x, y), p(x + slope * long, y + long), int(60 + 150 * near), max(1, round(2.2 * u * near)),
                         cv2.LINE_AA, sub)  # fmt: skip
            elif kind == "snow":
                x += 24 * u * math.sin(two * (t * (1 + int(r[3] * 2)) + r[4]))
                cv2.circle(
                    mask,
                    p(x, y),
                    round(7 * u * near * 2**sub),
                    int(110 + 145 * near),
                    -1,
                    cv2.LINE_AA,
                    sub,
                )
            elif kind == "petals":
                turn = two * (t * (1 + int(r[3] * 3)) + r[4])
                x += 50 * u * math.sin(two * (t + r[5]))
                a, b = 15 * u * near, 8 * u * near * (0.25 + 0.75 * abs(math.sin(turn)))
                cv2.ellipse(mask, p(x, y), (round(a * 2**sub), max(1, round(b * 2**sub))), math.degrees(turn) * 0.5 + 360 * r[6],
                            0, 360, int(150 + 105 * near), -1, cv2.LINE_AA, sub)  # fmt: skip
            else:
                x += 30 * u * math.sin(two * (t + r[4]))
                y = r[1] * h + 24 * u * math.cos(two * (t + r[5]))
                light = 0.35 + 0.65 * (
                    0.5 + 0.5 * math.sin(two * (t * (1 + int(r[3] * 2)) + r[6]))
                )
                cv2.circle(
                    mask,
                    p(x, y),
                    round(4.5 * u * near * 2**sub),
                    int(200 * light * near),
                    -1,
                    cv2.LINE_AA,
                    sub,
                )
        soft = {"dust": 1.6, "snow": 0.8}.get(kind, 0) * u
        a = mask.astype(np.float32) / 255
        if soft:
            a = cv2.GaussianBlur(a, (0, 0), soft)
        return np.dstack([a[..., None] * (np.float32(e["color"]) / 255), a])


# ---------- looks ----------


def grade(rgb, look):
    """The look's colours on a picture (0-1); the .cube holds the same."""
    import numpy as np

    x = rgb * (np.float32(look["tint"]) / 255) * look["brightness"]
    x = (x - 0.5) * look["contrast"] + 0.5
    grey = (x @ np.float32([0.2126, 0.7152, 0.0722]))[..., None]
    return np.clip(grey + (x - grey) * look["saturation"], 0, 1)


def write_cube(path, look):
    import numpy as np

    n = 33
    v = np.linspace(0, 1, n, dtype=np.float32)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")  # red changes fastest
    rows = grade(np.stack([r, g, b], -1).reshape(-1, 3), look)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join("{:.6f} {:.6f} {:.6f}".format(*x) for x in rows)
    path.write_text(f'TITLE "{path.stem}"\nLUT_3D_SIZE {n}\n{body}\n', encoding="utf-8")


# ---------- putting a shot together ----------


def turn_about(x, y, deg, sx, sy):
    """3x3: scaled and turned about 0,0, then put at x,y."""
    import numpy as np

    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c * sx, -s * sy, x], [s * sx, c * sy, y], [0, 0, 1]], np.float64)


class Cel:
    """A cel's drawings, ready to be put on the frame."""

    def __init__(self, folder, cel, size, most):
        import cv2

        self.pics = []
        for i in range(1, drawings_of(cel) + 1):
            p = read_picture(folder / f"{i:04d}.png")
            p[..., :3] *= p[..., 3:]
            self.pics.append(p)
        h, w = self.pics[0].shape[:2]
        self.face, self.joints, self.cut = cel.get("face"), cel.get("joints"), {}
        self.lock, drawn = threading.Lock(), w
        if "height" in cel:
            s = cel["height"] / h
        elif "width" in cel:
            s = cel["width"] / w
        elif "fill" in cel:
            s = cel["fill"] * max(size[0] / w, size[1] / h)
        else:
            s = cel.get("scale", 1)
        small = s * most
        if small < 1:  # shrunk well once, or thin lines would flicker
            to = (max(1, round(w * small)), max(1, round(h * small)))
            self.pics = [
                cv2.resize(p, to, interpolation=cv2.INTER_AREA) for p in self.pics
            ]
        self.k = (
            self.pics[0].shape[1] / drawn
        )  # joints and faces are given in the drawing's own pixels
        self.w, self.h = w * s, h * s  # on the canvas
        self.px = self.pics[0].shape[1] / self.w
        self.pivot, self.shade = cel["pivot"], cel["shade"]

    def acted(self, d, now, sec):
        """A drawing with the face the plan gives it."""
        pic = self.pics[d - 1]
        return (
            act.draw_face(pic, self.face, now["face"], self.k, sec)
            if "face" in now
            else pic
        )

    def bent(self, d, pic, now):
        """(the drawing bent at its joints, how many pixels wider it is on each side)."""
        if not any(now.get("bend", {}).values()):
            return pic, 0
        with self.lock:  # cut once
            if d not in self.cut:
                self.cut[d] = act.Bender(self.pics[d - 1], self.joints, self.k)
            cut = self.cut[d]
        return cut.draw(now["bend"], None if pic is self.pics[d - 1] else pic)


def pose(u, cel, t, sec):
    """A cel's place on the canvas: from its own pixels to canvas pixels."""
    x, y = between(u, "at", t, sec)
    s, turn = between(u, "scale", t, sec), between(u, "turn", t, sec)
    turn += u["sway"] * math.sin(2 * math.pi * sec / u["sway_seconds"])
    px, py = (cel.pivot[0] - 0.5) * cel.w, (cel.pivot[1] - 0.5) * cel.h
    side = -1 if u["flip"] else 1
    m = turn_about(x + px * side, y + py, turn, s * side, s)
    k = 1 / cel.px
    return m @ turn_about(-px - cel.w / 2, -py - cel.h / 2, 0, k, k)


def camera(cam, t, sec, depth, size):
    """From canvas pixels to the frame, for something `depth` away. At the middle with zoom 1
    every depth is where it was laid out."""
    f = 1 / (1 + depth)
    zoom = cam["zoom"] + (cam["zoom_to"] - cam["zoom"]) * t
    cx, cy = (a + (b - a) * t for a, b in zip(cam["at"], cam["to"]))
    if cam["shake"]:
        cx += cam["shake"] * (math.sin(sec * 41) + 0.6 * math.sin(sec * 67 + 1)) / 1.6
        cy += cam["shake"] * (math.sin(sec * 53 + 2) + 0.6 * math.sin(sec * 71)) / 1.6
    z = max(0.02, 1 + (zoom - 1) * f)
    w, h = size[0] / 2, size[1] / 2
    return turn_about(w - (w + (cx - w) * f) * z, h - (h + (cy - h) * f) * z, 0, z, z)


def wind(y, u, sec):
    """How far the wind pushes a cel, in canvas pixels, at y (0 its top, 1 its bottom)."""
    import numpy as np

    far = np.clip(1 - y if u["wave_from"] == "bottom" else y, 0, 1) ** 1.6
    slow, quick = 2 * math.pi * sec / 2.4 - 3.2 * far, 2 * math.pi * sec / 1.1 + 5 * far
    return u["wave"] * far * (np.sin(slow) + 0.35 * np.sin(quick))


def waved(pic, u, sec, px, pad=0):
    """The drawing bent by the wind: more the farther from the end that holds still. pad: rows that
    were added above and below it."""
    import cv2
    import numpy as np

    h, w = pic.shape[:2]
    rows = (np.arange(h, dtype=np.float32) - pad) / max(1, h - 2 * pad - 1)
    shift = wind(rows, u, sec) * px
    xs = np.arange(w, dtype=np.float32)[None] - shift.astype(np.float32)[:, None]
    ys = np.repeat(np.arange(h, dtype=np.float32)[:, None], w, 1)
    return cv2.remap(
        pic,
        xs,
        ys,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )


def shifted(a, dx, dy):
    import cv2
    import numpy as np

    h, w = a.shape
    # past the frame's edge the drawing goes on: no false edge of light there
    return cv2.warpAffine(
        a, np.float32([[1, 0, dx], [0, 1, dy]]), (w, h), borderMode=cv2.BORDER_REPLICATE
    )


def lit(pic, shade, look, size):
    """Cel shading from the outline, as two layers over the drawing: a band of shadow away from
    the light (to multiply) and a rim towards it."""
    import cv2
    import numpy as np

    a = pic[..., 3]
    ang = math.radians(look["light"])
    lx, ly = math.cos(ang), -math.sin(ang)  # towards the light; y is down
    d = size[1] * 0.022
    dark = np.clip(a - shifted(a, lx * d, ly * d), 0, 1)
    dark = np.minimum(cv2.GaussianBlur(dark, (0, 0), size[1] / 700), a) * shade
    r = size[1] * 0.004
    rim = np.clip(a - shifted(a, -lx * r, -ly * r), 0, 1)
    rim = np.minimum(cv2.GaussianBlur(rim, (0, 0), size[1] / 1400), a) * min(
        1, look["rim"] * shade
    )
    return painted(dark, look["shadow"]), painted(rim, look["rim_color"])


def painted(alpha, rgb):
    """One colour where alpha is."""
    import numpy as np

    return np.dstack([alpha[..., None] * (np.float32(rgb) / 255), alpha])


def ground(pic, m, light):
    """m, from a drawing's pixels to the frame, with the drawing laid on the ground behind its feet
    (its lowest point as it stands in the frame)."""
    import numpy as np

    ys, xs = np.nonzero(pic[..., 3] > 0.5)
    feet = float((m[1, 0] * xs + m[1, 1] * ys + m[1, 2]).max()) if len(ys) else 0.0
    lean = -math.cos(math.radians(light)) * 0.9  # away from the light
    return (
        np.array(
            [[1, -lean, lean * feet], [0, 0.28, 0.72 * feet], [0, 0, 1]], np.float64
        )
        @ m
    )


def finish(frame, look):
    """Glow, colour and vignette on the stacked layers."""
    import cv2
    import numpy as np

    h, w = frame.shape[:2]
    if look["bloom"]:
        small = cv2.resize(
            frame, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA
        )
        glow = cv2.GaussianBlur(np.clip(small - 0.72, 0, 1) / 0.28, (0, 0), h / 120)
        glow = cv2.resize(glow, (w, h), interpolation=cv2.INTER_LINEAR) * min(
            1, look["bloom"] * 0.6
        )
        frame = 1 - (1 - np.clip(frame, 0, 1)) * (1 - glow)
    frame = grade(frame, look)
    if look["vignette"]:
        y, x = np.ogrid[-1 : 1 : h * 1j, -1 : 1 : w * 1j]
        frame = frame * (
            1 - look["vignette"] * np.clip((x * x + y * y) / 2, 0, 1) ** 1.5
        )[..., None].astype(np.float32)
    return frame


def stack(under, pic, mode):
    """A layer (colour multiplied by alpha) on the frame."""
    a = pic[..., 3:]
    if mode == "add":
        return under + pic[..., :3]
    if mode == "multiply":
        return under * (1 - a + pic[..., :3])
    return under * (1 - a) + pic[..., :3]


def faded(u):
    if "opacity" in u.get("keys", ()):
        return min(v for _t, v in u["keys"]["opacity"]) < 1
    return min(u["opacity"], u.get("opacity_to", 1)) < 1


def largest(u):
    """(the scale it starts with, the largest it gets)."""
    if tr := u.get("keys", {}).get("scale"):
        return act.value(tr, 0), max(v for _t, v in tr)
    return u["scale"], max(u["scale"], u.get("scale_to", u["scale"]))


class Shot:
    def __init__(self, shot, spec, out, frames):
        self.shot, self.spec, self.frames, self.size = shot, spec, frames, spec["size"]
        self.look = spec["looks"][shot["look"]]
        c, layers = shot["camera"], dict(shot["use"])
        self.parts = {}
        for name, u in layers.items():
            kind, part = u["part"].split("/")
            if kind == "effects":
                self.parts[name] = Effect(spec["effects"][part], self.size, spec["fps"])
                continue
            most, up = 1.0, name
            while up:  # the largest it is ever shown: its own growth and that of what carries it
                x = layers[up]
                start, own = largest(x)
                most *= own if up == name else max(1.0, own / start)
                depth, up = x["depth"], x.get("with")
            most *= max(1 + (z - 1) / (1 + depth) for z in (1, c["zoom"], c["zoom_to"]))
            self.parts[name] = Cel(
                out / "cels" / part, spec["cels"][part], self.size, most
            )

    def place(self, name, f):
        """(from the cel's own pixels to the canvas on this frame, its depth)."""
        import numpy as np

        u, cel = self.layers[name], self.parts[name]
        t = f / max(1, self.frames - 1)
        held = f // u["hold"] * u["hold"] / self.spec["fps"]
        m = pose(u, cel, ease(t, u["ease"]), held)
        if up := u.get("with"):
            carried, depth = self.place(up, f)
            on, under = self.layers[up], self.parts[up]
            rest = np.linalg.inv(pose(on, under, 0, 0))  # `at` was given for that pose
            spot, bend = (
                rest @ [*between(u, "at", ease(t, u["ease"]), held), 1],
                np.eye(3),
            )
            if "joint" in u and "plan" in on:
                bend = act.carried(
                    under.joints,
                    u["joint"],
                    on["plan"][f].get("bend", {}),
                    under.k,
                    spot[:2],
                )
            if on["wave"]:
                y = (bend @ spot)[1]
                y /= max(1, under.pics[0].shape[0] - 1)  # as waved() counts its rows
                late = f // on["hold"] * on["hold"] / self.spec["fps"]
                carried = carried @ turn_about(
                    float(wind(np.float64(y), on, late)) * under.px, 0, 0, 1, 1
                )
            return carried @ bend @ rest @ m, depth
        return m, u["depth"]

    @property
    def layers(self):
        return dict(self.shot["use"])

    def stack(self):
        """[(label, blend mode)] back to front: a layer and the light that falls on it."""
        out = []
        for name, u in self.shot["use"]:
            if u["cast"]:
                out.append((f"{name} cast", "multiply"))
            out.append((name, u["mode"]))
            if getattr(self.parts[name], "shade", 0) and not faded(u):
                out.append((f"{name} shadow", "multiply"))
                if self.look["rim"]:
                    out.append((f"{name} light", "normal"))
        return out

    def layer(self, name, f):
        """{label: picture} of one layer on one frame as the camera sees it, colour multiplied by alpha."""
        import cv2
        import numpy as np

        u, part, (w, h) = self.layers[name], self.parts[name], self.size
        t, sec, c = (
            f / max(1, self.frames - 1),
            f / self.spec["fps"],
            self.shot["camera"],
        )
        moved = ease(t, u["ease"])

        def warp(pic, m):
            return cv2.warpAffine(pic, m[:2], (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                  borderValue=(0, 0, 0, 0))  # fmt: skip

        got = {}
        if isinstance(part, Effect):
            pic, scale = part.draw(f), between(u, "scale", moved, sec)
            x, y = between(u, "at", moved, sec)
            m = turn_about(
                x,
                y,
                between(u, "turn", moved, sec),
                scale * (-1 if u["flip"] else 1),
                scale,
            )
            m = m @ turn_about(-w / 2, -h / 2, 0, 1, 1)
            # weather fills the frame wherever the camera is; one laid out by hand moves with it
            fixed = (
                u["depth"] == 0
                and "to" not in u
                and set(u.get("keys", ())) <= {"opacity"}
                and u["at"] == [w / 2, h / 2]
            )
            view = (
                np.eye(3)
                if fixed
                else camera(c, ease(t, c["ease"]), sec, u["depth"], self.size)
            )
            m = view @ m
            got[name] = pic if np.allclose(m, np.eye(3)) else warp(pic, m)
        else:
            d = drawing(u["sheet"], f)
            if not d:
                return {}
            now = u["plan"][f] if "plan" in u else {}
            pic = part.acted(d, now, f // u["hold"] * u["hold"] / self.spec["fps"])
            m, depth = self.place(name, f)
            pic, pad = part.bent(d, pic, now)
            if u["wave"]:
                pic = waved(
                    pic, u, f // u["hold"] * u["hold"] / self.spec["fps"], part.px, pad
                )
            if pad:
                m = m @ turn_about(-pad, -pad, 0, 1, 1)
            m = camera(c, ease(t, c["ease"]), sec, depth, self.size) @ m
            got[name] = warp(pic, m)
            if u["cast"]:
                flat = warp(
                    pic[..., 3],
                    ground(pic, m, self.look["light"]),
                )
                flat = cv2.GaussianBlur(flat, (0, 0), h / 270) * u["cast"]
                got[f"{name} cast"] = painted(flat, self.look["shadow"])
            if part.shade:
                shadow, light = lit(got[name], part.shade, self.look, self.size)
                if faded(u):
                    a, rgb = (
                        got[name][..., 3:],
                        stack(got[name][..., :3], shadow, "multiply"),
                    )
                    got[name] = np.dstack(
                        [np.minimum(stack(rgb, light, "normal"), a), a]
                    )
                else:
                    got[f"{name} shadow"], got[f"{name} light"] = shadow, light
        seen = np.float32(between(u, "opacity", moved, sec))
        for k, pic in got.items():
            got[k] = (
                cv2.GaussianBlur(pic, (0, 0), u["blur"]) if u["blur"] else pic
            ) * seen
        return got

    def frame(self, f):
        """({label: picture}, the finished frame)."""
        import numpy as np

        w, h = self.size
        made = {}
        for name, _u in self.shot["use"]:
            made |= self.layer(name, f)
        none = np.zeros((h, w, 4), np.float32)
        got = {label: made.get(label, none) for label, _mode in self.stack()}
        done = np.empty((h, w, 3), np.float32)
        done[:] = np.float32(self.spec["background"]) / 255
        for label, mode in self.stack():
            if label in made:
                done = stack(done, got[label], mode)
        return got, finish(np.clip(done, 0, 1), self.look)


def eight(x):
    import numpy as np

    return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


def straight(pic):
    """8-bit RGBA with the colour no longer multiplied by the alpha."""
    import numpy as np

    a = pic[..., 3:]
    return eight(
        np.dstack([np.where(a > 1e-4, pic[..., :3] / np.maximum(a, 1e-4), 0), a])
    )


class Video:
    """Frames into a video as they are made."""

    def __init__(self, path, size, fps, alpha):
        path.parent.mkdir(parents=True, exist_ok=True)
        how = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0"] if alpha else [
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14", "-preset", "medium", "-movflags", "+faststart"]  # fmt: skip
        color = ["-vf", ("scale=out_color_matrix=bt709:out_range=tv,"
                 "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709")]  # fmt: skip
        self.path = path
        self.p = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba" if alpha else "rgb24",
             "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-", *color, *how, str(path)], stdin=subprocess.PIPE)  # fmt: skip

    def add(self, pic):
        self.p.stdin.write(pic.tobytes())

    def close(self):
        self.p.stdin.close()
        if self.p.wait():
            fail(f"ffmpeg could not write {self.path.name}")


def in_order(draw, frames, at_once=4):
    """draw(0), draw(1) ... a few at a time (NumPy and OpenCV let threads run side by side)."""
    with ThreadPoolExecutor(at_once) as pool:
        todo = deque()
        for f in range(frames):
            todo.append(pool.submit(draw, f))
            if len(todo) >= at_once:
                yield todo.popleft().result()
        while todo:
            yield todo.popleft().result()


def write_psd(path, size, layers, merged):
    """[(name, 8-bit RGBA, mode)] back to front as a layered PSD, with the finished picture as its preview."""
    import numpy as np

    w, h = size
    records, pixels = b"", b""
    for name, pic, mode in layers:
        ys, xs = np.nonzero(pic[..., 3])
        box = (
            (int(ys.min()), int(xs.min()), int(ys.max()) + 1, int(xs.max()) + 1)
            if len(ys)
            else (0, 0, 1, 1)
        )
        cut = pic[box[0] : box[2], box[1] : box[3]]
        data = [struct.pack(">H", 0) + cut[..., i].tobytes() for i in (3, 0, 1, 2)]
        records += struct.pack(">4iH", *box, 4)
        for cid, d in zip((-1, 0, 1, 2), data):
            records += struct.pack(">hI", cid, len(d))
        blend = {"normal": b"norm", "add": b"lddg", "multiply": b"mul "}[mode]
        short = name.encode("ascii", "replace")[:255]
        short = bytes([len(short)]) + short
        short += b"\0" * (-len(short) % 4)
        wide = name.encode("utf-16-be")
        wide = struct.pack(">I", len(wide) // 2) + wide
        wide += b"\0" * (-len(wide) % 4)
        extra = (
            struct.pack(">II", 0, 0)
            + short
            + b"8BIMluni"
            + struct.pack(">I", len(wide))
            + wide
        )
        records += (
            b"8BIM" + blend + struct.pack(">BBBBI", 255, 0, 0, 0, len(extra)) + extra
        )
        pixels += b"".join(data)
    info = struct.pack(">h", len(layers)) + records + pixels
    info += b"\0" * (-len(info) % 4)
    section = struct.pack(">I", len(info)) + info + struct.pack(">I", 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(
            b"8BPS"
            + struct.pack(">H6xHIIHH", 1, 3, h, w, 8, 3)
            + struct.pack(">II", 0, 0)
        )
        f.write(struct.pack(">I", len(section)) + section)
        f.write(struct.pack(">H", 0) + merged.transpose(2, 0, 1).tobytes())


def make_shot(name, shot, spec, out, layers, src):
    import numpy as np
    from PIL import Image

    frames = ps.frames_of(shot, spec["fps"])
    main = f"{name}.mp4" if frames > 1 else f"{name}.png"
    for old in (f"{name}.mp4", f"{name}.png"):
        (out / old).unlink(missing_ok=True)
    shutil.rmtree(out / "layers" / name, ignore_errors=True)
    made = Shot(shot, spec, out, frames)
    videos, files = (
        {},
        [main, f"psd/{name}.psd", *write_sheets(out, name, shot, frames, spec["fps"])],
    )
    for n, u in shot["use"]:
        if "plan" in u and frames > 1:
            (out / "acting" / name).mkdir(parents=True, exist_ok=True)
            act.write_plan(out / "acting" / name / f"{n}.csv", u["plan"], spec["fps"])
            files.append(f"acting/{name}/{n}.csv")
    if frames > 1:
        videos[None] = Video(out / main, spec["size"], spec["fps"], False)
        wide = max(2, len(str(len(made.stack()))))
        for i, (n, _mode) in enumerate(made.stack() if layers else [], 1):
            f = f"layers/{name}/{i:0{wide}d}_{n.replace(' ', '_')}.mov"
            videos[n] = Video(out / f, spec["size"], spec["fps"], True)
            files.append(f)
    middle = (frames - 1) // 2
    w, h = spec["size"]
    back = np.full((h, w, 4), [*spec["background"], 255], np.uint8)
    if layers and frames > 1:
        files.append(f"layers/{name}/{0:0{wide}d}_background.png")
        Image.fromarray(back).save(out / files[-1])

    def draw(f):
        got, done = made.frame(f)
        want = layers or f == middle
        return {n: straight(x) for n, x in got.items()} if want else {}, eight(done)

    for f, (got, done) in enumerate(in_order(draw, frames)):
        if f == middle:
            stackup = [("background", back, "normal")]
            stackup += [(n, got[n], mode) for n, mode in made.stack()]
            write_psd(out / "psd" / f"{name}.psd", spec["size"], stackup, done)
        if frames == 1:
            Image.fromarray(done).save(out / main)
        for n, v in videos.items():
            v.add(done if n is None else got[n])
    for v in videos.values():
        v.close()
    if "sound" in shot:
        add_sound(out / main, [shot], src, spec["fps"])
    return files, {"frames": frames}


def add_sound(video, shots, src, fps):
    """The shots' sounds into their video, encoded once; silence where a shot has none."""
    part = video.with_suffix(".part.mp4")
    given, how = [], []
    for i, shot in enumerate(shots):
        seconds = ps.frames_of(shot, fps) / fps
        if "sound" in shot:
            given += ["-i", src / shot["sound"]]
            late = f"adelay={round(shot['sound_at'] * 1000)}:all=1,"
        else:
            given += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            late = ""
        how.append(f"[{i + 1}:a:0]aresample=48000,aformat=channel_layouts=stereo,{late}apad,"
                   f"atrim=0:{seconds:.6f},asetpts=PTS-STARTPTS[a{i}]")  # fmt: skip
    row = "".join(f"[a{i}]" for i in range(len(shots)))
    how.append(f"{row}concat=n={len(shots)}:v=0:a=1[a]")
    ps.ffmpeg("-i", video, *given, "-filter_complex", ";".join(how), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
              "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", part)  # fmt: skip
    part.replace(video)


def anime(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    if not src.is_dir():
        fail("anime works on a project folder")
    layers = os.environ.get("LAYERS", "1").strip() != "0"
    given = [
        src / n for n in ("anime.yaml", "anime.yml", "anime.txt") if (src / n).is_file()
    ]
    if len(given) > 1:
        fail(f"keep one of {', '.join(f.name for f in given)}")
    text = given[0].read_text(encoding="utf-8-sig") if given else first_anime(src)
    spec = read_anime(text, src)
    project = src.resolve().name
    if f"{project}_anime" in spec["shots"]:
        fail("a shot cannot be called <project>_anime: that is the joined video")
    out.mkdir(parents=True, exist_ok=True)
    (out / "anime.yaml").write_text(text, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        # a copy: a push while this runs must not end up under the key of what was there before
        sounds = {s["sound"] for s in spec["shots"].values() if "sound" in s}
        doing = [
            u["act"] for s in spec["shots"].values() for _n, u in s["use"] if "act" in u
        ]
        played = {a[k] for a in doing for k in ("motion", "acting") if k in a}
        for f in (
            {f for c in spec["cels"].values() for f in c["files"]} | sounds | played
        ):
            shutil.copyfile(src / f, pathlib.Path(tmp, f))
        from prod_lips import files_for

        for f in {n for s in sounds for x in LANGUAGES for n in files_for(s, x)}:
            if (src / f).is_file():
                shutil.copyfile(src / f, pathlib.Path(tmp, f))
        build(spec, pathlib.Path(tmp), out, project, layers)


def build(spec, src, out, project, layers):
    hear(spec, src, out)
    job = ps.Register(out, "anime", project, spec, keys_of(spec, src, layers), parts_of)
    t0 = time.time()

    def effect(name):
        e = Effect(spec["effects"][name], spec["size"], spec["fps"])
        v = Video(out / "effects" / f"{name}.mov", spec["size"], spec["fps"], True)
        for pic in in_order(lambda f: straight(e.draw(f)), e.frames):
            v.add(pic)
        v.close()
        return [f"effects/{name}.mov"], {"source": e.e["kind"]}

    def look(name):
        write_cube(out / "looks" / f"{name}.cube", spec["looks"][name])
        return [f"looks/{name}.cube"], {}

    for n, c in spec["cels"].items():
        job.part(f"cels/{n}", lambda n=n, c=c: make_cel(n, c, src, out))
    for n in spec["effects"]:
        job.part(f"effects/{n}", lambda n=n: effect(n))
    for n in spec["looks"]:
        job.part(f"looks/{n}", lambda n=n: look(n))
    for n, s in spec["shots"].items():
        job.part(f"shots/{n}", lambda n=n, s=s: make_shot(n, s, spec, out, layers, src))
    moving = [n for n in spec["shots"] if job.parts[f"shots/{n}"]["frames"] > 1]
    if len(moving) > 1:
        voiced = any("sound" in spec["shots"][n] for n in moving)
        ps.join(moving, spec, out, f"{project}_anime", mute=voiced)
        if voiced:
            shots = [spec["shots"][n] for n in moving]
            add_sound(out / f"{project}_anime.mp4", shots, src, spec["fps"])
    counts = f"{len(spec['cels'])} cels, {len(spec['effects'])} effects, {len(spec['looks'])} looks, {len(spec['shots'])} shots"
    job.finish(counts, t0, [
        "To change a part: edit anime.yaml, or paint on cels/<name>/0001.png, push it to the project",
        "and name it as that cel's file. Then run prod ai anime again."])  # fmt: skip


if __name__ == "__main__":
    anime(sys.argv[1], sys.argv[2])
