"""prod-ai gen: new pictures from a text prompt (Stable Diffusion XL, offline on the GPU).

  prod-ai gen <project-folder> <out>

The prompt comes from PROMPT, or else from the .txt files in the project
folder (one prompt per line; lines starting with # are skipped). A Thai prompt
is put into English first by the small language model prod ai clips uses
(Qwen3-4B, 4-bit), since SDXL understands English best; both are kept in
gen.txt. Colours and Thai things the small model gets wrong (สีส้ม, โคมลอย,
ตุ๊กตุ๊ก, ส้มตำ ...) are handed to it with their English from GLOSSARY. Each picture is a PNG named after its prompt, <words>_<seed>.png,
with the prompt, seed and settings stored in the file too.

Settings (prod gen <project> 'prompt' KEY=VALUE):
  PROMPT='text'     what to draw; || separates several prompts
  COUNT=4           pictures per prompt (1-8), each from its own seed
  ASPECT=1:1        1:1 (1024x1024), 16:9, 9:16, 4:5, 3:2, 2:3, 21:9
  STEPS=30          more steps: a little more detail, slower (10-60)
  CFG=6.5           how closely to follow the prompt (1-15)
  SEED=1234         start seed: the same seed and settings give the same picture
                    (default: a new random seed, written in gen.txt)
  NEG='text'        what to keep out, added to a built-in list (blurry, text ...)
  TRANSLATE=0       send a Thai prompt as it is, without translating
  LORA=<name>       draw with a LoRA from ~/art/loras (prod ai lora): one trained
                    at home (LOCAL=1, SDXL) draws here, free, its word put in front
                    of the prompt; STRENGTH=1 (0.3-1.5). One trained on fal.ai
                    (FLUX) draws on fal.ai (prod_lora.py)
Model: stabilityai/stable-diffusion-xl-base-1.0 (CreativeML OpenRAIL++-M: commercial
use allowed, with its use restrictions) and the fp16-fix VAE (MIT); about 7 GB,
downloaded on first use. About 2 minutes per picture at 30 steps on the RTX 3050.
"""

import gc
import os
import pathlib
import random
import re
import sys
import time

from prod_ai import env_int

MODEL = "stabilityai/stable-diffusion-xl-base-1.0"
MODEL_REV = "462165984030d82259a11f4367a4eed129e94a7b"
VAE = "madebyollin/sdxl-vae-fp16-fix"  # the original VAE makes black images in fp16
VAE_REV = "207b116dae70ace3637169f1ddd2434b91b3a8cd"
SIZES = {  # SDXL's training sizes, about one megapixel each
    "1:1": (1024, 1024),
    "16:9": (1344, 768),
    "9:16": (768, 1344),
    "4:5": (896, 1152),
    "3:2": (1216, 832),
    "2:3": (832, 1216),
    "21:9": (1536, 640),
}
NEGATIVE = (
    "blurry, low quality, lowres, jpeg artifacts, deformed, disfigured, bad anatomy, "
    "extra fingers, extra limbs, watermark, signature, text, logo"
)
THAI = re.compile(r"[฀-๿]")
TRANSLATE_PROMPT = """Rewrite this request for a picture as one English prompt for the Stable Diffusion XL image model.
Translate each Thai word faithfully and keep its exact meaning; do not swap a thing for another.
Keep every subject, detail, colour, place, mood and style it asks for; add nothing it does not ask for,
except a few words on lighting and quality if it names none. Write comma-separated phrases, at most 60 words.
Answer with the English prompt only, no quotes, no other text.

Request: {text}"""
# English for words the small model got wrong in tests (an example in the
# instructions instead, "แมวส้ม is an orange cat", put cats in pictures that
# had none). Colours count as a whole word, with or without สี; the others
# wherever they appear in the text.
COLOURS = {
    "แดง": "red",
    "ส้ม": "orange",
    "เหลือง": "yellow",
    "เขียว": "green",
    "ฟ้า": "light blue",
    "น้ำเงิน": "dark blue",
    "กรมท่า": "navy blue",
    "ม่วง": "purple",
    "ชมพู": "pink",
    "ขาว": "white",
    "ดำ": "black",
    "เทา": "gray",
    "น้ำตาล": "brown",
    "ครีม": "cream",
    "ทอง": "gold",
    "เงิน": "silver",
}
GLOSSARY = {
    "โคมลอย": "floating sky lanterns",
    "ตุ๊กตุ๊ก": "tuk-tuk (Thai three-wheeled taxi)",
    "สองแถว": "songthaew (pickup-truck taxi)",
    "เรือหางยาว": "long-tail boat",
    "ตลาดน้ำ": "floating market",
    "ลอยกระทง": "Loy Krathong festival",
    "กระทง": "krathong (floating banana-leaf basket with candles)",
    "สงกรานต์": "Songkran water festival",
    "ชุดไทย": "traditional Thai dress",
    "มวยไทย": "Muay Thai",
    "บ้านทรงไทย": "traditional Thai wooden house",
    "ศาลา": "sala (open Thai pavilion)",
    "พระธาตุ": "stupa",
    "เจดีย์": "chedi (stupa)",
    "ดอย": "mountain",
    "ทะเลหมอก": "sea of mist",
    "ข้าวมันไก่": "Hainanese chicken rice",
    "ส้มตำ": "som tam (green papaya salad)",
    "ปลาร้า": "fermented fish",
    "ผัดไทย": "pad thai",
    "ต้มยำ": "tom yum soup",
    "ข้าวเหนียวมะม่วง": "mango sticky rice",
    "ก๋วยเตี๋ยว": "Thai noodle soup",
    "ชานชาลา": "railway platform",
    "เสื้อโค้ท": "long overcoat",
    "เสื้อโค้ต": "long overcoat",
    "ครก": "mortar (for pounding)",
    "กาน้ำชา": "teapot",
    "กาน้ำ": "kettle",
    "หินอ่อน": "marble",
    "เคาน์เตอร์": "counter",
    # sound words, for prod ai sfx (none is part of a longer everyday word)
    "เอี๊ยด": "creak",
    "กริ๊ง": "ring (of a bell)",
    "ตุ้บ": "thud",
    "เปรี้ยง": "thunderclap",
}


def glossary(text):
    """The GLOSSARY and COLOURS entries in a Thai text, as 'th = en; ...'."""
    from pythainlp.tokenize import word_tokenize

    hits = {k: v for k, v in GLOSSARY.items() if k in text}
    for w in word_tokenize(text, engine="newmm"):
        w = w.strip()
        key = w[2:] if w.startswith("สี") and w[2:] in COLOURS else w
        if key in COLOURS:
            hits[w] = COLOURS[key]
    return "; ".join(f"{k} = {v}" for k, v in hits.items())


def with_glossary(template, text):
    """The template with a line of word meanings before its last part."""
    words = glossary(text)
    if not words:
        return template
    head, sep, tail = template.rpartition("\n\n")
    if not sep:
        return template
    words = words.replace("{", "(").replace("}", ")")
    return f"{head}\n\nSome of its Thai words mean: {words}{sep}{tail}"


def env_float(name, default, low, high):
    raw = os.environ.get(name, "")
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"{name} must be a number: {raw}")
    if not low <= value <= high:
        sys.exit(f"{name} must be between {low} and {high}: {raw}")
    return value


def prompts(src, example="prod gen <project> 'a red bicycle on a beach'"):
    raw = os.environ.get("PROMPT", "").strip()
    if raw:
        items = raw.split("||")
    else:
        src = pathlib.Path(src)
        files = [src] if src.is_file() else sorted(src.glob("*.txt"))
        files = [f for f in files if not f.name.startswith((".", "_"))]
        if not files:
            sys.exit(
                f"no prompt: give one ({example})"
                " or push a .txt file with one prompt per line"
            )
        items = [
            line
            for f in files
            for line in f.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("#")
        ]
    items = [" ".join(p.split()) for p in items if p.strip()]
    if not items:
        sys.exit("the prompt is empty")
    if len(items) > 20:
        sys.exit(f"{len(items)} prompts: at most 20 per job")
    return items


def translate(items, template=TRANSLATE_PROMPT):
    """English for each prompt; Thai ones go through the language model."""
    if os.environ.get("TRANSLATE", "1") == "0" or not any(
        THAI.search(p) for p in items
    ):
        return list(items)
    import torch

    from prod_clips import ask, load_llm

    gpu = gpu_turn()
    tok, model = load_llm()
    out = []
    for p in items:
        if not THAI.search(p):
            out.append(p)
            continue
        prompt = with_glossary(template, p).format(text=p)
        en = " ".join(ask(tok, model, prompt).split()).strip("\"' ")
        if not en or THAI.search(en):
            sys.exit(
                f"could not put the prompt into English: {p}\n  (answer: {en!r}; write it in English or use TRANSLATE=0)"
            )
        print(f"PROMPT {p}\n  -> {en}", flush=True)
        out.append(en)
    del model, tok
    gc.collect()
    torch.cuda.empty_cache()  # room for the picture or video model
    if gpu is not None:
        gpu.close()  # a cloud job gives the GPU back
    return out


def gpu_turn():
    """A cloud job (GPU=0) did not wait for the GPU: take it just for the language
    model. Other jobs already hold their turn (prod-run's lock)."""
    if os.environ.get("GPU") != "0":
        return None
    import fcntl

    lock = open(pathlib.Path("~/.cache/prod/gpu.lock").expanduser(), "a")  # noqa: SIM115 - held until translate() is done
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(
            "waiting for the GPU to put the Thai prompt into English"
            " (an English prompt does not wait)",
            flush=True,
        )
        fcntl.flock(lock, fcntl.LOCK_EX)
    return lock


def load_pipeline():
    import torch
    from diffusers import (
        AutoencoderKL,
        DPMSolverMultistepScheduler,
        StableDiffusionXLPipeline,
    )
    from diffusers.utils import logging as diffusers_logging
    from huggingface_hub.utils import logging as hub_logging

    hub_logging.set_verbosity_error()  # public models: no sign-in notice
    diffusers_logging.disable_progress_bar()
    t0 = time.time()
    vae = AutoencoderKL.from_pretrained(VAE, revision=VAE_REV, dtype=torch.float16)
    pipe = StableDiffusionXLPipeline.from_pretrained(
        MODEL,
        revision=MODEL_REV,
        vae=vae,
        dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
    )
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config, use_karras_sigmas=True
    )  # DPM++ 2M Karras: sharp in 25-30 steps
    pipe.enable_model_cpu_offload()  # one part on the 6 GB GPU at a time
    pipe.vae.enable_tiling()  # decode in tiles: wide pictures fit too
    pipe.set_progress_bar_config(disable=True)
    print(f"MODEL {MODEL} loaded in {time.time() - t0:.0f}s", flush=True)
    return pipe


def slug(text):
    words = re.findall(r"[a-z0-9]+", text.lower())[:5]
    return "-".join(words) or "image"


def gen(src, out):
    if os.environ.get("LORA", "").strip():
        from prod_lora import draw, entry, local

        if not local(entry()[2]):  # trained on fal.ai: FLUX, drawn there
            return draw(src, out)
    import torch
    from PIL.PngImagePlugin import PngInfo

    out = pathlib.Path(out)
    items = prompts(src)
    count = env_int("COUNT", 4)
    if not 1 <= count <= 8:
        sys.exit("COUNT must be 1-8")
    aspect = os.environ.get("ASPECT", "1:1")
    if aspect not in SIZES:
        sys.exit(f"ASPECT must be one of {', '.join(SIZES)}: {aspect}")
    w, h = SIZES[aspect]
    steps = env_int("STEPS", 30)
    if not 10 <= steps <= 60:
        sys.exit("STEPS must be 10-60")
    cfg = env_float("CFG", 6.5, 1, 15)
    seed = env_int("SEED", random.randrange(2**31))
    neg = NEGATIVE + (", " + os.environ["NEG"] if os.environ.get("NEG") else "")
    print(
        f"settings: {len(items)} prompt(s) x {count}, {w}x{h}, {steps} steps, CFG {cfg}, seed {seed}",
        flush=True,
    )

    english = translate(items)
    pipe = load_pipeline()
    from prod_lora import attach

    label, english = attach(pipe, english)
    model = MODEL + label
    log = [
        f"model: {model}@{MODEL_REV[:10]}  size: {w}x{h}  steps: {steps}  cfg: {cfg}",
        f"negative: {neg}",
        "",
    ]
    made = 0
    t_all = time.time()
    for asked, en in zip(items, english):
        log.append(f"prompt: {asked}")
        if en != asked:
            log.append(f"english: {en}")
        for i in range(count):
            s = seed + made
            t0 = time.time()
            image = pipe(
                prompt=en,
                negative_prompt=neg,
                width=w,
                height=h,
                num_inference_steps=steps,
                guidance_scale=cfg,
                generator=torch.Generator("cpu").manual_seed(s),
            ).images[0]
            name = f"{slug(en)}_{s}.png"
            meta = PngInfo()
            meta.add_text("prompt", en)
            if en != asked:
                meta.add_itxt("prompt_original", asked)
            meta.add_text("negative", neg)
            meta.add_text(
                "settings",
                f"model={model} seed={s} size={w}x{h} steps={steps} cfg={cfg}",
            )
            image.save(out / name, pnginfo=meta)
            made += 1
            log.append(f"  {name}  seed {s}")
            print(
                f"[{made}/{len(items) * count}] {name} in {time.time() - t0:.0f}s",
                flush=True,
            )
        log.append("")
    (out / "gen.txt").write_text("\n".join(log), encoding="utf-8")
    print(
        f"done: {made} picture(s) in {time.time() - t_all:.0f}s; prompts and seeds in gen.txt"
    )
