"""prod score: a 0-100 score for the pictures, videos and sound of every job, so
weak work shows before it goes to a client or a post. Offline, on WSL.

  prod-ai score <job folder> [--no-ai] [--fresh] [--auto]
  prod-ai score report [--days 7] [--notify | --json]
  prod-ai score rate <job folder> <1-5> [--file NAME] [--note TEXT]
  prod-ai score test <job or project>... [--undo]

Each file gets up to five parts, each 0-5; its score is their weighted mean x 20:

  tech     measured: pictures sharpness, exposure, size; videos prod qc's FAIL
           and WARN plus frame sharpness; sound loudness, peak, silence
  quality  Qwen3-VL-2B asked "is this a high-quality, professional-looking
           picture?" (yes/no; the score is how sure it is, its log-odds); videos:
           3 frames
  framing  the same model: "is the main subject clear and well framed?"
  brief    only when the job had a prompt: the model asked about each piece
           of the prompt, plus SigLIP 2 (picture and prompt match); sound: CLAP
  speech   only for tts, dub and talk: Whisper writes down what is said and it
           is compared with the script (character error rate)

A cartoon clip (prod ai stickman) has its own parts instead of quality and framing: clear, light,
text and seen (prod_cartoon_score.py), and only the finished clip counts, not its music or effects.

Weights: tech 1, quality 2, framing 1, brief 2, speech 2, and no higher than the
weakest part allows (40 + 20 x it). The job's score is the mean of its files. 85+ very good, 70+ fine, 50+ needs a fix, below 50 fails.

Results: <job>/_score.json and _score.txt, and one line per run in
~/art/scores/scores.jsonl. `rate` keeps the owner's own 1-5 in ratings.jsonl;
`report` puts both side by side, so the thresholds below can be tuned when the
AI and the owner disagree. Test runs (a job run with TEST=1, a job or project
listed by `test` (scores/tests.txt), or a folder outside ~/art/renders) are scored as usual but
left out of `report`, so the weekly numbers are about real work. --no-ai
measures only (no GPU). prod-run scores
every job by itself (--auto) while it still holds the GPU (SCORE=0: not).
"""

import argparse
import fcntl
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import time
import unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import prod_cartoon_score as cs  # noqa: E402

VERSION = 2  # bump when the scoring changes, so old results are measured again
ROOT = pathlib.Path(os.environ.get("PROD_ROOT", pathlib.Path.home() / "art"))
STORE = ROOT / "scores"
LOCK = pathlib.Path.home() / ".cache/prod/gpu.lock"

VL_ID, VL_REV = "Qwen/Qwen3-VL-2B-Instruct", "89644892e4d85e24eaac8bacfd4f463576704203"
SIG_ID, SIG_REV = (
    "google/siglip2-so400m-patch16-256",
    "e8708ab72d125807e45b36fb7d4e0aacbb59f379",
)
CLAP_ID, CLAP_REV = (
    "laion/clap-htsat-unfused",
    "8fa0f1c6d0433df6e97c127f64b2a1d6c0dcda8a",
)

IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO = {".wav", ".flac", ".mp3", ".m4a", ".aac", ".ogg"}
# One file per name: the first of these wins (a .wav and its .mp3 are one take).
PREFER = [".png", ".tif", ".tiff", ".jpg", ".jpeg", ".webp", ".bmp",
          ".mp4", ".mov", ".m4v", ".mkv", ".webm",
          ".wav", ".flac", ".m4a", ".mp3", ".aac", ".ogg"]  # fmt: skip
# Files the tools make for checking, not as the work itself.
HELPERS = re.compile(
    r"(_mask|_check|_compare|_proof|_safe|_matte|_alpha_preview)$|^(grade|contact_sheet|sheet|multicam)$|_bones$"
)
# Helpers that only some tools make, by name ending (or whole name): a .blend job or
# a picture may well be called demo_sheet.mp4 or product.jpg and be the work itself.
TOOL_HELPERS = {
    "motion": ("_depth",),  # depth map
    "studio": ("_ab",),  # before | after take
    "autoedit": ("_ab",),
    "layout": ("_sheet",),  # contact sheets
    "mockup": ("_sheet",),
    "footage": ("_sheet",),
    "animate": ("_sheet",),  # sprite sheet
    "mograph": ("_alpha",),  # the transparent layer for Final Cut Pro, not a post
    "slides": ("_sheet",),  # every slide on one sheet, for checking
}
HELPER_FILES = {
    "product": {"product.jpg"},
    "stickman": {"check.jpg", "preview.jpg", "seen.jpg", "sheet.jpg"},
    "photostory": {"check.jpg", "preview.jpg"},
}  # prod ai product's compare sheet
PART_FOLDERS = {
    "anime": {"effects"},
    "stickman": {"shots"},
    "photostory": {"shots", "pictures"},
}  # parts the finished videos are made of
LIMIT = {"picture": 24, "video": 6, "sound": 8}
WEIGHT = {"tech": 1, "quality": 2, "framing": 1, "brief": 2, "speech": 2,
          "clear": 2, "light": 1, "text": 1, "seen": 2}  # fmt: skip
PART_TH = {"tech": "เทคนิค", "quality": "ความสวย", "framing": "องค์ประกอบ",
           "brief": "ตรงโจทย์", "speech": "พูดตรงสคริปต์",
           "clear": "มองออกว่าดูอะไร", "light": "แสงแยกของออก", "text": "ซับอ่านง่าย", "seen": "ภาพตรงบท"}  # fmt: skip
SPEECH_TOOLS = {"tts", "dub", "talk"}
# Their videos are previews for checking a 3D model or its motion, not posts:
# platform limits (no sound, too short, small for phones) do not count.
PREVIEW_TOOLS = {"model3d", "rig"}
# Their pictures are designs: pure white or black areas are meant (a white card,
# a black frame), not lost detail, so clipping is measured but not marked down.
# Any other job (a `social` job of a designed graphic) can say so with DESIGN=1;
# `social` of a photo keeps the check.
DESIGN_TOOLS = {"layout", "mockup", "vector", "lineart", "print"}
QUALITY_Q = "Is this a high-quality, professional-looking picture?"
FRAMING_Q = "Is the main subject clear and well framed?"
THAI = re.compile(r"[\u0e00-\u0e7f]")
# Prompt words that say "make it good" rather than what to show.
GENERIC = re.compile(
    r"^(high|ultra|best|top)[- ]?(detail(ed)?|quality|resolution)$|^(highly detailed|masterpiece|"
    r"realistic|photorealistic|sharp focus|clean composition|professional|4k|8k|hd|uhd|"
    r"trending on artstation|award[- ]winning|cinematic|beautiful|detailed)$",
    re.IGNORECASE,
)
# Camera words (a lens, an f-number, a camera): they set the look, but no one can
# see in the picture whether it was "a 50mm photo", so they are not checked.
CAMERA = re.compile(
    r"^((shot|taken) (on|with) .+|((\d{2,3} ?mm|f ?/ ?\d+(\.\d+)?|iso ?\d+|dslr|mirrorless|"
    r"(canon|nikon|sony|leica|fujifilm|hasselblad|kodak)( [\w-]+)*)"
    r"( (film|photo|photograph|lens|shot|camera|still|portra \d+))*))$",
    re.IGNORECASE,
)


# ---------------------------------------------------------------- small helpers


def lin(x, lo, hi):
    """0 at lo, 5 at hi, straight line between, clipped (lo > hi turns it round)."""
    if x is None:
        return None
    t = (x - lo) / (hi - lo)
    return round(5 * min(1.0, max(0.0, t)), 2)


def band(score):
    if score is None:
        return "ไม่มีคะแนน"
    if score >= 85:
        return "ดีมาก"
    if score >= 70:
        return "ใช้ได้"
    if score >= 50:
        return "ควรแก้"
    return "ไม่ผ่าน"


def overall(parts):
    """Weighted mean x 20, but no higher than the weakest part allows
    (40 + 20 x it): a sharp, pretty picture of the wrong thing is not "very good"."""
    have = {k: v for k, v in parts.items() if v is not None}
    if not have:
        return None
    w = sum(WEIGHT[k] for k in have)
    mean = sum(v * WEIGHT[k] for k, v in have.items()) / w * 20
    return round(min(mean, 40 + 20 * min(have.values())))


def norm_text(s):
    """Letters, digits and the marks on them (Thai tone marks and vowels above
    and below: "ข่าว" is not "ข้าว"), lower case: what the error rate compares."""
    return "".join(ch for ch in s.lower() if unicodedata.category(ch)[0] in "LNM")


def cer(ref, hyp):
    """Character error rate of hyp against ref (Levenshtein / len(ref))."""
    a, b = norm_text(ref), norm_text(hyp)
    if not a:
        return None
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / len(a)


def pieces(prompt, most=8):
    """The parts of a prompt that say what to show, for one question each."""
    out = []
    for p in re.split(r"[,;.\n]+", prompt):
        p = p.strip(" -\"'")
        if len(p) >= 3 and not GENERIC.match(p) and not CAMERA.match(p):
            out.append(p)
    return out[:most]


def kind_of(path):
    ext = path.suffix.lower()
    if ext in IMAGE:
        return "picture"
    if ext in VIDEO:
        return "video"
    if ext in AUDIO:
        return "sound"
    return None


def job_name(folder):
    try:
        return str(folder.resolve().relative_to((ROOT / "renders").resolve()))
    except ValueError:
        return str(folder)


NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*){0,2}")


def test_marks(store=None):
    """Jobs and projects marked as test runs (`prod score test`), one per line in
    ~/art/scores/tests.txt: a job folder may be gone by the time it is marked."""
    try:
        text = (pathlib.Path(store or STORE) / "tests.txt").read_text(encoding="utf-8")
    except OSError:
        return set()
    return {ln.strip() for ln in text.splitlines() if ln.strip()}


def is_test(job, marks=None, record=None, root=None):
    """A trial run, not real work: a folder outside ~/art/renders, a job run with
    TEST=1 (kept in its score record, so it holds after `prod clean`), or a job,
    shot or project marked with `prod score test`."""
    if pathlib.PurePath(job).is_absolute() or (record or {}).get("test"):
        return True
    marks = test_marks() if marks is None else marks
    parts = job.split("/")
    if any("/".join(parts[:n]) in marks for n in range(1, len(parts) + 1)):
        return True
    folder = pathlib.Path(root or ROOT) / "renders" / job
    try:
        return folder.is_dir() and job_meta(folder)[1].get("TEST") == "1"
    except OSError:  # cleaned up while we read it
        return False


def mark_test(names, undo=False):
    """Mark (or unmark) jobs, shots or whole projects as test runs."""
    for name in names:
        if not NAME.fullmatch(name):
            sys.exit(f"not a project, project/shot or project/shot/v001: {name}")
    STORE.mkdir(parents=True, exist_ok=True)
    with open(STORE / "tests.lock", "w") as lock:  # one change at a time
        fcntl.flock(lock, fcntl.LOCK_EX)
        marks = test_marks()
        marks = marks - set(names) if undo else marks | set(names)
        tmp = STORE / f"tests.txt.{os.getpid()}"
        tmp.write_text("".join(m + "\n" for m in sorted(marks)), encoding="utf-8")
        os.replace(tmp, STORE / "tests.txt")  # readers see the old or the new list
    for name in names:
        if not undo:
            print(f"งานทดสอบ (ไม่นับในรายงาน): {name}")
        elif is_test(
            name, marks, latest_by_job(read_lines(STORE / "scores.jsonl")).get(name)
        ):
            print(
                f"เอาเครื่องหมายออกแล้ว แต่ {name} ยังเป็นงานทดสอบ (โปรเจกต์ถูกทำเครื่องหมาย หรือรันด้วย TEST=1)"
            )
        else:
            print(f"นับเป็นงานจริง: {name}")


# ---------------------------------------------------------------- what the job was


def job_meta(folder):
    """(tool, settings) from _job.env, which prod-run writes for every job."""
    settings, script = {}, ""
    env = folder / "_job.env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("setting=") and "=" in line[8:]:
                k, v = line[8:].split("=", 1)
                settings[k] = v
            elif line.startswith("script="):
                script = line[7:]
    tool = settings.get("TOOL")
    if not tool:
        name = pathlib.Path(script).name
        tool = {"social.sh": "social", "footage.sh": "footage"}.get(name)
        if not tool:
            tool = (
                "render"
                if name.endswith((".blend", ".py")) or (folder / "_render.log").exists()
                else "other"
            )
    return tool, settings


def pick_files(folder):
    """The job's own pictures, videos and sound: one file per name, no helpers,
    at most LIMIT of each kind (spread over the list when there are more)."""
    best = {}
    tool = job_meta(folder)[0] if folder.is_dir() else None
    endings, sheets = TOOL_HELPERS.get(tool, ()), HELPER_FILES.get(tool, set())
    parts = PART_FOLDERS.get(tool, set())
    for f in sorted(folder.rglob("*")):
        rel = f.relative_to(folder)
        if (
            not f.is_file()
            or any(part.startswith((".", "_")) for part in rel.parts)
            or "frames" in rel.parts[:-1]
            or len(rel.parts) > 2
            or kind_of(f) is None
            or HELPERS.search(f.stem)
            or f.name in sheets
            or rel.parts[0] in parts
            or (tool == "model3d" and rel.parts[0].endswith("_parts"))
            or (endings and f.stem.endswith(endings))
        ):
            continue
        key = (kind_of(f), f.stem)  # jpg/ and webp/ copies of one picture: one
        rank = PREFER.index(f.suffix.lower())
        if key not in best or rank < best[key][0]:
            best[key] = (rank, f)
    chosen = {}
    for _rank, f in sorted(best.values(), key=lambda x: str(x[1])):
        chosen.setdefault(kind_of(f), []).append(f)
    frames = sorted((folder / "frames").glob("*.png"))
    if len(frames) == 1 and not chosen.get("picture") and not chosen.get("video"):
        chosen["picture"] = frames  # a .blend still leaves one frame and no video
        # (many frames and no video: an animation that stopped; not scored)
    out = []
    for kind, files in chosen.items():
        n = LIMIT[kind]
        if len(files) > n:
            step = len(files) / n
            files = [files[int(i * step)] for i in range(n)]
        out += [(f, kind) for f in files]
    return out


PROMPT_LINE = re.compile(r"^(\s*)(prompt|english|model got):\s*(.+)$")
ARROW = re.compile(r"^(\S.*?)\s{2}->\s{2}(.+)$")


def prompts_for(folder, files, settings):
    """{file: the prompt it was made from}, from the notes the tools write
    (gen.txt, video.txt, sketch.txt, compose.txt, sfx.txt); English when the
    tool wrote down what the model got. Else the job's PROMPT setting."""
    names = {f.name: f for f, _k in files}
    stems = {}
    for f, _k in files:
        stems.setdefault(f.stem, f)
    found = {}
    for note in sorted(folder.glob("*.txt")):
        if note.name.startswith("_"):
            continue
        current, last = None, []
        for line in note.read_text(encoding="utf-8", errors="replace").splitlines():
            m = PROMPT_LINE.match(line)
            if m:
                indent, what, text = m[1], m[2], m[3].strip()
                if indent and last:  # compose: "x.wav / .mp3" then "  prompt: .."
                    for f in last:
                        if what == "prompt" and f in found:
                            continue
                        found[f] = text
                else:  # a new prompt, or the English the model was really given
                    current, last = text, []
                continue
            if note.name == "sfx.txt" and line[:1] not in ("", " "):
                # sfx: each prompt on its own line ("prompt  ->  what the model
                # got" when that differs), its takes indented below it
                m = ARROW.match(line)
                current, last = (m[2] if m else line).strip(), []
                continue
            hit = [names[t] for t in re.findall(r"[\w.+-]+\.\w+", line) if t in names]
            hit += [
                stems[t]
                for t in re.findall(r"[\w+-]+", line)
                if t in stems and stems[t] not in hit
            ]
            if hit:
                last = hit
                for f in hit:
                    if current:
                        found[f] = current
    fallback = settings.get("PROMPT", "").strip()
    return {f: found.get(f, fallback) for f, _k in files}


def script_for(path, tool, settings):
    """The words a voice-over or dub should say: <name>.txt or .srt beside it
    or in the project's inbox folder."""
    if tool not in SPEECH_TOOLS:
        return None
    inbox = ROOT / "inbox" / settings.get("PROJECT", "")
    stem = path.stem
    tries = [stem, re.sub(r"_(clean|loud|subs|dub|[a-z]{2})$", "", stem)]
    for base in tries:
        for where in (path.parent, inbox):
            for ext in (".srt", ".vtt", ".txt"):
                p = where / f"{base}{ext}"
                if p.is_file():
                    text = p.read_text(encoding="utf-8", errors="replace")
                    if ext != ".txt":  # subtitles: the words only
                        text = "\n".join(
                            ln for ln in text.splitlines()
                            if ln.strip() and "-->" not in ln and not ln.strip().isdigit()
                            and ln.strip() != "WEBVTT"
                        )  # fmt: skip
                    return text
    return None


# ---------------------------------------------------------------- measured parts


def gray_sharpness(rgb):
    """Variance of the Laplacian on a grey copy 1024 px on its long side."""
    import cv2
    import numpy as np

    g = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2GRAY)
    s = 1024 / max(g.shape)
    if s < 1:
        g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(g, cv2.CV_64F).var()), g


def open_picture(path):
    from PIL import Image

    img = Image.open(path)
    img.load()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (128, 128, 128, 255))
        bg.alpha_composite(img)
        img = bg
    return img.convert("RGB")


def picture_tech(img, design=False):
    import numpy as np

    var, g = gray_sharpness(img)
    clipped = float(np.mean((g <= 3) | (g >= 252)))
    short = min(img.size)
    sharp = lin(math.log10(var + 1), math.log10(20), math.log10(400))
    expo = 5.0 if design else lin(clipped, 0.4, 0.05)
    size = lin(short, 384, 1024)
    notes = []
    if sharp < 2.5:
        notes.append("ภาพไม่คม")
    if expo < 2.5:
        notes.append(f"มืดหรือสว่างจนเสียรายละเอียด {clipped:.0%} ของภาพ")
    if size < 2.5:
        notes.append(f"ภาพเล็กไป ({img.size[0]}x{img.size[1]})")
    tech = round(0.5 * sharp + 0.25 * expo + 0.25 * size, 2)
    return (
        tech,
        notes,
        {
            "sharpness": round(var, 1),
            "clipped": round(clipped, 3),
            "size": list(img.size),
        },
    )


def video_frames(path, n=3):
    """n frames spread over the video (not the first or last 5 %)."""
    import numpy as np
    from PIL import Image

    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import prod_qc

    info = prod_qc.measured(str(path))
    dur, w, h = info.get("duration") or 0, info.get("w") or 0, info.get("h") or 0
    if not (dur and w and h):
        return [], info
    scale = min(1.0, 1024 / max(w, h))
    fw, fh = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2
    frames = []
    for i in range(n):
        t = dur * (0.05 + 0.9 * (i + 0.5) / n)
        raw = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(path),
             "-frames:v", "1", "-vf", f"scale={fw}:{fh}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            check=False, capture_output=True,
        ).stdout  # fmt: skip
        if len(raw) == fw * fh * 3:
            frames.append(
                Image.fromarray(np.frombuffer(raw, np.uint8).reshape(fh, fw, 3))
            )
    return frames, info


def grab(path, second):
    """The picture of a video at a second, 1024 high, or None."""
    import io

    from PIL import Image

    raw = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{second:.2f}", "-i", str(path),
         "-frames:v", "1", "-vf", "scale=-2:1024", "-f", "image2pipe", "-c:v", "png", "-"],
        check=False, capture_output=True,
    ).stdout  # fmt: skip
    return Image.open(io.BytesIO(raw)).convert("RGB") if raw else None


def video_tech(path, frames, info, preview=False):
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import prod_qc

    fails, warns = prod_qc.check(str(path))
    if preview:  # platform limits only; an unreadable file gives no frames
        fails, warns = [], []
    qc = max(0.0, 5 - 2 * len(fails) - 0.75 * len(warns))
    sharp = None
    if frames:
        vals = [gray_sharpness(f)[0] for f in frames]
        sharp = lin(
            math.log10(sum(vals) / len(vals) + 1), math.log10(15), math.log10(300)
        )
    tech = qc if sharp is None else round(0.6 * qc + 0.4 * sharp, 2)
    notes = [f"qc: {t}" for t in fails + warns][:3]
    if sharp is not None and sharp < 2.5:
        notes.append("ภาพในวิดีโอไม่คม")
    return tech, notes, {"qc_fail": fails, "qc_warn": warns, "lufs": info.get("lufs")}


def sound_tech(path, settings):
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-filter_complex",
         "[0:a:0]ebur128=peak=true:framelog=quiet,silencedetect=n=-50dB:d=0.5", "-f", "null", "-"],
        check=False, capture_output=True, text=True,
    ).stderr  # fmt: skip
    lufs = re.findall(r"^\s+I:\s+(-?[\d.]+|-inf) LUFS", out, re.MULTILINE)
    peak = re.findall(r"^\s+Peak:\s+(-?[\d.]+|-inf) dBFS", out, re.MULTILINE)
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    lufs = None if not lufs or lufs[-1] == "-inf" else float(lufs[-1])
    peak = None if not peak or peak[-1] == "-inf" else float(peak[-1])
    total = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else 0
    silent = sum(float(x) for x in re.findall(r"silence_duration: ([\d.]+)", out))
    try:
        target = float(settings.get("LUFS", "-14"))
    except ValueError:
        target = -14.0
    notes = []
    if lufs is None:
        return 0.0, ["ไม่มีเสียง (เงียบทั้งไฟล์)"], {"lufs": None}
    tech = lin(abs(lufs - target), 8, 1.5)
    if abs(lufs - target) > 3:
        notes.append(
            f"เสียง{'เบา' if lufs < target else 'ดัง'}ไป ({lufs:.1f} LUFS, ควร {target:g})"
        )
    if peak is not None and peak > -1:
        tech -= 1.5
        notes.append(f"เสียงพีคเกิน ({peak:+.1f} dBTP)")
    share = silent / total if total else 0
    if share > 0.15:
        tech -= 5 - lin(share, 0.6, 0.15)
        notes.append(f"เงียบ {share:.0%} ของความยาว")
    return (
        round(max(0.0, tech), 2),
        notes,
        {
            "lufs": lufs,
            "peak": peak,
            "silent": round(share, 3),
            "seconds": round(total, 1),
        },
    )


# ---------------------------------------------------------------- AI parts


def free_gpu():
    import contextlib
    import gc

    gc.collect()
    with contextlib.suppress(ImportError):
        import torch

        torch.cuda.empty_cache()


def quiet_hub():
    from huggingface_hub.utils import logging as hub_logging
    from transformers.utils import logging as tf_logging

    hub_logging.set_verbosity_error()
    tf_logging.set_verbosity_error()
    tf_logging.disable_progress_bar()


class Looker:
    """Qwen3-VL-2B: yes/no questions about a picture, answered as how sure it is."""

    def __init__(self):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        quiet_hub()
        self.torch = torch
        self.model = (
            AutoModelForImageTextToText.from_pretrained(VL_ID, revision=VL_REV, dtype=torch.bfloat16)
            .to("cuda").eval()
        )  # fmt: skip
        self.proc = AutoProcessor.from_pretrained(VL_ID, revision=VL_REV)
        tok = self.proc.tokenizer
        self.yes = [tok.encode(w, add_special_tokens=False)[0] for w in ("Yes", "yes")]
        self.no = [tok.encode(w, add_special_tokens=False)[0] for w in ("No", "no")]

    def _inputs(self, img, text):
        img = img.copy()
        img.thumbnail((768, 768))
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": img},
                    {"type": "text", "text": text},
                ],
            }
        ]
        return self.proc.apply_chat_template(
            msgs,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
        ).to("cuda")

    def log_odds(self, img, question):
        """log P(yes) - log P(no): unlike P(yes) it does not pile up at 1.0
        for every decent picture, so good and great stay apart."""
        torch = self.torch
        inp = self._inputs(img, question + " Answer Yes or No.")
        with torch.inference_mode():
            lp = torch.log_softmax(self.model(**inp).logits[0, -1].float(), -1)
        return float(torch.logsumexp(lp[self.yes], 0) - torch.logsumexp(lp[self.no], 0))

    def say(self, img, question, words=30):
        inp = self._inputs(img, question)
        with self.torch.inference_mode():
            out = self.model.generate(**inp, max_new_tokens=words, do_sample=False)
        return self.proc.batch_decode(
            out[:, inp["input_ids"].shape[1] :], skip_special_tokens=True
        )[0].strip()


def look(looker, imgs, prompt):
    """quality, framing, brief (from the prompt's pieces), notes, detail.
    Mapped from the model's log-odds, measured on our renders and on blurred,
    over-compressed, noisy and badly cropped copies of them: good pictures
    +5.6 to +8.3 on quality, damaged ones -3.5 to +3, pure noise -8."""
    q = sum(looker.log_odds(i, QUALITY_Q) for i in imgs) / len(imgs)
    f = sum(looker.log_odds(i, FRAMING_Q) for i in imgs) / len(imgs)
    detail = {"quality_logodds": round(q, 2), "framing_logodds": round(f, 2)}
    notes, brief = [], None
    mid = imgs[len(imgs) // 2]
    if prompt and not THAI.search(prompt):
        asked = {}
        for p in pieces(prompt):
            lo = looker.log_odds(mid, f"Does this picture show {p[0].lower() + p[1:]}?")
            asked[p] = round(1 / (1 + math.exp(-lo)), 3)
        if asked:
            # the first piece is what the picture is of: it counts twice
            vals = list(asked.values())
            brief = 5 * (sum(vals) + vals[0]) / (len(vals) + 1)
            detail["pieces"] = asked
            missing = [p for p, v in asked.items() if v < 0.3]
            if missing:
                notes.append("ไม่ตรงโจทย์: " + "; ".join(missing[:3]))
    quality, framing = lin(q, -2, 9), lin(f, -3, 6)
    if quality < 2.5:
        notes.append("AI มองว่างานยังไม่สวยพอ")
    if framing < 2.5:
        notes.append("สิ่งที่เป็นจุดสนใจไม่ชัด หรือจัดวางไม่ดี")
    detail["ai_note"] = looker.say(
        mid, "In under 12 words, what is the biggest visual problem in this picture?"
    )
    return quality, framing, brief, notes, detail


class Matcher:
    """SigLIP 2: how well a picture matches its prompt (reads Thai too)."""

    def __init__(self):
        import torch
        from transformers import AutoModel, AutoProcessor

        quiet_hub()
        self.torch = torch
        self.model = (
            AutoModel.from_pretrained(SIG_ID, revision=SIG_REV, dtype=torch.float16)
            .to("cuda")
            .eval()
        )
        self.proc = AutoProcessor.from_pretrained(SIG_ID, revision=SIG_REV)

    def logit(self, imgs, text):
        b = self.proc(text=[text.lower()], images=imgs, return_tensors="pt", padding="max_length",
                      max_length=64, truncation=True).to("cuda")  # fmt: skip
        b["pixel_values"] = b["pixel_values"].half()
        with self.torch.inference_mode():
            return float(self.model(**b).logits_per_image[:, 0].float().mean())


class Listener:
    """CLAP: how well a sound matches an English prompt."""

    def __init__(self):
        import torch
        from transformers import ClapModel, ClapProcessor

        quiet_hub()
        self.torch = torch
        self.model = (
            ClapModel.from_pretrained(CLAP_ID, revision=CLAP_REV).to("cuda").eval()
        )
        # A checkpoint this transformers cannot map loads with its starting values
        # (scale 1) and matches everything equally (as prod_music checks).
        if float(self.model.logit_scale_a.detach().exp()) < 2:
            raise RuntimeError(
                f"{CLAP_ID} did not load properly with this transformers"
            )
        self.proc = ClapProcessor.from_pretrained(CLAP_ID, revision=CLAP_REV)

    def cosine(self, path, text):
        import numpy as np

        raw = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-t", "30", "-ac", "1",
             "-ar", "48000", "-f", "f32le", "-"], check=True, capture_output=True,
        ).stdout  # fmt: skip
        wav = np.frombuffer(raw, np.float32)
        torch = self.torch
        a = self.proc(audio=[wav], sampling_rate=48000, return_tensors="pt").to("cuda")
        t = self.proc(text=[text], return_tensors="pt", padding=True).to("cuda")
        with torch.inference_mode():
            av = self.model.get_audio_features(**a)
            tv = self.model.get_text_features(**t)
        av = getattr(av, "pooler_output", av)
        tv = getattr(tv, "pooler_output", tv)
        return float(torch.nn.functional.cosine_similarity(av, tv).item())


# ---------------------------------------------------------------- the GPU


def gpu_turn(auto):
    """True when this run may use the GPU. prod-run holds the lock already
    (PROD_GPU_HELD=1); by hand: take it, waiting up to 10 min for a job;
    --auto (a cloud job, which ran without the lock): only if free now."""
    if os.environ.get("PROD_GPU_HELD") == "1":
        return True
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    fd = open(LOCK, "w")  # noqa: SIM115 - held until the process ends
    deadline = time.time() + (0 if auto else 600)
    said = False
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            gpu_turn.fd = fd
            return True
        except BlockingIOError:
            if time.time() >= deadline:
                return False
            if not said:
                print("GPU ไม่ว่าง (มีงานอื่นใช้อยู่): รอสูงสุด 10 นาที", flush=True)
                said = True
            time.sleep(5)


# ---------------------------------------------------------------- one job


def fingerprint(files):
    return [[str(f), f.stat().st_size, f.stat().st_mtime_ns] for f, _k in files]


def still_true(prev, prints, use_ai, test, design, cartoon=None):
    """The earlier result with only the files that count now, or None when it cannot be used.

    A file that is no longer scored (a depth map now known as a helper) leaves the job's score without
    another look at the rest: they have not changed, and a busy GPU would put a measured-only score in
    the place of one the AI looked at."""
    if (
        prev.get("version") != VERSION
        or not (prev.get("ai") or not use_ai)
        or prev.get("test", False) != test
        or prev.get("design", False) != design
        or prev.get("cartoon") != cartoon
    ):
        return None
    before = prev.get("fingerprint") or []
    if prints == before:
        return prev
    rows = prev.get("files", [])  # one row a file, in the order of the fingerprint
    if len(rows) != len(before) or not prints or any(x not in before for x in prints):
        return None
    kept = [row for row, x in zip(rows, before, strict=True) if x in prints]
    scores = [r["score"] for r in kept if r.get("score") is not None]
    return {
        **prev,
        "score": round(sum(scores) / len(scores)) if scores else None,
        "files": kept,
        "fingerprint": prints,
    }


def last_score(folder):
    """The last result of a job, or {}."""
    try:
        got = json.loads((folder / "_score.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def score_job(folder, use_ai=True, fresh=False, auto=False):
    folder = pathlib.Path(folder).resolve()
    if not folder.is_dir():
        sys.exit(f"not a job folder: {folder}")
    tool, settings = job_meta(folder)
    design = tool in DESIGN_TOOLS or settings.get("DESIGN") == "1"
    files, left = cs.only_clip(tool, pick_files(folder))
    cartoon = None  # how this clip was judged: again when the way or the look at its pictures changed
    if tool == "stickman" and files:
        cartoon = cs.how(folder, settings, last_score(folder).get("cartoon"))
    old = folder / "_score.json"
    if not fresh and old.is_file():
        try:
            prev = json.loads(old.read_text())
            kept = still_true(
                prev,
                fingerprint(files),
                use_ai,
                settings.get("TEST") == "1",
                design,
                cartoon,
            )
            if kept is not None:
                names = [str(f.relative_to(folder)) for f, _k in left]
                if names != kept.get("left_out", []):  # parts of the clip, known now
                    kept = {**kept, "left_out": names}
                if kept is not prev:
                    save_result(folder, kept)
                print(render_text(kept))
                return kept
        except ValueError:
            pass
    if use_ai and files:
        if gpu_turn(auto):
            # a job may have written more while we waited
            files, left = cs.only_clip(tool, pick_files(folder))
        else:
            print(
                "GPU ไม่ว่าง: ให้คะแนนเฉพาะส่วนที่วัดได้ (ไม่มี AI); สั่ง prod score อีกครั้งเมื่อว่าง",
                flush=True,
            )
            use_ai = False
    prompts = prompts_for(folder, files, settings)
    t0 = time.time()
    rows = []
    visuals = {}  # file -> pictures to show the models
    shots = {}  # cartoon clip -> [(shot, picture, how far light is from dark)]
    for f, kind in files:
        row = {
            "file": str(f.relative_to(folder)),
            "kind": kind,
            "parts": {},
            "notes": [],
            "detail": {},
        }
        try:
            if kind == "picture":
                img = open_picture(f)
                visuals[f] = [img]
                tech, notes, det = picture_tech(img, design)
            elif kind == "video":
                frames, info = video_frames(f)
                visuals[f] = frames
                tech, notes, det = video_tech(f, frames, info, tool in PREVIEW_TOOLS)
                if cartoon:
                    shots[f] = cs.pictures(f, folder, info.get("duration") or 0, grab)
                    parts, said, more = cs.measured(folder, shots[f], cartoon[1])
                    row["parts"].update(parts)
                    notes, det = said + notes, det | more
            else:
                tech, notes, det = sound_tech(f, settings)
        except Exception as e:  # noqa: BLE001 - one broken file must not stop the rest
            tech, notes, det = (
                0.0,
                [f"เปิดไฟล์ไม่ได้: {e.__class__.__name__}"],
                {"error": str(e)[:200]},
            )
        row["parts"] = {"tech": tech, **row["parts"]}
        row["notes"] += notes
        row["detail"].update(det)
        rows.append((f, kind, row))
    if use_ai and rows:
        ai_parts(rows, visuals, prompts, tool, settings, shots)
        if any(row["detail"].get("errors") for _f, _k, row in rows):
            use_ai = (
                False  # incomplete: shown as measured-only, and tried again next time
            )
    for _f, _k, row in rows:
        row["score"] = overall(row["parts"])
        if cartoon:
            row["score"] = cs.held(row["score"], cartoon[1])
    scores = [row["score"] for _f, _k, row in rows if row["score"] is not None]
    names = [str(f.relative_to(folder)) for f, _k in left]
    result = {
        "version": VERSION,
        "job": job_name(folder),
        "tool": tool,
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "ai": use_ai,
        "test": settings.get("TEST") == "1",
        "design": design,
        **({"cartoon": cartoon} if cartoon else {}),
        **({"left_out": names} if names else {}),
        "score": round(sum(scores) / len(scores)) if scores else None,
        "seconds": round(time.time() - t0, 1),
        "files": [row for _f, _k, row in rows],
        "fingerprint": fingerprint(files),
    }
    save_result(folder, result)
    print(render_text(result))
    return result


def save_result(folder, result):
    """In the job folder, and one line in the store that the reports read (the latest line of a job wins)."""
    (folder / "_score.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (folder / "_score.txt").write_text(render_text(result) + "\n", encoding="utf-8")
    STORE.mkdir(parents=True, exist_ok=True)
    slim = {k: v for k, v in result.items() if k != "fingerprint"}
    with open(STORE / "scores.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(slim, ensure_ascii=False) + "\n")


def safely(row, what, fn):
    """Run one model step for one file; a broken file loses only that part."""
    try:
        fn()
    except Exception as e:  # noqa: BLE001 - one broken file must not stop the rest
        row["notes"].append(f"{what}: ทำไม่ได้ ({e.__class__.__name__})")
        row["detail"].setdefault("errors", []).append(f"{what}: {str(e)[:200]}")


def ai_parts(rows, visuals, prompts, tool, settings, shots=None):
    """The model parts, one model at a time so the 6 GB GPU holds each."""
    seen = [(f, row) for f, _k, row in rows if visuals.get(f)]
    if seen:
        looker = Looker()
        for f, row in seen:

            def judged(f=f, row=row):
                # a cartoon is not asked whether it looks like a photo
                if (shots or {}).get(f):
                    got, said, det = cs.clear(looker, shots[f], FRAMING_Q)
                    row["parts"]["clear"] = got
                    row["notes"] = said + row["notes"]
                    row["detail"].update(det)
                    return
                q, fr, brief, notes, det = look(looker, visuals[f], prompts.get(f))
                row["parts"].update(quality=q, framing=fr)
                if brief is not None:
                    row["parts"]["brief"] = brief
                row["notes"] += notes
                row["detail"].update(det)

            safely(row, "AI ดูภาพ", judged)
        del looker
        free_gpu()
        wanted = [(f, row) for f, row in seen if prompts.get(f)]
        if wanted:
            matcher = Matcher()
            for f, row in wanted:

                def matched(f=f, row=row):
                    lg = matcher.logit(visuals[f], prompts[f])
                    sig = lin(lg, -12, 2)
                    row["detail"]["siglip_logit"] = round(lg, 2)
                    vl = row["parts"].get("brief")
                    row["parts"]["brief"] = round(
                        sig if vl is None else (vl + sig) / 2, 2
                    )
                    if row["parts"]["brief"] < 2.5 and not any(
                        n.startswith("ไม่ตรงโจทย์") for n in row["notes"]
                    ):
                        row["notes"].append("ภาพไม่ค่อยตรงกับโจทย์")

                safely(row, "เทียบภาพกับโจทย์", matched)
            del matcher
            free_gpu()
    sounds = [
        (f, row)
        for f, kind, row in rows
        if kind == "sound" and prompts.get(f) and not THAI.search(prompts[f])
    ]
    if sounds and tool not in SPEECH_TOOLS:
        listener = Listener()
        for f, row in sounds:

            def heard(f=f, row=row):
                cos = listener.cosine(f, prompts[f])
                row["detail"]["clap_cosine"] = round(cos, 3)
                row["parts"]["brief"] = lin(cos, 0.05, 0.45)
                if row["parts"]["brief"] < 2.5:
                    row["notes"].append("เสียงไม่ค่อยตรงกับโจทย์")

            safely(row, "เทียบเสียงกับโจทย์", heard)
        del listener
        free_gpu()
    speech = []
    for f, kind, row in rows:
        if kind in ("sound", "video"):
            words = script_for(f, tool, settings)
            if words and norm_text(words):
                speech.append((f, row, words))
    if speech:
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        from prod_ai import load_audio, whisper_model

        model = whisper_model(os.environ.get("SCORE_WHISPER", "large-v3"))
        lang = settings.get("TO") if tool == "dub" else settings.get("SUB_LANG", "th")
        for f, row, words in speech:

            def listened(f=f, row=row, words=words):
                segs, _info = model.transcribe(
                    load_audio(f),
                    language=lang or None,
                    beam_size=5,
                    vad_filter=True,
                    temperature=0.0,
                )
                rate = cer(words, " ".join(s.text for s in segs))
                if rate is None:
                    return
                row["detail"]["cer"] = round(rate, 3)
                row["parts"]["speech"] = lin(rate, 0.5, 0.05)
                if rate > 0.15:
                    row["notes"].append(f"พูดไม่ตรงสคริปต์ {rate:.0%}")

            safely(row, "ฟังเทียบสคริปต์", listened)
        del model
        free_gpu()


# ---------------------------------------------------------------- text


def render_text(result):
    files = result["files"]
    if not files:
        return f"{result['job']}: ไม่มีไฟล์ที่ให้คะแนนได้ (รูป วิดีโอ เสียง)"
    s = result["score"]
    # prod-run puts the part before the first " · " into the phone alert
    if result["ai"]:
        head = f"คะแนน {s}/100 ({band(s)}) · {len(files)} ไฟล์ · {result['job']}"
    else:  # not a real score: no band, and prod-run keeps it out of the alert
        head = (
            f"คะแนนเทคนิค {s}/100 · ยังไม่ได้ให้ AI ดู · {len(files)} ไฟล์ · {result['job']}"
        )
    lines = [head]
    for row in sorted(files, key=lambda r: (r["score"] is None, r["score"] or 0)):
        parts = " ".join(
            f"{PART_TH[k]} {v:.1f}" for k, v in row["parts"].items() if v is not None
        )
        lines.append(f"  {row['score']:>3}  {row['file']}  ({parts})")
        for n in row["notes"][:3]:
            lines.append(f"       - {n}")
    return "\n".join(lines)


# ---------------------------------------------------------------- report and rating


def read_lines(path):
    out = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def latest_by_job(rows):
    last = {}
    for r in rows:
        last[r["job"]] = r  # the file is in time order
    return last


def stars_to_score(stars):
    return (stars - 1) * 25


def week(days=7):
    """The last `days` of scores, test runs left out: (jobs, AI-scored jobs,
    measured-only job names, (job, file, AI, owner) pairs for the owner's own
    ratings, how many test runs were left out)."""
    since = time.strftime(
        "%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - days * 86400)
    )
    every = latest_by_job(read_lines(STORE / "scores.jsonl"))
    jobs = {j: r for j, r in every.items() if r["time"] >= since}
    marks = test_marks()
    tests = sum(1 for j, r in jobs.items() if is_test(j, marks, r))
    jobs = {j: r for j, r in jobs.items() if not is_test(j, marks, r)}
    # only full scores count: a measured-only one says nothing about the look
    scored = [r for r in jobs.values() if r.get("score") is not None and r.get("ai")]
    waiting = sorted(
        j for j, r in jobs.items() if r.get("score") is not None and not r.get("ai")
    )
    # owner vs AI: the latest rating per job (whole job or one file)
    pairs = []
    rated = {}
    for rt in read_lines(STORE / "ratings.jsonl"):
        if rt.get("time", "") >= since:
            rated[(rt["job"], rt.get("file"))] = rt
    for (job, file), rt in rated.items():
        r = every.get(job)
        if not r or r.get("score") is None or not r.get("ai") or is_test(job, marks, r):
            continue
        ai = r["score"]
        if file:
            ai = next((row["score"] for row in r["files"] if row["file"] == file), None)
        if ai is not None:
            pairs.append((job, file, ai, stars_to_score(rt["stars"])))
    return jobs, scored, waiting, pairs, tests


def summary(days=7):
    """The week as numbers, for the one weekly table of every kind of work
    (ai-stack work-score): media jobs and published posts."""
    import prod_post_score  # noqa: PLC0415 - only the summary and report need it

    jobs, scored, waiting, pairs, tests = week(days)
    avg = round(sum(r["score"] for r in scored) / len(scored)) if scored else None
    low = sorted(scored, key=lambda r: r["score"])[:1]
    media = {
        "jobs": len(jobs),
        "scored": len(scored),
        "mean": avg,
        "band": band(avg) if avg is not None else None,
        "fails": sum(1 for r in scored if r["score"] < 50),
        "waiting": len(waiting),
        "tests": tests,
        "lowest": {"job": low[0]["job"], "score": low[0]["score"]} if low else None,
        "rated": len(pairs),
        "gap": round(sum(abs(a - o) for _j, _f, a, o in pairs) / len(pairs))
        if pairs
        else None,
    }
    return {"days": days, "media": media, "posts": prod_post_score.post_summary(days),
            "posting": prod_post_score.posting_state()}  # fmt: skip


def report(days=7, notify=False):
    jobs, scored, waiting, pairs, tests = week(days)
    lines = [f"คะแนนงานสื่อ {days} วันล่าสุด: {len(jobs)} งาน"]
    if tests:
        lines[0] += f" (ไม่นับงานทดสอบ {tests} งาน)"
    if scored:
        avg = round(sum(r["score"] for r in scored) / len(scored))
        low = [r for r in scored if r["score"] < 50]
        lines.append(f"เฉลี่ย {avg}/100 ({band(avg)}) · ไม่ผ่าน {len(low)} งาน")
        by_tool = {}
        for r in scored:
            by_tool.setdefault(r["tool"], []).append(r["score"])
        lines.append("ตามเครื่องมือ:")
        for tool, vals in sorted(
            by_tool.items(), key=lambda kv: sum(kv[1]) / len(kv[1])
        ):
            lines.append(
                f"  {tool:<10} {round(sum(vals) / len(vals)):>3}  ({len(vals)} งาน, ต่ำสุด {min(vals)})"
            )
        worst = sorted(scored, key=lambda r: r["score"])[:5]
        lines.append("งานที่คะแนนต่ำสุด:")
        for r in worst:
            notes = [n for row in r["files"] for n in row.get("notes", [])]
            lines.append(
                f"  {r['score']:>3}  {r['job']}" + (f"  - {notes[0]}" if notes else "")
            )
    if waiting:
        lines.append(
            f"ยังไม่ได้ให้ AI ดู {len(waiting)} งาน (GPU ไม่ว่างตอนจบงาน): prod score <งาน>"
        )
        lines += [f"  {j}" for j in waiting[:5]]
    if pairs:
        gap = round(sum(abs(a - o) for _j, _f, a, o in pairs) / len(pairs))
        lines.append(f"คุณให้คะแนนเอง {len(pairs)} ชิ้น: AI ต่างจากคุณเฉลี่ย {gap} คะแนน")
        far = sorted(pairs, key=lambda p: -abs(p[2] - p[3]))[:3]
        for job, file, ai, own in far:
            if abs(ai - own) >= 25:
                lines.append(
                    f"  ต่างกันมาก: {job}{'/' + file if file else ''} AI {ai} คุณ {own}"
                )
    elif jobs:
        lines.append("ยังไม่มีคะแนนจากคุณ: prod score rate <งาน> <1-5> เพื่อเทียบกับ AI")
    # how the posts did with people (prod_post_score.py); nothing when none went out
    import prod_post_score  # noqa: PLC0415 - only the report needs it

    posted = prod_post_score.post_report(days)
    if len(posted) > 1:
        lines += posted
    gap = prod_post_score.posting_gap()  # nothing went out for a week or more
    lines += gap
    text = "\n".join(lines)
    print(text)
    if notify:
        keep = lines[:2]
        if "งานที่คะแนนต่ำสุด:" in lines:
            keep.append("ต่ำสุด:" + lines[lines.index("งานที่คะแนนต่ำสุด:") + 1])
        keep += [ln for ln in lines if ln.startswith("คุณให้")]
        if len(posted) > 1:
            keep.append(posted[0])
            best = next((ln for ln in posted[1:] if ln[:5].strip().isdigit()), None)
            if best:
                keep.append("โพสต์ดีสุด:" + best)
        keep += gap[:3]  # how long, and the best job ready to post
        short = "\n".join(keep)
        subprocess.run(
            [str(pathlib.Path.home() / ".local/bin/prod-notify"), short], check=False
        )
    return text


def rate(folder, stars, file=None, note=""):
    folder = pathlib.Path(folder).resolve()
    if not folder.is_dir():
        sys.exit(f"not a job folder: {folder}")
    if stars not in range(1, 6):
        sys.exit("ให้คะแนน 1 ถึง 5")
    if file and not (folder / file).is_file():
        sys.exit(f"no file {file} in {folder}")
    STORE.mkdir(parents=True, exist_ok=True)
    entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "job": job_name(folder), "file": file,
             "stars": stars, "note": note[:300]}  # fmt: skip
    with open(STORE / "ratings.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    ai = None
    sc = folder / "_score.json"
    if sc.is_file():
        r = json.loads(sc.read_text())
        ai = (
            r["score"]
            if not file
            else next((x["score"] for x in r["files"] if x["file"] == file), None)
        )
    own = stars_to_score(stars)
    print(f"บันทึกแล้ว: {entry['job']}{'/' + file if file else ''} คุณ {stars}/5 (= {own}/100)"
          + (f", AI ให้ {ai}/100" if ai is not None else ", ยังไม่มีคะแนนจาก AI"))  # fmt: skip


# ---------------------------------------------------------------- command line


def cli(argv):
    if argv and argv[0] == "report":
        p = argparse.ArgumentParser(prog="prod-ai score report")
        p.add_argument("--days", type=int, default=7)
        p.add_argument("--notify", action="store_true")
        p.add_argument(
            "--json", action="store_true", help="the week as numbers (no send)"
        )
        a = p.parse_args(argv[1:])
        if a.json:
            print(json.dumps(summary(a.days), ensure_ascii=False))
            return
        report(a.days, a.notify)
        return
    if argv and argv[0] == "posts":
        p = argparse.ArgumentParser(prog="prod-ai score posts")
        p.add_argument("--days", type=int, default=30)
        a = p.parse_args(argv[1:])
        import prod_post_score  # noqa: PLC0415

        print("\n".join(prod_post_score.post_report(a.days)))
        return
    if argv and argv[0] == "rate":
        p = argparse.ArgumentParser(prog="prod-ai score rate")
        p.add_argument("job")
        p.add_argument("stars", type=int)
        p.add_argument("--file")
        p.add_argument("--note", default="")
        a = p.parse_args(argv[1:])
        rate(a.job, a.stars, a.file, a.note)
        return
    if argv and argv[0] == "test":
        p = argparse.ArgumentParser(prog="prod-ai score test")
        p.add_argument(
            "names",
            nargs="+",
            help="jobs, shots or projects (acme, acme/poster, acme/poster/v002)",
        )
        p.add_argument(
            "--undo", action="store_true", help="count them as real work again"
        )
        a = p.parse_args(argv[1:])
        mark_test(a.names, a.undo)
        return
    p = argparse.ArgumentParser(
        prog="prod-ai score", description=__doc__.split("\n\n")[0]
    )
    p.add_argument("job")
    p.add_argument("--no-ai", action="store_true")
    p.add_argument("--fresh", action="store_true")
    p.add_argument("--auto", action="store_true")
    a = p.parse_args(argv)
    score_job(a.job, use_ai=not a.no_ai, fresh=a.fresh, auto=a.auto)


if __name__ == "__main__":
    cli(sys.argv[1:])
