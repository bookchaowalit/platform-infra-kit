"""prod-ai talk: a talking video from a face and a script (voice here, mouth in the cloud).

Push a face (a picture, or a short video of the person) and a script <name>.txt.
The script is read aloud in Thai by prod tts (F5-TTS on the GPU, in a voice made
with prod voice), then the face's mouth is moved to fit the voice on fal.ai
(prod_lipsync.py). One video per script; a script goes with the face of the same
name (host.txt + host.jpg), or with the only face in the project.

Use only faces of people who agreed to it, and say the video is made with AI.

Settings:
  VOICE=<name>   voice made with prod voice (default: the voice named "default");
                 SPEED, STEPS, SEED, LUFS as for prod tts
  MODEL=latentsync   or sync (sharper lips, $3 a minute); see prod ai lipsync
  CLOUD_MAX=2    dollars this job may spend
Output: <name>_talk.mp4, <name>.wav and <name>.srt (the voice and its subtitles,
for prod burn or prod ai captions), talk.txt with prices.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

from prod_ai import IMAGE, VIDEO, inputs
from prod_cloud import Cloud, ready
from prod_lipsync import MODELS, check_model, sync_one

HERE = pathlib.Path(__file__).resolve().parent
TTS_PY = pathlib.Path.home() / ".local/share/prod/tts-venv/bin/python"


def scripts(src):
    src = pathlib.Path(src)
    found = []
    for p in sorted(src.glob("*.txt")):
        if p.name.startswith((".", "_")):
            continue
        try:
            if p.read_text("utf-8-sig").strip():
                found.append(p)
        except UnicodeDecodeError:
            sys.exit(f"{p.name}: save it as UTF-8 text")
    if not found:
        sys.exit("push the script too: a <name>.txt with what the person says")
    return found


def pairs(src):
    faces = inputs(src, IMAGE | VIDEO)
    by_stem = {f.stem: f for f in faces}
    out = []
    for script in scripts(src):
        face = by_stem.get(script.stem) or (faces[0] if len(faces) == 1 else None)
        if face is None:
            sys.exit(
                f"{script.name}: which face? name it {script.stem}.jpg"
                " (or push only one face)"
            )
        out.append((script, face))
    return out


def voices(jobs, folder):
    """Read every script with prod tts in one go (the model loads once)."""
    if not TTS_PY.exists():
        sys.exit(f"the voice model is not set up ({TTS_PY}): run ai-setup on WSL")
    folder = pathlib.Path(folder)
    texts, said = folder / "in", folder / "voice"
    texts.mkdir()
    said.mkdir()
    for script, _ in jobs:
        shutil.copy(script, texts / script.name)
    env = {k: v for k, v in os.environ.items() if k != "TXTFILES"}
    subprocess.run(
        [str(TTS_PY), str(HERE / "prod_tts.py"), "tts", str(texts), str(said)],
        check=True,
        env=env,
    )
    return said


def talk(src, out):
    out = pathlib.Path(out)
    ready()  # before the slow voice step
    model = check_model()
    jobs = pairs(src)
    log = [f"lipsync: {MODELS[model]}", f"voice: {os.environ.get('VOICE', 'default')}"]
    with tempfile.TemporaryDirectory() as tmp:
        said = voices(jobs, tmp)
        note = said / "_voice.json"  # which model read it, for prod rights
        if note.is_file():
            shutil.copy(note, out / note.name)
        with Cloud() as cloud:
            for script, face in jobs:
                wav = said / f"{script.stem}.wav"
                if not wav.exists():
                    sys.exit(f"{script.name}: prod tts made no voice")
                dest = out / f"{script.stem}_talk.mp4"
                secs, cost = sync_one(cloud, model, face, wav, dest, tmp)
                for ext in (".wav", ".srt"):
                    made = said / f"{script.stem}{ext}"
                    if made.exists():
                        shutil.copy(made, out / made.name)
                print(f"{script.name} + {face.name} -> {dest.name}", flush=True)
                log.append(
                    f"  {script.name} + {face.name} -> {dest.name}"
                    f"  {secs:.1f}s  about ${cost:.2f}"
                )
            log.append(f"total: about ${cloud.spent:.2f}")
    (out / "talk.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
