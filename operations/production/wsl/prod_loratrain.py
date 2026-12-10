"""prod-ai lora LOCAL=1: teach SDXL a product, a person or a look, free, on the
home GPU (kohya-ss sd-scripts, Apache 2.0; its own venv ~/.local/share/prod/sd-scripts).

Push 6-60 pictures of one thing (a product from several sides, a face, a
character) or pictures in one style, and give it a NAME. Each picture gets a
caption from a small vision model (Qwen3-VL-2B, Apache 2.0) unless a .txt with
the same name is pushed next to it. The LoRA is kept in ~/art/loras/<NAME>/
(with the cloud ones) and a copy goes with the job; the job also draws four
test pictures with it. Then:
  prod gen <project> 'BOTO on a beach at sunset' LORA=<NAME>
draws with it on the GPU, free (SDXL; LoRAs made on fal.ai draw on fal.ai).

Settings:
  NAME=mybottle  letters, digits and - (required); REPLACE=1 overwrites one
  STYLE=1        the pictures share a look to learn, not one thing
  WORD=BOTO      the word that calls it up in prompts (default: NAME in capitals)
  STEPS=1200     training steps (300-4000): more learns more detail, and can
                 copy the pictures too closely
  RANK=16        size of the LoRA (4-64): larger holds more, makes a larger file
  LR=0.0002      learning rate (0.00001-0.001): lower learns more gently
  RES=768        training size: 768 takes about 2 s a step on the 6 GB RTX 3050
                 (600 steps in 20 minutes); 1024 does not fit in its memory and
                 is about 8 times slower (a night job)
  CAPTION=0      no captions: every picture is just the WORD
"""

import datetime as dt
import gc
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

from prod_ai import IMAGE, env_int, inputs
from prod_lora import LIBRARY, _name

HOME = pathlib.Path.home()
KOHYA = HOME / ".local/share/prod/sd-scripts"
TOKENIZERS = HOME / ".cache/prod/models/sdxl-tokenizers"
TRAIN_BASE = HOME / ".cache/prod/models/sdxl-train"  # links into the SDXL prod gen uses
CAPTIONER = "Qwen/Qwen3-VL-2B-Instruct"
CAPTIONER_REV = "89644892e4d85e24eaac8bacfd4f463576704203"
ASK_THING = """Describe the setting of this picture in one short sentence of at most 20 words:
the background, the surface and the light. Do not describe the main object itself."""
ASK_STYLE = """Say what this picture shows in one short sentence of at most 20 words:
the people, animals or things, what they do and where. Do not mention the art style,
the medium, the colours or the technique."""
WORDS = 20  # a caption longer than this is cut: the small model does not always stop
SAMPLES_THING = [
    "{w} on a wooden table in a sunny kitchen",
    "{w} on a sandy beach at sunset",
    "{w} on a city street at night, neon lights",
    "{w} in a green forest, morning mist",
]
SAMPLES_STYLE = [
    "{w} style, a cat sitting on a windowsill",
    "{w} style, a busy market street",
    "{w} style, a lighthouse by the sea",
    "{w} style, a portrait of an old fisherman",
]


def snapshot(repo, rev):
    """The folder of a model in the Hugging Face cache. Not snapshot_download:
    SDXL is cached with its fp16 weights only, which it counts as incomplete."""
    from huggingface_hub import constants

    path = pathlib.Path(
        constants.HF_HUB_CACHE, f"models--{repo.replace('/', '--')}", "snapshots", rev
    )
    if not any((path / f).is_file() for f in ("model_index.json", "config.json")):
        sys.exit(f"{repo} is not downloaded: run ai-setup")
    return path


def train_base():
    """SDXL as sd-scripts wants it, made of links to the files prod gen uses: it
    loads full-precision names, so the fp16 files are linked under those names
    (they load fine as fp32) and under their own, and the fp16-fix VAE is the
    VAE. No new download."""
    from prod_gen import MODEL, MODEL_REV, VAE, VAE_REV

    sdxl, vae = snapshot(MODEL, MODEL_REV), snapshot(VAE, VAE_REV)
    links = {
        "model_index.json": sdxl / "model_index.json",
        "scheduler": sdxl / "scheduler",
        "tokenizer": sdxl / "tokenizer",
        "tokenizer_2": sdxl / "tokenizer_2",
        "vae/config.json": vae / "config.json",
        "vae/diffusion_pytorch_model.safetensors": vae
        / "diffusion_pytorch_model.safetensors",
        "unet/config.json": sdxl / "unet/config.json",
        "unet/diffusion_pytorch_model.safetensors": sdxl
        / "unet/diffusion_pytorch_model.fp16.safetensors",
    }
    for enc in ("text_encoder", "text_encoder_2"):
        links[f"{enc}/config.json"] = sdxl / enc / "config.json"
        links[f"{enc}/model.safetensors"] = sdxl / enc / "model.fp16.safetensors"
    for name in [
        n for n in links if n.endswith(".safetensors")
    ]:  # it asks for fp16 too
        links[name.replace(".safetensors", ".fp16.safetensors")] = links[name]
    for name, target in links.items():
        if not target.exists():
            sys.exit(f"SDXL file missing: {target}; run prod gen once or ai-setup")
        link = TRAIN_BASE / name
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.is_symlink() and link.resolve() == target.resolve():
            continue
        link.unlink(missing_ok=True)
        link.symlink_to(target.resolve(), target_is_directory=target.is_dir())
    for d in ("tokenizer", "tokenizer_2"):  # sd-scripts' own names for them
        cache = TOKENIZERS / ("openai_clip-vit-large-patch14" if d == "tokenizer"
                              else "laion_CLIP-ViT-bigG-14-laion2B-39B-b160k")  # fmt: skip
        if not cache.is_dir():
            shutil.copytree(sdxl / d, cache)
    return TRAIN_BASE


def captions(pics, word, style):
    """{picture: caption}: a pushed .txt wins; else Qwen3-VL describes it."""
    import torch
    from PIL import Image, ImageOps
    from transformers import AutoModelForImageTextToText, AutoProcessor

    caps, todo = {}, []
    for p in pics:
        txt = p.with_suffix(".txt")
        if txt.is_file() and txt.read_text(encoding="utf-8").strip():
            cap = " ".join(txt.read_text(encoding="utf-8").split())
            caps[p] = cap if word.lower() in cap.lower() else f"{word}, {cap}"
        elif os.environ.get("CAPTION", "1") == "0":
            caps[p] = f"{word} style" if style else word
        else:
            todo.append(p)
    if not todo:
        return caps
    t0 = time.time()
    path = snapshot(CAPTIONER, CAPTIONER_REV)
    proc = AutoProcessor.from_pretrained(path)
    model = AutoModelForImageTextToText.from_pretrained(
        path, dtype=torch.bfloat16, device_map="cuda"
    ).eval()
    ask = ASK_STYLE if style else ASK_THING
    for p in todo:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((768, 768))
        msgs = [{"role": "user", "content": [{"type": "image", "image": im},
                                             {"type": "text", "text": ask}]}]  # fmt: skip
        batch = proc.apply_chat_template(
            msgs, tokenize=True, add_generation_prompt=True, return_dict=True,
            return_tensors="pt",
        ).to(model.device)  # fmt: skip
        with torch.no_grad():
            got = model.generate(**batch, max_new_tokens=60, do_sample=False)
        text = proc.batch_decode(
            got[:, batch["input_ids"].shape[1] :], skip_special_tokens=True
        )[0]
        text = " ".join(text.split()[:WORDS]).strip("\"'.,; ")
        text = text[:1].lower() + text[1:]
        if style:
            caps[p] = f"{word} style, {text}"
        else:
            text = re.sub(
                r"\bthe (main )?(object|subject)\b", word, text, flags=re.IGNORECASE
            )
            caps[p] = text if word in text else f"{word}, {text}"
        print(f"caption {p.name}: {caps[p]}", flush=True)
    del model, proc
    gc.collect()
    torch.cuda.empty_cache()
    print(f"{len(todo)} caption(s) in {time.time() - t0:.0f}s", flush=True)
    return caps


def dataset(pics, caps, word, tmp):
    """sd-scripts folder layout: <tmp>/img/1_<word>/ with each picture (long
    side at most 1536, EXIF turned) and its caption .txt."""
    from PIL import Image, ImageOps

    folder = tmp / "img" / f"1_{re.sub(r'[^A-Za-z0-9]', '', word) or 'x'}"
    folder.mkdir(parents=True)
    for i, p in enumerate(pics):
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                flat = Image.new("RGB", im.size, (255, 255, 255))
                flat.paste(im, mask=im.getchannel("A"))
                im = flat
            im = im.convert("RGB")
            im.thumbnail((1536, 1536))
            im.save(folder / f"{i:03d}.png")
        (folder / f"{i:03d}.txt").write_text(caps[p], encoding="utf-8")
    return folder.parent


def run_training(data, name, steps, rank, res, lr, seed, tmp):
    base = train_base()
    args = [
        str(KOHYA / ".venv/bin/python"), "sdxl_train_network.py",
        "--pretrained_model_name_or_path", str(base),
        "--tokenizer_cache_dir", str(TOKENIZERS),
        "--train_data_dir", str(data), "--caption_extension", ".txt",
        "--resolution", f"{res},{res}", "--enable_bucket",
        "--min_bucket_reso", "512", "--max_bucket_reso", str(res + 512 if res < 1024 else 1536),
        "--network_module", "networks.lora", "--network_dim", str(rank),
        "--network_alpha", str(rank), "--network_train_unet_only",
        "--cache_latents", "--cache_text_encoder_outputs",
        # the 6 GB RTX 3050: the UNet's weights in fp8, activations recomputed
        "--fp8_base", "--gradient_checkpointing", "--sdpa",
        "--mixed_precision", "fp16", "--save_precision", "fp16", "--no_half_vae",
        "--optimizer_type", "AdamW8bit", "--learning_rate", str(lr),
        "--lr_scheduler", "cosine", "--max_train_steps", str(steps),
        "--train_batch_size", "1", "--seed", str(seed),
        "--max_data_loader_n_workers", "0", "--console_log_simple",
        "--output_dir", str(tmp / "out"), "--output_name", name,
        "--save_model_as", "safetensors",
    ]  # fmt: skip
    env = {
        k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"
    }  # its own CUDA wheels
    env["HF_HUB_OFFLINE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    t0 = time.time()
    last = 0.0
    with subprocess.Popen(
        args, cwd=KOHYA, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1,
    ) as proc:  # fmt: skip
        tail = []
        buf = ""
        while True:
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch not in "\r\n":
                buf += ch
                continue
            line, buf = buf.strip(), ""
            if not line:
                continue
            tail = (tail + [line])[-40:]
            m = re.search(r"steps:\s+\d+%.*?\|\s*(\d+)/(\d+)", line)
            if m:  # a progress line: print one every 30 s
                if time.time() - last > 30 or m.group(1) == m.group(2):
                    last = time.time()
                    print(
                        f"training {m.group(1)}/{m.group(2)} ({time.time() - t0:.0f}s)",
                        flush=True,
                    )
            elif re.search(r"error|Error|Traceback|out of memory", line):
                print(line, flush=True)
    if proc.returncode:
        print("\n".join(tail), flush=True)
        sys.exit(f"training stopped (exit {proc.returncode})")
    weights = tmp / "out" / f"{name}.safetensors"
    if not weights.is_file():
        sys.exit("training finished without a LoRA file")
    return weights, time.time() - t0


def samples(name, word, style, out):
    """Four test pictures with the LoRA, and a 2x2 sheet of them."""
    import torch
    from PIL import Image

    from prod_gen import NEGATIVE, load_pipeline

    pipe = load_pipeline()
    pipe.load_lora_weights(
        str(LIBRARY / name), weight_name="lora.safetensors", adapter_name=name
    )
    pics = []
    for i, prompt in enumerate(SAMPLES_STYLE if style else SAMPLES_THING):
        prompt = prompt.format(w=word)
        image = pipe(
            prompt=prompt, negative_prompt=NEGATIVE, width=1024, height=1024,
            num_inference_steps=30, guidance_scale=6.5,
            generator=torch.Generator("cpu").manual_seed(1000 + i),
        ).images[0]  # fmt: skip
        image.save(out / f"test_{i + 1}.png")
        pics.append(image)
        print(f"test picture {i + 1}/4: {prompt}", flush=True)
    sheet = Image.new("RGB", (1024, 1024))
    for i, im in enumerate(pics):
        sheet.paste(im.resize((512, 512)), ((i % 2) * 512, (i // 2) * 512))
    sheet.save(out / "test.jpg", quality=90)


def train(src, out):
    out = pathlib.Path(out)
    name = _name()
    style = os.environ.get("STYLE", "0") == "1"
    word = os.environ.get("WORD", "").strip() or name.upper().replace("-", "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{1,29}", word):
        sys.exit("WORD: 2-30 letters, digits or -")
    steps = env_int("STEPS", 1200)
    if not 300 <= steps <= 4000:
        sys.exit("STEPS must be 300-4000")
    rank = env_int("RANK", 16, {4, 8, 16, 32, 64})
    res = env_int("RES", 768, {768, 1024})
    from prod_gen import env_float

    lr = env_float("LR", 2e-4, 1e-5, 1e-3)
    seed = env_int("SEED", random.randrange(2**31))
    pics = inputs(src, IMAGE)
    if len(pics) < 4:
        sys.exit(f"{len(pics)} picture(s): push at least 4 (10-20 is better)")
    if len(pics) > 60:
        sys.exit(f"{len(pics)} pictures: at most 60")
    dest = LIBRARY / name
    if dest.exists() and os.environ.get("REPLACE") != "1":
        sys.exit(f"a LoRA named {name} exists; pick another NAME or add REPLACE=1")
    if not (KOHYA / ".venv/bin/python").exists():
        sys.exit("sd-scripts is not installed: run ai-setup")
    print(
        f"LoRA {name}: {len(pics)} pictures, {'style' if style else 'one thing'}, word {word}, "
        f"{steps} steps, rank {rank}, {res}px",
        flush=True,
    )
    caps = captions(pics, word, style)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp = pathlib.Path(tmp)
        data = dataset(pics, caps, word, tmp)
        weights, took = run_training(data, name, steps, rank, res, lr, seed, tmp)
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        shutil.copy2(weights, dest / "lora.safetensors")
    shutil.copy2(dest / "lora.safetensors", out / f"{name}.safetensors")
    info = {
        "name": name,
        "word": word,
        "style": style,
        "steps": steps,
        "rank": rank,
        "resolution": res,
        "learning_rate": lr,
        "seed": seed,
        "base": "SDXL 1.0",
        "trainer": "kohya-ss sd-scripts v0.13.1 (on WSL)",
        "pictures": [p.name for p in pics],
        "captions": {p.name: caps[p] for p in pics},
        "trained": dt.datetime.now().isoformat(timespec="seconds"),
        "minutes": round(took / 60, 1),
        "cost_usd": 0,
    }
    (dest / "info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False))
    size = (dest / "lora.safetensors").stat().st_size / 1e6
    lines = [
        (
            f"LoRA {name}: {len(pics)} pictures, {steps} steps, rank {rank}, {res}px, "
            f"word {word}, {took / 60:.0f} min on the GPU, free"
        ),
        f"kept in {dest} ({size:.0f} MB); base SDXL 1.0",
        f"use: prod gen <project> '{word}{' style,' if style else ''} ...' LORA={name}",
        "test.jpg: four test pictures drawn with it",
        "",
        "captions:",
        *(f"  {p.name}: {caps[p]}" for p in pics),
    ]
    (out / "lora.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        samples(name, word, style, out)
    except Exception as e:  # noqa: BLE001 - the LoRA is kept; only the check is missing
        print(
            f"test pictures failed ({e}); the LoRA is kept: try prod gen ... LORA={name}"
        )
    print(
        f"LoRA {name} ready in {took / 60:.0f} min ({size:.0f} MB) -> {dest}\n"
        f"  use it: prod gen <project> '{word} on a beach' LORA={name}",
        flush=True,
    )
