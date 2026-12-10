"""prod-ai motion: still pictures made to move (offline).

  prod-ai motion <project-folder> <out>

Two ways, per picture:

  parallax (default)  the camera moves through the picture in 3D: a depth map
                      (Depth Anything V2 Small, Apache 2.0, 100 MB) lets near
                      things move more than far ones. Full size (1080p or 4:5,
                      9:16 ...), sharp, a few seconds a clip on the GPU.
  AI=1                the scene itself moves (water, hair, smoke, people) as
                      PROMPT describes, from the picture as the first frame
                      (Wan2.1 VACE 1.3B, Apache 2.0, on the GPU). 832x480 at
                      16 fps, about 13 minutes for 2 seconds: queue long ones
                      with --night; prod ai vupscale and prod ai smooth make
                      the result larger and smoother.

Settings (prod motion <project> KEY=VALUE):
  MOVE=push         parallax: push (in), pull (out), left, right, up, down,
                    orbit, or several, comma-separated (one clip each)
  SECONDS=6         parallax 2-20; AI 1-5
  ASPECT=keep       keep (the picture's own shape), 16:9, 9:16, 1:1, 4:5
  STRENGTH=1        parallax: how far the camera moves (0.3-2)
  LOOP=0            parallax: 1 goes there and back, for a seamless loop
  FPS=30            parallax: 24, 25, 30 or 60
  PROMPT='text'     AI: what moves, Thai or English, e.g. 'โคมลอยขึ้นช้า ๆ
                    น้ำกระเพื่อม'; default: gentle natural motion
  STEPS=30, CFG=5, SEED=n   AI: as prod video
  ONLY='<glob>'     only matching picture names

Output: <name>_<move>.mp4 (H.264, no sound) per picture and move, or
<name>_ai_<seed>.mp4, plus <name>_depth.png (parallax: the depth map, white
near) and motion.txt.
"""

import gc
import os
import pathlib
import random
import subprocess
import sys
import time

from prod_ai import IMAGE, env_int, inputs

DEPTH_MODEL = "depth-anything/Depth-Anything-V2-Small-hf"
DEPTH_REV = "5426e4f0f36572d16453bbda7a8389317b1bef99"
VACE_MODEL = "Wan-AI/Wan2.1-VACE-1.3B-diffusers"
VACE_REV = "ec4d2cb062b548996b179d493fdd05340de702a1"
MOVES = ("push", "pull", "left", "right", "up", "down", "orbit")
ASPECTS = {"16:9": 16 / 9, "9:16": 9 / 16, "1:1": 1.0, "4:5": 0.8}
AI_SIZES = {"16:9": (832, 480), "9:16": (480, 832), "1:1": (624, 624)}
AI_FPS = 16
DEFAULT_MOTION = "subtle natural motion in the scene, a slow and gentle camera push in"
KEEP_LOOK = " The colours, light and style stay exactly as in the first frame."
MOTION_PROMPT = """Rewrite this request for how a still picture should come to life as one English prompt for an
image-to-video model. Translate each Thai word faithfully: read compound words whole; do not swap a thing
for another. Say only what moves and how, and how the camera moves if it says so; keep every motion it
asks for and add none. Do not describe colours, light, time of day or style: those come from the picture.
Write one plain sentence, at most 40 words.
Answer with the English prompt only, no quotes, no other text.

Request: {text}"""
MAX_PICTURES = 20


def fail(msg):
    sys.exit(f"motion: {msg}")


def env_float(key, default, lo, hi):
    raw = os.environ.get(key, "").strip()
    try:
        v = float(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not lo <= v <= hi:
        fail(f"{key} must be {lo}-{hi}: {raw}")
    return v


def load(path):
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(path))
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.getchannel("A"))
        return bg
    return img.convert("RGB")


def shape(img, aspect, short):
    """The picture cropped to the aspect around its subject (as prod layout),
    sized so the short side is `short` (even sides). Returns picture, enlarged."""
    from prod_layout import crop_to, focus_point

    w, h = img.size
    ratio = w / h if aspect == "keep" else ASPECTS[aspect]
    if ratio >= 1:
        H = short
        W = round(short * ratio / 2) * 2
    else:
        W = short
        H = round(short / ratio / 2) * 2
    os.environ.setdefault("FOCUS", "auto")
    return crop_to(img, W, H, focus_point(img))


def encode_mp4(frames, dest, fps):
    """frames: an iterator of HxWx3 uint8 arrays."""
    proc = None
    n = 0
    for f in frames:
        if proc is None:
            h, w, _ = f.shape
            cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
            cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}"]
            cmd += ["-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "slow"]
            cmd += ["-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
            proc = subprocess.Popen([*cmd, str(dest)], stdin=subprocess.PIPE)
        proc.stdin.write(f.tobytes())
        n += 1
    proc.stdin.close()
    if proc.wait():
        fail(f"ffmpeg failed on {dest.name}")
    return n


# ---------- parallax ----------


def depth_map(img):
    """Disparity 0 (far) - 1 (near), the picture's size, float32."""
    import numpy as np
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation

    proc = AutoImageProcessor.from_pretrained(DEPTH_MODEL, revision=DEPTH_REV)
    model = AutoModelForDepthEstimation.from_pretrained(DEPTH_MODEL, revision=DEPTH_REV)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev).eval()
    with torch.no_grad():
        inp = proc(images=img, return_tensors="pt").to(dev)
        pred = model(**inp).predicted_depth  # relative inverse depth: big = near
        pred = torch.nn.functional.interpolate(
            pred[:, None], size=img.size[::-1], mode="bicubic", align_corners=False
        )[0, 0]
    d = pred.float().cpu().numpy()
    lo, hi = np.percentile(d, 1), np.percentile(d, 99)
    del model
    gc.collect()
    if dev == "cuda":
        torch.cuda.empty_cache()
    return np.clip((d - lo) / max(1e-6, hi - lo), 0, 1).astype(np.float32)


def prepare_depth(d):
    """Grow near things a little (max filter) so their edges stretch the
    background behind them instead of tearing themselves; then soften."""
    import cv2

    h, w = d.shape
    r = max(3, int(0.01 * max(w, h))) | 1
    grown = cv2.dilate(d, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r)))
    return cv2.GaussianBlur(grown, (0, 0), r * 1.2)  # soft: edges stretch, never double


def ease(t):
    return t * t * (3 - 2 * t)


def camera(move, t, strength):
    """(zoom, near-zoom, shift x, shift y, near-shift x, near-shift y) at t 0-1:
    zoom and shifts for far things, extra for near things (parallax)."""
    import math

    k = strength
    if move == "push":
        return 1 + 0.10 * k * t, 0.06 * k * t, 0, 0, 0, 0
    if move == "pull":
        return 1 + 0.10 * k * (1 - t), 0.06 * k * (1 - t), 0, 0, 0, 0
    if move in ("left", "right"):
        s = (t - 0.5) * (1 if move == "right" else -1)
        return 1.0, 0, 0.025 * k * s, 0, 0.04 * k * s, 0
    if move in ("up", "down"):
        s = (t - 0.5) * (1 if move == "down" else -1)
        return 1.0, 0, 0, 0.025 * k * s, 0, 0.035 * k * s
    a = 2 * math.pi * t  # orbit: a small circle with a slight push
    return (
        1 + 0.03 * k * t,
        0.02 * k * t,
        0.012 * k * math.cos(a),
        0.008 * k * math.sin(a),
        0.028 * k * math.cos(a),
        0.018 * k * math.sin(a),
    )


def parallax_frames(pic, depth, move, seconds, fps, strength, loop):
    """Each frame warps the picture backward: an output pixel looks up where
    it came from, given the depth there (two passes to settle the depth)."""
    import cv2
    import numpy as np

    src = np.asarray(pic)
    h, w = depth.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (w - 1) / 2, (h - 1) / 2
    u, v = (xs - cx) / w, (ys - cy) / h
    margin = 1 + 0.05 * strength  # a little zoom so the moved edges stay inside
    n = int(seconds * fps)
    for i in range(n):
        t = i / max(1, n - 1)
        if loop:
            t = 1 - abs(1 - 2 * t)
        z, zn, sx, sy, nx, ny = camera(move, ease(t), strength)
        d = depth
        for _ in range(3):
            scale = margin * z * (1 + zn * (d - 0.5))
            mx = (u / scale - (sx + nx * (d - 0.5))) * w + cx
            my = (v / scale - (sy + ny * (d - 0.5))) * h + cy
            d = cv2.remap(
                depth, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT
            )
        yield cv2.remap(src, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


def parallax(files, out, log):
    import numpy as np
    from PIL import Image

    moves = [
        m.strip()
        for m in (os.environ.get("MOVE", "") or "push").lower().split(",")
        if m.strip()
    ]
    for m in moves:
        if m not in MOVES:
            fail(f"MOVE={m}: give {', '.join(MOVES)}")
    seconds = env_float("SECONDS", 6, 2, 20)
    fps = env_int("FPS", 30)
    if fps not in (24, 25, 30, 60):
        fail("FPS must be 24, 25, 30 or 60")
    strength = env_float("STRENGTH", 1, 0.3, 2)
    loop = os.environ.get("LOOP", "0") == "1"
    aspect = (os.environ.get("ASPECT", "") or "keep").strip()
    if aspect != "keep" and aspect not in ASPECTS:
        fail(f"ASPECT must be keep, {', '.join(ASPECTS)}")
    log.append(
        f"parallax: {', '.join(moves)}, {seconds:g}s at {fps} fps, strength {strength:g}, aspect {aspect}{', loop' if loop else ''}"
    )
    log.append(f"depth: {DEPTH_MODEL}@{DEPTH_REV[:10]}")
    for f in files:
        t0 = time.time()
        pic, enlarged = shape(load(f), aspect, 1080)
        depth = depth_map(pic)
        Image.fromarray((depth * 255).astype(np.uint8)).save(
            out / f"{f.stem}_depth.png"
        )
        prepared = prepare_depth(depth)
        note = (
            f"  (enlarged {enlarged:.1f}x: soft; prod ai upscale the picture first)"
            if enlarged > 1.5
            else ""
        )
        for m in moves:
            dest = out / f"{f.stem}_{m}.mp4"
            n = encode_mp4(
                parallax_frames(pic, prepared, m, seconds, fps, strength, loop),
                dest,
                fps,
            )
            print(f"{dest.name}: {pic.width}x{pic.height}, {n} frames", flush=True)
            log.append(f"{dest.name}  {pic.width}x{pic.height}  {n / fps:.1f}s{note}")
        print(f"{f.name}: {time.time() - t0:.0f}s", flush=True)


# ---------- AI (Wan VACE) ----------


def load_vace():
    """The VACE transformer streams onto the GPU a block at a time, as prod
    video's; the VAE and scheduler come from the Wan 1.3B text-to-video files
    prod video already has."""
    import torch
    from diffusers import AutoencoderKLWan, WanVACEPipeline, WanVACETransformer3DModel
    from diffusers.schedulers.scheduling_unipc_multistep import UniPCMultistepScheduler
    from prod_video import MODEL, MODEL_REV

    t0 = time.time()
    tr = WanVACETransformer3DModel.from_pretrained(
        VACE_MODEL, revision=VACE_REV, subfolder="transformer", dtype=torch.bfloat16
    )
    tr.enable_group_offload(
        onload_device=torch.device("cuda"),
        offload_device=torch.device("cpu"),
        offload_type="block_level",
        num_blocks_per_group=1,
        use_stream=True,
    )
    vae = AutoencoderKLWan.from_pretrained(
        MODEL, revision=MODEL_REV, subfolder="vae", dtype=torch.float32
    )
    pipe = WanVACEPipeline.from_pretrained(
        VACE_MODEL,
        revision=VACE_REV,
        transformer=tr,
        vae=vae,
        text_encoder=None,
        tokenizer=None,
        dtype=torch.bfloat16,
    )
    pipe.scheduler = UniPCMultistepScheduler.from_config(
        pipe.scheduler.config, flow_shift=3.0
    )
    pipe.vae.to("cuda")
    pipe.vae.enable_tiling()
    pipe.set_progress_bar_config(disable=True)
    print(f"MODEL {VACE_MODEL} loaded in {time.time() - t0:.0f}s", flush=True)
    return pipe


def ai(files, out, log):
    import numpy as np
    import torch
    from PIL import Image
    from prod_video import NEGATIVE, encode
    from prod_gen import translate

    seconds = env_int("SECONDS", 2)
    if not 1 <= seconds <= 5:
        fail("SECONDS must be 1-5 with AI=1")
    steps = env_int("STEPS", 30)
    if not 10 <= steps <= 50:
        fail("STEPS must be 10-50")
    cfg = env_float("CFG", 5.0, 1, 10)
    seed0 = env_int("SEED", random.randrange(2**31))
    frames_n = AI_FPS * seconds + 1  # Wan wants 4k+1 frames
    asked = os.environ.get("PROMPT", "").strip()
    english = (
        translate([asked], MOTION_PROMPT)[0] if asked else DEFAULT_MOTION
    ) + KEEP_LOOK
    neg = NEGATIVE + (", " + os.environ["NEG"] if os.environ.get("NEG") else "")
    pos, negative = encode([english], neg)[0]
    pipe = load_vace()
    log.append(
        f"AI: {VACE_MODEL}@{VACE_REV[:10]}, {seconds}s ({frames_n} frames at {AI_FPS} fps), {steps} steps, CFG {cfg}"
    )
    log.append(f"prompt: {asked or '(default)'}")
    if english != asked:
        log.append(f"english: {english}")
    aspect = (os.environ.get("ASPECT", "") or "keep").strip()
    for i, f in enumerate(files):
        img = load(f)
        a = aspect
        if a == "keep" or a not in AI_SIZES:  # the nearest shape the model makes
            r = img.width / img.height
            a = min(
                AI_SIZES, key=lambda k: abs(np.log(AI_SIZES[k][0] / AI_SIZES[k][1] / r))
            )
        w, h = AI_SIZES[a]
        from prod_layout import crop_to, focus_point

        first, _ = crop_to(img, w, h, focus_point(img))
        video = [first] + [Image.new("RGB", (w, h), (128, 128, 128))] * (frames_n - 1)
        mask = [Image.new("L", (w, h), 0)] + [Image.new("L", (w, h), 255)] * (
            frames_n - 1
        )
        seed = seed0 + i
        t0 = time.time()

        def step(_pipe, k, _t, kw, t0=t0, name=f.name):
            done = k + 1
            if done % 5 == 0 and done < steps:
                left = (time.time() - t0) / done * (steps - done)
                print(
                    f"  {name}: step {done}/{steps}, about {left / 60:.0f} min to go",
                    flush=True,
                )
            return kw

        torch.cuda.reset_peak_memory_stats()
        frames = pipe(
            video=video,
            mask=mask,
            prompt_embeds=pos.to("cuda"),
            negative_prompt_embeds=negative.to("cuda"),
            width=w,
            height=h,
            num_frames=frames_n,
            num_inference_steps=steps,
            guidance_scale=cfg,
            generator=torch.Generator("cpu").manual_seed(seed),
            callback_on_step_end=step,
        ).frames[0]
        arr = (np.clip(np.asarray(frames), 0, 1) * 255).round().astype(np.uint8)
        dest = out / f"{f.stem}_ai_{seed}.mp4"
        encode_mp4(iter(arr), dest, AI_FPS)
        peak = torch.cuda.max_memory_allocated() / 2**30
        print(
            f"{dest.name}: {w}x{h}, {len(arr) / AI_FPS:.1f}s in {(time.time() - t0) / 60:.1f} min (GPU peak {peak:.1f} GB)",
            flush=True,
        )
        log.append(f"{dest.name}  {w}x{h}  seed {seed}")


def motion(src, out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(inputs(src, IMAGE), key=lambda p: p.name.lower())
    if len(files) > MAX_PICTURES:
        fail(f"{len(files)} pictures: at most {MAX_PICTURES} a job (use ONLY=)")
    log = []
    t0 = time.time()
    if os.environ.get("AI", "0") == "1":
        ai(files, out, log)
    else:
        parallax(files, out, log)
    (out / "motion.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"done: {len(files)} picture(s) in {(time.time() - t0) / 60:.1f} min")
