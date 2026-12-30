"""prod-ai sculpt: fine detail modelled into a 3D model: strokes of a sculptor's brushes and the grain of a surface.

  prod-ai sculpt <model|folder> <out>

Takes .glb, .fbx, .obj, .stl ... (with none in the project, its latest prod model3d run). The first run, without a sculpt.yaml,
makes <name>_guide.jpg only: the model from the front, back, left and right with a grid from 0 to 1. The places of the strokes
are read off it. Then sculpt.yaml:

  surface: {kind: skin, amount: 0.5, size: 1}      # the whole surface; or a list of them, each with where:
  strokes:                                         # one after the other
    - {do: crease, along: [[0.42, 0.30], [0.50, 0.29], [0.58, 0.30]], size: 0.03, amount: 0.6}
    - {do: inflate, at: [0.35, 0.55], size: 0.12, amount: 0.5, mirror: true}
    - {do: dent, view: back, at: [0.5, 0.4], size: 0.1}

surface  kind: skin scales bark stone cloth wrinkles clay fur; amount 0 to 1 (0.5); size 0.2 to 5 (1: as fine as usual for it)
         where: {view, at, size} only there, soft at its edge (size: how far it goes)
strokes  do: inflate (out), dent (in), ridge (a raised line), crease (a sharp fold), smooth, flatten, pull (out to a tip, away
         from the model as seen in view)
         view: front (as usual) back left right; at: [x, y] or along: [[x, y], ...]; size: how wide, of the picture (0.05);
         amount 0 to 1 (0.5); mirror: true the same on the other side of the model

Settings: FACES=600000 (50000-3000000, of the fine model)  TEXTURE=2048 (512-4096)  SAMPLES=32

Output per model: <name>_sculpt.glb and .stl (the fine one: print it, render it), <name>_game.glb (the model as light as it was, the
detail as a normal map), <name>_sculpt.jpg (before | fine | light) and sculpted.txt.
It adds to a shape, it does not make one: start from a model that looks right from afar. prod ai retopo first when its faces are very uneven.
"""

import pathlib
import tempfile
import time

import prod_3d as p3
from prod_3d import env_num, fail

KINDS = ("skin", "scales", "bark", "stone", "cloth", "wrinkles", "clay", "fur")
BRUSHES = ("inflate", "dent", "ridge", "crease", "smooth", "flatten", "pull")
VIEWS = ("front", "back", "left", "right")


def number(x, lo, hi, where):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi:
        fail(f"{where}: {lo} to {hi}, not {x}")
    return float(x)


def spot(x, where):
    if not isinstance(x, list) or len(x) != 2:
        fail(f"{where}: [x, y], from 0 to 1 on the guide picture")
    return [number(k, 0, 1, where) for k in x]


def only(row, keys, where):
    if not isinstance(row, dict):
        fail(f"{where}: {', '.join(keys)}")
    for k in row:
        if k not in keys:
            fail(f"{where}.{k}: only {', '.join(keys)}")


def one_of(x, all_, where):
    if x not in all_:
        fail(f"{where}: one of {', '.join(all_)}, not {x}")
    return x


def read_plan(text, name="sculpt.yaml"):
    """The work as it is given to Blender, all of it checked."""
    from prod_scene import load_yaml

    row = load_yaml(text, name)
    only(row, ("surface", "strokes"), name)
    if not row.get("surface") and not row.get("strokes"):
        fail(f"{name}: surface, strokes or both")
    out = {"surface": [], "strokes": []}
    given = row.get("surface") or []
    for i, s in enumerate(given if isinstance(given, list) else [given]):
        at = f"surface[{i}]"
        only(s, ("kind", "amount", "size", "where"), at)
        one = {"kind": one_of(s.get("kind"), KINDS, f"{at}.kind"), "amount": number(s.get("amount", 0.5), 0, 1, f"{at}.amount"),
               "size": number(s.get("size", 1), 0.2, 5, f"{at}.size"), "where": None}  # fmt: skip
        if w := s.get("where"):
            only(w, ("view", "at", "size"), f"{at}.where")
            one["where"] = {"view": one_of(w.get("view", "front"), VIEWS, f"{at}.where.view"), "path": [spot(w.get("at"), f"{at}.where.at")],
                            "size": number(w.get("size", 0.15), 0.005, 1, f"{at}.where.size")}  # fmt: skip
        out["surface"].append(one)
    given = row.get("strokes") or []
    if not isinstance(given, list):
        fail("strokes: a list")
    for i, s in enumerate(given):
        at = f"strokes[{i}]"
        only(s, ("do", "view", "at", "along", "size", "amount", "mirror"), at)
        if ("at" in s) == ("along" in s):
            fail(f"{at}: at or along, one of the two")
        path = [spot(s["at"], f"{at}.at")] if "at" in s else s["along"]
        if "along" in s:
            if not isinstance(path, list) or len(path) < 2:
                fail(f"{at}.along: two or more of [x, y]")
            path = [spot(x, f"{at}.along") for x in path]
        if not isinstance(s.get("mirror", False), bool):
            fail(f"{at}.mirror: true or false")
        out["strokes"].append({"do": one_of(s.get("do"), BRUSHES, f"{at}.do"), "view": one_of(s.get("view", "front"), VIEWS, f"{at}.view"), "path": path,
                               "size": number(s.get("size", 0.05), 0.003, 0.6, f"{at}.size"), "amount": number(s.get("amount", 0.5), 0, 1, f"{at}.amount"),
                               "mirror": s.get("mirror", False)})  # fmt: skip
    return out


def guide(pictures, dest, side=700):
    """The four views beside each other, with a grid to read the places off."""
    from PIL import Image, ImageDraw, ImageFont
    from prod_layout import kanit

    font = ImageFont.truetype(str(kanit("Kanit-Bold.ttf")), 17)
    page = Image.new("RGB", (2 * side, 2 * side), "white")
    for n, (view, f) in enumerate(zip(VIEWS, pictures)):
        with Image.open(f) as im:
            im = im.convert("RGB").resize((side, side))
        d = ImageDraw.Draw(im)
        for i in range(1, 10):
            k = i * side // 10
            d.line((k, 0, k, side), fill=(200, 90, 90) if i == 5 else (190, 190, 190))
            d.line((0, k, side, k), fill=(200, 90, 90) if i == 5 else (190, 190, 190))
            d.text((k + 2, 0), f".{i}", "#333333", font)
            d.text((2, k), f".{i}", "#333333", font)
        d.rectangle((0, 0, side - 1, side - 1), outline=(60, 60, 60))
        d.text((side - 70, side - 30), view, "#aa2222", font)
        page.paste(im, (n % 2 * side, n // 2 * side))
    page.save(dest, quality=90)


def pushed(src):
    """The models: the pushed ones, or those of the latest prod model3d run."""
    src = pathlib.Path(src)
    if src.is_dir() and not any(f.suffix.lower() in p3.MODELS for f in src.iterdir()):
        home, job = pathlib.Path.home() / "art/renders", src.name.lower().replace("_", "-")  # as prod names a job  # fmt: skip
        runs = [f for n in {src.name, job} for f in (home / n / "model3d").glob("v[0-9][0-9][0-9]")]  # fmt: skip
        runs.sort(key=lambda f: (max((g.stat().st_mtime for g in f.glob("*.glb")), default=0), f.name))  # fmt: skip
        if runs and list(runs[-1].glob("*.glb")):
            print(f"using the prod model3d models in {runs[-1]}", flush=True)
            return p3.models(runs[-1])
    return p3.models(src, ("_sculpt", "_game", "_face", "_talk"))


def sculpt(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    t0 = time.time()
    folder = src if src.is_dir() else src.parent
    plan = next((folder / n for n in ("sculpt.yaml", "sculpt.yml", "sculpt.txt") if (folder / n).is_file()), None)  # fmt: skip
    work = read_plan(plan.read_text(encoding="utf-8-sig"), plan.name) if plan else None
    faces, texture = env_num("FACES", 600_000, 50_000, 3_000_000, int), env_num("TEXTURE", 2048, 512, 4096, int)  # fmt: skip
    samples = env_num("SAMPLES", 32, 4, 512, int)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for f, name in p3.named(pushed(src)):
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            r = p3.blend({"op": "sculpt_guide", "in": str(f), "out": f"{tmp}/g", "views": VIEWS, "size": 700})  # fmt: skip
            guide([f"{tmp}/g_{v}.png" for v in VIEWS], out / f"{name}_guide.jpg")
            if not work:
                continue
            r = p3.blend({"op": "sculpt_work", "in": str(f), "out": str(out / name), "faces": faces, "texture": texture, "plan": work})  # fmt: skip
            pictures = []
            for tag, path in (("a", f), ("b", out / f"{name}_sculpt.glb"), ("c", out / f"{name}_game.glb")):  # fmt: skip
                p3.blend({"op": "render", "in": str(path), "out": f"{tmp}/{tag}", "size": [800, 800], "samples": samples,
                          "views": [["v", 25, 8]], "light": "studio"})  # fmt: skip
                pictures.append(pathlib.Path(tmp, f"{tag}_v.png"))
            p3.sheet(pictures, out / f"{name}_sculpt.jpg", 800)
        rows.append(f"{f.name}: {r['before']:,} faces -> {r['after']:,}; deepest {r['deep'] * 100:.2f}% of its size; {name}_game.glb {r['light']:,} faces and a {texture} px normal map")  # fmt: skip
        if r["missed"]:
            rows.append(f"{f.name}: beside the model, nothing done: {', '.join(r['missed'])}")  # fmt: skip
        print("\n".join(rows[-2:] if r["missed"] else rows[-1:]), flush=True)
    if work:
        (out / "sculpted.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    else:
        print("no sculpt.yaml yet: read the places off the _guide.jpg (prod howto sculpt)", flush=True)  # fmt: skip
    print(f"done in {time.time() - t0:.0f}s", flush=True)
