"""prod-ai model3d: a 3D model from one picture of an object (TripoSR, MIT
licence, on the GPU; its own venv ~/.local/share/prod/triposr-venv).

  prod-ai model3d <picture|folder> <out>

Settings:
  TEXTURE=1024     baked colour texture size (512-2048); 0 keeps the colours
                   on the corners (vertex colours) and is quicker
  DETAIL=256       marching-cubes grid (128-320): more is finer and heavier
  FILL=0.85        how much of the frame the object fills before TripoSR
                   sees it (0.5-0.95)
  CUTOUT=1         remove the background first (BiRefNet, as prod ai rmbg);
                   0 when the picture is already a cut-out PNG
  TURN=120         frames of the turntable (30 fps, 0: none); SIZE=768 px

Output per picture: <name>.glb (Blender, three.js, web viewers), <name>.usdz
(Quick Look on a Mac or iPhone), <name>.stl (3D printing, longest side 100
mm), <name>_turntable.mp4, <name>_preview.jpg (the cut-out the model saw,
front, three-quarter and side) and model3d.txt.

TripoSR guesses the back from the front: best for one object, whole in the
picture, seen a little from above, on a plain background. People, thin parts
and see-through objects come out rough. A starting point to clean up in
Blender, not a finished model.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from prod_ai import IMAGE, MODELS, inputs
from prod_gen import env_float

HOME = pathlib.Path.home()
TSR_DIR = HOME / ".local/share/prod/triposr"
TSR_PY = HOME / ".local/share/prod/triposr-venv/bin/python"
HERE = pathlib.Path(__file__).resolve().parent
BLENDER = HOME / ".local/bin/blender"
LICENCE = (
    "Made with TripoSR (Stability AI and Tripo AI, MIT licence). The back of the "
    "object is the model's guess."
)


def env_int(name, default, low, high):
    return int(env_float(name, default, low, high))


def cut_out(files, tmp):
    """RGBA cut-outs, BiRefNet on the GPU (or the picture as it is)."""
    if os.environ.get("CUTOUT", "1") == "0":
        return {f: f for f in files}
    os.environ.setdefault("U2NET_HOME", str(MODELS / "rembg"))
    import torch
    from PIL import Image
    from rembg import new_session, remove

    t0 = time.time()
    session = new_session(
        "birefnet-general", providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
    )
    print(f"MODEL rembg birefnet-general loaded in {time.time() - t0:.0f}s", flush=True)
    out = {}
    for f in files:
        cut = remove(Image.open(f).convert("RGB"), session=session)
        if cut.getchannel("A").getbbox() is None:
            sys.exit(f"{f.name}: no object found in the picture")
        out[f] = pathlib.Path(tmp, f"{f.stem}_cutout.png")
        cut.save(out[f])
    del session
    torch.cuda.empty_cache()  # room for TripoSR
    return out


def preview(stem, cutout, size):
    """The cut-out next to the three views, on one strip."""
    from PIL import Image

    views = [Image.open(f"{stem}_view{i}.png").convert("RGB") for i in range(3)]
    cut = Image.open(cutout).convert("RGBA")
    cut.thumbnail((size, size))
    first = Image.new("RGB", (size, size), (41, 41, 43))
    first.paste(cut, ((size - cut.width) // 2, (size - cut.height) // 2), cut)
    strip = Image.new("RGB", (size * 4, size))
    for i, im in enumerate([first, *views]):
        strip.paste(im.resize((size, size)), (i * size, 0))
    strip.save(f"{stem}_preview.jpg", quality=90)
    for i in range(3):
        os.remove(f"{stem}_view{i}.png")


def model3d(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    files = inputs(src, IMAGE)
    if len(files) > 20:
        sys.exit(f"{len(files)} pictures: at most 20 per job")
    texture = env_int("TEXTURE", 1024, 0, 2048)
    if texture and texture < 512:
        sys.exit("TEXTURE must be 0 or 512-2048")
    detail = env_int("DETAIL", 256, 128, 320)
    fill = env_float("FILL", 0.85, 0.5, 0.95)
    turn = env_int("TURN", 120, 0, 600)
    size = env_int("SIZE", 768, 256, 2048)
    if not TSR_PY.exists() or not (MODELS / "triposr/model.ckpt").exists():
        sys.exit("TripoSR is not installed: run ai-setup")
    names, items = set(), []
    for f in files:
        name = f.stem
        while name in names:
            name += "-2"
        names.add(name)
        items.append((f, name))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        cuts = cut_out(files, tmp)
        req = pathlib.Path(tmp, "request.json")
        req.write_text(
            json.dumps(
                {
                    "out": tmp,
                    "model": str(MODELS / "triposr"),
                    "dino": str(MODELS / "dino-vitb16"),
                    "resolution": detail,
                    "texture": texture,
                    "ratio": fill,
                    "items": [{"name": n, "cutout": str(cuts[f])} for f, n in items],
                }
            ),
            encoding="utf-8",
        )
        env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
        env.update(
            PYTHONPATH=str(TSR_DIR),
            HF_HUB_OFFLINE="1",
            EGL_PLATFORM="surfaceless",  # texture baking: GL with no display
            LIBGL_ALWAYS_SOFTWARE="1",
        )
        subprocess.run(
            [str(TSR_PY), str(HERE / "prod_model3d_run.py"), str(req)],
            check=True,
            env=env,
            cwd=TSR_DIR,
        )
        done = {
            d["name"]: d
            for d in json.loads(pathlib.Path(tmp, "result.json").read_text())
        }
        log = [
            f"prod model3d: {len(items)} model(s), texture {texture or 'vertex colours'}, grid {detail}",
            "",
        ]
        for f, name in items:
            d = done[name]
            glb = out / f"{name}.glb"
            shutil.move(pathlib.Path(tmp, d["file"]), glb)
            stem = str(out / name)
            t0 = time.time()
            r = subprocess.run(
                [
                    str(BLENDER),
                    "-b",
                    "--factory-startup",
                    "-P",
                    str(HERE / "prod_model3d_blend.py"),
                    "--",
                    str(glb),
                    stem,
                    str(max(turn, 1)),
                    str(size),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            if r.returncode or not os.path.exists(f"{stem}.usdz"):
                print(r.stdout[-3000:], r.stderr[-2000:], sep="\n")
                sys.exit(f"{name}: Blender could not make the preview and files")
            preview(stem, cuts[f], size)
            frames = pathlib.Path(f"{stem}_frames")
            if turn:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-y",
                        "-framerate",
                        "30",
                        "-i",
                        str(frames / "%04d.png"),
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        "-crf",
                        "18",
                        "-movflags",
                        "+faststart",
                        f"{stem}_turntable.mp4",
                    ],
                    check=True,
                )
            shutil.rmtree(frames, ignore_errors=True)
            log.append(f"{name}: from {f.name}")
            log.append(
                f"  {d['faces']:,} faces, {d['vertices']:,} corners; model {d['took']:.0f}s,"
                f" preview {time.time() - t0:.0f}s"
            )
            log.append(
                f"  {name}.glb  {name}.usdz  {name}.stl  {name}_preview.jpg"
                + (f"  {name}_turntable.mp4" if turn else "")
            )
            print(f"{name}: done", flush=True)
        log += [
            "",
            "Open the .usdz with Quick Look (space bar in Finder) or the .glb in Blender.",
            "The back is a guess: check the turntable before you use or print it.",
            LICENCE,
        ]
        (out / "model3d.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
