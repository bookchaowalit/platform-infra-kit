"""prod-ai character2d: a 2D character made to move from its parts (free, CPU).

Draw the character in layers and export each layer as a PNG at the full canvas size (the
way Procreate, Photoshop and Krita export layers), named for what it is:
    body.png  head.png  arm_l.png  arm_r.png  leg_l.png  leg_r.png  tail.png ...
    eyes_closed.png   shown for a blink now and then (optional)
    mouth_open.png    shown while the voice is loud, with MOVE=talk (optional)
Every part turns around a pivot: the neck for the head, the shoulder for an arm, the hip for
a leg, found from where the part meets the body. A rig.txt can set them by hand:
    head  pivot=540,700  parent=body
    arm_r pivot=660,820  parent=body
MOVE=idle     idle (breathing, a slow head sway), wave (the right arm waves), nod, talk
              (needs a voice: a sound file in the project; the mouth opens when it is
              loud and the head moves with it), dance, or all
SECONDS=4     length (talk: the voice's length)
BG=#hex       background of the MP4 (default: white)
Output per move: char_<move>.mp4, char_<move>_alpha.mov (transparent, for Final Cut Pro),
char_<move>.gif and char_rig.jpg (the parts and their pivots, to check).
"""

import math
import os
import pathlib
import re
import subprocess
import sys
import time

from prod_ai import AUDIO

MOVES = ("idle", "wave", "nod", "talk", "dance")
SPECIAL = ("eyes_closed", "mouth_open")


def fail(msg):
    sys.exit(msg)


def parse_rig(text, names):
    """{part: {'pivot': (x, y), 'parent': name}} from rig.txt; ValueError names the line."""
    rig = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        words = line.split()
        part = words[0]
        if part not in names:
            raise ValueError(f"line {n}: no part {part}.png in the project")
        spec = {}
        for w in words[1:]:
            k, _eq, v = w.partition("=")
            if k == "pivot":
                m = re.fullmatch(r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)", v)
                if not m:
                    raise ValueError(f"line {n}: pivot is x,y in pixels: {v}")
                spec["pivot"] = (float(m.group(1)), float(m.group(2)))
            elif k == "parent":
                if v not in names:
                    raise ValueError(f"line {n}: no part {v} to be the parent")
                spec["parent"] = v
            else:
                raise ValueError(f"line {n}: {w} is not pivot=x,y or parent=name")
        rig[part] = spec
    return rig


def guess_pivot(name, box, body_box):
    """Where a part turns, from its box (x0, y0, x1, y1) and the body's."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    if name == "body" or body_box is None:
        return cx, y1  # the feet or the bottom
    bx0, _by0, bx1, _by1 = body_box
    bcx = (bx0 + bx1) / 2
    if name.startswith("head"):
        return cx, y1 - (y1 - y0) * 0.08  # the neck
    if name.startswith(("arm", "hand", "wing")):
        near = x1 if cx < bcx else x0  # the end nearest the body's middle
        return near, y0 + (y1 - y0) * 0.12
    if name.startswith(("leg", "foot")):
        return cx, y0 + (y1 - y0) * 0.05  # the hip
    if name.startswith("tail"):
        near = x1 if cx < bcx else x0
        return near, (y0 + y1) / 2
    return cx, (y0 + y1) / 2


def side(name):
    return -1 if name.endswith(("_l", "_left")) else 1


def pose(name, move, t, loud):
    """(dx, dy, rot degrees, sx, sy) of a part at time t; loud is 0-1 (the voice)."""
    two = 2 * math.pi
    s = side(name)
    if name == "body":
        breathe = 0.012 * math.sin(two * t / 3)
        if move == "dance":
            return (
                0,
                -abs(math.sin(two * t * 1.0)) * 40,
                5 * math.sin(two * t * 0.5),
                1,
                1 + breathe,
            )
        return 0, 0, 0, 1, 1 + breathe
    if name.startswith("head"):
        if move == "nod":
            return (
                0,
                0,
                8 * math.sin(two * t * 1.2) * (0.5 + 0.5 * math.sin(two * t * 0.25)),
                1,
                1,
            )
        if move == "talk":
            return (
                0,
                0,
                4 * loud * math.sin(two * t * 2.5) + 1.5 * math.sin(two * t / 4),
                1,
                1,
            )
        if move == "dance":
            return 0, 0, -6 * math.sin(two * t * 1.0), 1, 1
        return 0, 0, 2.5 * math.sin(two * t / 4), 1, 1
    if name.startswith(("arm", "hand", "wing")):
        if move == "wave" and s > 0:
            raise_ = min(1.0, t / 0.5)
            return 0, 0, -s * (100 * raise_ + 22 * raise_ * math.sin(two * t * 2)), 1, 1
        if move == "dance":
            return (
                0,
                0,
                s * 30 * math.sin(two * t * 1.0 + (0 if s > 0 else math.pi)),
                1,
                1,
            )
        return 0, 0, s * 3 * math.sin(two * t / 3 + 1), 1, 1
    if name.startswith(("leg", "foot")) and move == "dance":
        return 0, 0, s * 8 * math.sin(two * t * 1.0), 1, 1
    if name.startswith("tail"):
        return 0, 0, 12 * math.sin(two * t * 1.5), 1, 1
    return 0, 0, 0, 1, 1


def matrix(px, py, dx, dy, rot, sx, sy):
    """3x3 (as nested lists) that scales and turns about (px, py), then moves by (dx, dy)."""
    a = math.radians(rot)
    c, s = math.cos(a), math.sin(a)
    m = [[c * sx, -s * sy, 0.0], [s * sx, c * sy, 0.0], [0.0, 0.0, 1.0]]
    m[0][2] = px + dx - (m[0][0] * px + m[0][1] * py)
    m[1][2] = py + dy - (m[1][0] * px + m[1][1] * py)
    return m


def mul(a, b):
    return [
        [sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)
    ]


def inverse(m):
    a, b, c = m[0]
    d, e, f = m[1]
    det = a * e - b * d
    return (
        e / det,
        -b / det,
        (b * f - c * e) / det,
        -d / det,
        a / det,
        (c * d - a * f) / det,
    )


def loudness_track(path, fps, frames):
    import numpy as np

    raw = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], check=True, capture_output=True).stdout  # fmt: skip
    x = np.frombuffer(raw, np.float32)
    hop = 16000 // fps
    rms = np.array(
        [
            np.sqrt((x[i * hop : (i + 1) * hop] ** 2).mean() + 1e-12)
            for i in range(frames)
        ]
    )
    top = float(np.percentile(rms, 95))
    if top < 1e-4:  # silence: the mouth stays shut
        return np.zeros(frames)
    return np.clip(rms / top, 0, 1)


def character2d(src, out):
    import numpy as np
    from PIL import Image, ImageDraw

    out = pathlib.Path(out)
    project = (
        pathlib.Path(src) if pathlib.Path(src).is_dir() else pathlib.Path(src).parent
    )
    files = {
        p.stem: p
        for p in sorted(project.iterdir())
        if p.suffix.lower() == ".png" and not p.name.startswith((".", "_"))
    }
    if "body" not in files:
        fail(
            "character2d: push the parts as full-canvas PNGs, at least body.png (and head.png, arm_l.png ...)"
        )
    move_raw = os.environ.get("MOVE", "idle").strip().lower() or "idle"
    moves = MOVES if move_raw == "all" else (move_raw,)
    if move_raw != "all" and move_raw not in MOVES:
        fail(f"MOVE must be one of {', '.join(MOVES)} or all: {move_raw}")
    audio = next(
        (p for p in sorted(project.iterdir()) if p.suffix.lower() in AUDIO), None
    )
    if "talk" in moves and audio is None:
        if move_raw == "talk":
            fail("character2d: MOVE=talk needs a voice: push a sound file")
        moves = tuple(m for m in moves if m != "talk")
    parts = {}
    size = None
    for name, p in files.items():
        with Image.open(p) as im:
            im = im.convert("RGBA")
        if size is None:
            size = im.size
        elif im.size != size:
            fail(
                f"character2d: {p.name} is {im.size[0]}x{im.size[1]}, not {size[0]}x{size[1]}: export every part at the full canvas size"
            )
        parts[name] = im
    scale = min(1.0, 1080 / max(size))
    if scale < 1:
        size = (round(size[0] * scale) // 2 * 2, round(size[1] * scale) // 2 * 2)
        parts = {k: v.resize(size, Image.LANCZOS) for k, v in parts.items()}
    W, H = size
    W2, H2 = W // 2 * 2, H // 2 * 2
    try:
        rig = (
            parse_rig((project / "rig.txt").read_text(encoding="utf-8"), set(parts))
            if (project / "rig.txt").is_file()
            else {}
        )
    except ValueError as e:
        fail(f"rig.txt: {e}")
    boxes = {k: v.getchannel("A").getbbox() for k, v in parts.items()}
    order = ["body"] + [
        k
        for k in parts
        if k not in ("body", *SPECIAL) and not k.startswith(("leg", "foot", "tail"))
    ]
    behind = [k for k in parts if k.startswith(("leg", "foot", "tail"))]
    order = behind + order  # legs and tail behind the body
    pivots, parents = {}, {}
    for k in parts:
        spec = rig.get(k, {})
        if "pivot" in spec:
            pivots[k] = tuple(v * scale for v in spec["pivot"])
        elif boxes[k]:
            pivots[k] = guess_pivot(k, boxes[k], boxes.get("body"))
        else:
            pivots[k] = (W / 2, H / 2)
        parents[k] = spec.get(
            "parent",
            None
            if k == "body"
            else ("head" if k in SPECIAL and "head" in parts else "body"),
        )
    for k in parts:  # a part may not be its own ancestor
        seen, cur = {k}, parents.get(k)
        while cur:
            if cur in seen:
                fail(
                    f"rig.txt: the parents go round in a circle through {k} and {cur}; one part must have no parent (usually body)"
                )
            seen.add(cur)
            cur = parents.get(cur)
    bg = os.environ.get("BG", "#ffffff").strip() or "#ffffff"
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", bg):
        fail(f"BG must be #RRGGBB: {bg}")
    fps = 30
    t0 = time.time()
    rng = np.random.default_rng(3)
    # the rig, to check
    sheet = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    for k in order:
        sheet.alpha_composite(parts[k])
    d = ImageDraw.Draw(sheet)
    for k in order:
        x, y = pivots[k]
        d.ellipse((x - 9, y - 9, x + 9, y + 9), outline=(230, 40, 60, 255), width=4)
        d.text((x + 12, y - 10), k, fill=(230, 40, 60, 255))
    sheet.convert("RGB").save(out / "char_rig.jpg", quality=90)
    for move in moves:
        secs = float(os.environ.get("SECONDS", "4") or 4)
        if move == "talk":
            from prod_audiofx import duration

            secs = duration(audio)
        n = max(1, round(secs * fps))
        loud = loudness_track(audio, fps, n) if move == "talk" else np.zeros(n)
        blinks = set()
        if "eyes_closed" in parts:
            t = rng.uniform(1.0, 2.5)
            while t < secs:
                blinks.update(range(round(t * fps), round((t + 0.12) * fps) + 1))
                t += rng.uniform(2.5, 4.5)
        stem = f"char_{move}"
        alpha = out / f"{stem}_alpha.mov"
        proc = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W2}x{H2}",
             "-r", str(fps), "-i", "-", "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", str(alpha)],
            stdin=subprocess.PIPE,
        )  # fmt: skip
        for i in range(n):
            t = i / fps
            mats = {}

            def world(k, t=t, i=i, mats=mats, move=move, loud=loud):
                if k in mats:
                    return mats[k]
                px, py = pivots[k]
                dx, dy, rot, sx, sy = pose(k, move, t, float(loud[i]))
                m = matrix(px, py, dx, dy, rot, sx, sy)
                p = parents.get(k)
                if p and p in parts and p != k:
                    m = mul(world(p), m)
                mats[k] = m
                return m

            frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            for k in order:
                frame.alpha_composite(
                    parts[k].transform(
                        (W, H), Image.AFFINE, inverse(world(k)), Image.BICUBIC
                    )
                )
            if i in blinks:
                frame.alpha_composite(
                    parts["eyes_closed"].transform(
                        (W, H),
                        Image.AFFINE,
                        inverse(world("eyes_closed")),
                        Image.BICUBIC,
                    )
                )
            if move == "talk" and "mouth_open" in parts and loud[i] > 0.35:
                frame.alpha_composite(
                    parts["mouth_open"].transform(
                        (W, H),
                        Image.AFFINE,
                        inverse(world("mouth_open")),
                        Image.BICUBIC,
                    )
                )
            proc.stdin.write(frame.crop((0, 0, W2, H2)).tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            fail("ffmpeg could not write the animation")
        sound = (
            ["-i", str(audio), "-map", "2:a:0", "-c:a", "aac", "-b:a", "192k"]
            if move == "talk"
            else []
        )
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x{bg[1:]}:s={W2}x{H2}:r={fps}:d={n / fps:.3f}",
                        "-i", str(alpha), *sound[:2], "-filter_complex", "[0:v][1:v]overlay=format=auto,format=yuv420p[v]",
                        "-map", "[v]", *sound[2:], "-t", f"{n / fps:.3f}", "-c:v", "libx264", "-crf", "18",
                        "-movflags", "+faststart", str(out / f"{stem}.mp4")], check=True)  # fmt: skip
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(alpha), "-vf",
                        f"fps=15,scale={min(480, W2)}:-2:flags=lanczos,split[a][b];[a]palettegen=reserve_transparent=1[p];[b][p]paletteuse",
                        str(out / f"{stem}.gif")], check=True)  # fmt: skip
    found = ", ".join(k for k in order if k != "body")
    extra = [k for k in SPECIAL if k in parts]
    print(f"character2d: body + {found or 'no other parts'}{' (' + ', '.join(extra) + ')' if extra else ''}; "
          f"{', '.join(moves)} -> char_<move>.mp4, _alpha.mov, .gif, char_rig.jpg in {time.time() - t0:.0f}s", flush=True)  # fmt: skip
