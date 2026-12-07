"""Render an opened .blend file for prod-run.

Run by prod-run as: blender -b --factory-startup <scene.blend> -P blend_render.py -- <out_dir>
Settings come from the environment:
  FRAMES   unset: one still of the current frame; "all": the scene's range;
           "1-120" or "42": that range or frame. Frames go to <out_dir>/frames/.
  SAMPLES  Cycles samples (default: the scene's own).
  RES      resolution scale in percent (default: the scene's own).
  PROD_RESUME=1 (set by prod-run --resume): keep the frames already in frames/.
"""

import os
import sys
import time

import bpy  # provided by Blender

out_dir = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
render = scene.render

if scene.render.engine == "CYCLES":
    # OptiX when its libraries are set up (wsl/optix-setup), else CUDA, else CPU.
    prefs = bpy.context.preferences.addons["cycles"].preferences
    backend = "NONE"
    for candidate in ("OPTIX", "CUDA"):
        prefs.compute_device_type = candidate
        prefs.refresh_devices()
        if any(d.type == candidate for d in prefs.devices):
            backend = candidate
            break
    for d in prefs.devices:
        d.use = d.type == backend
    scene.cycles.device = "CPU" if backend == "NONE" else "GPU"
    print("GPU_BACKEND", backend)
    if os.environ.get("SAMPLES"):
        scene.cycles.samples = int(os.environ["SAMPLES"])
else:
    print("ENGINE", render.engine)

if os.environ.get("RES"):
    render.resolution_percentage = int(os.environ["RES"])

# Textures that are neither packed nor found on this machine render as pink.
for image in bpy.data.images:
    if image.source in {"FILE", "SEQUENCE", "TILED"} and not image.packed_file:
        path = bpy.path.abspath(image.filepath)
        if path and not os.path.exists(path):
            print("MISSING", image.filepath)

# Progress for prod-status: at most one line every 5 s, e.g.
# "PROGRESS 12 Remaining: 00:17.20 | Mem: 117M | Sample 80/256".
_last_progress = [0.0]


def _progress(stats):
    now = time.monotonic()
    if "Sample" in stats and now - _last_progress[0] >= 5:
        _last_progress[0] = now
        print("PROGRESS", bpy.context.scene.frame_current, stats, flush=True)


bpy.app.handlers.render_stats.append(_progress)

render.image_settings.file_format = "PNG"
frames = os.environ.get("FRAMES", "").strip()
if not frames:
    stem = os.path.splitext(bpy.path.basename(bpy.data.filepath))[0] or "render"
    render.filepath = os.path.join(out_dir, f"{stem}.png")
    print("FRAMES", scene.frame_current, "(still)")
    bpy.ops.render.render(write_still=True)
else:
    if frames == "all":
        start, end = scene.frame_start, scene.frame_end
    elif "-" in frames:
        start, end = (int(x) for x in frames.split("-", 1))
    else:
        start = end = int(frames)
    scene.frame_start, scene.frame_end = start, end
    frames_dir = os.path.join(out_dir, "frames")
    render.filepath = os.path.join(frames_dir, "")
    render.use_placeholder = False
    render.use_overwrite = True
    if os.environ.get("PROD_RESUME") == "1":
        # Keep finished frames; Blender skips files that exist (use_overwrite off).
        # A frame cut off while being written lacks the PNG end chunk: render it again.
        done = 0
        for name in sorted(os.listdir(frames_dir)) if os.path.isdir(frames_dir) else []:
            path = os.path.join(frames_dir, name)
            if not name.endswith(".png"):
                continue
            with open(path, "rb") as f:
                f.seek(max(os.path.getsize(path) - 12, 0))
                complete = b"IEND" in f.read()
            if complete:
                done += 1
            else:
                os.remove(path)
                print("RESUME removed incomplete", name)
        render.use_overwrite = False
        print("RESUME", done, "frames already done")
    print("FRAMES", start, end)
    print("PROD_FPS", round(render.fps / render.fps_base, 3))
    bpy.ops.render.render(animation=True)
print("RENDER_DONE")
