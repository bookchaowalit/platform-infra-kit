"""Footage library: B-roll and other clips, found by what they show or say.

Library: ~/art/footage/<name>.<ext> with library.json (length, size, shots,
tags, where the clip comes from, what is said in it) and _index/<name>.npz (a
picture fingerprint every few seconds of every shot). Fingerprints come from
SigLIP 2 (google/siglip2-so400m-patch16-256, offline), which reads Thai and
English descriptions alike; speech is written down by Whisper. Indexing runs
as a queued GPU job; searching runs on the CPU in a few seconds.

  prod-footage                        list the clips
  prod-footage add <file>... [TAGS=a,b] [SOURCE='text']
                                      add videos or pictures and queue the job
                                      that indexes them (a file in
                                      ~/art/footage/_incoming/ is moved in,
                                      any other is copied)
  prod-footage find <words> [--n 8] [--sheet out.jpg]
                                      moments that look like the words, and
                                      moments where the words are said; each
                                      hit is name@start-end
  prod-footage use <name@start-end>... <project> [PAD=0]
                                      cut those moments into ~/art/inbox/<project>/
                                      (for prod ai assemble and the other tools)
  prod-footage tag <name> [TAGS=a,b] [SOURCE='text']
  prod-footage rm <name>              take a clip out and delete its file
  prod-footage reindex [<name>...]    index again (all clips when none named)
  prod-footage index <out>            the queued job itself (jobs/footage.sh)

Settings for the index job (environment):
  STEP=3           seconds between fingerprints inside a shot
  SCENE=0.3        how big a picture change starts a new shot (0.1-0.9); a
                   crossfade counts too: the picture 1 s apart changed this
                   much (x100) and the middle is a mix of both sides
  SPEECH=auto      write down what is said (auto, or 0 to skip)
  SPEECH_LANG=auto language of the speech (th, en or auto)
"""

import datetime
import hashlib
import itertools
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

from prod_ai import (
    IMAGE,
    VIDEO,
    has_audio,
    load_audio,
    nvenc_ok,
    video_info,
    whisper_model,
)

PROD_ROOT = pathlib.Path(os.environ.get("PROD_ROOT", pathlib.Path.home() / "art"))
ROOT = PROD_ROOT / "footage"
INDEX = ROOT / "library.json"
INCOMING = ROOT / "_incoming"
VECS = ROOT / "_index"
THUMBS = ROOT / "_thumbs"
INBOX = PROD_ROOT / "inbox"
MODEL = "google/siglip2-so400m-patch16-256"
SIZE = 256  # the model's picture size: frames are squashed to it, as it was trained
TEXT_LEN = 64
MAX_FRAMES = 1500  # per clip; a longer clip gets fingerprints further apart
WEAK = 0.06  # below this nothing on screen looks much like the words
# Words for the automatic tags in the list (English; searching takes any words).
LABELS = [
    "city street", "buildings", "nature", "forest", "mountains", "beach", "sea",
    "river", "sky", "sunset", "night", "rain", "snow", "aerial view", "people",
    "crowd", "a person talking", "hands", "food", "cooking", "coffee", "office",
    "computer", "phone", "car", "traffic", "market", "shop", "temple", "home",
    "kitchen", "animals", "flowers", "sport", "music", "text on screen",
]  # fmt: skip
HIT_RE = re.compile(r"^([a-z0-9][a-z0-9._-]*)@(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)$")


# ---------------------------------------------------------------- library file


def load():
    if INDEX.exists():
        return json.loads(INDEX.read_text())
    return {}


def save(lib):
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = INDEX.with_suffix(".tmp")
    tmp.write_text(json.dumps(lib, ensure_ascii=False, indent=1))
    tmp.replace(INDEX)


def update(name, entry):
    """Write one clip's entry into the library as it is on disk now (a tag or
    rm run while the index job works is kept)."""
    lib = load()
    if entry is None:
        lib.pop(name, None)
    else:
        lib[name] = entry
    save(lib)


def slug(stem, taken):
    base = re.sub(r"[^a-z0-9._-]+", "-", stem.lower()).strip("-._")[:40]
    if not base:  # a name in Thai, for example
        base = "clip-" + hashlib.sha256(stem.encode()).hexdigest()[:6]
    name, n = base, 2
    while name in taken:
        name, n = f"{base}-{n}", n + 1
    return name


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def mmss(s):
    s = float(s)
    return (
        f"{int(s // 60)}:{s % 60:04.1f}"
        if s < 600
        else f"{int(s // 60)}:{int(s % 60):02d}"
    )


def settings(args, allowed):
    """KEY=VALUE arguments into a dict; anything else stays in the list."""
    found, rest = {}, []
    for a in args:
        k, sep, v = a.partition("=")
        if sep and k in allowed:
            found[k] = v
        elif sep and k.isupper():
            sys.exit(f"unknown setting {k} (use {', '.join(allowed)})")
        else:
            rest.append(a)
    return found, rest


def split_tags(text):
    return [t.strip().lower() for t in text.split(",") if t.strip()]


def env_float(name, default, low, high):
    raw = os.environ.get(name, str(default))
    try:
        value = float(raw)
    except ValueError:
        sys.exit(f"{name} must be a number: {raw}")
    if not low <= value <= high:
        sys.exit(f"{name} must be between {low} and {high}: {raw}")
    return value


# ---------------------------------------------------------------- model

_model = None


def siglip(device):
    """(model, processor, device). On the GPU in half precision for the index
    job; on the CPU for a search (the GPU may be busy with a render)."""
    global _model
    if _model is None:
        import torch
        from huggingface_hub.utils import logging as hub_logging
        from transformers import AutoModel, AutoProcessor
        from transformers.utils import logging as tf_logging

        hub_logging.set_verbosity_error()
        tf_logging.set_verbosity_error()  # token-id notices in the model's config
        tf_logging.disable_progress_bar()
        if device == "cuda" and not torch.cuda.is_available():
            device = "cpu"
        dtype = torch.float16 if device == "cuda" else torch.float32
        if device == "cpu":
            torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
        model = AutoModel.from_pretrained(MODEL, dtype=dtype).to(device).eval()
        _model = (model, AutoProcessor.from_pretrained(MODEL), device)
    return _model


def unit(x):
    x = np.asarray(x, dtype=np.float32)
    return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-9)


def pooled(out):
    return getattr(out, "pooler_output", out)  # transformers 5 returns an output object


def text_vectors(texts, device="cpu"):
    import torch

    model, proc, device = siglip(device)
    batch = proc(
        text=[t.lower() for t in texts],  # trained on lower-case text
        return_tensors="pt",
        padding="max_length",
        max_length=TEXT_LEN,
        truncation=True,
    ).to(device)
    with torch.inference_mode():
        return unit(pooled(model.get_text_features(**batch)).float().cpu().numpy())


def image_vectors(frames, device="cuda"):
    """Fingerprints of SIZE x SIZE RGB frames (uint8 arrays), 32 at a time."""
    import torch

    model, proc, device = siglip(device)
    out = []
    for i in range(0, len(frames), 32):
        batch = proc(images=frames[i : i + 32], return_tensors="pt")
        pix = batch["pixel_values"].to(device, dtype=next(model.parameters()).dtype)
        with torch.inference_mode():
            out.append(
                pooled(model.get_image_features(pixel_values=pix)).float().cpu().numpy()
            )
    return unit(np.concatenate(out))


# ---------------------------------------------------------------- pictures


def frame(path, t, size=(SIZE, SIZE)):
    """One RGB frame at t seconds (an image file: the picture), as a uint8
    array of the given (w, h); h=-1 keeps the shape."""
    w, h = size
    vf = f"scale={w}:{h}:flags=bicubic" if h > 0 else f"scale={w}:-2:flags=bicubic"
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error"]
    if t > 0:
        cmd += ["-ss", f"{t:.3f}"]
    cmd += [
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-vf",
        vf,
        "-f",
        "image2pipe",
        "-c:v",
        "png",
        "-",
    ]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    if not raw and t > 0:  # past the last frame: take the one before
        return frame(path, max(0.0, t - 0.5), size)
    from io import BytesIO

    from PIL import Image

    return np.array(Image.open(BytesIO(raw)).convert("RGB"))  # a writable copy


def shots(path, length, scene):
    """[(start, end)] cut where the picture changes; shots under a second join
    the one before."""
    out = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(path),
            "-an",
            "-vf",
            f"scale=320:-2,select='gt(scene,{scene})',showinfo",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stderr
    cuts = [float(m.group(1)) for m in re.finditer(r"pts_time:([\d.]+)", out)]
    cuts = sorted(cuts + fades(path, scene * 100))
    edges = [0.0]
    for c in cuts:
        if c - edges[-1] >= 1.0 and length - c >= 1.0:
            edges.append(c)
    edges.append(length)
    return list(itertools.pairwise(edges))


FADE_FPS = 4  # small frames a second looked at for crossfades
FADE_GAP = 4  # frames compared: 1 s apart


def fades(path, thr, maxres=0.35):
    """Seconds where one shot dissolves into the next: ffmpeg's scene score
    compares neighbouring frames, which change little in a slow crossfade.
    Frames 1 s apart that differ by more than thr (mean of 0-255) mark a
    change; it is a crossfade when the frame between them is a mix of the two
    (a pan or someone moving is not, and stays one shot). The cut goes where
    the mix is half and half."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-an", "-vf"]
        + [f"fps={FADE_FPS},scale=32:32", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
        check=True,
        capture_output=True,
    ).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 32 * 32 * 3).astype(np.float32)
    k = FADE_GAP
    diff = np.zeros(len(fr))
    for i in range(k, len(fr)):
        diff[i] = np.abs(fr[i] - fr[i - k]).mean()

    def mix(m, a, b):
        ab = a - b
        share = float(np.clip(((m - b) * ab).sum() / max((ab * ab).sum(), 1e-6), 0, 1))
        rest = np.abs(m - (share * a + (1 - share) * b)).mean()
        return share, rest / max(np.abs(ab).mean(), 1e-6)

    out = []
    for i in range(k, len(fr)):
        if diff[i] < thr or diff[i] < diff[max(k, i - k) : i + k + 1].max():
            continue
        a, b = fr[i - k], fr[i]
        if mix(fr[i - k // 2], a, b)[1] >= maxres:
            continue
        j = next(j for j in range(i - k + 1, i + 1) if mix(fr[j], a, b)[0] <= 0.5)
        out.append((j - 0.5) / FADE_FPS)
    return out


def frame_times(shot_list, step):
    """[(shot number, time)] spread evenly inside each shot."""
    out = []
    for i, (a, b) in enumerate(shot_list):
        n = max(1, math.ceil((b - a) / step))
        out += [(i, a + (b - a) * (k + 0.5) / n) for k in range(n)]
    return out


def sheet(tiles, dest, cols=4, width=360):
    """Contact sheet: [(RGB array, label)] in a grid, labels under each."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=16)
    cols = min(cols, len(tiles))
    imgs = [Image.fromarray(a) for a, _ in tiles]
    cell_h = max(round(i.height * width / i.width) for i in imgs) + 30
    rows = math.ceil(len(tiles) / cols)
    out = Image.new(
        "RGB", (cols * (width + 8) + 8, rows * (cell_h + 8) + 8), (24, 24, 28)
    )
    draw = ImageDraw.Draw(out)
    for k, (img, (_, label)) in enumerate(zip(imgs, tiles)):
        x, y = 8 + (k % cols) * (width + 8), 8 + (k // cols) * (cell_h + 8)
        img = img.resize((width, round(img.height * width / img.width)))
        out.paste(img, (x, y))
        draw.text((x + 2, y + img.height + 6), label, fill=(230, 230, 234), font=font)
    out.save(dest, quality=88)


# ---------------------------------------------------------------- speech

_whisper = None


def speech(path, lang):
    """[[start, end, text]] of what is said, or [] (no speech found)."""
    global _whisper
    if _whisper is None:
        _whisper = whisper_model("large-v3-turbo")
    segments, _info = _whisper.transcribe(
        load_audio(path),
        language=None if lang == "auto" else lang,
        beam_size=5,
        vad_filter=True,
        condition_on_previous_text=False,
        temperature=0.0,  # one try: retries at higher temperatures doubled the time on Thai, same words
    )
    out = []
    for s in segments:
        text = " ".join(s.text.split())
        # B-roll sound (wind, traffic, music) can come out as made-up words.
        if text and s.no_speech_prob < 0.6 and s.avg_logprob > -1.0:
            out.append([round(s.start, 2), round(s.end, 2), text])
    return out


# ---------------------------------------------------------------- index job


def index_one(f, name, meta, out_dir):
    """Fingerprint, shots, thumbnails and speech of one file; the library
    entry. f is the clip's file in the library."""
    t0 = time.time()
    is_image = f.suffix.lower() in IMAGE
    if is_image:
        from PIL import Image

        with Image.open(f) as im:
            w, h = im.size
        length, fps, shot_list, times = 0.0, 0, [(0.0, 0.0)], [(0, 0.0)]
    else:
        info = video_info(f)
        if info is None or info["duration"] <= 0:
            print(f"{f.name}: no picture or no length; skipped", flush=True)
            return None
        w, h, length = info["w"], info["h"], info["duration"]
        fps = round(float(info["fps"]), 3)
        shot_list = shots(f, length, env_float("SCENE", 0.3, 0.1, 0.9))
        step = env_float("STEP", 3, 0.5, 60)
        step = max(step, length / MAX_FRAMES)
        times = frame_times(shot_list, step)
    frames = [frame(f, t) for _, t in times]
    vecs = image_vectors(frames)
    VECS.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        VECS / f"{name}.npz",
        times=np.array([t for _, t in times], dtype=np.float32),
        shot=np.array([i for i, _ in times], dtype=np.int32),
        vectors=vecs.astype(np.float16),
    )
    # One thumbnail per shot, from its middle, for the sheets.
    tdir = THUMBS / name
    shutil.rmtree(tdir, ignore_errors=True)
    tdir.mkdir(parents=True)
    from PIL import Image

    tiles = []
    for i, (a, b) in enumerate(shot_list):
        img = frame(f, (a + b) / 2, (320, -1))
        Image.fromarray(img).save(tdir / f"{i:03d}.jpg", quality=85)
        tiles.append((img, f"{name} #{i + 1} {mmss(a)}"))
    auto = auto_tags(vecs, [i for i, _ in times])
    said = []
    if not is_image and os.environ.get("SPEECH", "auto") != "0" and has_audio(f):
        said = speech(f, os.environ.get("SPEECH_LANG", "auto"))
    entry = {
        "file": f.name,
        "original": meta.get("original", f.name),
        "kind": "image" if is_image else "video",
        "seconds": round(length, 2),
        "width": w,
        "height": h,
        "fps": fps,
        "shots": [[round(a, 2), round(b, 2)] for a, b in shot_list],
        "speech": said,
        "tags": meta.get("tags", []),
        "auto": auto,
        "source": meta.get("source", ""),
        "added": meta.get("added", datetime.date.today().isoformat()),
        "sha256": meta["sha256"],
        "model": MODEL,
        "frames": len(times),
    }
    took = time.time() - t0
    print(
        f"{name}: {mmss(length)}, {w}x{h}, {len(shot_list)} shot(s), "
        f"{len(times)} fingerprints, {len(said)} spoken line(s), {took:.0f}s",
        flush=True,
    )
    return entry, tiles


def auto_tags(vecs, shot_of):
    """Labels for the list: what each shot looks most like (its average
    picture), the longest shots first, at most 5."""
    labels = text_vectors([f"a photo of {x}" for x in LABELS], "cuda")
    shot_of = np.asarray(shot_of)
    counts = np.bincount(shot_of)
    out = []
    for k in np.argsort(-counts):
        if counts[k] == 0:
            break
        best = LABELS[int(np.argmax(labels @ unit(vecs[shot_of == k].mean(0))))]
        if best not in out:
            out.append(best)
    return out[:5]


def cmd_index(args):
    """The job: everything in _incoming, then clips marked for reindex."""
    if len(args) != 1:
        sys.exit("usage: prod-footage index <out folder>")
    out_dir = pathlib.Path(args[0])
    out_dir.mkdir(parents=True, exist_ok=True)
    lib = load()
    work = []  # (path in library, name, meta, is_new)
    if INCOMING.exists():
        for f in sorted(INCOMING.iterdir()):
            if f.name.startswith(".") or f.suffix == ".json":
                continue
            if f.suffix.lower() not in VIDEO | IMAGE:
                print(
                    f"{f.name}: not a video or picture; left in _incoming", flush=True
                )
                continue
            mfile = f.with_name(f.name + ".json")
            meta = json.loads(mfile.read_text()) if mfile.exists() else {}
            meta.setdefault("original", f.name)
            meta.setdefault("sha256", sha256(f))
            known = {t["sha256"]: n for n, t in lib.items()}
            if meta["sha256"] in known:
                print(
                    f"{f.name}: already in the library as {known[meta['sha256']]}",
                    flush=True,
                )
                f.unlink()
                mfile.unlink(missing_ok=True)
                continue
            name = slug(
                pathlib.Path(meta["original"]).stem, set(lib) | {w[1] for w in work}
            )
            dest = ROOT / f"{name}{f.suffix.lower()}"
            shutil.move(f, dest)
            mfile.unlink(missing_ok=True)
            work.append((dest, name, meta, True))
    for name, t in sorted(lib.items()):
        if t.get("reindex") or not (VECS / f"{name}.npz").exists():
            meta = {k: t[k] for k in ("original", "tags", "source", "added", "sha256")}
            work.append((ROOT / t["file"], name, meta, False))
    if not work:
        print("nothing to index (prod footage add <files>)")
        return
    report, tiles = [], []
    for path, name, meta, is_new in work:
        try:
            done = index_one(path, name, meta, out_dir)
        except subprocess.CalledProcessError as e:
            err = (e.stderr or b"").decode(errors="replace").strip().splitlines()[-1:]
            print(f"{name}: could not read it ({' '.join(err)})", flush=True)
            done = None
        if done is None:
            if is_new:  # back to _incoming, so it is not lost
                INCOMING.mkdir(parents=True, exist_ok=True)
                shutil.move(path, INCOMING / meta["original"])
            continue
        entry, clip_tiles = done
        update(name, entry)
        tiles += clip_tiles
        report.append(line(name, entry))
    (out_dir / "added.txt").write_text("\n".join(report) + "\n")
    if tiles:
        sheet(tiles[:80], out_dir / "footage_sheet.jpg")
    if len(tiles) > 80:
        print(f"footage_sheet.jpg shows the first 80 of {len(tiles)} shots")
    if INCOMING.exists() and not any(INCOMING.iterdir()):
        INCOMING.rmdir()


# ---------------------------------------------------------------- commands


def line(name, t):
    size = f"{t['width']}x{t['height']}"
    what = (
        "picture"
        if t["kind"] == "image"
        else f"{mmss(t['seconds'])}, {len(t['shots'])} shot(s)"
    )
    tags = ", ".join(t["tags"] + [x for x in t["auto"] if x not in t["tags"]])
    talk = f", speech ({len(t['speech'])} lines)" if t["speech"] else ""
    out = f"{name:<30} {what}, {size}{talk}\n{'':<30} {tags}"
    if name.startswith("clip-"):
        out += f"\n{'':<30} file: {t['original']}"
    if t.get("source"):
        out += f"\n{'':<30} source: {t['source']}"
    return out


def cmd_list(_args):
    lib = load()
    if not lib:
        print(
            "no footage yet (prod footage add <files> [TAGS=a,b] [SOURCE='where from'])"
        )
        return
    for name in sorted(lib):
        print(
            line(name, lib[name])
            + ("  (waiting to be indexed again)" if lib[name].get("reindex") else "")
        )
    videos = [t for t in lib.values() if t["kind"] == "video"]
    total = sum(t["seconds"] for t in videos)
    print(
        f"{len(videos)} clip(s), {mmss(total)} in all, {len(lib) - len(videos)} picture(s), in {ROOT}"
    )
    pending = (
        [f for f in INCOMING.glob("*") if f.suffix != ".json"]
        if INCOMING.exists()
        else []
    )
    if pending:
        print(f"{len(pending)} file(s) waiting in _incoming for the index job")


def queue(reason):
    """Start the index job in the GPU queue (it alerts the phone when done)."""
    job = pathlib.Path.home() / ".local/share/prod/jobs/footage.sh"
    run = subprocess.run(
        [
            str(pathlib.Path.home() / ".local/bin/prod-run"),
            str(job),
            "footage/index",
            "--detach",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if run.returncode:
        sys.exit(f"could not queue the index job:\n{run.stderr.strip()}")
    print(f"{reason}; queued job footage/index (prod status, prod log footage/index)")


def cmd_add(args):
    opts, files = settings(args, ("TAGS", "SOURCE"))
    if not files:
        sys.exit("usage: prod-footage add <file>... [TAGS=a,b] [SOURCE='text']")
    INCOMING.mkdir(parents=True, exist_ok=True)
    lib = load()
    known = {t["sha256"]: n for n, t in lib.items()}
    added = 0
    for arg in files:
        f = pathlib.Path(arg)
        if not f.is_file():
            f = INCOMING / arg
        if not f.is_file():
            sys.exit(f"not found: {arg}")
        if f.suffix.lower() not in VIDEO | IMAGE:
            sys.exit(
                f"{f.name}: not a video or picture ({', '.join(sorted(VIDEO | IMAGE))})"
            )
        digest = sha256(f)
        if digest in known:
            print(f"{f.name}: already in the library as {known[digest]}")
            if f.parent == INCOMING:
                f.unlink()
            continue
        dest = INCOMING / f.name
        if f.parent != INCOMING:
            if dest.exists():
                sys.exit(f"{f.name} is already waiting in {INCOMING}")
            try:
                os.link(f, dest)  # same disk: no copy needed
            except OSError:
                shutil.copy2(f, dest)
        meta = {
            "original": f.name,
            "sha256": digest,
            "tags": split_tags(opts.get("TAGS", "")),
            "source": opts.get("SOURCE", "").strip(),
            "added": datetime.date.today().isoformat(),
        }
        dest.with_name(dest.name + ".json").write_text(
            json.dumps(meta, ensure_ascii=False)
        )
        known[digest] = f.name
        added += 1
    if added:
        queue(f"{added} file(s) waiting")


def query_words(text):
    return [w for w in text.lower().split() if w]


def heard(word, text):
    """The word is in the text, or something close to it is: Whisper often
    gets one Thai sound wrong ("กาแฟริบ" for "กาแฟดริป"). Thai words of 4
    letters or more may differ by about a quarter; English ones must match."""
    if word in text:
        return True
    if len(word) < 4 or not re.search("[\u0e00-\u0e7f]", word):
        return False
    from difflib import SequenceMatcher

    for size in (len(word) - 1, len(word), len(word) + 1):
        for i in range(max(1, len(text) - size + 1)):
            if SequenceMatcher(None, word, text[i : i + size]).ratio() >= 0.75:
                return True
    return False


def search(lib, words, n):
    """(looks: [(score, name, a, b, best_t)], said: [(name, a, b, text)])."""
    q = text_vectors([words])[0]
    qwords = query_words(words)
    looks = []
    for name, t in lib.items():
        npz = VECS / f"{name}.npz"
        if not npz.exists():
            continue
        data = np.load(npz)
        scores = data["vectors"].astype(np.float32) @ q
        bonus = 0.03 * sum(w in t["tags"] for w in qwords)
        best = {}
        for s, k, tm in zip(scores, data["shot"], data["times"]):
            if k not in best or s > best[k][0]:
                best[k] = (float(s), float(tm))
        clip_hits = []
        for k, (s, tm) in best.items():
            a, b = t["shots"][k]
            if b - a > 12:  # a long shot: the 8 s around its best moment
                a = max(a, tm - 4)
                b = min(t["shots"][k][1], a + 8)
            clip_hits.append((s + bonus, name, a, b, tm))
        looks += sorted(clip_hits, reverse=True)[:3]  # at most 3 per clip
    said = [
        (name, a, b, text)
        for name, t in lib.items()
        for a, b, text in t["speech"]
        if qwords and all(heard(w, text.lower()) for w in qwords)
    ]
    return sorted(looks, reverse=True)[:n], said[:n]


def hit_id(name, a, b):
    return f"{name}@{a:.1f}-{b:.1f}"


def cmd_find(args):
    n, dest, words = 8, None, []
    it = iter(args)
    for a in it:
        if a == "--n":
            n = int(next(it, "8"))
        elif a == "--sheet":
            dest = next(it, None)
        else:
            words.append(a)
    words = " ".join(words).strip()
    if not words:
        sys.exit("usage: prod-footage find <words> [--n 8] [--sheet out.jpg]")
    lib = {k: v for k, v in load().items() if not v.get("reindex")}
    if not lib:
        sys.exit("no indexed footage yet (prod footage add <files>)")
    looks, said = search(lib, words, n)
    print(f"looks like {words!r}:")
    # Far below the best hit is noise: keep those only when all are weak.
    looks = [h for h in looks if h[0] >= min(WEAK, looks[0][0] - 0.05)] if looks else []
    if looks and looks[0][0] < WEAK:
        looks = looks[:3]
    for k, (s, name, a, b, _tm) in enumerate(looks, 1):
        t = lib[name]
        where = "picture" if t["kind"] == "image" else f"{mmss(a)}-{mmss(b)}"
        print(f" {k:>2}. {s:5.2f}  {hit_id(name, a, b):<34} {where}")
    if not looks or looks[0][0] < WEAK:
        print("    (weak: nothing in the library looks much like this)")
    if said:
        print(f"said {words!r}:")
        for name, a, b, text in said:
            print(f"      {hit_id(name, a, b):<34} {text[:70]}")
    if dest and looks:
        tiles = []
        for k, (s, name, a, b, tm) in enumerate(looks, 1):
            img = frame(ROOT / lib[name]["file"], tm, (360, -1))
            tiles.append((img, f"{k}. {hit_id(name, a, b)}  {s:.2f}"))
        sheet(tiles, dest)
        print(f"sheet: {dest}")


def cut(t, src, dest, a, b):
    if t["kind"] == "image":
        shutil.copy2(src, dest)
        return
    enc = (
        ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "18"]
        if nvenc_ok()
        else ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
    )
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{a:.3f}",
            "-i",
            str(src),
            "-t",
            f"{b - a:.3f}",
            *enc,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        check=True,
    )


def cmd_use(args):
    opts, rest = settings(args, ("PAD",))
    if len(rest) < 2:
        sys.exit("usage: prod-footage use <name@start-end>... <project> [PAD=0]")
    project, hits = rest[-1], rest[:-1]
    if not re.fullmatch(r"[A-Za-z0-9._-]+", project):
        sys.exit("project: letters, digits, . _ - only")
    try:
        pad = float(opts.get("PAD", 0))
    except ValueError:
        sys.exit(f"PAD must be seconds: {opts['PAD']}")
    if not 0 <= pad <= 10:
        sys.exit("PAD must be 0-10 seconds")
    lib = load()
    jobs = []
    for h in hits:
        m = HIT_RE.match(h)
        if not m:
            sys.exit(f"not a hit (name@start-end, as prod footage find prints it): {h}")
        name, a, b = m.group(1), float(m.group(2)), float(m.group(3))
        if name not in lib:
            sys.exit(f"no clip {name!r} in the library")
        t = lib[name]
        if t["kind"] == "video":
            a, b = max(0.0, a - pad), min(t["seconds"], b + pad)
            if b - a < 0.2:
                sys.exit(f"{h}: too short")
        jobs.append((name, t, a, b))
    folder = INBOX / project
    folder.mkdir(parents=True, exist_ok=True)
    for name, t, a, b in jobs:
        src = ROOT / t["file"]
        if t["kind"] == "image":
            dest = folder / f"{name}{src.suffix}"
        else:
            dest = folder / f"{name}_{a:.1f}-{b:.1f}.mp4"
        cut(t, src, dest, a, b)
        credit = f" (source: {t['source']})" if t.get("source") else ""
        print(f"{dest.name} -> ~/art/inbox/{project}/{credit}")


def named(lib, args, usage):
    if not args or args[0] not in lib:
        sys.exit(f"{usage}\nno clip {args[0]!r}" if args else usage)
    return args[0]


def cmd_tag(args):
    opts, rest = settings(args, ("TAGS", "SOURCE"))
    lib = load()
    name = named(lib, rest, "usage: prod-footage tag <name> [TAGS=a,b] [SOURCE='text']")
    if not opts:
        sys.exit("give TAGS=a,b and/or SOURCE='text'")
    if "TAGS" in opts:
        lib[name]["tags"] = split_tags(opts["TAGS"])
    if "SOURCE" in opts:
        lib[name]["source"] = opts["SOURCE"].strip()
    save(lib)
    print(line(name, lib[name]))


def cmd_rm(args):
    lib = load()
    name = named(lib, args, "usage: prod-footage rm <name>")
    (ROOT / lib[name]["file"]).unlink(missing_ok=True)
    (VECS / f"{name}.npz").unlink(missing_ok=True)
    shutil.rmtree(THUMBS / name, ignore_errors=True)
    del lib[name]
    save(lib)
    print(f"removed {name}")


def cmd_reindex(args):
    lib = load()
    names = args or list(lib)
    for n in names:
        if n not in lib:
            sys.exit(f"no clip {n!r}")
        lib[n]["reindex"] = True
    if not names:
        sys.exit("no footage yet")
    save(lib)
    queue(f"{len(names)} clip(s) to index again")


COMMANDS = {
    "add": cmd_add,
    "find": cmd_find,
    "use": cmd_use,
    "tag": cmd_tag,
    "rm": cmd_rm,
    "reindex": cmd_reindex,
    "index": cmd_index,
}


def cli(args):
    if not args:
        return cmd_list(args)
    if args[0] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[args[0]](args[1:])
