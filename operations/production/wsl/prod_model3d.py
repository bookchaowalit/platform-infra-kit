"""prod-ai model3d: a 3D model from one picture of an object (TripoSR, MIT
licence, on the GPU; its own venv ~/.local/share/prod/triposr-venv).

  prod-ai model3d <picture|folder> <out>

More pictures of the same object, named after it, colour its other sides:
<name>.png (the front, which also gives the shape) and any of <name>_back.png,
<name>_left.png, <name>_right.png (left and right as you look at the front),
<name>_top.png. The shape still comes from the front picture alone.

Settings, one for each thing the surface is made of:
  shape    SMOOTH=0.5     0-1: takes the grid's ripples out, keeps size and edges
                          (hunyuan 0: its shapes have none)
           FACES=60000    at most this many faces (2000-300000; hunyuan 100000)
           DETAIL=256     TripoSR's grid (128-320): more is finer and heavier
           TILT=auto      triposr: degrees to tip the model back (it leans forward
                          when the picture was taken from above); auto finds it
                          for round and boxy things, 0 leaves the model as it is
           DISPLACE=0     0-1: the picture's fine shading pressed into the shape
                          itself (also in the .stl)
  colour   TEXTURE=2048   size of the colour picture (512-4096); 0 keeps colours on
                          the corners, no maps and no parts: quicker
           DELIGHT=0      0-1: takes the light of the picture out of the colours
  normals  RELIEF=0       0-1: fine relief drawn from the picture's shading
  material ROUGH=0.8      0 mirror - 1 matt;  METAL=0  0-1;  COAT=0  0-1, varnish
           <name>_material.txt, a line for each material found by its colour:
             #c0a060: metal 1, rough 0.25
             #2a5a50: rough 0.4, coat 0.6, within 15
           (within: how far from the colour still counts, 20)
  picture  FILL=0.85      how much of the frame the object fills before TripoSR
                          sees it (0.5-0.95)
           CUTOUT=1       remove the background first (BiRefNet, as prod ai rmbg);
                          0 when the pictures are already cut-out PNGs
  engine   ENGINE=triposr or hunyuan: a cleaner shape from Hunyuan3D-2mini (its own
                          venv ~/.local/share/prod/hunyuan3d). Its licence does not
                          allow use in the EU, the UK or South Korea.
           SEED=12345     hunyuan: another number draws another shape
  preview  TURN=120       frames of the turntable (30 fps, 0: none); SIZE=768 px
           LIGHT=real     real light and shadows (Cycles on the GPU); studio: the
                          quick flat look

Output per picture: <name>.glb (Blender, three.js, web viewers), <name>.usdz
(Quick Look on a Mac or iPhone), <name>.stl (3D printing, longest side 100
mm), <name>_turntable.mp4, <name>_preview.jpg (the cut-out the model saw,
front, three-quarter, side and back), model3d.txt, and <name>_parts/: shape.obj,
color.png, normal.png, roughness.png, metallic.png, ao.png (coat.png), the
cut-out picture.png and parts.json (which file is which, and the settings).

To change one part: edit its file, push the folder <name>_parts back into the
project and run prod model3d again. A name with a parts folder in the project is
put together from those files, without the AI (seconds); take the folder out of the
project to start again from the picture.

TripoSR guesses the back from the front: best for one object, whole in the
picture, seen a little from above, on a plain background. People, thin parts
and see-through objects come out rough. A starting point to clean up in
Blender, not a finished model.
"""

import fnmatch
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

import prod_model3d_surface as surface
from prod_ai import IMAGE, MODELS, inputs
from prod_gen import env_float

HOME = pathlib.Path.home()
TSR_DIR = HOME / ".local/share/prod/triposr"
TSR_PY = HOME / ".local/share/prod/triposr-venv/bin/python"
HY_DIR = HOME / ".local/share/prod/hunyuan3d"
HY_PY = HY_DIR / ".venv/bin/python"
HERE = pathlib.Path(__file__).resolve().parent
BLENDER = HOME / ".local/bin/blender"
LICENCE = (
    "Made with TripoSR (Stability AI and Tripo AI, MIT licence). The back of the "
    "object is the model's guess."
)
HY_LICENCE = (
    "Shape by Hunyuan3D-2mini: Tencent Hunyuan 3D 2.0 is licensed under the Tencent "
    "Hunyuan 3D 2.0 Community License Agreement, Copyright © 2025 Tencent. All Rights "
    "Reserved. The trademark rights of \u201cTencent Hunyuan\u201d are owned by Tencent or its "
    "affiliate. The licence does not cover use in the EU, the UK or South Korea. "
    "Colours from the pictures; a side no picture shows takes TripoSR's guess (MIT)."
)

NO_ENGINE = (
    "A parts.json here does not say which model made its shape: find out before the work "
    "is sold (a Hunyuan3D shape may not be used in the EU, the UK or South Korea)."
)


def env_int(name, default, low, high):
    return int(env_float(name, default, low, high))


def gather(src, files):
    """The models to make: [{"name", "file", "views": {side: file}, "materials": file or
    None}]. A picture named <other picture>_back (_left, _right, _top) is a view of that
    one, not a model of its own."""
    folder = src if src.is_dir() else src.parent
    beside = {}
    for p in sorted(folder.iterdir()):
        if (
            p.is_file()
            and p.suffix.lower() in IMAGE
            and not p.name.startswith((".", "_"))
        ):
            beside.setdefault(p.stem.lower(), p)

    def view_of(stem):
        base, _, side = stem.lower().rpartition("_")
        return (base, side) if side in surface.VIEWS and base in beside else None

    items, names = [], set()
    for f in files:
        if view_of(f.stem):
            continue
        name = f.stem
        while name in names:
            name += "-2"
        names.add(name)
        views = {}
        for side in surface.VIEWS:
            p = beside.get(f"{f.stem.lower()}_{side}")
            if p:
                views[side] = p
        note = folder / f"{f.stem}_material.txt"
        items.append(
            {
                "name": name,
                "file": f,
                "views": views,
                "materials": note if note.is_file() else None,
            }
        )
    return items


def parts_folders(src):
    """{name: folder} of the parts folders pushed into the project (or the one given)."""
    if not src.is_dir():
        src = src.parent
    if (src / "parts.json").is_file():
        return {src.name.removesuffix("_parts") or "model": src}
    only = os.environ.get("ONLY")
    return {
        d.name.removesuffix("_parts"): d
        for d in sorted(src.glob("*_parts"))
        if (d / "parts.json").is_file()
        and (
            not only
            or fnmatch.fnmatch(d.name, only)
            or any(
                fnmatch.fnmatch(d.name.removesuffix("_parts") + e, only) for e in IMAGE
            )
        )
    }


def cut_out(files, tmp):
    """RGBA cut-outs, BiRefNet on the GPU (or the picture as it is)."""
    if os.environ.get("CUTOUT", "1") == "0":
        return {f: f for f in files}
    os.environ.setdefault("U2NET_HOME", str(MODELS / "rembg"))
    import torch
    from PIL import Image
    from rembg import new_session, remove

    t0 = time.time()
    session = new_session(
        "birefnet-general", providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
    )
    print(f"MODEL rembg birefnet-general loaded in {time.time() - t0:.0f}s", flush=True)
    out = {}
    for f in files:
        cut = remove(Image.open(f).convert("RGB"), session=session)
        if cut.getchannel("A").getbbox() is None:
            sys.exit(f"{f.name}: no object found in the picture")
        out[f] = pathlib.Path(tmp, f"{f.stem}_cutout.png")
        cut.save(out[f])
    del session
    torch.cuda.empty_cache()  # room for TripoSR
    return out


def preview(stem, cutout, size):
    """The cut-out (when there is one) next to the four views, on one strip."""
    from PIL import Image

    strip = []
    if cutout and pathlib.Path(cutout).is_file():
        cut = Image.open(cutout).convert("RGBA")
        cut.thumbnail((size, size))
        first = Image.new("RGB", (size, size), (41, 41, 43))
        first.paste(cut, ((size - cut.width) // 2, (size - cut.height) // 2), cut)
        strip.append(first)
    strip += [Image.open(f"{stem}_view{i}.png").convert("RGB") for i in range(4)]
    sheet = Image.new("RGB", (size * len(strip), size))
    for i, im in enumerate(strip):
        sheet.paste(im.resize((size, size)), (i * size, 0))
    sheet.save(f"{stem}_preview.jpg", quality=90)
    for i in range(4):
        os.remove(f"{stem}_view{i}.png")


def triposr(tmp, cuts, items, detail, fill):
    """TripoSR's raw meshes (in its own venv) of the cut-outs, in tmp."""
    req = pathlib.Path(tmp, "request.json")
    req.write_text(
        json.dumps(
            {
                "out": tmp,
                "model": str(MODELS / "triposr"),
                "dino": str(MODELS / "dino-vitb16"),
                "resolution": detail,
                "ratio": fill,
                "items": [
                    {"name": i["name"], "cutout": str(cuts[i["file"]])} for i in items
                ],
            }
        ),
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    env.update(
        PYTHONPATH=str(TSR_DIR),
        HF_HUB_OFFLINE="1",
    )
    subprocess.run(
        [str(TSR_PY), str(HERE / "prod_model3d_run.py"), str(req)],
        check=True,
        env=env,
        cwd=TSR_DIR,
    )
    done = {
        d["name"]: d for d in json.loads(pathlib.Path(tmp, "result.json").read_text())
    }
    return done


def shapes(tmp, cuts, items, faces, seed):
    """Hunyuan3D-2mini's raw meshes, in tmp."""
    hy = pathlib.Path(tmp, "hunyuan")
    hy.mkdir()
    req = pathlib.Path(tmp, "hunyuan.json")
    req.write_text(
        json.dumps(
            {
                "out": str(hy),
                "faces": faces,
                "seed": seed,
                "items": [
                    {"name": i["name"], "cutout": str(cuts[i["file"]])} for i in items
                ],
            }
        ),
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    env.update(
        PYTHONPATH=str(HY_DIR / "src"),
        HY3DGEN_MODELS=str(MODELS / "hunyuan3d"),
        HF_HUB_OFFLINE="1",
    )
    subprocess.run(
        [str(HY_PY), str(HERE / "prod_model3d_hy.py"), str(req)],
        check=True,
        env=env,
        cwd=hy,
    )
    done = {d["name"]: d for d in json.loads((hy / "result.json").read_text())}
    for d in done.values():
        d["file"] = f"hunyuan/{d['file']}"
    return done


def surfaces(tmp, out, cuts, items, done, engine, settings):
    """Shape, colours and maps of the raw meshes: <name>_parts/ and <name>.glb in out."""
    req = pathlib.Path(tmp, "surface.json")
    result = pathlib.Path(tmp, "surface_result.json")
    rows = []
    for i in items:
        rows.append(
            {
                "name": i["name"],
                "raw": str(pathlib.Path(tmp, done[i["name"]]["file"])),
                # TripoSR's mesh: the colours Hunyuan3D does not guess
                "guess": str(pathlib.Path(tmp, f"{i['name']}_raw.npz")),
                "cutout": str(cuts[i["file"]]),
                "views": {side: str(cuts[f]) for side, f in i["views"].items()},
                "materials": i["regions"],
                "parts": str(out / f"{i['name']}_parts"),
                "glb": str(out / f"{i['name']}.glb"),
            }
        )
    req.write_text(
        json.dumps(
            {
                "engine": engine,
                "settings": settings,
                "tmp": str(tmp),
                "result": str(result),
                "blender": str(BLENDER),
                "script": str(HERE / "prod_model3d_blend.py"),
                "items": rows,
            }
        ),
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    subprocess.run(
        [str(TSR_PY), str(HERE / "prod_model3d_surface.py"), str(req)],
        check=True,
        env=env,
    )
    return json.loads(result.read_text(encoding="utf-8"))


def show(glb, stem, cutout, turn, size):
    """The preview, the turntable, .usdz and .stl of a .glb (Blender)."""
    r = subprocess.run(
        [
            str(BLENDER),
            "-b",
            "--factory-startup",
            "-P",
            str(HERE / "prod_model3d_blend.py"),
            "--",
            str(glb),
            stem,
            str(turn),
            str(size),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if r.returncode or not os.path.exists(f"{stem}.usdz"):
        print(r.stdout[-3000:], r.stderr[-2000:], sep="\n")
        sys.exit(f"{glb.stem}: Blender could not make the preview and files")
    preview(stem, cutout, size)
    frames = pathlib.Path(f"{stem}_frames")
    if turn:
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-framerate", "30", "-i", str(frames / "%04d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                "-movflags", "+faststart", f"{stem}_turntable.mp4",
            ],
            check=True,
        )  # fmt: skip
    shutil.rmtree(frames, ignore_errors=True)


def report(d, regions):
    """Lines for model3d.txt: how much is real, and how close it came."""
    cams = d["cameras"]
    front = cams["front"]
    lines = [
        f"  surface coloured from real pixels: {d['real']:.0%}"
        + (
            " (" + ", ".join(f"{k} {v:.0%}" for k, v in d["by_view"].items()) + ")"
            if len(d.get("by_view", {})) > 1
            else ""
        )
        + "; the rest is the model's guess",
        f"  seen from the picture's side: outline overlap {front['match']:.0%}"
        + (
            f", colour off by {d['colour_difference'] / 2.55:.0f}% on average"
            if d.get("colour_difference") is not None
            else ""
        )
        + (
            f", fine detail agrees {max(d['detail'], 0):.0%}"
            if d.get("detail") is not None
            else ""
        ),
    ]
    if d.get("tilt"):
        lines.append(f"  stood up straight: tipped back {d['tilt']:.0f} degrees (TILT)")
    for side, cam in cams.items():
        if side != "front":
            used = side in d.get("by_view", cams)
            lines.append(
                f"  {side} picture: outline overlap {cam['match']:.0%}"
                + ("" if used else ", too far from this shape: not used")
            )
    for r, share in zip(regions, d.get("regions", []), strict=False):
        code = "#" + "".join(f"{c:02x}" for c in r["color"])
        lines.append(f"  material {code}: {share:.0%} of the surface")
    if front["match"] < 0.8:
        lines.append(
            "  the shape does not fit the picture well: look at the preview before using it"
        )
    return lines


def model3d(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    ready = parts_folders(src)
    only = os.environ.get("ONLY")
    # pictures are asked for (and missed) only when no parts folder answers: ONLY=jar_parts
    # is whole without them, whatever else lies in the project
    pictures = not (src / "parts.json").is_file() and (
        src.is_file()
        or not ready
        or any(
            p.suffix.lower() in IMAGE
            and not p.name.startswith((".", "_"))
            and (not only or fnmatch.fnmatch(p.name, only))
            for p in src.iterdir()
            if p.is_file()
        )
    )
    items = gather(src, inputs(src, IMAGE)) if pictures else []
    if src.is_file():
        ready = {k: v for k, v in ready.items() if k == src.stem}
    # a name with a parts folder is put together from its files, not made again
    items = [i for i in items if i["name"] not in ready]
    if len(items) + len(ready) > 20:
        sys.exit(f"{len(items) + len(ready)} models: at most 20 per job")
    if not items and not ready:
        sys.exit("only side views here: the front picture <name>.png is missing")
    engine = os.environ.get("ENGINE", "triposr").strip().lower() or "triposr"
    if engine not in ("triposr", "hunyuan"):
        sys.exit("ENGINE: triposr or hunyuan")
    settings = {
        "smooth": env_float("SMOOTH", 0.0 if engine == "hunyuan" else 0.5, 0, 1),
        "faces": env_int(
            "FACES", 100000 if engine == "hunyuan" else 60000, 2000, 300000
        ),
        "tilt": "auto",
        "displace": env_float("DISPLACE", 0.0, 0, 1),
        "texture": env_int("TEXTURE", 2048, 0, 4096),
        "delight": env_float("DELIGHT", 0.0, 0, 1),
        "relief": env_float("RELIEF", 0.0, 0, 1),
        "rough": env_float("ROUGH", 0.8, 0, 1),
        "metal": env_float("METAL", 0.0, 0, 1),
        "coat": env_float("COAT", 0.0, 0, 1),
    }
    if os.environ.get("TILT", "auto").strip().lower() not in ("", "auto"):
        settings["tilt"] = env_float("TILT", 0.0, -60, 60)
    if settings["texture"] and settings["texture"] < 512:
        sys.exit("TEXTURE must be 0 or 512-4096")
    detail = env_int("DETAIL", 256, 128, 320)
    fill = env_float("FILL", 0.85, 0.5, 0.95)
    turn = env_int("TURN", 120, 0, 600)
    size = env_int("SIZE", 768, 256, 2048)
    light = os.environ.get("LIGHT", "real").strip().lower() or "real"
    if light not in ("real", "studio"):
        sys.exit("LIGHT: real or studio")
    os.environ["PROD_MODEL3D_LIGHT"] = light  # read by prod_model3d_blend.py
    seed = env_int("SEED", 12345, 0, 2**31 - 1)
    for i in items:  # a mistake here is told before the GPU starts
        i["regions"] = []
        if i["materials"]:
            try:
                i["regions"] = surface.parse_materials(
                    i["materials"].read_text(encoding="utf-8-sig")
                )
            except ValueError as e:
                sys.exit(f"{i['materials'].name}, {e}")
            if not settings["texture"]:
                sys.exit(f"{i['materials'].name} needs maps: leave TEXTURE=0 out")
    if items:
        if engine == "hunyuan" and (
            not HY_PY.exists() or not (MODELS / "hunyuan3d").is_dir()
        ):
            sys.exit("Hunyuan3D is not installed: run ai-setup")
        # its venv also lays the colours on Hunyuan3D's shapes
        if not TSR_PY.exists() or not (MODELS / "triposr/model.ckpt").exists():
            sys.exit("TripoSR is not installed: run ai-setup")

    log = []

    def finish(name, lines, cutout):
        t0 = time.time()
        show(out / f"{name}.glb", str(out / name), cutout, turn, size)
        log.extend(lines)
        log.append(
            f"  {name}.glb  {name}.usdz  {name}.stl  {name}_preview.jpg"
            + (f"  {name}_turntable.mp4" if turn else "")
            + (f"  {name}_parts/" if (out / f"{name}_parts").is_dir() else "")
        )
        print(f"{name}: done (preview {time.time() - t0:.0f}s)", flush=True)

    engines = set()
    for name, folder in ready.items():
        parts = out / f"{name}_parts"
        try:
            # only the files it names, each checked to lie in it, are taken along
            _, given = surface.parts_files(folder)
            parts.mkdir(parents=True, exist_ok=True)
            for f in (folder / "parts.json", *given.values()):
                shutil.copyfile(f, parts / f.name)
            d = surface.build(parts, out / f"{name}.glb")
            note, files = surface.parts_files(parts)
        except (ValueError, KeyError, OSError) as e:
            sys.exit(f"{name}_parts: {e}")
        engines.add(str(note.get("engine") or "").strip().lower())
        print(f"{name}: put together from its parts, no AI", flush=True)
        finish(
            name,
            [
                f"{name}: put together from {folder.name}/ as pushed, without the AI",
                f"  {d['faces']:,} faces; maps: {', '.join(d['maps']) or 'none'}",
            ],
            files.get("picture"),
        )
    if items:
        engines.add(engine)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            cuts = cut_out(
                [f for i in items for f in (i["file"], *i["views"].values())], tmp
            )
            if engine == "hunyuan":
                triposr(tmp, cuts, items, 192, fill)  # its colours for the unseen sides
                # finer than asked for when it is smoothed first, then made lighter
                finer = min(400000, 3 * settings["faces"])
                faces = finer if settings["smooth"] else settings["faces"]
                done = shapes(tmp, cuts, items, faces, seed)
            else:
                done = triposr(tmp, cuts, items, detail, fill)
            made = surfaces(tmp, out, cuts, items, done, engine, settings)
            for i in items:
                name, d = i["name"], made[i["name"]]
                finish(
                    name,
                    [
                        f"{name}: from {i['file'].name}"
                        + "".join(f" + {f.name}" for f in i["views"].values()),
                        (
                            f"  {d['faces']:,} faces, {d['vertices']:,} corners; model"
                            f" {done[name]['took']:.0f}s, surface {d['took']:.0f}s"
                        ),
                        *report(d, i["regions"]),
                    ],
                    cuts[i["file"]],
                )
    used = ", ".join(
        f"{k.upper()}={v if k == 'tilt' else format(v, 'g')}"
        for k, v in settings.items()
    )
    head = f"prod model3d: {len(items) + len(ready)} model(s)"
    if items:
        head += f", {'Hunyuan3D-2mini, seed ' + str(seed) if engine == 'hunyuan' else f'TripoSR, grid {detail}'}"
        head += f"\n{used}"
    log = [head, "", *log, ""]
    log += [
        "Open the .usdz with Quick Look (space bar in Finder) or the .glb in Blender.",
        "The shape comes from the front picture alone: its back is a guess, and so are the",
        "colours of every side no picture shows. Check the turntable before you use or print it.",
        "To change one part (a colour, how shiny, the shape): edit its file in <name>_parts/,",
        "push that folder into the project and run prod model3d again; no AI runs.",
    ]
    if engines & {"hunyuan"}:
        log.append(HY_LICENCE)
    if engines & {"triposr"}:
        log.append(LICENCE)
    if engines - {"hunyuan", "triposr"}:
        log.append(NO_ENGINE)
    (out / "model3d.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
