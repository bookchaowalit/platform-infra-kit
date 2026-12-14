#!/usr/bin/env python3
"""Fast TikTok-style edit from product photos, a voice-over and music (runs on WSL).

usage: photoedit.py OUT.mp4 VOICE.wav SUBS.srt PIC... [--music M.wav] [--hook TEXT] [--cta TEXT]

- every picture gives several shots (whole, two close-ups); a cut about every 1.2 s,
  each shot punches in and then drifts, so it never looks like a slideshow
- a big hook line on top for the first 2.5 s, the captions (SUBS.srt, one short phrase
  each) in the middle, and an order line over the last shots
- music under the voice, ducked while the voice speaks
"""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
FONT = "Noto Sans Thai"


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(path):
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            path,
        ]
    )
    return float(out)


def shot(pic, out, secs, zoom, fx, fy, drift):
    frames = round(secs * FPS)
    # punch in over 6 frames, then a slow drift; picture is enlarged first so the
    # zoom moves smoothly instead of in whole-pixel steps
    z = f"if(lt(on,6),{zoom}*(1.14-0.023*on),{zoom}*(1.0+{drift}*(on-6)))"
    x = f"max(0,min(iw-iw/zoom,iw*{fx}-iw/zoom/2))"
    y = f"max(0,min(ih-ih/zoom,ih*{fy}-ih/zoom/2))"
    vf = (
        f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
        "eq=contrast=1.06:saturation=1.12,format=yuv420p"
    )
    run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            pic,
            "-vf",
            vf,
            "-frames:v",
            str(frames),
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-preset",
            "veryfast",
            out,
        ]
    )


def plan(pics, total, starts):
    """Shots for each script line: line k shows picture k (cycling), a cut about every
    1.2 s inside a line: whole picture first, then its close-ups."""
    views = [(1.0, 0.5, 0.5), (1.7, 0.38, 0.42), (1.7, 0.62, 0.6)]
    bounds = sorted({0.0, *[t for t in starts if 0.6 < t < total - 0.6]}) + [total]
    shots = []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        n = max(1, round((b - a) / 1.2))
        for i in range(n):
            zoom, fx, fy = views[(i + k // len(pics)) % len(views)]
            shots.append(
                (
                    pics[k % len(pics)],
                    (b - a) / n,
                    zoom,
                    fx,
                    fy,
                    0.0025 if i % 2 else 0.0015,
                )
            )
    return shots


def line_starts(script, cues, offset):
    """Start time of each script line: the start of its first phrase's caption."""
    starts, i = [], 0
    with open(script, encoding="utf-8") as f:
        lines = f.read().splitlines()
    for line in lines:
        n = len(line.split())
        if n and i < len(cues):
            starts.append(cues[i][0] + offset)
        i += n
    return starts


def ass_time(s):
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def read_srt(path):
    import re

    cues = []
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8").strip()):
        lines = block.strip().splitlines()
        if len(lines) >= 3 and "-->" in lines[1]:
            a, b = [x.strip().replace(",", ".") for x in lines[1].split("-->")]

            def sec(v):
                h, m, s = v.split(":")
                return int(h) * 3600 + int(m) * 60 + float(s)

            cues.append((sec(a), sec(b), " ".join(lines[2:])))
    return cues


def ass_file(path, total, hook, cta, cues, offset):
    # colours are &HAABBGGRR
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "",
        "[V4+ Styles]",
        (
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"
        ),
        f"Style: Hook,{FONT},96,&H00FFFFFF,&H00FFFFFF,&H001E1EE6,&H001E1EE6,1,0,0,0,100,100,0,0,3,18,0,8,70,70,260,0",
        f"Style: Cap,{FONT},108,&H00FFFFFF,&H0000E6FF,&H00000000,&H90000000,1,0,0,0,100,100,0,0,1,9,3,2,70,70,560,0",
        f"Style: Cta,{FONT},92,&H00101010,&H00101010,&H0000D7FF,&H0000D7FF,1,0,0,0,100,100,0,0,3,20,0,2,70,70,330,0",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    pop = r"{\fscx70\fscy70\t(0,120,\fscx104\fscy104)\t(120,200,\fscx100\fscy100)}"
    if hook:
        lines.append(
            f"Dialogue: 1,{ass_time(0)},{ass_time(2.6)},Hook,,0,0,0,,{pop}{hook}"
        )
    cta_start = max(0.0, total - 2.2)
    for a, b, text in cues:
        a, b = a + offset, min(b + offset, cta_start if cta else total)
        if b - a > 0.1:
            # first word of each phrase in yellow, like hand-made TikTok captions
            head, _, rest = text.partition(" ")
            styled = (
                r"{\c&H0000E6FF&}"
                + head
                + r"{\c&H00FFFFFF&}"
                + (" " + rest if rest else "")
            )
            lines.append(
                f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Cap,,0,0,0,,{pop}{styled}"
            )
    if cta:
        lines.append(
            f"Dialogue: 1,{ass_time(cta_start)},{ass_time(total)},Cta,,0,0,0,,{pop}{cta}"
        )
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("voice")
    ap.add_argument("subs")
    ap.add_argument("pics", nargs="+")
    ap.add_argument("--music")
    ap.add_argument("--script", help="script.txt: each line starts a new picture")
    ap.add_argument("--hook", default="")
    ap.add_argument("--cta", default="กดตะกร้าเลย")
    a = ap.parse_args()

    lead = 0.25  # the voice starts a moment after the picture
    total = round(lead + duration(a.voice) + 0.9, 2)
    tmp = tempfile.mkdtemp(prefix="photoedit-")
    cues = read_srt(a.subs)
    starts = line_starts(a.script, cues, lead) if a.script else []
    parts = []
    for i, (p, secs, zoom, fx, fy, drift) in enumerate(plan(a.pics, total, starts)):
        part = os.path.join(tmp, f"s{i:02d}.mp4")
        shot(p, part, secs, zoom, fx, fy, drift)
        parts.append(part)
    with open(os.path.join(tmp, "list.txt"), "w") as f:
        f.writelines(f"file '{p}'\n" for p in parts)
    video = os.path.join(tmp, "video.mp4")
    run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            os.path.join(tmp, "list.txt"),
            "-c",
            "copy",
            video,
        ]
    )

    ass = os.path.join(tmp, "text.ass")
    ass_file(ass, total, a.hook, a.cta, cues, lead)

    ms = int(lead * 1000)
    inputs = ["-i", video, "-i", a.voice]
    if a.music:
        inputs += ["-stream_loop", "-1", "-i", a.music]
        audio = (
            f"[1:a]adelay={ms}|{ms},apad,asplit=2[v][key];"
            f"[2:a]volume=0.32,afade=t=out:st={total - 1.2}:d=1.2[m];"
            "[m][key]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[md];"
            "[v][md]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5[a]"
        )
    else:
        audio = f"[1:a]adelay={ms}|{ms},apad,loudnorm=I=-14:TP=-1.5[a]"
    ass_esc = ass.replace(":", r"\:")
    run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            *inputs,
            "-filter_complex",
            f"[0:v]ass='{ass_esc}'[vo];{audio}",
            "-map",
            "[vo]",
            "-map",
            "[a]",
            "-t",
            str(total),
            "-c:v",
            "libx264",
            "-crf",
            "19",
            "-preset",
            "medium",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            a.out,
        ]
    )
    print(a.out)


if __name__ == "__main__":
    main()
