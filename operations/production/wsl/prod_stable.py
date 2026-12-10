"""prod-ai stable: shaky handheld video made steady (ffmpeg vid.stab, on the CPU).

Two passes per video: the first measures how the camera shook, the second moves
each frame against the shake along a smoothed camera path. By default the
picture is zoomed in just enough that the moved frames never show an edge, so a
little of the sides is lost (more for very shaky video). It tracks details in the
picture: on smooth, dark or blurred footage it finds less of the shake. Free and
local; it does not wait for the GPU.

Settings:
  SMOOTH=30     frames on each side to smooth the camera path over (5-60): more
                is steadier, but pans and turns lag behind
  SHAKY=5       how shaky the video is (1-10); higher catches bigger, faster shakes
  ZOOM=auto     auto: just enough to hide the edges; 0: no zoom (black shows where
                a frame moved); a number: zoom in that many percent (1-30)
  TRIPOD=1      lock the camera still, as on a tripod (only for shots meant not to move)
Output per video: <name>_stable.mp4 with the original sound, and
<name>_compare.mp4: before | after side by side, small, to check the result.
"""

import os
import pathlib
import sys
import tempfile
import time

from prod_ai import COPY_AUDIO, VIDEO, inputs, video_info
from prod_gen import env_float
from prod_sfx import ffmpeg


def zoom_options():
    raw = os.environ.get("ZOOM", "auto").strip().lower()
    if raw == "auto":
        return "optzoom=1:zoomspeed=0.2", "keep"
    zoom = env_float("ZOOM", 0, 0, 30)
    return f"optzoom=0:zoom={zoom:g}", "black"


def stabilize(f, out, tmp):
    info = video_info(f)
    if not info:
        sys.exit(f"{f.name}: no video stream")
    smooth = int(env_float("SMOOTH", 30, 5, 60))
    shaky = int(env_float("SHAKY", 5, 1, 10))
    zoom, crop = zoom_options()
    tripod = ":tripod=1" if os.environ.get("TRIPOD") == "1" else ""
    trf = pathlib.Path(tmp) / f"{f.stem}.trf"  # tmp path: no ':' or ',' to escape
    t0 = time.time()
    ffmpeg("-i", f, "-vf",
           f"vidstabdetect=shakiness={shaky}:accuracy=15:result={trf}{tripod}",
           "-f", "null", "-")  # fmt: skip
    move = (
        f"vidstabtransform=input={trf}:smoothing={smooth}:{zoom}:crop={crop}"
        f":interpol=bicubic{tripod},unsharp=5:5:0.6:3:3:0.3,format=yuv420p"
    )
    audio = ["-c:a", "copy"] if info["audio"] in COPY_AUDIO else ["-c:a", "aac"]
    dest = out / f"{f.stem}_stable.mp4"
    ffmpeg("-i", f, "-vf", move, "-map", "0:v", "-map", "0:a?",
           "-c:v", "libx264", "-crf", "18", "-preset", "medium",
           *audio, "-movflags", "+faststart", dest)  # fmt: skip
    h = min(540, info["h"]) // 2 * 2
    side = (
        f"[0:v]scale=-2:{h}[a];[1:v]scale=-2:{h}[b];"
        "[a][b]hstack=inputs=2,format=yuv420p[v]"
    )
    compare = out / f"{f.stem}_compare.mp4"
    ffmpeg("-i", f, "-i", dest, "-filter_complex", side, "-map", "[v]", "-an",
           "-c:v", "libx264", "-crf", "23", "-preset", "fast", compare)  # fmt: skip
    took = time.time() - t0
    print(
        f"{f.name}: {info['duration']:.1f}s in {took:.0f}s -> {dest.name},"
        f" {compare.name}",
        flush=True,
    )


def stable(src, out):
    out = pathlib.Path(out)
    files = [f for f in inputs(src, VIDEO) if not f.stem.endswith("_stable")]
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            stabilize(f, out, tmp)
