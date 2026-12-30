"""prod-ai 3D tools on Blender (headless; Cycles renders on the GPU when there is one):

  optimize3d  a model made light for the web, AR and games: fewer triangles, smaller textures, Draco
  lod         levels of detail: the model at 100/50/25/10% for game engines (Unity, Unreal, Godot)
  retopo      an even all-quad surface rebuilt over a scan or AI model, its colours baked on
  uv          new UVs (smart, lightmap or cube) with a picture of the layout and a checker copy
  material    a material on a model: gold, silver, chrome, copper, plastic, matte, ceramic, rubber,
              glass or clay, in any colour
  light3d     a model rendered under a lighting set-up (studio, soft, dramatic, top, neon, outdoor)
  product3d   product shots of a model: a seamless backdrop in the brand colour, front, 3/4, side,
              top and close, in post and story shapes, and a turntable video
  physics     copies of a model dropped onto a floor, bouncing and settling, as a video
  export3d    a model written as GLB, FBX, OBJ, STL, PLY and USDZ
  texture     a photo of a surface made into a seamless PBR material: albedo, normal, roughness,
              height, and a preview on a sphere and a cube

Models: .glb, .gltf, .fbx, .obj, .stl, .ply, .usdz (make one from a picture with prod model3d).
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from prod_ai import IMAGE

HERE = pathlib.Path(__file__).resolve().parent
BLENDER = pathlib.Path.home() / ".local/bin/blender"
MODELS = {".glb", ".gltf", ".fbx", ".obj", ".stl", ".ply", ".usdz", ".usd", ".usdc"}
SIZES = {
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}


def fail(msg):
    sys.exit(msg)


def models(src, skip=()):
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(src.iterdir())
    files = [
        f
        for f in files
        if f.suffix.lower() in MODELS
        and not f.name.startswith((".", "_"))
        and not f.stem.endswith(skip)
    ]
    if not files:
        fail(
            "push a 3D model (.glb, .fbx, .obj, .stl, .ply, .usdz); prod model3d makes one from a picture"
        )
    return files


def named(files):
    """(file, output name): chair.glb and chair.stl become chair_glb and chair_stl."""
    from prod_photo import out_stems

    return list(zip(files, out_stems(files)))


def env_num(key, default, lo, hi, kind=float):
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    try:
        v = kind(float(raw))
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo}-{hi}: {raw}")
    return v


def blend(job, timeout=7200):
    """Runs one job in Blender; its RESULT dict."""
    if not BLENDER.exists():
        fail(f"Blender is not at {BLENDER} (prod run uses it; see ai-setup)")
    r = subprocess.run([str(BLENDER), "-b", "--factory-startup", "-P", str(HERE / "prod_3d_blend.py"), "--", json.dumps(job)],
                       capture_output=True, text=True, timeout=timeout, check=False)  # fmt: skip
    line = next(
        (ln for ln in reversed(r.stdout.splitlines()) if ln.startswith("RESULT ")), None
    )
    if r.returncode or line is None:
        tail = "\n".join((r.stdout + r.stderr).splitlines()[-25:])
        fail(f"Blender could not do it ({job['op']}):\n{tail}")
    return json.loads(line[7:])


def video(frames_dir, dest, fps=30):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(fps), "-i", str(frames_dir / "%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(dest)], check=True)  # fmt: skip
    shutil.rmtree(frames_dir, ignore_errors=True)


def kb(p):
    return p.stat().st_size / 1024


def sheet(pngs, dest, h=480):
    from PIL import Image

    ims = []
    for p in pngs:
        with Image.open(p) as im:
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, (236, 236, 238, 255))
            bg.alpha_composite(im)
            ims.append(bg.convert("RGB").resize((round(im.width * h / im.height), h)))
    out = Image.new(
        "RGB", (sum(i.width for i in ims) + 20 * (len(ims) + 1), h + 40), (60, 60, 64)
    )
    x = 20
    for i in ims:
        out.paste(i, (x, 20))
        x += i.width + 20
    out.save(dest, quality=88)


def colour_env(key, default):
    import re

    raw = os.environ.get(key, "").strip() or default
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        fail(f"{key} must look like #RRGGBB: {raw}")
    return [int(raw[i : i + 2], 16) for i in (1, 3, 5)]


# ---------- tools ----------


def optimize3d(src, out):
    """Makes each model light: duplicate points welded, triangles cut to TRIS (or RATIO), textures
    no larger than TEXMAX px, Draco compression (DRACO=0 for viewers without it).
    TRIS=20000  RATIO=  TEXMAX=1024  DRACO=1
    Output: <name>_opt.glb and optimize3d.txt (triangles and size before and after)."""
    out = pathlib.Path(out)
    target = int(env_num("TRIS", 20000, 100, 5_000_000, int))
    ratio = env_num("RATIO", 0.0, 0.0, 1.0)
    texmax = int(env_num("TEXMAX", 1024, 0, 8192, int))
    draco = os.environ.get("DRACO", "1") != "0"
    rows = ["model\ttriangles\tsize KB"]
    t0 = time.time()
    for f, name in named(models(src, ("_opt",))):
        r = blend({"op": "optimize", "in": str(f), "out": str(out / f"{name}_opt"), "target": 0 if ratio else target,
                   "ratio": ratio or None, "texmax": texmax, "draco": draco})  # fmt: skip
        dest = out / f"{name}_opt.glb"
        rows.append(
            f"{f.name}\t{r['before']:,} -> {r['after']:,}\t{kb(f):,.0f} -> {kb(dest):,.0f}"
        )
        print(
            f"{f.name}: {r['before']:,} -> {r['after']:,} triangles, {kb(f):,.0f} -> {kb(dest):,.0f} KB",
            flush=True,
        )
    (out / "optimize3d.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def lod(src, out):
    """Levels of detail for game engines: each model at LEVELS=1,0.5,0.25,0.1 of its triangles.
    Output: <name>_LOD0.glb ..., <name>_lods.glb (every level, objects named _LOD0, _LOD1 ...,
    as Unity's LOD Group and Unreal read them), <name>_lods.fbx with FBX=1, <name>_lods.jpg (the
    levels side by side) and lod.txt."""
    out = pathlib.Path(out)
    raw = os.environ.get("LEVELS", "1,0.5,0.25,0.1")
    try:
        levels = [float(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        fail(f"LEVELS: shares of the triangles, comma between: {raw}")
    if not levels or not all(0 < x <= 1 for x in levels) or len(levels) > 6:
        fail("LEVELS: 1 to 6 shares, each 0-1")
    rows = []
    t0 = time.time()
    for f, name in named(models(src, ("_LOD0", "_LOD1", "_LOD2", "_LOD3", "_lods"))):
        r = blend(
            {
                "op": "lod",
                "in": str(f),
                "out": str(out / name),
                "levels": levels,
                "fbx": os.environ.get("FBX") == "1",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            shots = []
            for i in range(len(levels)):
                blend({"op": "render", "in": str(out / f"{name}_LOD{i}.glb"), "out": str(pathlib.Path(tmp) / f"l{i}"),
                       "size": [480, 480], "samples": 16, "views": [["v", 30, 15]], "light": "studio"})  # fmt: skip
                shots.append(pathlib.Path(tmp) / f"l{i}_v.png")
            sheet(shots, out / f"{name}_lods.jpg")
        counts = ", ".join(f"LOD{i} {c:,}" for i, c in enumerate(r["counts"]))
        rows.append(f"{f.name}: {counts} triangles")
        print(rows[-1], flush=True)
    (out / "lod.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def retopo(src, out):
    """Rebuilds the surface of a scan or an AI model (prod model3d) as even quads: a voxel
    remesh closes it, Blender's octree remesh lays all-quad faces near FACES=4000 (the octree
    takes steps: about 4x more faces each), and the original's colours are baked onto new UVs
    (TEXTURE=1024 px; BAKE=0 to skip).
    Output: <name>_retopo.glb, <name>_retopo.jpg (before | after, wireframe-free renders) and
    retopo.txt."""
    out = pathlib.Path(out)
    faces = int(env_num("FACES", 4000, 200, 200000, int))
    tex = int(env_num("TEXTURE", 1024, 256, 4096, int))
    bake = os.environ.get("BAKE", "1") != "0"
    rows = []
    t0 = time.time()
    for f, name in named(models(src, ("_retopo",))):
        r = blend(
            {
                "op": "retopo",
                "in": str(f),
                "out": str(out / f"{name}_retopo"),
                "target": faces,
                "texture": tex,
                "bake": bake,
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            for tag, path in (("a", f), ("b", out / f"{name}_retopo.glb")):
                blend({"op": "render", "in": str(path), "out": str(pathlib.Path(tmp) / tag), "size": [640, 640], "samples": 24,
                       "views": [["v", 30, 15]], "light": "studio"})  # fmt: skip
            sheet(
                [pathlib.Path(tmp) / "a_v.png", pathlib.Path(tmp) / "b_v.png"],
                out / f"{name}_retopo.jpg",
            )
        rows.append(f"{f.name}: {r['before']:,} -> {r['after']:,} faces ({r['how']})")
        print(rows[-1], flush=True)
    (out / "retopo.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def draw_uv(data, dest, size=2048):
    """The UV layout as a picture: every face's outline, on a light grid."""
    from PIL import Image, ImageDraw

    polys = json.loads(data.read_text())
    data.unlink()
    im = Image.new("RGB", (size, size), (250, 250, 252))
    d = ImageDraw.Draw(im)
    for k in range(1, 8):
        d.line((k * size / 8, 0, k * size / 8, size), fill=(228, 228, 234))
        d.line((0, k * size / 8, size, k * size / 8), fill=(228, 228, 234))
    for poly in polys:
        d.polygon([(u * size, (1 - v) * size) for u, v in poly], outline=(40, 90, 200))
    im.save(dest)


def uv(src, out):
    """New UVs for each model: METHOD=smart (by angle, ANGLE=66), lightmap (no overlaps, for baked
    light) or cube (boxes and buildings).
    Output: <name>_uv.glb (its own materials, new UVs), <name>_uv_uv.png (the layout) and
    <name>_uv_checker.glb and a render of the checker on it (stretching shows as uneven squares)."""
    out = pathlib.Path(out)
    method = os.environ.get("METHOD", "smart").strip().lower() or "smart"
    if method not in ("smart", "lightmap", "cube"):
        fail("METHOD must be smart, lightmap or cube")
    angle = env_num("ANGLE", 66, 1, 89)
    t0 = time.time()
    for f, name in named(models(src, ("_uv", "_uv_checker"))):
        blend(
            {
                "op": "uv",
                "in": str(f),
                "out": str(out / f"{name}_uv"),
                "method": method,
                "angle": angle,
                "checker": True,
            }
        )
        draw_uv(out / f"{name}_uv_uv.json", out / f"{name}_uv_uv.png")
        blend({"op": "render", "in": str(out / f"{name}_uv_checker.glb"), "out": str(out / f"{name}_uv_checker"),
               "size": [800, 800], "samples": 24, "views": [["front", 0, 12], ["back", 180, 12]]})  # fmt: skip
        print(f"{f.name}: {method} UVs -> {name}_uv.glb, {name}_uv_uv.png", flush=True)
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def material(src, out):
    """A material on each model. PRESET=gold, silver, chrome, copper, plastic, matte, ceramic,
    rubber, glass or clay; COLOR=#hex sets the colour (plastic, matte, ceramic and rubber keep the
    model's own colours or texture without it).
    Output: <name>_<preset>.glb and <name>_<preset>.jpg (front, 3/4 and side, studio light)."""
    out = pathlib.Path(out)
    preset = os.environ.get("PRESET", "plastic").strip().lower() or "plastic"
    presets = (
        "gold",
        "silver",
        "chrome",
        "copper",
        "plastic",
        "matte",
        "ceramic",
        "rubber",
        "glass",
        "clay",
    )
    if preset not in presets:
        fail(f"PRESET must be one of {', '.join(presets)}")
    colour = (
        colour_env("COLOR", "#000000") if os.environ.get("COLOR", "").strip() else None
    )
    t0 = time.time()
    for f, name in named(models(src, tuple(f"_{p}" for p in presets))):
        stem = out / f"{name}_{preset}"
        blend(
            {
                "op": "material",
                "in": str(f),
                "out": str(stem),
                "preset": preset,
                "color": colour,
            }
        )
        blend(
            {
                "op": "render",
                "in": str(stem) + ".glb",
                "out": str(stem),
                "size": [800, 800],
                "samples": 64,
                "bg": [235, 235, 238],
            }
        )
        sheet(
            [
                pathlib.Path(f"{stem}_{v}.png")
                for v in ("front", "three-quarter", "side")
            ],
            pathlib.Path(f"{stem}.jpg"),
        )
        for v in ("front", "three-quarter", "side"):
            pathlib.Path(f"{stem}_{v}.png").unlink(missing_ok=True)
        print(f"{f.name}: {preset} -> {stem.name}.glb, {stem.name}.jpg", flush=True)
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def light3d(src, out):
    """Each model rendered under LIGHT=studio (key, fill, rim), soft (big soft boxes), dramatic
    (hard side light), top (from above), neon (pink and cyan) or outdoor (sun and sky), or all.
    ASPECT=1:1 (4:5, 9:16, 16:9), SAMPLES=96, BG=#hex for a backdrop (default: transparent).
    Output: <name>_<light>_front.png, _three-quarter.png, _side.png and light3d.jpg (all of them)."""
    out = pathlib.Path(out)
    looks = ("studio", "soft", "dramatic", "top", "neon", "outdoor")
    raw = os.environ.get("LIGHT", "studio").strip().lower() or "studio"
    chosen = looks if raw == "all" else (raw,)
    if raw != "all" and raw not in looks:
        fail(f"LIGHT must be one of {', '.join(looks)} or all")
    aspect = os.environ.get("ASPECT", "1:1").strip() or "1:1"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}")
    samples = int(env_num("SAMPLES", 96, 8, 1024, int))
    bg = colour_env("BG", "#000000") if os.environ.get("BG", "").strip() else None
    t0 = time.time()
    shots = []
    for f, name in named(models(src)):
        for look in chosen:
            r = blend({"op": "render", "in": str(f), "out": str(out / f"{name}_{look}"), "size": list(SIZES[aspect]),
                       "samples": samples, "light": look, "bg": bg})  # fmt: skip
            shots.append(out / f"{name}_{look}_three-quarter.png")
            print(
                f"{f.name}: {look} light ({r['device']}) -> {name}_{look}_*.png",
                flush=True,
            )
    sheet(shots, out / "light3d.jpg")
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def product3d(src, out):
    """Product shots of each model on a seamless backdrop (a floor curving up into a wall).
    BG=#hex the backdrop (default: a light tint of the brand colour); LIGHT=studio (as light3d);
    ASPECT=4:5,9:16 the shapes; SAMPLES=64; TURN=1 also a 5 s turntable (TURN=0: none).
    COLOUR=true keeps close to the model's own colours where a side faces the camera; light and
    shadow still change them (COLOUR=soft, the default: gentler highlights, strong reds go pink).
    Views: front, three-quarter, side, top and close.
    Output: <name>_<aspect>_<view>.png, <name>_studio_turntable.mp4 and product3d.jpg."""
    out = pathlib.Path(out)
    from prod_design import brand_kit, tint

    if os.environ.get("BG", "").strip():
        bg = colour_env("BG", "#ffffff")
    else:
        bg = list(tint(brand_kit()[1], 0.82))
    look = os.environ.get("LIGHT", "studio").strip().lower() or "studio"
    aspects = [
        a.strip()
        for a in (os.environ.get("ASPECT", "") or "4:5,9:16").split(",")
        if a.strip()
    ]
    for a in aspects:
        if a not in SIZES:
            fail(f"ASPECT: {', '.join(SIZES)}")
    samples = int(env_num("SAMPLES", 64, 8, 2048, int))
    turn = os.environ.get("TURN", "1") != "0"
    colour = os.environ.get("COLOUR", "").strip().lower() or "soft"
    colour = {"1": "true", "0": "soft", "false": "soft"}.get(
        colour, colour
    )  # a recipe's yes or no
    if colour not in ("soft", "true"):
        fail("COLOUR must be soft or true")
    views = [
        ["front", 0, 10],
        ["three-quarter", 35, 16],
        ["side", 90, 8],
        ["top", 20, 55],
        ["close", 25, 12, 0.55],
    ]
    t0 = time.time()
    shots = []
    for f, name in named(models(src)):
        for a in aspects:
            tag = a.replace(":", "x")
            blend({"op": "render", "in": str(f), "out": str(out / f"{name}_{tag}"), "size": list(SIZES[a]), "samples": samples,
                   "light": look, "bg": bg, "views": views, "colour": colour})  # fmt: skip
            shots.append(out / f"{name}_{tag}_three-quarter.png")
        if turn:
            stem = out / f"{name}_turn"
            blend({"op": "render", "in": str(f), "out": str(stem), "size": [864, 1080], "samples": max(12, samples // 6),
                   "light": look, "bg": bg, "views": [], "turntable": 150, "colour": colour})  # fmt: skip
            video(pathlib.Path(f"{stem}_frames"), out / f"{name}_studio_turntable.mp4")
        print(
            f"{f.name}: {len(views) * len(aspects)} shots{', a turntable' if turn else ''}",
            flush=True,
        )
    sheet(shots, out / "product3d.jpg")
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def physics(src, out):
    """Copies of the model dropped onto a floor: they fall, bounce and settle (rigid bodies).
    COUNT=6 copies, SECONDS=4, BOUNCE=0.35 (0-1), SEED=1, ASPECT=9:16, FLOOR=#hex, SAMPLES=32.
    Output: <name>_drop.mp4."""
    out = pathlib.Path(out)
    count = int(env_num("COUNT", 6, 1, 40, int))
    seconds = env_num("SECONDS", 4, 1, 20)
    aspect = os.environ.get("ASPECT", "9:16").strip() or "9:16"
    if aspect not in SIZES:
        fail(f"ASPECT must be one of {', '.join(SIZES)}")
    t0 = time.time()
    for f, name in named(models(src)):
        stem = out / f"{name}_drop"
        r = blend({"op": "physics", "in": str(f), "out": str(stem), "count": count, "seconds": seconds,
                   "bounce": env_num("BOUNCE", 0.35, 0, 1), "seed": int(env_num("SEED", 1, 0, 1e6, int)),
                   "size": list(SIZES[aspect]), "floor": colour_env("FLOOR", "#ebebee"),
                   "samples": int(env_num("SAMPLES", 32, 4, 512, int))}, timeout=14400)  # fmt: skip
        video(pathlib.Path(f"{stem}_frames"), out / f"{name}_drop.mp4")
        print(
            f"{f.name}: {r['pieces']} copies, {r['frames']} frames ({r['device']}) -> {name}_drop.mp4",
            flush=True,
        )
    print(f"done in {time.time() - t0:.0f}s", flush=True)


def copy_model(f, dest):
    """Copies a model file; an OBJ also takes its .mtl files and the textures they name,
    which keep their names (the files point at each other by name)."""
    shutil.copy(f, dest)
    if f.suffix.lower() != ".obj":
        return
    for line in f.read_text(errors="replace").splitlines():
        if not line.startswith("mtllib "):
            continue
        mtl = f.parent / line[7:].strip()
        if not mtl.is_file():
            continue
        shutil.copy(mtl, dest.parent / mtl.name)
        for row in mtl.read_text(errors="replace").splitlines():
            parts = row.split()
            if (
                parts
                and parts[0].startswith(("map_", "bump", "disp", "norm"))
                and len(parts) > 1
            ):
                rel = parts[-1].replace("\\", "/")
                tex = (mtl.parent / rel).resolve()
                if tex.is_file() and mtl.parent.resolve() in tex.parents:
                    to = dest.parent / tex.relative_to(mtl.parent.resolve())
                    to.parent.mkdir(
                        parents=True, exist_ok=True
                    )  # textures/ kept as it was
                    shutil.copy(tex, to)


def export3d(src, out):
    """Each model written as TO=glb,fbx,obj,stl,ply,usdz (any of them).
    Output: <name>.<ext> for each, and export3d.txt (sizes)."""
    out = pathlib.Path(out)
    allowed = ("glb", "fbx", "obj", "stl", "ply", "usdz")
    to = [
        t.strip().lower().lstrip(".")
        for t in (os.environ.get("TO", "") or ",".join(allowed)).split(",")
        if t.strip()
    ]
    for t in to:
        if t not in allowed:
            fail(f"TO: {', '.join(allowed)}")
    rows = []
    for f, name in named(models(src)):
        same = [t for t in to if f".{t}" == f.suffix.lower()]
        targets = [t for t in to if t not in same]
        for t in same:  # already in that format: copied as it is
            copy_model(f, out / f"{name}.{t}")
        if targets:
            blend(
                {"op": "convert", "in": str(f), "out": str(out / name), "to": targets}
            )
        targets = same + targets
        for t in targets:
            p = out / f"{name}.{t}"
            rows.append(f"{f.name}\t{p.name}\t{kb(p):,.0f} KB")
        print(f"{f.name} -> {', '.join(targets)}", flush=True)
    (out / "export3d.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")


# ---------- texture ----------


def pbr_maps(img, strength=2.0):
    """(albedo, normal, roughness, height) arrays from an RGB photo of a surface (uint8)."""
    import cv2
    import numpy as np

    rgb = img.astype(np.float32) / 255
    grey = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    # albedo: the light's large shading divided out, the colour kept
    k = max(3, (min(grey.shape) // 8) | 1)
    shade = cv2.GaussianBlur(grey, (k, k), 0) + 1e-3
    albedo = np.clip(rgb / shade[..., None] * shade.mean(), 0, 1)
    height = cv2.GaussianBlur(grey, (0, 0), 1.2)
    height = (height - height.min()) / (np.ptp(height) + 1e-6)
    dx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3) * strength
    dy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3) * strength
    n = np.stack(
        [-dx, dy, np.ones_like(dx)], axis=-1
    )  # OpenGL normal map (green up), as glTF and Blender take
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    normal = n * 0.5 + 0.5
    detail = np.abs(grey - cv2.GaussianBlur(grey, (0, 0), 3))
    rough = np.clip(0.55 + 2.0 * detail - 0.25 * (grey - grey.mean()), 0.05, 1.0)
    return albedo, normal, rough, height


def texture(src, out):
    """Each photo of a surface (wood, stone, fabric, brick, leather ...) made into a seamless PBR
    material: the photo made to tile (prod ai pattern PHOTO=1's way), then albedo (the light's
    shading taken out), a normal map (OpenGL, green up: Blender, glTF, Unity), roughness and height.
    SIZE=2048 the maps' side; NORMAL=2 how deep the normal map reads (0.5-8).
    Output: <name>_albedo.png, _normal.png, _roughness.png, _height.png and _preview.png (a
    sphere and a cube with the material, rendered)."""
    import numpy as np
    from PIL import Image

    from prod_assets import make_seamless

    out = pathlib.Path(out)
    size = int(env_num("SIZE", 2048, 256, 8192, int))
    strength = env_num("NORMAL", 2.0, 0.5, 8.0)
    src = pathlib.Path(src)
    files = (
        [src]
        if src.is_file()
        else sorted(
            p
            for p in src.iterdir()
            if p.suffix.lower() in IMAGE and not p.name.startswith((".", "_"))
        )
    )
    files = [
        f
        for f in files
        if not f.stem.endswith(
            ("_albedo", "_normal", "_roughness", "_height", "_preview")
        )
    ]
    if not files:
        fail("texture: push a photo of a surface, taken square on, in even light")
    t0 = time.time()
    for f, name in named(files):
        with Image.open(f) as im:
            im = im.convert("RGB")
        side = min(im.size)
        im = im.crop(
            (
                (im.width - side) // 2,
                (im.height - side) // 2,
                (im.width + side) // 2,
                (im.height + side) // 2,
            )
        )
        tile = make_seamless(im).resize((size, size), Image.LANCZOS)
        albedo, normal, rough, height = pbr_maps(np.asarray(tile), strength)
        names = {}
        for key, arr in (
            ("albedo", albedo),
            ("normal", normal),
            ("roughness", rough),
            ("height", height),
        ):
            p = out / f"{name}_{key}.png"
            data = (np.clip(arr, 0, 1) * 255).round().astype(np.uint8)
            Image.fromarray(data).save(p)
            names[key] = str(p)
        blend({"op": "pbr", "maps": names, "out": str(out / name), "samples": 64})
        print(
            f"{f.name}: {size} px seamless PBR maps -> {name}_albedo/normal/roughness/height.png, {name}_preview.png",
            flush=True,
        )
    print(f"done in {time.time() - t0:.0f}s", flush=True)
