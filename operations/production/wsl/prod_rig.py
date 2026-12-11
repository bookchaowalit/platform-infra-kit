"""prod-ai rig: put bones in a 3D model and make it move (UniRig, MIT licence,
on the GPU; its own venv in ~/.local/share/prod/unirig/.venv).

  prod-ai rig <model|folder> <out>

Takes .glb, .gltf, .obj and .fbx files; with none in the project folder, the
.glb files of the project's latest prod model3d run. UniRig
draws a skeleton that fits the shape (animal, toy, character, plant, object)
and works out how much each bone moves each part of the surface. Blender then
moves the bones by themselves (no motion capture): idle, wiggle and hop work
on any shape; walk and run find the legs (prod_rig_gait.py) and step them.

Settings:
  MOVE=idle        idle (breathing, a slow sway), wiggle (lively, ears and
                   tails swing), hop (jumps on the spot), walk or run (on the
                   spot, legs in turn: two legs or four; arms and tail swing
                   too); a list such as MOVE=idle,walk makes one clip each
  FACE=            when the video shows the model's back or side, or walk and
                   run go the wrong way: back turns the model's front round,
                   left or right a quarter turn
  SECONDS=4        length of each clip (2-12); every clip loops
  STRENGTH=1       how far the bones swing (0.3-2)
  SEED=12345       another number draws another skeleton when one is wrong
  SIZE=720         preview video size in pixels (256-1080)
  LIGHT=real       real: the video drawn with real light and shadows (Cycles
                   on the GPU, about 1 s a frame); studio: the quick flat look

Output per model: <name>_rig.glb (the bones, no motion), <name>_<move>.glb and
<name>_<move>.fbx (the bones and the motion: game engines, three.js, Blender,
Unity, Unreal), <name>_<move>.mp4 (the motion, the camera turning slowly),
<name>_bones.jpg (the skeleton over the model) and rig.txt.

The skeleton is the model's guess: check <name>_bones.jpg. One whole object
works best; a scene of many things gets one skeleton across all of them. walk
and run need legs that reach the floor; a model without them gets no walk
(rig.txt says so). These are generic motions, not acting: for that, open the
.fbx in Blender and pose the bones by hand.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from prod_gen import env_float

HOME = pathlib.Path.home()
UNIRIG = HOME / ".local/share/prod/unirig"
UNIRIG_PY = UNIRIG / ".venv/bin/python"
HERE = pathlib.Path(__file__).resolve().parent
BLENDER = HOME / ".local/bin/blender"
MODEL = {".glb", ".gltf", ".obj", ".fbx"}
MOVES = ("idle", "wiggle", "hop", "walk", "run")
FACES = ("front", "back", "left", "right")
LICENCE = (
    "Skeleton and skin weights by UniRig (VAST AI Research and Tsinghua University, "
    "MIT licence); motion made in Blender."
)


def models(src):
    if src.is_file():
        files = [src]
    else:
        files = sorted(p for p in src.iterdir() if p.is_file())
    files = [f for f in files if f.suffix.lower() in MODEL]
    if not files and src.is_dir():
        # none pushed: the models prod model3d made for this project, latest version
        runs = sorted(
            (HOME / "art/renders" / src.name / "model3d").glob("v[0-9][0-9][0-9]")
        )
        if runs:
            files = sorted(runs[-1].glob("*.glb"))
            if files:
                print(f"using the prod model3d models in {runs[-1]}", flush=True)
    if not files:
        sys.exit(
            f"no 3D model (.glb .gltf .obj .fbx) in {src} and no prod model3d result:"
            " push models, or run prod model3d first"
        )
    return files


def unirig(script, args, env, log):
    """One UniRig step; its shell scripts do not stop on errors, so check files."""
    r = subprocess.run(
        ["bash", f"launch/inference/{script}", *args],
        cwd=UNIRIG,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    with log.open("a", encoding="utf-8") as f:
        f.write(f"== {script}\n{r.stdout}\n{r.stderr}\n")
    return r


def front_of(path):
    """The model's front in Blender: prod model3d (TripoSR, saved by trimesh)
    faces +Y; glTF's own rule (+Z, Blender -Y) for everything else."""
    if path.suffix.lower() != ".glb":
        return "-Y"
    with path.open("rb") as f:
        head = f.read(4096)
    return "+Y" if b"mikedh/trimesh" in head else "-Y"


def blender(args):
    r = subprocess.run(
        [str(BLENDER), "-b", "--factory-startup", "-P", *args],
        check=False,
        capture_output=True,
        text=True,
    )
    return r


def rig(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    files = models(src)
    if len(files) > 10:
        sys.exit(f"{len(files)} models: at most 10 per job")
    moves = [
        m.strip().lower()
        for m in os.environ.get("MOVE", "idle").split(",")
        if m.strip()
    ]
    for m in moves:
        if m not in MOVES:
            sys.exit(f"MOVE={m}: use {', '.join(MOVES)}")
    face = os.environ.get("FACE", "").strip().lower()
    if face and face not in FACES:
        sys.exit(f"FACE={face}: use {', '.join(FACES)}")
    seconds = env_float("SECONDS", 4, 2, 12)
    strength = env_float("STRENGTH", 1, 0.3, 2)
    seed = int(env_float("SEED", 12345, 0, 2**31 - 1))
    size = int(env_float("SIZE", 720, 256, 1080))
    light = os.environ.get("LIGHT", "real").strip().lower() or "real"
    if light not in ("real", "studio"):
        sys.exit("LIGHT: real or studio")
    os.environ["PROD_RIG_LIGHT"] = light  # read by prod_rig_blend.py
    if not UNIRIG_PY.exists():
        sys.exit("UniRig is not installed: run ai-setup")

    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    env.update(
        PATH=f"{UNIRIG_PY.parent}:{env.get('PATH', '')}",
        HF_HUB_OFFLINE="1",
        VIRTUAL_ENV=str(UNIRIG_PY.parent.parent),
        PYOPENGL_PLATFORM="egl",  # skin step: pyrender with no display
        EGL_PLATFORM="surfaceless",
        LIBGL_ALWAYS_SOFTWARE="1",
    )
    names = set()
    lines = [
        (
            f"prod rig: {len(files)} model(s), moves {', '.join(moves)}, {seconds:g} s,"
            f" strength {strength:g}, seed {seed}"
        ),
        "",
    ]
    for f in files:
        name = f.stem
        while name in names:
            name += "-2"
        names.add(name)
        t0 = time.time()
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            tmp = pathlib.Path(tmp)
            log = tmp / "unirig.log"
            shutil.rmtree(UNIRIG / "tmp", ignore_errors=True)
            # UniRig reads the file by its suffix: give it a plain name
            inp = tmp / f"in{f.suffix.lower()}"
            shutil.copy(f, inp)
            skel, skin, rigged = (
                tmp / "skeleton.fbx",
                tmp / "skin.fbx",
                tmp / "rigged.glb",
            )
            print(f"{name}: drawing the skeleton", flush=True)
            unirig(
                "generate_skeleton.sh",
                ["--input", str(inp), "--output", str(skel), "--seed", str(seed)],
                env,
                log,
            )
            if skel.exists():
                print(f"{name}: working out the skin weights", flush=True)
                unirig(
                    "generate_skin.sh",
                    ["--input", str(skel), "--output", str(skin)],
                    env,
                    log,
                )
            if skin.exists():
                unirig(
                    "merge.sh",
                    [
                        "--source",
                        str(skin),
                        "--target",
                        str(inp),
                        "--output",
                        str(rigged),
                    ],
                    env,
                    log,
                )
            if not rigged.exists():
                print(log.read_text()[-4000:])
                sys.exit(f"{name}: UniRig could not rig this model")
            took = time.time() - t0
            shutil.copy(rigged, out / f"{name}_rig.glb")
            made = [f"{name}_rig.glb"]
            pictured = False
            for move in moves:
                stem = str(out / f"{name}_{move}")
                print(f"{name}: making the {move} motion", flush=True)
                r = blender(
                    [
                        str(HERE / "prod_rig_blend.py"),
                        "--",
                        str(rigged),
                        stem,
                        move,
                        str(seconds),
                        str(strength),
                        str(size),
                        "0" if pictured else "1",
                        front_of(f),
                        face,
                    ]
                )
                if r.returncode == 3:  # walk or run, and no legs
                    why = [
                        ln for ln in r.stdout.splitlines() if ln.startswith("NOLEGS")
                    ]
                    note = why[-1].removeprefix("NOLEGS ") if why else "no legs"
                    print(f"{name}: no {move}: no legs found ({note})", flush=True)
                    lines.append(f"{name}: no {move}: no legs found ({note})")
                    for leftover in (f"{stem}.glb", f"{stem}.fbx"):
                        pathlib.Path(leftover).unlink(missing_ok=True)
                    continue
                body = [ln for ln in r.stdout.splitlines() if ln.startswith("body ")]
                if body:
                    lines.append(f"{name}: {move}: {body[-1].removeprefix('body ')}")
                if r.returncode or not os.path.exists(f"{stem}.glb"):
                    print(r.stdout[-3000:], r.stderr[-2000:], sep="\n")
                    sys.exit(f"{name}: Blender could not make the {move} motion")
                frames = pathlib.Path(f"{stem}_frames")
                bones_png = pathlib.Path(f"{stem}_bones.png")
                if bones_png.exists():
                    jpg = out / f"{name}_bones.jpg"
                    bones_picture(frames / "0001.png", bones_png, jpg)
                    made.append(jpg.name)
                    pictured = True
                    info = [
                        ln for ln in r.stdout.splitlines() if ln.startswith("bones ")
                    ]
                    if info:
                        lines.append(f"{name}: {info[-1].split()[1]} bones")
                encode(frames, f"{stem}.mp4")
                made += [
                    f"{name}_{move}.glb",
                    f"{name}_{move}.fbx",
                    f"{name}_{move}.mp4",
                ]
        lines.append(
            f"{name}: from {f.name}; rig {took:.0f}s, all {time.time() - t0:.0f}s"
        )
        lines.append("  " + "  ".join(made))
        print(f"{name}: done", flush=True)
    lines += [
        "",
        "Check <name>_bones.jpg: the skeleton is the model's guess (SEED=<n> draws another).",
        "The .glb plays in three.js and game engines; the .fbx opens in Blender, Unity, Unreal.",
        LICENCE,
    ]
    (out / "rig.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def bones_picture(frame, bones, jpg):
    """The model faded, the skeleton on top, beside the model as it is."""
    from PIL import Image

    model = Image.open(frame).convert("RGB")
    sticks = Image.open(bones).convert("RGBA")
    faded = Image.blend(model, Image.new("RGB", model.size, (235, 235, 238)), 0.55)
    faded.paste(sticks, (0, 0), sticks)
    both = Image.new("RGB", (model.width * 2, model.height))
    both.paste(model, (0, 0))
    both.paste(faded, (model.width, 0))
    both.save(jpg, quality=90)
    bones.unlink()


def encode(frames, mp4):
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-framerate",
            "24",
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
            mp4,
        ],
        check=True,
    )
    shutil.rmtree(frames, ignore_errors=True)
