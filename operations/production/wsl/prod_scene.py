"""prod-ai scene: a 3D scene made of parts that can be changed one at a time.

A scene.yaml (or the same text in scene.txt) names the parts and the shots:

  size: 1920x1080          # fps, samples and background are optional too
  fps: 24
  background: "#dfe6ee"
  tone: exact              # exact: colours as given; film: softer highlights, paler colours
  assets:                  # a pushed .glb .fbx .obj .stl .ply .usdz .blend, or a simple shape
    hero:  {file: robot.glb, height: 1.8}  # or fit: 1.8 (its longest side), or scale: 0.01
    floor: {shape: floor, size: 12, color: "#c9c2b8"}
  lights:
    day:   {preset: soft}  # studio soft dramatic top neon outdoor; power: 1.5, ambient: 0.3
    night: {ambient: 0.05, lamps: [{at: [2, -3, 4], power: 300, size: 1, color: "#88aaff"}]}
  shots:
    s01:                   # no seconds: a picture. camera left out: everything in the frame
      lights: day
      use: {hero: {at: [0, 0, 0], turn: 20}, floor: {}}
    s02:
      seconds: 3
      lights: night
      camera: {at: [0, -6, 1.6], look: [0, 0, 1], to: [2, -5, 1.6], lens: 40}
      use: {hero: {to: [1, 0, 0]}, floor: {}, second: {asset: hero, at: [-2, 1, 0]}}

Without a scene.yaml the pushed models are put on a floor in one picture, and the scene.yaml
that says so is written, ready to change. Metres, z is up, the camera looks along +y.

Output: <shot>.png or <shot>.mp4, <project>_scene.mp4 when two or more shots move (and its
timeline), and every part to edit: assets/<name>.blend, lights/<name>.blend, shots/<shot>.blend
(links to the parts), usd/<shot>/<shot>.usdc, exr/<shot>.exr (depth, normals, motion, light and
cryptomatte passes). scene.json is the register: each part's file, version key and the shots
that use it; scene.txt says it in words.

Cloth and hair are worked out once and kept in the part's own file, as long as the longest shot
that uses it (a still shows them hanging). As parts of their own or on a model:

  flag:  {shape: cloth, size: [1.5, 1], hang: left, wind: [3, 0, 0], color: "#b01c26"}
  sheet: {shape: cloth, size: [2, 2], over: table}    # falls over that asset: use both at one place
  hero:  {file: hero.glb, height: 1.8,
          cloth: {part: Cape, pin: 0.08},             # an object or a material of the model
          hair: {length: 0.25, above: 0.86, bare: front, color: "#2a1a10"}}

hang: left (a flag), top (a curtain), corners, or flat; stiff: 0 (silk) to 1 (canvas); wind in
metres a second; settle: seconds it hangs before the shot (0 shows a sheet falling). hair also takes
part, count, thick, lift (1 stands up, 0 lies down) and curl. They follow the model's own movement,
the wind, and where a shot moves the model to (to, turn_to): each other way through a shot is worked
out in an asset of its own, <asset>_<shot>. A cloth that lies on something (hang: flat, over) goes
along with it as it is.

motion moves a model that has a skeleton (prod ai rig gives it one) as a person did: a .bvh from
prod ai mocap or any other place. The bones may have other names and lengths:

  hero:  {file: hero_rig.glb, height: 1.8, motion: dance.bvh}  # or {file: dance.bvh, start: 2, speed: 0.5}

It replaces the model's own movement and holds its last pose; cloth and hair follow it.

Changing one part: run it again. A part or shot whose inputs are the same as in an earlier
version of the job is taken from there; only what the change touches is made again.

UNREAL=1 also packs the scene for Unreal Engine 5 in unreal/: every asset in centimetres (.fbx with
its skeleton and movement; .abc where cloth or hair moves), where lights, cameras and assets are,
and import_in_unreal.py, which builds a level and a sequence for each shot when run in Unreal.

PASSES=still (one EXR a shot, its middle frame), all (every frame: large) or 0; USD=0: no USD;
SAMPLES=64; FORCE=1: make everything again.
"""

import hashlib
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse

from prod_3d import BLENDER, HERE, MODELS, env_num, fail
from prod_retarget import read_bvh

VERSION = 1  # part of every key: raise it when the same input would give another result
SIM_VERSION = 2  # the same for cloth, hair and motion
SHAPES = ("floor", "cube", "sphere", "cloth")
HANGS = ("left", "top", "corners", "flat")
SIDES = ("none", "front", "back", "left", "right")
LOOKS = ("studio", "soft", "dramatic", "top", "neon", "outdoor")
BESIDE = {".mtl", ".bin", ".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".bmp", ".webp", ".exr", ".hdr", ".dds", ".usd", ".usda", ".usdc", ".abc"}  # fmt: skip
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
TONES = ("exact", "film")
TOP = {"size", "fps", "samples", "background", "tone", "assets", "lights", "shots"}
KEYS = {
    "asset": {
        "file",
        "height",
        "fit",
        "scale",
        "shape",
        "size",
        "color",
        "cloth",
        "hair",
        "motion",
    },
    "motion": {"file", "start", "speed"},
    "sheet": {"shape", "size", "color", "hang", "over", "wind", "stiff", "settle"},
    "cloth": {"part", "pin", "wind", "stiff", "settle"},
    "hair": {
        "part",
        "length",
        "count",
        "thick",
        "above",
        "bare",
        "lift",
        "curl",
        "color",
        "wind",
        "stiff",
        "settle",
    },
    "lights": {"preset", "power", "ambient", "lamps", "scale"},
    "lamp": {"at", "look", "power", "size", "color"},
    "camera": {"at", "to", "look", "look_to", "lens", "angle", "elevation"},
    "shot": {"seconds", "lights", "camera", "use"},
    "use": {"asset", "at", "to", "turn", "turn_to", "scale"},
}


# ---------- reading scene.yaml ----------


def number(v, where, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
        fail(f"{where}: a number, not {v!r}")
    if not lo <= v <= hi:
        fail(f"{where}: {lo} to {hi}, not {v}")
    return float(v)


def point(v, where):
    if not isinstance(v, list) or len(v) != 3:
        fail(f"{where}: three numbers [x, y, z], not {v!r}")
    return [number(x, where, -1000, 1000) for x in v]


def colour(v, where):
    if not isinstance(v, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        fail(f'{where}: a colour like "#ffcc00" (in quotes), not {v!r}')
    return [int(v[i : i + 2], 16) for i in (1, 3, 5)]


def table(v, where, allowed=None):
    v = {} if v is None else v
    if not isinstance(v, dict):
        fail(f"{where}: name: value lines, not {v!r}")
    for k in v:
        if allowed is not None and k not in allowed:
            fail(f"{where}: no setting {k!r} ({', '.join(sorted(allowed))})")
        if allowed is None and not (isinstance(k, str) and NAME.fullmatch(k)):
            fail(
                f"{where}: name {k!r}: small letters, digits, - and _ (quote a number)"
            )
    return v


def read_forces(v, where, stiff):
    """What cloth and hair both take."""
    wind = point(v.get("wind", [0, 0, 0]), f"{where}.wind")
    if math.hypot(*wind) > 40:
        fail(f"{where}.wind: at most 40 metres a second")
    return {
        "wind": wind,
        "stiff": number(v.get("stiff", stiff), f"{where}.stiff", 0, 1),
        "settle": number(v.get("settle", 2), f"{where}.settle", 0, 10),
    }


def read_sheet(v, where):
    v = table(v, where, KEYS["sheet"])
    size = v.get("size", [1.5, 1])
    size = size if isinstance(size, list) else [size, size]
    if len(size) != 2:
        fail(f"{where}.size: [width, height]")
    out = {
        "shape": "cloth",
        "size": [number(x, f"{where}.size", 0.01, 100) for x in size],
    }
    if max(out["size"]) > 20 * min(out["size"]):
        fail(f"{where}.size: one side is more than 20 times the other")
    out["hang"] = v.get("hang", "flat" if "over" in v else "left")
    if out["hang"] not in HANGS:
        fail(f"{where}.hang: {', '.join(HANGS)}")
    if out["hang"] == "flat" and "over" not in v:
        fail(f"{where}: a flat cloth needs over: the asset it falls on")
    if "over" in v:
        out["over"] = v["over"]
    if "color" in v:
        out["color"] = colour(v["color"], f"{where}.color")
    return out | read_forces(v, where, 0.2)


def read_worn(v, where):
    v = table(v, where, KEYS["cloth"])
    if not isinstance(v.get("part"), str):
        fail(f"{where}: part: the object or the material of the model that is cloth")
    return {
        "part": v["part"],
        "pin": number(v.get("pin", 0.08), f"{where}.pin", 0.001, 1),
        **read_forces(v, where, 0.2),
    }


def read_hair(v, where):
    v = table(v, where, KEYS["hair"])
    out = {
        "count": int(number(v.get("count", 2500), f"{where}.count", 1, 20000)),
        "color": colour(v.get("color", "#2a1a10"), f"{where}.color"),
        "bare": v.get("bare", "none"),
        **read_forces(v, where, 0.12),
    }
    for k, usual, lo, hi in (("length", 0.2, 0.002, 5), ("thick", 0.004, 0.0001, 0.1), ("above", 0, 0, 0.99),
                             ("lift", 0.35, 0, 1), ("curl", 0, 0, 1)):  # fmt: skip
        out[k] = number(v.get(k, usual), f"{where}.{k}", lo, hi)
    if out["bare"] not in SIDES:
        fail(f"{where}.bare: {', '.join(SIDES)}")
    if "part" in v:
        if not isinstance(v["part"], str):
            fail(f"{where}.part: the name of an object or a material of the model")
        out["part"] = v["part"]
    return out


def read_motion(v, where, src):
    v = table({"file": v} if isinstance(v, str) else v, where, KEYS["motion"])
    name = str(v.get("file", ""))
    if (
        not name
        or pathlib.PurePath(name).name != name
        or not name.lower().endswith(".bvh")
    ):
        fail(
            f"{where}: the name of a pushed .bvh (prod ai mocap makes one), not {name!r}"
        )
    if not (src / name).is_file():
        fail(f"{where}: {name} is not in the project (prod push it)")
    try:
        read_bvh((src / name).read_text(encoding="utf-8", errors="replace"))
    except (ValueError, IndexError, KeyError, TypeError) as e:
        fail(f"{where}: {name} cannot be read as BVH ({e})")
    return {
        "file": name,
        "start": number(v.get("start", 0), f"{where}.start", 0, 86400),
        "speed": number(v.get("speed", 1), f"{where}.speed", 0.05, 20),
    }


def read_asset(v, where, src):
    if isinstance(v, dict) and v.get("shape") == "cloth":
        return read_sheet(v, where)
    v = table(v, where, KEYS["asset"])
    if ("file" in v) == ("shape" in v):
        fail(f"{where}: give file or shape (one of them)")
    out = {}
    if "file" in v:
        f = src / str(v["file"])
        if f.name != str(v["file"]) or f.suffix.lower() not in MODELS | {".blend"}:
            fail(
                f"{where}: file: the name of a pushed model or .blend, not {v['file']!r}"
            )
        if not f.is_file():
            fail(f"{where}: {f.name} is not in the project (prod push it)")
        if "size" in v:
            fail(f"{where}: size is for a shape; a model takes height or scale")
        out["file"] = f.name
    else:
        if v["shape"] not in SHAPES:
            fail(f"{where}: shape: {', '.join(SHAPES)}")
        out["shape"] = v["shape"]
        usual = 10 if v["shape"] == "floor" else 1
        out["size"] = number(v.get("size", usual), f"{where}.size", 0.001, 1000)
    if len({"height", "fit", "scale"} & set(v)) > 1:
        fail(f"{where}: one of height, fit and scale")
    if "height" in v and v.get("shape") == "floor":
        fail(f"{where}: a floor has no height")
    for k in ("height", "fit", "scale"):
        if k in v:
            out[k] = number(v[k], f"{where}.{k}", 0.0001, 1000)
    if "color" in v:
        out["color"] = colour(v["color"], f"{where}.color")
    if "cloth" in v:
        if "file" not in v:
            fail(f"{where}: cloth is for a model; a cloth of its own is shape: cloth")
        out["cloth"] = read_worn(v["cloth"], f"{where}.cloth")
    if "motion" in v:
        if "file" not in v:
            fail(f"{where}: motion is for a model with a skeleton")
        out["motion"] = read_motion(v["motion"], f"{where}.motion", src)
    if "hair" in v:
        if v.get("shape") == "floor":
            fail(f"{where}: a floor has no hair")
        out["hair"] = read_hair(v["hair"], f"{where}.hair")
    return out


def read_lights(v, where):
    v = table(v, where, KEYS["lights"])
    if "preset" in v and "lamps" in v:
        fail(f"{where}: preset or lamps, not both")
    out = {
        "power": number(v.get("power", 1), f"{where}.power", 0, 1000),
        "ambient": number(v.get("ambient", 0.25), f"{where}.ambient", 0, 100),
    }
    if "lamps" in v:
        if not isinstance(v["lamps"], list):
            fail(f"{where}.lamps: a list")
        out["lamps"] = []
        for i, x in enumerate(v["lamps"], 1):
            at = f"{where}.lamps[{i}]"
            x = table(x, at, KEYS["lamp"])
            if "at" not in x:
                fail(f"{at}: needs at: [x, y, z]")
            lamp = {
                "at": point(x["at"], f"{at}.at"),
                "look": point(x.get("look", [0, 0, 1]), f"{at}.look"),
                "power": number(x.get("power", 300), f"{at}.power", 0, 1e6),
                "size": number(x.get("size", 1), f"{at}.size", 0.01, 100),
                "color": colour(x.get("color", "#ffffff"), f"{at}.color"),
            }
            if lamp["at"] == lamp["look"]:
                fail(f"{at}: at and look are the same point")
            out["lamps"].append(lamp)
        return out
    out["preset"] = v.get("preset", "soft")
    if out["preset"] not in LOOKS:
        fail(f"{where}.preset: {', '.join(LOOKS)}")
    out["scale"] = number(v.get("scale", 2), f"{where}.scale", 0.01, 1000)
    return out


def read_camera(v, where):
    c = table(v, where, KEYS["camera"])
    cam = {"lens": number(c.get("lens", 50), f"{where}.lens", 5, 1000)}
    if "at" not in c:
        for k in ("to", "look", "look_to"):
            if k in c:
                fail(f"{where}: {k} needs at")
        cam["angle"] = number(c.get("angle", 25), f"{where}.angle", -360, 360)
        cam["elevation"] = number(c.get("elevation", 12), f"{where}.elevation", -85, 85)
        return cam
    for k in ("angle", "elevation"):
        if k in c:
            fail(f"{where}: {k} is for a camera without at")
    cam["at"] = point(c["at"], f"{where}.at")
    cam["look"] = point(c.get("look", [0, 0, 1]), f"{where}.look")
    for k in ("to", "look_to"):
        if k in c:
            cam[k] = point(c[k], f"{where}.{k}")
    end = (cam.get("to", cam["at"]), cam.get("look_to", cam["look"]))
    if cam["at"] == cam["look"] or end[0] == end[1]:
        fail(f"{where}: at and look are the same point")
    return cam


def read_shot(v, where, assets, lights):
    v = table(v, where, KEYS["shot"])
    out = {"seconds": number(v.get("seconds", 0), f"{where}.seconds", 0, 120)}
    out["lights"] = v.get("lights", next(iter(lights)))
    if not isinstance(out["lights"], str) or out["lights"] not in lights:
        fail(f"{where}: no lights {out['lights']!r} ({', '.join(lights)})")
    out["use"] = {}
    for name, x in table(v.get("use", {a: {} for a in assets}), f"{where}.use").items():
        at = f"{where}.use.{name}"
        x = table(x, at, KEYS["use"])
        asset = x.get("asset", name)
        if not isinstance(asset, str) or asset not in assets:
            fail(f"{at}: no asset {asset!r} ({', '.join(assets)})")
        p = {
            "asset": asset,
            "at": point(x.get("at", [0, 0, 0]), f"{at}.at"),
            "turn": number(x.get("turn", 0), f"{at}.turn", -36000, 36000),
            "scale": number(x.get("scale", 1), f"{at}.scale", 0.0001, 1000),
        }
        if "to" in x:
            p["to"] = point(x["to"], f"{at}.to")
        if "turn_to" in x:
            p["turn_to"] = number(x["turn_to"], f"{at}.turn_to", -36000, 36000)
        out["use"][name] = p
    if not out["use"]:
        fail(f"{where}: use at least one asset")
    out["camera"] = read_camera(v.get("camera"), f"{where}.camera")
    return out


def load_yaml(text, file):
    import yaml

    class Loader(yaml.SafeLoader):
        """Safe, and a name written twice is a mistake, not the last one wins."""

        def construct_mapping(self, node, deep=False):
            seen = set()
            for k, _v in node.value:
                if k.value in seen:
                    fail(
                        f"{file} line {k.start_mark.line + 1}: {k.value} is there twice"
                    )
                if isinstance(k.value, str):
                    seen.add(k.value)
            return super().construct_mapping(node, deep)

    try:
        return yaml.load(text, Loader)  # noqa: S506 - a SafeLoader
    except yaml.YAMLError as e:
        fail(f"{file} cannot be read: {e}")


def read_size(data):
    size = str(data.get("size", "1920x1080"))
    m = re.fullmatch(r"(\d{2,4})x(\d{2,4})", size)
    if not m or any(int(x) % 2 or not 64 <= int(x) <= 4096 for x in m.groups()):
        fail(f"size: like 1920x1080, even numbers from 64 to 4096, not {size}")
    return [int(m[1]), int(m[2])]


def read_fps(data):
    fps = number(data.get("fps", 24), "fps", 1, 120)
    if fps != int(fps):
        fail("fps: a whole number")
    return int(fps)


def read_scene(text, src):
    data = table(load_yaml(text, "scene.yaml"), "scene.yaml", TOP)
    out = {
        "size": read_size(data),
        "fps": read_fps(data),
        "samples": int(number(data.get("samples", 64), "samples", 1, 4096)),
        "background": colour(data.get("background", "#e6e6e8"), "background"),
    }
    out["tone"] = data.get("tone", "exact")
    if out["tone"] not in TONES:
        fail(f"tone: {', '.join(TONES)}")
    assets = table(data.get("assets"), "assets")
    if not assets:
        fail("scene.yaml names no assets")
    out["assets"] = {k: read_asset(v, f"assets.{k}", src) for k, v in assets.items()}
    for k, a in out["assets"].items():
        if "over" in a and (
            not isinstance(a["over"], str)
            or "over" in out["assets"].get(a["over"], {"over": 1})
        ):
            fail(
                f"assets.{k}: over: another asset that is not itself a cloth over something, not {a['over']!r}"
            )
    lights = table(data.get("lights"), "lights") or {"default": {}}
    out["lights"] = {k: read_lights(v, f"lights.{k}") for k, v in lights.items()}
    shots = table(data.get("shots"), "shots") or {"s01": {}}
    out["shots"] = {
        k: read_shot(v, f"shots.{k}", out["assets"], out["lights"])
        for k, v in shots.items()
    }
    return out


def first_scene(src):
    """The scene.yaml for a project that has only models: side by side on a floor, one picture."""
    files = sorted(
        f
        for f in src.iterdir()
        if f.suffix.lower() in MODELS | {".blend"} and not f.name.startswith((".", "_"))
    )
    if not files:
        fail(
            "push a 3D model (.glb, .fbx, .obj, .blend ...) or a scene.yaml that names shapes"
        )
    names, assets, use = {"floor"}, [], []
    for i, f in enumerate(files):
        base = re.sub(r"[^a-z0-9_-]+", "-", f.stem.lower()).strip("-_")[:34] or "model"
        name, k = base, 2
        while name in names:
            name, k = f"{base}-{k}", k + 1
        names.add(name)
        file = json.dumps(f.name, ensure_ascii=False)
        assets.append(f'  "{name}": {{file: {file}, fit: 1.6}}')
        x = round((i - (len(files) - 1) / 2) * 2, 2)
        use.append(f'"{name}": {{at: [{x}, 0, 0]}}')
    floor = max(12, 4 * len(files))
    return f"""size: 1920x1080
fps: 24
assets:
{chr(10).join(assets)}
  floor: {{shape: floor, size: {floor}, color: "#d9d4cc"}}
lights:
  soft: {{preset: soft}}
shots:
  s01:
    lights: soft
    camera: {{angle: 25, elevation: 12}}
    use: {{{", ".join(use)}, floor: {{}}}}
"""


# ---------- keys: what a part is made from ----------


def key(*parts):
    text = json.dumps([VERSION, *parts], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def model_hash(src, name):
    """A model's content with the pushed materials and pictures it names. A .blend and a .usd can
    keep the names compressed: there every one counts."""
    model = src / name
    beside = sorted(
        f
        for f in src.rglob("*")
        if f.is_file() and f.suffix.lower() in BESIDE and f != model
    )
    files = [model]
    if model.suffix.lower() in (".blend", ".usd", ".usdc", ".usdz"):
        files += beside
    else:
        text = model.read_text(encoding="utf-8", errors="replace").lower()
        for f in sorted(
            beside, key=lambda f: f.suffix.lower() != ".mtl"
        ):  # an .mtl names pictures
            # (a Mac writes an accent as a letter of its own)
            forms = [unicodedata.normalize(k, f.name) for k in ("NFC", "NFD")]
            forms += [urllib.parse.quote(n) for n in forms]
            if any(n.lower() in text for n in forms):
                files.append(f)
                if f.suffix.lower() == ".mtl":
                    text += f.read_text(encoding="utf-8", errors="replace").lower()
    return [[f.relative_to(src).as_posix(), file_hash(f)] for f in files]


def parts_of(shot, assets):
    """The parts a shot is put together from, and what a cloth in it fell on."""
    used = {u["asset"] for u in shot["use"].values()}
    used |= {assets[a]["over"] for a in used if "over" in assets[a]}
    return sorted({f"assets/{a}" for a in used} | {f"lights/{shot['lights']}"})


def simulated(a):
    return a.get("shape") == "cloth" or "cloth" in a or "hair" in a


def as_long(a):
    """Whether an asset's file has keys for as long as the shots last."""
    return simulated(a) or "motion" in a


def carried(a):
    """Whether where a shot moves the asset to shows in its cloth or hair."""
    return simulated(a) and a.get("hang") != "flat"


def way_of(u, frames):
    """How a shot moves an asset, from where it starts and as large as it is; None: it stays."""
    turn = u.get("turn_to", u["turn"]) - u["turn"]
    x, y, z = ((b - a) / u["scale"] for a, b in zip(u["at"], u.get("to", u["at"])))
    a = math.radians(-u["turn"])
    by = (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z)
    by = [round(v, 6) + 0.0 for v in by]
    if frames == 1 or not (any(by) or turn):
        return None
    return {"by": by, "turn": turn, "frames": frames}


def carry(spec):
    """Cloth and hair move with the way a shot takes them: an asset of its own for each way. The
    first keeps the asset's name when no shot has the asset at rest."""
    assets, ways = spec["assets"], {}
    for shot, s in spec["shots"].items():
        long = frames_of(s, spec["fps"])
        at = [
            (u["asset"], u["at"], u["turn"], u["scale"], way_of(u, long))
            for u in s["use"].values()
        ]
        for u, (a, *how) in zip(s["use"].values(), at):
            if carried(assets[a]):
                way = how[-1]
                if way and "over" in assets[a]:  # does what it hangs over go with it?
                    way["over"] = (assets[a]["over"], *how) in at
                ways.setdefault(a, []).append((way, shot, u))
    for name, uses in ways.items():
        plain, made = assets[name], []
        free = not any(way is None for way, _s, _u in uses)
        free = free and not any(a.get("over") == name for a in assets.values())
        for way, shot, u in uses:
            if way is None:
                continue
            as_name = next((n for n, w in made if w == way), None)
            if as_name is None:
                as_name, i = name, 1
                while as_name in assets and not (free and as_name == name):
                    as_name = f"{name}_{shot}" + (f"_{i}" if i > 1 else "")
                    i += 1
                free = False
                made.append((as_name, way))
                assets[as_name] = {**plain, "carry": way}
            u["asset"] = as_name


def sim_frames(spec, name):
    """How many frames an asset's cloth, hair and motion last: the longest shot that has it."""
    part = f"assets/{name}"
    long = [
        frames_of(s, spec["fps"])
        for s in spec["shots"].values()
        if part in parts_of(s, spec["assets"])
    ]
    return max(long, default=1)


def keys_of(spec, src, passes, usd):
    """{part: key}: assets and lights from their own settings (a model also from its file's
    content), a shot from its settings and the keys of the parts it uses."""
    keys = {}
    for name, a in spec["assets"].items():
        content = model_hash(src, a["file"]) if "file" in a else None
        keys[f"assets/{name}"] = key("asset", a, content, spec["fps"])
        if "motion" in a:
            content = file_hash(src / a["motion"]["file"])
            keys[f"assets/{name}"] = key(keys[f"assets/{name}"], content)
        if as_long(a):
            keys[f"assets/{name}"] = key(
                keys[f"assets/{name}"], SIM_VERSION, sim_frames(spec, name)
            )
    for name, a in spec["assets"].items():
        if "over" in a:
            keys[f"assets/{name}"] = key(
                keys[f"assets/{name}"], keys[f"assets/{a['over']}"]
            )
    for name, v in spec["lights"].items():
        keys[f"lights/{name}"] = key("lights", v)
    look = [spec[k] for k in ("size", "fps", "samples", "background", "tone")]
    for name, s in spec["shots"].items():
        used = {p: keys[p] for p in parts_of(s, spec["assets"])}
        # shots made before parts carried their own name in the file mixed these two up
        taken = ["named"] if f"lights_{s['lights']}" in s["use"] else []
        keys[f"shots/{name}"] = key("shot", s, look, passes, usd, used, *taken)
    return keys


# ---------- earlier versions ----------


def earlier(out, register="scene.json"):
    """[(folder, parts)] of the job's other versions, the newest first."""
    out = out.resolve()
    if not re.fullmatch(r"v\d{3,}", out.name):
        return []
    found = []
    for d in out.parent.iterdir():
        if d.name == out.name or d.is_symlink() or not re.fullmatch(r"v\d{3,}", d.name):
            continue
        try:
            data = json.loads((d / register).read_text(encoding="utf-8"))
            found.append((int(d.name[1:]), d, dict(data["parts"])))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return [(d, parts) for _n, d, parts in sorted(found, key=lambda x: -x[0])]


def take(part, want, versions, out):
    """The part from an earlier version that has the same key and all its files as they were
    made; its register entry, or None."""
    for folder, parts in versions:
        old = parts.get(part)
        if not isinstance(old, dict) or old.get("key") != want or not old.get("files"):
            continue
        if any(
            not (folder / f).is_file() or file_hash(folder / f) != h
            for f, h in old["files"].items()
        ):
            continue  # cleaned away, or changed by hand since
        for f in old["files"]:
            to = out / f
            to.parent.mkdir(parents=True, exist_ok=True)
            to.unlink(missing_ok=True)
            shutil.copy2(
                folder / f, to
            )  # a copy: retouching one version leaves the other
        return {**old, "from": old.get("from") or folder.name}
    return None


def why(part, want, versions):
    if not versions or part not in versions[0][1]:
        return "new"
    if versions[0][1][part].get("key") != want:
        return "changed"
    return "its files were gone or edited"


# ---------- making the parts ----------


def blender(job):
    job = {**job, "op": f"scene_{job['op']}"}
    cmd = [
        str(BLENDER),
        "-b",
        "--factory-startup",
        "-P",
        str(HERE / "prod_3d_blend.py"),
    ]
    r = subprocess.run([*cmd, "--", json.dumps(job)], capture_output=True, text=True, timeout=6 * 3600, check=False)  # fmt: skip
    lines = r.stdout.splitlines()
    line = next((x for x in reversed(lines) if x.startswith("RESULT ")), None)
    if r.returncode or line is None:
        tail = "\n".join((r.stdout + r.stderr).splitlines()[-25:])
        fail(f"Blender could not make {job['name']}:\n{tail}")
    return json.loads(line[7:])


def frame_all(shot, boxes, size):
    """A camera that has every used model in the frame; floors count only when alone."""
    used = list(shot["use"].values())
    things = [u for u in used if not boxes[u["asset"]]["floor"]] or used
    pts = []
    for u in things:
        lo, hi = boxes[u["asset"]]["lo"], boxes[u["asset"]]["hi"]
        # any turn fits: the corner farthest from the asset's own axis, all the way round
        r = max(math.hypot(x, y) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]))
        r *= u["scale"]
        for at in (u["at"], u.get("to", u["at"])):
            for k in range(12):
                x = at[0] + r * math.cos(k * math.pi / 6)
                y = at[1] + r * math.sin(k * math.pi / 6)
                pts += [(x, y, at[2] + z * u["scale"]) for z in (lo[2], hi[2])]
    mid = [(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)]
    c = shot["camera"]
    a, e = math.radians(c["angle"]), math.radians(c["elevation"])
    back = (math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))
    right = (math.cos(a), math.sin(a), 0.0)
    up = (-math.sin(a) * math.sin(e), math.cos(a) * math.sin(e), math.cos(e))
    half = 18 / c["lens"]  # Blender's 36 mm sensor fits the longer side
    w, h = size
    tan_w, tan_h = half * min(1, w / h) * 0.86, half * min(1, h / w) * 0.86

    def dot(p, q):
        return sum(x * y for x, y in zip(p, q))

    dist = 0.1
    for p in pts:
        rel = [p[i] - mid[i] for i in range(3)]
        near = dot(rel, back)
        dist = max(
            dist, near + abs(dot(rel, right)) / tan_w, near + abs(dot(rel, up)) / tan_h
        )
    return {
        "at": [mid[i] + back[i] * dist for i in range(3)],
        "look": mid,
        "lens": c["lens"],
    }


def ffmpeg(*args):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
        check=True,
    )


def frames_of(shot, fps):
    """How many frames a shot has: 1 is a picture, a shot with seconds has at least 2."""
    return max(2, round(shot["seconds"] * fps)) if shot["seconds"] else 1


def make_shot(name, shot, spec, boxes, out, passes, usd):
    cam = shot["camera"]
    if "at" not in cam:
        cam = frame_all(shot, boxes, spec["size"])
    frames = frames_of(shot, spec["fps"])
    for d, on in (("shots", True), ("usd", usd), ("exr", passes != "0")):
        if on:
            (out / d).mkdir(exist_ok=True)
    main = f"{name}.mp4" if frames > 1 else f"{name}.png"
    for old in (f"{name}.mp4", f"{name}.png", f"exr/{name}.exr"):
        (out / old).unlink(missing_ok=True)
    for old in (out / "usd" / name, out / "exr" / name):
        shutil.rmtree(old, ignore_errors=True)
    with tempfile.TemporaryDirectory() as tmp:
        made = blender({
            "op": "shot", "name": f"shots/{name}", "out": str(out.resolve()), "shot": name, "png": tmp,
            "use": shot["use"], "lights": shot["lights"], "camera": cam, "frames": frames,
            "points": any(simulated(spec["assets"][u["asset"]]) for u in shot["use"].values()),
            "ambient": spec["lights"][shot["lights"]]["ambient"], "passes": passes, "usd": usd,
            **{k: spec[k] for k in ("fps", "size", "samples", "background", "tone")}})  # fmt: skip
        pngs = pathlib.Path(tmp)
        if frames > 1:
            ffmpeg("-framerate", spec["fps"], "-start_number", 1, "-i", pngs / "%04d.png", "-c:v", "libx264",
                   "-pix_fmt", "yuv420p", "-crf", 16, "-movflags", "+faststart", out / main)  # fmt: skip
        else:
            shutil.copyfile(pngs / "0001.png", out / main)
    return [main, *made["files"]], {"frames": frames, "device": made["device"]}


class Register:
    """A job's parts: each one made, or taken from an earlier version when its key is the same,
    and written down in <kind>.json."""

    def __init__(self, out, kind, project, spec, keys, parts_of):
        self.out, self.kind, self.project, self.spec, self.keys = (
            out,
            kind,
            project,
            spec,
            keys,
        )
        self.versions = (
            [] if os.environ.get("FORCE", "0") == "1" else earlier(out, f"{kind}.json")
        )
        self.parts, self.lines, self.used = {}, [], {}
        for name, s in spec["shots"].items():
            for p in parts_of(s):
                self.used.setdefault(p, []).append(name)

    def part(self, name, make):
        """make() gives (its files, more to write down)."""
        t, want = time.time(), self.keys[name]
        got = take(name, want, self.versions, self.out)
        if got is None:
            files, more = make()
            made = {f: file_hash(self.out / f) for f in files}
            got = {"key": want, "files": made, **more}
            note = f"made ({why(name, want, self.versions)}), {time.time() - t:.0f}s"
        else:
            note = f"kept from {got['from']}"
        self.parts[name] = got
        self.write()  # a run that stops leaves what it finished
        self.lines.append(f"{name}: {note}")
        print(self.lines[-1], flush=True)

    def write(self):
        rows = {
            p: v if p.startswith("shots/") else {**v, "used_by": self.used.get(p, [])}
            for p, v in self.parts.items()
        }
        data = {"schema": 1, "project": self.project, "version": self.out.resolve().name,
                self.kind: self.spec, "parts": rows}  # fmt: skip
        tmp = self.out / f".{self.kind}.json.part"
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        tmp.replace(self.out / f"{self.kind}.json")
        return rows

    def finish(self, counts, t0, how):
        """<kind>.txt: what was made, what was kept and what uses what."""
        rows = self.write()
        kept = sum("from" in p for p in self.parts.values())
        total = f"{len(self.parts) - kept} made, {kept} kept from an earlier version, {time.time() - t0:.0f}s"
        words = [f"{self.project}: {counts}", total, "", *self.lines]
        words += [
            "",
            "What uses what (change a part and only these shots are made again):",
        ]
        words += [
            f"  {p}: {', '.join(v['used_by']) or 'no shot'}"
            for p, v in rows.items()
            if "used_by" in v
        ]
        words += ["", *how]
        (self.out / f"{self.kind}.txt").write_text(
            "\n".join(words) + "\n", encoding="utf-8"
        )
        print(total, flush=True)


UNREAL_VERSION = 2


def unreal_name(project):
    """A folder of its own in Unreal, which takes no signs and reads A and a as one."""
    name = re.sub(r"[^a-z0-9_]", "_", project.lower())
    if name == project:
        return name
    return f"{name}_{hashlib.sha256(project.encode()).hexdigest()[:8]}"


def for_unreal(job, spec, out, project):
    """unreal/: the parts as Unreal reads them, and the script that puts them together there."""
    folder = out / "unreal"
    folder.mkdir(exist_ok=True)

    def pack(name):
        r = blender({"op": "unreal_asset", "name": f"unreal/{name}", "asset": name, "out": str(folder.resolve()),
                     "file": str((out / "assets" / f"{name}.blend").resolve()), "frames": sim_frames(spec, name)})  # fmt: skip
        file = f"{name}.{'abc' if r['kind'] == 'cache' else 'fbx'}"
        row = {
            "file": file,
            "kind": r["kind"],
            "frames": r["frames"],
            "materials": r["materials"],
        }
        pictures = {f"unreal/{m['texture']}" for m in r["materials"] if "texture" in m}
        return [f"unreal/{file}", *sorted(pictures)], {"unreal": row}

    for n in spec["assets"]:
        part = f"unreal/{n}"
        job.keys[part] = key(
            "unreal", UNREAL_VERSION, job.keys[f"assets/{n}"], sim_frames(spec, n)
        )
        job.used[part] = job.used.get(f"assets/{n}", [])
        job.part(part, lambda n=n: pack(n))
    where = blender({
        "op": "unreal_set", "name": "unreal/scene.json",
        "lights": {n: str((out / "lights" / f"{n}.blend").resolve()) for n in spec["lights"]},
        "shots": {n: {"file": str((out / "shots" / f"{n}.blend").resolve()), "frames": frames_of(s, spec["fps"]),
                      "lights": s["lights"], "use": {k: u["asset"] for k, u in s["use"].items()}}
                  for n, s in spec["shots"].items()}})  # fmt: skip
    data = {
        "project": unreal_name(project), "fps": spec["fps"], "size": spec["size"],
        "assets": {n: job.parts[f"unreal/{n}"]["unreal"] for n in spec["assets"]},
        "lights": where["lights"], "shots": where["shots"],
    }  # fmt: skip
    (folder / "scene.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    (folder / "import_in_unreal.py").unlink(missing_ok=True)
    shutil.copyfile(HERE / "prod_unreal_import.py", folder / "import_in_unreal.py")
    print(
        "unreal/: run import_in_unreal.py in Unreal (Tools > Execute Python Script)",
        flush=True,
    )


def join(shots, spec, out, title, mute=False):
    """The moving shots one after the other, as a video and as a timeline."""
    from prod_timeline import Timeline, enabled, safely

    with tempfile.TemporaryDirectory() as tmp:
        lst = pathlib.Path(tmp, "list.txt")
        for n in shots:
            os.symlink((out / f"{n}.mp4").resolve(), pathlib.Path(tmp, f"{n}.mp4"))
        lst.write_text("".join(f"file '{n}.mp4'\n" for n in shots), encoding="utf-8")
        ffmpeg("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", *(["-an"] if mute else []), "-movflags", "+faststart",
               out / f"{title}.mp4")  # fmt: skip

    def go():
        tl = Timeline(title, spec["fps"], *spec["size"], out)
        for n in shots:
            seconds = frames_of(spec["shots"][n], spec["fps"]) / spec["fps"]
            tl.clip(out / f"{n}.mp4", 0, seconds, name=n, made=True)
        return tl.write()

    if enabled():
        safely(go)


def scene(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    if not src.is_dir():
        fail("scene works on a project folder")
    passes = os.environ.get("PASSES", "").strip().lower() or "still"
    if passes not in ("still", "all", "0"):
        fail(f"PASSES: still, all or 0, not {passes}")
    usd = os.environ.get("USD", "1") != "0"
    names = ("scene.yaml", "scene.yml", "scene.txt")
    given = [src / n for n in names if (src / n).is_file()]
    if len(given) > 1:
        fail(f"keep one of {', '.join(f.name for f in given)}")
    text = given[0].read_text(encoding="utf-8-sig") if given else first_scene(src)
    spec = read_scene(text, src)
    if f"{src.resolve().name}_scene" in spec["shots"]:
        fail("a shot cannot be called <project>_scene: that is the joined video")
    if os.environ.get("SAMPLES", "").strip():
        spec["samples"] = int(env_num("SAMPLES", 64, 1, 4096, int))
    if not BLENDER.exists():
        fail(f"Blender is not at {BLENDER} (ai-setup)")
    carry(spec)
    out.mkdir(parents=True, exist_ok=True)
    (out / "scene.yaml").write_text(text, encoding="utf-8")
    project = src.resolve().name
    t0 = time.time()
    job = Register(
        out,
        "scene",
        project,
        spec,
        keys_of(spec, src, passes, usd),
        lambda s: parts_of(s, spec["assets"]),
    )

    def asset(name):
        a = spec["assets"][name]
        order = {
            "op": "asset",
            "name": f"assets/{name}",
            "asset": name,
            "fps": spec["fps"],
            **a,
        }
        if "file" in a:
            order["file"] = str((src / a["file"]).resolve())
        if "motion" in a:
            path = str((src / a["motion"]["file"]).resolve())
            order["motion"] = {**a["motion"], "file": path}
        if as_long(a):
            order["frames"] = sim_frames(spec, name)
        if "over" in a:
            order["over_file"] = str((out / "assets" / f"{a['over']}.blend").resolve())
        (out / "assets").mkdir(exist_ok=True)
        r = blender({**order, "out": str((out / "assets" / f"{name}.blend").resolve())})
        return [f"assets/{name}.blend"], {
            "box": r["box"],
            "source": a.get("file") or a["shape"],
        }

    def lights(name):
        (out / "lights").mkdir(exist_ok=True)
        dest = str((out / "lights" / f"{name}.blend").resolve())
        blender(
            {
                "op": "lights",
                "name": f"lights/{name}",
                "lights": name,
                **spec["lights"][name],
                "out": dest,
            }
        )
        return [f"lights/{name}.blend"], {}

    for n in sorted(spec["assets"], key=lambda n: "over" in spec["assets"][n]):
        job.part(f"assets/{n}", lambda n=n: asset(n))
    for n in spec["lights"]:
        job.part(f"lights/{n}", lambda n=n: lights(n))
    boxes = {
        n: {**job.parts[f"assets/{n}"]["box"], "floor": a.get("shape") == "floor"}
        for n, a in spec["assets"].items()
    }
    for n, s in spec["shots"].items():
        job.part(
            f"shots/{n}",
            lambda n=n, s=s: make_shot(n, s, spec, boxes, out, passes, usd),
        )
    if os.environ.get("UNREAL", "0") == "1":
        for_unreal(job, spec, out, project)
    moving = [n for n in spec["shots"] if job.parts[f"shots/{n}"]["frames"] > 1]
    if len(moving) > 1:
        join(moving, spec, out, f"{project}_scene")
    counts = f"{len(spec['assets'])} assets, {len(spec['lights'])} light set-ups, {len(spec['shots'])} shots"
    job.finish(counts, t0, [
        "To change a part: edit scene.yaml, or open assets/<name>.blend in Blender, save it, push it",
        "to the project and name it as that asset's file. Then run prod ai scene again."])  # fmt: skip


if __name__ == "__main__":
    scene(sys.argv[1], sys.argv[2])
