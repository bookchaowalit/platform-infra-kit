"""prod-ai compose: new music from a description, Thai or English (ACE-Step
1.5, MIT licence, on the GPU; its own venv ~/.local/share/prod/acestep).

  prod-ai compose <project-folder> <out>

Settings:
  PROMPT='text'    the music: style, mood, instruments, tempo, e.g. 'calm
                   lo-fi piano for a cooking video' or 'เพลงสนุก ๆ กลองชุด
                   กีตาร์ไฟฟ้า'; || separates several (each gets COUNT tracks).
                   Thai goes through the clips model into English first
                   (TRANSLATE=0 to send it as it is)
  SECONDS=60       length of each track (10-600)
  COUNT=2          tracks per prompt, each a different take (1-8)
  LYRICS=song.txt  a lyrics file pushed into the project: the track is sung
                   (sections like [Verse] [Chorus] on their own lines help);
                   without it the music is instrumental. Sung takes also run
                   the 0.6B planning model: 30 s to 2 min per 30 s take
  VOCALS=th        language of the lyrics (th, en, ja, zh ...); default:
                   th when the lyrics have Thai letters, else en
  BPM=96           tempo (30-300); KEY='A minor' a key; both chosen by the
                   model when left out
  SEED=n           the first take's seed (the next takes use n+1, n+2 ...);
                   the seeds used are in compose.txt to make a take again
  LUFS=-14         loudness of the result (off: as the model makes it)
  ADD=1            also put the tracks in the music library (prod music),
                   tagged by CLAP, so prod ai music MOOD= can pick them

Output: <name>_<seed>.wav (48 kHz) and .mp3 (320 kbps) per take, and
compose.txt (the prompt, the English the model got, seed, tempo, key, time
per take, the licence line).
"""

import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

from prod_ai import env_lufs, measure
from prod_gen import THAI, env_float, slug, translate

HOME = pathlib.Path.home()
ACE = HOME / ".local/share/prod/acestep"
RUNNER = HOME / ".local/share/prod/prod_compose_run.py"
CHECKPOINTS = HOME / ".cache/prod/models/acestep"
LICENCE = (
    "Made with ACE-Step 1.5 (turbo, MIT licence; its model card says the music may be "
    "used commercially). Listen before publishing: if a take sounds like a song you "
    "know, do not use it."
)
TRANSLATE_PROMPT = """Rewrite this request for music as one English description for the ACE-Step music model.
Translate each Thai word faithfully. Keep the genre, mood, instruments, tempo, era and use it asks for;
add nothing it does not ask for, except the genre and two or three instruments if it names none.
Write comma-separated phrases, at most 40 words. Answer with the English description only, no quotes, no other text.

Request: {text}"""


def env_int(name, default, low, high):
    return int(env_float(name, default, low, high))


def lyrics(src):
    """(text, language) from LYRICS=<file in the project>, or ('', '')."""
    name = os.environ.get("LYRICS", "").strip()
    if not name:
        return "", ""
    path = (src if src.is_dir() else src.parent) / name
    if "/" in name or not path.is_file():
        sys.exit(f"LYRICS={name}: push the lyrics file into the project first")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        sys.exit(f"LYRICS={name}: the file is empty")
    if len(text) > 4000:
        sys.exit(f"LYRICS={name}: {len(text)} characters; at most 4000")
    lang = os.environ.get("VOCALS", "").strip().lower() or (
        "th" if THAI.search(text) else "en"
    )
    if not lang.isalpha() or len(lang) != 2:
        sys.exit(f"VOCALS={lang}: a two-letter language code (th, en, ja, zh ...)")
    return text, lang


def seconds_after(src, chain):
    """Length of `src` after the `chain` filters."""
    err = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(src),
            "-af",
            chain,
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stderr
    stamps = re.findall(r"time=(\d+):(\d+):([\d.]+)", err)
    if not stamps:
        return 0.0
    h, m, s = stamps[-1]
    return int(h) * 3600 + int(m) * 60 + float(s)


def level(src, dest, lufs):
    """Gain to the loudness wanted, peaks held under -1 dBTP; 48 kHz WAV and
    320 kbps MP3."""
    gain = 0.0
    if lufs is not None:
        now = measure(src, "")
        if now is None:
            sys.exit(f"{src.name}: the model made silence")
        gain = lufs - now
    # the model often leaves a second or two of silence at the end: cut it, with a short fade
    trim = "areverse,silenceremove=start_periods=1:start_threshold=-60dB:start_silence=0.2,areverse"
    chain = f"{trim},volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.871:level=false,aresample=48000,afade=t=out:st=0:d=0"
    end = seconds_after(src, trim)
    if end > 1:
        chain = chain.replace(
            "afade=t=out:st=0:d=0", f"afade=t=out:st={end - 0.3:.2f}:d=0.3"
        )
    else:
        chain = chain.replace(",afade=t=out:st=0:d=0", "")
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


def compose(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    raw = os.environ.get("PROMPT", "").strip()
    if not raw:
        sys.exit("no prompt: prod compose <project> 'calm lo-fi piano, soft drums'")
    items = [" ".join(p.split()) for p in raw.split("||") if p.strip()]
    if len(items) > 8:
        sys.exit(f"{len(items)} prompts: at most 8 per job")
    seconds = env_int("SECONDS", 60, 10, 600)
    count = env_int("COUNT", 2, 1, 8)
    bpm = env_int("BPM", 0, 30, 300) if os.environ.get("BPM") else None
    key = os.environ.get("KEY", "").strip()
    lufs = env_lufs()
    seed = env_int("SEED", random.randint(0, 2**31 - 2), 0, 2**31 - 2)
    words, lang = lyrics(src)
    if (
        not (ACE / ".venv/bin/python").exists()
        or not (CHECKPOINTS / "acestep-v15-turbo").is_dir()
    ):
        sys.exit("ACE-Step is not installed: run ai-setup")
    english = translate(items, TRANSLATE_PROMPT)
    tracks, names = [], set()
    for prompt, caption in zip(items, english):
        for i in range(count):
            s = seed + len(tracks)
            name = f"{slug(caption)}_{s}"
            if name in names:
                name += f"-{len(tracks)}"
            names.add(name)
            tracks.append(
                {
                    "name": name,
                    "prompt": prompt,
                    "caption": caption,
                    "lyrics": words,
                    "instrumental": not words,
                    "language": lang if words else "",
                    "seconds": seconds,
                    "bpm": bpm,
                    "key": key,
                    "seed": s,
                }
            )
    print(
        f"{len(tracks)} take(s) of {seconds}s, {'sung (' + lang + ')' if words else 'instrumental'}"
        + (f", BPM {bpm}" if bpm else "")
        + (f", {key}" if key else ""),
        flush=True,
    )
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        req = pathlib.Path(tmp, "request.json")
        req.write_text(
            json.dumps({"out": tmp, "checkpoints": str(CHECKPOINTS), "tracks": tracks}),
            encoding="utf-8",
        )
        env = {
            k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"
        }  # its own CUDA wheels
        env["PYTHONPATH"] = str(ACE)
        env["HF_HUB_OFFLINE"] = "1"  # models are fetched by ai-setup, pinned
        subprocess.run(
            [str(ACE / ".venv/bin/python"), str(RUNNER), str(req)],
            check=True,
            env=env,
            cwd=ACE,
        )
        done = {
            d["name"]: d
            for d in json.loads(pathlib.Path(tmp, "result.json").read_text())
        }
        log = [f"prod compose: {len(tracks)} take(s), {seconds}s each", ""]
        for t in tracks:
            d = done[t["name"]]
            level(pathlib.Path(tmp, d["file"]), out / f"{t['name']}.wav", lufs)
            log.append(f"{t['name']}.wav / .mp3")
            log.append(f"  prompt: {t['prompt']}")
            if t["caption"] != t["prompt"]:
                log.append(f"  model got: {t['caption']}")
            meta = [f"seed {d['seed']}", f"{d['took']:.0f}s to make"]
            if d.get("bpm"):
                meta.insert(1, f"BPM {d['bpm']}")
            if d.get("key"):
                meta.insert(2, d["key"])
            log.append("  " + ", ".join(str(m) for m in meta))
        if words:
            log += ["", f"lyrics ({lang}): {os.environ['LYRICS']}"]
        log += ["", LICENCE]
        (out / "compose.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    if os.environ.get("ADD", "0") == "1":
        from prod_music import cmd_add

        source = f"prod compose (ACE-Step 1.5, MIT): {items[0][:80]}"
        cmd_add([str(out / f"{t['name']}.mp3") for t in tracks] + [f"SOURCE={source}"])
    print(
        f"done: {len(tracks)} take(s); listen first, then use them (compose.txt has the seeds)"
    )
    shutil.rmtree(out / "__pycache__", ignore_errors=True)
