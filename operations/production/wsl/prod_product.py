"""prod-ai product: a product photo put into a new scene, offline on the GPU.

  prod-ai product <project-folder> <out>

Each picture in the project is a product. Its background is taken away
(BiRefNet, as prod ai rmbg; a PNG that is already cut out keeps its own
edges), the product goes on a new canvas, and the SDXL inpainting model of
prod ai edit draws the scene from PROMPT around it, seeing the product so the
light, the surface and the shadow fit. Then the original product pixels go
back on top: the product itself (its label, logo, colours and text) is never
redrawn.

Settings (prod ai product <project> KEY=VALUE):
  PROMPT='text'  the scene (Thai is put into English first), e.g.
                 'on a marble kitchen counter, morning light' (required)
  ASPECT=1:1     shape of the picture: 1:1, 4:5, 9:16, 16:9, 3:2, 2:3 ...
  SIZE=0.6       how much of the picture the product fills, by its longer
                 side against the picture's (0.2 - 0.9)
  POS=bottom     where it stands: bottom (on a surface), center, left, right
  SHADOW=0.5     a soft contact shadow under it (0 = none, 1 = dark)
  SCALE=1        2 makes the picture twice as big (the scene through
                 Real-ESRGAN, the product from its own photo)
  COUNT=2        versions, each from its own seed (1 - 6); SEED=n repeats one
  STEPS=30, CFG=7, NEG='text'   as in prod gen
  RMBG_MODEL=birefnet-general   as in prod ai rmbg

Output per picture: <name>_scene_<seed>.png, <name>_cutout.png (the product
alone, to check its edges), and product.jpg (every product with its
versions side by side); product.txt has the settings, prompts and seeds.
"""

import os
import pathlib
import random
import sys
import time

import numpy as np

from prod_ai import IMAGE, MODELS, env_int, inputs
from prod_edit import SHAPES, enlarge, free_llm, load_rgb, pipeline, sdxl_size
from prod_gen import NEGATIVE, THAI, env_float, translate

STYLE = "professional product photography, natural light, sharp focus, highly detailed"
EXTRA_NEG = "duplicate product, copies, floating objects, cluttered"
POSITIONS = ("bottom", "center", "left", "right")


def settings():
    prompt = " ".join(os.environ.get("PROMPT", "").split())
    if not prompt:
        sys.exit(
            "say where to put it: PROMPT='on a marble kitchen counter, morning light'"
        )
    aspect = os.environ.get("ASPECT", "1:1")
    if aspect not in SHAPES:
        sys.exit(f"ASPECT must be one of {', '.join(SHAPES)}: {aspect}")
    pos = os.environ.get("POS", "bottom")
    if pos not in POSITIONS:
        sys.exit(f"POS must be one of {', '.join(POSITIONS)}: {pos}")
    count = env_int("COUNT", 2)
    if not 1 <= count <= 6:
        sys.exit("COUNT must be 1-6")
    steps = env_int("STEPS", 30)
    if not 10 <= steps <= 60:
        sys.exit("STEPS must be 10-60")
    return {
        "prompt": prompt,
        "aspect": aspect,
        "pos": pos,
        "size": env_float("SIZE", 0.6, 0.2, 0.9),
        "shadow": env_float("SHADOW", 0.5, 0, 1),
        "scale": env_int("SCALE", 1, {1, 2}),
        "count": count,
        "steps": steps,
        "cfg": env_float("CFG", 7.0, 1, 15),
        "seed": env_int("SEED", random.randrange(2**31)),
    }


def cutouts(files):
    """{file: RGBA picture of the product alone}. A picture with real
    transparency keeps its own; the others go through rembg."""
    from PIL import Image, ImageOps

    out, todo = {}, []
    for f in files:
        with Image.open(f) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P") and "A" in im.convert("RGBA").getbands():
                rgba = im.convert("RGBA")
                if np.array(rgba)[..., 3].min() < 250:
                    out[f] = rgba
                    continue
        todo.append(f)
    if todo:
        os.environ.setdefault("U2NET_HOME", str(MODELS / "rembg"))
        from rembg import new_session, remove

        name = os.environ.get("RMBG_MODEL", "birefnet-general")
        session = new_session(
            name, providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
        )
        for f in todo:
            out[f] = remove(load_rgb(f), session=session)
        del session
    for f, cut in list(out.items()):
        # BiRefNet gives 254 inside the product: made solid, so none of the
        # new scene shows through it.
        alpha = cut.getchannel("A").point(lambda v: 255 if v >= 250 else v)
        cut.putalpha(alpha)
        box = alpha.point(lambda v: 255 if v > 8 else 0).getbbox()
        out[f] = cut.crop(box) if box else None
    return out


def place(cut, size, s):
    """(x, y, w, h) of the product on a canvas of `size`."""
    cw, ch = size
    k = min(s["size"] * cw / cut.width, s["size"] * ch / cut.height)
    w, h = max(1, round(cut.width * k)), max(1, round(cut.height * k))
    x, y = (cw - w) // 2, (ch - h) // 2
    if s["pos"] == "bottom":
        y = round(ch * 0.92) - h
    elif s["pos"] == "left":
        x, y = round(cw * 0.08), round(ch * 0.92) - h
    elif s["pos"] == "right":
        x, y = cw - round(cw * 0.08) - w, round(ch * 0.92) - h
    return max(0, x), max(0, y), w, h


def layer(cut, size, spot):
    """The product scaled into place on a transparent canvas."""
    from PIL import Image

    x, y, w, h = spot
    full = Image.new("RGBA", size, (0, 0, 0, 0))
    full.paste(cut.resize((w, h), Image.LANCZOS), (x, y))
    return full


def contact_shadow(alpha, spot, strength):
    """A soft dark patch where the product meets the ground: its outline
    squashed flat at its foot and blurred. 0-1 float array."""
    from PIL import Image, ImageFilter

    if strength <= 0:
        return None
    x, y, w, h = spot
    foot = alpha.crop((x, y, x + w, y + h)).resize((w, max(2, h // 8)))
    ground = Image.new("L", alpha.size, 0)
    ground.paste(foot, (x, y + h - foot.height + max(1, h // 60)))
    ground = ground.filter(ImageFilter.GaussianBlur(max(2, w / 25)))
    return np.asarray(ground, np.float32) / 255 * strength


def scene(cut, s, seeds, prompt, neg):
    """[(seed, picture)] of the product in the scene."""
    import torch
    from PIL import Image, ImageFilter

    gw, gh = sdxl_size(SHAPES[s["aspect"]], 1)
    spot = place(cut, (gw, gh), s)
    prod = layer(cut, (gw, gh), spot)
    alpha = prod.getchannel("A")
    # The model sees the product on mid grey and draws everything else; the
    # mask reaches 2 px into the product, so its edge meets the new scene.
    start = Image.new("RGB", (gw, gh), (128, 128, 128))
    start.paste(prod, (0, 0), prod)
    keep = alpha.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.MinFilter(5))
    mask = keep.point(lambda v: 255 - v).filter(ImageFilter.GaussianBlur(2))
    pipe = pipeline()
    out = []
    for seed in seeds:
        t0 = time.time()
        img = pipe(
            prompt=prompt,
            negative_prompt=neg,
            image=start,
            mask_image=mask,
            width=gw,
            height=gh,
            strength=0.99,  # this model wants 0.99 at most for a clean result
            num_inference_steps=s["steps"],
            guidance_scale=s["cfg"],
            generator=torch.Generator("cpu").manual_seed(seed),
        ).images[0]
        size, big_spot = (gw, gh), spot
        if s["scale"] == 2:
            size = (gw * 2, gh * 2)
            img = enlarge(img, size)
            big_spot = tuple(v * 2 for v in spot)
        top = layer(cut, size, big_spot)
        a = top.getchannel("A")
        base = np.asarray(img, np.float32)
        shade = contact_shadow(a, big_spot, s["shadow"])
        if shade is not None:
            base *= 1 - shade[..., None] * 0.6
        fg = np.asarray(top.convert("RGB"), np.float32)
        k = np.asarray(a, np.float32)[..., None] / 255
        done = base * (1 - k) + fg * k
        out.append((seed, Image.fromarray(done.round().clip(0, 255).astype(np.uint8))))
        print(f"  seed {seed} in {time.time() - t0:.0f}s", flush=True)
    return out


def sheet(rows, dest, height=360):
    """Each product (its cut-out on white) and its versions in a row."""
    from PIL import Image

    tiles = []
    for cut, pictures in rows:
        white = Image.new("RGB", cut.size, (255, 255, 255))
        white.paste(cut, (0, 0), cut)
        row = [white] + pictures
        row = [
            p.resize((max(1, round(p.width * height / p.height)), height)) for p in row
        ]
        tiles.append(row)
    w = max(sum(p.width for p in row) + 8 * (len(row) - 1) for row in tiles)
    img = Image.new("RGB", (w, len(tiles) * (height + 8) - 8), (24, 24, 24))
    for r, row in enumerate(tiles):
        x = 0
        for p in row:
            img.paste(p, (x, r * (height + 8)))
            x += p.width + 8
    img.save(dest, quality=88)


def product(src, out):
    out = pathlib.Path(out)
    s = settings()
    files = [f for f in inputs(src, IMAGE) if not f.stem.endswith("_mask")]
    if not files:
        sys.exit("no pictures of a product in the project")
    prompt = s["prompt"]
    if THAI.search(prompt):
        prompt = translate([prompt])[0]
        free_llm()
    full = f"{prompt}, {STYLE}"
    neg = f"{NEGATIVE}, {EXTRA_NEG}" + (
        f", {os.environ['NEG']}" if os.environ.get("NEG") else ""
    )
    t_all = time.time()
    cuts = cutouts(files)
    log = [
        (
            f"settings: PROMPT={s['prompt']} ASPECT={s['aspect']} SIZE={s['size']} "
            f"POS={s['pos']} SHADOW={s['shadow']} SCALE={s['scale']} COUNT={s['count']} "
            f"STEPS={s['steps']} CFG={s['cfg']} SEED={s['seed']}"
        ),
        f"prompt: {full}",
        "",
    ]
    rows, made = [], 0
    for f in files:
        cut = cuts.get(f)
        if cut is None:
            print(f"{f.name}: nothing left after taking the background away; skipped")
            log.append(f"{f.name}: no product found, skipped")
            continue
        cut.save(out / f"{f.stem}_cutout.png")
        print(f"{f.name}: product {cut.width}x{cut.height}", flush=True)
        seeds = [s["seed"] + made + i for i in range(s["count"])]
        pictures = []
        for seed, img in scene(cut, s, seeds, full, neg):
            name = f"{f.stem}_scene_{seed}.png"
            img.save(out / name)
            log.append(f"{f.name} -> {name} ({img.width}x{img.height})")
            pictures.append(img)
            made += 1
        rows.append((cut, pictures))
    if rows:
        sheet(rows, out / "product.jpg")
    (out / "product.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(
        f"done: {made} picture(s) in {time.time() - t_all:.0f}s; product.jpg to compare"
    )
    if not made:
        sys.exit(1)
