"""prod-ai animate: a 2D animation from numbered drawings.

  prod-ai animate <folder> <out>

Every picture in the folder is one frame, in name order with numbers read as
numbers (walk2.png comes before walk10.png). Frames of a different size are
fitted to the first one. A transparent PNG stays transparent in the GIF and
the sprite sheet; the MP4 gets the BG colour behind it.

Settings (prod animate <project> KEY=VALUE):
  FPS=12           drawings per second (1-60); 12 is "on twos" for cartoons
  TWEEN=1          2, 3 or 4: draw that many in-betweens per gap with RIFE on the
                   GPU, so 12 drawings a second play as 24, 36 or 48 frames.
                   Best when drawings change a little from one to the next;
                   big jumps (a new pose) blur
  LOOP=1           1: the GIF repeats and TWEEN also blends the last drawing back
                   into the first; 0: plays once; pingpong: forward then back
  REPEAT=1         times the MP4 plays the sequence (1-20), for short loops
  BG=white         behind transparent drawings in the MP4: white, black or #rrggbb
  WIDTH=0          resize the frames to this width (0: as drawn; GIF at most 720)
  COLS=0           frames per row in the sprite sheet (0: a near-square grid)
Output: <project>.mp4 (H.264, plays everywhere and in Final Cut Pro),
<project>.gif, <project>_sheet.png with <project>_sheet.json (each frame's
place in the sheet, for game engines), <project>_frames/ (every frame as PNG,
in-betweens included) and animate.txt.
"""

import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageColor

from prod_ai import IMAGE, MODELS, RIFE_SHA256, RIFE_URL, env_int, fetch_model, inputs
import itertools

MAX_FRAMES = 2000
SHEET_MAX = 8192  # most game engines and GPUs stop at 8192 px textures


def natural(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", path.stem)]


def load(files, width):
    """RGBA uint8 arrays, all the size of the first frame (or WIDTH)."""
    first = Image.open(files[0])
    w, h = first.size
    if width:
        w, h = width, max(2, round(h * width / w))
    frames, fitted = [], 0
    for f in files:
        im = Image.open(f).convert("RGBA")
        if im.size != (w, h):
            fitted += im.size != first.size
            im = im.resize((w, h), Image.LANCZOS)
        frames.append(np.asarray(im))
    if fitted:
        print(
            f"note: {fitted} frame(s) were another size and were fitted to {w}x{h}",
            flush=True,
        )
    return frames


def order(frames, loop):
    """The drawings in play order and the gaps to fill: pairs (a, b)."""
    seq = list(range(len(frames)))
    if loop == "pingpong" and len(seq) > 2:
        seq += seq[-2:0:-1]
    gaps = list(itertools.pairwise(seq))
    if loop in {"1", "pingpong"} and len(seq) > 1:
        gaps.append((seq[-1], seq[0]))
    return seq, gaps


def tween(frames, seq, gaps, n):
    """Frames with n-1 RIFE in-betweens in each gap; colours are blended
    premultiplied by their alpha, so transparent edges get no dark fringe."""
    import torch

    from prod_rife import Rife

    h, w = frames[0].shape[:2]
    weights = fetch_model(MODELS / "rife" / "flownet_v4.26.pkl", RIFE_URL, RIFE_SHA256)
    rife = Rife(weights, h, w)
    print(f"MODEL RIFE v4.26 on {torch.cuda.get_device_name(0)}, fp16", flush=True)
    alpha = any(f[..., 3].min() < 255 for f in frames)

    def prep(i):
        x = (
            torch.from_numpy(frames[i].copy())
            .cuda()
            .permute(2, 0, 1)
            .unsqueeze(0)
            .half()
            / 255.0
        )
        rgb, a = x[:, :3], x[:, 3:4]
        return rife.prepare(rgb * a), rife.prepare(
            a.expand(-1, 3, -1, -1)
        ) if alpha else None

    cache, out = {}, []
    for a, b in gaps:
        for i in (a, b):
            if i not in cache:
                cache[i] = prep(i)
        out.append(frames[a])
        for k in range(1, n):
            t = k / n
            rgb = rife.between(cache[a][0], cache[b][0], t)[0].float()
            if alpha:
                al = (
                    rife.between(cache[a][1], cache[b][1], t)[0]
                    .float()
                    .mean(0, keepdim=True)
                )
                al = al.clamp(0, 1)
                rgb = torch.where(
                    al > 1e-3, rgb / al.clamp(min=1e-3), torch.zeros_like(rgb)
                )
            else:
                al = torch.ones_like(rgb[:1])
            x = torch.cat([rgb.clamp(0, 1), al], 0)
            out.append((x * 255).round().byte().permute(1, 2, 0).cpu().numpy())
        if len(cache) > 4:  # keep the GPU memory small: drop frames already passed
            for i in list(cache)[:-2]:
                del cache[i]
    if len(gaps) < len(seq):  # LOOP=0: the last drawing has no gap after it
        out.append(frames[seq[-1]])
    return out


def sheet(frames, cols, dest):
    h, w = frames[0].shape[:2]
    n = len(frames)
    cols = cols or math.ceil(math.sqrt(n * h / w))
    cols = max(1, min(cols, n, SHEET_MAX // w))
    rows = math.ceil(n / cols)
    if rows * h > SHEET_MAX:
        print(
            f"sprite sheet skipped: {n} frames of {w}x{h} do not fit {SHEET_MAX} px",
            flush=True,
        )
        return None
    im = Image.new("RGBA", (cols * w, rows * h), (0, 0, 0, 0))
    rects = []
    for i, f in enumerate(frames):
        x, y = i % cols * w, i // cols * h
        im.paste(Image.fromarray(f), (x, y))
        rects.append({"frame": i, "x": x, "y": y, "w": w, "h": h})
    im.save(dest.with_suffix(".png"), optimize=True)
    return cols, rows, rects


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def animate(src, out):
    out = pathlib.Path(out)
    files = sorted(inputs(src, IMAGE), key=natural)
    if len(files) < 2:
        sys.exit("one picture is not an animation: push two or more frames")
    if len(files) > MAX_FRAMES:
        sys.exit(f"{len(files)} frames: at most {MAX_FRAMES} per job")
    fps = env_int("FPS", 12)
    n = env_int("TWEEN", 1)
    repeat = env_int("REPEAT", 1)
    width = env_int("WIDTH", 0)
    cols = env_int("COLS", 0)
    loop = os.environ.get("LOOP", "1")
    bg = os.environ.get("BG", "white")
    if not 1 <= fps <= 60:
        sys.exit("FPS must be 1-60")
    if n not in {1, 2, 3, 4}:
        sys.exit("TWEEN must be 1, 2, 3 or 4")
    if not 1 <= repeat <= 20:
        sys.exit("REPEAT must be 1-20")
    if loop not in {"0", "1", "pingpong"}:
        sys.exit("LOOP must be 1, 0 or pingpong")
    if width and not 16 <= width <= 3840:
        sys.exit("WIDTH must be 16-3840 (or 0)")
    try:
        bg_rgb = ImageColor.getrgb(bg)[:3]
    except ValueError:
        sys.exit(f"BG must be white, black or #rrggbb: {bg}")
    name = pathlib.Path(src).name if pathlib.Path(src).is_dir() else files[0].stem
    t0 = time.time()
    frames = load(files, width)
    h, w = frames[0].shape[:2]
    seq, gaps = order(frames, loop)
    if n > 1:
        play = tween(frames, seq, gaps, n)
    else:
        play = [frames[i] for i in seq]
    rate = fps * n
    alpha = any(f[..., 3].min() < 255 for f in play)

    fdir = out / f"{name}_frames"
    fdir.mkdir(exist_ok=True)
    for i, f in enumerate(play):
        Image.fromarray(f).save(fdir / f"{name}_{i + 1:04d}.png")
    pattern = str(fdir / f"{name}_%04d.png")

    # MP4: the frames over BG, even sides for H.264, REPEAT times
    seq_in = ["-stream_loop", str(repeat - 1)] if repeat > 1 else []
    color = "0x{:02x}{:02x}{:02x}".format(*bg_rgb)
    ffmpeg(
        "-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:r={rate}",
        *seq_in, "-framerate", str(rate), "-i", pattern,
        "-filter_complex",
        "[0][1]overlay=shortest=1:format=auto,pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p",
        "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-movflags", "+faststart",
        str(out / f"{name}.mp4"),
    )  # fmt: skip

    # GIF: its own palette; transparent pixels stay transparent
    gw = min(w, 720) if not width else w
    scale = f"scale={gw}:-1:flags=lanczos," if gw != w else ""
    keep = ":reserve_transparent=1" if alpha else ":reserve_transparent=0"
    ffmpeg(
        "-framerate", str(rate), "-i", pattern,
        "-filter_complex",
        f"{scale}split[a][b];[a]palettegen=stats_mode=diff{keep}[p];"
        "[b][p]paletteuse=dither=sierra2_4a:alpha_threshold=128",
        "-loop", "-1" if loop == "0" else "0",
        str(out / f"{name}.gif"),
    )  # fmt: skip

    made = sheet(play, cols, out / f"{name}_sheet")
    if made:
        c, r, rects = made
        (out / f"{name}_sheet.json").write_text(
            json.dumps(
                {
                    "image": f"{name}_sheet.png",
                    "frame_width": w,
                    "frame_height": h,
                    "columns": c,
                    "rows": r,
                    "fps": rate,
                    "loop": loop != "0",
                    "frames": rects,
                },
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )
    secs = len(play) / rate
    lines = [
        (
            f"prod animate: {len(files)} drawing(s) -> {len(play)} frames at {rate} fps"
            f" ({secs:.2f} s{', looped' if loop != '0' else ''}), {w}x{h}"
        ),
        f"FPS={fps} TWEEN={n} LOOP={loop} REPEAT={repeat} BG={bg}",
        "order: " + ", ".join(f.name for f in files),
        "",
        f"{name}.mp4  {name}.gif  "
        + (
            f"{name}_sheet.png ({made[0]}x{made[1]})  {name}_sheet.json  "
            if made
            else ""
        )
        + f"{name}_frames/",
    ]
    if n > 1:
        lines.append(
            "In-betweens: RIFE v4.26 (MIT). Check them: big jumps between drawings blur."
        )
    (out / "animate.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:2]), f"in {time.time() - t0:.0f}s", sep="\n", flush=True)
    if not any(fdir.iterdir()):
        shutil.rmtree(fdir)
