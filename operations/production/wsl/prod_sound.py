"""prod-ai sound: sound effects from words, free, on the GPU (MOSS-SoundEffect
v2.0, Apache 2.0; its own venv ~/.local/share/prod/moss-sfx). The cloud
version, which can also fit sound to a video, is prod-ai sfx (fal.ai, paid).

  prod-ai sound <project-folder> <out>

Settings:
  PROMPT='..'   what to hear, Thai or English: 'a wooden door creaks open',
                'เสียงฝนตกบนหลังคาสังกะสี'; || separates several. Without it,
                each line of a pushed .txt is one sound. Thai goes through the
                clips model into English first (TRANSLATE=0 to send it as it is)
  SECONDS=5     length of each sound (1-30; 1-29 with LOOP=1); silence at the
                start and end is cut, so a short sound can come out shorter
  COUNT=2       takes of each sound to choose from (1-4), each a new seed
  LOOP=1        a sound that loops without a seam (rain, wind, a room hum):
                the end is cross-faded into the start
  SEED=n        the first take's seed (the next use n+1, n+2 ...); sfx.txt has
                the seeds used, to make a take again
  STEPS=50      denoising steps (10-100): fewer is faster, more is cleaner
  LUFS=off      loudness of each sound (-30 to -9); off: the peak is set to -1 dB
                and the sound keeps its own level, loud or soft

Output: <words>_<seed>.wav (48 kHz, mono) and .mp3 (320 kbps) per take, and
sfx.txt (the prompt, the English the model got, seed, time per take, the
licence line).
"""

import json
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

from prod_ai import measure
from prod_gen import env_float, prompts, slug, translate
from prod_sfx import SOUND_PROMPT

HOME = pathlib.Path.home()
MOSS = HOME / ".local/share/prod/moss-sfx"
RUNNER = HOME / ".local/share/prod/prod_sound_run.py"
MODEL = HOME / ".cache/prod/models/moss-soundeffect-v2"
EXAMPLE = "prod sfx <project> 'a wooden door creaks open'"
LICENCE = (
    "Made with MOSS-SoundEffect v2.0 (OpenMOSS, Apache 2.0: free to use in paid "
    "work). Listen before using: a take can miss the prompt or add a sound it did "
    "not ask for."
)


def env_int(name, default, low, high):
    return int(env_float(name, default, low, high))


def env_loudness():
    raw = os.environ.get("LUFS", "off")
    if raw == "off":
        return None
    return env_float("LUFS", -16, -30, -9)


def finish(src, dest, lufs):
    """Trim silence at both ends, set the level, write 48 kHz WAV and 320 kbps MP3."""
    trim = (
        "silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.02,"
        "areverse,silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.15,"
        "areverse"
    )
    if lufs is None:
        peak = peak_db(src, trim)
        if peak is None:
            sys.exit(f"{src.name}: the model made silence")
        gain = -1.0 - peak
        limit = ""
    else:
        now = measure(src, trim)
        if now is None:
            sys.exit(f"{src.name}: the model made silence")
        gain = lufs - now
        limit = ",aresample=192000,alimiter=limit=0.871:level=false,aresample=48000"
    chain = f"{trim},volume={gain:.2f}dB{limit}"
    if os.environ.get("LOOP") == "1":
        chain = f"volume={gain:.2f}dB{limit}"  # a loop keeps its length: no trim
    for ext, codec in (
        (".wav", ["-c:a", "pcm_s16le"]),
        (".mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
    ):
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(src),
                "-af",
                chain,
                "-ar",
                "48000",
                *codec,
                str(dest.with_suffix(ext)),
            ],
            check=True,
        )


def peak_db(path, pre):
    """Highest sample level (dBFS) of `path` after the `pre` filters, or None if silent."""
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(path),
            "-af",
            f"{pre},volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stderr
    for line in err.splitlines():
        if "max_volume:" in line:
            value = float(line.split("max_volume:")[1].split()[0])
            return None if value < -80 else value
    return None


def sound(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    asked = prompts(src, EXAMPLE)
    seconds = env_float("SECONDS", 5, 1, 30)
    count = env_int("COUNT", 2, 1, 4)
    steps = env_int("STEPS", 50, 10, 100)
    seed = env_int("SEED", random.randint(0, 2**31 - 2), 0, 2**31 - 2)
    loop = os.environ.get("LOOP") == "1"
    lufs = env_loudness()
    if loop and seconds > 29:
        sys.exit(
            "LOOP=1: SECONDS at most 29 (the model makes 1 s more to fade into the start)"
        )
    if (
        not (MOSS / ".venv/bin/python").exists()
        or not (MODEL / "model_index.json").is_file()
    ):
        sys.exit("MOSS-SoundEffect is not installed: run ai-setup")
    english = translate(asked, SOUND_PROMPT)
    sounds, names = [], set()
    for prompt, caption in zip(asked, english):
        for _ in range(count):
            s = seed + len(sounds)
            name = f"{slug(caption)}_{s}"
            if name in names:
                name += f"-{len(sounds)}"
            names.add(name)
            sounds.append(
                {
                    "name": name,
                    "prompt": prompt,
                    "caption": caption,
                    "seconds": seconds,
                    "seed": s,
                }
            )
    print(
        f"{len(sounds)} sound(s) of {seconds:g}s" + (", looping" if loop else ""),
        flush=True,
    )
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        req = pathlib.Path(tmp, "request.json")
        req.write_text(
            json.dumps(
                {
                    "out": tmp,
                    "model": str(MODEL),
                    "steps": steps,
                    "loop": loop,
                    "sounds": sounds,
                }
            ),
            encoding="utf-8",
        )
        env = {
            k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"
        }  # its own CUDA wheels
        env["HF_HUB_OFFLINE"] = "1"  # the model is fetched by ai-setup, pinned
        subprocess.run(
            [str(MOSS / ".venv/bin/python"), str(RUNNER), str(req)],
            check=True,
            env=env,
            cwd=tmp,
        )
        took = {
            d["name"]: d["took"]
            for d in json.loads(pathlib.Path(tmp, "result.json").read_text())
        }
        log = [
            f"prod sfx: {len(sounds)} sound(s), {seconds:g}s each, {steps} steps"
            + (", looping" if loop else ""),
            "",
        ]
        last = None
        for t in sounds:
            finish(
                pathlib.Path(tmp, f"{t['name']}.wav"), out / f"{t['name']}.wav", lufs
            )
            if t["prompt"] != last:
                log.append(
                    t["prompt"]
                    + (f"  ->  {t['caption']}" if t["caption"] != t["prompt"] else "")
                )
                last = t["prompt"]
            log.append(
                f"  {t['name']}.wav / .mp3  seed {t['seed']}, {took[t['name']]:.0f}s to make"
            )
        log += ["", LICENCE]
        (out / "sfx.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    shutil.rmtree(out / "__pycache__", ignore_errors=True)
    print(
        f"done: {len(sounds)} sound(s); listen first, then use them (sfx.txt has the seeds)"
    )
