"""prod-ai video: short video clips from a text prompt (Wan2.1 1.3B, offline on the GPU).

  prod-ai video <project-folder> <out>

The prompt comes from PROMPT, or else from the .txt files in the project
folder (one prompt per line; lines starting with # are skipped), as prod gen.
A Thai prompt is put into English first by the language model prod gen uses.
Describe the subject, the place, what moves and how the camera moves. Each
clip is an MP4 named after its prompt, <words>_<seed>.mp4, 16 frames a second,
no sound; video.txt keeps the prompts, seeds and settings.

Settings (prod video <project> 'prompt' KEY=VALUE):
  PROMPT='text'     what to film; || separates several prompts
  SECONDS=2         length, 1-5 (5 s is the model's own length)
  ASPECT=16:9       16:9 (832x480), 9:16 (480x832) or 1:1 (624x624)
  COUNT=1           clips per prompt (1-4), each from its own seed
  STEPS=30          more steps: a little more detail, slower (10-50)
  CFG=5             how closely to follow the prompt (1-10)
  SEED=1234         start seed: the same seed and settings give the same clip
                    (default: a new random seed, written in video.txt)
  NEG='text'        what to keep out, added to a built-in list
  TRANSLATE=0       send a Thai prompt as it is, without translating
Model: Wan-AI/Wan2.1-T2V-1.3B (Apache 2.0, commercial use allowed), about 27 GB on
disk (the text encoder is most of it), downloaded on first use. Slow on the
6 GB RTX 3050: several minutes per second of video; queue long ones with --night.
"""

import gc
import os
import pathlib
import random
import subprocess
import sys
import time

from prod_ai import env_int
from prod_gen import env_float, prompts, slug, translate

MODEL = "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"
MODEL_REV = "0fad780a534b6463e45facd96134c9f345acfa5b"
FPS = 16
SIZES = {"16:9": (832, 480), "9:16": (480, 832), "1:1": (624, 624)}
NEGATIVE = (  # the model card's list, for Wan's usual faults
    "bright tones, overexposed, static, blurred details, subtitles, style, works, "
    "paintings, images, static, overall gray, worst quality, low quality, JPEG "
    "compression residue, ugly, incomplete, extra fingers, poorly drawn hands, poorly "
    "drawn faces, deformed, disfigured, misshapen limbs, fused fingers, still picture, "
    "messy background, three legs, many people in the background, walking backwards"
)
VIDEO_PROMPT = """Rewrite this request for a short video clip as one English prompt for the Wan text-to-video model.
Translate each Thai word faithfully: read compound words whole (แมวส้ม is an orange cat, not a golden one;
หลังคา is a roof, not a back; ริมทะเล is a seashore).
Keep every subject, action, detail, colour, place, mood, style and camera movement it asks for; add nothing
it does not ask for, except a few words on lighting and how the camera moves if it names none.
Write one or two plain sentences, at most 60 words.
Answer with the English prompt only, no quotes, no other text.

Request: {text}"""


def settings():
    seconds = env_int("SECONDS", 2)
    if not 1 <= seconds <= 5:
        sys.exit("SECONDS must be 1-5")
    aspect = os.environ.get("ASPECT", "16:9")
    if aspect not in SIZES:
        sys.exit(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    count = env_int("COUNT", 1)
    if not 1 <= count <= 4:
        sys.exit("COUNT must be 1-4")
    steps = env_int("STEPS", 30)
    if not 10 <= steps <= 50:
        sys.exit("STEPS must be 10-50")
    return {
        "frames": FPS * seconds + 1,  # Wan wants 4k+1 frames; 16 s + 1 is one
        "seconds": seconds,
        "size": SIZES[aspect],
        "count": count,
        "steps": steps,
        "cfg": env_float("CFG", 5.0, 1, 10),
        "seed": env_int("SEED", random.randrange(2**31)),
        "neg": NEGATIVE + (", " + os.environ["NEG"] if os.environ.get("NEG") else ""),
    }


def encode(english, neg):
    """Prompt embeddings from the UMT5 text encoder (4-bit, on the GPU), then
    the encoder is dropped so the video model has the GPU to itself."""
    import torch
    from diffusers import WanPipeline
    from transformers import BitsAndBytesConfig, UMT5EncoderModel

    t0 = time.time()
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    te = UMT5EncoderModel.from_pretrained(
        MODEL,
        revision=MODEL_REV,
        subfolder="text_encoder",
        quantization_config=quant,
        dtype=torch.bfloat16,
        device_map="cuda:0",
    )
    pipe = WanPipeline.from_pretrained(
        MODEL,
        revision=MODEL_REV,
        text_encoder=te,
        transformer=None,
        vae=None,
        dtype=torch.bfloat16,
    )
    out = []
    with torch.no_grad():
        for en in english:
            pos, negative = pipe.encode_prompt(
                en,
                negative_prompt=neg,
                device=torch.device("cuda"),
                dtype=torch.bfloat16,
            )
            out.append((pos.cpu(), negative.cpu()))
    del pipe, te
    gc.collect()
    torch.cuda.empty_cache()
    print(
        f"text encoder: {len(english)} prompt(s) in {time.time() - t0:.0f}s", flush=True
    )
    return out


def load_video_model():
    """The 1.3B transformer streams onto the GPU a block at a time (group
    offload), so the frames being made have the room: at 5.9 GB of the 6 GB the
    driver starts borrowing system memory and everything slows down."""
    import torch
    from diffusers import AutoencoderKLWan, WanPipeline, WanTransformer3DModel
    from diffusers.schedulers.scheduling_unipc_multistep import UniPCMultistepScheduler

    t0 = time.time()
    tr = WanTransformer3DModel.from_pretrained(
        MODEL, revision=MODEL_REV, subfolder="transformer", dtype=torch.bfloat16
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
    pipe = WanPipeline.from_pretrained(
        MODEL,
        revision=MODEL_REV,
        transformer=tr,
        vae=vae,
        text_encoder=None,
        tokenizer=None,
        dtype=torch.bfloat16,
    )
    pipe.scheduler = UniPCMultistepScheduler.from_config(
        pipe.scheduler.config, flow_shift=3.0
    )  # 3.0 for 480p, as the model card says
    pipe.vae.to("cuda")
    pipe.vae.enable_tiling()
    pipe.set_progress_bar_config(disable=True)
    print(f"MODEL {MODEL} loaded in {time.time() - t0:.0f}s", flush=True)
    return pipe


def write_mp4(frames, dest):
    import numpy as np

    arr = (np.clip(np.asarray(frames), 0, 1) * 255).round().astype(np.uint8)
    n, h, w, _ = arr.shape
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    cmd += [
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{w}x{h}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p"]
    cmd += ["-movflags", "+faststart", str(dest)]
    subprocess.run(cmd, input=arr.tobytes(), check=True)
    return n


def video(src, out):
    import torch

    out = pathlib.Path(out)
    s = settings()
    items = prompts(src, "prod video <project> 'an orange cat walking on a roof'")
    w, h = s["size"]
    total = len(items) * s["count"]
    print(
        f"settings: {len(items)} prompt(s) x {s['count']}, {w}x{h}, {s['seconds']}s "
        f"({s['frames']} frames), {s['steps']} steps, CFG {s['cfg']}, seed {s['seed']}",
        flush=True,
    )
    english = translate(items, VIDEO_PROMPT)
    embeds = encode(english, s["neg"])
    pipe = load_video_model()
    log = [
        (
            f"model: {MODEL}@{MODEL_REV[:10]}  size: {w}x{h}  length: {s['seconds']}s "
            f"({s['frames']} frames at {FPS} fps)  steps: {s['steps']}  cfg: {s['cfg']}"
        ),
        f"negative: {s['neg']}",
        "",
    ]
    made, t_all = 0, time.time()
    for asked, en, (pos, neg) in zip(items, english, embeds):
        log.append(f"prompt: {asked}")
        if en != asked:
            log.append(f"english: {en}")
        for _ in range(s["count"]):
            seed = s["seed"] + made
            t0 = time.time()

            def step(_pipe, i, _t, kw, t0=t0, made=made):
                done = i + 1
                if done % 5 == 0 and done < s["steps"]:
                    left = (time.time() - t0) / done * (s["steps"] - done)
                    print(
                        f"  [{made + 1}/{total}] step {done}/{s['steps']}, "
                        f"about {left / 60:.0f} min to go",
                        flush=True,
                    )
                return kw

            torch.cuda.reset_peak_memory_stats()
            frames = pipe(
                prompt_embeds=pos.to("cuda"),
                negative_prompt_embeds=neg.to("cuda"),
                width=w,
                height=h,
                num_frames=s["frames"],
                num_inference_steps=s["steps"],
                guidance_scale=s["cfg"],
                generator=torch.Generator("cpu").manual_seed(seed),
                callback_on_step_end=step,
            ).frames[0]
            name = f"{slug(en)}_{seed}.mp4"
            n = write_mp4(frames, out / name)
            made += 1
            peak = torch.cuda.max_memory_allocated() / 2**30
            log.append(f"  {name}  seed {seed}")
            print(
                f"[{made}/{total}] {name}: {n / FPS:.1f}s in "
                f"{(time.time() - t0) / 60:.1f} min (GPU memory peak {peak:.1f} GB)",
                flush=True,
            )
        log.append("")
    (out / "video.txt").write_text("\n".join(log), encoding="utf-8")
    print(
        f"done: {made} clip(s) in {(time.time() - t_all) / 60:.0f} min; "
        "prompts and seeds in video.txt"
    )
