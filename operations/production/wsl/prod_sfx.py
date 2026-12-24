"""prod-ai sfx: sound effects from words, or sound made to fit a silent video (in the cloud).

With videos in the project, each one gets sound that fits what is on screen
(MMAudio, $0.001 a second): waves on a beach, steps where someone walks. Good for
prod video and prod ai i2v clips, which have no sound. PROMPT says what to hear.
Without videos, PROMPT becomes sound effects to lay in an edit (ElevenLabs sound
effects, $0.002 a second). Runs on fal.ai (prod_cloud.py).

Settings:
  PROMPT='..'   what to hear; Thai is put into English first. Without it, each
                line of a pushed .txt is one sound
  SECONDS=      words: 0.5-22 (default: the model picks the length);
                video: how much of each video gets sound (default all, up to 30)
  COUNT=2       words: takes of each sound to choose from (1-4)
  LOOP=1        words: a sound that loops without a seam (rain, a room hum)
  MIX=auto      video: auto = the new sound alone when the video has none, else
                under the original; replace; over
  VOL=0.5       video, under the original: level of the new sound (0.05-1)
Output: words: <words>_<n>.wav and .mp3; video: <name>_sfx.mp4 and <name>_sfx.wav;
sfx.txt with the prompts and prices.
"""

import os
import pathlib
import subprocess
import sys
import tempfile

from prod_ai import VIDEO, env_int, video_info
from prod_cloud import Cloud, file_url, ready
from prod_gen import env_float, prompts, slug, translate

TEXT_MODEL = "fal-ai/elevenlabs/sound-effects/v2"
VIDEO_MODEL = "fal-ai/mmaudio-v2"
EXAMPLE = "prod ai sfx <project> PROMPT='a wooden door creaks open'"
SOUND_PROMPT = """Translate this description of a sound into short, plain English for a sound effects model.
Translate each Thai word faithfully and keep its exact meaning; do not swap a thing for another.
Say only what the request says is heard: what makes the sound and what it does. Turn Thai sound
words into the English word for that sound (a creak, a clink, a thud), not a general one like "loud".
Add no place, room, echo or detail it does not name, and nothing about pictures, light or quality.
At most 20 words.
Answer with the English only, no quotes, no other text.

Request: {text}"""


def ffmpeg(*args):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
        check=True,
    )


def videos(src):
    src = pathlib.Path(src)
    files = [src] if src.is_file() else sorted(src.iterdir())
    return [
        f
        for f in files
        if f.is_file()
        and f.suffix.lower() in VIDEO
        and not f.name.startswith((".", "_"))
        and not f.stem.endswith("_sfx")
    ]


def from_words(items, out, log, tmp):
    seconds = env_float("SECONDS", 0, 0.5, 22) or None
    count = env_int("COUNT", 2, range(1, 5))
    loop = os.environ.get("LOOP") == "1"
    each = 0.002 * (seconds or 22)  # unknown length: price the longest
    with Cloud() as cloud:
        cloud.afford(each * count * len(items), f"{len(items) * count} sound(s)")
        for asked, english in items:
            base = slug(english)
            log.append(f"{asked}" + (f"  ->  {english}" if english != asked else ""))
            for n in range(1, count + 1):
                args = {"text": english, "output_format": "mp3_44100_192"}
                if seconds:
                    args["duration_seconds"] = seconds
                if loop:
                    args["loop"] = True
                res = cloud.run(
                    TEXT_MODEL, args, each, f"'{english}' take {n}", units=seconds or 22
                )
                mp3 = out / f"{base}_{n}.mp3"
                while mp3.exists():
                    base += "-x"
                    mp3 = out / f"{base}_{n}.mp3"
                cloud.fetch(file_url(res, "audio"), mp3)
                ffmpeg("-i", mp3, mp3.with_suffix(".wav"))
                print(f"{english} -> {mp3.stem}.wav/.mp3", flush=True)
                log.append(f"  {mp3.stem}.wav")
        log.append(f"total: about ${cloud.spent:.2f}")


def mix_mode(info):
    mode = os.environ.get("MIX", "auto")
    if mode not in ("auto", "replace", "over"):
        sys.exit(f"MIX must be auto, replace or over: {mode}")
    if mode == "auto":
        return "over" if info["audio"] else "replace"
    if mode == "over" and not info["audio"]:
        return "replace"
    return mode


def from_videos(files, english, out, log, tmp):
    vol = env_float("VOL", 0.5, 0.05, 1)
    limit = env_float("SECONDS", 30, 1, 30)
    tmp = pathlib.Path(tmp)
    infos = {}
    for f in files:
        infos[f] = video_info(f)
        if not infos[f] or infos[f]["duration"] <= 0:
            sys.exit(f"{f.name}: cannot read the video")
    total = sum(min(i["duration"], limit) for i in infos.values())
    with Cloud() as cloud:
        cloud.afford(0.001 * total, f"sound for {len(files)} video(s), {total:.0f}s")
        for f in files:
            info = infos[f]
            secs = min(info["duration"], limit)
            short = f
            if info["duration"] > secs + 0.05:  # send only what gets sound
                short = tmp / f"{f.stem}_cut.mp4"
                ffmpeg("-i", f, "-t", f"{secs:.2f}", "-an", "-c:v", "libx264",
                       "-crf", "20", "-preset", "fast", short)  # fmt: skip
            what = f"{f.name} ({secs:.1f}s)"
            cloud.approve(VIDEO_MODEL, 0.001 * secs, what, units=secs)
            args = {
                "video_url": cloud.upload(short),
                "prompt": english,
                "duration": round(secs, 2),
            }
            res = cloud.run(VIDEO_MODEL, args, 0.001 * secs, what, units=secs)
            got = cloud.fetch(file_url(res, "video"), tmp / "got.mp4")
            wav = out / f"{f.stem}_sfx.wav"
            ffmpeg("-i", got, "-vn", "-ac", "2", "-ar", "48000", wav)
            dest = out / f"{f.stem}_sfx.mp4"
            mode = mix_mode(info)
            if mode == "replace":
                ffmpeg("-i", f, "-i", wav, "-map", "0:v", "-map", "1:a",
                       "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                       "-t", f"{info['duration']:.3f}", dest)  # fmt: skip
            else:
                mix = (
                    f"[1:a]volume={vol}[s];"
                    "[0:a][s]amix=inputs=2:duration=first:normalize=0[a]"
                )
                ffmpeg("-i", f, "-i", wav, "-filter_complex", mix,
                       "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                       "-c:a", "aac", "-b:a", "192k", dest)  # fmt: skip
            print(f"{f.name} -> {dest.name} ({mode})", flush=True)
            log.append(f"  {f.name} -> {dest.name}  {secs:.1f}s, {mode}")
        log.append(f"total: about ${cloud.spent:.2f}")


def sfx(src, out):
    out = pathlib.Path(out)
    ready()  # before any slow step
    files = videos(src)
    log = []
    with tempfile.TemporaryDirectory() as tmp:
        if files:
            raw = os.environ.get("PROMPT", "").strip()
            if not raw:
                sys.exit(f"say what to hear: {EXAMPLE}")
            english = translate([raw], SOUND_PROMPT)[0]
            log.append(f"model: {VIDEO_MODEL}")
            log.append(raw + (f"  ->  {english}" if english != raw else ""))
            from_videos(files, english, out, log, tmp)
        else:
            asked = prompts(src, EXAMPLE)
            log.append(f"model: {TEXT_MODEL}")
            from_words(list(zip(asked, translate(asked, SOUND_PROMPT))), out, log, tmp)
    (out / "sfx.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
