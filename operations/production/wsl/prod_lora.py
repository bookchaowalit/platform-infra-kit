"""prod-ai lora: teach the picture model a product, a person or a look (in the cloud).

Push 6-30 pictures of one thing (a product from several sides, a person's face, or
pictures in one style) and give it a NAME. The training runs on fal.ai (FLUX.1 dev
LoRA trainer, prod_cloud.py) and the result is kept on WSL in ~/art/loras/<NAME>/;
a copy also goes with the job to R2. Then:
  prod gen <project> 'the bottle on a beach at sunset' LORA=<NAME>
draws with it (FLUX.1 dev on fal.ai, $0.035 a megapixel: about $0.04 a picture).
A .txt file next to a picture (photo1.jpg + photo1.txt) is used as that picture's
caption; without captions the trainer writes its own.

Settings (training):
  NAME=mybottle   letters, digits and - ; the LoRA's name (required)
  STYLE=1         the pictures share a look to learn, not one thing
  WORD=MYBOTTLE   the word that calls it up in prompts (default: NAME in capitals)
  STEPS=1000      longer learns more detail (300-4000; $2 per 1000 steps)
LOCAL=1 trains on the home GPU instead, free (SDXL; prod_loratrain.py); prod gen
then draws with it at home too.
Settings (prod gen ... LORA=<NAME>):
  STRENGTH=1      how strongly the LoRA shows (0.3-1.5)
  COUNT, ASPECT, SEED, STEPS (default 28), CFG (default 3.5) as for prod gen
"""

import datetime as dt
import json
import os
import pathlib
import random
import re
import shutil
import sys
import tempfile
import time
import zipfile

from prod_ai import IMAGE, env_int, inputs
from prod_cloud import Cloud, file_url, ready

LIBRARY = pathlib.Path("~/art/loras").expanduser()
TRAINER = "fal-ai/flux-lora-fast-training"
DRAWER = "fal-ai/flux-lora"


def _name():
    name = os.environ.get("NAME", "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", name):
        sys.exit("give the LoRA a NAME: 2-40 letters, digits or - (NAME=mybottle)")
    return name


def lora(src, out):
    if os.environ.get("LOCAL") == "1":  # free, on the home GPU (SDXL)
        from prod_loratrain import train

        return train(src, out)
    out = pathlib.Path(out)
    name = _name()
    style = os.environ.get("STYLE", "0") == "1"
    word = os.environ.get("WORD", "").strip() or name.upper().replace("-", "")
    steps = env_int("STEPS", 1000)
    if not 300 <= steps <= 4000:
        sys.exit("STEPS must be 300-4000")
    pics = inputs(src, IMAGE)
    if len(pics) < 4:
        sys.exit(f"{len(pics)} picture(s): push at least 4 (10-20 is better)")
    if len(pics) > 60:
        sys.exit(f"{len(pics)} pictures: at most 60")
    dest = LIBRARY / name
    if dest.exists() and os.environ.get("REPLACE") != "1":
        sys.exit(f"a LoRA named {name} exists; pick another NAME or add REPLACE=1")
    cost = 2.0 * steps / 1000
    with Cloud() as cloud, tempfile.TemporaryDirectory() as tmp:
        bundle = pathlib.Path(tmp) / f"{name}.zip"
        captions = 0
        with zipfile.ZipFile(bundle, "w") as z:
            for p in pics:
                z.write(p, p.name)
                cap = p.with_suffix(".txt")
                if cap.is_file():
                    z.write(cap, cap.name)
                    captions += 1
        what = f"training {name} on {len(pics)} pictures ({captions} captions), {steps} steps"
        cloud.approve(TRAINER, cost, what)
        args = {
            "images_data_url": cloud.upload(bundle),
            "trigger_word": word,
            "steps": steps,
            "is_style": style,
            "create_masks": not style,
        }
        t0 = time.time()
        res = cloud.run(TRAINER, args, cost, what)
        dest.mkdir(parents=True, exist_ok=True)
        weights = cloud.fetch(
            file_url(res, "diffusers_lora_file"), dest / "lora.safetensors"
        )
        try:
            cloud.fetch(file_url(res, "config_file"), dest / "config.json")
        except SystemExit:
            pass
        info = {
            "name": name,
            "word": word,
            "style": style,
            "steps": steps,
            "base": "FLUX.1 dev",
            "pictures": [p.name for p in pics],
            "trained": dt.datetime.now().isoformat(timespec="seconds"),
            "cost_usd": round(cost, 2),
        }
        (dest / "info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False))
        shutil.copy2(weights, out / f"{name}.safetensors")
        (out / "lora.txt").write_text(
            f"LoRA {name}: {len(pics)} pictures, {steps} steps, word {word}, about ${cost:.2f}\n"
            f"kept in {dest}\n"
            f"use: prod gen <project> '{word} ...' LORA={name}\n",
            encoding="utf-8",
        )
    size = weights.stat().st_size / 1e6
    print(
        f"LoRA {name} ready in {time.time() - t0:.0f}s ({size:.0f} MB) -> {dest}\n"
        f"  use it: prod gen <project> 'a {word} on a beach' LORA={name}",
        flush=True,
    )


def entry():
    """(name, folder, info) of the LoRA named by LORA=, or stop with the names there are."""
    name = os.environ["LORA"].strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", name):
        sys.exit(f"LORA: a name from ~/art/loras (letters, digits, -): {name}")
    dest = LIBRARY / name
    if not (dest / "lora.safetensors").is_file():
        have = sorted(p.name for p in LIBRARY.iterdir()) if LIBRARY.is_dir() else []
        sys.exit(f"no LoRA named {name}; made so far: {', '.join(have) or 'none'}")
    return name, dest, json.loads((dest / "info.json").read_text())


def local(info):
    """A LoRA trained at home on SDXL (prod_loratrain.py) draws at home."""
    return info.get("base", "").startswith("SDXL")


def attach(pipe, english, key="STRENGTH"):
    """Load the home-trained LoRA named by LORA= (if any) into an SDXL pipeline
    (prod gen, prod sketch). Returns (label for the logs, the prompts with its
    word in front where they lack it). key: the setting that holds its strength."""
    if not os.environ.get("LORA", "").strip():
        return "", english
    from prod_gen import env_float

    name, dest, info = entry()
    if not local(info):
        sys.exit(f"LoRA {name} was trained on fal.ai (FLUX): use it with prod gen")
    strength = env_float(key, 1.0, 0.3, 1.5)
    pipe.load_lora_weights(str(dest), weight_name="lora.safetensors", adapter_name=name)
    pipe.set_adapters([name], adapter_weights=[strength])
    word = info["word"] + (" style" if info.get("style") else "")
    english = [
        e if info["word"].lower() in e.lower() else f"{word}, {e}" for e in english
    ]
    print(f"LoRA {name} (word {info['word']}) at strength {strength}", flush=True)
    return f" + LoRA {name}:{strength}", english


def draw(src, out):
    """prod gen with LORA=<name>: FLUX.1 dev plus the LoRA, on fal.ai."""
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo

    from prod_gen import SIZES, env_float, prompts, slug, translate

    out = pathlib.Path(out)
    ready()  # before any slow step
    name, dest, info = entry()
    word = info["word"]
    items = prompts(src)
    count = env_int("COUNT", 4)
    if not 1 <= count <= 8:
        sys.exit("COUNT must be 1-8")
    aspect = os.environ.get("ASPECT", "1:1")
    if aspect not in SIZES:
        sys.exit(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    w, h = SIZES[aspect]
    steps = env_int("STEPS", 28)
    if not 10 <= steps <= 50:
        sys.exit("STEPS must be 10-50")
    cfg = env_float("CFG", 3.5, 1, 15)
    strength = env_float("STRENGTH", 1.0, 0.3, 1.5)
    seed = env_int("SEED", random.randrange(2**31))
    each = 0.035 * w * h / 1e6
    english = translate(items)
    log = [
        f"model: {DRAWER} + LoRA {name} (word {word}, strength {strength})",
        f"size: {w}x{h}  steps: {steps}  cfg: {cfg}",
        "",
    ]
    made = 0
    with Cloud() as cloud:
        cloud.approve(DRAWER, each, "the first picture")
        weights = cloud.upload(dest / "lora.safetensors")
        for asked, en in zip(items, english):
            if word.lower() not in en.lower():
                en = f"{word}, {en}"
            log.append(f"prompt: {asked}")
            if en != asked:
                log.append(f"english: {en}")
            for i in range(count):
                s = seed + made
                res = cloud.run(
                    DRAWER,
                    {
                        "prompt": en,
                        "image_size": {"width": w, "height": h},
                        "num_inference_steps": steps,
                        "guidance_scale": cfg,
                        "seed": s,
                        "num_images": 1,
                        "output_format": "png",
                        "enable_safety_checker": True,
                        "loras": [{"path": weights, "scale": strength}],
                    },
                    each,
                    f"picture {made + 1} of {len(items) * count}",
                )
                file = f"{slug(en)}_{s}.png"
                got = cloud.fetch(file_url(res, "images"), out / file)
                meta = PngInfo()
                meta.add_text("prompt", en)
                meta.add_text(
                    "settings",
                    f"model={DRAWER} lora={name}:{strength} seed={s} size={w}x{h} steps={steps} cfg={cfg}",
                )
                with Image.open(got) as im:
                    im.load()
                    im.save(got, pnginfo=meta)
                made += 1
                log.append(f"  {file}  seed {s}")
                print(f"[{made}/{len(items) * count}] {file}", flush=True)
            log.append("")
        log.append(f"total: about ${cloud.spent:.2f}")
    (out / "gen.txt").write_text("\n".join(log), encoding="utf-8")
