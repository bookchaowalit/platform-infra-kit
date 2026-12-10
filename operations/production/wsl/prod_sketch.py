"""prod-ai sketch and lineart: from drawings to pictures, and back.

  prod-ai sketch  <picture|folder> <out>   a finished picture that follows the
                                           lines of each drawing (SDXL with a
                                           T2I-Adapter, on the GPU)
  prod-ai lineart <picture|folder> <out>   clean black line art from a photo
                                           of a paper sketch, or from a picture
                                           (no model; a second a picture)

sketch settings:
  PROMPT='text'    what the finished picture is: subject, style, colours,
                   e.g. 'watercolour fox in a forest' or 'แมวส้มใส่หมวก สไตล์
                   การ์ตูน'; Thai goes into English first (as prod gen)
  COUNT=2          takes per drawing (1-8), each from its own seed
  FOLLOW=loose     loose: the drawing gives the shapes and the model draws a
                   finished picture (most drawings, scribbles); strict: every
                   line stays as drawn (inked line art, logos)
  STRENGTH=0.6     how hard the lines hold (0.3-1.2); higher keeps the pen
                   lines visible, lower lets the prompt change more
  STEPS=30 CFG=6.5 SEED=n NEG='..'   as prod gen
  LORA=<name>      draw with a LoRA trained at home (prod lora): a product,
                   character or look; its word goes in front of the prompt;
                   LORA_STRENGTH=1 (0.3-1.5)
  Output: <drawing>_<seed>.png per take, <drawing>_lines.png (the lines the
  model followed) and sketch.txt (prompt, English, seeds, settings).

lineart settings:
  LINES=fine       fine or bold (thicker strokes)
  KIND=auto        scan: a drawing on paper (pencil or ink) is cleaned up:
                   shadows and paper grain go, the strokes stay; photo: the
                   edges of a picture are drawn as lines (XDoG); auto picks
  Output: <name>_lineart.png (black on white) and <name>_lineart_clear.png
  (black lines on a transparent background, for colouring in an app).

Models: stabilityai/stable-diffusion-xl-base-1.0 (CreativeML OpenRAIL++-M) as
prod gen, and TencentARC's T2I-Adapters for SDXL, lineart (strict) and sketch
(loose) (Apache-2.0, 158 MB each, fetched by ai-setup).
"""

import os
import pathlib
import random
import sys
import time

import numpy as np
from PIL import Image

from prod_ai import IMAGE, inputs
from prod_gen import (
    MODEL,
    MODEL_REV,
    NEGATIVE,
    VAE,
    VAE_REV,
    env_float,
    translate,
)

ADAPTERS = {  # T2I-Adapters for SDXL (TencentARC, Apache-2.0): 158 MB each in fp16,
    # so they fit on the 6 GB GPU beside SDXL (a 2.5 GB ControlNet did not: 9 min a take)
    "strict": (
        "TencentARC/t2i-adapter-lineart-sdxl-1.0",
        "5f1f33b049b96fa599f0aa3d77b31dbef5095e97",
    ),
    "loose": (
        "TencentARC/t2i-adapter-sketch-sdxl-1.0",
        "cc3c4e3362296c6825c370b83838306723ece983",
    ),
}
TRANSLATE_PROMPT = """Rewrite this request for a finished picture made from a line drawing as one English prompt
for the Stable Diffusion XL image model. Translate each Thai word faithfully (แมวส้ม is an orange cat).
Keep every subject, colour, style and mood it asks for; add nothing it does not ask for, except a few
words on lighting and quality if it names none. Comma-separated phrases, at most 60 words.
Answer with the English prompt only, no quotes, no other text.

Request: {text}"""


def env_int(name, default, low, high):
    return int(env_float(name, default, low, high))


def gray(path):
    return np.asarray(Image.open(path).convert("L"), dtype=np.float32) / 255.0


def blur(a, sigma):
    import cv2

    return cv2.GaussianBlur(a, (0, 0), sigma)


def ink(a):
    """0-1 darkness of the strokes on paper: the paper (with its shadows and
    grain) is worked out with a wide blur and divided away."""
    import cv2

    k = max(15, int(max(a.shape) / 40) | 1)
    paper = cv2.morphologyEx(a, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    paper = blur(paper, k / 3)
    flat = np.clip(a / np.maximum(paper, 1e-3), 0, 1)
    return 1.0 - flat


def is_scan(a):
    """A drawing on paper: after the paper is divided away, most of it is blank."""
    return float((ink(a) < 0.12).mean()) > 0.82


def scan_lines(a, bold):
    """Black strokes of a paper drawing, on white: 0-1 darkness, anti-aliased."""
    import cv2

    dark = ink(a)
    level = max(
        0.08,
        cv2.threshold((dark * 255).astype(np.uint8), 0, 255, cv2.THRESH_OTSU)[0]
        / 255
        * 0.6,
    )
    line = np.clip((dark - level * 0.5) / max(level, 1e-3), 0, 1)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        (line > 0.5).astype(np.uint8)
    )
    specks = max(6, a.size // 200000)
    for i in range(1, count):
        if stats[i, cv2.CC_STAT_AREA] < specks:
            line[labels == i] = 0
    if bold:
        line = cv2.dilate(line, np.ones((3, 3), np.uint8))
    return line


def photo_lines(a, bold):
    """Edges of a picture as pen lines (XDoG: a difference of blurs, sharpened)."""
    scale = max(a.shape) / 1024
    sigma = (0.8 if not bold else 1.3) * max(1.0, scale)
    d = blur(a, sigma) - 0.98 * blur(a, sigma * 1.6)
    line = np.where(d >= 0, 0.0, -np.tanh(60 * d))
    return np.clip(line * 1.4, 0, 1)


def save_lines(line, stem):
    black = Image.fromarray((255 - line * 255).astype(np.uint8))
    black.save(f"{stem}_lineart.png")
    clear = Image.new("LA", black.size, 0)
    clear.putalpha(Image.fromarray((line * 255).astype(np.uint8)))
    clear.save(f"{stem}_lineart_clear.png")


def lineart(src, out):
    files = inputs(src, IMAGE)
    bold = {"fine": False, "bold": True}.get(os.environ.get("LINES", "fine"))
    if bold is None:
        sys.exit("LINES must be fine or bold")
    kind = os.environ.get("KIND", "auto")
    if kind not in {"auto", "scan", "photo"}:
        sys.exit("KIND must be auto, scan or photo")
    for f in files:
        a = gray(f)
        k = kind if kind != "auto" else ("scan" if is_scan(a) else "photo")
        line = scan_lines(a, bold) if k == "scan" else photo_lines(a, bold)
        save_lines(line, str(pathlib.Path(out, f.stem)))
        print(
            f"{f.name}: {k}, {a.shape[1]}x{a.shape[0]} -> {f.stem}_lineart.png",
            flush=True,
        )


def size_for(w, h, area=1024 * 1024):
    """SDXL's working size for a drawing: about a megapixel, sides in 64s."""
    s = (area / (w * h)) ** 0.5
    return max(512, round(w * s / 64) * 64), max(512, round(h * s / 64) * 64)


def control_map(path):
    """White lines on black at SDXL's size: what the adapter follows."""
    a = gray(path)
    line = scan_lines(a, False) if is_scan(a) else photo_lines(a, False)
    h, w = a.shape
    tw, th = size_for(w, h)
    im = Image.fromarray((line * 255).astype(np.uint8)).resize((tw, th), Image.LANCZOS)
    return im.convert("RGB")


def load_pipeline(follow):
    import torch
    from diffusers import (
        AutoencoderKL,
        DPMSolverMultistepScheduler,
        StableDiffusionXLAdapterPipeline,
        T2IAdapter,
    )
    from diffusers.utils import logging as diffusers_logging
    from huggingface_hub.utils import logging as hub_logging

    hub_logging.set_verbosity_error()
    diffusers_logging.disable_progress_bar()
    t0 = time.time()
    repo, rev = ADAPTERS[follow]
    adapter = T2IAdapter.from_pretrained(
        repo, revision=rev, dtype=torch.float16, variant="fp16"
    )
    vae = AutoencoderKL.from_pretrained(VAE, revision=VAE_REV, dtype=torch.float16)
    pipe = StableDiffusionXLAdapterPipeline.from_pretrained(
        MODEL,
        revision=MODEL_REV,
        adapter=adapter,
        vae=vae,
        dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
    )
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config, use_karras_sigmas=True
    )
    # the UNet kept in 8 bits, computed in 16: 3 GB at the peak instead of 5.5, so
    # nothing spills out of the 6 GB GPU (about 2.5x faster, same-looking pictures)
    pipe.unet.enable_layerwise_casting(
        storage_dtype=torch.float8_e4m3fn, compute_dtype=torch.float16
    )
    pipe.enable_model_cpu_offload()  # one part on the 6 GB GPU at a time
    pipe.vae.enable_tiling()
    pipe.set_progress_bar_config(disable=True)
    print(f"MODEL {MODEL} + {repo} loaded in {time.time() - t0:.0f}s", flush=True)
    free, total = torch.cuda.mem_get_info()
    print(
        f"GPU {free / 2**30:.1f} of {total / 2**30:.1f} GB free"
        + (
            " (other programs use the GPU: takes will be slow)"
            if free < 3.5 * 2**30
            else ""
        ),
        flush=True,
    )
    return pipe


def sketch(src, out):
    import torch
    from PIL.PngImagePlugin import PngInfo

    out = pathlib.Path(out)
    files = inputs(src, IMAGE)
    if len(files) > 10:
        sys.exit(f"{len(files)} drawings: at most 10 per job")
    raw = " ".join(os.environ.get("PROMPT", "").split())
    if not raw:
        sys.exit("no prompt: prod sketch <project> 'watercolour fox in a forest'")
    count = env_int("COUNT", 2, 1, 8)
    follow = os.environ.get("FOLLOW", "loose")
    if follow not in ADAPTERS:
        sys.exit("FOLLOW must be strict or loose")
    strength = env_float("STRENGTH", 0.6, 0.3, 1.2)
    steps = env_int("STEPS", 30, 10, 60)
    cfg = env_float("CFG", 6.5, 1, 15)
    seed = env_int("SEED", random.randint(0, 2**31 - 2), 0, 2**31 - 2)
    neg = NEGATIVE + (", " + os.environ["NEG"] if os.environ.get("NEG") else "")
    english = translate([raw], TRANSLATE_PROMPT)[0]
    maps = {f: control_map(f) for f in files}
    for f, m in maps.items():
        m.save(out / f"{f.stem}_lines.png")
    pipe = load_pipeline(follow)
    from prod_lora import attach

    label, (english,) = attach(pipe, [english], key="LORA_STRENGTH")
    log = [
        (
            f"prod sketch: {len(files)} drawing(s) x {count}, FOLLOW={follow}, STRENGTH={strength},"
            f" {steps} steps, CFG {cfg}{label}"
        ),
        f"prompt: {raw}",
    ]
    if english != raw:
        log.append(f"model got: {english}")
    log.append("")
    n = 0
    for f in files:
        m = maps[f]
        for _ in range(count):
            s = seed + n
            n += 1
            t0 = time.time()
            image = pipe(
                prompt=english,
                negative_prompt=neg,
                image=m,
                adapter_conditioning_scale=strength,
                # the lines guide the first 80% of the steps; the last ones finish
                # surfaces freely, so dense drawings do not come out looking inked
                adapter_conditioning_factor=0.8,
                width=m.width,
                height=m.height,
                num_inference_steps=steps,
                guidance_scale=cfg,
                generator=torch.Generator("cpu").manual_seed(s),
            ).images[0]
            meta = PngInfo()
            meta.add_text("prompt", english)
            meta.add_text("seed", str(s))
            meta.add_text("source", f"prod sketch from {f.name}")
            dest = out / f"{f.stem}_{s}.png"
            image.save(dest, pnginfo=meta)
            log.append(
                f"{dest.name}: from {f.name}, seed {s}, {m.width}x{m.height}, {time.time() - t0:.0f}s"
            )
            print(
                f"[{n}/{len(files) * count}] {dest.name} in {time.time() - t0:.0f}s",
                flush=True,
            )
    log += [
        "",
        "Models: SDXL base 1.0 (CreativeML OpenRAIL++-M), T2I-Adapter SDXL (Apache-2.0).",
    ]
    (out / "sketch.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
