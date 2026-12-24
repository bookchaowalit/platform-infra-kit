"""prod-ai jumpcut: cut the pauses and the filler words out of talking video.

  prod-ai jumpcut <input> <out>

A voice detector finds where someone speaks; the pauses between longer than
GAP are cut out, keeping PAD of quiet at each side so words are not clipped.
Whisper writes down what is said with the time of every word, and filler words
(เอ่อ, อ่า, อืม, เอิ่ม; um, uh, erm, hmm) are cut out too, as are short sounds
Whisper heard no word in (a breath, a click, a filler it left out). Picture and
sound are cut at the same frames, with a 10 ms fade in the sound at each cut so
it does not click.

Output per video: <name>_cut.mp4 and <name>_cuts.txt, every cut with its time
in the original and the reason, so a cut that went too far can be found.
Also timeline/<name>_cut.fcpxml (.xml, .edl, .otio): the same cut to change in
Final Cut Pro, Premiere or Resolve (prod_timeline.py; TIMELINE=0: none).

Settings (prod ai jumpcut <project> KEY=VALUE):
  GAP=0.4        shortest pause to cut, in seconds (0.2 - 3)
  PAD=0.12       quiet kept before and after speech, in seconds (0 - 0.5)
  FILLERS=1      cut filler words and short wordless sounds (0: pauses only)
  WORDS='a|b'    more words to cut, | between them, e.g. WORDS='แบบว่า|คือแบบ'
  LUFS=-14       sound evened to this loudness, -1 dBTP peaks (off: as recorded)
  SUB_LANG=th     language, as prod ai subs
  MODEL=large-v3-turbo   Whisper model; large-v3 hears a little more but is
                 about 5 times slower (a 5 min video: 6 min against 80 s)
"""

import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import unicodedata

from prod_ai import (
    VIDEO,
    env_lufs,
    inputs,
    level_video,
    load_audio,
    nvenc_ok,
    stamp,
    video_info,
    whisper_model,
)
from prod_captions import whisper_words
from prod_gen import env_float
from prod_timeline import cut_list

FILLER = re.compile(
    r"(เอ่+อ+|เอิ่+ม+|อ่+า+|อ้+า+|อื+ม+|อึ+ม+|อ่+ะ+อ่+า+|"
    r"u+m+|u+h+m*|e+r+m+|h+m+|a+h+)",
    re.IGNORECASE,
)
RATE = 48000  # sound is cut at this rate
FADE = 0.010  # seconds of fade at each cut
SHORT = 0.8  # a sound shorter than this with no word in it is cut (FILLERS=1)
MIN_KEEP = 0.12  # a piece kept shorter than this is dropped
MIN_CUT = 0.15  # a cut shorter than this is not worth making


def settings():
    extra = [w.strip() for w in os.environ.get("WORDS", "").split("|") if w.strip()]
    fillers = os.environ.get("FILLERS", "1")
    if fillers not in ("0", "1"):
        sys.exit(f"FILLERS must be 0 or 1: {fillers}")
    return {
        "gap": env_float("GAP", 0.4, 0.2, 3),
        "pad": env_float("PAD", 0.12, 0, 0.5),
        "fillers": fillers == "1",
        "words": {norm(w) for w in extra},
        "lufs": env_lufs(),
    }


def norm(text):
    """Lower case, without spaces and punctuation. Thai vowel and tone marks
    stay: they are not letters to Python's \\w, so a plain \\W would drop them."""
    return "".join(c for c in text.lower() if unicodedata.category(c)[0] not in "PZSC")


def is_filler(text, extra):
    t = norm(text)
    return bool(t) and (t in extra or bool(FILLER.fullmatch(t)))


def speech(audio, gap):
    """(start, end) seconds of speech: the voice detector's pieces, joined when
    the pause between them is shorter than gap."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opts = VadOptions(
        threshold=0.5,
        min_speech_duration_ms=80,
        min_silence_duration_ms=int(gap * 1000),
        speech_pad_ms=0,
    )
    return [
        (c["start"] / 16000, c["end"] / 16000)
        for c in get_speech_timestamps(audio, opts)
    ]


def overlap(a, b, c, d):
    return max(0.0, min(b, d) - max(a, c))


def plan(spans, words, s, length):
    """Pieces to keep and the cuts, each cut (start, end, reason)."""
    drop = []  # (start, end, reason) inside speech
    if s["fillers"] or s["words"]:
        for w in words:
            if (s["fillers"] and is_filler(w.text, set())) or (
                s["words"] and norm(w.text) in s["words"]
            ):
                drop.append((w.start, w.end, f'word "{w.text.strip()}"'))
    real = [
        w for w in words if not any(w.start == c and w.end == d for c, d, _ in drop)
    ]
    # speech with the dropped parts taken out, then padded
    keep = []
    for a, b in spans:
        pieces = [(a, b)]
        for c, d, _ in drop:
            nxt = []
            for x, y in pieces:
                if d <= x or c >= y:
                    nxt.append((x, y))
                    continue
                if c > x:
                    nxt.append((x, c))
                if d < y:
                    nxt.append((d, y))
            pieces = nxt
        for x, y in pieces:
            # a short piece with no real word in it: a breath, a click, a filler
            # Whisper left out, or the tail of a filler it timed too short
            heard = sum(overlap(x, y, w.start, w.end) for w in real)
            if s["fillers"] and y - x < SHORT and heard < 0.3 * (y - x):
                drop.append((x, y, "short sound, no word"))
            else:
                keep.append((x, y))
    keep = sorted(
        (max(0.0, a - s["pad"]), min(length, b + s["pad"])) for a, b in keep if b > a
    )
    merged = []
    for a, b in keep:
        if merged and a - merged[-1][1] < MIN_CUT:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    keep = [(a, b) for a, b in merged if b - a >= MIN_KEEP]
    cuts, at = [], 0.0
    for a, b in keep + [(length, length)]:
        if a - at > 1e-6:
            why = sorted(
                {r for c, d, r in drop if overlap(at, a, c, d) > 0.5 * (d - c)}
            )
            cuts.append((at, a, ", ".join(why) or "pause"))
        at = b
    return keep, cuts


def on_frames(keep, fps):
    """The pieces moved onto whole frames, as (first frame, end frame)."""
    out = []
    for a, b in keep:
        f0, f1 = math.floor(a * fps + 1e-6), math.ceil(b * fps - 1e-6)
        if out and f0 <= out[-1][1]:
            out[-1] = (out[-1][0], max(f1, out[-1][1]))
        elif f1 > f0:
            out.append((f0, f1))
    return out


def cut_sound(f, frames, fps, dest):
    """The kept pieces of f's sound, joined with a short fade at each cut."""
    import numpy as np

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(f), "-vn"]
    cmd += ["-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    pcm = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)
    n = int(FADE * RATE)
    ramp = np.linspace(0, 1, n, dtype=np.float32)[:, None]
    parts = []
    for f0, f1 in frames:
        a, b = round(f0 / fps * RATE), round(f1 / fps * RATE)
        piece = pcm[a:b].copy()
        if len(piece) < b - a:  # sound shorter than the picture
            piece = np.vstack([piece, np.zeros((b - a - len(piece), 2), np.float32)])
        if len(piece) > 2 * n:
            piece[:n] *= ramp
            piece[-n:] *= ramp[::-1]
        parts.append(piece)
    out = np.concatenate(parts)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    cmd += ["-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-"]
    cmd += ["-c:a", "pcm_s16le", str(dest)]
    subprocess.run(cmd, input=out.tobytes(), check=True)


def render(f, info, frames, dest):
    fps = info["fps"]
    with tempfile.TemporaryDirectory() as tmp:
        wav = pathlib.Path(tmp, "a.wav")
        cut_sound(f, frames, fps, wav)
        terms = "+".join(f"between(n,{a},{b - 1})" for a, b in frames)
        script = pathlib.Path(tmp, "v.txt")
        # a steady frame rate first (phone video can vary), so frame numbers
        # match the times the cuts were planned at
        script.write_text(
            f"fps={fps.numerator}/{fps.denominator},select='{terms}',"
            "setpts=N/FRAME_RATE/TB,format=yuv420p"
        )
        venc = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19"]
        venc += ["-b:v", "0"]
        if not nvenc_ok():
            venc = ["-c:v", "libx264", "-preset", "slow", "-crf", "18"]
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(f)]
        cmd += ["-i", str(wav), "-/filter:v", str(script)]
        cmd += ["-map", "0:v:0", "-map", "1:a:0"] + venc
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart"]
        subprocess.run(cmd + [str(dest)], check=True)


def report(f, cuts, length, kept, dest):
    lines = [
        (
            f"{f.name}: {length:.1f}s -> {kept:.1f}s, {len(cuts)} cuts, "
            f"{length - kept:.1f}s taken out"
        ),
        "",
        "cut (time in the original)      length  why",
    ]
    for a, b, why in cuts:
        lines.append(f"{stamp(a, '.')} - {stamp(b, '.')}  {b - a:5.2f}s  {why}")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")


def jumpcut(src, out):
    s = settings()
    files = inputs(src, VIDEO)
    lang = os.environ.get("SUB_LANG", "th")
    model = None
    for f in files:
        info = video_info(f)
        if info is None or not info["audio"]:
            print(f"{f.name}: needs picture and sound, skipped")
            continue
        if not info["fps"]:
            print(f"{f.name}: frame rate unknown, skipped")
            continue
        t0 = time.time()
        audio = load_audio(f)
        length = info["duration"] or len(audio) / 16000
        spans = speech(audio, s["gap"])
        if not spans:
            print(f"{f.name}: no speech heard, skipped")
            continue
        words = []
        if s["fillers"] or s["words"]:
            if model is None:
                name = os.environ.get("MODEL", "large-v3-turbo")
                model = whisper_model(name)
                print(f"MODEL whisper {name} on cuda", flush=True)
            words, _ = whisper_words(model, f, lang)
        keep, cuts = plan(spans, words, s, length)
        frames = on_frames(keep, info["fps"])
        if not frames:
            print(f"{f.name}: nothing left to keep, skipped")
            continue
        kept = sum(b - a for a, b in frames) / float(info["fps"])
        if not cuts or length - kept < 0.1:
            print(f"{f.name}: nothing to cut")
            continue
        dest = pathlib.Path(out, f"{f.stem}_cut.mp4")
        render(f, info, frames, dest)
        note = level_video(dest, s["lufs"])
        report(f, cuts, length, kept, pathlib.Path(out, f"{f.stem}_cuts.txt"))
        cut_list(f, info["fps"], info["w"], info["h"], frames, out, f"{f.stem}_cut")
        print(
            f"{f.name}: {length:.1f}s -> {kept:.1f}s ({len(cuts)} cuts, "
            f"{length - kept:.1f}s out) in {time.time() - t0:.0f}s -> {dest.name}{note}",
            flush=True,
        )
