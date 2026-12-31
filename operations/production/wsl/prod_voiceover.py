"""prod-ai voiceover: a Thai voice-over read from a script and laid over each video
(prod tts, then ffmpeg).

  prod-ai voiceover <input> <out>

For each video with a <name>_vo.txt next to it (or a vo.txt for every video): the
script is read aloud by prod tts (all scripts in one go, the model loads once)
and the voice goes over the video from START seconds. A video shorter than its
voice holds its last frame until the voice has finished. Videos without a script
are left out.

Settings (prod ai voiceover <project> KEY=VALUE):
  START=0.5      seconds of video before the voice starts
  MIX=replace    replace: the voice alone (a silent or noisy screen recording);
                 over: the voice over the video's own sound, lowered to ORIGINAL
  ORIGINAL=-18   dB of the video's own sound under the voice (MIX=over)
  TAIL=0.5       seconds after the voice when the video has to be made longer
  ENGINE, VOICE, MOOD, SPEED, STEPS, CFG, SEED, LUFS   as prod tts

Output per video: <name>_vo.mp4 (H.264, AAC), <name>_vo.srt (what is said,
timed to the video: prod ai captions uses it instead of Whisper), <name>_vo.wav
(the voice alone) and voiceover.txt.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
TTS_PY = pathlib.Path.home() / ".local/share/prod/tts-venv/bin/python"
SHARED = "vo.txt"


def fail(msg):
    sys.exit(f"voiceover: {msg}")


def number(key, default, low, high):
    raw = os.environ.get(key, "").strip()
    try:
        value = float(raw) if raw else default
    except ValueError:
        fail(f"{key} must be a number: {raw}")
    if not low <= value <= high:
        fail(f"{key} must be {low} to {high}: {raw}")
    return value


def settings():
    mix = os.environ.get("MIX", "replace").strip().lower() or "replace"
    if mix not in ("replace", "over"):
        fail(f"MIX must be replace or over: {mix}")
    return {
        "start": number("START", 0.5, 0, 30),
        "tail": number("TAIL", 0.5, 0, 10),
        "original": number("ORIGINAL", -18, -60, 0),
        "mix": mix,
    }


def script_for(video):
    """The video's own <name>_vo.txt, else a vo.txt beside it, else None."""
    own = video.with_name(f"{video.stem}_vo.txt")
    shared = video.with_name(SHARED)
    for path in (own, shared):
        if path.is_file():
            try:
                text = path.read_text("utf-8-sig").strip()
            except UnicodeDecodeError:
                fail(f"{path.name}: save it as UTF-8 text")
            if not text:
                fail(f"{path.name} is empty")
            return path
    return None


def probe(path):
    """(seconds, has sound): the picture's own length when there is one (its sound can run longer)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration:stream=codec_type,duration", "-of", "json", str(path)],
                       capture_output=True, text=True, check=False)  # fmt: skip
    try:
        info = json.loads(r.stdout or "{}")
        duration = float(info["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        fail(f"{pathlib.Path(path).name}: cannot read its length")
    streams = info.get("streams", [])
    picture = next((x for x in streams if x.get("codec_type") == "video"), None)
    try:
        duration = float(picture["duration"]) if picture else duration
    except (KeyError, TypeError, ValueError):
        pass  # some containers give the length only for the whole file
    return duration, any(x.get("codec_type") == "audio" for x in streams)


def length(video_s, voice_s, s):
    """How long the result is: the video, or longer when the voice runs past it."""
    return max(video_s, s["start"] + voice_s + s["tail"])


def command(video, voice, dest, video_s, voice_s, has_sound, s):
    """The ffmpeg command: the voice from START, the video held on its last frame if needed."""
    total = length(video_s, voice_s, s)
    delay = round(s["start"] * 1000)
    # the last frame is held for as long as the voice needs, and -t cuts at the end: right even when
    # a file (WebM) gives no length for its picture and its sound runs longer
    vf = f"tpad=stop_mode=clone:stop_duration={total:.3f},scale=trunc(iw/2)*2:trunc(ih/2)*2"
    voice_chain = f"[1:a]adelay={delay}:all=1,apad[vo]"
    if s["mix"] == "over" and has_sound:
        audio = (f"{voice_chain};[0:a]volume={s['original']}dB,apad[bed];"
                 f"[bed][vo]amix=inputs=2:duration=longest:normalize=0[a]")  # fmt: skip
    else:
        audio = voice_chain.replace("[vo]", "[a]")
    return ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(voice),
            "-filter_complex", f"[0:v]{vf}[v];{audio}", "-map", "[v]", "-map", "[a]",
            "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(dest)]  # fmt: skip


STAMP = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{3})")


def shift_srt(text, seconds):
    """Every time in an .srt moved later by `seconds`."""

    def move(m):
        h, mi, se, ms = (int(x) for x in m.groups())
        t = max(0, round(((h * 60 + mi) * 60 + se) * 1000 + ms + seconds * 1000))
        return f"{t // 3600000:02d}:{t // 60000 % 60:02d}:{t // 1000 % 60:02d},{t % 1000:03d}"

    # only the timing lines: a time inside what is said stays as written
    return "\n".join(
        STAMP.sub(move, line) if "-->" in line else line for line in text.split("\n")
    )


def read_all(jobs, folder):
    """Every script read by prod tts in one go; returns the folder of <stem>.wav/.srt."""
    if not TTS_PY.exists():
        fail(f"the voice model is not set up ({TTS_PY}): run ai-setup on WSL")
    texts, said = folder / "in", folder / "voice"
    texts.mkdir()
    said.mkdir()
    for n, (_video, script) in enumerate(
        jobs, 1
    ):  # prod tts cuts a name at a dot: numbered
        shutil.copy(script, texts / f"vo{n:03d}.txt")
    env = {k: v for k, v in os.environ.items() if k not in ("TXTFILES", "START", "MIX")}
    r = subprocess.run([str(TTS_PY), str(HERE / "prod_tts.py"), "tts", str(texts), str(said)],
                       env=env, check=False)  # fmt: skip
    if r.returncode:
        fail(f"prod tts failed (exit {r.returncode}); the log above says why")
    return said


def voiceover(src, out):
    from prod_ai import VIDEO, inputs  # noqa: PLC0415 - the AI venv's module, only to run

    src, out = pathlib.Path(src), pathlib.Path(out)
    s = settings()
    found = inputs(src, VIDEO)
    stems = {
        v.stem for v in found
    }  # app_vo.mp4 is a result only when app.* is here too
    videos = [v for v in found if not (v.stem.endswith("_vo") and v.stem[:-3] in stems
                                       and not v.with_name(f"{v.stem}_vo.txt").is_file())]  # fmt: skip
    same = sorted({v.stem for v in videos if sum(w.stem == v.stem for w in videos) > 1})
    if same:  # demo.mov and demo.mp4 would both make demo_vo.mp4
        fail(
            "two videos share a name, rename one: "
            + ", ".join(v.name for v in videos if v.stem in same)
        )
    jobs = [(v, script_for(v)) for v in videos]
    left = [v.name for v, script in jobs if script is None]
    jobs = [(v, script) for v, script in jobs if script is not None]
    if not jobs:
        fail(
            f"no script: push a <name>_vo.txt with each video, or one {SHARED} for all"
        )
    if left:
        print(f"no script, left out: {', '.join(left)}", flush=True)
    log = [
        f"voiceover: MIX={s['mix']} START={s['start']} voice={os.environ.get('VOICE') or 'the main one'}"
    ]
    with tempfile.TemporaryDirectory() as tmp:
        said = read_all(jobs, pathlib.Path(tmp))
        note = said / "_voice.json"  # which model read it, for prod rights
        if note.is_file():
            shutil.copy(note, out / note.name)
        for n, (video, script) in enumerate(jobs, 1):
            wav = said / f"vo{n:03d}.wav"
            if not wav.is_file():
                fail(f"{script.name}: prod tts made no voice")
            video_s, has_sound = probe(video)
            voice_s, _ = probe(wav)
            dest = out / f"{video.stem}_vo.mp4"
            r = subprocess.run(
                command(video, wav, dest, video_s, voice_s, has_sound, s), check=False
            )
            if r.returncode:
                fail(f"{video.name}: ffmpeg failed (exit {r.returncode})")
            shutil.copy(wav, out / f"{video.stem}_vo.wav")
            srt = said / f"vo{n:03d}.srt"
            if srt.is_file():
                (out / f"{video.stem}_vo.srt").write_text(
                    shift_srt(srt.read_text(encoding="utf-8"), s["start"]),
                    encoding="utf-8",
                )
            total = length(video_s, voice_s, s)
            note = (
                f", held {total - video_s:.1f} s longer for the voice"
                if total > video_s + 0.01
                else ""
            )
            if s["mix"] == "over" and not has_sound:
                note += ", no sound of its own (the voice alone)"
            line = f"{video.name} + {script.name}: voice {voice_s:.1f} s from {s['start']} s -> {dest.name}{note}"
            print(line, flush=True)
            log.append(f"  {line}")
    (out / "voiceover.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
