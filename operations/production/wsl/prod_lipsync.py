"""prod-ai lipsync: a face's mouth moved to fit a new voice track (in the cloud).

Push a video of someone talking (or a still picture of a face) and the voice it
should speak: a .wav/.mp3/.m4a with the same name (clip.mp4 + clip.wav), or one
voice file for every video. Good with prod tts / prod ai dub voices. A picture is
first made into a still video as long as the voice. When the voice is longer than
the video, the video plays forwards and backwards until the voice ends.
Runs on fal.ai (prod_cloud.py).

Settings:
  MODEL=latentsync   LatentSync (open model; $0.20 up to 40 s, then $0.005 a second);
                     sync = sync.so Lipsync 2.0 (sharper teeth and lips; $3 a minute)
Output: <name>_lipsync.mp4 with the new voice, lipsync.txt with prices.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

from prod_ai import IMAGE, VIDEO, inputs
from prod_cloud import Cloud, file_url

AUDIO = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
MODELS = {"latentsync": "fal-ai/latentsync", "sync": "fal-ai/sync-lipsync/v2"}


def duration(f):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(f),
        ],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    try:
        return float(out)
    except ValueError:
        sys.exit(f"{f.name}: cannot read its length")


def has_audio(f):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(f),
        ],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    return bool(out)


def still_video(pic, seconds, dest):
    """A picture held for `seconds` as an H.264 video, even sides, 25 fps."""
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-loop",
            "1",
            "-i",
            str(pic),
            "-t",
            f"{seconds:.2f}",
            "-r",
            "25",
            "-vf",
            "scale='min(1280,iw)':-2,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "18",
            str(dest),
        ],
        check=True,
    )
    return dest


def pairs(src):
    src = pathlib.Path(src)
    faces = inputs(src, IMAGE | VIDEO)
    voices = [
        p
        for p in sorted(src.iterdir())
        if p.suffix.lower() in AUDIO and not p.name.startswith((".", "_"))
    ]
    if not voices:
        sys.exit("push the voice too: a .wav or .mp3 with the same name as the video")
    by_stem = {v.stem: v for v in voices}
    out = []
    for f in faces:
        voice = by_stem.get(f.stem) or (voices[0] if len(voices) == 1 else None)
        if voice is None:
            sys.exit(
                f"{f.name}: no voice; name it {f.stem}.wav (or push only one voice file)"
            )
        out.append((f, voice))
    return out


def price(model, seconds):
    if model == "sync":
        return 3 * seconds / 60
    return max(0.20, 0.005 * seconds)


def sync_one(cloud, model, face, voice, dest, tmp):
    """One face (picture or video) made to speak one voice file, into dest.
    Returns the voice's length and the estimated price."""
    tmp = pathlib.Path(tmp)
    secs = duration(voice)
    name = face.name
    if face.suffix.lower() in IMAGE:
        face = still_video(face, secs + 0.2, tmp / f"{face.stem}_still.mp4")
    cost, what = price(model, secs), f"{name} + {voice.name} ({secs:.1f}s)"
    cloud.approve(MODELS[model], cost, what, units=secs)
    args = {"video_url": cloud.upload(face), "audio_url": cloud.upload(voice)}
    if model == "latentsync":
        args["loop_mode"] = "pingpong"
    else:
        args["sync_mode"] = "bounce"
    res = cloud.run(MODELS[model], args, cost, what, units=secs)
    got = cloud.fetch(file_url(res, "video"), tmp / "got.mp4")
    if has_audio(got):
        shutil.move(got, dest)  # the temp folder can be on another disk
    else:  # put the voice back on
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(got),
                "-i",
                str(voice),
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(dest),
            ],
            check=True,
        )
    return secs, cost


def check_model():
    model = os.environ.get("MODEL", "latentsync")
    if model not in MODELS:
        sys.exit(f"MODEL must be {', '.join(MODELS)}: {model}")
    return model


def lipsync(src, out):
    out = pathlib.Path(out)
    model = check_model()
    jobs = pairs(src)
    log = [f"model: {MODELS[model]}"]
    with Cloud() as cloud, tempfile.TemporaryDirectory() as tmp:
        for face, voice in jobs:
            dest = out / f"{face.stem}_lipsync.mp4"
            secs, cost = sync_one(cloud, model, face, voice, dest, tmp)
            print(f"{face.name} + {voice.name} -> {dest.name}", flush=True)
            log.append(
                f"  {face.name} + {voice.name} -> {dest.name}  {secs:.1f}s  about ${cost:.2f}"
            )
        log.append(f"total: about ${cloud.spent:.2f}")
    (out / "lipsync.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
