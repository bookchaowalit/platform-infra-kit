"""prod rights: what a job used that is not yours, under which licence, and what
to confirm before the work goes to a client or a post.

  prod-ai rights <job|project> [--json]      (from the Mac: prod rights)

A job is a folder in ~/art/renders (project/shot/v001, project/shot for its
newest version, or date/name); a project lists each of its shots' newest jobs.
For each job:
  made with   the models its tools (or its factory's steps) ran, and their
              licence, from the table below (a tool that runs no model only uses
              ffmpeg and our own code)
  credits     the music each video got (<name>_music.txt: track and source)
  confirm     what only you can vouch for: the files that were pushed (the
              client's or yours), a copied voice (the speaker's consent), a model
              that limits where its work may be used, a paid cloud model's terms
The licences are as the tools' own docs give them, for the use the system makes
of them; they are not legal advice. A licence that may not allow commercial use
is marked !.
"""

import argparse
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))

SDXL = (
    "Stable Diffusion XL 1.0",
    "CreativeML OpenRAIL++-M: commercial use allowed, within its use rules",
)
WHISPER = ("Whisper large-v3 (speech to text)", "MIT")
QWEN = ("Qwen3 language models (writing, translating)", "Apache-2.0")
QWEN_VL = ("Qwen3-VL (looking at pictures)", "Apache-2.0")
WAN = ("Wan2.1 (video)", "Apache-2.0")
FONT = (
    "Kanit font, or the brand kit's own font",
    "SIL Open Font License 1.1 (Kanit); the kit's font: its own licence",
)
FAL = ("a model on fal.ai (paid)", "the model's terms on fal.ai")
NOTO = ("Noto Serif Thai and Noto Sans Thai fonts", "SIL Open Font License 1.1")
TTS = (
    "F5-TTS-THAI (Thai voice)",
    (
        "! its model card says CC-BY-4.0, but it may be trained on from the F5-TTS weights, which are "
        "CC-BY-NC-4.0 (non-commercial): not confirmed by its maker, check before paid work"
    ),
)
GEMINI = (
    "Gemini 3.8 Flash TTS (Thai voice, Google)",
    (
        "Google's Gemini API terms; on the free quota Google may read and use the words: "
        "not for a client's or a private text"
    ),
)
ELEVEN = (
    "Eleven v4 on a paid plan (Thai voice, ElevenLabs)",
    "ElevenLabs' terms: commercial use allowed for what was made on the paid plan",
)
ELEVEN_FREE = (
    "Eleven v4 on the free plan (Thai voice, ElevenLabs)",
    (
        "! no commercial licence: read it again on a paid plan before it is sold, advertises something or earns "
        "money; until then only non-commercial, with elevenlabs.io in the title"
    ),
)
YUNET = ("YuNet (faces)", "MIT")
SIDON = ("Sidon (speech made clean)", "MIT")
FLUX = ("FLUX with your LoRA on fal.ai (paid)", "the FLUX model's terms on fal.ai")
TYPHOON = (
    "Typhoon Translate 1.5 (English to Thai)",
    "Apache-2.0 on its page; its card also names the Gemma terms and the OpenTyphoon terms",
)
BRIA = (
    "BRIA RMBG-2.0 (cut-out)",
    "! CC-BY-NC-4.0: commercial use needs an agreement with BRIA",
)
LAMA = ("LaMa (fills what was taken out)", "Apache-2.0")
I2V = {
    "kling": "Kling 2.5 Turbo Pro",
    "wan": "Wan 2.2 A14B (720p)",
    "wan480": "Wan 2.2 A14B (480p)",
}

# tool -> models it may run; the ones that run none (ffmpeg and our code) are not listed
MODELS = {
    "gen": [SDXL], "product": [SDXL, ("BiRefNet (cut-out)", "MIT")], "edit": [SDXL, WAN],
    "sketch": [SDXL, ("T2I-Adapters for SDXL", "Apache-2.0")], "lora": [SDXL], "mockup": [SDXL],
    "video": [WAN], "motion": [("Depth Anything V2 Small (depth)", "Apache-2.0")],
    "model3d": [("TripoSR (3D from a picture)", "MIT")], "rig": [("UniRig (bones)", "MIT")],
    "studio": [SIDON, ("Demucs (voice and music apart)", "MIT")],
    "stems": [("Demucs", "MIT")], "compose": [("ACE-Step 1.5 (music)", "MIT")],
    "sound": [("MOSS-SoundEffect v2.0 (sound effects)", "Apache-2.0")], "sfx": [FAL],
    "tts": [TTS], "voice": [TTS], "voiceover": [TTS], "talk": [TTS, FAL],
    "dub": [WHISPER, QWEN, ("Chatterbox Multilingual (voice)", "MIT")],
    "subs": [WHISPER], "captions": [WHISPER, FONT], "clips": [WHISPER, QWEN], "jumpcut": [WHISPER],
    "text": [WHISPER], "textcut": [WHISPER], "broll": [WHISPER],
    "autoedit": [SIDON, WHISPER, YUNET, QWEN, QWEN_VL, FONT], "reframe": [YUNET],
    "posttext": [WHISPER, QWEN, QWEN_VL], "article": [WHISPER, QWEN], "manga": [QWEN_VL, QWEN, TYPHOON],
    "multicam": [("Light-ASD (who is talking)", "MIT"), YUNET],
    "rmbg": [("BiRefNet for pictures, IS-Net for video, or the RMBG_MODEL chosen", "MIT (BiRefNet); Apache-2.0 (IS-Net, U2-Net)")],
    "face": [("GFPGAN (faces)", "Apache-2.0")], "upscale": [("Real-ESRGAN", "BSD-3-Clause")],
    "vupscale": [("Real-ESRGAN video models", "BSD-3-Clause")], "smooth": [("RIFE v4.26", "MIT")],
    "animate": [("RIFE v4.26", "MIT")], "eyes": [("MediaPipe face landmarker", "Apache-2.0"), YUNET],
    "mocap": [("MediaPipe BlazePose (OpenCV model zoo)", "Apache-2.0"),
              ("MediaPipe palm and hand (OpenCV model zoo)", "Apache-2.0"),
              ("YOLOX (OpenCV model zoo)", "Apache-2.0"), ("MediaPipe face landmarker, LiteRT", "Apache-2.0")],
    "blur": [YUNET, ("YOLOv9 plate finder (open-image-models)",
                     "MIT for its code; the weights' own licence is not stated (it may be GPL)")],
    "vector": [("VTracer", "MIT")],
    "layout": [FONT], "print": [FONT], "thumb": [FONT], "social": [FONT], "assemble": [FONT], "uipop": [FONT], "mograph": [FONT], "slides": [FONT],
    "webtoon": [("Mali, Itim, Sarabun and Kanit fonts (Google Fonts)", "SIL Open Font License 1.1")],
    "namecard": [FONT],
    "stickman": [FONT, WHISPER, ("ACE-Step 1.5 (music, when music: make is used)", "MIT")],
    "photostory": [SDXL, FONT, ("Depth Anything V2 Small (depth)", "Apache-2.0"), ("ACE-Step 1.5 (music, unless a song is pushed)", "MIT")],
    "infographic": [FONT],
    "menu": [FONT],
    "sticker": [("BiRefNet (cut-out)", "MIT"), ("Mali, Itim, Sarabun and Kanit fonts (Google Fonts)", "SIL Open Font License 1.1")],
    "i2v": [FAL], "lipsync": [FAL],
    "ebook": [NOTO, FONT], "magazine": [NOTO, FONT], "worksheet": [NOTO, FONT], "chart": [FONT],
    "tokens": [FONT], "htmlad": [FONT], "charsheet": [FONT], "character": [FONT, ("Qwen3-4B-Instruct (only when a brief is made into a record)", "Apache-2.0")], "floorplan": [FONT],
    "comicpage": [("Mali, Itim, Sarabun and Kanit fonts (Google Fonts)", "SIL Open Font License 1.1")],
    "arview": [("model-viewer 3.5 (Google, loaded from jsDelivr)", "Apache-2.0")],
    "config3d": [("React, React Three Fiber, Drei and Three.js (in the page)", "MIT")],
    "webmotion": [("GSAP 3.15 (in the page)", "GSAP standard licence: free, also for client work; not for a no-code animation builder that competes with Webflow")],
    "playable": [("PixiJS 8 (in the page)", "MIT")],
    "dataclip": [("Remotion 4 (renders the clip, not in it)", "Remotion licence: free for a person or a company of up to 3 people; a larger company that renders with it needs a paid licence"), FONT],
    "web3d": [("Three.js 0.188 (in the page)", "MIT"), ("GSAP 3.15 (in the page)", "GSAP standard licence: free, also for client work; not for a no-code animation builder that competes with Webflow")],
}  # fmt: skip


def setting(s, tool, key):
    """A setting as the tool got it: <TOOL>_<KEY> in a factory, else KEY; lower case."""
    return (s.get(f"{tool.upper()}_{key}") or s.get(key) or "").strip().lower()


HUNYUAN = (
    "Hunyuan3D-2mini (3D)",
    "! Tencent Hunyuan 3D licence: not for use or distribution in the EU, the UK or South Korea",
)
NO_ENGINE = (
    "a 3D shape whose parts.json does not name its model",
    "! not known: a Hunyuan3D shape may not be used in the EU, the UK or South Korea",
)


def shape_engines(folder):
    """What made the 3D shapes in a prod model3d job, as its files say: a model put together
    again from its <name>_parts/ has no ENGINE setting, but keeps the licence of the shape."""
    out = set()
    for f in folder.rglob("*_parts/parts.json"):
        try:
            engine = json.loads(f.read_text(encoding="utf-8"))["engine"]
            out.add(engine.strip().lower())
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            out.add("")
    for f in folder.rglob("model3d.txt"):  # also when the parts were cleaned away
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("Shape by Hunyuan3D-2mini:"):  # prod_model3d HY_LICENCE
                out.add("hunyuan")
            elif line.startswith("A parts.json here does not say"):  # its NO_ENGINE
                out.add("")
    return out


def read_by(folder):
    """Which voice read a job's scripts, as prod tts noted it; jobs from before that note are F5."""
    try:
        return json.loads((folder / "_voice.json").read_text(encoding="utf-8"))["engine"]  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError):
        return "f5"


def voice_of(folder):
    """The model that read a job's scripts, as this table names it."""
    who = read_by(folder)
    if who == "eleven":
        note = json.loads((folder / "_voice.json").read_text(encoding="utf-8"))
        return ELEVEN if note.get("plan") == "paid" else ELEVEN_FREE
    return GEMINI if who == "gemini" else TTS


def voices_in(folder, renders):
    """[(file, "free" or "newer")]: the project's pushed voices that a clip of this job may not go out with. prod tts
    writes inside each sound of Eleven which plan read it; which of them the clip plays is not known, so all are named."""
    env = folder / "_job.env"
    project = settings(folder).get("PROJECT", "") if env.is_file() else ""
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", project):
        return []
    if not any(f.suffix.lower() in (".mp4", ".mov", ".wav", ".mp3") for f in folder.iterdir()):  # fmt: skip
        return []
    out = []
    for f in sorted((pathlib.Path(renders).parent / "inbox" / project).glob("*")):
        if f.suffix.lower() not in (".wav", ".mp3") or not f.is_file():
            continue
        with open(f, "rb") as sound:
            m = re.search(rb"prod voice: eleven (free|paid)", sound.read(4096))
        if m and m.group(1) == b"free":
            out.append((f.name, "free"))
        elif m and f.stat().st_mtime > env.stat().st_mtime:
            out.append((f.name, "newer"))  # what this clip plays is an older reading
    return out


def voice_warnings(folder, renders=None):
    """What to say before a clip goes out (prod post)."""
    renders = pathlib.Path(renders or ROOT / "renders")
    if not (folder / "_job.env").is_file():
        return []
    newer = [f for f, why in voices_in(folder, renders) if why == "newer"]
    # its own voice, one pushed to its project, or one inside a file that another job made
    name = ELEVEN_FREE[0]
    free = [m["model"].removeprefix(name).strip() for m in report(folder, renders)["made_with"] if m["model"].startswith(name)]  # fmt: skip
    out = []
    if free:
        out.append(f"{' '.join(['voice made on the free plan of Eleven', *filter(None, free)])}: no commercial licence. Read it again on a paid plan and make the clip again, or post it only as non-commercial with elevenlabs.io in the title")  # fmt: skip
    if newer:
        out.append(f"voice read again after this clip was made ({', '.join(newer)}): make the clip again")  # fmt: skip
    return out


def parts_for(tool, s, folder=None):
    """The models a tool ran, by the job's settings (cloud or here, which engine) and, for
    3D shapes, by what the job's files say."""
    parts = list(MODELS.get(tool, []))
    cloud = setting(s, tool, "CLOUD") == "1"
    if TTS in parts and tool != "voice" and folder:
        parts = [voice_of(folder) if x is TTS else x for x in parts]
    if tool == "model3d":
        engines = shape_engines(folder) if folder else set()
        if "hunyuan" in engines or setting(s, tool, "ENGINE") == "hunyuan":
            parts.append(HUNYUAN)
        if engines - {"hunyuan", "triposr"}:
            parts.append(NO_ENGINE)
    if tool == "lora" and setting(s, tool, "LOCAL") != "1":
        parts = [FLUX]  # prod ai lora trains on fal.ai; prod lora (LOCAL=1) here
    if tool == "gen" and setting(s, tool, "LORA"):
        parts.append(("a LoRA: drawn with SDXL here, or with FLUX when it was trained on fal (prod ai lora)",
                      "SDXL: CreativeML OpenRAIL++-M; FLUX: its terms on fal.ai"))  # fmt: skip
    if tool == "motion" and setting(s, tool, "AI") == "1":
        parts.append(WAN)
    if tool in ("rmbg", "product") and "bria" in setting(s, tool, "RMBG_MODEL"):
        parts = [x for x in parts if "BiRefNet" not in x[0]] + [BRIA]
    if tool == "edit" and setting(s, tool, "FAST") == "1":
        parts.append(LAMA)  # a video filled by LaMa
    if tool == "i2v":
        model = setting(s, tool, "MODEL") or "kling"
        parts = [
            (
                f"{I2V.get(model, model)} on fal.ai (paid)",
                "that model's terms on fal.ai",
            )
        ]
    if cloud and FAL not in parts:
        parts.append(
            FAL
        )  # CLOUD=1: rmbg, edit (video, VOID) and the like ran on fal.ai
    return parts


VOICE_TOOLS = {
    "tts",
    "voice",
    "voiceover",
    "talk",
    "dub",
}  # a voice that may be a real person's


def job_folder(spec, renders=None):
    """The folders a spec names: a job, a shot's newest version, or a project's shots."""
    renders = pathlib.Path(renders or ROOT / "renders")
    if not re.fullmatch(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+){0,2}", spec):
        sys.exit(f"not a job or project name: {spec}")
    path = renders / spec

    def newest(shot):
        versions = sorted((v for v in shot.glob("v[0-9]*") if (v / "_job.env").is_file()),
                          key=lambda v: int(re.sub(r"\D", "", v.name) or 0))  # fmt: skip
        return (
            versions[-1]
            if versions
            else (shot if (shot / "_job.env").is_file() else None)
        )

    if (path / "_job.env").is_file():
        return [path]
    if path.is_dir() and any(path.glob("v[0-9]*/_job.env")):
        return [newest(path)]
    if path.is_dir():
        return [
            f for f in (newest(s) for s in sorted(path.iterdir()) if s.is_dir()) if f
        ]
    sys.exit(f"no job {spec} in {renders} (prod ls lists them)")


def settings(folder):
    out = {}
    for line in (
        (folder / "_job.env").read_text(encoding="utf-8", errors="replace").splitlines()
    ):
        if line.startswith("setting=") and "=" in line[8:]:
            k, v = line[8:].split("=", 1)
            out[k] = v
    return out


def tools_of(folder, s):
    """The tools a job ran: its TOOL, or its factory's steps (factory.txt)."""
    tool = s.get("TOOL", "")
    if tool == "factory":
        try:
            record = json.loads((folder / "factory.txt").read_text(encoding="utf-8"))
            return [x["step"] for x in record.get("steps", []) if not x.get("left out")]
        except (OSError, ValueError, KeyError):
            return [tool]
    return [tool] if tool else ["render"]  # a Blender scene or a script


def credits(folder):
    """The music credits written next to the videos (<name>_music.txt or the factory's <name>.txt)."""
    out = []
    for f in sorted(folder.glob("*.txt")):
        text = f.read_text(encoding="utf-8", errors="replace")
        if "track file:" in text and "source:" in text:
            out.append(" ".join(text.split())[:300])
    return out


IF_USED = " (if this job used the "


def used_jobs(folder, project):
    """The jobs whose files prod-mcp had put into this project (prod_run's use) before this job ran,
    each with what it was made with as noted then, and the files. Which of them the job read is not
    known (a tool reads the whole project folder), so the report names the files and says so."""
    log = pathlib.Path(
        os.environ.get("PROD_USED_LOG")
        or pathlib.Path.home() / ".local/state/prod/used.jsonl"
    )
    env = folder / "_job.env"
    if not project or not log.is_file() or not env.is_file():
        return {}
    ran, out = env.stat().st_mtime, {}
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("project") == project and row.get("at", 0) <= ran + 1:
            noted, files = out.get(row["job"], (None, []))
            name = row.get("file") or "a file"
            out[row["job"]] = (
                row.get("rights") or noted,
                files + [name] * (name not in files),
            )
    return out


def report(folder, renders=None, _above=()):
    renders = pathlib.Path(renders or ROOT / "renders")
    s = settings(folder)
    tools = tools_of(folder, s)
    made, seen = [], set()
    for tool in tools:
        for part in parts_for(tool, s, folder):
            if part not in seen:
                seen.add(part)
                made.append({"tool": tool, "model": part[0], "licence": part[1]})
    confirm = [
        "the files you pushed (photos, footage, voice, logos): yours or the client's, with their OK in writing"
    ]
    if VOICE_TOOLS & set(tools):
        confirm.append(
            "a voice copied from a real person (prod voice): that person's consent, for this use"
        )
    if not VOICE_TOOLS & set(tools):
        found = voices_in(folder, renders)
        if free := [f for f, why in found if why == "free"]:
            name = f"{ELEVEN_FREE[0]} (if this job used {', '.join(free)} of its project)"  # fmt: skip
            made.append({"tool": "voice", "model": name, "licence": ELEVEN_FREE[1]})
        if newer := [f for f, why in found if why == "newer"]:
            confirm.append(f"{', '.join(newer)}: read again after this job; make the job again if it plays them")  # fmt: skip
    music = credits(folder)
    here = str(folder.relative_to(renders))
    reused = {}  # (model, licence): through which files of this project it came
    for job, (noted, files) in used_jobs(folder, s.get("PROJECT")).items():
        if job == here or job in _above:
            continue
        there = (renders / job / "_job.env").is_file()
        if not there and not noted:
            confirm.append(
                f"a file made by {job}, which is no longer here: what it was made with"
            )
            continue
        # The note was taken when the file was, from a finished job: complete, and it saves
        # going back through every job before that one.
        before = noted or report(renders / job, renders, (*_above, here))
        for m in before["made_with"]:
            name = m.get("name", m["model"])
            key = (name, m["licence"])
            if key in seen:
                continue  # this job's own tools
            kept = reused.setdefault(key, {**m, "name": name, "through": {}})
            kept["through"][job] = files
        for c in before["credits"]:
            c = f"{c.split(IF_USED)[0]}{IF_USED}{', '.join(files)} made by {job})"
            music = music + [c] * (c not in music)
        confirm += [c for c in before["confirm"] if c not in confirm]
    for m in reused.values():
        through = "; ".join(
            f"{', '.join(files)} made by {job}"
            for job, files in m.pop("through").items()
        )
        made.append({**m, "model": f"{m['name']}{IF_USED}{through})"})
    if any(m["licence"].startswith("!") for m in made):
        confirm.append("a licence marked ! above: read it before the work is sold")
    if any("(paid)" in m["model"] for m in made):
        confirm.append("the paid cloud model's terms on fal.ai for commercial use")
    if ("music" in tools and not music) or any(
        "source: not recorded" in c for c in music
    ):
        confirm.append(
            "the music track's source: not recorded (a pushed track, or a library track added "
            "without SOURCE): where it is from and that it may be used"
        )
    return {"job": str(folder.relative_to(renders)), "tools": tools, "made_with": made, "credits": music,
            "confirm": confirm}  # fmt: skip


def cli(argv):
    ap = argparse.ArgumentParser(prog="prod-ai rights", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("job")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    reports = [report(f) for f in job_folder(a.job)]
    if a.json:
        print(json.dumps(reports, ensure_ascii=False, indent=1))
        return
    for r in reports:
        print(f"{r['job']}  ({', '.join(r['tools'])})")
        if r["made_with"]:
            print("  made with:")
            for m in r["made_with"]:
                print(f"    {m['model']}: {m['licence']}")
        else:
            print("  made with: ffmpeg and our own code only (no outside model)")
        for c in r["credits"]:
            print(f"  music: {c}")
        print("  confirm before it goes out:")
        for c in r["confirm"]:
            print(f"    - {c}")
        print()
