"""prod-ai edit: change part of a picture, or make it bigger, offline on the GPU.

  prod-ai edit <project-folder> <out>

Every picture in the project is edited the same way.
What happens depends on the settings:

  EXTEND=9:16      outpaint: a wider or taller picture, the new sides drawn to
  EXTEND=25%       match (a shape like 9:16, 16:9, 4:5, 1:1, or a percentage
                   added on every side); POS=center|top|bottom|left|right puts
                   the original picture in the new frame (default center)
  MASK='the car'   the part to change, found from words (CLIPSeg; Thai is put
                   into English first). Or BOX=x1,y1,x2,y2 (percent of the
                   width and height, 0-100), or a mask painted by hand pushed
                   as <name>_mask.png (white = change, black = keep)
    + PROMPT='a red bicycle'   inpaint: draw this in that part
    no PROMPT                  erase: fill that part with what is around it
                               (LaMa, made for removing things)

  PROMPT='text'    what to draw (Thai is put into English first); with EXTEND
                   it describes the whole scene (default: the prompt stored in
                   a prod gen picture, else a neutral continuation)
  COUNT=2          versions to make with SDXL, each from its own seed (1-6)
  STEPS=30, CFG=7, SEED=n, NEG='text'   as in prod gen
  GROW=2           percent of the picture the found mask is widened by, so
                   edges and shadows go too (0-10)
  THRESHOLD=0.4    how sure CLIPSeg must be that a pixel is the thing (0.1-0.9)
  STRENGTH=0.99    with PROMPT: 0.99 draws something new in the part; under 0.9
                   it keeps the shape of what is there and changes its look
                   (0.6-0.8: a red tree made pink, a car in another colour)

Videos: MASK, BOX or a <name>_mask.png without PROMPT takes the thing out
of every frame (followed as it moves), see prod_vedit.py; SCENE='a brick
wall' says what is behind it, FAST=1 and CLOUD=1 are quicker ways.

Output: <name>_extend_<seed>.png, <name>_edit_<seed>.png or <name>_erase.png,
plus <name>_mask.png (the part that was changed, drawn in red over the
picture) and edit.txt (settings, prompts, seeds). The original pixels outside
the changed part are kept exactly; only the new part is drawn.

Models (downloaded on first use): the SDXL inpainting UNet
(diffusers/stable-diffusion-xl-1.0-inpainting-0.1, 5.1 GB, CreativeML
OpenRAIL++-M) with the text encoders and VAE of the SDXL that prod gen uses;
CIDAS/clipseg-rd64-refined (0.6 GB, Apache-2.0); LaMa (Carve/LaMa-ONNX,
0.2 GB, Apache-2.0).
"""

import gc
import math
import os
import pathlib
import random
import sys
import time

import numpy as np

from prod_ai import IMAGE, VIDEO, env_int, inputs
from prod_gen import (
    MODEL,
    MODEL_REV,
    NEGATIVE,
    THAI,
    VAE,
    VAE_REV,
    env_float,
    translate,
)

INPAINT = "diffusers/stable-diffusion-xl-1.0-inpainting-0.1"
INPAINT_REV = "115134f363124c53c7d878647567d04daf26e41e"
CLIPSEG = "CIDAS/clipseg-rd64-refined"
CLIPSEG_REV = "999e0328d9e10b484360c477313983f9afdd7050"
LAMA = "Carve/LaMa-ONNX"
LAMA_REV = "c3c0c9e468934d62e79c329e35d82dd09ff8c444"
SHAPES = {"1:1": 1, "16:9": 16 / 9, "9:16": 9 / 16, "4:5": 4 / 5, "5:4": 5 / 4,
          "3:2": 3 / 2, "2:3": 2 / 3, "4:3": 4 / 3, "3:4": 3 / 4, "21:9": 21 / 9}  # fmt: skip
EXTEND_PROMPT = "seamless continuation of the same scene, same style, same lighting, highly detailed"
MASK_PROMPT = """Translate this description of a thing in a picture into a short English noun phrase
(at most 6 words), e.g. รถสีแดง -> the red car. Answer with the English phrase only.

Description: {text}"""
MAX_SIDE = 4096  # largest picture written


# ---------------------------------------------------------------- pictures


def load_rgb(path):
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


def sdxl_size(w, h):
    """About one megapixel with the same shape, sides a multiple of 8."""
    s = math.sqrt(1024 * 1024 / (w * h))
    return max(512, round(w * s / 8) * 8), max(512, round(h * s / 8) * 8)


def feather(mask, px):
    """Soft edge of px pixels around a 0-255 mask (an L image)."""
    from PIL import ImageFilter

    return mask.filter(ImageFilter.GaussianBlur(px)) if px > 0 else mask


def grow(mask, px):
    from PIL import ImageFilter

    px = int(px) | 1  # odd size for MaxFilter
    return mask.filter(ImageFilter.MaxFilter(px)) if px > 1 else mask


def preview(image, mask, dest):
    """The picture with the changed part in red, for checking."""
    from PIL import Image

    red = Image.new("RGB", image.size, (255, 40, 40))
    over = Image.composite(red, image, mask.point(lambda v: v * 0.55))
    over.thumbnail((1600, 1600))
    over.save(dest)


def rough_fill(image, mask):
    """Fill the masked part with colours pulled in from its edges (OpenCV
    Telea), a better start for SDXL than grey."""
    import cv2
    from PIL import Image

    img = np.array(image)
    m = (np.array(mask) > 127).astype(np.uint8) * 255
    small = max(img.shape[:2]) > 1024
    if small:  # Telea is slow on big areas: work at a quarter, keep the edges sharp
        f = 1024 / max(img.shape[:2])
        size = (round(img.shape[1] * f), round(img.shape[0] * f))
        filled = cv2.inpaint(
            cv2.resize(img, size), cv2.resize(m, size), 9, cv2.INPAINT_TELEA
        )
        filled = cv2.resize(filled, (img.shape[1], img.shape[0]))
        img = np.where(m[..., None] > 0, filled, img)
    else:
        img = cv2.inpaint(img, m, 9, cv2.INPAINT_TELEA)
    return Image.fromarray(img)


# ---------------------------------------------------------------- masks


def parse_box(raw, w, h):
    try:
        x1, y1, x2, y2 = (float(v) for v in raw.split(","))
    except ValueError:
        sys.exit(f"BOX must be x1,y1,x2,y2 in percent: {raw}")
    if not (0 <= x1 < x2 <= 100 and 0 <= y1 < y2 <= 100):
        sys.exit(f"BOX must be 0 <= x1 < x2 <= 100 and 0 <= y1 < y2 <= 100: {raw}")
    return (
        round(x1 * w / 100),
        round(y1 * h / 100),
        round(x2 * w / 100),
        round(y2 * h / 100),
    )


_clipseg = None


def heat(image, words):
    """How sure CLIPSeg is, 0-1 per pixel, that it is the thing the words name."""
    global _clipseg
    import torch
    from PIL import Image

    if _clipseg is None:
        from transformers import CLIPSegForImageSegmentation, CLIPSegProcessor

        _clipseg = (
            CLIPSegProcessor.from_pretrained(CLIPSEG, revision=CLIPSEG_REV),
            CLIPSegForImageSegmentation.from_pretrained(
                CLIPSEG, revision=CLIPSEG_REV
            ).eval(),
        )
    proc, model = _clipseg
    batch = proc(text=[words], images=[image], return_tensors="pt", padding=True)
    with torch.inference_mode():
        prob = torch.sigmoid(model(**batch).logits).squeeze().numpy()
    big = Image.fromarray((prob * 255).astype(np.uint8)).resize(
        image.size, Image.BILINEAR
    )
    return np.array(big) / 255


def find_mask(image, words, threshold):
    """0-255 mask of the thing the words name (CLIPSeg), or None."""
    from PIL import Image

    m = (heat(image, words) >= threshold).astype(np.uint8) * 255
    if m.mean() < 255 * 0.0005:  # under 0.05 % of the picture: nothing found
        return None
    return Image.fromarray(m)


def mask_for(f, image, words, box, grow_pct, threshold):
    """(mask, how) for one picture: a painted mask file, BOX or words."""
    from PIL import Image, ImageDraw

    painted = f.with_name(f"{f.stem}_mask.png")
    if painted.exists():
        m = Image.open(painted).convert("L").resize(image.size, Image.NEAREST)
        how = f"painted mask {painted.name}"
    elif box:
        m = Image.new("L", image.size, 0)
        ImageDraw.Draw(m).rectangle(parse_box(box, *image.size), fill=255)
        how = f"BOX={box}"
    else:
        m = find_mask(image, words, threshold)
        if m is None:
            return (
                None,
                f"nothing found for {words!r} (other words, a lower THRESHOLD, or BOX=)",
            )
        how = f"MASK={words!r}"
    m = m.point(lambda v: 255 if v > 127 else 0)
    if not painted.exists():
        m = grow(m, max(image.size) * grow_pct / 100)
    share = np.array(m).mean() / 255
    if share < 0.0005:
        return None, "the mask is empty"
    return m, f"{how}, {share:.0%} of the picture"


# ---------------------------------------------------------------- LaMa (erase)

_lama = None


def lama():
    global _lama
    if _lama is None:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download

        path = hf_hub_download(LAMA, "lama_fp32.onnx", revision=LAMA_REV)
        _lama = ort.InferenceSession(
            path, providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
        )
    return _lama


def erase(image, mask):
    """The masked part filled from its surroundings. LaMa works at 512x512, so
    it gets the area around the mask (with as much context again), and only
    the masked pixels go back, with a soft edge."""
    from PIL import Image

    sess = lama()
    w, h = image.size
    ys, xs = np.nonzero(np.array(mask))
    x1, x2, y1, y2 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    side = max(x2 - x1, y2 - y1) * 2 + 64  # a square with context around the mask
    side = min(max(side, 512), max(w, h))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    left = int(min(max(cx - side / 2, 0), max(w - side, 0)))
    top = int(min(max(cy - side / 2, 0), max(h - side, 0)))
    crop = (left, top, min(left + side, w), min(top + side, h))
    img = image.crop(crop).resize((512, 512), Image.BICUBIC)
    msk = mask.crop(crop).resize((512, 512), Image.NEAREST)
    feed = {
        "image": (np.array(img, dtype=np.float32) / 255).transpose(2, 0, 1)[None],
        "mask": (np.array(msk, dtype=np.float32) > 127).astype(np.float32)[None, None],
    }
    out = sess.run(None, feed)[0][0].transpose(1, 2, 0)
    if out.max() <= 1.5:  # some exports give 0-1, others 0-255
        out = out * 255
    patch = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    patch = patch.resize((crop[2] - crop[0], crop[3] - crop[1]), Image.BICUBIC)
    result = image.copy()
    soft = feather(mask.crop(crop), 3)
    result.paste(patch, crop[:2], soft)
    return result


# ---------------------------------------------------------------- SDXL inpaint

_pipe = None


def pipeline():
    global _pipe
    if _pipe is None:
        import torch
        from diffusers import (
            AutoencoderKL,
            DPMSolverMultistepScheduler,
            StableDiffusionXLInpaintPipeline,
            UNet2DConditionModel,
        )
        from diffusers.utils import logging as diffusers_logging
        from huggingface_hub.utils import logging as hub_logging

        hub_logging.set_verbosity_error()
        diffusers_logging.disable_progress_bar()
        diffusers_logging.set_verbosity_error()
        t0 = time.time()
        unet = UNet2DConditionModel.from_pretrained(
            INPAINT,
            subfolder="unet",
            revision=INPAINT_REV,
            dtype=torch.float16,
            variant="fp16",
        )
        vae = AutoencoderKL.from_pretrained(VAE, revision=VAE_REV, dtype=torch.float16)
        pipe = StableDiffusionXLInpaintPipeline.from_pretrained(
            MODEL,
            revision=MODEL_REV,
            unet=unet,
            vae=vae,
            dtype=torch.float16,
            variant="fp16",
            use_safetensors=True,
        )
        pipe.scheduler = DPMSolverMultistepScheduler.from_config(
            pipe.scheduler.config, use_karras_sigmas=True
        )
        pipe.enable_model_cpu_offload()  # one part on the 6 GB GPU at a time
        pipe.vae.enable_tiling()
        pipe.set_progress_bar_config(disable=True)
        print(f"MODEL {INPAINT} loaded in {time.time() - t0:.0f}s", flush=True)
        _pipe = pipe
    return _pipe


_ESRGAN = []


def enlarge(img, size):
    """`img` brought to `size`. SDXL draws at about a megapixel; when the area
    is bigger, plain scaling leaves the drawing softer than the picture around
    it (a visible join), so it goes through Real-ESRGAN 4x and back down.
    Plain scaling for small changes, or if the GPU has no room."""
    from PIL import Image

    if size[0] <= img.width * 1.15 and size[1] <= img.height * 1.15:
        return img.resize(size, Image.LANCZOS)
    import torch

    try:
        if not _ESRGAN:
            from prod_ai import esrgan_model

            _ESRGAN.extend(esrgan_model())
        from prod_ai import esrgan_run

        big = Image.fromarray(esrgan_run(*_ESRGAN, img, tile=256))
    except torch.cuda.OutOfMemoryError:
        torch.cuda.empty_cache()
        print("  (no GPU room for Real-ESRGAN; plain scaling)", flush=True)
        return img.resize(size, Image.LANCZOS)
    return big.resize(size, Image.LANCZOS)


def paint(image, mask, prompt, neg, seeds, steps, cfg, strength=0.99):
    """SDXL inpainting of the masked part, one picture per seed. It works at
    about a megapixel: on the area around the mask for a big picture, then
    only the masked pixels go back, with a soft edge. Under 0.9 strength it
    starts from what is there (keeps the shape, changes the look); otherwise
    from the colours around the part (something new in its place)."""
    import torch
    from PIL import Image

    w, h = image.size
    ys, xs = np.nonzero(np.array(mask))
    x1, x2, y1, y2 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    # The area to work on: the mask and as much context, at least ~1 MP or the whole picture.
    side_w = min(w, max((x2 - x1) * 2, min(w, 1024)))
    side_h = min(h, max((y2 - y1) * 2, min(h, 1024)))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    left = int(min(max(cx - side_w / 2, 0), w - side_w))
    top = int(min(max(cy - side_h / 2, 0), h - side_h))
    crop = (left, top, left + int(side_w), top + int(side_h))
    region, rmask = image.crop(crop), mask.crop(crop)
    gw, gh = sdxl_size(*region.size)
    start = region if strength < 0.9 else rough_fill(region, rmask)
    start = start.resize((gw, gh), Image.BICUBIC)
    gmask = feather(rmask.resize((gw, gh), Image.NEAREST), 4)
    pipe = pipeline()
    results = []
    for s in seeds:
        t0 = time.time()
        out = pipe(
            prompt=prompt,
            negative_prompt=neg,
            image=start,
            mask_image=gmask,
            width=gw,
            height=gh,
            strength=strength,  # this model wants 0.99 at most for a clean result
            num_inference_steps=steps,
            guidance_scale=cfg,
            generator=torch.Generator("cpu").manual_seed(s),
        ).images[0]
        out = enlarge(out, region.size)
        result = image.copy()
        soft = feather(rmask, max(3, round(max(region.size) / 150)))
        result.paste(out, crop[:2], soft)
        results.append((s, result))
        print(f"  seed {s} in {time.time() - t0:.0f}s", flush=True)
    return results


def canvas_for(image, extend, pos):
    """(bigger picture with the original placed in it, mask of the new part)."""
    from PIL import Image

    w, h = image.size
    if extend.endswith("%"):
        try:
            pct = float(extend[:-1])
        except ValueError:
            sys.exit(
                f"EXTEND must be a shape like 9:16 or a percentage like 25%: {extend}"
            )
        if not 5 <= pct <= 100:
            sys.exit("EXTEND=n% must be 5-100")
        nw, nh = round(w * (1 + 2 * pct / 100)), round(h * (1 + 2 * pct / 100))
    elif extend in SHAPES:
        ratio = SHAPES[extend]
        if w / h < ratio:
            nw, nh = round(h * ratio), h
        else:
            nw, nh = w, round(w / ratio)
        if (nw, nh) == (w, h):
            return None, None
    else:
        sys.exit(
            f"EXTEND must be one of {', '.join(SHAPES)} or a percentage like 25%: {extend}"
        )
    if max(nw, nh) > MAX_SIDE:  # keep the result under 4K on its long side
        f = MAX_SIDE / max(nw, nh)
        image = image.resize((round(w * f), round(h * f)), Image.LANCZOS)
        w, h, nw, nh = image.width, image.height, round(nw * f), round(nh * f)
    if pos not in ("center", "top", "bottom", "left", "right"):
        sys.exit("POS must be center, top, bottom, left or right")
    x = {"left": 0, "right": nw - w}.get(pos, (nw - w) // 2)
    y = {"top": 0, "bottom": nh - h}.get(pos, (nh - h) // 2)
    big = Image.new("RGB", (nw, nh))
    big.paste(image, (x, y))
    mask = Image.new("L", (nw, nh), 255)
    mask.paste(0, (x, y, x + w, y + h))
    # Let the drawing reach a few pixels into the original, so the seam blends.
    keep = Image.new("L", (nw, nh), 255)
    edge = max(8, round(min(w, h) * 0.03))
    keep.paste(
        0,
        (
            x + edge * (x > 0),
            y + edge * (y > 0),
            x + w - edge * (x + w < nw),
            y + h - edge * (y + h < nh),
        ),
    )
    return big, keep


def stored_prompt(f):
    """The prompt prod gen stored in its PNG, if any."""
    try:
        from PIL import Image

        with Image.open(f) as im:
            return (im.info.get("prompt") or "").strip()
    except OSError:
        return ""


def english(texts, template=None):
    kw = {"template": template} if template else {}
    return translate(texts, **kw)


def free_llm():
    import torch

    gc.collect()
    torch.cuda.empty_cache()


def edit(src, out):
    out = pathlib.Path(out)
    files = [f for f in inputs(src, IMAGE | VIDEO) if not f.stem.endswith("_mask")]
    if not files:
        sys.exit("no pictures or videos (a <name>_mask.png alone is not edited)")
    videos = [f for f in files if f.suffix.lower() in VIDEO]
    extend = os.environ.get("EXTEND", "").strip()
    words = os.environ.get("MASK", "").strip()
    box = os.environ.get("BOX", "").strip()
    prompt = os.environ.get("PROMPT", "").strip()
    scene = os.environ.get("SCENE", "").strip()
    if videos and (extend or prompt):
        sys.exit(
            "videos can only have a thing taken out (MASK=, BOX= or a <name>_mask.png,"
            " no PROMPT or EXTEND); SCENE='...' says what is behind it"
        )
    painted = any(f.with_name(f"{f.stem}_mask.png").exists() for f in files)
    if extend and (words or box):
        sys.exit(
            "EXTEND makes the picture bigger; MASK/BOX change a part of it: one at a time"
        )
    if not extend and not (words or box or painted):
        sys.exit(
            "say what to do: EXTEND=9:16 (bigger picture), MASK='the car' or BOX=x1,y1,x2,y2"
            " or a pushed <name>_mask.png (a part), with PROMPT= to draw there, without to erase"
        )
    count = env_int("COUNT", 2)
    if not 1 <= count <= 6:
        sys.exit("COUNT must be 1-6")
    steps = env_int("STEPS", 30)
    if not 10 <= steps <= 60:
        sys.exit("STEPS must be 10-60")
    cfg = env_float("CFG", 7.0, 1, 15)
    grow_pct = env_float("GROW", 2.0, 0, 10)
    threshold = env_float("THRESHOLD", 0.4, 0.1, 0.9)
    strength = env_float("STRENGTH", 0.99, 0.3, 1.0)
    seed = env_int("SEED", random.randrange(2**31))
    neg = NEGATIVE + (", " + os.environ["NEG"] if os.environ.get("NEG") else "")
    pos = os.environ.get("POS", "center")

    # Thai words go into English once, before any picture model is loaded.
    if words and THAI.search(words):
        words = english([words], MASK_PROMPT)[0]
    if prompt and THAI.search(prompt):
        prompt = english([prompt])[0]
    if videos:
        from prod_vedit import NOTHING

        scene = (english([scene])[0] if THAI.search(scene) else scene) or NOTHING
    free_llm()

    settings = (
        f"settings: EXTEND={extend} MASK={words} BOX={box} PROMPT={prompt} "
        f"COUNT={count} STRENGTH={strength} STEPS={steps} CFG={cfg} SEED={seed}"
    )
    if videos:
        settings = f"settings: MASK={words} BOX={box} GROW={grow_pct} SCENE={scene}"
    log = [settings, ""]
    t_all = time.time()
    made = 0
    for f in files:
        if f in videos:
            from prod_vedit import erase_video

            if erase_video(f, out, words, box, grow_pct, threshold, scene, log):
                made += 1
            continue
        image = load_rgb(f)
        print(f"{f.name}: {image.width}x{image.height}", flush=True)
        seeds = [seed + made + i for i in range(count)]
        if extend:
            big, mask = canvas_for(image, extend, pos)
            if big is None:
                print("  already that shape; skipped", flush=True)
                continue
            text = prompt or stored_prompt(f) or EXTEND_PROMPT
            log.append(f"{f.name} -> {big.width}x{big.height}, prompt: {text}")
            preview(big, mask, out / f"{f.stem}_mask.png")
            for s, result in paint(big, mask, text, neg, seeds, steps, cfg):
                name = f"{f.stem}_extend_{s}.png"
                result.save(out / name)
                log.append(f"  {name}")
                made += 1
            continue
        mask, how = mask_for(f, image, words, box, grow_pct, threshold)
        if mask is None:
            print(f"  {how}; skipped", flush=True)
            log.append(f"{f.name}: {how}")
            continue
        print(f"  mask: {how}", flush=True)
        preview(image, mask, out / f"{f.stem}_mask.png")
        if not prompt:
            name = f"{f.stem}_erase.png"
            t0 = time.time()
            erase(image, mask).save(out / name)
            print(f"  erased in {time.time() - t0:.1f}s", flush=True)
            log.append(f"{f.name}: {how}, erased -> {name}")
            made += 1
            continue
        log.append(f"{f.name}: {how}, prompt: {prompt}")
        for s, result in paint(image, mask, prompt, neg, seeds, steps, cfg, strength):
            name = f"{f.stem}_edit_{s}.png"
            result.save(out / name)
            log.append(f"  {name}")
            made += 1
    (out / "edit.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"done: {made} file(s) in {time.time() - t_all:.0f}s; settings in edit.txt")
    if not made:
        sys.exit(1)
