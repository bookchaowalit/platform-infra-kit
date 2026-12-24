"""prod-ai i2v: each pushed picture made into a short video clip (in the cloud).

The picture is the first frame; PROMPT says what moves (camera and subject). A Thai
prompt is put into English first, as for prod gen. Runs on fal.ai (prod_cloud.py):
the RTX 3050 has too little memory for a good image-to-video model.

Settings:
  PROMPT='slow push in, steam rising from the cup'   what moves; required
  SECONDS=5        5 or 10
  MODEL=kling      kling = Kling 2.5 Turbo Pro (best motion; $0.35 for 5 s,
                   $0.70 for 10 s); wan = Wan 2.2 A14B 720p (open model,
                   $0.08 per second); wan480 = the same at 480p ($0.04 per second)
  END=<picture>    a second pushed picture the clip should end on
  NEG='...'        what to keep out
  SEED=1234        wan only: the same seed gives the same clip
Output: <name>_i2v.mp4 per picture (no sound), i2v.txt with prompts and prices.
"""

import os
import pathlib
import subprocess
import sys

from prod_ai import IMAGE, env_int, inputs
from prod_cloud import Cloud, file_url, ready
from prod_gen import prompts, translate

MODELS = {
    "kling": "fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
    "wan": "fal-ai/wan/v2.2-a14b/image-to-video",
    "wan480": "fal-ai/wan/v2.2-a14b/image-to-video",
}


def price(model, seconds):
    if model == "kling":
        return 0.35 + 0.07 * (seconds - 5)
    return (0.08 if model == "wan" else 0.04) * seconds


def args_for(model, url, prompt, seconds, end_url):
    neg = os.environ.get("NEG", "").strip()
    if model == "kling":
        a = {"image_url": url, "prompt": prompt, "duration": str(seconds)}
        if end_url:
            a["tail_image_url"] = end_url
        if neg:
            a["negative_prompt"] = neg
        return a
    a = {
        "image_url": url,
        "prompt": prompt,
        "num_frames": min(161, 16 * seconds + 1),  # wan counts 16 frames a second
        "frames_per_second": 16,
        "resolution": "720p" if model == "wan" else "480p",
    }
    if end_url:
        a["end_image_url"] = end_url
    if neg:
        a["negative_prompt"] = neg
    if os.environ.get("SEED"):
        a["seed"] = env_int("SEED", 0)
    return a


def i2v(src, out):
    out = pathlib.Path(out)
    ready()  # before any slow step
    model = os.environ.get("MODEL", "kling")
    if model not in MODELS:
        sys.exit(f"MODEL must be {', '.join(MODELS)}: {model}")
    seconds = env_int("SECONDS", 5)
    if seconds not in (5, 10):
        sys.exit("SECONDS must be 5 or 10")
    end = os.environ.get("END", "").strip()
    asked = prompts(src, "prod ai i2v <project> PROMPT='slow push in'")
    if len(asked) != 1:
        sys.exit("give one PROMPT for the pictures (|| is not used here)")
    english = translate(asked)[0]
    files = [f for f in inputs(src, IMAGE) if f.name != end]
    if end and not (pathlib.Path(src) / end).is_file():
        sys.exit(f"END: no picture {end!r} in the project")
    if not files:
        sys.exit(
            f"no picture to start from besides END={end}: push the first frame too"
        )
    each = price(model, seconds)
    print(
        f"{len(files)} picture(s) x {seconds}s on {model}: about ${each * len(files):.2f}",
        flush=True,
    )
    log = [
        f"model: {MODELS[model]} ({model})  seconds: {seconds}",
        f"prompt: {asked[0]}",
    ]
    if english != asked[0]:
        log.append(f"english: {english}")
    with Cloud() as cloud:
        cloud.approve(MODELS[model], each, files[0].name, variant=model, units=seconds)
        end_url = cloud.upload(pathlib.Path(src) / end) if end else None
        for f in files:
            cloud.approve(MODELS[model], each, f.name, variant=model, units=seconds)
            url = cloud.upload(f)
            res = cloud.run(
                MODELS[model],
                args_for(model, url, english, seconds, end_url),
                each,
                f.name,
                variant=model,
                units=seconds,
            )
            dest = cloud.fetch(file_url(res, "video"), out / f"{f.stem}_i2v.mp4")
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=width,height:format=duration",
                    "-of",
                    "csv=p=0",
                    str(dest),
                ],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.split()
            print(f"{f.name} -> {dest.name} ({' '.join(probe)})", flush=True)
            log.append(
                f"  {f.name} -> {dest.name}  about ${each:.2f}  seed {res.get('seed', '-')}"
            )
        log.append(f"total: about ${cloud.spent:.2f}")
    (out / "i2v.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
