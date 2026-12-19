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
TTS = (
    "F5-TTS-THAI (Thai voice)",
    "! the F5-TTS weights it builds on are CC-BY-NC-4.0 (non-commercial): check before paid work",
)

# tool -> models it may run; the ones that run none (ffmpeg and our code) are not listed
MODELS = {
    "gen": [SDXL], "product": [SDXL, ("BiRefNet (cut-out)", "MIT")], "edit": [SDXL, WAN],
    "sketch": [SDXL, ("T2I-Adapters for SDXL", "Apache-2.0")], "lora": [SDXL], "mockup": [SDXL],
    "video": [WAN], "motion": [("Depth Anything V2 Small (depth)", "Apache-2.0"), WAN],
    "model3d": [("TripoSR (3D from a picture)", "MIT")], "rig": [("UniRig (bones)", "MIT")],
    "studio": [("Sidon (speech made clean)", "MIT"), ("Demucs (voice and music apart)", "MIT")],
    "stems": [("Demucs", "MIT")], "compose": [("ACE-Step 1.5 (music)", "MIT")],
    "sfx": [("MOSS-SoundEffect v2.0 (sound effects)", "Apache-2.0"), FAL],
    "tts": [TTS], "voice": [TTS], "voiceover": [TTS], "talk": [TTS, FAL],
    "dub": [WHISPER, QWEN, ("Chatterbox Multilingual (voice)", "MIT")],
    "subs": [WHISPER], "captions": [WHISPER, FONT], "clips": [WHISPER, QWEN], "jumpcut": [WHISPER],
    "text": [WHISPER], "textcut": [WHISPER], "broll": [WHISPER], "autoedit": [WHISPER, QWEN],
    "posttext": [WHISPER, QWEN, QWEN_VL], "article": [WHISPER, QWEN], "manga": [QWEN_VL, QWEN],
    "multicam": [("Light-ASD (who is talking)", "MIT")], "rmbg": [("BiRefNet (cut-out)", "MIT"), FAL],
    "face": [("GFPGAN (faces)", "Apache-2.0")], "upscale": [("Real-ESRGAN", "BSD-3-Clause")],
    "vupscale": [("Real-ESRGAN video models", "BSD-3-Clause")], "smooth": [("RIFE v4.26", "MIT")],
    "animate": [("RIFE v4.26", "MIT")], "eyes": [("MediaPipe face landmarker", "Apache-2.0"), ("YuNet", "MIT")],
    "vector": [("VTracer", "MIT")], "lineart": [SDXL],
    "layout": [FONT], "print": [FONT], "thumb": [FONT], "social": [FONT], "assemble": [FONT], "uipop": [FONT],
    "i2v": [FAL], "lipsync": [FAL],
}  # fmt: skip
VOICE_TOOLS = {
    "tts",
    "voice",
    "voiceover",
    "talk",
    "dub",
}  # a voice that may be a real person's
CLOUD_TOOLS = {"i2v", "lipsync", "talk"}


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


def report(folder, renders=None):
    renders = pathlib.Path(renders or ROOT / "renders")
    s = settings(folder)
    tools = tools_of(folder, s)
    made, seen = [], set()
    for tool in tools:
        for part in MODELS.get(tool, []):
            if part == FAL and tool not in CLOUD_TOOLS and s.get("CLOUD") != "1":
                continue  # this tool ran on the GPU here, not in the cloud
            if part not in seen:
                seen.add(part)
                made.append({"tool": tool, "model": part[0], "licence": part[1]})
    if "model3d" in tools and s.get("ENGINE") == "hunyuan":
        made.append({"tool": "model3d", "model": "Hunyuan3D-2mini (3D)",
                     "licence": "! Tencent Hunyuan 3D licence: not for use in the EU, the UK or South Korea"})  # fmt: skip
    confirm = [
        "the files you pushed (photos, footage, voice, logos): yours or the client's, with their OK in writing"
    ]
    if VOICE_TOOLS & set(tools):
        confirm.append(
            "a voice copied from a real person (prod voice): that person's consent, for this use"
        )
    if any(m["licence"].startswith("!") for m in made):
        confirm.append("a licence marked ! above: read it before the work is sold")
    if any(m["model"] == FAL[0] for m in made):
        confirm.append("the paid cloud model's terms on fal.ai for commercial use")
    music = credits(folder)
    if "music" in tools and not music:
        confirm.append("the music track's source: no credits file was found")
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
